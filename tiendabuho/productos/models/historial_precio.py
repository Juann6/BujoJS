# models/historial_precio.py
from django.db import models
from django.conf import settings
from .variacion import Variacion

class HistorialPrecio(models.Model):
    TIPO_CAMBIO = [
        ('compra', 'Cambio de costo (compra o costos fijos)'),
        ('venta', 'Cambio de precio de venta (ganancia, IVA o descuento)'),
        ('ambos', 'Cambio de costo y de precio de venta'),
    ]
    
    variacion = models.ForeignKey(
        Variacion,
        on_delete=models.CASCADE,
        related_name='historial_precios'
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    fecha_cambio = models.DateTimeField(auto_now_add=True)
    tipo_cambio = models.CharField(max_length=10, choices=TIPO_CAMBIO)
    
    # Precios anteriores
    precio_compra_anterior = models.DecimalField(max_digits=12, decimal_places=2)
    # Precio de venta = precio final al cliente (con descuento e IVA, redondeado)
    precio_venta_anterior = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="Precio final al cliente (con descuento e IVA)"
    )
    
    # Precios nuevos
    precio_compra_nuevo = models.DecimalField(max_digits=12, decimal_places=2)
    precio_venta_nuevo = models.DecimalField(
        max_digits=12, decimal_places=2,
        help_text="Precio final al cliente (con descuento e IVA)"
    )
    
    # Costos fijos y % de ganancia. Vacíos en los registros anteriores a estos campos.
    costo_fijo_anterior = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    costo_fijo_nuevo = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    porcentaje_ganancia_anterior = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    porcentaje_ganancia_nuevo = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    # Información adicional
    razon_cambio = models.TextField(blank=True, null=True)
    aplico_sugerencia = models.BooleanField(default=False)
    
    class Meta:
        verbose_name = "Historial de Precio"
        verbose_name_plural = "Historial de Precios"
        ordering = ['-fecha_cambio']
    
    @property
    def delta_compra(self):
        return self.precio_compra_nuevo - self.precio_compra_anterior
    
    @property
    def delta_venta(self):
        return self.precio_venta_nuevo - self.precio_venta_anterior
    
    @property
    def variacion_porcentaje_compra(self):
        if self.precio_compra_anterior > 0:
            return (self.delta_compra / self.precio_compra_anterior) * 100
        return 0
    
    def __str__(self):
        return f"Historial {self.variacion} - {self.fecha_cambio.strftime('%Y-%m-%d')}"