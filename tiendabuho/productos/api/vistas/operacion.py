"""Inventario, compras, devoluciones y caja."""
from django.db import transaction
from django.db.models import F, Prefetch, Sum
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from productos.models import (
    CategoriaGasto, Compra, DetalleCompra, Devolucion, Gasto, LineaDevolucion, MovimientoCaja,
    MovimientoInventario, Proveedor, TurnoCaja, mover_stock,
)
from productos.serializers.operacion import (
    AbrirTurnoSerializer, CategoriaGastoSerializer, CerrarTurnoSerializer, CompraSerializer,
    DetalleCompraSerializer, DevolucionSerializer, EscanearCompraSerializer, GastoSerializer, MovimientoCajaSerializer, MovimientoInventarioSerializer,
    MovimientoManualSerializer, PagarCompraSerializer, ProveedorSerializer, RecibirCompraSerializer,
    TurnoCajaSerializer,
)
from productos.serializers.ventas import MotivoSerializer

from ..filtros import CompraFiltro, DevolucionFiltro, GastoFiltro, MovimientoFiltro, TurnoFiltro
from ..permisos import EsAdministrador, EsPersonal, es_administrador
from .catalogo import buscar_por_codigo, codigo_no_encontrado, respuesta_pdf


def ultimo_costo_compra(variacion):
    """Costo de la última compra recibida de la variación; si nunca se compró, su precio de compra."""
    costo = (DetalleCompra.objects.filter(variacion=variacion, compra__estado=Compra.Estado.RECIBIDA)
             .order_by('-compra__fecha_recepcion', '-id').values_list('costo_unitario', flat=True).first())
    return costo if costo is not None else variacion.precio_compra


@extend_schema(tags=['Inventario'])
class MovimientoInventarioViewSet(mixins.CreateModelMixin, mixins.ListModelMixin,
                                  mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """
    Historial de movimientos de stock. Crear registra una entrada o un ajuste
    manual (un ajuste negativo no puede usar unidades apartadas por pedidos).
    """
    permission_classes = [EsAdministrador]
    filterset_class = MovimientoFiltro
    search_fields = ['motivo', 'variacion__sku']
    ordering = ['-fecha', '-id']

    def get_queryset(self):
        return MovimientoInventario.objects.select_related('variacion', 'usuario')

    def get_serializer_class(self):
        return MovimientoManualSerializer if self.action == 'create' else MovimientoInventarioSerializer

    def create(self, request, *args, **kwargs):
        datos = MovimientoManualSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        [movimiento] = mover_stock(
            {d['variacion'].pk: d['cantidad']}, d['tipo'], d['motivo'],
            usuario=request.user, respetar_apartadas=True,
        )
        return Response(MovimientoInventarioSerializer(movimiento).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['Compras'])
class ProveedorViewSet(viewsets.ModelViewSet):
    queryset = Proveedor.objects.order_by('nombre')
    serializer_class = ProveedorSerializer
    permission_classes = [EsAdministrador]
    filterset_fields = ['activo']
    search_fields = ['nombre', 'nit', 'contacto', 'email']


@extend_schema(tags=['Compras'])
class CompraViewSet(viewsets.ModelViewSet):
    """Compras en borrador se editan y borran; recibir suma stock y recalcula el costo promedio."""
    serializer_class = CompraSerializer
    permission_classes = [EsAdministrador]
    filterset_class = CompraFiltro
    search_fields = ['proveedor__nombre', 'numero_factura']
    ordering = ['-fecha_compra', '-id']

    def get_queryset(self):
        return Compra.objects.select_related('proveedor').prefetch_related(
            Prefetch('detalles', queryset=DetalleCompra.objects.select_related('variacion').order_by('id'))
        )

    def _responder(self, compra):
        return Response(CompraSerializer(self.get_queryset().get(pk=compra.pk), context=self.get_serializer_context()).data)

    @extend_schema(request=RecibirCompraSerializer, responses=CompraSerializer,
                   summary="Recibir la compra (por defecto queda pagada hoy; pagada=false la deja por pagar)")
    @action(detail=True, methods=['post'])
    def recibir(self, request, pk=None):
        compra = self.get_object()
        datos = RecibirCompraSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        compra.recibir(request.user, pagar=d['pagada'], fecha_pago=d.get('fecha_pago'),
                       medio_pago=d.get('medio_pago', ''))
        return self._responder(compra)

    @extend_schema(request=PagarCompraSerializer, responses=CompraSerializer,
                   summary="Marcar como pagada una compra recibida a crédito")
    @action(detail=True, methods=['post'])
    def pagar(self, request, pk=None):
        compra = self.get_object()
        datos = PagarCompraSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        compra.pagar(request.user, fecha_pago=datos.validated_data.get('fecha_pago'),
                     medio_pago=datos.validated_data['medio_pago'])
        return self._responder(compra)

    @extend_schema(request=MotivoSerializer, responses=CompraSerializer)
    @action(detail=True, methods=['post'])
    def anular(self, request, pk=None):
        compra = self.get_object()
        datos = MotivoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        compra.anular(datos.validated_data['motivo'], request.user)
        return self._responder(compra)

    @extend_schema(request=EscanearCompraSerializer, summary="Agregar un producto a la compra con el lector",
                   responses={200: OpenApiTypes.OBJECT, 404: OpenApiResponse(description="codigo_no_encontrado")})
    @action(detail=True, methods=['post'])
    def escanear(self, request, pk=None):
        """
        Solo en borrador. Si la variación ya está en la compra suma la cantidad; si no, agrega la
        línea con el costo de su última compra recibida. Un código desconocido no cambia nada.
        """
        compra = self.get_object()
        datos = EscanearCompraSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        codigo, cantidad = datos.validated_data['codigo'], datos.validated_data['cantidad']
        if compra.estado != Compra.Estado.BORRADOR:
            raise serializers.ValidationError("Solo se escanea en compras en borrador.")
        variacion = buscar_por_codigo(codigo)
        if variacion is None:
            return codigo_no_encontrado(codigo)
        with transaction.atomic():
            compra = Compra.objects.select_for_update().get(pk=compra.pk)
            if compra.estado != Compra.Estado.BORRADOR:
                raise serializers.ValidationError("Solo se escanea en compras en borrador.")
            linea = DetalleCompra.objects.filter(compra=compra, variacion=variacion).first()
            if linea is None:
                linea = DetalleCompra(compra=compra, variacion=variacion, cantidad=cantidad,
                                      costo_unitario=ultimo_costo_compra(variacion))
            else:
                linea.cantidad = F('cantidad') + cantidad
            linea.save()
            linea.refresh_from_db()
        unidades = compra.detalles.aggregate(u=Sum('cantidad'))['u'] or 0
        compra.refresh_from_db(fields=['total'])
        return Response({
            'linea': DetalleCompraSerializer(linea).data,
            'producto': variacion.producto.nombre, 'color': variacion.color.nombre, 'talla': variacion.talla.nombre,
            'unidades_totales': unidades, 'lineas': compra.detalles.count(), 'total': f"{compra.total:.2f}",
        })

    @extend_schema(summary="PDF con una etiqueta por cada unidad de la compra recibida", request=None,
                   responses={(200, 'application/pdf'): OpenApiTypes.BINARY})
    @action(detail=True, methods=['get'])
    def etiquetas(self, request, pk=None):
        compra = self.get_object()
        if compra.estado != Compra.Estado.RECIBIDA:
            raise serializers.ValidationError("Las etiquetas de una compra se imprimen cuando ya está recibida.")
        detalles = (compra.detalles.select_related('variacion__producto', 'variacion__color', 'variacion__talla',
                                                   'variacion__descuento_aplicado').order_by('id'))
        variaciones = [d.variacion for d in detalles for _ in range(d.cantidad)]
        return respuesta_pdf(variaciones, f"etiquetas-compra-{compra.pk}.pdf")


@extend_schema(tags=['Devoluciones'])
class DevolucionViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                        viewsets.GenericViewSet):
    """Devoluciones y cambios: se registran y confirman en una sola petición."""
    serializer_class = DevolucionSerializer
    permission_classes = [EsPersonal]
    filterset_class = DevolucionFiltro
    search_fields = ['venta__nombre_cliente', 'motivo', 'saldo_a_favor__codigo']
    ordering = ['-fecha_creacion', '-id']

    def get_queryset(self):
        return Devolucion.objects.select_related('saldo_a_favor').prefetch_related(
            Prefetch('lineas', queryset=LineaDevolucion.objects.select_related(
                'detalle_venta__variacion__producto').order_by('id'))
        )


@extend_schema(tags=['Caja'])
class TurnoCajaViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                       viewsets.GenericViewSet):
    """
    Cada vendedor abre su turno (crear), registra retiros e ingresos y lo cierra
    con el efectivo contado. Cierre ciego: el vendedor no ve el esperado
    mientras el turno está abierto. El vendedor solo ve sus turnos.
    """
    permission_classes = [EsPersonal]
    filterset_class = TurnoFiltro
    ordering = ['-fecha_apertura', '-id']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return TurnoCaja.objects.none()  # Al generar la documentación no hay usuario
        qs = TurnoCaja.objects.select_related('usuario').prefetch_related(
            Prefetch('movimientos', queryset=MovimientoCaja.objects.select_related('usuario'))
        )
        return qs if es_administrador(self.request.user) else qs.filter(usuario=self.request.user)

    def get_serializer_class(self):
        return AbrirTurnoSerializer if self.action == 'create' else TurnoCajaSerializer

    def get_serializer_context(self):
        contexto = super().get_serializer_context()
        contexto['sin_resumen'] = self.action == 'list'
        return contexto

    def _responder(self, turno, codigo=status.HTTP_200_OK):
        turno = self.get_queryset().get(pk=turno.pk)
        return Response(TurnoCajaSerializer(turno, context=self.get_serializer_context()).data, status=codigo)

    @extend_schema(request=AbrirTurnoSerializer, responses={201: TurnoCajaSerializer}, summary="Abrir mi turno")
    def create(self, request, *args, **kwargs):
        datos = AbrirTurnoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        turno = TurnoCaja.abrir(request.user, datos.validated_data['efectivo_inicial'])
        return self._responder(turno, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: TurnoCajaSerializer, 404: None}, summary="Mi turno abierto")
    @action(detail=False, methods=['get'])
    def actual(self, request):
        turno = TurnoCaja.abierto_de(request.user)
        if turno is None:
            raise NotFound("No tienes un turno de caja abierto.")
        return self._responder(turno)

    @extend_schema(request=MovimientoCajaSerializer, responses=TurnoCajaSerializer,
                   summary="Registrar un retiro o un ingreso de efectivo")
    @action(detail=True, methods=['post'])
    def movimientos(self, request, pk=None):
        turno = self.get_object()
        datos = MovimientoCajaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        turno.registrar_movimiento(d['tipo'], d['monto'], d['motivo'], request.user)
        return self._responder(turno)

    @extend_schema(request=CerrarTurnoSerializer, responses=TurnoCajaSerializer,
                   summary="Cerrar el turno con el efectivo contado")
    @action(detail=True, methods=['post'])
    def cerrar(self, request, pk=None):
        turno = self.get_object()
        datos = CerrarTurnoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        turno.cerrar(datos.validated_data['efectivo_contado'], datos.validated_data['nota'], request.user)
        return self._responder(turno)


# ---------- Gastos (solo administradores) ----------

@extend_schema(tags=['Gastos'])
class CategoriaGastoViewSet(viewsets.ModelViewSet):
    """Categorías de gasto. Una categoría con gastos no se borra: se desactiva."""
    serializer_class = CategoriaGastoSerializer
    permission_classes = [EsAdministrador]
    queryset = CategoriaGasto.objects.all()
    filterset_fields = ['activa', 'es_nomina']
    search_fields = ['nombre']
    ordering = ['nombre']


@extend_schema(tags=['Gastos'])
class GastoViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                   mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """
    Gastos del negocio. No se borran: POST gastos/{id}/anular/ con un motivo.
    Filtros: ?desde=&hasta= (fecha del gasto), ?categoria=, ?medio_pago=, ?anulado=.
    El comprobante se envía como archivo (multipart/form-data).
    """
    serializer_class = GastoSerializer
    permission_classes = [EsAdministrador]
    filterset_class = GastoFiltro
    search_fields = ['descripcion', 'proveedor__nombre']
    ordering_fields = ['fecha', 'valor']
    ordering = ['-fecha', '-id']
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        return Gasto.objects.select_related('categoria', 'proveedor', 'registrado_por', 'anulado_por')

    def perform_create(self, serializer):
        serializer.save(registrado_por=self.request.user)

    @extend_schema(request=MotivoSerializer, responses=GastoSerializer, summary="Anular un gasto")
    @action(detail=True, methods=['post'])
    def anular(self, request, pk=None):
        gasto = self.get_object()
        datos = MotivoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        gasto.anular(datos.validated_data['motivo'], request.user)
        return Response(GastoSerializer(self.get_queryset().get(pk=gasto.pk),
                                        context=self.get_serializer_context()).data)
