from django.core.exceptions import ValidationError
from django.db import models
from django.utils.timezone import now
from decimal import Decimal
from django.core.validators import MinValueValidator, MaxValueValidator


class Descuento(models.Model):
    TIPO_DESCUENTO = (
        ('PORCENTAJE', 'Porcentaje'),
        ('FIJO', 'Valor fijo'),
    )

    nombre = models.CharField(max_length=100)
    tipo = models.CharField(max_length=10, choices=TIPO_DESCUENTO)
    valor = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal('0.01'))
        ]
    )
    fecha_inicio = models.DateTimeField(default=now)
    fecha_fin = models.DateTimeField(null=True, blank=True)
    activo = models.BooleanField(default=True)

    def clean(self):
        super().clean()
        errores = {}
        if self.tipo == 'PORCENTAJE' and self.valor is not None and self.valor > Decimal('100'):
            errores['valor'] = "Un descuento porcentual no puede ser mayor que 100 %."
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin <= self.fecha_inicio:
            errores['fecha_fin'] = "La fecha de fin debe ser posterior a la fecha de inicio."
        if errores:
            raise ValidationError(errores)

    def esta_activo(self):
        hoy = now()
        if not self.activo:
            return False
        if self.fecha_fin and hoy > self.fecha_fin:
            return False
        return self.fecha_inicio <= hoy

    def __str__(self):
        return self.nombre
