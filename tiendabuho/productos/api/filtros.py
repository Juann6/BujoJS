"""Filtros del catálogo y de las listas de operación."""
import django_filters
from django.db.models import Exists, F, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from productos.models import (
    Compra, DetalleVenta, Devolucion, Gasto, MovimientoInventario, Pago, Producto, TurnoCaja, Variacion, Venta,
)


class ProductoFiltro(django_filters.FilterSet):
    """
    ?categoria=3 o ?categoria_slug=camisetas, ?talla=2, ?color=5,
    ?precio_min=50000&precio_max=120000, ?destacado=true, ?disponible=true

    Talla, color y precio se aplican a la MISMA variación.
    """
    categoria = django_filters.NumberFilter(field_name='categoria_id')
    categoria_slug = django_filters.CharFilter(field_name='categoria__slug')
    talla = django_filters.NumberFilter(method='filtrar_variacion')
    color = django_filters.NumberFilter(method='filtrar_variacion')
    precio_min = django_filters.NumberFilter(method='filtrar_variacion')
    precio_max = django_filters.NumberFilter(method='filtrar_variacion')
    destacado = django_filters.BooleanFilter(field_name='es_destacado')
    disponible = django_filters.BooleanFilter(method='filtrar_variacion')

    class Meta:
        model = Producto
        fields = []

    def filtrar_variacion(self, queryset, nombre, valor):
        return queryset  # Se aplican juntos en filter_queryset

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        datos = self.form.cleaned_data
        condicion = Q()
        if datos.get('talla') is not None:
            condicion &= Q(talla_id=datos['talla'])
        if datos.get('color') is not None:
            condicion &= Q(color_id=datos['color'])
        if datos.get('precio_min') is not None:
            condicion &= Q(precio_final__gte=datos['precio_min'])
        if datos.get('precio_max') is not None:
            condicion &= Q(precio_final__lte=datos['precio_max'])
        variaciones = Variacion.objects.filter(producto=OuterRef('pk'))
        if datos.get('disponible'):
            # Disponibles = stock - unidades apartadas por pedidos en línea vigentes
            variaciones = variaciones.annotate(apartadas=Coalesce(Subquery(
                DetalleVenta.objects.filter(
                    variacion=OuterRef('pk'), venta__canal=Venta.Canal.ONLINE,
                    venta__estado=Venta.Estado.PENDIENTE_PAGO, venta__reserva_vence_en__gt=timezone.now(),
                ).values('variacion').annotate(t=Sum('cantidad')).values('t')
            ), 0)).filter(stock__gt=F('apartadas'))
        if condicion or datos.get('disponible'):
            queryset = queryset.filter(Exists(variaciones.filter(condicion)))
        return queryset


class VariacionFiltro(django_filters.FilterSet):
    class Meta:
        model = Variacion
        fields = {'producto': ['exact'], 'talla': ['exact'], 'color': ['exact'],
                  'sku': ['exact'], 'codigo_barras': ['exact']}


class FechasFiltro(django_filters.FilterSet):
    """?desde=2026-01-01&hasta=2026-01-31 (fechas incluidas)."""
    campo_fecha = None
    desde = django_filters.DateFilter(method='filtrar_desde')
    hasta = django_filters.DateFilter(method='filtrar_hasta')

    def filtrar_desde(self, queryset, nombre, valor):
        return queryset.filter(**{f'{self.campo_fecha}__date__gte': valor})

    def filtrar_hasta(self, queryset, nombre, valor):
        return queryset.filter(**{f'{self.campo_fecha}__date__lte': valor})


class VentaFiltro(FechasFiltro):
    campo_fecha = 'fecha_venta'

    class Meta:
        model = Venta
        fields = ['canal', 'origen', 'estado', 'vendedor', 'tipo_envio']


class PagoFiltro(FechasFiltro):
    campo_fecha = 'fecha_creacion'

    class Meta:
        model = Pago
        fields = ['estado', 'metodo', 'venta', 'turno']


class MovimientoFiltro(FechasFiltro):
    campo_fecha = 'fecha'

    class Meta:
        model = MovimientoInventario
        fields = ['tipo', 'variacion', 'venta', 'compra', 'devolucion']


class CompraFiltro(FechasFiltro):
    campo_fecha = 'fecha_creacion'
    por_pagar = django_filters.BooleanFilter(method='filtrar_por_pagar', label="Recibidas y sin pagar")

    class Meta:
        model = Compra
        fields = ['estado', 'proveedor']

    def filtrar_por_pagar(self, queryset, nombre, valor):
        condicion = {'estado': Compra.Estado.RECIBIDA, 'fecha_pago__isnull': True}
        return queryset.filter(**condicion) if valor else queryset.exclude(**condicion)


class GastoFiltro(django_filters.FilterSet):
    """?desde=2026-01-01&hasta=2026-01-31 (fecha del gasto, incluidas)."""
    desde = django_filters.DateFilter(field_name='fecha', lookup_expr='gte')
    hasta = django_filters.DateFilter(field_name='fecha', lookup_expr='lte')

    class Meta:
        model = Gasto
        fields = ['categoria', 'medio_pago', 'anulado', 'proveedor']


class DevolucionFiltro(FechasFiltro):
    campo_fecha = 'fecha_creacion'

    class Meta:
        model = Devolucion
        fields = ['tipo', 'estado', 'venta']


class TurnoFiltro(FechasFiltro):
    campo_fecha = 'fecha_apertura'

    class Meta:
        model = TurnoCaja
        fields = ['estado', 'usuario']
