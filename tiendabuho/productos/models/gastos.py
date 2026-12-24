"""
Gastos del negocio (arriendo, servicios, nómina...). Solo los ve el administrador.

Los gastos no se borran: se anulan con un motivo y dejan de contar en los reportes.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

# Medios con que el negocio paga gastos y compras
MEDIOS_PAGO_EGRESO = [
    ('EFECTIVO', 'Efectivo'),
    ('TRANSFERENCIA', 'Transferencia bancaria'),
    ('TARJETA', 'Tarjeta'),
    ('NEQUI', 'Nequi'),
    ('DAVIPLATA', 'Daviplata'),
    ('OTRO', 'Otro'),
]

TAMANO_MAXIMO_COMPROBANTE = 5 * 1024 * 1024  # 5 MB


def validar_tamano_comprobante(archivo):
    if archivo and archivo.size > TAMANO_MAXIMO_COMPROBANTE:
        raise ValidationError("El comprobante no puede pesar más de 5 MB.")


class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=100)
    es_nomina = models.BooleanField(
        "es nómina", default=False, help_text="Pagos a empleados: solo los ve el administrador.",
    )
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Categoría de gasto"
        verbose_name_plural = "Categorías de gasto"
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                models.functions.Lower('nombre'), name='categoria_gasto_nombre_unico',
                violation_error_message="Ya existe una categoría con ese nombre.",
            ),
        ]

    def __str__(self):
        return self.nombre


class GastoQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Los gastos no se borran: anúlalos con un motivo.")

    def vigentes(self):
        return self.filter(anulado=False)


class Gasto(models.Model):
    fecha = models.DateField(default=timezone.localdate)
    categoria = models.ForeignKey(CategoriaGasto, on_delete=models.PROTECT, related_name='gastos',
                                  verbose_name="categoría")
    descripcion = models.CharField("descripción", max_length=255)
    valor = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    medio_pago = models.CharField("medio de pago", max_length=15, choices=MEDIOS_PAGO_EGRESO)
    proveedor = models.ForeignKey('productos.Proveedor', on_delete=models.PROTECT, null=True, blank=True,
                                  related_name='gastos')
    comprobante = models.FileField(
        upload_to='comprobantes/%Y/%m/', blank=True,
        validators=[FileExtensionValidator(['pdf', 'jpg', 'jpeg', 'png']), validar_tamano_comprobante],
        help_text="PDF, JPG o PNG de hasta 5 MB (opcional).",
    )
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       blank=True, editable=False, related_name='gastos_registrados')
    anulado = models.BooleanField(default=False, editable=False)
    motivo_anulacion = models.CharField("motivo de la anulación", max_length=255, blank=True, editable=False)
    fecha_anulacion = models.DateTimeField(null=True, blank=True, editable=False)
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name='gastos_anulados')
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    objects = GastoQuerySet.as_manager()

    class Meta:
        verbose_name = "Gasto"
        verbose_name_plural = "Gastos"
        ordering = ['-fecha', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(valor__gt=0), name='gasto_valor_positivo'),
            models.CheckConstraint(condition=Q(anulado=False) | ~Q(motivo_anulacion=''),
                                   name='gasto_anulado_con_motivo'),
        ]

    def __str__(self):
        return f"{self.fecha} · {self.categoria} · ${float(self.valor):,.0f}"

    def clean(self):
        super().clean()
        if self.pk is None and self.categoria_id and not self.categoria.activa:
            raise ValidationError({'categoria': "La categoría está inactiva."})

    def save(self, *args, **kwargs):
        if self.pk and not getattr(self, '_anulando', False):
            if Gasto.objects.filter(pk=self.pk, anulado=True).exists():
                raise ValidationError("Un gasto anulado no se puede cambiar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los gastos no se borran: anúlalos con un motivo.")

    def anular(self, motivo, usuario=None):
        motivo = (motivo or '').strip()
        if not motivo:
            raise ValidationError("Indica el motivo de la anulación.")
        with transaction.atomic():
            actual = Gasto.objects.select_for_update().get(pk=self.pk)
            if actual.anulado:
                raise ValidationError("El gasto ya está anulado.")
            self.anulado = True
            self.motivo_anulacion = motivo[:255]
            self.fecha_anulacion = timezone.now()
            self.anulado_por = usuario
            self._anulando = True
            try:
                self.save(update_fields=['anulado', 'motivo_anulacion', 'fecha_anulacion', 'anulado_por',
                                         'fecha_actualizacion'])
            finally:
                self._anulando = False
