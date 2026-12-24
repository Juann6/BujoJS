"""
Ventas, pedidos en línea y pagos.

El front solo envía variación y cantidad: precios, IVA, descuentos y totales
los calcula siempre el servidor (cualquier precio enviado se ignora).
"""
from collections import OrderedDict
from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from productos.models import ConfiguracionSistema, DetalleVenta, Pago, SaldoAFavor, Variacion, Venta
from productos.models.ventas import TIPO_ENVIO, mensaje_producto_inactivo

from ..api.permisos import es_administrador, es_personal
from .base import SinCamposDeImpuestoMixin, ValidarModeloMixin

MAX_PRODUCTOS_POR_PEDIDO = 50


class DetalleVentaSerializer(serializers.ModelSerializer):
    producto = serializers.CharField(source='variacion.producto.nombre', read_only=True)
    sku = serializers.CharField(source='variacion.sku', read_only=True)
    color = serializers.CharField(source='variacion.color.nombre', read_only=True)
    talla = serializers.CharField(source='variacion.talla.nombre', read_only=True)
    total_bruto = serializers.SerializerMethodField(
        help_text="Precio de la línea con IVA, antes del descuento manual (precio_final × cantidad).")
    subtotal = serializers.SerializerMethodField(
        help_text="Lo que paga el cliente por la línea: total_bruto − descuento_manual.")
    subtotal_sin_iva = serializers.SerializerMethodField(
        help_text="Valor real de la línea sin IVA, ya con el descuento manual.")
    precio_sin_iva_con_descuento = serializers.SerializerMethodField(
        help_text="Valor real de cada prenda sin IVA, ya con el descuento manual.")
    descuento_manual_por = serializers.CharField(
        source='descuento_manual_por.username', read_only=True, default=None)

    class Meta:
        model = DetalleVenta
        fields = ['id', 'variacion', 'producto', 'sku', 'color', 'talla', 'cantidad',
                  'precio_sin_iva', 'descuento_unitario', 'iva_porcentaje', 'iva_monto',
                  'precio_final', 'total_bruto', 'descuento_manual', 'descuento_manual_sin_iva',
                  'descuento_manual_motivo', 'descuento_manual_por', 'precio_sin_iva_con_descuento',
                  'subtotal_sin_iva', 'subtotal', 'costo_unitario']
        read_only_fields = fields

    def get_total_bruto(self, obj) -> str:
        return f"{obj.total_bruto:.2f}"

    def get_subtotal(self, obj) -> str:
        return f"{obj.total_linea:.2f}"

    def get_subtotal_sin_iva(self, obj) -> str:
        return f"{obj.subtotal_sin_iva:.2f}"

    def get_precio_sin_iva_con_descuento(self, obj) -> str:
        return f"{obj.precio_sin_iva_pagado_por_unidad():.2f}"

    def to_representation(self, instance):
        datos = super().to_representation(instance)
        request = self.context.get('request')
        usuario = request.user if request else None
        if not es_administrador(usuario):
            datos.pop('costo_unitario')  # Los costos solo los ve el administrador
        if not es_personal(usuario):
            # El cliente ve el descuento, pero no quién lo dio ni el motivo interno
            datos.pop('descuento_manual_motivo')
            datos.pop('descuento_manual_por')
        return datos


class PagoSerializer(serializers.ModelSerializer):
    saldo_a_favor = serializers.CharField(source='saldo_a_favor.codigo', read_only=True, default=None)

    class Meta:
        model = Pago
        fields = ['id', 'venta', 'metodo', 'monto', 'estado', 'referencia', 'url_pago', 'referencia_pasarela',
                  'saldo_a_favor', 'turno', 'fecha_creacion', 'fecha_confirmacion']
        read_only_fields = fields


class VentaSerializer(serializers.ModelSerializer):
    vendedor = serializers.CharField(source='vendedor.username', read_only=True, default=None)
    detalles = DetalleVentaSerializer(many=True, read_only=True)
    pagos = PagoSerializer(many=True, read_only=True)
    total_pagado = serializers.SerializerMethodField()
    saldo_pendiente = serializers.SerializerMethodField()
    envio_por_confirmar = serializers.BooleanField(
        read_only=True, help_text="Pedido en línea con envío cuyo costo aún no confirma la tienda: no se puede pagar.")
    mensaje_envio = serializers.CharField(
        read_only=True, help_text="Qué hacer para confirmar el envío (con el WhatsApp de la tienda). Vacío si no aplica.")

    class Meta:
        model = Venta
        fields = [
            'id', 'codigo', 'canal', 'origen', 'estado', 'cliente', 'nombre_cliente', 'email_cliente', 'telefono_cliente',
            'vendedor', 'fecha_venta', 'tipo_envio', 'direccion_envio', 'ciudad_envio',
            'subtotal', 'total_iva', 'costo_envio', 'costo_envio_confirmado', 'envio_por_confirmar',
            'mensaje_envio', 'total_venta', 'total_pagado', 'saldo_pendiente',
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
    variacion = serializers.PrimaryKeyRelatedField(queryset=Variacion.objects.select_related('producto'))
    cantidad = serializers.IntegerField(min_value=1, max_value=1000)

    def validate_variacion(self, variacion):
        if not variacion.producto.activo:
            raise serializers.ValidationError(mensaje_producto_inactivo(variacion))
        return variacion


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

    origen = serializers.ChoiceField(
        choices=[c for c in Venta.Origen.choices if c[0] != Venta.Origen.WEB],
        default=Venta.Origen.TIENDA_FISICA,
        help_text="Por dónde llegó la venta (la página web solo crea pedidos en línea).",
    )

    class Meta:
        model = Venta
        fields = ['nombre_cliente', 'email_cliente', 'telefono_cliente', 'cliente', 'origen', 'tipo_envio',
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
    """Cambia la cantidad, el descuento manual o ambos (envía al menos uno)."""
    cantidad = serializers.IntegerField(min_value=1, max_value=1000, required=False)
    descuento_manual = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.00'), required=False,
        help_text="Monto para toda la línea, con IVA. 0 quita el descuento. Solo en ventas abiertas de tienda.",
    )
    motivo = serializers.CharField(
        max_length=255, required=False, allow_blank=True,
        help_text="Obligatorio si el descuento es mayor que 0.",
    )

    def validate(self, attrs):
        if 'cantidad' not in attrs and 'descuento_manual' not in attrs:
            raise serializers.ValidationError("Envía la cantidad, el descuento manual o ambos.")
        if attrs.get('descuento_manual', Decimal('0')) > 0 and not attrs.get('motivo', '').strip():
            raise serializers.ValidationError({'motivo': "Indica el motivo del descuento."})
        return attrs


class FijarEnvioSerializer(SinCamposDeImpuestoMixin, serializers.Serializer):
    costo_envio = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal('0.00'),
        help_text="Costo del envío para la zona del cliente, sin IVA (0 = envío gratis).",
    )


class CambiarOrigenSerializer(SinCamposDeImpuestoMixin, serializers.Serializer):
    origen = serializers.ChoiceField(choices=[c for c in Venta.Origen.choices if c[0] != Venta.Origen.WEB])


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


# ---------- Tienda en línea: cotizar, consultar y pagar ----------

class CotizarSerializer(SinCamposDeImpuestoMixin, serializers.Serializer):
    productos = ProductoPedidoSerializer(many=True, allow_empty=False)
    tipo_envio = serializers.ChoiceField(choices=TIPO_ENVIO, default='LOCAL')

    def validate_productos(self, valor):
        if len(valor) > MAX_PRODUCTOS_POR_PEDIDO:
            raise serializers.ValidationError(f"Máximo {MAX_PRODUCTOS_POR_PEDIDO} productos por pedido.")
        return valor


class LineaCotizacionSerializer(serializers.Serializer):
    variacion = serializers.IntegerField()
    producto = serializers.CharField()
    color = serializers.CharField()
    talla = serializers.CharField()
    cantidad = serializers.IntegerField()
    precio_antes_descuento = serializers.DecimalField(max_digits=12, decimal_places=2)
    precio_final = serializers.DecimalField(max_digits=12, decimal_places=2)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2)
    disponibles = serializers.IntegerField()
    alcanza = serializers.BooleanField(help_text="¿Hay unidades suficientes para la cantidad pedida?")


class CotizacionSerializer(serializers.Serializer):
    lineas = LineaCotizacionSerializer(many=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, help_text="Productos (lo que paga el cliente).")
    tipo_envio = serializers.CharField()
    costo_envio = serializers.DecimalField(max_digits=12, decimal_places=2,
                                           help_text="Con envío a domicilio es el sugerido: se confirma por WhatsApp.")
    envio_por_confirmar = serializers.BooleanField()
    mensaje_envio = serializers.CharField()
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    todo_disponible = serializers.BooleanField()


class ConsultarPedidoSerializer(serializers.Serializer):
    referencia = serializers.CharField(max_length=20, help_text="Código del pedido (BUHO-XXXXXXXX).")
    correo = serializers.EmailField()


class PagarPedidoSerializer(serializers.Serializer):
    """Con sesión del dueño del pedido no hace falta nada; un invitado envía el código y su correo."""
    referencia = serializers.CharField(max_length=20, required=False, help_text="Código del pedido (invitados).")
    correo = serializers.EmailField(required=False, help_text="Correo del pedido (invitados).")


class CobroSerializer(serializers.Serializer):
    pedido = serializers.CharField(help_text="Código del pedido.")
    referencia = serializers.CharField(help_text="Referencia del pago en la tienda.")
    monto = serializers.DecimalField(max_digits=12, decimal_places=2)
    pasarela = serializers.CharField()
    url_pago = serializers.URLField(help_text="Lleva al cliente aquí para pagar.")


class ConfiguracionPublicaSerializer(serializers.Serializer):
    costo_envio_fijo = serializers.DecimalField(
        max_digits=12, decimal_places=2, help_text="Costo de envío sugerido; el real depende de la zona.")
    envio_gratis_desde = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    minutos_reserva = serializers.IntegerField()
    dias_devolucion = serializers.IntegerField()
    whatsapp_tienda = serializers.CharField()
    mensaje_envio = serializers.CharField()


class ConfiguracionCompletaSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    """Toda la configuración de la tienda (solo administradores)."""
    actualizado_por = serializers.CharField(source='actualizado_por.username', read_only=True, default=None)

    class Meta:
        model = ConfiguracionSistema
        exclude = ['id']
        read_only_fields = ['fecha_actualizacion']


class WebhookPagoSerializer(serializers.Serializer):
    referencia = serializers.CharField(max_length=100)
    estado = serializers.ChoiceField(choices=['APROBADO', 'RECHAZADO'])
    monto = serializers.DecimalField(max_digits=12, decimal_places=2, required=False)


class SaldoAFavorSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaldoAFavor
        fields = ['codigo', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion']
        read_only_fields = fields
