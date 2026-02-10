from django.db import models
from django.core.validators import MinValueValidator
from django.contrib.auth.models import User
from decimal import Decimal, ROUND_HALF_UP
from django.utils import timezone
from .producto import Producto
from .color import Color
from .talla import Talla
from .variacion import Variacion

# ========== OPCIONES FIJAS ==========
TIPO_ENVIO = [
    ('LOCAL', 'Local / Recogida'),
    ('ENVIO', 'Envío a domicilio'),
]
ESTADO_VENTA = [
    ('PENDIENTE', 'Pendiente'),
    ('CONFIRMADA', 'Confirmada'),
    ('ENVIADA', 'Enviada'),
    ('ENTREGADA', 'Entregada'),
    ('CANCELADA', 'Cancelada'),
]

# ========== MODELO CABEZA: VENTA ==========
class Venta(models.Model):
    # Datos del cliente
    nombre_cliente = models.CharField(max_length=150)
    contacto_cliente = models.CharField(
        max_length=150,
        blank=True,
        help_text="Teléfono o correo del cliente"
    )
    
    # Datos de la venta
    fecha_venta = models.DateTimeField(default=timezone.now)
    vendedor = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='ventas_realizadas',
        help_text="Usuario admin que realizó la venta"
    )
    estado = models.CharField(
        max_length=15,
        choices=ESTADO_VENTA,
        default='PENDIENTE'
    )
    tipo_envio = models.CharField(
        max_length=10,
        choices=TIPO_ENVIO,
        default='LOCAL'
    )
    
    # Campos calculados (se actualizan automáticamente)
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Suma de todos los detalles de la venta"
    )
    total_iva = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False
    )
    total_venta = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Total final de la venta (subtotal + IVA)"
    )
    
    # Notas opcionales
    notas = models.TextField(
        blank=True,
        help_text="Notas adicionales de la venta"
    )
    
    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"
        ordering = ['-fecha_venta']
    
    # ========== MÉTODOS ==========
    
    def _redondear(self, valor):
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    
    def calcular_totales(self):
        """Recalcula subtotal, IVA y total basado en los detalles"""
        detalles = self.detalles.all()
        
        subtotal = Decimal('0.00')
        total_iva = Decimal('0.00')
        
        for detalle in detalles:
            subtotal += detalle.precio_sin_iva * detalle.cantidad
            total_iva += detalle.iva_monto * detalle.cantidad
        
        self.subtotal = self._redondear(subtotal)
        self.total_iva = self._redondear(total_iva)
        self.total_venta = self._redondear(self.subtotal + self.total_iva)
    
    def save(self, *args, **kwargs):
        # Si ya existe, recalcula totales
        if self.pk:
            self.calcular_totales()
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"Venta #{self.pk} - {self.nombre_cliente} - {self.fecha_venta.strftime('%d/%m/%Y')}"


# ========== MODELO HIJO: DETALLE DE VENTA ==========
class DetalleVenta(models.Model):
    # Enlace a la venta padre
    venta = models.ForeignKey(
        Venta,
        on_delete=models.CASCADE,
        related_name='detalles'
    )
    
    # Enlace a la variación vendida (producto + color + talla)
    variacion = models.ForeignKey(
        Variacion,
        on_delete=models.PROTECT,
        related_name='detalles_venta'
    )
    
    # Cantidad vendida
    cantidad = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Cantidad de unidades vendidas"
    )
    
    # Precios CONGELADOS al momento de la venta
    # (si el precio cambia después, la venta mantiene el precio original)
    precio_sin_iva = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Precio sin IVA al momento de la venta"
    )
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Porcentaje de IVA al momento de la venta"
    )
    iva_monto = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Monto de IVA al momento de la venta"
    )
    precio_final = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Precio final por unidad al momento de la venta"
    )
    
    class Meta:
        verbose_name = "Detalle de Venta"
        verbose_name_plural = "Detalles de Venta"
    
    # ========== MÉTODOS ==========
    
    def _redondear(self, valor):
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    
    def _congelar_precios(self):
        """Copia los precios actuales de la variación al detalle"""
        self.precio_sin_iva = self.variacion.precio_venta_base
        self.iva_porcentaje = self.variacion.iva_porcentaje
        self.iva_monto = self.variacion.iva_monto
        self.precio_final = self.variacion.precio_final_calculado
    
    def _descontar_stock(self):
        """Descuenta la cantidad vendida del stock de la variación"""
        self.variacion.stock -= self.cantidad
        self.variacion.save()
    
    def _validar_stock(self):
        """Verifica que haya suficiente stock"""
        if self.variacion.stock < self.cantidad:
            raise ValueError(
                f"Stock insuficiente para {self.variacion}. "
                f"Disponible: {self.variacion.stock}, Solicitado: {self.cantidad}"
            )
    
    def save(self, *args, **kwargs):
        es_nuevo = self.pk is None  # Verificar si es un registro nuevo
        
        if es_nuevo:
            # Solo al crear: validar stock, congelar precios y descontar
            self._validar_stock()
            self._congelar_precios()
            super().save(*args, **kwargs)
            self._descontar_stock()
            
            # Recalcular totales de la venta padre
            self.venta.calcular_totales()
            self.venta.save()
        else:
            # Si se edita un detalle existente, solo guardar sin descontar nuevo stock
            super().save(*args, **kwargs)
            self.venta.calcular_totales()
            self.venta.save()
    
    def delete(self, *args, **kwargs):
        """Al eliminar un detalle, devuelve el stock"""
        self.variacion.stock += self.cantidad
        self.variacion.save()
        
        super().delete(*args, **kwargs)
        
        # Recalcular totales de la venta padre
        self.venta.calcular_totales()
        self.venta.save()
    
    def __str__(self):
        return f"{self.variacion} x{self.cantidad} - ${float(self.precio_final):,.0f}"