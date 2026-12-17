import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone


def generar_referencia():
    return f"PAGO-{uuid.uuid4().hex[:16].upper()}"


class Pago(models.Model):
    class Metodo(models.TextChoices):
        EFECTIVO = 'EFECTIVO', 'Efectivo'
        TARJETA = 'TARJETA', 'Tarjeta (datáfono)'
        TRANSFERENCIA = 'TRANSFERENCIA', 'Transferencia / Nequi / Daviplata'
        PASARELA = 'PASARELA', 'Pasarela de pago en línea'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        CONFIRMADO = 'CONFIRMADO', 'Confirmado'
        RECHAZADO = 'RECHAZADO', 'Rechazado'
        REEMBOLSADO = 'REEMBOLSADO', 'Reembolsado'

    # Métodos que solo tienen sentido en un canal
    SOLO_TIENDA = {Metodo.EFECTIVO, Metodo.TARJETA}
    SOLO_ONLINE = {Metodo.PASARELA}

    venta = models.ForeignKey('productos.Venta', on_delete=models.PROTECT, related_name='pagos')
    metodo = models.CharField(max_length=15, choices=Metodo.choices)
    monto = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))]
    )
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE)
    referencia = models.CharField(
        max_length=100, unique=True, default=generar_referencia,
        help_text="Única. Para transferencias y pasarela, la referencia del banco o la pasarela.",
    )
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='pagos_registrados',
    )
    confirmado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='pagos_confirmados',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pago"
        verbose_name_plural = "Pagos"
        ordering = ['fecha_creacion', 'id']
        constraints = [
            models.CheckConstraint(condition=models.Q(monto__gt=0), name='pago_monto_positivo'),
        ]

    def clean(self):
        super().clean()
        from .ventas import Venta

        try:
            venta = self.venta  # También sirve si la venta aún no está guardada
        except ObjectDoesNotExist:
            return
        if self.metodo in self.SOLO_TIENDA and venta.canal != Venta.Canal.TIENDA:
            raise ValidationError({'metodo': "Efectivo y tarjeta solo se aceptan en la tienda."})
        if self.metodo in self.SOLO_ONLINE and venta.canal != Venta.Canal.ONLINE:
            raise ValidationError({'metodo': "La pasarela solo se usa en pedidos en línea."})
        if self.pk is None and venta.estado not in Venta.ESTADOS_QUE_ACEPTAN_PAGOS:
            raise ValidationError(
                f"No se pueden registrar pagos en una venta {venta.get_estado_display().lower()}."
            )

    def save(self, *args, **kwargs):
        if self.pk is None:
            self.full_clean()
        super().save(*args, **kwargs)

    def confirmar(self, usuario=None):
        """
        Confirma el pago. Si con él la venta queda pagada, descuenta el stock.
        Confirmar dos veces el mismo pago no tiene efecto la segunda vez:
        devuelve False y no cambia nada.
        """
        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(pk=self.pk)
            if pago.estado == self.Estado.CONFIRMADO:
                self.refresh_from_db()
                return False
            if pago.estado != self.Estado.PENDIENTE:
                raise ValidationError(
                    f"Solo se puede confirmar un pago pendiente (este está {pago.get_estado_display().lower()})."
                )
            pago.estado = self.Estado.CONFIRMADO
            pago.fecha_confirmacion = timezone.now()
            pago.confirmado_por = usuario
            pago.save(update_fields=['estado', 'fecha_confirmacion', 'confirmado_por'])
            pago.venta.registrar_pago_confirmado(usuario)
        self.refresh_from_db()
        return True

    @classmethod
    def confirmar_por_referencia(cls, referencia, usuario=None):
        """Para avisos de la pasarela: confirma el pago con esa referencia (idempotente)."""
        pago = cls.objects.get(referencia=referencia)
        pago.confirmar(usuario)
        return pago

    def rechazar(self, usuario=None):
        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(pk=self.pk)
            if pago.estado == self.Estado.RECHAZADO:
                return False
            if pago.estado != self.Estado.PENDIENTE:
                raise ValidationError("Solo se puede rechazar un pago pendiente.")
            pago.estado = self.Estado.RECHAZADO
            pago.save(update_fields=['estado'])
        self.refresh_from_db()
        return True

    def marcar_reembolsado(self, usuario=None):
        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(pk=self.pk)
            if pago.estado == self.Estado.REEMBOLSADO:
                return False
            if pago.estado != self.Estado.CONFIRMADO:
                raise ValidationError("Solo se puede reembolsar un pago confirmado.")
            pago.estado = self.Estado.REEMBOLSADO
            pago.save(update_fields=['estado'])
        self.refresh_from_db()
        return True

    def __str__(self):
        return f"{self.get_metodo_display()} ${float(self.monto):,.0f} ({self.get_estado_display()})"
