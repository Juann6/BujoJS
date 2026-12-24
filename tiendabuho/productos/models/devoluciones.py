"""
Devoluciones, cambios y saldo a favor.

Reglas:
- La venta original NO se modifica: ni sus detalles, ni sus totales, ni su estado.
- Solo ventas pagadas, enviadas o entregadas, dentro del plazo configurado
  (ConfiguracionSistema.dias_devolucion, contado desde el pago), sin excepciones.
- De cada producto no se puede devolver más de lo vendido (sumando devoluciones anteriores).
- Por producto se elige si vuelve al stock. Si está dañado, entra como
  devolución y sale enseguida como ajuste: el stock no cambia, pero queda registrado.
- Se devuelve el precio congelado con IVA. El envío no se devuelve.
- DEVOLUCIÓN: se elige reembolso (con método) o saldo a favor (un vale con código).
- CAMBIO: se crea una venta nueva en tienda con un crédito por el valor devuelto.
  Si lo nuevo cuesta más, se cobra la diferencia; si cuesta menos, no se reembolsa.
- Se arma en BORRADOR y al CONFIRMARLA se aplica. Confirmar dos veces no tiene efecto.
"""
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from .configuracion import dias_devolucion_actual
from .inventario import MovimientoInventario, mover_stock


def generar_codigo_saldo():
    return f"SAF-{uuid.uuid4().hex[:10].upper()}"


class SaldoAFavor(models.Model):
    """Vale de saldo a favor. Se usa como forma de pago (método SALDO_A_FAVOR)."""
    codigo = models.CharField(max_length=20, unique=True, default=generar_codigo_saldo, editable=False)
    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='saldos_a_favor',
    )
    nombre_cliente = models.CharField(max_length=150)
    monto_inicial = models.DecimalField(max_digits=12, decimal_places=2, editable=False)
    saldo = models.DecimalField(max_digits=12, decimal_places=2, editable=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Saldo a favor"
        verbose_name_plural = "Saldos a favor"
        ordering = ['-fecha_creacion']
        constraints = [
            models.CheckConstraint(
                condition=Q(saldo__gte=0) & Q(saldo__lte=F('monto_inicial')),
                name='saldo_a_favor_entre_cero_y_monto',
            ),
        ]

    def __str__(self):
        return f"{self.codigo} · {self.nombre_cliente} · ${float(self.saldo):,.0f}"


class Devolucion(models.Model):
    class Tipo(models.TextChoices):
        DEVOLUCION = 'DEVOLUCION', 'Devolución'
        CAMBIO = 'CAMBIO', 'Cambio por otros productos'

    class Estado(models.TextChoices):
        BORRADOR = 'BORRADOR', 'Borrador'
        CONFIRMADA = 'CONFIRMADA', 'Confirmada'

    class Forma(models.TextChoices):
        REEMBOLSO = 'REEMBOLSO', 'Reembolso de dinero'
        SALDO_A_FAVOR = 'SALDO_A_FAVOR', 'Saldo a favor'

    venta = models.ForeignKey('productos.Venta', on_delete=models.PROTECT, related_name='devoluciones')
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.DEVOLUCION)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR, editable=False)
    motivo = models.CharField(max_length=255)
    forma_reembolso = models.CharField(
        "forma de devolver el dinero", max_length=13, choices=Forma.choices, blank=True,
        help_text="Solo para devoluciones (en un cambio el valor pasa a la venta nueva).",
    )
    metodo_reembolso = models.CharField(
        "método del reembolso", max_length=15, blank=True,
        choices=[
            ('EFECTIVO', 'Efectivo'),
            ('TARJETA', 'Tarjeta (datáfono)'),
            ('TRANSFERENCIA', 'Transferencia bancaria'),
            ('NEQUI', 'Nequi'),
            ('DAVIPLATA', 'Daviplata'),
            ('QR', 'Código QR'),
            ('LLAVE', 'Llave (Bre-B)'),
            ('PASARELA', 'Pasarela de pago en línea'),
        ],
    )
    valor_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Precio con IVA de los productos devueltos (sin envío)",
    )
    saldo_a_favor = models.OneToOneField(
        SaldoAFavor, on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='devolucion',
    )
    venta_nueva = models.OneToOneField(
        'productos.Venta', on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='cambio_de',
    )
    turno = models.ForeignKey(
        'productos.TurnoCaja', on_delete=models.PROTECT, null=True, blank=True, editable=False,
        related_name='devoluciones', help_text="Turno de caja que entregó el reembolso",
    )
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='devoluciones_registradas',
    )
    confirmada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name='devoluciones_confirmadas',
    )
    fecha_confirmacion = models.DateTimeField(null=True, blank=True, editable=False)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Devolución o cambio"
        verbose_name_plural = "Devoluciones y cambios"
        ordering = ['-fecha_creacion', '-id']
        constraints = [
            models.CheckConstraint(condition=~Q(motivo=''), name='devolucion_con_motivo'),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} #{self.pk} · venta #{self.venta_id}"

    @property
    def es_editable(self):
        return self.estado == self.Estado.BORRADOR

    # ---------- validaciones ----------

    def _validar_forma(self):
        from .ventas import Venta

        errores = {}
        if self.tipo == self.Tipo.DEVOLUCION:
            if not self.forma_reembolso:
                errores['forma_reembolso'] = "Elige reembolso de dinero o saldo a favor."
            elif self.forma_reembolso == self.Forma.REEMBOLSO:
                if not self.metodo_reembolso:
                    errores['metodo_reembolso'] = "Indica cómo se devuelve el dinero."
                elif self.metodo_reembolso == 'PASARELA' and self.venta.canal != Venta.Canal.ONLINE:
                    errores['metodo_reembolso'] = "La pasarela solo reembolsa pedidos en línea."
        else:
            self.forma_reembolso = ''
        if self.forma_reembolso != self.Forma.REEMBOLSO:
            self.metodo_reembolso = ''
        if errores:
            raise ValidationError(errores)

    @staticmethod
    def validar_venta(venta, ahora=None):
        """La venta admite devoluciones: pagada/enviada/entregada y dentro del plazo."""
        from .ventas import Venta

        if venta.estado not in (Venta.Estado.PAGADA, Venta.Estado.ENVIADA, Venta.Estado.ENTREGADA) \
                or not venta.stock_descontado:
            raise ValidationError(
                f"Solo se devuelven productos de ventas pagadas, enviadas o entregadas "
                f"(esta está {venta.get_estado_display().lower()})."
            )
        dias = dias_devolucion_actual()
        desde = venta.fecha_pago or venta.fecha_venta
        if (ahora or timezone.now()) > desde + timedelta(days=dias):
            raise ValidationError(f"Pasó el plazo de {dias} días para devoluciones y cambios.")

    def clean(self):
        super().clean()
        self.motivo = (self.motivo or '').strip()
        if not self.venta_id:
            return
        self._validar_forma()
        if self.pk is None:
            self.validar_venta(self.venta)

    def save(self, *args, **kwargs):
        self.motivo = (self.motivo or '').strip()
        if self.pk is not None and not getattr(self, '_cambio_de_estado_permitido', False):
            guardado = Devolucion.objects.filter(pk=self.pk).values_list('estado', flat=True).first()
            if guardado == self.Estado.CONFIRMADA:
                raise ValidationError("Una devolución confirmada no se modifica.")
            if guardado is not None and guardado != self.estado:
                raise ValidationError("El estado de una devolución solo cambia al confirmarla.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.estado != self.Estado.BORRADOR:
            raise ValidationError("Una devolución confirmada no se borra.")
        return super().delete(*args, **kwargs)

    # ---------- confirmar ----------

    def confirmar(self, usuario=None):
        """Aplica la devolución o el cambio. Devuelve False si ya estaba confirmada."""
        from .caja import TurnoCaja
        from .pagos import Pago
        from .ventas import Venta

        with transaction.atomic():
            actual = Devolucion.objects.select_for_update().get(pk=self.pk)
            if actual.estado == self.Estado.CONFIRMADA:
                self.refresh_from_db()
                return False
            # Reembolso en efectivo: sale del turno de caja abierto de quien lo entrega.
            # Otros métodos quedan en su turno si tiene uno abierto (para el resumen).
            turno = None
            if self.tipo == self.Tipo.DEVOLUCION and self.forma_reembolso == self.Forma.REEMBOLSO:
                if self.metodo_reembolso == 'EFECTIVO':
                    turno = TurnoCaja.exigir_abierto(usuario)
                else:
                    turno = TurnoCaja.abierto_de(usuario, bloquear=True)
            # Bloquear la venta original serializa las devoluciones de una misma venta
            venta = Venta.objects.select_for_update().get(pk=self.venta_id)
            self.venta = venta
            self.validar_venta(venta)
            self._validar_forma()
            if self.tipo == self.Tipo.CAMBIO and usuario is None:
                raise ValidationError("Un cambio necesita el usuario que atiende la venta nueva.")

            lineas = list(self.lineas.select_related('detalle_venta'))
            if not lineas:
                raise ValidationError("La devolución no tiene productos.")
            self._validar_cantidades(lineas)

            # Precio congelado de la venta (con IVA)
            total = Decimal('0.00')
            for linea in lineas:
                linea.precio_unitario = linea.detalle_venta.precio_pagado_por_unidad()
                LineaDevolucion.objects.filter(pk=linea.pk).update(precio_unitario=linea.precio_unitario)
                total += linea.precio_unitario * linea.cantidad

            self._mover_inventario(lineas, usuario)

            campos = {
                'valor_total': total, 'confirmada_por': usuario, 'turno': turno,
                'fecha_confirmacion': timezone.now(),
                'forma_reembolso': self.forma_reembolso, 'metodo_reembolso': self.metodo_reembolso,
            }
            if self.tipo == self.Tipo.DEVOLUCION and self.forma_reembolso == self.Forma.SALDO_A_FAVOR:
                campos['saldo_a_favor'] = SaldoAFavor.objects.create(
                    cliente=venta.cliente, nombre_cliente=venta.nombre_cliente,
                    monto_inicial=total, saldo=total,
                )
            if self.tipo == self.Tipo.CAMBIO:
                nueva = Venta.objects.create(
                    canal=Venta.Canal.TIENDA, vendedor=usuario, cliente=venta.cliente,
                    nombre_cliente=venta.nombre_cliente, email_cliente=venta.email_cliente,
                    telefono_cliente=venta.telefono_cliente,
                    notas=f"Cambio de la venta #{venta.pk} (devolución #{self.pk}).",
                )
                campos['venta_nueva'] = nueva

            for nombre, valor in campos.items():
                setattr(self, nombre, valor)
            self.estado = self.Estado.CONFIRMADA
            self._cambio_de_estado_permitido = True
            try:
                self.save()
            finally:
                self._cambio_de_estado_permitido = False

            if self.tipo == self.Tipo.CAMBIO:
                # Crédito por el valor devuelto; se confirma al cerrar la venta nueva
                Pago.objects.create(
                    venta=self.venta_nueva, metodo=Pago.Metodo.CAMBIO, monto=total,
                    devolucion=self, registrado_por=usuario,
                )
            return True

    def _validar_cantidades(self, lineas):
        previas = dict(
            LineaDevolucion.objects.filter(
                detalle_venta__venta_id=self.venta_id,
                devolucion__estado=self.Estado.CONFIRMADA,
            ).values('detalle_venta_id').annotate(t=Sum('cantidad')).values_list('detalle_venta_id', 't')
        )
        errores = []
        for linea in lineas:
            d = linea.detalle_venta
            if d.venta_id != self.venta_id:
                errores.append(f"{d.variacion} no pertenece a la venta #{self.venta_id}.")
                continue
            quedan = d.cantidad - previas.get(d.pk, 0)
            if linea.cantidad > quedan:
                errores.append(
                    f"De {d.variacion} se vendieron {d.cantidad} y ya se devolvieron "
                    f"{previas.get(d.pk, 0)}: se pueden devolver máximo {max(quedan, 0)}."
                )
        if errores:
            raise ValidationError(errores)

    def _mover_inventario(self, lineas, usuario):
        entran, danadas = {}, {}
        for linea in lineas:
            vid = linea.detalle_venta.variacion_id
            entran[vid] = entran.get(vid, 0) + linea.cantidad
            if not linea.reingresa_stock:
                danadas[vid] = danadas.get(vid, 0) - linea.cantidad
        etiqueta = "Cambio" if self.tipo == self.Tipo.CAMBIO else "Devolución"
        mover_stock(
            entran, MovimientoInventario.Tipo.DEVOLUCION,
            f"{etiqueta} #{self.pk} de la venta #{self.venta_id}: {self.motivo}"[:255],
            usuario=usuario, venta=self.venta, devolucion=self,
        )
        if danadas:
            mover_stock(
                danadas, MovimientoInventario.Tipo.AJUSTE,
                f"Producto dañado en {etiqueta.lower()} #{self.pk}"[:255],
                usuario=usuario, venta=self.venta, devolucion=self,
            )


class LineaDevolucionQuerySet(models.QuerySet):
    def delete(self):
        if self.exclude(devolucion__estado=Devolucion.Estado.BORRADOR).exists():
            raise ValidationError("Una devolución confirmada no se modifica.")
        return super().delete()


class LineaDevolucion(models.Model):
    devolucion = models.ForeignKey(Devolucion, on_delete=models.CASCADE, related_name='lineas')
    detalle_venta = models.ForeignKey(
        'productos.DetalleVenta', on_delete=models.PROTECT, related_name='devoluciones',
    )
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    reingresa_stock = models.BooleanField(
        "vuelve al stock", default=True,
        help_text="Desmárcalo si el producto llegó dañado: queda registrado como ajuste.",
    )
    precio_unitario = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Precio con IVA de la venta original",
    )

    objects = LineaDevolucionQuerySet.as_manager()

    class Meta:
        verbose_name = "Producto devuelto"
        verbose_name_plural = "Productos devueltos"
        constraints = [
            models.UniqueConstraint(
                fields=['devolucion', 'detalle_venta'], name='linea_devolucion_unica',
                violation_error_message="Ese producto ya está en la devolución; ajusta la cantidad.",
            ),
            models.CheckConstraint(condition=Q(cantidad__gt=0), name='linea_devolucion_cantidad_positiva'),
        ]

    @property
    def subtotal(self):
        return (self.cantidad or 0) * (self.precio_unitario or Decimal('0.00'))

    def clean(self):
        super().clean()
        if self.devolucion_id and self.detalle_venta_id \
                and self.detalle_venta.venta_id != self.devolucion.venta_id:
            raise ValidationError({'detalle_venta': "Ese producto no pertenece a la venta."})

    def _exigir_borrador(self):
        estado = Devolucion.objects.filter(pk=self.devolucion_id).values_list('estado', flat=True).first()
        if estado != Devolucion.Estado.BORRADOR:
            raise ValidationError("Una devolución confirmada no se modifica.")

    def save(self, *args, **kwargs):
        self._exigir_borrador()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self._exigir_borrador()
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.cantidad} × {self.detalle_venta.variacion}"
