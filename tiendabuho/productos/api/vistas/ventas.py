"""Pedidos en línea, ventas en tienda y pagos."""
import hmac
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from productos.models import DetalleVenta, Pago, SaldoAFavor, Variacion, Venta
from productos.models.configuracion import ConfiguracionSistema, costo_envio_para, mensaje_envio_por_zona
from productos.serializers.ventas import (
    CobroSerializer, ConfiguracionCompletaSerializer, ConfiguracionPublicaSerializer, ConsultarPedidoSerializer, CotizacionSerializer,
    CotizarSerializer, PagarPedidoSerializer, agrupar_productos,
)
from productos.serializers.ventas import (
    AgregarProductoSerializer, CambiarCantidadSerializer, CambiarOrigenSerializer, FijarEnvioSerializer, MotivoSerializer, PagoSerializer,
    PedidoEnLineaSerializer, RegistrarPagoSerializer, SaldoAFavorSerializer, VentaSerializer,
    VentaTiendaSerializer, WebhookPagoSerializer,
)

from productos.pasarelas import ErrorPasarela, Evento, EventoInvalido, pasarela_activa
from productos.pasarelas.wompi import PasarelaWompi

from ..excepciones import ServicioNoDisponible
from ..filtros import PagoFiltro, VentaFiltro
from ..permisos import EsAdministrador, EsPersonal


def ventas_con_detalle():
    return Venta.objects.select_related('vendedor').prefetch_related(
        Prefetch('detalles', queryset=DetalleVenta.objects.select_related(
            'variacion__producto', 'variacion__color', 'variacion__talla').order_by('id')),
        Prefetch('pagos', queryset=Pago.objects.select_related('saldo_a_favor').order_by('id')),
    )


@extend_schema(tags=['Pedidos en línea'])
class PedidoViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                    viewsets.GenericViewSet):
    """
    Crear un pedido: cualquiera, con o sin cuenta. Aparta las unidades durante el
    plazo configurado y deja un pago pendiente (su referencia va en la respuesta).
    Listar y ver: solo los pedidos propios (hay que iniciar sesión).
    """
    filterset_fields = ['estado']
    ordering = ['-fecha_venta']
    ACCIONES_PUBLICAS = {'create', 'cotizar', 'consultar', 'pagar'}
    LIMITES = {'create': 'pedidos', 'pagar': 'pedidos', 'cotizar': 'cotizar', 'consultar': 'consultar'}
    MENSAJE_NO_ENCONTRADO = "No encontramos un pedido con ese código y ese correo."

    def get_permissions(self):
        return [AllowAny()] if self.action in self.ACCIONES_PUBLICAS else [IsAuthenticated()]

    def get_throttles(self):
        if self.action in self.LIMITES:
            self.throttle_scope = self.LIMITES[self.action]
            return [ScopedRateThrottle()]
        return super().get_throttles()

    # ----- cotizar -----

    @extend_schema(request=CotizarSerializer, responses=CotizacionSerializer,
                   summary="Cotizar el carrito (no aparta unidades ni crea nada)")
    @action(detail=False, methods=['post'])
    def cotizar(self, request):
        datos = CotizarSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        lineas, subtotal = [], Decimal('0.00')
        for variacion, cantidad in agrupar_productos(d['productos']).items():
            variacion = (Variacion.objects.select_related('producto', 'color', 'talla', 'descuento_aplicado')
                         .get(pk=variacion.pk))
            disponibles = variacion.disponibles if variacion.producto.activo else 0
            precio = variacion.precio_final_calculado
            lineas.append({
                'variacion': variacion.pk, 'producto': variacion.producto.nombre,
                'color': variacion.color.nombre, 'talla': variacion.talla.nombre, 'cantidad': cantidad,
                'precio_antes_descuento': variacion.precio_antes_descuento, 'precio_final': precio,
                'subtotal': precio * cantidad, 'disponibles': disponibles, 'alcanza': cantidad <= disponibles,
            })
            subtotal += precio * cantidad
        con_envio = d['tipo_envio'] == 'ENVIO'
        envio = Decimal(costo_envio_para(subtotal)) if con_envio and subtotal > 0 else Decimal('0.00')
        cotizacion = {
            'lineas': lineas, 'subtotal': subtotal, 'tipo_envio': d['tipo_envio'],
            'costo_envio': envio, 'envio_por_confirmar': con_envio,
            'mensaje_envio': mensaje_envio_por_zona() if con_envio else '',
            'total': subtotal + envio, 'todo_disponible': all(linea['alcanza'] for linea in lineas),
        }
        return Response(CotizacionSerializer(cotizacion).data)

    # ----- consultar sin cuenta -----

    def _pedido_por_codigo(self, codigo, correo):
        venta = (ventas_con_detalle().filter(canal=Venta.Canal.ONLINE, codigo__iexact=(codigo or '').strip())
                 .first())
        if venta is None or not correo or venta.email_cliente.strip().lower() != correo.strip().lower():
            raise NotFound(self.MENSAJE_NO_ENCONTRADO)
        return venta

    @extend_schema(request=ConsultarPedidoSerializer, responses=VentaSerializer,
                   summary="Consultar un pedido sin cuenta (código del pedido + correo)")
    @action(detail=False, methods=['post'])
    def consultar(self, request):
        datos = ConsultarPedidoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta = self._pedido_por_codigo(datos.validated_data['referencia'], datos.validated_data['correo'])
        return Response(VentaSerializer(venta, context=self.get_serializer_context()).data)

    # ----- pagar con la pasarela -----

    @extend_schema(request=PagarPedidoSerializer, responses=CobroSerializer,
                   summary="Pagar un pedido con la pasarela: devuelve el enlace de pago",
                   description=(
                       "Solo pedidos pendientes de pago, con la reserva vigente y el envío confirmado. "
                       "El dueño del pedido con sesión no envía nada; un invitado envía el código del "
                       "pedido y su correo."))
    @action(detail=True, methods=['post'])
    def pagar(self, request, pk=None):
        datos = PagarPedidoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta = Venta.objects.filter(pk=pk, canal=Venta.Canal.ONLINE).first()
        if venta is None:
            raise NotFound(self.MENSAJE_NO_ENCONTRADO)
        es_dueno = request.user.is_authenticated and venta.cliente_id == request.user.pk
        if not es_dueno:
            d = datos.validated_data
            if (d.get('referencia') or '').strip().upper() != venta.codigo or \
                    (d.get('correo') or '').strip().lower() != venta.email_cliente.strip().lower():
                raise NotFound(self.MENSAJE_NO_ENCONTRADO)
        try:
            with transaction.atomic():
                venta._bloquear()
                if venta.estado != Venta.Estado.PENDIENTE_PAGO:
                    raise ValidationError(f"Este pedido está {venta.get_estado_display().lower()}: no se puede pagar.")
                if not venta.reserva_activa:
                    raise ValidationError("La reserva de este pedido venció: crea un pedido nuevo.")
                if venta.envio_por_confirmar:
                    raise ValidationError("El costo del envío aún no está confirmado. " + venta.mensaje_envio)
                saldo = venta.saldo_pendiente
                if saldo <= 0:
                    raise ValidationError("Este pedido no tiene saldo pendiente.")
                pago = (Pago.objects.select_for_update(of=('self',))
                        .filter(venta=venta, estado=Pago.Estado.PENDIENTE, metodo=Pago.Metodo.PASARELA)
                        .order_by('id').first())
                if pago is None:
                    pago = Pago.objects.create(venta=venta, metodo=Pago.Metodo.PASARELA, monto=saldo,
                                               registrado_por=request.user if request.user.is_authenticated else None)
                elif pago.monto != saldo:
                    pago.monto = saldo
                    Pago.objects.filter(pk=pago.pk).update(monto=saldo)
                pasarela = pasarela_activa()
                cobro = pasarela.crear_cobro(venta, pago)
                Pago.objects.filter(pk=pago.pk).update(url_pago=cobro['url_pago'])
        except ErrorPasarela as e:
            raise ServicioNoDisponible(str(e))
        return Response(CobroSerializer({
            'pedido': venta.codigo, 'referencia': cobro['referencia'], 'monto': pago.monto,
            'pasarela': pasarela.nombre, 'url_pago': cobro['url_pago'],
        }).data)

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Venta.objects.none()  # Al generar la documentación no hay usuario
        return ventas_con_detalle().filter(cliente=self.request.user).order_by('-fecha_venta')

    def get_serializer_class(self):
        return PedidoEnLineaSerializer if self.action == 'create' else VentaSerializer


@extend_schema(tags=['Ventas'])
class VentaViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                   viewsets.GenericViewSet):
    """
    Administradores y vendedores: todas las ventas (tienda y en línea), sin costos
    para los vendedores. Crear aquí registra una venta en TIENDA a nombre de quien
    la crea; queda abierta y no aparta unidades hasta que se cobra.
    """
    permission_classes = [EsPersonal]
    filterset_class = VentaFiltro
    search_fields = ['nombre_cliente', 'email_cliente', 'telefono_cliente', 'pagos__referencia']
    ordering_fields = ['fecha_venta', 'total_venta']
    ordering = ['-fecha_venta']

    def get_queryset(self):
        return ventas_con_detalle().distinct()

    def get_serializer_class(self):
        return VentaTiendaSerializer if self.action == 'create' else VentaSerializer

    def _responder(self, venta, codigo=status.HTTP_200_OK):
        venta = ventas_con_detalle().get(pk=venta.pk)
        return Response(VentaSerializer(venta, context=self.get_serializer_context()).data, status=codigo)

    @staticmethod
    def _exigir_tienda_abierta(venta, accion):
        if venta.canal != Venta.Canal.TIENDA or venta.estado != Venta.Estado.ABIERTA:
            raise ValidationError(f"Solo se puede {accion} en ventas de tienda abiertas.")

    @extend_schema(request=CambiarOrigenSerializer, responses=VentaSerializer,
                   summary="Cambiar por dónde llegó la venta (solo ventas de tienda abiertas)")
    def partial_update(self, request, pk=None):
        venta = self.get_object()
        datos = CambiarOrigenSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        with transaction.atomic():
            venta._bloquear()
            self._exigir_tienda_abierta(venta, "cambiar el origen")
            Venta.objects.filter(pk=venta.pk).update(origen=datos.validated_data['origen'])
        return self._responder(venta)

    # ----- productos -----

    @extend_schema(request=AgregarProductoSerializer, responses=VentaSerializer,
                   summary="Agregar un producto (si ya está, suma la cantidad)")
    @action(detail=True, methods=['post'])
    def productos(self, request, pk=None):
        venta = self.get_object()
        datos = AgregarProductoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        variacion, cantidad = datos.validated_data['variacion'], datos.validated_data['cantidad']
        with transaction.atomic():
            detalle = venta.detalles.filter(variacion=variacion).first()
            if detalle:
                detalle.cantidad += cantidad
                detalle.save()
            else:
                DetalleVenta.objects.create(venta=venta, variacion=variacion, cantidad=cantidad)
        return self._responder(venta)

    @extend_schema(request=CambiarCantidadSerializer, responses=VentaSerializer,
                   summary="Cambiar la cantidad o el descuento manual de un producto (PATCH), o quitarlo (DELETE)",
                   description=(
                       "El descuento manual es un monto para toda la línea, con IVA, y exige un motivo. "
                       "Solo en ventas de tienda abiertas. Un vendedor puede descontar hasta el porcentaje "
                       "de la configuración (si lo supera, 403); el administrador no tiene límite, pero la "
                       "línea nunca queda por debajo de $0."))
    @action(detail=True, methods=['patch', 'delete'], url_path=r'productos/(?P<detalle_id>\d+)')
    def producto(self, request, pk=None, detalle_id=None):
        venta = self.get_object()
        detalle = get_object_or_404(DetalleVenta, pk=detalle_id, venta=venta)
        if request.method == 'DELETE':
            detalle.delete()
        else:
            datos = CambiarCantidadSerializer(data=request.data)
            datos.is_valid(raise_exception=True)
            d = datos.validated_data
            with transaction.atomic():
                if 'cantidad' in d:
                    detalle.cantidad = d['cantidad']
                if 'descuento_manual' in d:
                    self._exigir_tienda_abierta(venta, "dar descuentos manuales")
                    detalle.aplicar_descuento_manual(d['descuento_manual'], d.get('motivo', ''), request.user)
                else:
                    if detalle.descuento_manual > 0:
                        # Al cambiar la cantidad se revisa de nuevo el descuento de quien lo dio
                        detalle.validar_descuento_manual(detalle.descuento_manual_por)
                    detalle.save()
        return self._responder(venta)

    # ----- envío -----

    @extend_schema(request=FijarEnvioSerializer, responses=VentaSerializer,
                   summary="Confirmar el costo del envío según la zona del cliente",
                   description=(
                       "El costo del envío depende de la zona. Un pedido en línea con envío no se puede "
                       "pagar hasta que el personal lo confirme aquí; al hacerlo se renueva la reserva y el "
                       "pago pendiente pasa a cubrir productos + envío."))
    @action(detail=True, methods=['post'])
    def envio(self, request, pk=None):
        venta = self.get_object()
        datos = FijarEnvioSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta.fijar_costo_envio(datos.validated_data['costo_envio'], request.user)
        return self._responder(venta)

    # ----- pagos y estados -----

    @extend_schema(request=RegistrarPagoSerializer, responses=VentaSerializer,
                   summary="Registrar un pago (y confirmarlo; en tienda exige turno de caja)")
    @action(detail=True, methods=['post'])
    def pagos(self, request, pk=None):
        venta = self.get_object()
        datos = RegistrarPagoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        with transaction.atomic():
            monto = d.get('monto') or venta.saldo_pendiente
            campos = {'venta': venta, 'metodo': d['metodo'], 'monto': monto,
                      'saldo_a_favor': d.get('saldo_a_favor'), 'registrado_por': request.user}
            if d.get('referencia'):
                campos['referencia'] = d['referencia']
            pago = Pago.objects.create(**campos)
            if d['confirmar']:
                pago.confirmar(request.user)
        return self._responder(venta, status.HTTP_201_CREATED)

    @extend_schema(request=MotivoSerializer, responses=VentaSerializer)
    @action(detail=True, methods=['post'])
    def cancelar(self, request, pk=None):
        venta = self.get_object()
        datos = MotivoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        venta.cancelar(datos.validated_data['motivo'], request.user)
        return self._responder(venta)

    @extend_schema(request=None, responses=VentaSerializer)
    @action(detail=True, methods=['post'])
    def enviar(self, request, pk=None):
        venta = self.get_object()
        venta.marcar_enviada(request.user)
        return self._responder(venta)

    @extend_schema(request=None, responses=VentaSerializer)
    @action(detail=True, methods=['post'])
    def entregar(self, request, pk=None):
        venta = self.get_object()
        venta.marcar_entregada(request.user)
        return self._responder(venta)

    @extend_schema(request=None, responses={200: OpenApiResponse(description="{'vencidos': n}")},
                   summary="Marcar como vencidos los pedidos cuya reserva expiró")
    @action(detail=False, methods=['post'], url_path='marcar-vencidas', permission_classes=[EsAdministrador])
    def marcar_vencidas(self, request):
        return Response({'vencidos': Venta.marcar_reservas_vencidas()})


@extend_schema(tags=['Pagos'])
class PagoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consultar pagos y confirmarlos, rechazarlos o marcarlos como reembolsados."""
    serializer_class = PagoSerializer
    permission_classes = [EsPersonal]
    filterset_class = PagoFiltro
    search_fields = ['referencia', 'venta__nombre_cliente']
    ordering = ['-fecha_creacion']

    def get_queryset(self):
        return Pago.objects.select_related('saldo_a_favor')

    def _accion(self, metodo):
        pago = self.get_object()
        getattr(pago, metodo)(self.request.user)
        pago.refresh_from_db()
        return Response(PagoSerializer(pago).data)

    @extend_schema(request=None, responses=PagoSerializer, summary="Confirmar (en tienda exige turno de caja)")
    @action(detail=True, methods=['post'])
    def confirmar(self, request, pk=None):
        return self._accion('confirmar')

    @extend_schema(request=None, responses=PagoSerializer)
    @action(detail=True, methods=['post'])
    def rechazar(self, request, pk=None):
        return self._accion('rechazar')

    @extend_schema(request=None, responses=PagoSerializer,
                   summary="Marcar como reembolsado (en efectivo sale del turno de caja)")
    @action(detail=True, methods=['post'])
    def reembolsar(self, request, pk=None):
        return self._accion('marcar_reembolsado')


@extend_schema(tags=['Pagos'], request=WebhookPagoSerializer,
               responses={200: PagoSerializer, 403: None, 404: None, 503: None},
               summary="Aviso de la pasarela de pago (encabezado X-Webhook-Secret)")
class WebhookPagoView(APIView):
    """
    La pasarela avisa que un pago fue aprobado o rechazado. Avisar dos veces no tiene efecto.

    Siempre exige la clave PASARELA_WEBHOOK_SECRET del .env, en el encabezado
    X-Webhook-Secret o en la URL (?clave=..., para Wompi, que no envía encabezados propios).
    - Evento de Wompi (trae `event` y `signature`): además se valida su firma.
    - Cualquier otro aviso (pasarela simulada o confirmación manual):
      {"referencia", "estado": "APROBADO" | "RECHAZADO", "monto"?}.
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=WebhookPagoSerializer, responses=PagoSerializer)
    def post(self, request):
        clave = settings.PASARELA_WEBHOOK_SECRET
        if not clave:
            raise ServicioNoDisponible("El webhook de pagos no está configurado.")
        enviada = request.headers.get('X-Webhook-Secret', '') or request.query_params.get('clave', '')
        if not hmac.compare_digest(enviada.encode(), clave.encode()):
            raise PermissionDenied("Clave inválida.")

        if PasarelaWompi.es_evento_propio(request.data):
            try:
                evento = PasarelaWompi().validar_evento(request)
            except ErrorPasarela as e:
                raise ServicioNoDisponible(str(e))
            except EventoInvalido as e:
                raise PermissionDenied(str(e))
        else:
            datos = WebhookPagoSerializer(data=request.data)
            datos.is_valid(raise_exception=True)
            d = datos.validated_data
            evento = Evento(referencia=d['referencia'], estado=d['estado'], monto=d.get('monto'))

        pago = get_object_or_404(Pago.objects.select_related('venta'), referencia=evento.referencia)
        if pago.venta.canal != Venta.Canal.ONLINE:
            raise ValidationError("El webhook solo confirma pagos de pedidos en línea.")
        if evento.monto is not None and evento.monto != pago.monto:
            raise ValidationError("El monto no coincide con el del pago.")
        if evento.id_externo and not pago.referencia_pasarela:
            Pago.objects.filter(pk=pago.pk).update(referencia_pasarela=evento.id_externo)
        if evento.estado == Evento.APROBADO:
            pago.confirmar()
        elif evento.estado == Evento.RECHAZADO and pago.estado == Pago.Estado.PENDIENTE:
            pago.rechazar()
        pago.refresh_from_db()
        return Response(PagoSerializer(pago).data)


@extend_schema(tags=['Pagos'])
class SaldoAFavorViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Consultar el saldo de un vale por su código."""
    queryset = SaldoAFavor.objects.all()
    serializer_class = SaldoAFavorSerializer
    permission_classes = [EsPersonal]
    lookup_field = 'codigo'


@extend_schema(tags=['Tienda en línea'], responses=ConfiguracionPublicaSerializer,
               summary="Datos públicos de la tienda (envío, reservas y devoluciones)")
class ConfiguracionPublicaView(APIView):
    """Sin sesión. Nunca incluye IVA, costos ni márgenes."""
    permission_classes = [AllowAny]

    def get(self, request):
        config = ConfiguracionSistema.obtener_configuracion()
        return Response(ConfiguracionPublicaSerializer({
            'costo_envio_fijo': config.costo_envio_fijo, 'envio_gratis_desde': config.envio_gratis_desde,
            'minutos_reserva': config.minutos_reserva, 'dias_devolucion': config.dias_devolucion,
            'whatsapp_tienda': config.whatsapp_tienda, 'mensaje_envio': mensaje_envio_por_zona(),
        }).data)


@extend_schema(tags=['Configuración'])
class ConfiguracionCompletaView(APIView):
    """Solo administradores: toda la configuración de la tienda, con quién hizo el último cambio."""
    permission_classes = [EsAdministrador]

    @extend_schema(responses=ConfiguracionCompletaSerializer, summary="Ver toda la configuración")
    def get(self, request):
        config = ConfiguracionSistema.obtener_configuracion()
        return Response(ConfiguracionCompletaSerializer(config).data)

    @extend_schema(request=ConfiguracionCompletaSerializer, responses=ConfiguracionCompletaSerializer,
                   summary="Cambiar la configuración")
    def patch(self, request):
        config = ConfiguracionSistema.obtener_configuracion()
        datos = ConfiguracionCompletaSerializer(config, data=request.data, partial=True)
        datos.is_valid(raise_exception=True)
        datos.save(actualizado_por=request.user)
        return Response(datos.data)
