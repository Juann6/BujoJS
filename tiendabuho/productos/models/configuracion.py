from django.db import models
from decimal import Decimal

class ConfiguracionSistema(models.Model):
    """Configuración global del sistema (singleton)"""
    
    # Sistema de precios
    margen_default = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('20.00'),  # 20%
        help_text="Margen de ganancia por defecto (%)"
    )
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('19.00'),  # 19%
        help_text="Porcentaje de IVA (%)"
    )
    unidad_redondeo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('100.00'),
        help_text="Redondear precios a múltiplos de..."
    )
    
    # Alertas
    alerta_margen_bajo = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('10.00'),  # 10%
        help_text="Alerta cuando margen es menor a (%)"
    )
    alerta_margen_alto = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('30.00'),  # 30%
        help_text="Destacar cuando margen es mayor a (%)"
    )
    alerta_stock_bajo = models.PositiveIntegerField(
        default=10,
        help_text="Alerta cuando stock es menor a"
    )
    
    # Fechas
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Configuración del Sistema"
        verbose_name_plural = "Configuraciones del Sistema"
    
    def save(self, *args, **kwargs):
        # Hacer singleton - solo una configuración
        self.pk = 1
        super().save(*args, **kwargs)
    
    @classmethod
    def obtener_configuracion(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        return obj
    
    def __str__(self):
        return "Configuración del Sistema"