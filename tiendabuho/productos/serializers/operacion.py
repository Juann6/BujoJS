"""Inventario, compras, devoluciones y caja."""
from django.db import transaction
from rest_framework import serializers

from productos.models import (
    MEDIOS_PAGO_EGRESO, CategoriaGasto, Compra, DetalleCompra, Devolucion, Gasto, LineaDevolucion,
    MovimientoCaja, MovimientoInventario, Proveedor, TurnoCaja,
)

from ..api.permisos import es_administrador
from .base import ValidarModeloMixin, montos_a_texto


# ---------- Inventario ----------

class MovimientoInventarioSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source='variacion.sku', read_only=True)
    usuario = serializers.CharField(source='usuario.username', read_only=True, default=None)

    class Meta:
        model = MovimientoInventario
        fields = ['id', 'variacion', 'sku', 'tipo', 'cantidad', 'stock_anterior', 'stock_nuevo',
                  'motivo', 'usuario', 'venta', 'compra', 'devolucion', 'fecha']
        read_only_fields = fields


class MovimientoManualSerializer(serializers.ModelSerializer):
    """Entradas y ajustes manuales; ventas, compras y devoluciones los crea el sistema."""
    tipo = serializers.ChoiceField(choices=[MovimientoInventario.Tipo.ENTRADA, MovimientoInventario.Tipo.AJUSTE])

    class Meta:
        model = MovimientoInventario
        fields = ['variacion', 'tipo', 'cantidad', 'motivo']
        extra_kwargs = {'cantidad': {'help_text': "Entrada: positiva. Ajuste: positiva suma, negativa resta."}}

    def validate(self, attrs):
        cantidad = attrs['cantidad']
        if cantidad == 0:
            raise serializers.ValidationError({'cantidad': "La cantidad no puede ser 0."})
        if attrs['tipo'] == MovimientoInventario.Tipo.ENTRADA and cantidad < 0:
            raise serializers.ValidationError({'cantidad': "Una entrada debe ser positiva; para restar usa un ajuste."})
        if not attrs['motivo'].strip():
            raise serializers.ValidationError({'motivo': "Indica el motivo."})
        return attrs


# ---------- Proveedores y compras ----------

class ProveedorSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = Proveedor
        fields = ['id', 'nombre', 'nit', 'contacto', 'telefono', 'email', 'direccion', 'activo', 'notas']
        extra_kwargs = {'nit': {'validators': []}}

    def validate_nit(self, valor):
        valor = (valor or '').strip() or None
        if valor:
            otros = Proveedor.objects.filter(nit=valor)
            if self.instance is not None:
                otros = otros.exclude(pk=self.instance.pk)
            if otros.exists():
                raise serializers.ValidationError("Ya existe un proveedor con ese NIT.")
        return valor


class DetalleCompraSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source='variacion.sku', read_only=True)
    subtotal = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = DetalleCompra
        fields = ['id', 'variacion', 'sku', 'cantidad', 'costo_unitario', 'subtotal']
        read_only_fields = ['id']


class EscanearCompraSerializer(serializers.Serializer):
    codigo = serializers.CharField(max_length=64, help_text="Código de barras o SKU leído")
    cantidad = serializers.IntegerField(min_value=1, max_value=10000, default=1)


class CompraSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    """
    Los productos (`detalles`) se envían completos al crear o al editar un
    borrador: la lista nueva reemplaza la anterior. Costos SIN IVA.
    """
    detalles = DetalleCompraSerializer(many=True)
    por_pagar = serializers.BooleanField(read_only=True, help_text="Recibida y sin pagar (cuenta por pagar).")

    class Meta:
        model = Compra
        fields = ['id', 'proveedor', 'estado', 'numero_factura', 'fecha_compra', 'total', 'notas',
                  'detalles', 'creada_por', 'fecha_recepcion', 'recibida_por',
                  'fecha_limite_pago', 'fecha_pago', 'medio_pago', 'pagada_por', 'por_pagar',
                  'motivo_anulacion', 'fecha_anulacion', 'anulada_por']
        read_only_fields = ['estado', 'total', 'creada_por', 'fecha_recepcion', 'recibida_por',
                            'fecha_pago', 'medio_pago', 'pagada_por', 'por_pagar',
                            'motivo_anulacion', 'fecha_anulacion', 'anulada_por']

    def validate_detalles(self, detalles):
        vistas = set()
        for d in detalles:
            if d['variacion'].pk in vistas:
                raise serializers.ValidationError(f"{d['variacion']} está repetida; suma las cantidades.")
            vistas.add(d['variacion'].pk)
        return detalles

    def validate(self, attrs):
        if self.instance is not None and not self.instance.es_editable:
            raise serializers.ValidationError("Solo se editan compras en borrador.")
        return super().validate(attrs)

    def _guardar_detalles(self, compra, detalles):
        compra.detalles.all().delete()
        for d in detalles:
            DetalleCompra.objects.create(compra=compra, **d)
        compra.refresh_from_db()

    def create(self, datos):
        detalles = datos.pop('detalles')
        with transaction.atomic():
            compra = Compra.objects.create(creada_por=self.context['request'].user, **datos)
            self._guardar_detalles(compra, detalles)
        return compra

    def update(self, compra, datos):
        detalles = datos.pop('detalles', None)
        with transaction.atomic():
            for campo, valor in datos.items():
                setattr(compra, campo, valor)
            compra.save()
            if detalles is not None:
                self._guardar_detalles(compra, detalles)
        return compra


# ---------- Devoluciones y cambios ----------

class LineaDevolucionSerializer(serializers.ModelSerializer):
    producto = serializers.CharField(source='detalle_venta.variacion.producto.nombre', read_only=True)
    sku = serializers.CharField(source='detalle_venta.variacion.sku', read_only=True)

    class Meta:
        model = LineaDevolucion
        fields = ['id', 'detalle_venta', 'producto', 'sku', 'cantidad', 'reingresa_stock', 'precio_unitario']
        read_only_fields = ['id', 'precio_unitario']


class DevolucionSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    """
    Se crea y se confirma en una sola petición: si algo falla (plazo, cantidades,
    turno de caja para reembolsar en efectivo) no queda nada registrado.
    """
    lineas = LineaDevolucionSerializer(many=True)
    saldo_a_favor = serializers.CharField(source='saldo_a_favor.codigo', read_only=True, default=None)

    class Meta:
        model = Devolucion
        fields = ['id', 'venta', 'tipo', 'estado', 'motivo', 'forma_reembolso', 'metodo_reembolso',
                  'valor_total', 'saldo_a_favor', 'venta_nueva', 'lineas', 'turno',
                  'fecha_confirmacion', 'fecha_creacion']
        read_only_fields = ['estado', 'valor_total', 'saldo_a_favor', 'venta_nueva', 'turno',
                            'fecha_confirmacion', 'fecha_creacion']

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not attrs.get('lineas'):
            raise serializers.ValidationError({'lineas': "Elige al menos un producto."})
        for linea in attrs['lineas']:
            if linea['detalle_venta'].venta_id != attrs['venta'].pk:
                raise serializers.ValidationError(
                    {'lineas': f"El producto {linea['detalle_venta'].pk} no pertenece a la venta."}
                )
        return attrs

    def create(self, datos):
        lineas = datos.pop('lineas')
        usuario = self.context['request'].user
        with transaction.atomic():
            devolucion = Devolucion.objects.create(registrada_por=usuario, **datos)
            for linea in lineas:
                LineaDevolucion.objects.create(devolucion=devolucion, **linea)
            devolucion.confirmar(usuario)
        return devolucion


# ---------- Caja ----------

class MovimientoCajaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source='usuario.username', read_only=True, default=None)

    class Meta:
        model = MovimientoCaja
        fields = ['id', 'tipo', 'monto', 'motivo', 'usuario', 'fecha']
        read_only_fields = ['id', 'usuario', 'fecha']


class TurnoCajaSerializer(serializers.ModelSerializer):
    usuario = serializers.CharField(source='usuario.username', read_only=True)
    movimientos = MovimientoCajaSerializer(many=True, read_only=True)
    resumen = serializers.SerializerMethodField()

    class Meta:
        model = TurnoCaja
        fields = ['id', 'usuario', 'estado', 'efectivo_inicial', 'fecha_apertura', 'fecha_cierre',
                  'efectivo_contado', 'efectivo_esperado', 'diferencia', 'nota_cierre',
                  'movimientos', 'resumen']
        read_only_fields = fields

    def get_resumen(self, obj) -> dict | None:
        # Cierre ciego: mientras el turno está abierto, solo el administrador ve el esperado
        request = self.context.get('request')
        if obj.esta_abierto and not (request and es_administrador(request.user)):
            return None
        if self.context.get('sin_resumen'):
            return None  # En listas no se calcula (el cierre ya guarda esperado y diferencia)
        return montos_a_texto(obj.resumen())


class AbrirTurnoSerializer(serializers.Serializer):
    efectivo_inicial = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class CerrarTurnoSerializer(serializers.Serializer):
    efectivo_contado = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    nota = serializers.CharField(required=False, allow_blank=True, default='')


class RecibirCompraSerializer(serializers.Serializer):
    """Por defecto la compra queda pagada al recibirla, hoy."""
    pagada = serializers.BooleanField(default=True, help_text="false = a crédito: queda por pagar.")
    fecha_pago = serializers.DateField(required=False, help_text="Por defecto, hoy.")
    medio_pago = serializers.ChoiceField(choices=MEDIOS_PAGO_EGRESO, required=False, allow_blank=True)


class PagarCompraSerializer(serializers.Serializer):
    fecha_pago = serializers.DateField(required=False, help_text="Por defecto, hoy.")
    medio_pago = serializers.ChoiceField(choices=MEDIOS_PAGO_EGRESO)


# ---------- Gastos ----------

class CategoriaGastoSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    class Meta:
        model = CategoriaGasto
        fields = ['id', 'nombre', 'es_nomina', 'activa']


class GastoSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    categoria_nombre = serializers.CharField(source='categoria.nombre', read_only=True)
    es_nomina = serializers.BooleanField(source='categoria.es_nomina', read_only=True)
    proveedor_nombre = serializers.CharField(source='proveedor.nombre', read_only=True, default=None)
    registrado_por = serializers.CharField(source='registrado_por.username', read_only=True, default=None)
    anulado_por = serializers.CharField(source='anulado_por.username', read_only=True, default=None)

    class Meta:
        model = Gasto
        fields = ['id', 'fecha', 'categoria', 'categoria_nombre', 'es_nomina', 'descripcion', 'valor',
                  'medio_pago', 'proveedor', 'proveedor_nombre', 'comprobante', 'registrado_por',
                  'anulado', 'motivo_anulacion', 'fecha_anulacion', 'anulado_por',
                  'fecha_creacion', 'fecha_actualizacion']
        read_only_fields = ['anulado', 'motivo_anulacion', 'fecha_anulacion', 'fecha_creacion',
                            'fecha_actualizacion']

    def validate(self, attrs):
        if self.instance is not None and self.instance.anulado:
            raise serializers.ValidationError("Un gasto anulado no se puede cambiar.")
        return super().validate(attrs)
