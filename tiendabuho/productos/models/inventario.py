"""
Movimientos de inventario y unidades apartadas.

Reglas del plan:
- Todo cambio de stock crea un MovimientoInventario con motivo, usuario y fecha.
- Unidades disponibles = stock - unidades apartadas.
- Las unidades apartadas son las de pedidos en línea pendientes de pago cuya
  reserva todavía no vence. Por eso una reserva vencida deja de contar sola,
  aunque nadie haya ejecutado el comando que marca los pedidos como vencidos.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone


class MovimientoInventario(models.Model):
    class Tipo(models.TextChoices):
        ENTRADA = 'ENTRADA', 'Entrada'
        VENTA = 'VENTA', 'Venta'
        DEVOLUCION = 'DEVOLUCION', 'Devolución'
        AJUSTE = 'AJUSTE', 'Ajuste'

    variacion = models.ForeignKey(
        'productos.Variacion', on_delete=models.PROTECT, related_name='movimientos'
    )
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    cantidad = models.IntegerField(help_text="Positiva si entra, negativa si sale")
    stock_anterior = models.PositiveBigIntegerField()
    stock_nuevo = models.PositiveBigIntegerField()
    motivo = models.CharField(max_length=255)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='movimientos_inventario',
    )
    venta = models.ForeignKey(
        'productos.Venta', on_delete=models.PROTECT, null=True, blank=True,
        related_name='movimientos',
    )
    compra = models.ForeignKey(
        'productos.Compra', on_delete=models.PROTECT, null=True, blank=True,
        related_name='movimientos',
    )
    devolucion = models.ForeignKey(
        'productos.Devolucion', on_delete=models.PROTECT, null=True, blank=True,
        related_name='movimientos',
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Movimiento de inventario"
        verbose_name_plural = "Movimientos de inventario"
        ordering = ['-fecha', '-id']
        constraints = [
            models.CheckConstraint(condition=~Q(cantidad=0), name='movimiento_cantidad_no_cero'),
            models.CheckConstraint(
                condition=Q(stock_nuevo=F('stock_anterior') + F('cantidad')),
                name='movimiento_stock_cuadra',
            ),
            models.CheckConstraint(condition=~Q(motivo=''), name='movimiento_con_motivo'),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Los movimientos de inventario no se modifican.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los movimientos de inventario no se borran.")

    def __str__(self):
        signo = '+' if self.cantidad > 0 else ''
        return f"{self.get_tipo_display()} {signo}{self.cantidad} · {self.variacion}"


def unidades_apartadas(variacion_ids, excluir_venta_id=None, ahora=None):
    """{variacion_id: unidades apartadas por pedidos en línea con reserva vigente}."""
    from .ventas import DetalleVenta, Venta

    ahora = ahora or timezone.now()
    qs = DetalleVenta.objects.filter(
        variacion_id__in=list(variacion_ids),
        venta__canal=Venta.Canal.ONLINE,
        venta__estado=Venta.Estado.PENDIENTE_PAGO,
        venta__reserva_vence_en__gt=ahora,
    )
    if excluir_venta_id is not None:
        qs = qs.exclude(venta_id=excluir_venta_id)
    return {
        fila['variacion_id']: fila['total']
        for fila in qs.values('variacion_id').annotate(total=Sum('cantidad'))
    }


def bloquear_variaciones(variacion_ids):
    """Bloquea las variaciones SIEMPRE en el mismo orden (por pk) para evitar deadlocks."""
    from .variacion import Variacion

    return {
        v.pk: v
        for v in Variacion.objects.select_for_update()
        .filter(pk__in=list(variacion_ids))
        .order_by('pk')
    }


def mensaje_sin_unidades(variacion, disponibles, solicitadas):
    return (
        f"Stock insuficiente para {variacion}. "
        f"Disponible: {max(disponibles, 0)}, Solicitado: {solicitadas}"
    )


def mover_stock(cambios, tipo, motivo, usuario=None, venta=None, respetar_apartadas=False,
                compra=None, devolucion=None):
    """
    Aplica cambios de stock {variacion_id: delta} y registra un movimiento por
    cada uno. delta < 0 descuenta, delta > 0 suma.

    Valida TODO antes de aplicar algo: si falta stock lanza ValidationError y
    no modifica nada. Con respetar_apartadas=True, las salidas no pueden usar
    unidades apartadas por OTROS pedidos (las de `venta` sí se pueden usar).
    """
    from .variacion import Variacion

    cambios = {vid: delta for vid, delta in cambios.items() if delta}
    if not cambios:
        return []
    motivo = (motivo or '').strip()
    if not motivo:
        raise ValidationError("Todo movimiento de inventario necesita un motivo.")

    with transaction.atomic():
        bloqueadas = bloquear_variaciones(cambios.keys())
        salidas = [vid for vid, delta in cambios.items() if delta < 0]
        apartadas = {}
        if respetar_apartadas and salidas:
            apartadas = unidades_apartadas(salidas, excluir_venta_id=getattr(venta, 'pk', None))

        errores = []
        for vid in salidas:
            disponibles = bloqueadas[vid].stock - apartadas.get(vid, 0)
            if disponibles < -cambios[vid]:
                errores.append(mensaje_sin_unidades(bloqueadas[vid], disponibles, -cambios[vid]))
        if errores:
            raise ValidationError(errores, code='stock_insuficiente')

        movimientos = []
        for vid in sorted(cambios):
            delta = cambios[vid]
            anterior = bloqueadas[vid].stock
            Variacion.objects.filter(pk=vid).update(stock=F('stock') + delta)
            movimientos.append(MovimientoInventario.objects.create(
                variacion_id=vid, tipo=tipo, cantidad=delta,
                stock_anterior=anterior, stock_nuevo=anterior + delta,
                motivo=motivo, usuario=usuario, venta=venta, compra=compra,
                devolucion=devolucion,
            ))
        return movimientos
