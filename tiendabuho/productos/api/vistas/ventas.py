"""Pedidos en línea, ventas en tienda y pagos."""
import hmac

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from productos.models import DetalleVenta, Pago, SaldoAFavor, Venta
from productos.serializers.ventas import (
    AgregarProductoSerializer, CambiarCantidadSerializer, CambiarOrigenSerializer, FijarEnvioSerializer, MotivoSerializer, PagoSerializer,
    PedidoEnLineaSerializer, RegistrarPagoSerializer, SaldoAFavorSerializer, VentaSerializer,
    VentaTiendaSerializer, WebhookPagoSerializer,
)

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

    def get_permissions(self):
        return [AllowAny()] if self.action == 'create' else [IsAuthenticated()]

    def get_throttles(self):
        if self.action == 'create':
            self.throttle_scope = 'pedidos'
            return [ScopedRateThrottle()]
        return super().get_throttles()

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
    La pasarela avisa que un pago fue aprobado o rechazado. Se protege con la
    clave PASARELA_WEBHOOK_SECRET del .env. Avisar dos veces no tiene efecto.
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        clave = settings.PASARELA_WEBHOOK_SECRET
        if not clave:
            raise ServicioNoDisponible("El webhook de pagos no está configurado.")
        enviada = request.headers.get('X-Webhook-Secret', '')
        if not hmac.compare_digest(enviada.encode(), clave.encode()):
            raise PermissionDenied("Clave inválida.")

        datos = WebhookPagoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        pago = get_object_or_404(Pago.objects.select_related('venta'), referencia=d['referencia'])
        if pago.venta.canal != Venta.Canal.ONLINE:
            raise ValidationError("El webhook solo confirma pagos de pedidos en línea.")
        if d.get('monto') is not None and d['monto'] != pago.monto:
            raise ValidationError("El monto no coincide con el del pago.")
        if d['estado'] == 'APROBADO':
            pago.confirmar()
        elif pago.estado == Pago.Estado.PENDIENTE:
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
