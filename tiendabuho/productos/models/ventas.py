"""
Ventas en dos canales: en línea (ONLINE) y en la tienda física (TIENDA).

Flujo:
- TIENDA: ABIERTA (no aparta unidades) -> PAGADA (se descuenta el stock al
  cobrar) -> ENTREGADA.
- ONLINE: PENDIENTE_PAGO (aparta unidades hasta que vence la reserva) ->
  PAGADA (se descuenta el stock) -> ENVIADA -> ENTREGADA.
  Si la reserva vence sin pago, el pedido pasa a VENCIDA. Si el pago llega
  tarde y hay unidades, se acepta; si no, queda REQUIERE_REEMBOLSO.
- Las ventas no se borran: se cancelan con un motivo, hasta antes de
  entregarse. Si el stock ya se había descontado, vuelve una sola vez.

El servidor calcula siempre precios y totales; los precios, el IVA, el
descuento y el costo quedan congelados en cada detalle.
"""
import secrets
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q, Sum
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from .configuracion import (
    costo_envio_para, descuento_max_vendedor_actual, mensaje_envio_por_zona, minutos_reserva_actual,
)
from .inventario import (
    MovimientoInventario, bloquear_variaciones, mensaje_sin_unidades, mover_stock,
    unidades_apartadas,
)
from .producto import Producto
from .variacion import Variacion

TIPO_ENVIO = [
    ('LOCAL', 'Recoger en tienda'),
    ('ENVIO', 'Envío a domicilio'),
]

MENSAJE_NO_SE_BORRA = "Las ventas no se borran: cancélalas con un motivo."


def mensaje_producto_inactivo(variacion):
    return f"El producto «{variacion.producto.nombre}» no está disponible para la venta (está inactivo)."

# Sin letras ni números que se confundan (0/O, 1/I/L)
ALFABETO_CODIGO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def generar_codigo_venta():
    """Código público del pedido, difícil de adivinar: BUHO-XXXXXXXX (31^8 ≈ 8,5 billones)."""
    return "BUHO-" + "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(8))


class VentaQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError(MENSAJE_NO_SE_BORRA)


# ========== MODELO CABEZA: VENTA ==========
class Venta(models.Model):
    class Canal(models.TextChoices):
        ONLINE = 'ONLINE', 'En línea'
        TIENDA = 'TIENDA', 'Tienda física'

    class Origen(models.TextChoices):
        TIENDA_FISICA = 'TIENDA_FISICA', 'Tienda física'
        WEB = 'WEB', 'Página web'
        INSTAGRAM = 'INSTAGRAM', 'Instagram'
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        FERIA = 'FERIA', 'Feria'
        OTRO = 'OTRO', 'Otro'

    class Estado(models.TextChoices):
        ABIERTA = 'ABIERTA', 'Abierta'
        PENDIENTE_PAGO = 'PENDIENTE_PAGO', 'Pendiente de pago'
        PAGADA = 'PAGADA', 'Pagada'
        ENVIADA = 'ENVIADA', 'Enviada'
        ENTREGADA = 'ENTREGADA', 'Entregada'
        VENCIDA = 'VENCIDA', 'Vencida'
        REQUIERE_REEMBOLSO = 'REQUIERE_REEMBOLSO', 'Requiere reembolso'
        CANCELADA = 'CANCELADA', 'Cancelada'

    # Estados en los que todavía se pueden cambiar los productos
    ESTADOS_EDITABLES = {Estado.ABIERTA, Estado.PENDIENTE_PAGO}
    # Estados en los que se pueden registrar pagos nuevos
    ESTADOS_QUE_ACEPTAN_PAGOS = {Estado.ABIERTA, Estado.PENDIENTE_PAGO, Estado.VENCIDA}
    # Se puede cancelar hasta antes de entregar
    ESTADOS_CANCELABLES = {
        Estado.ABIERTA, Estado.PENDIENTE_PAGO, Estado.VENCIDA,
        Estado.REQUIERE_REEMBOLSO, Estado.PAGADA, Estado.ENVIADA,
    }

    codigo = models.CharField(
        "código", max_length=20, unique=True, default=generar_codigo_venta, editable=False,
        help_text="Código público del pedido: con él y el correo, el cliente consulta su pedido sin cuenta.",
    )
    canal = models.CharField(max_length=10, choices=Canal.choices, default=Canal.TIENDA)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ABIERTA)
    origen = models.CharField(
        max_length=15, choices=Origen.choices, blank=True,
        help_text="Por dónde llegó la venta. Los pedidos en línea son siempre «Página web»; "
                  "en la caja el vendedor puede elegir otro (por defecto, «Tienda física»).",
    )

    # Cliente: la cuenta es opcional; los datos se guardan copiados en la venta
    cliente = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='pedidos', help_text="Cuenta del cliente (opcional)",
    )
    nombre_cliente = models.CharField(max_length=150)
    email_cliente = models.EmailField(blank=True)
    telefono_cliente = models.CharField(max_length=30, blank=True)

    # Vendedor: obligatorio en tienda, vacío en línea
    vendedor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='ventas_realizadas',
        help_text="Obligatorio en ventas de tienda; vacío en pedidos en línea",
    )

    fecha_venta = models.DateTimeField(default=timezone.now)

    # Entrega
    tipo_envio = models.CharField(max_length=10, choices=TIPO_ENVIO, default='LOCAL')
    direccion_envio = models.CharField(max_length=255, blank=True)
    ciudad_envio = models.CharField(max_length=100, blank=True)

    # Totales (los calcula el servidor)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Suma de los productos sin IVA",
    )
    total_iva = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
    )
    costo_envio = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Sin IVA; se suma aparte",
    )
    # El costo del envío depende de la zona: el personal lo escribe en cada venta.
    # Mientras no lo haga se usa el sugerido de la configuración, y un pedido en
    # línea con envío no se puede pagar.
    costo_envio_manual = models.DecimalField(
        "costo de envío de la zona", max_digits=12, decimal_places=2, null=True, blank=True,
        editable=False, validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Lo escribe el personal según la zona. Vacío = costo sugerido de la configuración.",
    )
    costo_envio_confirmado = models.BooleanField(
        "envío confirmado", default=False, editable=False,
        help_text="El personal ya confirmó el costo del envío para la zona del cliente.",
    )
    total_venta = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Subtotal + IVA + envío",
    )

    # Reserva (pedidos en línea) y stock
    reserva_vence_en = models.DateTimeField(null=True, blank=True, editable=False)
    stock_descontado = models.BooleanField(default=False, editable=False)
    fecha_pago = models.DateTimeField(null=True, blank=True, editable=False)

    # Cancelación
    motivo_cancelacion = models.TextField(blank=True, editable=False)
    fecha_cancelacion = models.DateTimeField(null=True, blank=True, editable=False)
    cancelada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='ventas_canceladas', editable=False,
    )

    notas = models.TextField(blank=True, help_text="Notas adicionales de la venta")

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    objects = VentaQuerySet.as_manager()

    class Meta:
        verbose_name = "Venta"
        verbose_name_plural = "Ventas"
        ordering = ['-fecha_venta']
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(canal='TIENDA', vendedor__isnull=False)
                    | Q(canal='ONLINE', vendedor__isnull=True)
                ),
                name='venta_vendedor_segun_canal',
                violation_error_message="Una venta en tienda exige vendedor y un pedido en línea no lleva vendedor.",
            ),
            models.CheckConstraint(
                condition=~Q(estado='CANCELADA') | ~Q(motivo_cancelacion=''),
                name='venta_cancelada_con_motivo',
            ),
            models.CheckConstraint(
                condition=Q(canal='ONLINE', origen='WEB') | (Q(canal='TIENDA') & ~Q(origen__in=['WEB', ''])),
                name='venta_origen_segun_canal',
                violation_error_message="Un pedido en línea viene de la página web; una venta en tienda no.",
            ),
        ]

    # ========== VALIDACIÓN ==========

    def origen_por_defecto(self):
        return self.Origen.WEB if self.canal == self.Canal.ONLINE else self.Origen.TIENDA_FISICA

    def clean(self):
        if not self.origen:
            self.origen = self.origen_por_defecto()
        super().clean()
        errores = {}
        if self.canal == self.Canal.TIENDA:
            if not self.vendedor_id:
                errores['vendedor'] = "Una venta en tienda exige vendedor."
            if self.origen == self.Origen.WEB:
                errores['origen'] = "Las ventas de la página web son pedidos en línea; elige otro origen."
        else:
            if self.vendedor_id:
                errores['vendedor'] = "Un pedido en línea no lleva vendedor."
            if self.origen != self.Origen.WEB:
                errores['origen'] = "Un pedido en línea siempre viene de la página web."
            for campo, nombre in (
                ('nombre_cliente', 'el nombre'), ('email_cliente', 'el correo'),
                ('telefono_cliente', 'el teléfono'),
            ):
                if not (getattr(self, campo) or '').strip():
                    errores[campo] = f"Un pedido en línea exige {nombre} del cliente."
        if self.tipo_envio == 'ENVIO':
            if not self.direccion_envio.strip():
                errores['direccion_envio'] = "El envío a domicilio exige dirección."
            if not self.ciudad_envio.strip():
                errores['ciudad_envio'] = "El envío a domicilio exige ciudad."
        if errores:
            raise ValidationError(errores)

    # ========== GUARDAR (sin cambios de estado sueltos) ==========

    def save(self, *args, **kwargs):
        if not self.origen:
            self.origen = self.origen_por_defecto()
        if self.pk is None:
            if self.canal == self.Canal.ONLINE:
                self.estado = self.Estado.PENDIENTE_PAGO
                self.reserva_vence_en = timezone.now() + timedelta(minutes=minutos_reserva_actual())
            else:
                self.estado = self.Estado.ABIERTA
        elif not getattr(self, '_cambio_de_estado_permitido', False):
            estado_guardado = Venta.objects.filter(pk=self.pk).values_list('estado', flat=True).first()
            if estado_guardado is not None and estado_guardado != self.estado:
                raise ValidationError(
                    "El estado de una venta solo cambia con sus acciones "
                    "(cobrar, confirmar pago, enviar, entregar o cancelar)."
                )
        if self.pk and self.estado in self.ESTADOS_EDITABLES:
            self.calcular_totales()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(MENSAJE_NO_SE_BORRA)

    def _cambiar_estado(self, nuevo, **campos):
        self.estado = nuevo
        for nombre, valor in campos.items():
            setattr(self, nombre, valor)
        self._cambio_de_estado_permitido = True
        try:
            self.save(update_fields=['estado', 'fecha_actualizacion', *campos.keys()])
        finally:
            self._cambio_de_estado_permitido = False

    def _bloquear(self):
        """Bloquea la fila y recarga el estado guardado (dentro de transaction.atomic)."""
        actual = Venta.objects.select_for_update().get(pk=self.pk)
        for campo in ('estado', 'stock_descontado', 'reserva_vence_en', 'total_venta'):
            setattr(self, campo, getattr(actual, campo))

    # ========== TOTALES ==========

    @property
    def esta_cancelada(self):
        return self.estado == self.Estado.CANCELADA

    @property
    def es_editable(self):
        return self.estado in self.ESTADOS_EDITABLES

    @property
    def reserva_activa(self):
        return (
            self.canal == self.Canal.ONLINE
            and self.estado == self.Estado.PENDIENTE_PAGO
            and self.reserva_vence_en is not None
            and self.reserva_vence_en > timezone.now()
        )

    def _redondear(self, valor):
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def calcular_totales(self):
        """Recalcula subtotal, IVA, envío y total con los precios congelados de los detalles."""
        subtotal = Decimal('0.00')
        total_iva = Decimal('0.00')
        if self.pk:
            for detalle in self.detalles.all():
                subtotal += detalle.subtotal_sin_iva
                total_iva += detalle.total_iva
        self.subtotal = self._redondear(subtotal)
        self.total_iva = self._redondear(total_iva)
        productos = self.subtotal + self.total_iva
        if self.tipo_envio == 'ENVIO' and self.costo_envio_manual is not None:
            self.costo_envio = self._redondear(self.costo_envio_manual)
        elif self.tipo_envio == 'ENVIO' and productos > 0:
            self.costo_envio = self._redondear(costo_envio_para(productos))
        else:
            self.costo_envio = Decimal('0.00')
        self.total_venta = self._redondear(productos + self.costo_envio)

    def actualizar_totales(self):
        """Recalcula y guarda solo los totales. Después de pagar, quedan congelados."""
        estado = Venta.objects.filter(pk=self.pk).values_list('estado', flat=True).first()
        if estado not in self.ESTADOS_EDITABLES:
            return
        self.calcular_totales()
        Venta.objects.filter(pk=self.pk).update(
            subtotal=self.subtotal, total_iva=self.total_iva,
            costo_envio=self.costo_envio, total_venta=self.total_venta,
        )

    @property
    def envio_por_confirmar(self):
        """Pedido en línea con envío cuyo costo (según la zona) aún no confirma el personal."""
        return (self.canal == self.Canal.ONLINE and self.tipo_envio == 'ENVIO'
                and not self.costo_envio_confirmado)

    @property
    def mensaje_envio(self):
        return mensaje_envio_por_zona() if self.envio_por_confirmar else ''

    def fijar_costo_envio(self, monto, usuario=None):
        """
        El personal escribe el costo del envío para la zona del cliente. En un
        pedido en línea esto lo deja listo para pagar: se renueva la reserva y el
        pago pendiente pasa a cubrir productos + envío.
        """
        from .pagos import Pago

        monto = Decimal(monto)
        if monto < 0:
            raise ValidationError({'costo_envio': "El costo de envío no puede ser negativo."})
        with transaction.atomic():
            self._bloquear()
            if self.tipo_envio != 'ENVIO':
                raise ValidationError("Esta venta no lleva envío a domicilio.")
            if self.estado not in self.ESTADOS_EDITABLES:
                raise ValidationError(
                    f"No se puede cambiar el envío de una venta {self.get_estado_display().lower()}."
                )
            campos = {'costo_envio_manual': monto, 'costo_envio_confirmado': True}
            if self.canal == self.Canal.ONLINE:
                if not self.reserva_activa:
                    raise ValidationError("La reserva de este pedido venció: el cliente debe crear un pedido nuevo.")
                # Las unidades siguen apartadas para este pedido: se le da el plazo completo para pagar
                campos['reserva_vence_en'] = timezone.now() + timedelta(minutes=minutos_reserva_actual())
            for nombre, valor in campos.items():
                setattr(self, nombre, valor)
            self.calcular_totales()
            Venta.objects.filter(pk=self.pk).update(
                **campos, subtotal=self.subtotal, total_iva=self.total_iva,
                costo_envio=self.costo_envio, total_venta=self.total_venta,
            )
            pendientes = list(Pago.objects.select_for_update(of=('self',))
                              .filter(venta_id=self.pk, estado=Pago.Estado.PENDIENTE))
            if len(pendientes) == 1 and self.saldo_pendiente > 0:
                Pago.objects.filter(pk=pendientes[0].pk).update(monto=self.saldo_pendiente)

    @property
    def total_pagado(self):
        from .pagos import Pago
        total = self.pagos.filter(estado=Pago.Estado.CONFIRMADO).aggregate(t=Sum('monto'))['t']
        return total or Decimal('0.00')

    @property
    def saldo_pendiente(self):
        return max(self.total_venta - self.total_pagado, Decimal('0.00'))

    def _cantidades_por_variacion(self):
        cantidades = defaultdict(int)
        for variacion_id, cantidad in self.detalles.values_list('variacion_id', 'cantidad'):
            cantidades[variacion_id] += cantidad
        return cantidades

    # ========== ACCIONES ==========

    def registrar_pago_confirmado(self, usuario=None):
        """
        Lo llama Pago.confirmar(). Si los pagos confirmados cubren el total,
        la venta queda PAGADA y se descuenta el stock.
        """
        with transaction.atomic():
            self._bloquear()
            if self.estado not in self.ESTADOS_QUE_ACEPTAN_PAGOS:
                return
            if not self.detalles.exists() or self.total_pagado < self.total_venta:
                return  # Pago parcial: la venta sigue pendiente
            cantidades = self._cantidades_por_variacion()
            try:
                with transaction.atomic():
                    mover_stock(
                        {vid: -cant for vid, cant in cantidades.items()},
                        MovimientoInventario.Tipo.VENTA,
                        f"Venta #{self.pk} ({self.get_canal_display().lower()})",
                        usuario=usuario, venta=self, respetar_apartadas=True,
                    )
            except ValidationError:
                if self.canal == self.Canal.TIENDA:
                    raise  # En tienda no se puede cobrar sin unidades
                # En línea el dinero ya llegó: queda para que un administrador reembolse
                self._cambiar_estado(self.Estado.REQUIERE_REEMBOLSO, reserva_vence_en=None)
                return
            self._cambiar_estado(
                self.Estado.PAGADA, stock_descontado=True,
                fecha_pago=timezone.now(), reserva_vence_en=None,
            )

    def cancelar(self, motivo, usuario=None):
        motivo = (motivo or '').strip()
        if not motivo:
            raise ValidationError("Para cancelar una venta hay que indicar el motivo.")
        with transaction.atomic():
            self._bloquear()
            if self.estado not in self.ESTADOS_CANCELABLES:
                raise ValidationError(
                    f"No se puede cancelar una venta {self.get_estado_display().lower()}."
                    + (" Usa una devolución." if self.estado == self.Estado.ENTREGADA else "")
                )
            if self.devoluciones.filter(estado='CONFIRMADA').exists():
                raise ValidationError(
                    "Esta venta tiene devoluciones o cambios confirmados: no se cancela, "
                    "registra otra devolución."
                )
            if hasattr(self, 'cambio_de'):
                raise ValidationError(
                    "Esta venta es el cambio de otra venta: no se cancela; agrega los productos y ciérrala."
                )
            campos = {
                'motivo_cancelacion': motivo, 'fecha_cancelacion': timezone.now(),
                'cancelada_por': usuario, 'reserva_vence_en': None,
            }
            if self.stock_descontado:
                # Las unidades regresan una sola vez (stock_descontado pasa a False)
                mover_stock(
                    {vid: cant for vid, cant in self._cantidades_por_variacion().items()},
                    MovimientoInventario.Tipo.DEVOLUCION,
                    f"Cancelación de la venta #{self.pk}: {motivo}"[:255],
                    usuario=usuario, venta=self,
                )
                campos['stock_descontado'] = False
            self._cambiar_estado(self.Estado.CANCELADA, **campos)

    def marcar_enviada(self, usuario=None):
        with transaction.atomic():
            self._bloquear()
            if self.estado != self.Estado.PAGADA:
                raise ValidationError("Solo se puede enviar una venta pagada.")
            if self.tipo_envio != 'ENVIO':
                raise ValidationError("Esta venta es para recoger en tienda: márcala como entregada.")
            self._cambiar_estado(self.Estado.ENVIADA)

    def marcar_entregada(self, usuario=None):
        with transaction.atomic():
            self._bloquear()
            if self.estado not in (self.Estado.PAGADA, self.Estado.ENVIADA):
                raise ValidationError("Solo se puede entregar una venta pagada o enviada.")
            self._cambiar_estado(self.Estado.ENTREGADA)

    @classmethod
    def marcar_reservas_vencidas(cls, ahora=None):
        """
        Pasa a VENCIDA los pedidos en línea cuya reserva ya venció. Las
        unidades ya no contaban como apartadas; esto solo actualiza el estado.
        """
        ahora = ahora or timezone.now()
        return cls.objects.filter(
            canal=cls.Canal.ONLINE, estado=cls.Estado.PENDIENTE_PAGO,
            reserva_vence_en__lte=ahora,
        ).update(estado=cls.Estado.VENCIDA, fecha_actualizacion=ahora)

    def __str__(self):
        return f"Venta #{self.pk} - {self.nombre_cliente} - {self.fecha_venta.strftime('%d/%m/%Y')}"


# ========== MODELO HIJO: DETALLE DE VENTA ==========
MENSAJE_DETALLE_CERRADO = "No se pueden quitar productos de una venta que ya no está abierta."


class DetalleVentaQuerySet(models.QuerySet):
    def delete(self):
        # Se valida ANTES de borrar (un error dentro del borrado rompería la transacción)
        if self.exclude(venta__estado__in=Venta.ESTADOS_EDITABLES).exists():
            raise ValidationError(MENSAJE_DETALLE_CERRADO)
        return super().delete()


class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name='detalles')
    variacion = models.ForeignKey(Variacion, on_delete=models.PROTECT, related_name='detalles_venta')
    cantidad = models.PositiveIntegerField(
        default=1, validators=[MinValueValidator(1)], help_text="Cantidad de unidades vendidas"
    )

    # Valores CONGELADOS al agregar el producto (no cambian después)
    precio_sin_iva = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Precio unitario sin IVA, ya con descuento",
    )
    descuento_unitario = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Descuento por unidad aplicado al precio base",
    )
    iva_porcentaje = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal('0.00'), editable=False,
    )
    iva_monto = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="IVA por unidad",
    )
    precio_final = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Precio final por unidad",
    )
    costo_unitario = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Costo por unidad al momento de la venta",
    )

    # Descuento manual en caja: un monto para toda la línea (con IVA), que se
    # suma al descuento automático. Se reparte entre el precio sin IVA y el IVA.
    descuento_manual = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Descuento manual de toda la línea, con IVA",
    )
    descuento_manual_sin_iva = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False,
        help_text="Parte del descuento manual que corresponde al precio sin IVA",
    )
    descuento_manual_motivo = models.CharField(
        "motivo del descuento manual", max_length=255, blank=True, editable=False,
    )
    descuento_manual_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name='descuentos_manuales', verbose_name="descuento manual dado por",
    )

    objects = DetalleVentaQuerySet.as_manager()

    class Meta:
        verbose_name = "Detalle de Venta"
        verbose_name_plural = "Detalles de Venta"
        constraints = [
            models.CheckConstraint(
                condition=Q(descuento_manual__gte=0), name='detalle_descuento_manual_no_negativo',
            ),
            models.CheckConstraint(
                condition=Q(descuento_manual=0) | ~Q(descuento_manual_motivo=''),
                name='detalle_descuento_manual_con_motivo',
                violation_error_message="El descuento manual exige un motivo.",
            ),
        ]

    # ---------- totales de la línea ----------

    @property
    def total_bruto(self):
        """Lo que paga el cliente por la línea antes del descuento manual (con IVA)."""
        return self.precio_final * self.cantidad

    @property
    def total_linea(self):
        """Lo que paga el cliente por la línea, con el descuento manual."""
        return self.total_bruto - self.descuento_manual

    @property
    def subtotal_sin_iva(self):
        return self.precio_sin_iva * self.cantidad - self.descuento_manual_sin_iva

    @property
    def total_iva(self):
        return self.iva_monto * self.cantidad - (self.descuento_manual - self.descuento_manual_sin_iva)

    def precio_pagado_por_unidad(self):
        """Lo que pagó el cliente por cada unidad (con IVA), redondeado hacia abajo."""
        if not self.cantidad:
            return Decimal('0.00')
        return (self.total_linea / self.cantidad).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

    def precio_sin_iva_pagado_por_unidad(self):
        if not self.cantidad:
            return Decimal('0.00')
        return (self.subtotal_sin_iva / self.cantidad).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

    # ---------- descuento manual ----------

    def _repartir_descuento_manual(self):
        factor = Decimal('1') + (self.iva_porcentaje or Decimal('0')) / Decimal('100')
        self.descuento_manual_sin_iva = (self.descuento_manual / factor).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )

    def limite_descuento_vendedor(self):
        """Máximo que puede descontar un vendedor en esta línea, con la cantidad actual."""
        porcentaje = descuento_max_vendedor_actual()
        return (self.total_bruto * porcentaje / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_DOWN)

    def validar_descuento_manual(self, usuario):
        """
        Revisa el descuento manual actual contra la cantidad actual.
        `usuario` es quien da el descuento: si no es administrador, rige el límite
        de la configuración (PermissionDenied). Nunca puede dejar la línea en negativo.
        """
        if self.descuento_manual < 0:
            raise ValidationError({'descuento_manual': "El descuento no puede ser negativo."})
        if self.descuento_manual > self.total_bruto:
            raise ValidationError({'descuento_manual': (
                f"El descuento (${float(self.descuento_manual):,.0f}) no puede ser mayor que el "
                f"precio de la línea (${float(self.total_bruto):,.0f})."
            )})
        if self.descuento_manual > 0 and not self.descuento_manual_motivo.strip():
            raise ValidationError({'motivo': "Indica el motivo del descuento."})
        if self.descuento_manual > 0 and not es_admin(usuario):
            limite = self.limite_descuento_vendedor()
            if self.descuento_manual > limite:
                raise PermissionDenied(
                    f"Como vendedor puedes descontar hasta el {descuento_max_vendedor_actual():.0f} % "
                    f"de la línea (${float(limite):,.0f}). Para un descuento mayor, pídeselo a un administrador."
                )

    def aplicar_descuento_manual(self, monto, motivo, usuario):
        """Cambia el descuento manual de la línea (0 lo quita) y guarda."""
        self.descuento_manual = Decimal(monto)
        self.descuento_manual_motivo = (motivo or '').strip() if self.descuento_manual > 0 else ''
        self.descuento_manual_por = usuario if self.descuento_manual > 0 else None
        self.validar_descuento_manual(usuario)
        self.save()

    def _congelar_precios(self, v):
        """Copia precio, IVA, descuento y costo de la variación tal como está en la base."""
        self.precio_sin_iva = v.subtotal
        self.descuento_unitario = v.descuento_monto
        self.iva_porcentaje = v.tasa_iva  # 0 si la variación no aplica IVA
        self.iva_monto = v.iva_monto
        self.precio_final = v.precio_final_calculado
        self.costo_unitario = v.costo_venta_unitario

    def save(self, *args, **kwargs):
        with transaction.atomic():
            venta = Venta.objects.select_for_update().get(pk=self.venta_id)
            if not venta.es_editable:
                raise ValidationError(
                    f"No se pueden cambiar los productos de una venta {venta.get_estado_display().lower()}."
                )
            if venta.canal == Venta.Canal.ONLINE and not venta.reserva_activa:
                raise ValidationError("La reserva de este pedido venció: crea un pedido nuevo.")

            anterior = None
            if self.pk:
                anterior = (
                    DetalleVenta.objects.filter(pk=self.pk).values('variacion_id', 'cantidad').first()
                )

            # Las unidades de esta venta para la variación no pueden superar las disponibles
            variacion = bloquear_variaciones([self.variacion_id])[self.variacion_id]

            # Un producto inactivo nunca se vende: ni línea nueva, ni otra variación, ni más
            # unidades. Sí se puede bajar la cantidad o quitar la línea.
            agrega_unidades = (
                anterior is None or anterior['variacion_id'] != self.variacion_id
                or self.cantidad > anterior['cantidad']
            )
            if agrega_unidades and not Producto.objects.filter(pk=variacion.producto_id, activo=True).exists():
                raise ValidationError(mensaje_producto_inactivo(variacion), code='producto_inactivo')
            apartadas_otros = unidades_apartadas([self.variacion_id], excluir_venta_id=venta.pk)
            otras_lineas = (
                DetalleVenta.objects.filter(venta=venta, variacion_id=self.variacion_id)
                .exclude(pk=self.pk).aggregate(t=Sum('cantidad'))['t'] or 0
            )
            disponibles = variacion.stock - apartadas_otros.get(self.variacion_id, 0)
            if otras_lineas + self.cantidad > disponibles:
                raise ValidationError(
                    mensaje_sin_unidades(variacion, disponibles - otras_lineas, self.cantidad),
                    code='stock_insuficiente',
                )

            if anterior is None or anterior['variacion_id'] != self.variacion_id:
                self._congelar_precios(variacion)  # La recién bloqueada, no una copia vieja
            if self.descuento_manual > self.total_bruto:
                raise ValidationError(
                    "El descuento manual no puede ser mayor que el precio de la línea: "
                    "quítalo o redúcelo antes de bajar la cantidad.",
                    code='descuento_mayor_que_linea',
                )
            self._repartir_descuento_manual()
            super().save(*args, **kwargs)
            venta.actualizar_totales()

        # Mantener al día los totales de la venta que tenga cargada quien llamó
        if 'venta' in self._state.fields_cache:
            for campo in ('subtotal', 'total_iva', 'costo_envio', 'total_venta'):
                setattr(self.venta, campo, getattr(venta, campo))

    def delete(self, *args, **kwargs):
        estado = Venta.objects.filter(pk=self.venta_id).values_list('estado', flat=True).first()
        if estado is not None and estado not in Venta.ESTADOS_EDITABLES:
            raise ValidationError(MENSAJE_DETALLE_CERRADO)
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.variacion} x{self.cantidad} - ${float(self.precio_final):,.0f}"


def es_admin(usuario):
    """Administrador de la tienda (igual que api.permisos.es_administrador)."""
    return bool(usuario and usuario.is_authenticated) and (
        usuario.is_superuser or getattr(usuario, 'rol', None) == 'ADMINISTRADOR'
    )


# ========== SEÑALES DE BORRADO DE DETALLES ==========

@receiver(post_delete, sender=DetalleVenta)
def recalcular_totales_al_borrar_detalle(sender, instance, **kwargs):
    venta = Venta.objects.filter(pk=instance.venta_id).first()
    if venta is not None:
        venta.actualizar_totales()
