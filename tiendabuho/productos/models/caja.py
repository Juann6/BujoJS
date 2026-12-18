"""
Caja por turno.

Reglas:
- Cada vendedor abre su propio turno con una base de efectivo; no puede tener
  dos turnos abiertos.
- Para cobrar en la tienda hay que tener un turno abierto: cada pago de tienda
  queda en el turno de quien lo confirma. Los reembolsos en efectivo también
  necesitan turno abierto y restan de él.
- Efectivo esperado = inicial + cobros en efectivo + ingresos − retiros
  − reembolsos en efectivo. Tarjeta, transferencia, saldo a favor y crédito
  por cambio solo aparecen en el resumen.
- Cierre ciego: quien cierra escribe lo que contó; el esperado y la diferencia
  se calculan y guardan al cerrar. Si hay diferencia, la nota es obligatoria.
- Un turno cerrado no se modifica ni se borra.
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q, Sum
from django.utils import timezone

CERO = Decimal('0.00')


def es_admin(usuario):
    return bool(usuario) and (usuario.is_superuser or getattr(usuario, 'rol', None) == 'ADMINISTRADOR')


class TurnoCajaQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Los turnos de caja no se borran.")


class TurnoCaja(models.Model):
    class Estado(models.TextChoices):
        ABIERTO = 'ABIERTO', 'Abierto'
        CERRADO = 'CERRADO', 'Cerrado'

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='turnos_caja',
    )
    estado = models.CharField(max_length=8, choices=Estado.choices, default=Estado.ABIERTO, editable=False)
    efectivo_inicial = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(CERO)],
        help_text="Base de efectivo con la que se abre el turno",
    )
    fecha_apertura = models.DateTimeField(auto_now_add=True)
    fecha_cierre = models.DateTimeField(null=True, blank=True, editable=False)
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name='turnos_cerrados',
    )
    efectivo_contado = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False,
    )
    efectivo_esperado = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False,
    )
    diferencia = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True, editable=False,
        help_text="Contado − esperado (positivo = sobrante, negativo = faltante)",
    )
    nota_cierre = models.TextField(blank=True, editable=False)

    objects = TurnoCajaQuerySet.as_manager()

    class Meta:
        verbose_name = "Turno de caja"
        verbose_name_plural = "Turnos de caja"
        ordering = ['-fecha_apertura', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['usuario'], condition=Q(estado='ABIERTO'), name='un_turno_abierto_por_usuario',
                violation_error_message="Ya tienes un turno de caja abierto.",
            ),
            models.CheckConstraint(condition=Q(efectivo_inicial__gte=0), name='turno_inicial_no_negativo'),
            models.CheckConstraint(
                condition=Q(estado='ABIERTO') | (
                    Q(efectivo_contado__isnull=False) & Q(efectivo_esperado__isnull=False)
                    & Q(fecha_cierre__isnull=False)
                ),
                name='turno_cerrado_con_conteo',
            ),
        ]

    def __str__(self):
        return f"Turno #{self.pk} · {self.usuario} · {self.get_estado_display()}"

    @property
    def esta_abierto(self):
        return self.estado == self.Estado.ABIERTO

    # ---------- abrir ----------

    @classmethod
    def abierto_de(cls, usuario, bloquear=False):
        if usuario is None or not getattr(usuario, 'pk', None):
            return None
        qs = cls.objects.filter(usuario=usuario, estado=cls.Estado.ABIERTO)
        if bloquear:
            qs = qs.select_for_update()
        return qs.first()

    @classmethod
    def exigir_abierto(cls, usuario):
        """Turno abierto del usuario, bloqueado. Error si no tiene."""
        turno = cls.abierto_de(usuario, bloquear=True)
        if turno is None:
            raise ValidationError("Abre tu turno de caja para cobrar o reembolsar en la tienda.")
        return turno

    @classmethod
    def abrir(cls, usuario, efectivo_inicial):
        turno = cls(usuario=usuario, efectivo_inicial=efectivo_inicial)
        turno.full_clean()
        turno.save()
        return turno

    def save(self, *args, **kwargs):
        if self.pk is not None and not getattr(self, '_cerrando', False):
            estado = TurnoCaja.objects.filter(pk=self.pk).values_list('estado', flat=True).first()
            if estado == self.Estado.CERRADO:
                raise ValidationError("Un turno cerrado no se modifica.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los turnos de caja no se borran.")

    # ---------- resumen ----------

    def resumen(self):
        """Totales del turno. Mientras está abierto se calcula al momento."""
        from .devoluciones import Devolucion
        from .pagos import Pago

        cobros = {
            fila['metodo']: fila['total']
            for fila in Pago.objects.filter(turno=self).values('metodo').annotate(total=Sum('monto'))
        }
        reembolsos = {}
        for fila in (Devolucion.objects.filter(turno=self, estado=Devolucion.Estado.CONFIRMADA,
                                               forma_reembolso=Devolucion.Forma.REEMBOLSO)
                     .values('metodo_reembolso').annotate(total=Sum('valor_total'))):
            reembolsos[fila['metodo_reembolso']] = reembolsos.get(fila['metodo_reembolso'], CERO) + fila['total']
        for fila in Pago.objects.filter(turno_reembolso=self).values('metodo').annotate(total=Sum('monto')):
            reembolsos[fila['metodo']] = reembolsos.get(fila['metodo'], CERO) + fila['total']

        movimientos = dict(
            self.movimientos.values('tipo').annotate(total=Sum('monto')).values_list('tipo', 'total')
        )
        ingresos = movimientos.get(MovimientoCaja.Tipo.INGRESO, CERO)
        retiros = movimientos.get(MovimientoCaja.Tipo.RETIRO, CERO)
        efectivo_esperado = (
            self.efectivo_inicial + cobros.get(Pago.Metodo.EFECTIVO, CERO) + ingresos - retiros
            - reembolsos.get(Pago.Metodo.EFECTIVO, CERO)
        )
        return {
            'efectivo_inicial': self.efectivo_inicial,
            'cobros_por_metodo': cobros,
            'reembolsos_por_metodo': reembolsos,
            'ingresos': ingresos,
            'retiros': retiros,
            'efectivo_esperado': efectivo_esperado,
        }

    # ---------- movimientos y cierre ----------

    def _exigir_permiso(self, usuario):
        if usuario is None or (usuario.pk != self.usuario_id and not es_admin(usuario)):
            raise ValidationError("Solo quien abrió el turno o un administrador puede hacer esto.")

    def registrar_movimiento(self, tipo, monto, motivo, usuario):
        motivo = (motivo or '').strip()
        if not motivo:
            raise ValidationError("Indica el motivo del movimiento de efectivo.")
        monto = Decimal(monto)
        if monto <= 0:
            raise ValidationError("El monto debe ser mayor que cero.")
        with transaction.atomic():
            turno = TurnoCaja.objects.select_for_update().get(pk=self.pk)
            turno._exigir_permiso(usuario)
            if not turno.esta_abierto:
                raise ValidationError("El turno está cerrado.")
            if tipo == MovimientoCaja.Tipo.RETIRO:
                disponible = turno.resumen()['efectivo_esperado']
                if monto > disponible:
                    raise ValidationError(
                        f"No se puede retirar más del efectivo en caja (${float(disponible):,.0f})."
                    )
            return MovimientoCaja.objects.create(
                turno=turno, tipo=tipo, monto=monto, motivo=motivo[:255], usuario=usuario,
            )

    def cerrar(self, efectivo_contado, nota, usuario):
        nota = (nota or '').strip()
        if efectivo_contado is None or Decimal(efectivo_contado) < 0:
            raise ValidationError("Escribe el efectivo contado (cero o más).")
        contado = Decimal(efectivo_contado)
        with transaction.atomic():
            turno = TurnoCaja.objects.select_for_update().get(pk=self.pk)
            turno._exigir_permiso(usuario)
            if not turno.esta_abierto:
                raise ValidationError("El turno ya está cerrado.")
            esperado = turno.resumen()['efectivo_esperado']
            diferencia = contado - esperado
            if diferencia != 0 and not nota:
                raise ValidationError(
                    "Lo contado no coincide con lo esperado: escribe una nota que explique la diferencia."
                )
            campos = {
                'estado': self.Estado.CERRADO, 'fecha_cierre': timezone.now(), 'cerrado_por': usuario,
                'efectivo_contado': contado, 'efectivo_esperado': esperado,
                'diferencia': diferencia, 'nota_cierre': nota,
            }
            for nombre, valor in campos.items():
                setattr(self, nombre, valor)
            self._cerrando = True
            try:
                self.save(update_fields=list(campos))
            finally:
                self._cerrando = False
            return diferencia


class MovimientoCaja(models.Model):
    class Tipo(models.TextChoices):
        INGRESO = 'INGRESO', 'Ingreso de efectivo'
        RETIRO = 'RETIRO', 'Retiro de efectivo'

    turno = models.ForeignKey(TurnoCaja, on_delete=models.PROTECT, related_name='movimientos')
    tipo = models.CharField(max_length=7, choices=Tipo.choices)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    motivo = models.CharField(max_length=255)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='movimientos_caja',
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Movimiento de caja"
        verbose_name_plural = "Movimientos de caja"
        ordering = ['fecha', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(monto__gt=0), name='movimiento_caja_monto_positivo'),
            models.CheckConstraint(condition=~Q(motivo=''), name='movimiento_caja_con_motivo'),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Los movimientos de caja no se modifican.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los movimientos de caja no se borran.")

    def __str__(self):
        return f"{self.get_tipo_display()} ${float(self.monto):,.0f}: {self.motivo}"
