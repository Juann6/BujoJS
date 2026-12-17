import uuid
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from decimal import Decimal, ROUND_HALF_UP
from .producto import Producto
from .color import Color
from .talla import Talla
from .descuento import Descuento
from .configuracion import margen_por_defecto, iva_por_defecto, unidad_redondeo_actual

PREFIJO_SKU = "BUHO-"
DOS_DECIMALES = Decimal('0.01')


def sku_automatico(pk):
    return f"{PREFIJO_SKU}{pk:06d}"

class Variacion(models.Model):
    # ========== RELACIONES BÁSICAS ==========
    producto = models.ForeignKey(
        Producto,
        on_delete=models.CASCADE,
        related_name="variaciones"
    )
    color = models.ForeignKey(Color, on_delete=models.PROTECT)
    talla = models.ForeignKey(Talla, on_delete=models.PROTECT)
    
    # ========== IDENTIFICACIÓN ==========
    sku = models.CharField(
        "SKU",
        max_length=40,
        unique=True,
        blank=True,
        validators=[RegexValidator(
            r'^[A-Za-z0-9][A-Za-z0-9._/-]*$',
            "El SKU solo puede tener letras, números, punto, guion, guion bajo y barra.",
        )],
        help_text=f"Déjalo vacío para generarlo automáticamente ({PREFIJO_SKU}000123). "
                  "Se guarda en mayúsculas.",
    )
    codigo_barras = models.CharField(
        "código de barras",
        max_length=64,
        unique=True,
        null=True,
        blank=True,
        help_text="Opcional. Si se llena, no puede repetirse.",
    )

    # ========== CAMPOS DE ENTRADA (EDITABLES) ==========
    stock = models.PositiveBigIntegerField(default=0)

    # Costo real de las unidades en stock (sin IVA). Lo calculan las compras
    # recibidas con promedio ponderado; no se edita a mano. Es independiente
    # de precio_compra, que sigue siendo la base manual del precio de venta.
    costo_promedio = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Promedio ponderado de las compras recibidas (sin IVA)",
    )
    
    # Costos Fijos
    costo_fijo_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(
            Decimal('0.00'),
            message="Los costos fijos no pueden ser negativos."
        )],
        help_text="Costos fijos por unidad (empaque, etiquetas, logística, etc.)"
    )
    
    # PRECIO BASE
    precio_compra = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Costo de compra al proveedor"
    )
    
    # GANANCIA (CONFIGURABLE) - MARGEN
    porcentaje_ganancia = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=margen_por_defecto,  # ConfiguracionSistema.margen_default
        validators=[
            MinValueValidator(Decimal('0.00')),
            # Con 2 decimales, <= 99.99 equivale a "menor que 100".
            MaxValueValidator(
                Decimal('99.99'),
                message="El porcentaje de ganancia (margen) debe ser menor que 100."
            ),
        ],
        help_text="MARGEN deseado: % del precio sin IVA que será ganancia (ej: 30 para 30% de margen)"
    )
    
    # IMPUESTOS
    iva_porcentaje = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=iva_por_defecto,  # ConfiguracionSistema.iva_porcentaje
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Porcentaje de IVA (ej: 19 para 19%)"
    )
    
    # DESCUENTO
    descuento_aplicado = models.ForeignKey(
        Descuento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Descuento opcional a aplicar"
    )
    
    # ========== CAMPOS CALCULADOS (AUTO) ==========
    precio_venta_sin_iva = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Calculado: precio_compra + ganancia"
    )
    
    precio_final = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        editable=False,
        help_text="Calculado: (precio_venta_sin_iva - descuento) + IVA"
    )
    
    # ========== AUDITORÍA ==========
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ('producto', 'color', 'talla')
        verbose_name = "Variación"
        verbose_name_plural = "Variaciones"
    
    # ========== MÉTODOS AUXILIARES ==========
    
    def _redondear(self, valor):
        """Redondeo consistente"""
        return valor.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    
    def _obtener_valor_descuento(self):
        """Obtiene valor del descuento como Decimal seguro"""
        if not self.descuento_aplicado or not self.descuento_aplicado.esta_activo():
            return Decimal('0.00')
        
        try:
            valor = self.descuento_aplicado.valor
            if isinstance(valor, (int, float, str)):
                return Decimal(str(valor))
            return valor
        except (TypeError, ValueError, ArithmeticError):
            return Decimal('0.00')
    
    # ========== PROPIEDADES PRINCIPALES (FUENTE ÚNICA) ==========
    
    @property
    def costo_total(self):
        """Costo total = precio compra + costos fijos"""
        return (self.precio_compra or Decimal('0.00')) + (self.costo_fijo_unitario or Decimal('0.00'))
    
    @property
    def costo_venta_unitario(self):
        """Costo de una unidad vendida = costo promedio de compra + costos fijos."""
        return (self.costo_promedio or Decimal('0.00')) + (self.costo_fijo_unitario or Decimal('0.00'))

    @property
    def ganancia_monto(self):
        """Ganancia calculada con MARGEN sobre costo total"""
        try:
            if self.porcentaje_ganancia >= 100:
                return Decimal('0.00')  # Margen no puede ser 100% o más
            
            # Cálculo: ganancia = costo_total * margen / (1 - margen)
            margen_decimal = self.porcentaje_ganancia / Decimal('100')
            ganancia = self.costo_total * margen_decimal / (Decimal('1') - margen_decimal)
            return self._redondear(ganancia)
        except (TypeError, ValueError, ArithmeticError):
            return Decimal('0.00')
    
    @property
    def precio_venta_base(self):
        """Precio calculado con MARGEN sobre costo total"""
        try:
            if self.porcentaje_ganancia >= 100:
                return Decimal('0.00')  # Margen no puede ser 100% o más
            
            # Precio = Costo Total / (1 - MARGEN)
            margen_decimal = self.porcentaje_ganancia / Decimal('100')
            precio = self.costo_total / (Decimal('1') - margen_decimal)
            return self._redondear(precio)
        except (TypeError, ValueError, ArithmeticError):
            return Decimal('0.00')
    
    @property
    def descuento_monto(self):
        """Monto del descuento aplicado"""
        if not self.descuento_aplicado or not self.descuento_aplicado.esta_activo():
            return Decimal('0.00')
        
        valor_descuento = self._obtener_valor_descuento()
        precio_base = self.precio_venta_base
        
        if self.descuento_aplicado.tipo == 'PORCENTAJE':
            return self._redondear(precio_base * (valor_descuento / Decimal('100')))
        else:  # FIJO
            return self._redondear(min(valor_descuento, precio_base))
    
    def _unidad_redondeo(self):
        """
        Unidad de redondeo de ConfiguracionSistema. Se consulta una sola vez
        por objeto; para listados se puede asignar antes `_cache_unidad_redondeo`.
        """
        if not hasattr(self, '_cache_unidad_redondeo'):
            self._cache_unidad_redondeo = unidad_redondeo_actual()
        return self._cache_unidad_redondeo

    @property
    def subtotal_sin_redondeo(self):
        """Precio base menos descuento, antes de IVA y antes de redondear."""
        return self._redondear(max(self.precio_venta_base - self.descuento_monto, Decimal('0.00')))

    @property
    def precio_final_sin_redondeo(self):
        iva = self._redondear(self.subtotal_sin_redondeo * (self.iva_porcentaje / Decimal('100')))
        return self.subtotal_sin_redondeo + iva

    @property
    def precio_final_calculado(self):
        """
        Precio final al cliente, redondeado al múltiplo MÁS CERCANO de
        ConfiguracionSistema.unidad_redondeo (0 = sin redondeo).
        Ej. con unidad 100: 110.670 -> 110.700 ; 110.649 -> 110.600.
        """
        final = self.precio_final_sin_redondeo
        unidad = self._unidad_redondeo()
        if not unidad or unidad <= 0:
            return self._redondear(final)
        redondeado = (final / unidad).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * unidad
        if redondeado <= 0 < final:
            return self._redondear(final)  # Nunca redondear un precio positivo a 0
        return self._redondear(redondeado)

    @property
    def subtotal(self):
        """
        Precio sin IVA ya con descuento. Se obtiene del precio final
        redondeado (subtotal = final / (1 + IVA)), para que
        subtotal + IVA sea exactamente lo que paga el cliente.
        """
        factor_iva = Decimal('1') + self.iva_porcentaje / Decimal('100')
        return self._redondear(self.precio_final_calculado / factor_iva)

    @property
    def iva_monto(self):
        """IVA = precio final - subtotal (así la suma siempre cuadra)."""
        return self.precio_final_calculado - self.subtotal

    @property
    def ajuste_redondeo(self):
        """Diferencia en el subtotal causada por el redondeo del precio final."""
        return self.subtotal - self.subtotal_sin_redondeo
    
    @property
    def ganancia_neta(self):
        """
        Ganancia real por unidad: lo que se cobra SIN IVA (ya con descuento)
        menos el costo total. El IVA se le paga al Estado, no es ganancia.
        """
        return self._redondear(self.subtotal - self.costo_total)

    @property
    def margen_real_porcentaje(self):
        """MARGEN REAL: qué porcentaje del precio sin IVA (con descuento) es ganancia"""
        subtotal = self.subtotal
        if subtotal > Decimal('0.00') and self.costo_total > Decimal('0.00'):
            return self._redondear(
                (self.ganancia_neta / subtotal) * Decimal('100')
            )
        return Decimal('0.00')

    @property
    def markup_real_porcentaje(self):
        """MARKUP REAL: qué porcentaje sobre el costo es la ganancia (sin IVA)"""
        costo_total = self.costo_total
        if costo_total > Decimal('0.00'):
            return self._redondear(
                (self.ganancia_neta / costo_total) * Decimal('100')
            )
        return Decimal('0.00')
    
    @property
    def descuento_porcentaje(self):
        """Porcentaje del descuento (si aplica)"""
        if (self.descuento_aplicado and 
            self.descuento_aplicado.esta_activo() and
            self.descuento_aplicado.tipo == 'PORCENTAJE'):
            return self._obtener_valor_descuento()
        return Decimal('0.00')
    
    @property
    def descuento_valor_fijo(self):
        """Valor fijo del descuento (si aplica)"""
        if (self.descuento_aplicado and 
            self.descuento_aplicado.esta_activo() and
            self.descuento_aplicado.tipo == 'FIJO'):
            return self._obtener_valor_descuento()
        return Decimal('0.00')
    
    # ========== DESGLOSE COMPLETO (USA PROPIEDADES) ==========
    
    @property
    def desglose_completo(self):
        """Diccionario con TODO el desglose - usa propiedades, no cálculos duplicados"""
        return {
            # 0. COSTOS
            'precio_compra': self.precio_compra,
            'costo_fijo_unitario': self.costo_fijo_unitario,
            'costo_total': self.costo_total,
            
            # 1. GANANCIA (MARGEN)
            'porcentaje_ganancia': self.porcentaje_ganancia,
            'ganancia_monto': self.ganancia_monto,
            
            # 2. PRECIO SIN IVA
            'precio_sin_iva': self.precio_venta_base,
            
            # 3. DESCUENTO
            'descuento_aplicado': self.descuento_aplicado.nombre if self.descuento_aplicado else None,
            'descuento_tipo': self.descuento_aplicado.tipo if self.descuento_aplicado else None,
            'descuento_porcentaje': self.descuento_porcentaje,
            'descuento_valor_fijo': self.descuento_valor_fijo,
            'descuento_monto': self.descuento_monto,
            
            # 4. SUBTOTAL (incluye el ajuste por redondear el precio final)
            'ajuste_redondeo': self.ajuste_redondeo,
            'subtotal': self.subtotal,
            
            # 5. IVA
            'iva_porcentaje': self.iva_porcentaje,
            'iva_monto': self.iva_monto,
            
            # 6. PRECIO FINAL
            'precio_final': self.precio_final_calculado,
            
            # 7. GANANCIA NETA Y MARGEN REAL (sin IVA)
            'ganancia_neta': self.ganancia_neta,
            'margen_real_porcentaje': self.margen_real_porcentaje,
            
            # 8. MARKUP REAL
            'markup_real_porcentaje': self.markup_real_porcentaje,
        }
    
    # ========== MÉTODOS DE ACCIÓN ==========
    
    def aplicar_porcentaje_ganancia(self, porcentaje):
        """Aplica un porcentaje de ganancia específico (MARGEN)"""
        self.porcentaje_ganancia = Decimal(str(porcentaje))
        self.actualizar_precios()
    
    def aplicar_iva_porcentaje(self, porcentaje):
        """Aplica un porcentaje de IVA específico"""
        self.iva_porcentaje = Decimal(str(porcentaje))
        self.actualizar_precios()
    
    def actualizar_precios(self):
        """Actualiza los campos guardados basado en las propiedades"""
        self.precio_venta_sin_iva = self.precio_venta_base
        self.precio_final = self.precio_final_calculado
    
    # ========== SAVE Y MÉTODOS MÁGICOS ==========
    
    def save(self, *args, **kwargs):
        """
        Actualiza los precios guardados y, si cambia el precio de compra o
        el precio final al cliente, lo registra en HistorialPrecio.

        Quien guarda puede indicar el usuario y la razón asignando antes
        `variacion._usuario_cambio` y `variacion._razon_cambio`
        (el admin asigna el usuario automáticamente).
        """
        self._normalizar_identificacion()
        self.actualizar_precios()
        with transaction.atomic():
            anterior = None
            if self.pk:
                anterior = (
                    Variacion.objects.filter(pk=self.pk)
                    .values('precio_compra', 'precio_final')
                    .first()
                )
            if anterior is None:
                # Variación nueva: el stock inicial se valora al precio de compra
                # y queda como movimiento de entrada
                self.costo_promedio = self.precio_compra or Decimal('0.00')
                generar_sku = not self.sku
                if generar_sku:
                    self.sku = f"TMP-{uuid.uuid4().hex[:20].upper()}"
                super().save(*args, **kwargs)
                if generar_sku:
                    self._asignar_sku_automatico()
                self._registrar_stock_inicial()
            else:
                if not self.sku:
                    self.sku = self._sku_libre()
                self._guardar_sin_tocar_stock(*args, **kwargs)
                self._registrar_cambio_precio(anterior)
        self._stock_cargado = self.stock

    # ========== SKU Y CÓDIGO DE BARRAS ==========

    def _normalizar_identificacion(self):
        self.sku = (self.sku or '').strip().upper()
        self.codigo_barras = (self.codigo_barras or '').strip() or None

    def clean(self):
        super().clean()
        self._normalizar_identificacion()

    def _sku_libre(self):
        """SKU automático de esta variación; si alguien ya lo usa, agrega -2, -3..."""
        base = sku_automatico(self.pk)
        sku, n = base, 1
        while Variacion.objects.filter(sku=sku).exclude(pk=self.pk).exists():
            n += 1
            sku = f"{base}-{n}"
        return sku

    def _asignar_sku_automatico(self):
        self.sku = self._sku_libre()
        Variacion.objects.filter(pk=self.pk).update(sku=self.sku)

    # ========== STOCK ==========
    #
    # El stock solo cambia con movimientos de inventario (mover_stock). Al
    # editar una variación NO se escribe el stock: así un formulario abierto
    # con un stock viejo no pisa las ventas que ocurrieron mientras tanto.

    @classmethod
    def from_db(cls, db, field_names, values):
        instancia = super().from_db(db, field_names, values)
        if 'stock' in field_names:
            instancia._stock_cargado = instancia.stock
        return instancia

    def _guardar_sin_tocar_stock(self, *args, **kwargs):
        cargado = getattr(self, '_stock_cargado', None)
        if cargado is not None and self.stock != cargado:
            raise ValidationError(
                "El stock no se edita directamente: registra una entrada o un ajuste "
                "de inventario (Movimientos de inventario)."
            )
        # El stock y el costo promedio solo los cambian los movimientos y las
        # compras; un formulario abierto con valores viejos no los pisa.
        protegidos = {'stock', 'costo_promedio'}
        update_fields = kwargs.pop('update_fields', None)
        if update_fields is None:
            update_fields = [
                f.name for f in self._meta.concrete_fields
                if not f.primary_key and f.name not in protegidos
            ]
        else:
            update_fields = [f for f in update_fields if f not in protegidos]
        super().save(*args, update_fields=update_fields, **kwargs)

    def _registrar_stock_inicial(self):
        from .inventario import MovimientoInventario

        if self.stock:
            MovimientoInventario.objects.create(
                variacion=self,
                tipo=MovimientoInventario.Tipo.ENTRADA,
                cantidad=self.stock,
                stock_anterior=0,
                stock_nuevo=self.stock,
                motivo="Stock inicial",
                usuario=getattr(self, '_usuario_cambio', None),
            )

    @property
    def unidades_apartadas(self):
        from .inventario import unidades_apartadas
        return unidades_apartadas([self.pk]).get(self.pk, 0) if self.pk else 0

    @property
    def disponibles(self):
        """Unidades que se pueden vender: stock - unidades apartadas."""
        return max(self.stock - self.unidades_apartadas, 0)

    def _registrar_cambio_precio(self, anterior):
        from .historial_precio import HistorialPrecio

        cambio_compra = anterior['precio_compra'] != self.precio_compra
        cambio_venta = anterior['precio_final'] != self.precio_final
        if not (cambio_compra or cambio_venta):
            return
        if cambio_compra and cambio_venta:
            tipo = 'ambos'
        elif cambio_compra:
            tipo = 'compra'
        else:
            tipo = 'venta'
        HistorialPrecio.objects.create(
            variacion=self,
            usuario=getattr(self, '_usuario_cambio', None),
            tipo_cambio=tipo,
            precio_compra_anterior=anterior['precio_compra'],
            precio_compra_nuevo=self.precio_compra,
            precio_venta_anterior=anterior['precio_final'],
            precio_venta_nuevo=self.precio_final,
            razon_cambio=getattr(self, '_razon_cambio', None) or None,
        )
    
    def __str__(self):
        return f"{self.producto.nombre} - {self.color.nombre} - {self.talla.nombre}"