"""
Catálogo: versión pública (sin costos), para vendedores (sin costos) y para
administradores (con costos y desglose).

Para evitar consultas N+1, la vista llama a `preparar_variaciones` con las
variaciones de la página: deja calculadas las unidades apartadas y la unidad
de redondeo de todas a la vez.
"""

from decimal import Decimal

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from productos.models import (
    Categoria, Color, Descuento, ImagenProducto, Producto, Talla, Variacion, unidades_apartadas,
)
from productos.models.configuracion import unidad_redondeo_actual
from productos.models.variacion import es_opcion_unica
from productos.api.permisos import es_administrador

from .base import ValidarModeloMixin, montos_a_texto


def preparar_variaciones(variaciones):
    """Calcula en bloque las unidades disponibles y la unidad de redondeo."""
    variaciones = [v for v in variaciones if v.pk]
    if not variaciones:
        return
    unidad = unidad_redondeo_actual()
    apartadas = unidades_apartadas([v.pk for v in variaciones])
    for v in variaciones:
        v._cache_unidad_redondeo = unidad
        v._disponibles = max(v.stock - apartadas.get(v.pk, 0), 0)


def disponibles(variacion):
    valor = getattr(variacion, '_disponibles', None)
    return variacion.disponibles if valor is None else valor


# ---------- Catálogos simples ----------

class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ['id', 'nombre', 'slug', 'activa']


class ColorSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Color
        fields = ['id', 'nombre', 'codigo_hex']


class TallaSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Talla
        fields = ['id', 'nombre']


class DescuentoSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    vigente = serializers.SerializerMethodField()

    class Meta:
        model = Descuento
        fields = ['id', 'nombre', 'tipo', 'valor', 'fecha_inicio', 'fecha_fin', 'activo', 'vigente']

    def get_vigente(self, obj) -> bool:
        return obj.esta_activo()


class ImagenSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImagenProducto
        fields = ['id', 'imagen', 'principal']


class ImagenAdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImagenProducto
        fields = ['id', 'producto', 'imagen', 'principal']

    def validate(self, attrs):
        producto = attrs.get('producto', getattr(self.instance, 'producto', None))
        principal = attrs.get('principal', getattr(self.instance, 'principal', False))
        if principal and producto is not None:
            otras = ImagenProducto.objects.filter(producto=producto, principal=True)
            if self.instance is not None:
                otras = otras.exclude(pk=self.instance.pk)
            if otras.exists():
                raise serializers.ValidationError({'principal': "Este producto ya tiene una imagen principal."})
        return attrs


# ---------- Variaciones ----------

class DescuentoPublicoSerializer(serializers.Serializer):
    nombre = serializers.CharField()
    tipo = serializers.CharField()
    valor = serializers.DecimalField(max_digits=10, decimal_places=2)


class VariacionPublicaSerializer(serializers.ModelSerializer):
    """Lo que ve cualquiera: sin costos ni márgenes."""
    color = ColorSerializer(read_only=True)
    talla = TallaSerializer(read_only=True)
    precio_antes_descuento = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True,
        help_text="Lo que pagaría el cliente sin descuento (con IVA si aplica), para el precio tachado",
    )
    precio_final = serializers.DecimalField(
        source='precio_final_calculado', max_digits=12, decimal_places=2, read_only=True,
        help_text="Lo que paga el cliente: con el descuento vigente y con IVA si aplica",
    )
    descuento = serializers.SerializerMethodField()
    disponibles = serializers.SerializerMethodField()

    class Meta:
        model = Variacion
        fields = ['id', 'sku', 'color', 'talla', 'precio_antes_descuento', 'precio_final', 'descuento',
                  'disponibles']

    def get_descuento(self, obj) -> dict | None:
        d = obj.descuento_aplicado
        if d is None or not d.esta_activo():
            return None
        return DescuentoPublicoSerializer(d).data

    def get_disponibles(self, obj) -> int:
        return disponibles(obj)


class ProductoMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Producto
        fields = ['id', 'nombre']


class VariacionPersonalSerializer(VariacionPublicaSerializer):
    """Para vendedores: identificación y stock, sin costos."""
    producto = ProductoMiniSerializer(read_only=True)

    class Meta(VariacionPublicaSerializer.Meta):
        fields = ['id', 'producto', 'sku', 'codigo_barras', 'color', 'talla',
                  'precio_antes_descuento', 'precio_final', 'descuento', 'stock', 'disponibles']


class VariacionAdminSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    """Para administradores: costos, márgenes y desglose. El stock solo se fija al crear."""
    precio_final = serializers.DecimalField(
        source='precio_final_calculado', max_digits=12, decimal_places=2, read_only=True,
        help_text="Lo que paga el cliente: (precio sin IVA - descuento) + IVA si aplica, redondeado",
    )
    precio_antes_descuento = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True,
        help_text="Lo que pagaría el cliente sin descuento (con IVA si aplica)",
    )
    aplica_iva = serializers.BooleanField(
        read_only=True, help_text="Casilla del producto: se cambia en /productos/",
    )
    margen_real_porcentaje = serializers.DecimalField(max_digits=7, decimal_places=2, read_only=True)
    disponibles = serializers.SerializerMethodField()
    costo_venta_unitario = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    desglose = serializers.SerializerMethodField()
    producto_nombre = serializers.CharField(source='producto.nombre', read_only=True)
    color_nombre = serializers.CharField(source='color.nombre', read_only=True)
    talla_nombre = serializers.CharField(source='talla.nombre', read_only=True)

    class Meta:
        model = Variacion
        fields = [
            'id', 'producto', 'producto_nombre', 'color', 'color_nombre', 'talla', 'talla_nombre', 'sku', 'codigo_barras', 'stock', 'disponibles',
            'precio_compra', 'costo_fijo_unitario', 'costo_promedio', 'costo_venta_unitario',
            'porcentaje_ganancia', 'aplica_iva', 'iva_porcentaje', 'descuento_aplicado',
            'precio_venta_sin_iva', 'precio_antes_descuento', 'precio_final', 'margen_real_porcentaje',
            'desglose',
            'fecha_creacion', 'fecha_actualizacion',
        ]
        read_only_fields = ['costo_promedio', 'precio_venta_sin_iva', 'fecha_creacion', 'fecha_actualizacion']
        extra_kwargs = {
            'sku': {'required': False, 'allow_blank': True, 'validators': []},
            'codigo_barras': {'validators': []},
            'stock': {'required': False},
        }

    def get_disponibles(self, obj) -> int:
        return disponibles(obj)

    def get_desglose(self, obj) -> dict:
        return montos_a_texto(obj.desglose_completo)

    def validate_sku(self, valor):
        valor = (valor or '').strip().upper()
        if valor:
            otras = Variacion.objects.filter(sku=valor)
            if self.instance is not None:
                otras = otras.exclude(pk=self.instance.pk)
            if otras.exists():
                raise serializers.ValidationError("Ya existe una variación con ese SKU.")
        return valor

    def validate_codigo_barras(self, valor):
        valor = (valor or '').strip() or None
        if valor:
            otras = Variacion.objects.filter(codigo_barras=valor)
            if self.instance is not None:
                otras = otras.exclude(pk=self.instance.pk)
            if otras.exists():
                raise serializers.ValidationError("Ya existe una variación con ese código de barras.")
        return valor

    def validate_stock(self, valor):
        if self.instance is not None and valor != self.instance.stock:
            raise serializers.ValidationError(
                "El stock no se edita directamente: registra una entrada o un ajuste de inventario."
            )
        return valor

    def create(self, validated_data):
        variacion = Variacion(**validated_data)
        variacion._usuario_cambio = self.context['request'].user
        variacion.save()
        return variacion

    def update(self, instance, validated_data):
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance._usuario_cambio = self.context['request'].user
        instance.save()
        return instance


# ---------- Productos ----------

class ProductoListaSerializer(serializers.ModelSerializer):
    categoria = CategoriaSerializer(read_only=True)
    precio_desde = serializers.SerializerMethodField(help_text="Precio más bajo al cliente (con IVA si aplica) entre las variaciones")
    disponible = serializers.SerializerMethodField()
    es_nuevo = serializers.BooleanField(read_only=True)
    imagen_principal = serializers.SerializerMethodField()
    tiene_opciones = serializers.SerializerMethodField(
        help_text="Falso si todas las variaciones son color Única y talla Única: el front oculta los selectores",
    )
    # Solo los recibe el administrador: el público solo ve productos activos y no decide el IVA.
    activo = serializers.BooleanField(read_only=True, required=False,
                                     help_text="Solo llega a administradores (el esquema lo marca obligatorio por ser de solo lectura).")
    aplica_iva = serializers.BooleanField(read_only=True, required=False,
                                         help_text="Solo llega a administradores (el esquema lo marca obligatorio por ser de solo lectura).")

    CAMPOS_ADMIN = ('activo', 'aplica_iva')

    class Meta:
        model = Producto
        fields = ['id', 'nombre', 'categoria', 'precio_desde', 'disponible', 'es_nuevo',
                  'es_destacado', 'tiene_opciones', 'imagen_principal', 'activo', 'aplica_iva']

    def to_representation(self, obj):
        datos = super().to_representation(obj)
        peticion = self.context.get('request')
        if not es_administrador(getattr(peticion, 'user', None)):
            for campo in self.CAMPOS_ADMIN:
                datos.pop(campo, None)
        return datos

    def get_tiene_opciones(self, obj) -> bool:
        return any(
            not (es_opcion_unica(v.color.nombre) and es_opcion_unica(v.talla.nombre))
            for v in obj.variaciones.all()
        )

    def get_precio_desde(self, obj) -> str | None:
        """Precio de la variación disponible más barata (o de la más barata si no hay disponibles)."""
        variaciones = list(obj.variaciones.all())
        con_unidades = [v for v in variaciones if disponibles(v) > 0] or variaciones
        precios = [v.precio_final_calculado for v in con_unidades]
        return f"{min(precios):.2f}" if precios else None

    def get_disponible(self, obj) -> bool:
        return any(disponibles(v) > 0 for v in obj.variaciones.all())

    def get_imagen_principal(self, obj) -> str | None:
        imagenes = list(obj.imagenes.all())
        if not imagenes:
            return None
        principal = next((i for i in imagenes if i.principal), imagenes[0])
        return ImagenSerializer(principal, context=self.context).data['imagen']


class ProductoDetalleSerializer(ProductoListaSerializer):
    imagenes = ImagenSerializer(many=True, read_only=True)
    variaciones = VariacionPublicaSerializer(many=True, read_only=True)

    class Meta(ProductoListaSerializer.Meta):
        fields = ProductoListaSerializer.Meta.fields + ['descripcion', 'imagenes', 'variaciones']


class ProductoEscrituraSerializer(serializers.ModelSerializer):
    """
    El administrador crea y edita productos; las variaciones van por /variaciones/.
    Es el único lugar de la API donde se decide si un producto lleva IVA.
    """
    class Meta:
        model = Producto
        fields = ['id', 'nombre', 'descripcion', 'categoria', 'activo', 'es_destacado', 'aplica_iva']
        # Siempre marcada si no llega: en un formulario, una casilla ausente contaría como
        # desmarcada. En una edición parcial (PATCH) no se toca.
        extra_kwargs = {'aplica_iva': {'default': True}}

    def update(self, instance, validated_data):
        instance._usuario_cambio = self.context['request'].user  # Para el historial de precios
        return super().update(instance, validated_data)



# ---------- Inventario más rápido (etapa 7) ----------

class StockCombinacionSerializer(serializers.Serializer):
    color = serializers.PrimaryKeyRelatedField(queryset=Color.objects.all())
    talla = serializers.PrimaryKeyRelatedField(queryset=Talla.objects.all())
    stock = serializers.IntegerField(min_value=0)


@extend_schema_field({
    'oneOf': [
        {'type': 'integer', 'minimum': 0},
        {'type': 'array', 'items': {'type': 'object', 'required': ['color', 'talla', 'stock'], 'properties': {
            'color': {'type': 'integer'}, 'talla': {'type': 'integer'}, 'stock': {'type': 'integer', 'minimum': 0}}}},
    ],
})
class StockInicialField(serializers.Field):
    """Un número para todas las combinaciones o una lista [{color, talla, stock}]."""

    def to_internal_value(self, datos):
        if isinstance(datos, list):
            lista = StockCombinacionSerializer(data=datos, many=True)
            lista.is_valid(raise_exception=True)
            return {(d['color'].pk, d['talla'].pk): d['stock'] for d in lista.validated_data}
        numero = serializers.IntegerField(min_value=0).run_validation(datos)
        return numero

    def to_representation(self, valor):
        return valor


class GenerarVariacionesSerializer(serializers.Serializer):
    colores = serializers.PrimaryKeyRelatedField(queryset=Color.objects.all(), many=True, allow_empty=False)
    tallas = serializers.PrimaryKeyRelatedField(queryset=Talla.objects.all(), many=True, allow_empty=False)
    costo = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0,
                                     help_text="Precio de compra por unidad, SIN IVA")
    costo_fijo_unitario = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False)
    porcentaje_ganancia = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=0, max_value=Decimal('99.99'), required=False,
        help_text="Si no llega, usa el margen por defecto de la configuración",
    )
    stock_inicial = StockInicialField(
        required=False, help_text="Un número para todas las combinaciones, o [{color, talla, stock}]",
    )

    def validate(self, datos):
        if len(datos['colores']) * len(datos['tallas']) > 200:
            raise serializers.ValidationError("Se pueden generar máximo 200 combinaciones a la vez.")
        stock = datos.get('stock_inicial')
        if isinstance(stock, dict):
            validas = {(c.pk, t.pk) for c in datos['colores'] for t in datos['tallas']}
            sobrantes = set(stock) - validas
            if sobrantes:
                raise serializers.ValidationError(
                    {'stock_inicial': "Hay combinaciones de color y talla que no están en las listas."})
        return datos


class EtiquetaSerializer(serializers.Serializer):
    variacion = serializers.PrimaryKeyRelatedField(
        queryset=Variacion.objects.select_related('producto', 'color', 'talla', 'descuento_aplicado'))
    copias = serializers.IntegerField(min_value=1, max_value=500, default=1)
