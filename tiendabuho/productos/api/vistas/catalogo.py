"""Catálogo: lectura pública, cambios solo del administrador."""
from django.db.models import Min, Prefetch
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from productos.models import Categoria, Color, Descuento, ImagenProducto, Producto, Talla, Variacion
from productos.serializers.catalogo import (
    CategoriaSerializer, ColorSerializer, DescuentoSerializer, ImagenAdminSerializer,
    ProductoDetalleSerializer, ProductoEscrituraSerializer, ProductoListaSerializer,
    TallaSerializer, VariacionAdminSerializer, VariacionPersonalSerializer, preparar_variaciones,
)

from ..filtros import ProductoFiltro, VariacionFiltro
from ..permisos import (
    EsAdministrador, LecturaPersonalEscrituraAdmin, LecturaPublicaEscrituraAdmin, es_administrador,
)


class PrepararVariacionesMixin:
    """Calcula disponibles y redondeo de toda la página en bloque (sin N+1)."""

    def variaciones_de(self, objetos):
        return objetos

    def paginate_queryset(self, queryset):
        pagina = super().paginate_queryset(queryset)
        preparar_variaciones(self.variaciones_de(pagina if pagina is not None else list(queryset)))
        return pagina

    def get_object(self):
        obj = super().get_object()
        preparar_variaciones(self.variaciones_de([obj]))
        return obj


@extend_schema(tags=['Catálogo'])
class CategoriaViewSet(viewsets.ModelViewSet):
    serializer_class = CategoriaSerializer
    permission_classes = [LecturaPublicaEscrituraAdmin]
    search_fields = ['nombre']
    filterset_fields = ['activa']

    def get_queryset(self):
        qs = Categoria.objects.order_by('nombre')
        return qs if es_administrador(self.request.user) else qs.filter(activa=True)


@extend_schema(tags=['Catálogo'])
class ColorViewSet(viewsets.ModelViewSet):
    queryset = Color.objects.order_by('nombre')
    serializer_class = ColorSerializer
    permission_classes = [LecturaPublicaEscrituraAdmin]
    search_fields = ['nombre']


@extend_schema(tags=['Catálogo'])
class TallaViewSet(viewsets.ModelViewSet):
    queryset = Talla.objects.order_by('nombre')
    serializer_class = TallaSerializer
    permission_classes = [LecturaPublicaEscrituraAdmin]


@extend_schema_view(
    list=extend_schema(summary="Catálogo de productos (filtros, búsqueda y orden por precio)"),
    retrieve=extend_schema(summary="Producto con descripción, imágenes y variaciones"),
)
@extend_schema(tags=['Catálogo'])
class ProductoViewSet(PrepararVariacionesMixin, viewsets.ModelViewSet):
    """
    Público: solo productos activos, sin costos ni márgenes.
    Búsqueda: ?search=camiseta. Orden: ?ordering=precio, -precio, nombre, -fecha_creacion.
    """
    permission_classes = [LecturaPublicaEscrituraAdmin]
    filterset_class = ProductoFiltro
    search_fields = ['nombre', 'descripcion', 'categoria__nombre']
    ordering_fields = ['nombre', 'fecha_creacion', 'precio']
    ordering = ['nombre']

    def get_queryset(self):
        variaciones = Variacion.objects.select_related('color', 'talla', 'descuento_aplicado')
        qs = (
            Producto.objects.select_related('categoria')
            .prefetch_related(Prefetch('variaciones', queryset=variaciones.order_by('id')), 'imagenes')
            .annotate(precio=Min('variaciones__precio_final'))
        )
        if not es_administrador(self.request.user):
            qs = qs.filter(activo=True)
        return qs

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return ProductoEscrituraSerializer
        if self.action == 'retrieve':
            return ProductoDetalleSerializer
        return ProductoListaSerializer

    def variaciones_de(self, objetos):
        return [v for p in objetos for v in p.variaciones.all()]


@extend_schema(tags=['Catálogo'])
class VariacionViewSet(PrepararVariacionesMixin, viewsets.ModelViewSet):
    """
    Vendedores: consulta por SKU o código de barras, sin costos.
    Administradores: costos, márgenes y desglose; crean y editan.
    """
    permission_classes = [LecturaPersonalEscrituraAdmin]
    filterset_class = VariacionFiltro
    search_fields = ['sku', 'codigo_barras', 'producto__nombre']
    ordering_fields = ['producto__nombre', 'sku', 'stock', 'precio_final']
    ordering = ['producto__nombre', 'id']

    def get_queryset(self):
        return Variacion.objects.select_related('producto', 'color', 'talla', 'descuento_aplicado')

    def get_serializer_class(self):
        if es_administrador(self.request.user):
            return VariacionAdminSerializer
        return VariacionPersonalSerializer


@extend_schema(tags=['Catálogo'])
class ImagenViewSet(viewsets.ModelViewSet):
    """Imágenes de productos (multipart/form-data)."""
    queryset = ImagenProducto.objects.select_related('producto').order_by('producto', '-principal', 'id')
    serializer_class = ImagenAdminSerializer
    permission_classes = [EsAdministrador]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ['producto']


@extend_schema(tags=['Catálogo'])
class DescuentoViewSet(viewsets.ModelViewSet):
    queryset = Descuento.objects.order_by('-fecha_inicio')
    serializer_class = DescuentoSerializer
    permission_classes = [EsAdministrador]
    filterset_fields = ['tipo', 'activo']
    search_fields = ['nombre']
