from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from decimal import Decimal

# Valores que se usan si todavía no existe la configuración en la base.
MARGEN_DEFAULT = Decimal('20.00')
IVA_DEFAULT = Decimal('19.00')
UNIDAD_REDONDEO_DEFAULT = Decimal('100.00')

class ConfiguracionSistema(models.Model):
    """Configuración global del sistema (singleton)"""
    
    # Sistema de precios
    margen_default = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=MARGEN_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('99.99'))],
        help_text="Margen de ganancia por defecto para variaciones nuevas (%)"
    )
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=IVA_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Porcentaje de IVA por defecto para variaciones nuevas (%)"
    )
    unidad_redondeo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=UNIDAD_REDONDEO_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="El precio final al cliente se redondea al múltiplo más cercano de este valor (0 = sin redondeo)"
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


def _valor_configurado(campo, default):
    """Lee un campo de la configuración sin crearla (no escribe en la base)."""
    valor = (
        ConfiguracionSistema.objects.filter(pk=1)
        .values_list(campo, flat=True)
        .first()
    )
    return default if valor is None else valor


# Se usan como `default` de los campos de Variacion (deben ser funciones de
# módulo para que las migraciones puedan referenciarlas).
def margen_por_defecto():
    return _valor_configurado('margen_default', MARGEN_DEFAULT)


def iva_por_defecto():
    return _valor_configurado('iva_porcentaje', IVA_DEFAULT)


def unidad_redondeo_actual():
    return _valor_configurado('unidad_redondeo', UNIDAD_REDONDEO_DEFAULT)
