"""
Ventas, pedidos en línea y pagos.

El front solo envía variación y cantidad: precios, IVA, descuentos y totales
los calcula siempre el servidor (cualquier precio enviado se ignora).
"""
from collections import OrderedDict
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from productos.models import DetalleVenta, Pago, SaldoAFavor, Variacion, Venta

from ..api.permisos import es_administrador
from .base import SinCamposDeImpuestoMixin, ValidarModeloMixin

MAX_PRODUCTOS_POR_PEDIDO = 50


class DetalleVentaSerializer(serializers.ModelSerializer):
    producto = serializers.CharField(source='variacion.producto.nombre', read_only=True)
    sku = serializers.CharField(source='variacion.sku', read_only=True)
    color = serializers.CharField(source='variacion.color.nombre', read_only=True)
    talla = serializers.CharField(source='variacion.talla.nombre', read_only=True)
    subtotal = serializers.SerializerMethodField()

    class Meta:
        model = DetalleVenta
        fields = ['id', 'variacion', 'producto', 'sku', 'color', 'talla', 'cantidad',
                  'precio_sin_iva', 'descuento_unitario', 'iva_porcentaje', 'iva_monto',
                  'precio_final', 'subtotal', 'costo_unitario']
        read_only_fields = fields

    def get_subtotal(self, obj) -> str:
        return f"{obj.precio_final * obj.cantidad:.2f}"

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        request = self.context.get('request')
        if not (request and es_administrador(request.user)):
            datos.pop('costo_unitario')  # Los costos solo los ve el administrador
        return datos


class PagoSerializer(serializers.ModelSerializer):
    saldo_a_favor = serializers.CharField(source='saldo_a_favor.codigo', read_only=True, default=None)

    class Meta:
        model = Pago
        fields = ['id', 'venta', 'metodo', 'monto', 'estado', 'referencia', 'saldo_a_favor',
                  'turno', 'fecha_creacion', 'fecha_confirmacion']
        read_only_fields = fields


class VentaSerializer(serializers.ModelSerializer):
    vendedor = serializers.CharField(source='vendedor.username', read_only=True, default=None)
    detalles = DetalleVentaSerializer(many=True, read_only=True)
    pagos = PagoSerializer(many=True, read_only=True)
    total_pagado = serializers.SerializerMethodField()
    saldo_pendiente = serializers.SerializerMethodField()

    class Meta:
        model = Venta
        fields = [
            'id', 'canal', 'estado', 'cliente', 'nombre_cliente', 'email_cliente', 'telefono_cliente',
            'vendedor', 'fecha_venta', 'tipo_envio', 'direccion_envio', 'ciudad_envio',
            'subtotal', 'total_iva', 'costo_envio', 'total_venta', 'total_pagado', 'saldo_pendiente',
            'reserva_vence_en', 'fecha_pago', 'motivo_cancelacion', 'fecha_cancelacion', 'notas',
            'detalles', 'pagos',
        ]
        read_only_fields = fields

    # Con los pagos ya cargados (prefetch), sin una consulta por venta
    @staticmethod
    def _pagado(obj):
        return sum((p.monto for p in obj.pagos.all() if p.estado == Pago.Estado.CONFIRMADO), Decimal('0.00'))

    def get_total_pagado(self, obj) -> str:
        return f"{self._pagado(obj):.2f}"

    def get_saldo_pendiente(self, obj) -> str:
        return f"{max(obj.total_venta - self._pagado(obj), Decimal('0.00')):.2f}"


class ProductoPedidoSerializer(serializers.Serializer):
    variacion = serializers.PrimaryKeyRelatedField(queryset=Variacion.objects.all())
    cantidad = serializers.IntegerField(min_value=1, max_value=1000)


def agrupar_productos(productos):
    """Suma cantidades de la misma variación y ordena por id (orden fijo de bloqueo)."""
    total = OrderedDict()
    for p in sorted(productos, key=lambda p: p['variacion'].pk):
        total[p['variacion']] = total.get(p['variacion'], 0) + p['cantidad']
    return total


class CrearVentaBase(SinCamposDeImpuestoMixin, ValidarModeloMixin, serializers.ModelSerializer):
    productos = ProductoPedidoSerializer(many=True, write_only=True)

    def validate_productos(self, valor):
        if len(valor) > MAX_PRODUCTOS_POR_PEDIDO:
            raise serializers.ValidationError(f"Máximo {MAX_PRODUCTOS_POR_PEDIDO} productos por pedido.")
        return valor

    def _crear_detalles(self, venta, productos):
        for variacion, cantidad in agrupar_productos(productos).items():
            DetalleVenta.objects.create(venta=venta, variacion=variacion, cantidad=cantidad)
        venta.refresh_from_db()

    def to_representation(self, instance):
        return VentaSerializer(instance, context=self.context).data


class PedidoEnLineaSerializer(CrearVentaBase):
    """Crear un pedido en línea: aparta las unidades y deja un pago pendiente."""
    metodo_pago = serializers.ChoiceField(
        choices=[Pago.Metodo.PASARELA, Pago.Metodo.TRANSFERENCIA], default=Pago.Metodo.PASARELA,
        write_only=True,
    )

    class Meta:
        model = Venta
        fields = ['nombre_cliente', 'email_cliente', 'telefono_cliente', 'tipo_envio',
                  'direccion_envio', 'ciudad_envio', 'notas', 'productos', 'metodo_pago']
        extra_kwargs = {'email_cliente': {'required': True, 'allow_blank': False},
                        'telefono_cliente': {'required': True, 'allow_blank': False}}

    def validate(self, attrs):
        attrs['canal'] = Venta.Canal.ONLINE
        return super().validate(attrs)

    def validate_productos(self, valor):
        valor = super().validate_productos(valor)
        if not valor:
            raise serializers.ValidationError("El pedido necesita al menos un producto.")
        return valor

    def create(self, datos):
        productos = datos.pop('productos')
        metodo = datos.pop('metodo_pago')
        usuario = self.context['request'].user
        with transaction.atomic():
            venta = Venta.objects.create(cliente=usuario if usuario.is_authenticated else None, **datos)
            self._crear_detalles(venta, productos)
            Pago.objects.create(venta=venta, metodo=metodo, monto=venta.total_venta,
                                registrado_por=usuario if usuario.is_authenticated else None)
        return venta


class VentaTiendaSerializer(CrearVentaBase):
    """Venta en tienda: queda abierta (no aparta unidades) hasta que se cobra."""
    nombre_cliente = serializers.CharField(max_length=150, default="Cliente de mostrador")
    productos = ProductoPedidoSerializer(many=True, write_only=True, required=False)

    class Meta:
        model = Venta
        fields = ['nombre_cliente', 'email_cliente', 'telefono_cliente', 'cliente', 'tipo_envio',
                  'direccion_envio', 'ciudad_envio', 'notas', 'productos']

    def validate(self, attrs):
        attrs['canal'] = Venta.Canal.TIENDA
        attrs['vendedor'] = self.context['request'].user
        return super().validate(attrs)

    def create(self, datos):
        productos = datos.pop('productos', [])
        with transaction.atomic():
            venta = Venta.objects.create(**datos)
            self._crear_detalles(venta, productos)
        return venta


class AgregarProductoSerializer(SinCamposDeImpuestoMixin, ProductoPedidoSerializer):
    pass


class CambiarCantidadSerializer(SinCamposDeImpuestoMixin, serializers.Serializer):
    cantidad = serializers.IntegerField(min_value=1, max_value=1000)


class RegistrarPagoSerializer(SinCamposDeImpuestoMixin, serializers.Serializer):
    metodo = serializers.ChoiceField(choices=[c for c in Pago.Metodo.choices if c[0] != Pago.Metodo.CAMBIO])
    monto = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.01'), required=False,
        help_text="Por defecto, el saldo pendiente de la venta.",
    )
    referencia = serializers.CharField(max_length=100, required=False, allow_blank=True)
    saldo_a_favor = serializers.SlugRelatedField(
        slug_field='codigo', queryset=SaldoAFavor.objects.all(), required=False, allow_null=True,
        help_text="Código del vale (solo con el método saldo a favor).",
    )
    confirmar = serializers.BooleanField(
        default=True, help_text="Confirmar el pago de inmediato (en tienda exige turno de caja abierto).",
    )


class MotivoSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=255)


class WebhookPagoSerializer(serializers.Serializer):
    referencia = serializers.CharField(max_length=100)
    estado = serializers.ChoiceField(choices=['APROBADO', 'RECHAZADO'])
    monto = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)


class SaldoAFavorSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaldoAFavor
        fields = ['codigo', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion']
        read_only_fields = fields
