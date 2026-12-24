"""Catálogo: lectura pública, cambios solo del administrador."""
from django.db import transaction
from django.db.models import Min, Prefetch, Q
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from productos.etiquetas import MAX_ETIQUETAS, ErrorEtiquetas, generar_pdf
from productos.models import Categoria, Color, Descuento, ImagenProducto, Producto, Talla, Variacion
from productos.models.configuracion import margen_por_defecto
from productos.serializers.catalogo import (
    CategoriaSerializer, ColorSerializer, DescuentoSerializer, EtiquetaSerializer,
    GenerarVariacionesSerializer, ImagenAdminSerializer, ProductoDetalleSerializer,
    ProductoEscrituraSerializer, ProductoListaSerializer, TallaSerializer, VariacionAdminSerializer,
    VariacionPersonalSerializer, preparar_variaciones,
)

from ..filtros import ProductoFiltro, VariacionFiltro
from ..permisos import (
    EsAdministrador, EsPersonal, LecturaPersonalEscrituraAdmin, LecturaPublicaEscrituraAdmin, es_administrador,
)


def respuesta_pdf(variaciones, nombre):
    """PDF de etiquetas; si no se puede armar (tamaño, cantidad), responde 400."""
    try:
        contenido = generar_pdf(variaciones)
    except ErrorEtiquetas as e:
        raise serializers.ValidationError(str(e))
    respuesta = HttpResponse(contenido, content_type='application/pdf')
    respuesta['Content-Disposition'] = f'inline; filename="{nombre}"'
    return respuesta


def codigo_no_encontrado(codigo):
    return Response({'detail': f"No hay ningún producto con el código «{codigo}».",
                     'codigo': 'codigo_no_encontrado', 'codigo_leido': codigo}, status=status.HTTP_404_NOT_FOUND)


def buscar_por_codigo(codigo, queryset=None):
    """Coincidencia exacta con el código de barras o el SKU, sin distinguir mayúsculas."""
    codigo = (codigo or '').strip()
    if not codigo:
        return None
    qs = queryset if queryset is not None else Variacion.objects.all()
    return qs.filter(Q(codigo_barras__iexact=codigo) | Q(sku__iexact=codigo)).first()


GENERAR_SIMULAR = OpenApiParameter('simular', bool, description="true = solo vista previa, no guarda nada")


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

    @extend_schema(request=GenerarVariacionesSerializer, responses=OpenApiTypes.OBJECT, parameters=[GENERAR_SIMULAR],
                   summary="Crear variaciones en bloque (todas las combinaciones color × talla)")
    @action(detail=True, methods=['post'], url_path='variaciones/generar', permission_classes=[EsAdministrador])
    def generar_variaciones(self, request, pk=None):
        """
        Crea las combinaciones color × talla que no existan y omite las que ya existen. El IVA lo
        decide el producto; el SKU y el código de barras se asignan solos. Todo o nada.
        Con ?simular=true devuelve lo que se crearía, sin guardar.
        """
        producto = self.get_object()
        datos = GenerarVariacionesSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        d = datos.validated_data
        simular = str(request.query_params.get('simular', '')).lower() in ('1', 'true', 'si', 'sí')
        stock = d.get('stock_inicial', 0)
        margen = d.get('porcentaje_ganancia')
        if margen is None:
            margen = margen_por_defecto()

        with transaction.atomic():
            # Bloquea el producto: dos peticiones iguales a la vez no crean combinaciones dobles
            Producto.objects.select_for_update().get(pk=producto.pk)
            existentes = {
                (c, t): sku for c, t, sku in producto.variaciones.values_list('color_id', 'talla_id', 'sku')
            }
            crear, omitidas = [], []
            for color in dict.fromkeys(d['colores']):
                for talla in dict.fromkeys(d['tallas']):
                    clave = (color.pk, talla.pk)
                    fila = {'color': color.pk, 'color_nombre': color.nombre,
                            'talla': talla.pk, 'talla_nombre': talla.nombre}
                    if clave in existentes:
                        omitidas.append({**fila, 'sku': existentes[clave]})
                    else:
                        crear.append({**fila, 'stock': stock.get(clave, 0) if isinstance(stock, dict) else stock})
            if simular:
                return Response({'simulado': True, 'crear': crear, 'omitidas': omitidas})

            creadas = []
            colores = {c.pk: c for c in d['colores']}
            tallas = {t.pk: t for t in d['tallas']}
            for fila in crear:
                v = Variacion(
                    producto=producto, color=colores[fila['color']], talla=tallas[fila['talla']],
                    stock=fila['stock'], precio_compra=d['costo'],
                    costo_fijo_unitario=d.get('costo_fijo_unitario') or 0, porcentaje_ganancia=margen,
                )
                v._usuario_cambio = request.user
                v.full_clean(exclude=['sku'])
                v.save()
                creadas.append(v.pk)

        variaciones = list(Variacion.objects.select_related('producto', 'color', 'talla', 'descuento_aplicado')
                           .filter(pk__in=creadas).order_by('id'))
        preparar_variaciones(variaciones)
        return Response({
            'simulado': False,
            'creadas': VariacionAdminSerializer(variaciones, many=True, context=self.get_serializer_context()).data,
            'omitidas': omitidas,
        }, status=status.HTTP_201_CREATED if creadas else status.HTTP_200_OK)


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

    @extend_schema(summary="Buscar una variación por código de barras o SKU (lector)",
                   responses={200: VariacionAdminSerializer, 404: OpenApiResponse(description="codigo_no_encontrado")})
    @action(detail=False, methods=['get'], url_path=r'por-codigo/(?P<codigo>.+)', permission_classes=[EsPersonal])
    def por_codigo(self, request, codigo=None):
        variacion = buscar_por_codigo(codigo, self.get_queryset())
        if variacion is None:
            return codigo_no_encontrado(codigo)
        preparar_variaciones([variacion])
        return Response(self.get_serializer(variacion).data)

    @extend_schema(request=EtiquetaSerializer(many=True), summary="PDF de etiquetas con código de barras",
                   responses={(200, 'application/pdf'): OpenApiTypes.BINARY})
    @action(detail=False, methods=['post'], permission_classes=[EsPersonal])
    def etiquetas(self, request):
        """Recibe [{variacion, copias}] y devuelve un PDF listo para imprimir."""
        datos = EtiquetaSerializer(data=request.data, many=True)
        datos.is_valid(raise_exception=True)
        if not datos.validated_data:
            raise serializers.ValidationError("Envía al menos una variación.")
        if sum(e['copias'] for e in datos.validated_data) > MAX_ETIQUETAS:
            raise serializers.ValidationError(f"Se pueden imprimir máximo {MAX_ETIQUETAS} etiquetas a la vez.")
        variaciones = [e['variacion'] for e in datos.validated_data for _ in range(e['copias'])]
        return respuesta_pdf(variaciones, "etiquetas.pdf")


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
