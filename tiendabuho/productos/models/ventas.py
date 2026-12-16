from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.db.models.signals import pre_delete, post_delete
from django.dispatch import receiver
from django.utils import timezone

from .variacion import Variacion

# ========== OPCIONES FIJAS ==========
TIPO_ENVIO = [
    ('LOCAL', 'Local / Recogida'),
    ('ENVIO', 'Envío a domicilio'),
]
ESTADO_CANCELADA = 'CANCELADA'
ESTADO_VENTA = [
    ('PENDIENTE', 'Pendiente'),
    ('CONFIRMADA', 'Confirmada'),
    ('ENVIADA', 'Enviada'),
    ('ENTREGADA', 'Entregada'),
    (ESTADO_CANCELADA, 'Cancelada'),
]


# ========== MOVIMIENTOS DE STOCK ==========
#
# Regla: los detalles de una venta NO cancelada "tienen reservado" su stock.
# - Crear/editar un detalle descuenta (o devuelve) solo la diferencia.
# - Cancelar la venta devuelve todo; reactivarla lo vuelve a descontar.
# - Borrar un detalle o la venta devuelve el stock solo si la venta no
#   estaba cancelada (así nunca se devuelve dos veces).
#
# Todo se hace dentro de transaction.atomic() bloqueando las filas con
# select_for_update(), y además el descuento usa un UPDATE condicional
# (stock >= cantidad), de modo que dos ventas simultáneas no pueden dejar
# el stock en negativo.

def _mensaje_stock_insuficiente(variacion, disponible, solicitado):
    return (
        f"Stock insuficiente para {variacion}. "
        f"Disponible: {disponible}, Solicitado: {solicitado}"
    )


def aplicar_movimientos_stock(movimientos):
    """
    Aplica movimientos de stock {variacion_id: delta}.
    delta < 0 descuenta, delta > 0 devuelve.

    Debe llamarse dentro de transaction.atomic(). Valida TODOS los
    movimientos antes de aplicar alguno; si falta stock lanza
    ValidationError y no modifica nada.
    """
    movimientos = {vid: d for vid, d in movimientos.items() if d}
    if not movimientos:
        return

    # Bloquear en orden de pk para evitar deadlocks entre transacciones.
    bloqueadas = {
        v.pk: v
        for v in Variacion.objects.select_for_update()
        .select_related('producto', 'color', 'talla')
        .filter(pk__in=movimientos.keys())
        .order_by('pk')
    }

    errores = [
        _mensaje_stock_insuficiente(bloqueadas[vid], bloqueadas[vid].stock, -delta)
        for vid, delta in movimientos.items()
        if delta < 0 and bloqueadas[vid].stock < -delta
    ]
    if errores:
        raise ValidationError(errores, code='stock_insuficiente')

    for vid, delta in movimientos.items():
        if delta < 0:
            actualizadas = Variacion.objects.filter(
                pk=vid, stock__gte=-delta
            ).update(stock=F('stock') + delta)
            if not actualizadas:  # Red de seguridad (no debería ocurrir con el bloqueo)
                v = bloqueadas[vid]
                raise ValidationError(
                    _mensaje_stock_insuficiente(v, v.stock, -delta),
                    code='stock_insuficiente',
                )
        else:
            Variacion.objects.filter(pk=vid).update(stock=F('stock') + delta)


# ========== MODELO CABEZA: VENTA ==========
class Venta(models.Model):
    # Datos del cliente
    nombre_cliente = models.CharField(max_length=150)
    contacto_cliente = models.CharField(
        max_length=150,
        blank=True,
        help_text="Teléfono o correo del cliente"
    )

    # Datos de la venta
    fecha_venta = models.DateTimeField(default=timezone.now)
    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='ventas_realizadas',
        help_text="Usuario admin que realizó la venta"
    )
    estado = models.CharField(
        max_length=15,
        choices=ESTADO_VENTA,
        default='PENDIENTE'
    )
    tipo_envio = models.CharField(
        max_length=10,
        choices=TIPO_ENVIO,
        default='LOCAL'
    )

    # Campos calculados (se actualizan automáticamente)
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Suma de todos los detalles de la venta"
    )
    total_iva = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False
    )
    total_venta = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Total final de la venta (subtotal + IVA)"
    )

    # Notas opcionales
    notas = models.TextField(
        blank=True,
        help_text="Notas adicionales de la venta"
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"
        ordering = ['-fecha_venta']

    # ========== MÉTODOS ==========

    @property
    def esta_cancelada(self):
        return self.estado == ESTADO_CANCELADA

    def _redondear(self, valor):
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def calcular_totales(self):
        """Recalcula subtotal, IVA y total basado en los detalles"""
        detalles = self.detalles.all()

        subtotal = Decimal('0.00')
        total_iva = Decimal('0.00')

        for detalle in detalles:
            subtotal += detalle.precio_sin_iva * detalle.cantidad
            total_iva += detalle.iva_monto * detalle.cantidad

        self.subtotal = self._redondear(subtotal)
        self.total_iva = self._redondear(total_iva)
        self.total_venta = self._redondear(self.subtotal + self.total_iva)

    def actualizar_totales(self):
        """
        Recalcula y guarda SOLO los totales (sin pasar por save()), para no
        pisar otros campos con valores en memoria desactualizados.
        """
        self.calcular_totales()
        Venta.objects.filter(pk=self.pk).update(
            subtotal=self.subtotal,
            total_iva=self.total_iva,
            total_venta=self.total_venta,
        )

    def _movimientos_de_detalles(self, signo):
        """{variacion_id: signo * cantidad} sumando todos los detalles guardados."""
        movimientos = defaultdict(int)
        for variacion_id, cantidad in self.detalles.values_list('variacion_id', 'cantidad'):
            movimientos[variacion_id] += signo * cantidad
        return movimientos

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                estado_anterior = (
                    Venta.objects.select_for_update()
                    .filter(pk=self.pk)
                    .values_list('estado', flat=True)
                    .first()
                )
                if estado_anterior is not None:
                    era_cancelada = estado_anterior == ESTADO_CANCELADA
                    if not era_cancelada and self.esta_cancelada:
                        # Cancelar: devolver todo el stock (una sola vez)
                        aplicar_movimientos_stock(self._movimientos_de_detalles(+1))
                    elif era_cancelada and not self.esta_cancelada:
                        # Reactivar: volver a descontar el stock
                        aplicar_movimientos_stock(self._movimientos_de_detalles(-1))
                self.calcular_totales()
            super().save(*args, **kwargs)

    def __str__(self):
        return f"Venta #{self.pk} - {self.nombre_cliente} - {self.fecha_venta.strftime('%d/%m/%Y')}"


# ========== MODELO HIJO: DETALLE DE VENTA ==========
class DetalleVenta(models.Model):
    # Enlace a la venta padre
    venta = models.ForeignKey(
        Venta,
        on_delete=models.CASCADE,
        related_name='detalles'
    )

    # Enlace a la variación vendida (producto + color + talla)
    variacion = models.ForeignKey(
        Variacion,
        on_delete=models.PROTECT,
        related_name='detalles_venta'
    )

    # Cantidad vendida
    cantidad = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="Cantidad de unidades vendidas"
    )

    # Precios CONGELADOS al momento de la venta
    # (si el precio cambia después, la venta mantiene el precio original)
    precio_sin_iva = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Precio sin IVA al momento de la venta"
    )
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Porcentaje de IVA al momento de la venta"
    )
    iva_monto = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Monto de IVA al momento de la venta"
    )
    precio_final = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Precio final por unidad al momento de la venta"
    )

    class Meta:
        verbose_name = "Detalle de Venta"
        verbose_name_plural = "Detalles de Venta"

    # ========== MÉTODOS ==========

    def _redondear(self, valor):
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def _congelar_precios(self):
        """Copia los precios actuales de la variación al detalle"""
        # subtotal = precio sin IVA YA con el descuento aplicado.
        # (precio_venta_base es antes del descuento: cobraba de más)
        self.precio_sin_iva = self.variacion.subtotal
        self.iva_porcentaje = self.variacion.iva_porcentaje
        self.iva_monto = self.variacion.iva_monto
        self.precio_final = self.variacion.precio_final_calculado

    def save(self, *args, **kwargs):
        with transaction.atomic():
            # Bloquear la venta: serializa con cancelaciones simultáneas
            estado_venta = (
                Venta.objects.select_for_update()
                .values_list('estado', flat=True)
                .get(pk=self.venta_id)
            )

            anterior = None
            if self.pk:
                anterior = (
                    DetalleVenta.objects.select_for_update()
                    .filter(pk=self.pk)
                    .values('variacion_id', 'cantidad')
                    .first()
                )

            if estado_venta != ESTADO_CANCELADA:
                movimientos = defaultdict(int)
                if anterior:
                    movimientos[anterior['variacion_id']] += anterior['cantidad']
                movimientos[self.variacion_id] -= self.cantidad
                aplicar_movimientos_stock(movimientos)

            # Congelar precios al crear, o si se cambió a otra variación
            if anterior is None or anterior['variacion_id'] != self.variacion_id:
                self._congelar_precios()

            super().save(*args, **kwargs)
            self.venta.actualizar_totales()

        # Mantener sincronizado el stock del objeto en memoria
        self.variacion.refresh_from_db(fields=['stock'])

    def __str__(self):
        return f"{self.variacion} x{self.cantidad} - ${float(self.precio_final):,.0f}"


# ========== SEÑALES DE BORRADO ==========
# Se usan señales (y no solo delete()) porque al borrar una Venta los
# detalles se borran en cascada y Django NO llama a DetalleVenta.delete();
# tampoco lo llama con queryset.delete() (acción masiva del admin).

@receiver(pre_delete, sender=DetalleVenta)
def devolver_stock_al_borrar_detalle(sender, instance, **kwargs):
    with transaction.atomic():
        estado_venta = (
            Venta.objects.select_for_update()
            .filter(pk=instance.venta_id)
            .values_list('estado', flat=True)
            .first()
        )
        # Usar los valores guardados, no los que tenga el objeto en memoria
        guardado = (
            DetalleVenta.objects.select_for_update()
            .filter(pk=instance.pk)
            .values('variacion_id', 'cantidad')
            .first()
        )
        if guardado and estado_venta is not None and estado_venta != ESTADO_CANCELADA:
            aplicar_movimientos_stock({guardado['variacion_id']: guardado['cantidad']})


@receiver(post_delete, sender=DetalleVenta)
def recalcular_totales_al_borrar_detalle(sender, instance, **kwargs):
    venta = Venta.objects.filter(pk=instance.venta_id).first()
    if venta is not None:
        venta.actualizar_totales()
