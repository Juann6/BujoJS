"""Inventario, compras, devoluciones y caja."""
from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from productos.models import (
    Compra, DetalleCompra, Devolucion, LineaDevolucion, MovimientoCaja, MovimientoInventario,
    Proveedor, TurnoCaja, mover_stock,
)
from productos.serializers.operacion import (
    AbrirTurnoSerializer, CerrarTurnoSerializer, CompraSerializer, DevolucionSerializer,
    MovimientoCajaSerializer, MovimientoInventarioSerializer, MovimientoManualSerializer,
    ProveedorSerializer, TurnoCajaSerializer,
)
from productos.serializers.ventas import MotivoSerializer

from ..filtros import CompraFiltro, DevolucionFiltro, MovimientoFiltro, TurnoFiltro
from ..permisos import EsAdministrador, EsPersonal, es_administrador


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

    @extend_schema(request=None, responses=CompraSerializer)
    @action(detail=True, methods=['post'])
    def recibir(self, request, pk=None):
        compra = self.get_object()
        compra.recibir(request.user)
        return self._responder(compra)

    @extend_schema(request=MotivoSerializer, responses=CompraSerializer)
    @action(detail=True, methods=['post'])
    def anular(self, request, pk=None):
        compra = self.get_object()
        datos = MotivoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        compra.anular(datos.validated_data['motivo'], request.user)
        return self._responder(compra)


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
            return Response({'detail': "No tienes un turno de caja abierto."}, status=status.HTTP_404_NOT_FOUND)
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
