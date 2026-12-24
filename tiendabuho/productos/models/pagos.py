import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone


def generar_referencia():
    return f"PAGO-{uuid.uuid4().hex[:16].upper()}"


class Pago(models.Model):
    class Metodo(models.TextChoices):
        EFECTIVO = 'EFECTIVO', 'Efectivo'
        TARJETA = 'TARJETA', 'Tarjeta (datáfono)'
        TRANSFERENCIA = 'TRANSFERENCIA', 'Transferencia bancaria'
        NEQUI = 'NEQUI', 'Nequi'
        DAVIPLATA = 'DAVIPLATA', 'Daviplata'
        QR = 'QR', 'Código QR'
        LLAVE = 'LLAVE', 'Llave (Bre-B)'
        PASARELA = 'PASARELA', 'Pasarela de pago en línea'
        SALDO_A_FAVOR = 'SALDO_A_FAVOR', 'Saldo a favor'
        CAMBIO = 'CAMBIO', 'Crédito por cambio'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        CONFIRMADO = 'CONFIRMADO', 'Confirmado'
        RECHAZADO = 'RECHAZADO', 'Rechazado'
        REEMBOLSADO = 'REEMBOLSADO', 'Reembolsado'

    # Métodos que solo tienen sentido en un canal
    SOLO_TIENDA = {
        Metodo.EFECTIVO, Metodo.TARJETA, Metodo.NEQUI, Metodo.DAVIPLATA, Metodo.QR,
        Metodo.LLAVE, Metodo.CAMBIO,
    }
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
    saldo_a_favor = models.ForeignKey(
        'productos.SaldoAFavor', on_delete=models.PROTECT, null=True, blank=True,
        related_name='pagos', help_text="Solo para pagos con saldo a favor.",
    )
    # Pasarela: la referencia que se le envía es `referencia`; aquí queda su id de transacción
    referencia_pasarela = models.CharField(
        "id en la pasarela", max_length=100, blank=True, editable=False,
        help_text="Id de la transacción en la pasarela (llega con el aviso del pago).",
    )
    url_pago = models.URLField(
        "enlace de pago", max_length=1000, blank=True, editable=False,
        help_text="Enlace de la pasarela donde el cliente paga.",
    )
    devolucion = models.ForeignKey(
        'productos.Devolucion', on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='pagos_cambio', help_text="Cambio que originó este crédito.",
    )
    turno = models.ForeignKey(
        'productos.TurnoCaja', on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='pagos', help_text="Turno de caja en que se cobró (pagos de tienda)",
    )
    turno_reembolso = models.ForeignKey(
        'productos.TurnoCaja', on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='pagos_reembolsados', help_text="Turno que entregó el reembolso en efectivo",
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
    fecha_reembolso = models.DateTimeField(
        null=True, blank=True, editable=False, help_text="Cuándo se devolvió el dinero (pagos reembolsados).",
    )

    class Meta:
        verbose_name = "Pago"
        verbose_name_plural = "Pagos"
        ordering = ['fecha_creacion', 'id']
        constraints = [
            models.CheckConstraint(condition=models.Q(monto__gt=0), name='pago_monto_positivo'),
            models.CheckConstraint(
                condition=~models.Q(metodo='SALDO_A_FAVOR') | models.Q(saldo_a_favor__isnull=False),
                name='pago_saldo_con_vale',
            ),
            models.CheckConstraint(
                condition=~models.Q(metodo='CAMBIO') | models.Q(devolucion__isnull=False),
                name='pago_cambio_con_devolucion',
            ),
            models.UniqueConstraint(
                fields=['devolucion'], condition=models.Q(devolucion__isnull=False),
                name='pago_un_credito_por_cambio',
            ),
        ]

    def clean(self):
        super().clean()
        from .ventas import Venta

        try:
            venta = self.venta  # También sirve si la venta aún no está guardada
        except ObjectDoesNotExist:
            return
        if self.metodo in self.SOLO_TIENDA and venta.canal != Venta.Canal.TIENDA:
            raise ValidationError({'metodo': f"{self.get_metodo_display()} solo se acepta en la tienda."})
        if self.metodo in self.SOLO_ONLINE and venta.canal != Venta.Canal.ONLINE:
            raise ValidationError({'metodo': "La pasarela solo se usa en pedidos en línea."})
        if self.metodo == self.Metodo.CAMBIO:
            if self.devolucion_id is None or self.devolucion.venta_nueva_id != venta.pk:
                raise ValidationError({'metodo': "El crédito por cambio solo lo crea el sistema al confirmar un cambio."})
        elif self.devolucion_id is not None:
            raise ValidationError("Solo los créditos por cambio se ligan a una devolución.")
        if self.metodo == self.Metodo.SALDO_A_FAVOR:
            if self.saldo_a_favor_id is None:
                raise ValidationError({'saldo_a_favor': "Elige el vale de saldo a favor."})
            if self.pk is None and self.monto is not None and self.monto > self.saldo_a_favor.saldo:
                raise ValidationError({'monto': f"El vale solo tiene ${float(self.saldo_a_favor.saldo):,.0f}."})
        elif self.saldo_a_favor_id is not None:
            raise ValidationError({'saldo_a_favor': "El vale solo se usa con el método saldo a favor."})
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
        devuelve False y no cambia nada. En la tienda exige el turno de caja
        abierto de `usuario` y el pago queda en ese turno.
        """
        from .caja import TurnoCaja
        from .ventas import Venta

        with transaction.atomic():
            pago = Pago.objects.select_for_update().get(pk=self.pk)
            if pago.estado == self.Estado.CONFIRMADO:
                self.refresh_from_db()
                return False
            if pago.estado != self.Estado.PENDIENTE:
                raise ValidationError(
                    f"Solo se puede confirmar un pago pendiente (este está {pago.get_estado_display().lower()})."
                )
            if pago.venta.envio_por_confirmar:
                raise ValidationError(
                    "El costo del envío de este pedido aún no está confirmado. "
                    + pago.venta.mensaje_envio, code='envio_por_confirmar',
                )
            if pago.venta.canal == Venta.Canal.TIENDA:
                # Cobrar en la tienda exige un turno de caja abierto
                pago.turno = TurnoCaja.exigir_abierto(usuario)
            if pago.metodo == self.Metodo.SALDO_A_FAVOR:
                pago._descontar_del_vale()
            pago.estado = self.Estado.CONFIRMADO
            pago.fecha_confirmacion = timezone.now()
            pago.confirmado_por = usuario
            pago.save(update_fields=['estado', 'fecha_confirmacion', 'confirmado_por', 'turno'])
            pago.venta.registrar_pago_confirmado(usuario)
        self.refresh_from_db()
        return True

    def _descontar_del_vale(self):
        from .devoluciones import SaldoAFavor

        vale = SaldoAFavor.objects.select_for_update().get(pk=self.saldo_a_favor_id)
        if vale.saldo < self.monto:
            raise ValidationError(
                f"El vale {vale.codigo} solo tiene ${float(vale.saldo):,.0f}; el pago es de ${float(self.monto):,.0f}."
            )
        SaldoAFavor.objects.filter(pk=vale.pk).update(saldo=F('saldo') - self.monto)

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
            if pago.metodo == self.Metodo.CAMBIO:
                raise ValidationError("El crédito de un cambio no se rechaza.")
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
            if pago.metodo == self.Metodo.CAMBIO:
                raise ValidationError("El crédito de un cambio no se reembolsa.")
            if pago.metodo == self.Metodo.EFECTIVO:
                # El efectivo sale de la caja de quien lo entrega
                from .caja import TurnoCaja
                pago.turno_reembolso = TurnoCaja.exigir_abierto(usuario)
            if pago.metodo == self.Metodo.SALDO_A_FAVOR:
                # El dinero vuelve al vale de donde salió
                from .devoluciones import SaldoAFavor
                SaldoAFavor.objects.filter(pk=pago.saldo_a_favor_id).update(saldo=F('saldo') + pago.monto)
            pago.estado = self.Estado.REEMBOLSADO
            pago.fecha_reembolso = timezone.now()
            pago.save(update_fields=['estado', 'turno_reembolso', 'fecha_reembolso'])
        self.refresh_from_db()
        return True

    def __str__(self):
        return f"{self.get_metodo_display()} ${float(self.monto):,.0f} ({self.get_estado_display()})"
