from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from decimal import Decimal

# Valores que se usan si todavía no existe la configuración en la base.
MARGEN_DEFAULT = Decimal('20.00')
IVA_DEFAULT = Decimal('19.00')
UNIDAD_REDONDEO_DEFAULT = Decimal('100.00')
MINUTOS_RESERVA_DEFAULT = 30
DIAS_DEVOLUCION_DEFAULT = 30
COSTO_ENVIO_DEFAULT = Decimal('0.00')
DESCUENTO_MAX_VENDEDOR_DEFAULT = Decimal('10.00')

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
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text="Porcentaje de IVA por defecto para variaciones nuevas (%)"
    )
    unidad_redondeo = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=UNIDAD_REDONDEO_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="El precio final al cliente se redondea al múltiplo más cercano de este valor (0 = sin redondeo)"
    )
    
    # Pedidos en línea
    minutos_reserva = models.PositiveIntegerField(
        default=MINUTOS_RESERVA_DEFAULT,
        validators=[MinValueValidator(1)],
        help_text="Minutos que un pedido en línea aparta las unidades mientras se paga"
    )
    dias_devolucion = models.PositiveIntegerField(
        "días para devoluciones y cambios",
        default=DIAS_DEVOLUCION_DEFAULT,
        validators=[MinValueValidator(1)],
        help_text="Días desde el pago de la venta en los que se aceptan devoluciones y cambios (sin excepciones)",
    )
    costo_envio_fijo = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=COSTO_ENVIO_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Costo de envío SUGERIDO (sin IVA). El costo real depende de la zona: lo confirma "
                  "el personal en cada pedido."
    )
    envio_gratis_desde = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Total de productos (con IVA) desde el cual el envío es gratis. Vacío = nunca es gratis"
    )

    whatsapp_tienda = models.CharField(
        "WhatsApp de la tienda", max_length=20, blank=True,
        help_text="Número al que el cliente escribe para saber el costo del envío a su zona "
                  "(con indicativo, p. ej. +57 300 123 4567).",
    )

    # Caja
    descuento_max_vendedor = models.DecimalField(
        "descuento máximo del vendedor (%)",
        max_digits=5,
        decimal_places=2,
        default=DESCUENTO_MAX_VENDEDOR_DEFAULT,
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text="Descuento manual máximo que un vendedor puede dar en caja, como % de lo que paga "
                  "el cliente por la línea. El administrador no tiene límite.",
    )

    # Alertas
    alerta_margen_bajo = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('10.00'),  # 10%
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text="Alerta cuando margen es menor a (%)"
    )
    alerta_margen_alto = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('30.00'),  # 30%
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        help_text="Destacar cuando margen es mayor a (%)"
    )
    alerta_stock_bajo = models.PositiveIntegerField(
        default=10,
        help_text="Alerta cuando stock es menor a"
    )

    # Etiquetas con código de barras
    class FormatoEtiqueta(models.TextChoices):
        ROLLO = 'ROLLO', 'Rollo (impresora térmica, una etiqueta por página)'
        HOJA = 'HOJA', 'Hoja carta (etiquetas adhesivas en cuadrícula)'

    etiqueta_formato = models.CharField(
        "formato de etiqueta", max_length=5, choices=FormatoEtiqueta.choices, default=FormatoEtiqueta.ROLLO,
    )
    etiqueta_ancho_mm = models.DecimalField(
        "ancho de etiqueta (mm)", max_digits=5, decimal_places=1, default=Decimal('50.0'),
        validators=[MinValueValidator(Decimal('25.0')), MaxValueValidator(Decimal('200.0'))],
    )
    etiqueta_alto_mm = models.DecimalField(
        "alto de etiqueta (mm)", max_digits=5, decimal_places=1, default=Decimal('25.0'),
        validators=[MinValueValidator(Decimal('15.0')), MaxValueValidator(Decimal('200.0'))],
    )
    
    # Último cambio
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name='+', verbose_name="último cambio por",
    )

    def clean(self):
        super().clean()
        if (self.alerta_margen_bajo is not None and self.alerta_margen_alto is not None
                and self.alerta_margen_bajo > self.alerta_margen_alto):
            raise ValidationError({'alerta_margen_bajo': "La alerta de margen bajo no puede ser mayor que la de margen alto."})
    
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


def minutos_reserva_actual():
    return _valor_configurado('minutos_reserva', MINUTOS_RESERVA_DEFAULT)


def dias_devolucion_actual():
    return _valor_configurado('dias_devolucion', DIAS_DEVOLUCION_DEFAULT)


def descuento_max_vendedor_actual():
    return _valor_configurado('descuento_max_vendedor', DESCUENTO_MAX_VENDEDOR_DEFAULT)


def whatsapp_tienda_actual():
    return _valor_configurado('whatsapp_tienda', '')


def mensaje_envio_por_zona():
    numero = whatsapp_tienda_actual()
    if numero:
        return (f"El costo del envío depende de tu zona. Escríbenos al WhatsApp {numero} para "
                "confirmarlo; cuando lo confirmemos podrás pagar el pedido.")
    return ("El costo del envío depende de tu zona. Te contactaremos para confirmarlo; "
            "cuando lo confirmemos podrás pagar el pedido.")


def costo_envio_para(total_productos):
    """Costo de envío a domicilio según la configuración (sin IVA)."""
    datos = (
        ConfiguracionSistema.objects.filter(pk=1)
        .values('costo_envio_fijo', 'envio_gratis_desde')
        .first()
    ) or {'costo_envio_fijo': COSTO_ENVIO_DEFAULT, 'envio_gratis_desde': None}
    gratis_desde = datos['envio_gratis_desde']
    if gratis_desde is not None and total_productos >= gratis_desde:
        return Decimal('0.00')
    return datos['costo_envio_fijo']
