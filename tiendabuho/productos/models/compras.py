"""
Proveedores y compras.

Reglas:
- Una compra se arma en BORRADOR (editable, no toca el stock).
- Al RECIBIRLA suma las unidades al stock (movimiento de ENTRADA) y recalcula
  el costo promedio ponderado de cada variación. Recibir dos veces no tiene efecto.
- Una compra recibida se puede ANULAR con motivo solo si sus unidades siguen
  disponibles; se retiran con un movimiento de AJUSTE y se revierte el costo.
- Los costos de la compra se escriben SIN IVA.
- Las compras recibidas o anuladas no se borran.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q, Sum
from django.db.models.functions import Lower
from django.utils import timezone

from .gastos import MEDIOS_PAGO_EGRESO
from .inventario import MovimientoInventario, bloquear_variaciones, mover_stock

DOS_DECIMALES = Decimal('0.01')


def promedio_ponderado(stock, costo_actual, cantidad, costo_nuevo):
    """Costo promedio después de recibir `cantidad` unidades a `costo_nuevo`."""
    if stock <= 0:
        return Decimal(costo_nuevo).quantize(DOS_DECIMALES, ROUND_HALF_UP)
    total = stock + cantidad
    valor = Decimal(stock) * costo_actual + Decimal(cantidad) * costo_nuevo
    return (valor / total).quantize(DOS_DECIMALES, ROUND_HALF_UP)


def revertir_promedio(stock, costo_actual, cantidad, costo_retirado):
    """
    Costo promedio después de retirar `cantidad` unidades que entraron a
    `costo_retirado`. Si no quedan unidades, o el resultado no tiene sentido
    (por ventas intermedias a otro costo), se conserva el costo actual.
    """
    restante = stock - cantidad
    if restante <= 0:
        return costo_actual
    valor = Decimal(stock) * costo_actual - Decimal(cantidad) * costo_retirado
    if valor < 0:
        return costo_actual
    return (valor / restante).quantize(DOS_DECIMALES, ROUND_HALF_UP)


class Proveedor(models.Model):
    nombre = models.CharField(max_length=150)
    nit = models.CharField(
        "NIT / documento", max_length=30, unique=True, null=True, blank=True,
    )
    contacto = models.CharField("persona de contacto", max_length=150, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    direccion = models.CharField(max_length=255, blank=True)
    activo = models.BooleanField(default=True)
    notas = models.TextField(blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Proveedor"
        verbose_name_plural = "Proveedores"
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                Lower('nombre'), name='proveedor_nombre_unico',
                violation_error_message="Ya existe un proveedor con ese nombre.",
            ),
        ]

    def _normalizar(self):
        self.nombre = (self.nombre or '').strip()
        self.nit = (self.nit or '').strip() or None

    def clean(self):
        super().clean()
        self._normalizar()

    def save(self, *args, **kwargs):
        self._normalizar()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class CompraQuerySet(models.QuerySet):
    def delete(self):
        if self.exclude(estado=Compra.Estado.BORRADOR).exists():
            raise ValidationError(
                "Solo se pueden borrar compras en borrador. Las recibidas se anulan."
            )
        return super().delete()


class Compra(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = 'BORRADOR', 'Borrador'
        RECIBIDA = 'RECIBIDA', 'Recibida'
        ANULADA = 'ANULADA', 'Anulada'

    proveedor = models.ForeignKey(Proveedor, on_delete=models.PROTECT, related_name='compras')
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    numero_factura = models.CharField("número de factura", max_length=50, blank=True)
    fecha_compra = models.DateField(default=timezone.localdate)
    total = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Suma de los detalles, sin IVA",
    )
    notas = models.TextField(blank=True)

    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='compras_creadas',
    )
    fecha_recepcion = models.DateTimeField(null=True, blank=True, editable=False)
    recibida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name='compras_recibidas',
    )
    motivo_anulacion = models.CharField(max_length=255, blank=True, editable=False)
    fecha_anulacion = models.DateTimeField(null=True, blank=True, editable=False)
    anulada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name='compras_anuladas',
    )

    # Pago al proveedor. Por defecto se paga al recibir; si es a crédito queda
    # como cuenta por pagar hasta que se marque como pagada.
    fecha_limite_pago = models.DateField(
        "fecha límite de pago", null=True, blank=True,
        help_text="Para compras a crédito: hasta cuándo hay plazo para pagarla.",
    )
    fecha_pago = models.DateField("fecha de pago", null=True, blank=True, editable=False)
    medio_pago = models.CharField("medio de pago", max_length=15, choices=MEDIOS_PAGO_EGRESO, blank=True,
                                  editable=False)
    pagada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name='compras_pagadas',
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    objects = CompraQuerySet.as_manager()

    class Meta:
        verbose_name = "Compra"
        verbose_name_plural = "Compras"
        ordering = ['-fecha_compra', '-id']
        constraints = [
            models.CheckConstraint(
                condition=~Q(estado='ANULADA') | ~Q(motivo_anulacion=''),
                name='compra_anulada_con_motivo',
            ),
            models.UniqueConstraint(
                fields=['proveedor', 'numero_factura'],
                condition=~Q(numero_factura='') & ~Q(estado='ANULADA'),
                name='compra_factura_unica_por_proveedor',
                violation_error_message="Ya hay una compra de este proveedor con ese número de factura.",
            ),
        ]

    def __str__(self):
        return f"Compra #{self.pk} · {self.proveedor}"

    @property
    def es_editable(self):
        return self.estado == self.Estado.BORRADOR

    @property
    def esta_pagada(self):
        return self.fecha_pago is not None

    @property
    def por_pagar(self):
        """Recibida y sin pagar: es una cuenta por pagar al proveedor."""
        return self.estado == self.Estado.RECIBIDA and self.fecha_pago is None

    def clean(self):
        super().clean()
        self.numero_factura = (self.numero_factura or '').strip()
        if self.pk is None and self.proveedor_id and not self.proveedor.activo:
            raise ValidationError({'proveedor': "El proveedor está inactivo."})

    def save(self, *args, **kwargs):
        self.numero_factura = (self.numero_factura or '').strip()
        if self.pk is None:
            if self.estado != self.Estado.BORRADOR:
                raise ValidationError("Una compra nueva empieza en borrador.")
        elif not getattr(self, '_cambio_de_estado_permitido', False):
            guardado = Compra.objects.filter(pk=self.pk).values_list('estado', flat=True).first()
            if guardado is not None and guardado != self.estado:
                raise ValidationError("El estado de una compra solo cambia al recibirla o anularla.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.estado != self.Estado.BORRADOR:
            raise ValidationError("Solo se pueden borrar compras en borrador. Las recibidas se anulan.")
        return super().delete(*args, **kwargs)

    def actualizar_total(self):
        total = self.detalles.aggregate(
            t=Sum(F('cantidad') * F('costo_unitario'), output_field=models.DecimalField())
        )['t'] or Decimal('0.00')
        Compra.objects.filter(pk=self.pk).update(total=total)
        self.total = total
        return total

    def _cambiar_estado(self, nuevo, **campos):
        self.estado = nuevo
        for nombre, valor in campos.items():
            setattr(self, nombre, valor)
        self._cambio_de_estado_permitido = True
        try:
            self.save(update_fields=['estado', 'fecha_actualizacion', *campos])
        finally:
            self._cambio_de_estado_permitido = False

    def _bloquear(self):
        compra = Compra.objects.select_for_update().get(pk=self.pk)
        self.__dict__.update({
            f.attname: getattr(compra, f.attname) for f in self._meta.concrete_fields
        })
        return self

    def recibir(self, usuario=None, pagar=True, fecha_pago=None, medio_pago=''):
        """
        Suma las unidades al stock y recalcula el costo promedio. Devuelve False si ya estaba recibida.
        Por defecto queda pagada el día de la recepción; con pagar=False queda por pagar.
        """
        from .variacion import Variacion

        if pagar and fecha_pago and fecha_pago > timezone.localdate():
            raise ValidationError({'fecha_pago': "La fecha de pago no puede ser futura."})
        with transaction.atomic():
            self._bloquear()
            if self.estado == self.Estado.RECIBIDA:
                return False
            if self.estado != self.Estado.BORRADOR:
                raise ValidationError("Una compra anulada no se puede recibir.")
            detalles = list(self.detalles.all())
            if not detalles:
                raise ValidationError("La compra no tiene productos.")

            variaciones = bloquear_variaciones(d.variacion_id for d in detalles)
            for d in detalles:
                v = variaciones[d.variacion_id]
                nuevo = promedio_ponderado(v.stock, v.costo_promedio, d.cantidad, d.costo_unitario)
                Variacion.objects.filter(pk=v.pk).update(costo_promedio=nuevo)

            mover_stock(
                {d.variacion_id: d.cantidad for d in detalles},
                MovimientoInventario.Tipo.ENTRADA,
                f"Compra #{self.pk} a {self.proveedor}"
                + (f" (factura {self.numero_factura})" if self.numero_factura else ""),
                usuario=usuario, compra=self,
            )
            campos = {'fecha_recepcion': timezone.now(), 'recibida_por': usuario}
            if pagar:
                campos.update(fecha_pago=fecha_pago or timezone.localdate(), medio_pago=medio_pago or '',
                              pagada_por=usuario)
            self._cambiar_estado(self.Estado.RECIBIDA, **campos)
            return True

    def pagar(self, usuario=None, fecha_pago=None, medio_pago=''):
        """Marca como pagada una compra recibida que estaba por pagar."""
        with transaction.atomic():
            self._bloquear()
            if self.estado != self.Estado.RECIBIDA:
                raise ValidationError("Solo se pagan compras recibidas.")
            if self.fecha_pago is not None:
                raise ValidationError("La compra ya está pagada.")
            fecha_pago = fecha_pago or timezone.localdate()
            if fecha_pago > timezone.localdate():
                raise ValidationError({'fecha_pago': "La fecha de pago no puede ser futura."})
            self.fecha_pago, self.medio_pago, self.pagada_por = fecha_pago, medio_pago or '', usuario
            Compra.objects.filter(pk=self.pk).update(
                fecha_pago=self.fecha_pago, medio_pago=self.medio_pago, pagada_por=usuario,
                fecha_actualizacion=timezone.now(),
            )

    def anular(self, motivo, usuario=None):
        """Anula la compra. Si estaba recibida retira sus unidades y revierte el costo."""
        from .variacion import Variacion

        motivo = (motivo or '').strip()
        if not motivo:
            raise ValidationError("Indica el motivo de la anulación.")
        with transaction.atomic():
            self._bloquear()
            if self.estado == self.Estado.ANULADA:
                raise ValidationError("La compra ya está anulada.")
            if self.estado == self.Estado.RECIBIDA:
                detalles = list(self.detalles.all())
                variaciones = bloquear_variaciones(d.variacion_id for d in detalles)
                # Primero se valida el stock (mover_stock no aplica nada si falta)
                movimientos = mover_stock(
                    {d.variacion_id: -d.cantidad for d in detalles},
                    MovimientoInventario.Tipo.AJUSTE,
                    f"Anulación de la compra #{self.pk}: {motivo}",
                    usuario=usuario, compra=self, respetar_apartadas=True,
                )
                if movimientos:
                    for d in detalles:
                        v = variaciones[d.variacion_id]
                        nuevo = revertir_promedio(v.stock, v.costo_promedio, d.cantidad, d.costo_unitario)
                        Variacion.objects.filter(pk=v.pk).update(costo_promedio=nuevo)
            self._cambiar_estado(
                self.Estado.ANULADA, motivo_anulacion=motivo[:255],
                fecha_anulacion=timezone.now(), anulada_por=usuario,
            )


class DetalleCompraQuerySet(models.QuerySet):
    def delete(self):
        if self.exclude(compra__estado=Compra.Estado.BORRADOR).exists():
            raise ValidationError("Solo se pueden quitar productos de compras en borrador.")
        compras = list(Compra.objects.filter(pk__in=self.values('compra_id')))
        resultado = super().delete()
        for compra in compras:
            compra.actualizar_total()
        return resultado


class DetalleCompra(models.Model):
    compra = models.ForeignKey(Compra, on_delete=models.CASCADE, related_name='detalles')
    variacion = models.ForeignKey(
        'productos.Variacion', on_delete=models.PROTECT, related_name='detalles_compra',
    )
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    costo_unitario = models.DecimalField(
        max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Costo por unidad SIN IVA",
    )

    objects = DetalleCompraQuerySet.as_manager()

    class Meta:
        verbose_name = "Detalle de compra"
        verbose_name_plural = "Detalles de compra"
        constraints = [
            models.UniqueConstraint(
                fields=['compra', 'variacion'], name='detalle_compra_variacion_unica',
                violation_error_message="Esta variación ya está en la compra; ajusta la cantidad.",
            ),
            models.CheckConstraint(condition=Q(cantidad__gt=0), name='detalle_compra_cantidad_positiva'),
            models.CheckConstraint(condition=Q(costo_unitario__gte=0), name='detalle_compra_costo_no_negativo'),
        ]

    @property
    def subtotal(self):
        return (self.cantidad or 0) * (self.costo_unitario or Decimal('0.00'))

    def _exigir_borrador(self):
        estado = Compra.objects.select_for_update().filter(pk=self.compra_id) \
            .values_list('estado', flat=True).first()
        if estado != Compra.Estado.BORRADOR:
            raise ValidationError("La compra ya no está en borrador; no se pueden cambiar sus productos.")

    def save(self, *args, **kwargs):
        with transaction.atomic():
            self._exigir_borrador()
            super().save(*args, **kwargs)
            self.compra.actualizar_total()

    def delete(self, *args, **kwargs):
        with transaction.atomic():
            self._exigir_borrador()
            resultado = super().delete(*args, **kwargs)
            self.compra.actualizar_total()
            return resultado

    def __str__(self):
        return f"{self.cantidad} × {self.variacion}"
