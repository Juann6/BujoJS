from collections import defaultdict
from django.contrib import admin, messages
from django import forms
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils.html import escape, format_html, format_html_join
from django.utils.safestring import mark_safe
from django.urls import reverse
from decimal import Decimal
from .models import (
    Categoria, Descuento, Producto, Color, Talla,
    Variacion, ImagenProducto, HistorialPrecio, ConfiguracionSistema,
    Venta, DetalleVenta, Pago, MovimientoInventario, mover_stock, unidades_apartadas,
    Proveedor, Compra, DetalleCompra, SaldoAFavor, Devolucion, LineaDevolucion,
    TurnoCaja, MovimientoCaja,
)
from .models.inventario import mensaje_sin_unidades

# Errores esperables al calcular o mostrar un número (valor vacío, texto no
# numérico, división por cero o Decimal inválido).
ERRORES_NUMERICOS = (TypeError, ValueError, ArithmeticError)

# =====================================================
# FORMULARIOS PERSONALIZADOS
# =====================================================

class ColorForm(forms.ModelForm):
    """Formulario con selector de color HTML5 nativo"""
    class Meta:
        model = Color
        fields = '__all__'
        widgets = {
            'codigo_hex': forms.TextInput(attrs={
                'type': 'color',
                'style': '''
                    width: 60px; 
                    height: 40px; 
                    padding: 2px;
                    border-radius: 6px;
                    border: 2px solid #ddd;
                    cursor: pointer;
                    transition: all 0.3s;
                ''',
                'onmouseover': "this.style.border='2px solid #666'",
                'onmouseout': "this.style.border='2px solid #ddd'",
                'title': 'Haz clic para seleccionar un color de la paleta'
            }),
            'nombre': forms.TextInput(attrs={
                'placeholder': 'Ej: Rojo Fuego, Azul Marino...',
                'style': 'width: 200px;'
            })
        }

class VariacionForm(forms.ModelForm):
    """Formulario con ayuda para cálculos"""
    class Meta:
        model = Variacion
        fields = '__all__'
    
    AYUDAS = {
        'porcentaje_ganancia': {'placeholder': 'Ej: 30 para 30% MARGEN', 'style': 'width: 100px;'},
        'iva_porcentaje': {'placeholder': 'Ej: 19 para 19%', 'style': 'width: 100px;'},
        'costo_fijo_unitario': {'placeholder': 'Ej: 5000 para costos de $5.000', 'style': 'width: 120px;'},
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Al vendedor no se le muestran los campos de costo y ganancia
        for nombre, atributos in self.AYUDAS.items():
            if nombre in self.fields:
                self.fields[nombre].widget.attrs.update(atributos)

# =====================================================
# INLINES
# =====================================================

class ImagenProductoInlineFormSet(BaseInlineFormSet):
    """
    Permite cambiar la imagen principal en un solo guardado (desmarcar la
    anterior y marcar la nueva), pero nunca dejar dos principales.
    """

    def _forms_que_quedan(self):
        for form in self.forms:
            if not getattr(form, 'cleaned_data', None):
                continue  # Fila extra vacía
            if self.can_delete and self._should_delete_form(form):
                continue
            yield form

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        principales = [f for f in self._forms_que_quedan() if f.cleaned_data.get('principal')]
        if len(principales) > 1:
            raise ValidationError("Solo puede haber una imagen principal por producto.")

    def save(self, commit=True):
        if commit:
            # Desmarcar primero las que dejan de ser principales (o se van a
            # borrar), para que la restricción de la base no falle si la nueva
            # principal se guarda antes que ellas.
            dejan_de_serlo = [
                f.instance.pk for f in self.forms
                if f.instance.pk and getattr(f, 'cleaned_data', None)
                and f.initial.get('principal')
                and (not f.cleaned_data.get('principal')
                     or (self.can_delete and self._should_delete_form(f)))
            ]
            if dejan_de_serlo:
                ImagenProducto.objects.filter(pk__in=dejan_de_serlo).update(principal=False)
        return super().save(commit=commit)


class ImagenProductoInline(admin.TabularInline):
    model = ImagenProducto
    formset = ImagenProductoInlineFormSet
    extra = 1
    fields = ('imagen', 'principal')
    classes = ('collapse',)

def es_administrador(request):
    usuario = request.user
    return usuario.is_superuser or getattr(usuario, 'rol', None) == 'ADMINISTRADOR'


class AccionesSegurasMixin:
    def _ejecutar(self, request, accion, *args):
        """Ejecuta una acción del modelo y muestra el error como mensaje, no como error 500."""
        try:
            accion(*args)
            return True
        except ValidationError as e:
            self.message_user(request, " ".join(e.messages), level=messages.ERROR)
            return False


class SoloAdministradoresMixin:
    """Secciones con costos: solo las ven los administradores."""
    def has_module_permission(self, request):
        return es_administrador(request) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return es_administrador(request) and super().has_view_permission(request, obj)

    def has_add_permission(self, request, *args):
        return es_administrador(request) and super().has_add_permission(request, *args)

    def has_change_permission(self, request, obj=None):
        return es_administrador(request) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return es_administrador(request) and super().has_delete_permission(request, obj)


class DetalleVentaInlineFormSet(BaseInlineFormSet):
    """
    Valida las unidades de TODAS las filas a la vez (sumando por variación),
    para que la falta de unidades se muestre como error y no como un error 500.
    Disponibles = stock - unidades apartadas por otros pedidos en línea.
    """

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        venta = self.instance
        if venta.pk and not venta.es_editable:
            return  # Venta pagada o cerrada: el inline es de solo lectura
        if venta.pk and venta.canal == Venta.Canal.ONLINE and not venta.reserva_activa:
            if any(f.has_changed() for f in self.forms):
                raise ValidationError("La reserva de este pedido venció: ya no se pueden cambiar sus productos.")
            return

        pedidas = defaultdict(int)
        for form in self.forms:
            if not getattr(form, 'cleaned_data', None):
                continue  # Fila extra vacía
            if self.can_delete and self._should_delete_form(form):
                continue
            variacion = form.cleaned_data.get('variacion')
            if variacion:
                pedidas[variacion.pk] += form.cleaned_data.get('cantidad') or 0
        if not pedidas:
            return

        variaciones = Variacion.objects.select_related('producto', 'color', 'talla').in_bulk(pedidas.keys())
        apartadas = unidades_apartadas(pedidas.keys(), excluir_venta_id=venta.pk)
        errores = []
        for vid, cantidad in pedidas.items():
            disponibles = variaciones[vid].stock - apartadas.get(vid, 0)
            if cantidad > disponibles:
                errores.append(mensaje_sin_unidades(variaciones[vid], disponibles, cantidad))
        if errores:
            raise ValidationError(errores)


class DetalleVentaInline(admin.TabularInline):
    model = DetalleVenta
    formset = DetalleVentaInlineFormSet
    extra = 1
    readonly_fields = ('precio_sin_iva', 'iva_monto', 'precio_final', 'costo_unitario')

    def get_fields(self, request, obj=None):
        campos = ['variacion', 'cantidad', 'precio_sin_iva', 'iva_monto', 'precio_final']
        if es_administrador(request):
            campos.append('costo_unitario')  # Los vendedores no ven costos
        return campos

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'variacion__producto', 'variacion__color', 'variacion__talla'
        )


class PagoInlineForm(forms.ModelForm):
    confirmar_ahora = forms.BooleanField(
        required=False, label="Confirmar",
        help_text="Marca para confirmar el pago al guardar",
    )

    class Meta:
        model = Pago
        fields = ('metodo', 'monto', 'saldo_a_favor', 'referencia')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            # Un pago guardado no se edita; solo se puede confirmar si está pendiente
            for nombre in ('metodo', 'monto', 'saldo_a_favor', 'referencia'):
                self.fields[nombre].disabled = True
            if self.instance.estado != Pago.Estado.PENDIENTE:
                self.fields['confirmar_ahora'].disabled = True
        else:
            self.fields['confirmar_ahora'].initial = True
            # El crédito por cambio solo lo crea el sistema
            self.fields['metodo'].choices = [
                c for c in self.fields['metodo'].choices if c[0] != Pago.Metodo.CAMBIO
            ]


class PagoInline(admin.TabularInline):
    model = Pago
    form = PagoInlineForm
    extra = 1
    can_delete = False
    fields = ('metodo', 'monto', 'saldo_a_favor', 'referencia', 'estado', 'confirmar_ahora')
    readonly_fields = ('estado',)
    autocomplete_fields = ('saldo_a_favor',)

    def has_add_permission(self, request, obj=None):
        acepta = obj is None or obj.estado in Venta.ESTADOS_QUE_ACEPTAN_PAGOS
        return acepta and super().has_add_permission(request, obj)

# =====================================================
# ADMIN: CATEGORIA
# =====================================================

@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'activa', 'productos_count')
    list_filter = ('activa',)
    search_fields = ('nombre',)
    
    def productos_count(self, obj):
        count = obj.productos.count()
        return format_html('<span style="font-weight: bold;">{}</span>', count)
    productos_count.short_description = 'Productos'

# =====================================================
# ADMIN: COLOR
# =====================================================

@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    form = ColorForm
    list_display = ('muestra_color_lista', 'nombre', 'codigo_hex', 'acciones_rapidas')
    list_display_links = ('muestra_color_lista', 'nombre')
    search_fields = ('nombre', 'codigo_hex')
    list_per_page = 20
    
    fieldsets = (
        ('Información del Color', {
            'fields': ('nombre', 'codigo_hex'),
            'description': '''
                <div style="
                    background: #f8f9fa;
                    padding: 10px;
                    border-radius: 5px;
                    margin-bottom: 15px;
                    border-left: 4px solid #007bff;
                ">
                <strong>💡 Consejo:</strong> Haz clic en el cuadro de color para abrir el selector visual.
                También puedes escribir manualmente el código HEX (ej: #FF0000 para rojo).
                </div>
            '''
        }),
    )
    
    def muestra_color_lista(self, obj):
        if obj.codigo_hex:
            return format_html(
                '<div style="display: flex; align-items: center; justify-content: center; height: 40px;">'
                '<div style="'
                'width: 35px; '
                'height: 35px; '
                'background-color: {}; '
                'border: 2px solid {}; '
                'border-radius: 6px; '
                'box-shadow: 0 3px 6px rgba(0,0,0,0.16); '
                'cursor: pointer; '
                '" title="{} - {}"></div>'
                '</div>',
                obj.codigo_hex,
                '#333' if obj.codigo_hex.upper() != '#FFFFFF' else '#ccc',
                obj.nombre,
                obj.codigo_hex
            )
        return "❌ Sin color"
    muestra_color_lista.short_description = 'Color Visual'
    
    def acciones_rapidas(self, obj):
        return format_html(
            '<div style="display: flex; gap: 5px;">'
            '<a href="{}" class="button" title="Usar en variación" style="padding: 3px 8px; background: #28a745; color: white; border-radius: 3px; text-decoration: none;">➕</a>'
            '</div>',
            f'/admin/productos/variacion/add/?color={obj.id}',
        )
    acciones_rapidas.short_description = 'Acciones'
    
    actions = ['crear_colores_comunes']
    
    @admin.action(description="✨ Crear colores comunes predeterminados")
    def crear_colores_comunes(self, request, queryset):
        from .models import crear_colores_predeterminados
        resultado = crear_colores_predeterminados()
        self.message_user(request, resultado)

# =====================================================
# ADMIN: TALLA
# =====================================================

@admin.register(Talla)
class TallaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'variaciones_count')
    search_fields = ('nombre',)
    
    def variaciones_count(self, obj):
        return obj.variacion_set.count()
    variaciones_count.short_description = 'En variaciones'

# =====================================================
# ADMIN: DESCUENTO
# =====================================================

@admin.register(Descuento)
class DescuentoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo_display', 'valor_display', 'activo_display', 'fecha_vigencia')
    list_filter = ('activo', 'tipo')
    search_fields = ('nombre',)
    
    def tipo_display(self, obj):
        if obj.tipo == 'PORCENTAJE':
            return mark_safe('<span style="color: #2196F3;">📊 Porcentaje</span>')
        return mark_safe('<span style="color: #4CAF50;">💰 Valor Fijo</span>')
    tipo_display.short_description = 'Tipo'
    
    def valor_display(self, obj):
        if obj.tipo == 'PORCENTAJE':
            return f"{obj.valor}%"
        return f"${float(obj.valor):,.0f}"
    valor_display.short_description = 'Valor'
    
    def activo_display(self, obj):
        if obj.esta_activo():
            return mark_safe('<span style="color: green;">✓ Vigente</span>')
        return mark_safe('<span style="color: #ff9800;">⚠️ No vigente</span>')
    activo_display.short_description = 'Estado'
    
    def fecha_vigencia(self, obj):
        if obj.fecha_fin:
            return obj.fecha_fin.strftime('%d/%m/%Y')
        return "Sin límite"
    fecha_vigencia.short_description = 'Válido hasta'

# =====================================================
# ADMIN: PRODUCTO
# =====================================================

@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'etiquetas_display', 'variaciones_count', 'activo_display')
    list_filter = ('activo', 'categoria', 'es_destacado')
    search_fields = ('nombre', 'descripcion')
    inlines = [ImagenProductoInline]
    
    readonly_fields = ('fecha_creacion', 'fecha_actualizacion')
    
    fieldsets = (
        ('Información básica', {
            'fields': ('nombre', 'descripcion', 'categoria', 'activo')
        }),
        ('⭐ Visibilidad', {
            'fields': ('es_destacado',),
            'description': '''
                <div style="background: #fff3cd; padding: 10px; border-radius: 5px; margin: 10px 0; border-left: 4px solid #ffc107;">
                <strong>💡 Destacado:</strong> Activa esta casilla para que el producto aparezca en la sección de destacados de la tienda.<br>
                <strong>Nuevo / Actualizado:</strong> Estas etiquetas se asignan automáticamente según las fechas.
                </div>
            '''
        }),
        ('📝 Auditoría', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    # --- Display methods ---
    
    def etiquetas_display(self, obj):
        etiquetas = []
        if obj.es_nuevo:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #28a745; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">🆕 Nuevo</span>'
            )
        if obj.es_actualizado:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #2196F3; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">🔄 Actualizado</span>'
            )
        if obj.es_destacado:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #FF9800; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">⭐ Destacado</span>'
            )
        if not etiquetas:
            return mark_safe('<span style="color: #999; font-size: 12px;">Sin etiquetas</span>')
        return mark_safe(' '.join(etiquetas))  # etiquetas fijas, sin datos del usuario
    etiquetas_display.short_description = 'Etiquetas'
    
    def variaciones_count(self, obj):
        count = obj.variaciones.count() if hasattr(obj, 'variaciones') else 0
        url = reverse('admin:productos_variacion_changelist') + f'?producto__id={obj.id}'
        if count == 0:
            return format_html(
                '<span style="color: #999;">0</span> '
                '<a href="{}" style="margin-left: 10px; font-size: 12px; padding: 2px 8px; background: #28a745; color: white; text-decoration: none; border-radius: 3px;">'
                '➕ Crear primera variación</a>',
                reverse('admin:productos_variacion_add') + f'?producto={obj.id}'
            )
        return format_html(
            '<a href="{}" style="font-weight: bold;">📦 {} variaciones</a>',
            url, count
        )
    variaciones_count.short_description = 'Variaciones'
    
    def activo_display(self, obj):
        if obj.activo:
            return mark_safe('<span style="color: green;">✓ Activo</span>')
        return mark_safe('<span style="color: red;">✗ Inactivo</span>')
    activo_display.short_description = 'Estado'
    
    # --- Acciones masivas ---
    
    actions = ['activar_productos', 'desactivar_productos', 'destacar_productos', 'quitar_destacado']
    
    @admin.action(description="✅ Activar productos seleccionados")
    def activar_productos(self, request, queryset):
        updated = queryset.update(activo=True)
        self.message_user(request, f"{updated} productos activados.")
    
    @admin.action(description="❌ Desactivar productos seleccionados")
    def desactivar_productos(self, request, queryset):
        updated = queryset.update(activo=False)
        self.message_user(request, f"{updated} productos desactivados.")
    
    @admin.action(description="⭐ Destacar productos seleccionados")
    def destacar_productos(self, request, queryset):
        updated = queryset.update(es_destacado=True)
        self.message_user(request, f"{updated} productos destacados.")
    
    @admin.action(description="➖ Quitar destacado de productos seleccionados")
    def quitar_destacado(self, request, queryset):
        updated = queryset.update(es_destacado=False)
        self.message_user(request, f"{updated} productos ya no son destacados.")

# =====================================================
# ADMIN: IMAGEN PRODUCTO
# =====================================================

@admin.register(ImagenProducto)
class ImagenProductoAdmin(admin.ModelAdmin):
    list_display = ('producto', 'imagen_preview', 'principal_display')
    list_filter = ('principal', 'producto__categoria')
    search_fields = ('producto__nombre',)
    list_per_page = 20
    
    def imagen_preview(self, obj):
        if obj.imagen and hasattr(obj.imagen, 'url'):
            return format_html(
                '<img src="{}" style="max-height: 60px; max-width: 80px; border-radius: 4px; border: 1px solid #ddd;" />',
                obj.imagen.url
            )
        return "📷 Sin imagen"
    imagen_preview.short_description = 'Vista previa'
    
    def principal_display(self, obj):
        if obj.principal:
            return mark_safe('<span style="color: green; font-weight: bold;">✓ Principal</span>')
        return mark_safe('<span style="color: #666;">Secundaria</span>')
    principal_display.short_description = 'Tipo'

# =====================================================
# ADMIN: VARIACION
# =====================================================

@admin.register(Variacion)
class VariacionAdmin(admin.ModelAdmin):
    form = VariacionForm
    
    list_display = (
        'producto', 
        'sku',
        'color_con_muestra', 
        'talla', 
        'precio_compra_display',
        'costo_fijo_display',
        'costo_total_display',
        'precio_final_calculado_display',
        'stock_display',
        'margen_real_display'
    )
    list_filter = ('producto__categoria', 'color', 'talla', 'descuento_aplicado')
    search_fields = ('producto__nombre', 'sku', 'codigo_barras', 'color__nombre', 'talla__nombre')
    list_select_related = ('producto', 'color', 'talla', 'descuento_aplicado')

    def save_model(self, request, obj, form, change):
        obj._usuario_cambio = request.user  # Queda en HistorialPrecio si cambia el precio
        super().save_model(request, obj, form, change)

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            # Después de crearla, el stock solo cambia con movimientos de inventario
            campos.append('stock')
        return campos

    # Los vendedores no ven costos ni ganancias
    LISTA_VENDEDOR = ('producto', 'sku', 'color_con_muestra', 'talla',
                      'precio_final_calculado_display', 'stock_display')

    def get_list_display(self, request):
        return super().get_list_display(request) if es_administrador(request) else self.LISTA_VENDEDOR

    def get_list_filter(self, request):
        filtros = super().get_list_filter(request)
        return filtros if es_administrador(request) else ('producto__categoria', 'color', 'talla')

    def get_fieldsets(self, request, obj=None):
        if es_administrador(request):
            return super().get_fieldsets(request, obj)
        return (
            ('Información básica', {'fields': ('producto', 'color', 'talla', 'sku', 'codigo_barras', 'stock')}),
            ('Precio', {'fields': ('descuento_aplicado', 'precio_final_calculado_display')}),
        )

    readonly_fields = (
        'costo_total_display',
        'costo_promedio',
        'costo_venta_unitario_display',
        'precio_venta_sin_iva',
        'precio_final',
        'fecha_creacion', 
        'fecha_actualizacion',
        'ganancia_monto_display',
        'precio_venta_base_display',
        'descuento_monto_display',
        'subtotal_display',
        'iva_monto_display',
        'precio_final_calculado_display',
        'margen_real_porcentaje_display',
        'markup_real_porcentaje_display',
        'desglose_completo_html'
    )
    
    fieldsets = (
        ('Información básica', {
            'fields': ('producto', 'color', 'talla', 'sku', 'codigo_barras', 'stock')
        }),
        ('💰 Costos Base', {
            'fields': (
                'precio_compra',
                'costo_fijo_unitario',
                'costo_promedio',
                'costo_venta_unitario_display',
            ),
            'description': '''
                <div style="background: #fff3cd; padding: 10px; border-radius: 5px; margin: 10px 0; border-left: 4px solid #ffc107;">
                <strong>📦 Costos:</strong><br>
                • <strong>Precio de Compra</strong>: Costo del producto al proveedor<br>
                • <strong>Costos Fijos Unitarios</strong>: Empaque, etiquetas, logística, etc.<br>
                • <strong>Costo Total</strong> = Precio Compra + Costos Fijos (base del precio de venta)<br>
                • <strong>Costo promedio</strong>: lo calculan las compras recibidas (promedio ponderado, sin IVA)<br>
                • <strong>Costo por unidad vendida</strong> = Costo promedio + Costos Fijos (queda guardado en cada venta)
                </div>
            '''
        }),
        ('📊 Configuración de Precios', {
            'fields': (
                'porcentaje_ganancia',
                'iva_porcentaje',
                'descuento_aplicado',
            ),
            'description': '''
                <div style="background: #e8f4fd; padding: 10px; border-radius: 5px; margin: 10px 0; border-left: 4px solid #2196F3;">
                <strong>💡 CÁLCULO DE PRECIOS:</strong><br>
                • <strong>Costo Total</strong> = Precio compra + Costos fijos<br>
                • <strong>% Ganancia (MARGEN)</strong>: % del precio final que será ganancia<br>
                • <strong>Fórmula</strong>: Precio = Costo Total / (1 - MARGEN/100)<br>
                <br>
                <strong>Ejemplo:</strong> Costo Total $70.000, MARGEN 30%<br>
                → Precio = $70.000 / (1 - 0.30) = $70.000 / 0.70 = $100.000<br>
                → Ganancia real = $100.000 - $70.000 = $30.000 (30% del precio)
                </div>
            '''
        }),
        ('🧮 Costos y Resultados Calculados (SOLO LECTURA)', {
            'fields': (
                'costo_total_display',
                'ganancia_monto_display',
                'precio_venta_base_display',
                'precio_venta_sin_iva',
                'precio_final',
            ),
            'classes': ('collapse',),
        }),
        ('💰 Análisis de Rentabilidad', {
            'fields': (
                'descuento_monto_display',
                'subtotal_display',
                'iva_monto_display',
                'precio_final_calculado_display',
                'margen_real_porcentaje_display',
                'markup_real_porcentaje_display',
            ),
            'classes': ('collapse',),
        }),
        ('📋 Desglose Completo', {
            'fields': ('desglose_completo_html',),
            'classes': ('collapse',),
            'description': 'Detalle completo del cálculo de precios paso a paso'
        }),
        ('📝 Auditoría', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    def costo_venta_unitario_display(self, obj):
        return f"${float(obj.costo_venta_unitario):,.0f}"
    costo_venta_unitario_display.short_description = 'Costo por unidad vendida'

    # --- Display para lista ---
    
    def color_con_muestra(self, obj):
        if obj.color and obj.color.codigo_hex:
            return format_html(
                '<div style="display: flex; align-items: center; gap: 8px;">'
                '<div style="'
                'width: 20px; '
                'height: 20px; '
                'background-color: {}; '
                'border: 1px solid #666; '
                'border-radius: 3px;'
                '"></div>'
                '<span>{}</span>'
                '</div>',
                obj.color.codigo_hex,
                obj.color.nombre
            )
        return obj.color.nombre if obj.color else "Sin color"
    color_con_muestra.short_description = 'Color'
    
    def precio_compra_display(self, obj):
        try:
            return f"${float(obj.precio_compra):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    precio_compra_display.short_description = 'Compra'
    
    def costo_fijo_display(self, obj):
        try:
            return f"${float(obj.costo_fijo_unitario):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    costo_fijo_display.short_description = 'C. Fijos'
    
    def costo_total_display(self, obj):
        try:
            return f"${float(obj.costo_total):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    costo_total_display.short_description = 'Costo Total'
    
    def precio_final_calculado_display(self, obj):
        try:
            precio = obj.precio_final_calculado if hasattr(obj, 'precio_final_calculado') else obj.precio_final
            return f"${float(precio):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    precio_final_calculado_display.short_description = 'P. Final'
    
    def stock_display(self, obj):
        try:
            stock = obj.stock if obj.stock is not None else 0
            color = 'green' if stock > 10 else 'orange' if stock > 0 else 'red'
            return format_html(
                '<span style="color: {}; font-weight: bold;">{}</span>',
                color, stock
            )
        except ERRORES_NUMERICOS:
            return mark_safe('<span style="color: gray;">0</span>')
    stock_display.short_description = 'Stock'
    
    def margen_real_display(self, obj):
        try:
            margen = obj.margen_real_porcentaje if hasattr(obj, 'margen_real_porcentaje') else 0
            margen_num = float(margen)
            color = 'green' if margen_num > 20 else 'orange' if margen_num > 5 else 'red'
            return format_html(
                '<span style="color: {}; font-weight: bold;">{}%</span>',
                color, f"{margen_num:.1f}"
            )
        except ERRORES_NUMERICOS:
            return mark_safe('<span style="color: gray;">N/A</span>')
    margen_real_display.short_description = 'Margen'
    
    # --- Display para fieldsets ---
    
    def ganancia_monto_display(self, obj):
        try:
            ganancia = obj.ganancia_monto if hasattr(obj, 'ganancia_monto') else Decimal('0.00')
            return f"${float(ganancia):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    ganancia_monto_display.short_description = 'Ganancia (MARKUP sobre costo)'
    
    def precio_venta_base_display(self, obj):
        try:
            precio_base = obj.precio_venta_base if hasattr(obj, 'precio_venta_base') else obj.precio_venta_sin_iva
            return f"${float(precio_base):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    precio_venta_base_display.short_description = 'Precio Base (antes de descuento)'
    
    def descuento_monto_display(self, obj):
        try:
            descuento = obj.descuento_monto if hasattr(obj, 'descuento_monto') else Decimal('0.00')
            if float(descuento) > 0:
                return format_html(
                    '<span style="color: green;">-${}</span>',
                    f"{float(descuento):,.0f}"
                )
            return "$0"
        except ERRORES_NUMERICOS:
            return "$0"
    descuento_monto_display.short_description = 'Descuento Aplicado'
    
    def subtotal_display(self, obj):
        try:
            subtotal = obj.subtotal if hasattr(obj, 'subtotal') else Decimal('0.00')
            return f"${float(subtotal):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    subtotal_display.short_description = 'Subtotal (Base para IVA)'
    
    def iva_monto_display(self, obj):
        try:
            iva = obj.iva_monto if hasattr(obj, 'iva_monto') else Decimal('0.00')
            return f"${float(iva):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    iva_monto_display.short_description = 'IVA'
    
    def margen_real_porcentaje_display(self, obj):
        try:
            margen = obj.margen_real_porcentaje if hasattr(obj, 'margen_real_porcentaje') else Decimal('0.00')
            margen_num = float(margen)
            color = 'green' if margen_num > 20 else 'orange' if margen_num > 5 else 'red'
            return format_html(
                '<span style="color: {}; font-weight: bold;">{}%</span>',
                color, f"{margen_num:.2f}"
            )
        except ERRORES_NUMERICOS:
            return mark_safe('<span style="color: gray;">0.00%</span>')
    margen_real_porcentaje_display.short_description = 'Margen Real (ganancia/precio sin IVA)'
    
    def markup_real_porcentaje_display(self, obj):
        try:
            markup = obj.markup_real_porcentaje if hasattr(obj, 'markup_real_porcentaje') else Decimal('0.00')
            markup_num = float(markup)
            color = 'green' if markup_num > 30 else 'orange' if markup_num > 10 else 'red'
            return format_html(
                '<span style="color: {}; font-weight: bold;">{}%</span>',
                color, f"{markup_num:.2f}"
            )
        except ERRORES_NUMERICOS:
            return mark_safe('<span style="color: gray;">0.00%</span>')
    markup_real_porcentaje_display.short_description = 'MARKUP Real (ganancia/costo)'
    
    def desglose_completo_html(self, obj):
        try:
            if not hasattr(obj, 'desglose_completo'):
                return mark_safe(
                    '<div style="color: #d32f2f; padding: 15px; background: #ffebee; border-radius: 5px;">'
                    '⚠️ Desglose no disponible.'
                    '</div>'
                )
            
            desglose = obj.desglose_completo
            
            def get_val(key, default=0):
                val = desglose.get(key, default)
                try:
                    return float(val) if not isinstance(val, float) else val
                except ERRORES_NUMERICOS:
                    return float(default)
            
            precio_compra = get_val('precio_compra')
            costo_fijo = get_val('costo_fijo_unitario', 0)
            costo_total = get_val('costo_total', precio_compra + costo_fijo)
            porcentaje_ganancia = get_val('porcentaje_ganancia')
            ganancia_monto = get_val('ganancia_monto')
            precio_sin_iva = get_val('precio_sin_iva')
            descuento_monto = get_val('descuento_monto')
            descuento_aplicado = desglose.get('descuento_aplicado')
            subtotal = get_val('subtotal')
            iva_porcentaje = get_val('iva_porcentaje')
            iva_monto = get_val('iva_monto')
            precio_final = get_val('precio_final')
            margen_real = get_val('margen_real_porcentaje')
            markup_real = get_val('markup_real_porcentaje', 0)
            
            filas = [("💵 Precio Compra", f"${precio_compra:,.0f}")]
            
            if costo_fijo > 0:
                filas.append(("📦 + Costos Fijos Unitarios", f"${costo_fijo:,.0f}"))
                filas.append(("<strong>= Costo Total</strong>", f"<strong>${costo_total:,.0f}</strong>"))
            
            filas.extend([
                (f"📈 + Ganancia MARGEN ({porcentaje_ganancia:.1f}%)", f"${ganancia_monto:,.0f}"),
                ("<strong>= Precio sin IVA</strong>", f"<strong>${precio_sin_iva:,.0f}</strong>"),
            ])
            
            if descuento_monto > 0:
                # El nombre lo escribe el usuario: se escapa para que no inyecte HTML
                desc_text = f"🎁 - Descuento: {escape(descuento_aplicado)}" if descuento_aplicado else "🎁 - Descuento"
                filas.append((desc_text, f"<span style='color: #d32f2f;'>-${descuento_monto:,.0f}</span>"))

            ajuste_redondeo = get_val('ajuste_redondeo')
            if ajuste_redondeo:
                filas.append(("🔄 Ajuste por redondear el precio final", f"{ajuste_redondeo:+,.2f}"))

            if descuento_monto > 0 or ajuste_redondeo:
                filas.append(("<strong>= Subtotal (Base para IVA)</strong>", f"<strong>${subtotal:,.2f}</strong>"))
            
            filas.extend([
                (f"🧾 + IVA ({iva_porcentaje:.1f}%)", f"${iva_monto:,.0f}"),
                ("<strong style='font-size: 1.1em; color: #2196F3;'>💰 PRECIO FINAL AL CLIENTE</strong>", 
                 f"<strong style='font-size: 1.1em; color: #2196F3;'>${precio_final:,.0f}</strong>"),
                ("", ""),
                ("<em>📊 Margen Real (ganancia/precio sin IVA)</em>", f"<em>{margen_real:.2f}%</em>"),
                ("<em>📈 MARKUP Real (ganancia/costo)</em>", f"<em>{markup_real:.2f}%</em>"),
            ])
            
            tabla_html = ""
            for label, valor in filas:
                if label == "":
                    tabla_html += '<tr><td colspan="2" style="padding: 5px;"></td></tr>'
                else:
                    tabla_html += f'''
                    <tr>
                        <td style="padding: 8px 0; border-bottom: 1px solid #eee;">{label}</td>
                        <td style="padding: 8px 0; border-bottom: 1px solid #eee; text-align: right;">{valor}</td>
                    </tr>'''
            
            html = f'''
            <div style="background: #f8f9fa; padding: 20px; border-radius: 8px;">
                <h3 style="margin-top: 0; color: #333; border-bottom: 2px solid #4CAF50; padding-bottom: 10px;">
                    📊 DESGLOSE COMPLETO DE PRECIOS
                </h3>
                <table style="width: 100%; font-size: 14px;">{tabla_html}</table>
                <div style="margin-top: 15px; padding: 10px; background: #e8f5e9; border-radius: 5px; font-size: 12px; color: #2e7d32;">
                    ✅ <strong>Orden fiscal correcto:</strong> Costo Total → Precio Base → Descuento → Subtotal → IVA → Precio Final
                </div>
            </div>'''
            
            # Todo el HTML es fijo y los datos del usuario ya están escapados
            return mark_safe(html)
            
        except Exception as e:
            import traceback
            return format_html(
                '<div style="color: #d32f2f; padding: 15px; background: #ffebee; border-radius: 5px;">'
                '<strong>⚠️ Error en desglose:</strong><br>'
                '<code style="font-size: 11px;">{}</code>'
                '</div>',
                traceback.format_exc()
            )
    desglose_completo_html.short_description = 'Desglose Completo'

# =====================================================
# ADMIN: VENTA
# =====================================================

class VentaAdminForm(forms.ModelForm):
    cancelar_venta = forms.BooleanField(required=False, label="Cancelar esta venta")
    motivo_de_cancelacion = forms.CharField(
        required=False, label="Motivo de la cancelación",
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Venta
        fields = '__all__'

    def clean(self):
        datos = super().clean()
        if datos.get('cancelar_venta'):
            if not (datos.get('motivo_de_cancelacion') or '').strip():
                self.add_error('motivo_de_cancelacion', "Indica el motivo de la cancelación.")
            if self.instance.pk is None:
                self.add_error('cancelar_venta', "Una venta nueva no se puede cancelar.")
            elif self.instance.estado not in Venta.ESTADOS_CANCELABLES:
                self.add_error(
                    'cancelar_venta',
                    f"No se puede cancelar una venta {self.instance.get_estado_display().lower()}.",
                )
        return datos


@admin.register(Venta)
class VentaAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = VentaAdminForm
    inlines = [DetalleVentaInline, PagoInline]

    list_display = (
        'numero_venta', 'canal', 'nombre_cliente', 'vendedor', 'fecha_venta_display',
        'estado_display', 'total_venta_display', 'saldo_display',
    )
    list_filter = ('canal', 'estado', 'tipo_envio', 'fecha_venta')
    search_fields = ('nombre_cliente', 'email_cliente', 'telefono_cliente', 'vendedor__username')
    list_select_related = ('vendedor',)
    list_per_page = 30
    actions = ['confirmar_pagos_pendientes', 'marcar_enviadas', 'marcar_entregadas', 'marcar_reservas_vencidas']

    readonly_fields = (
        'estado_display', 'subtotal_display', 'total_iva_display', 'costo_envio_display',
        'total_venta_display', 'saldo_display', 'reserva_vence_en', 'fecha_pago',
        'motivo_cancelacion', 'fecha_cancelacion', 'cancelada_por',
        'fecha_creacion', 'fecha_actualizacion',
    )

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('📋 Venta', {'fields': ('canal', 'estado_display', 'vendedor', 'fecha_venta')}),
            ('👤 Cliente', {'fields': ('cliente', 'nombre_cliente', 'email_cliente', 'telefono_cliente')}),
            ('🚚 Entrega', {'fields': ('tipo_envio', 'direccion_envio', 'ciudad_envio')}),
            ('💰 Totales (los calcula el sistema)', {'fields': (
                'subtotal_display', 'total_iva_display', 'costo_envio_display',
                'total_venta_display', 'saldo_display', 'reserva_vence_en', 'fecha_pago',
            )}),
            ('📝 Notas', {'fields': ('notas',), 'classes': ('collapse',)}),
        ]
        if obj is not None:
            if obj.esta_cancelada:
                fieldsets.append(('❌ Cancelación', {
                    'fields': ('motivo_cancelacion', 'fecha_cancelacion', 'cancelada_por'),
                }))
            elif obj.estado in Venta.ESTADOS_CANCELABLES:
                fieldsets.append(('❌ Cancelar', {
                    'fields': ('cancelar_venta', 'motivo_de_cancelacion'),
                    'classes': ('collapse',),
                    'description': "Si la venta ya descontó stock, las unidades regresan al inventario.",
                }))
            fieldsets.append(('📝 Auditoría', {
                'fields': ('fecha_creacion', 'fecha_actualizacion'), 'classes': ('collapse',),
            }))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            campos.append('canal')  # El canal no cambia después de crear la venta
        return campos

    def get_changeform_initial_data(self, request):
        datos = super().get_changeform_initial_data(request)
        datos.setdefault('vendedor', request.user.pk)
        return datos

    def has_delete_permission(self, request, obj=None):
        return False  # Las ventas no se borran: se cancelan

    # --- Display ---

    def numero_venta(self, obj):
        return format_html('<strong style="color: #2196F3;">#{}</strong>', obj.pk)
    numero_venta.short_description = 'Venta'

    def fecha_venta_display(self, obj):
        return obj.fecha_venta.strftime('%d/%m/%Y %H:%M')
    fecha_venta_display.short_description = 'Fecha'

    COLORES_ESTADO = {
        'ABIERTA': ('#607D8B', '🛒'),
        'PENDIENTE_PAGO': ('#FF9800', '⏳'),
        'PAGADA': ('#2196F3', '✓'),
        'ENVIADA': ('#9C27B0', '🚚'),
        'ENTREGADA': ('#4CAF50', '✅'),
        'VENCIDA': ('#9E9E9E', '⌛'),
        'REQUIERE_REEMBOLSO': ('#E91E63', '↩️'),
        'CANCELADA': ('#F44336', '❌'),
    }

    def estado_display(self, obj):
        if obj is None or obj.pk is None:
            return "Nueva"
        color, icono = self.COLORES_ESTADO.get(obj.estado, ('#999', '•'))
        return format_html(
            '<span style="color: {}; font-weight: bold;">{} {}</span>',
            color, icono, obj.get_estado_display()
        )
    estado_display.short_description = 'Estado'

    @staticmethod
    def _dinero(valor):
        return f"${float(valor):,.0f}"

    def total_venta_display(self, obj):
        return format_html(
            '<strong style="color: #2196F3; font-size: 1.1em;">{}</strong>', self._dinero(obj.total_venta)
        )
    total_venta_display.short_description = 'Total'

    def subtotal_display(self, obj):
        return self._dinero(obj.subtotal)
    subtotal_display.short_description = 'Subtotal (sin IVA)'

    def total_iva_display(self, obj):
        return self._dinero(obj.total_iva)
    total_iva_display.short_description = 'Total IVA'

    def costo_envio_display(self, obj):
        return self._dinero(obj.costo_envio)
    costo_envio_display.short_description = 'Envío (sin IVA)'

    def saldo_display(self, obj):
        if obj is None or obj.pk is None or obj.estado not in Venta.ESTADOS_QUE_ACEPTAN_PAGOS:
            return "-"
        return self._dinero(obj.saldo_pendiente)
    saldo_display.short_description = 'Saldo por pagar'

    # --- Guardar ---

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        venta = form.instance
        venta.actualizar_totales()

        # Pagos marcados para confirmar (después de guardar productos y totales)
        for formset in formsets:
            if formset.model is not Pago:
                continue
            for f in formset.forms:
                if f.instance.pk and getattr(f, 'cleaned_data', {}).get('confirmar_ahora'):
                    if f.instance.estado == Pago.Estado.PENDIENTE:
                        self._ejecutar(request, f.instance.confirmar, request.user)

        if form.cleaned_data.get('cancelar_venta'):
            self._ejecutar(
                request, venta.cancelar, form.cleaned_data['motivo_de_cancelacion'], request.user
            )

    # --- Acciones ---

    @admin.action(description="✓ Confirmar pagos pendientes")
    def confirmar_pagos_pendientes(self, request, queryset):
        confirmados = 0
        for pago in Pago.objects.filter(venta__in=queryset, estado=Pago.Estado.PENDIENTE):
            if self._ejecutar(request, pago.confirmar, request.user):
                confirmados += 1
        self.message_user(request, f"{confirmados} pagos confirmados.")

    @admin.action(description="🚚 Marcar como enviadas")
    def marcar_enviadas(self, request, queryset):
        hechas = sum(self._ejecutar(request, v.marcar_enviada, request.user) for v in queryset)
        self.message_user(request, f"{hechas} ventas marcadas como enviadas.")

    @admin.action(description="✅ Marcar como entregadas")
    def marcar_entregadas(self, request, queryset):
        hechas = sum(self._ejecutar(request, v.marcar_entregada, request.user) for v in queryset)
        self.message_user(request, f"{hechas} ventas marcadas como entregadas.")

    @admin.action(description="⌛ Marcar pedidos con reserva vencida (todos)")
    def marcar_reservas_vencidas(self, request, queryset):
        cantidad = Venta.marcar_reservas_vencidas()
        self.message_user(request, f"{cantidad} pedidos pasaron a vencidos.")


# =====================================================
# ADMIN: PAGO
# =====================================================

@admin.register(Pago)
class PagoAdmin(admin.ModelAdmin):
    list_display = ('referencia', 'venta', 'metodo', 'monto', 'estado', 'fecha_creacion', 'fecha_confirmacion')
    list_filter = ('estado', 'metodo')
    search_fields = ('referencia', 'venta__nombre_cliente')
    list_select_related = ('venta',)
    readonly_fields = (
        'venta', 'metodo', 'monto', 'saldo_a_favor', 'devolucion', 'turno', 'turno_reembolso',
        'referencia', 'estado', 'registrado_por',
        'confirmado_por', 'fecha_creacion', 'fecha_confirmacion',
    )
    actions = ['confirmar', 'rechazar', 'marcar_reembolsados']

    def has_add_permission(self, request):
        return False  # Los pagos se registran desde la venta

    def has_delete_permission(self, request, obj=None):
        return False

    def _aplicar(self, request, queryset, nombre_metodo, texto):
        hechos = 0
        for pago in queryset:
            try:
                if getattr(pago, nombre_metodo)(request.user):
                    hechos += 1
            except ValidationError as e:
                self.message_user(request, f"{pago.referencia}: {' '.join(e.messages)}", level=messages.ERROR)
        self.message_user(request, f"{hechos} pagos {texto}.")

    @admin.action(description="✓ Confirmar")
    def confirmar(self, request, queryset):
        self._aplicar(request, queryset, 'confirmar', 'confirmados')

    @admin.action(description="✗ Rechazar")
    def rechazar(self, request, queryset):
        self._aplicar(request, queryset, 'rechazar', 'rechazados')

    @admin.action(description="↩️ Marcar como reembolsados")
    def marcar_reembolsados(self, request, queryset):
        self._aplicar(request, queryset, 'marcar_reembolsado', 'marcados como reembolsados')


# =====================================================
# ADMIN: MOVIMIENTOS DE INVENTARIO
# =====================================================

class MovimientoInventarioForm(forms.ModelForm):
    """Entradas y ajustes manuales. Las ventas y devoluciones los crea el sistema."""

    tipo = forms.ChoiceField(choices=[
        (MovimientoInventario.Tipo.ENTRADA, 'Entrada'),
        (MovimientoInventario.Tipo.AJUSTE, 'Ajuste'),
    ])

    class Meta:
        model = MovimientoInventario
        fields = ('variacion', 'tipo', 'cantidad', 'motivo')
        help_texts = {
            'cantidad': "Entrada: positiva. Ajuste: positiva para sumar, negativa para restar.",
        }

    def clean(self):
        datos = super().clean()
        cantidad = datos.get('cantidad')
        variacion = datos.get('variacion')
        if cantidad == 0:
            self.add_error('cantidad', "La cantidad no puede ser 0.")
        elif cantidad is not None and datos.get('tipo') == MovimientoInventario.Tipo.ENTRADA and cantidad < 0:
            self.add_error('cantidad', "Una entrada debe ser positiva; para restar usa un ajuste.")
        elif cantidad is not None and variacion is not None and variacion.stock + cantidad < 0:
            self.add_error('cantidad', f"El stock quedaría negativo (stock actual: {variacion.stock}).")
        return datos


@admin.register(MovimientoInventario)
class MovimientoInventarioAdmin(admin.ModelAdmin):
    form = MovimientoInventarioForm
    list_display = ('fecha', 'variacion', 'tipo', 'cantidad', 'stock_anterior', 'stock_nuevo', 'motivo', 'usuario', 'venta')
    list_filter = ('tipo', 'fecha')
    search_fields = ('variacion__producto__nombre', 'motivo')
    list_select_related = ('variacion__producto', 'variacion__color', 'variacion__talla', 'usuario', 'venta')

    def has_change_permission(self, request, obj=None):
        return False  # Los movimientos no se modifican

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        movimiento = mover_stock(
            {obj.variacion_id: obj.cantidad}, obj.tipo, obj.motivo, usuario=request.user
        )[0]
        obj.pk = movimiento.pk
        obj.stock_anterior = movimiento.stock_anterior
        obj.stock_nuevo = movimiento.stock_nuevo
        obj.usuario = movimiento.usuario
        obj.fecha = movimiento.fecha
        obj._state.adding = False

# =====================================================
# ADMIN: HISTORIAL DE PRECIOS
# =====================================================

# =====================================================
# ADMIN: PROVEEDORES Y COMPRAS (solo administradores)
# =====================================================

@admin.register(Proveedor)
class ProveedorAdmin(SoloAdministradoresMixin, admin.ModelAdmin):
    list_display = ('nombre', 'nit', 'contacto', 'telefono', 'email', 'activo')
    list_filter = ('activo',)
    search_fields = ('nombre', 'nit', 'contacto', 'email')


class DetalleCompraInline(SoloAdministradoresMixin, admin.TabularInline):
    model = DetalleCompra
    extra = 1
    fields = ('variacion', 'cantidad', 'costo_unitario', 'subtotal_display')
    readonly_fields = ('subtotal_display',)
    autocomplete_fields = ('variacion',)

    def subtotal_display(self, obj):
        if obj is None or obj.pk is None:
            return "-"
        return f"${float(obj.subtotal):,.0f}"
    subtotal_display.short_description = 'Subtotal (sin IVA)'

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)


class CompraAdminForm(forms.ModelForm):
    recibir_compra = forms.BooleanField(
        required=False, label="Recibir la mercancía al guardar",
        help_text="Suma las unidades al stock y recalcula el costo promedio. Después ya no se edita.",
    )
    anular_compra = forms.BooleanField(required=False, label="Anular esta compra")
    motivo_de_anulacion = forms.CharField(
        required=False, label="Motivo de la anulación", widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Compra
        fields = '__all__'

    def clean(self):
        datos = super().clean()
        if datos.get('recibir_compra') and datos.get('anular_compra'):
            raise ValidationError("Elige recibir o anular, no las dos.")
        if datos.get('anular_compra'):
            if self.instance.pk is None:
                self.add_error('anular_compra', "Una compra nueva no se anula; simplemente no la guardes.")
            if not (datos.get('motivo_de_anulacion') or '').strip():
                self.add_error('motivo_de_anulacion', "Indica el motivo de la anulación.")
        return datos


@admin.register(Compra)
class CompraAdmin(SoloAdministradoresMixin, AccionesSegurasMixin, admin.ModelAdmin):
    form = CompraAdminForm
    inlines = [DetalleCompraInline]
    list_display = ('numero', 'proveedor', 'numero_factura', 'fecha_compra', 'estado_display', 'total_display')
    list_filter = ('estado', 'proveedor', 'fecha_compra')
    search_fields = ('proveedor__nombre', 'numero_factura')
    list_select_related = ('proveedor',)
    actions = ['recibir_compras']
    readonly_fields = (
        'estado_display', 'total_display', 'creada_por', 'fecha_recepcion', 'recibida_por',
        'motivo_anulacion', 'fecha_anulacion', 'anulada_por', 'fecha_creacion', 'fecha_actualizacion',
    )

    COLORES_ESTADO = {'BORRADOR': '#607D8B', 'RECIBIDA': '#4CAF50', 'ANULADA': '#F44336'}

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('🧾 Compra', {'fields': ('proveedor', 'numero_factura', 'fecha_compra', 'estado_display', 'total_display')}),
            ('📝 Notas', {'fields': ('notas',), 'classes': ('collapse',)}),
        ]
        if obj is None or obj.es_editable:
            fieldsets.append(('📦 Recibir', {
                'fields': ('recibir_compra',),
                'description': "Los costos se escriben SIN IVA.",
            }))
        if obj is not None and obj.estado == Compra.Estado.RECIBIDA:
            fieldsets.append(('📦 Recepción', {'fields': ('fecha_recepcion', 'recibida_por')}))
        if obj is not None and obj.estado != Compra.Estado.ANULADA:
            fieldsets.append(('❌ Anular', {
                'fields': ('anular_compra', 'motivo_de_anulacion'),
                'classes': ('collapse',),
                'description': "Si ya se recibió, las unidades salen del inventario "
                               "(solo si siguen disponibles) y se revierte el costo promedio.",
            }))
        if obj is not None and obj.estado == Compra.Estado.ANULADA:
            fieldsets.append(('❌ Anulación', {'fields': ('motivo_anulacion', 'fecha_anulacion', 'anulada_por')}))
        if obj is not None:
            fieldsets.append(('📝 Auditoría', {
                'fields': ('creada_por', 'fecha_creacion', 'fecha_actualizacion'), 'classes': ('collapse',),
            }))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None and not obj.es_editable:
            campos += ['proveedor', 'numero_factura', 'fecha_compra']
        return campos

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False  # Las compras recibidas se anulan
        return super().has_delete_permission(request, obj)

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'Compra'

    def estado_display(self, obj):
        if obj is None or obj.pk is None:
            return "Nueva (borrador)"
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            self.COLORES_ESTADO.get(obj.estado, '#999'), obj.get_estado_display(),
        )
    estado_display.short_description = 'Estado'

    def total_display(self, obj):
        return f"${float(obj.total):,.0f}" if obj and obj.pk else "-"
    total_display.short_description = 'Total (sin IVA)'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.creada_por = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        compra = form.instance
        if form.cleaned_data.get('recibir_compra'):
            self._ejecutar(request, compra.recibir, request.user)
        elif form.cleaned_data.get('anular_compra'):
            self._ejecutar(request, compra.anular, form.cleaned_data['motivo_de_anulacion'], request.user)

    @admin.action(description="📦 Recibir compras seleccionadas")
    def recibir_compras(self, request, queryset):
        hechas = sum(
            self._ejecutar(request, c.recibir, request.user)
            for c in queryset.filter(estado=Compra.Estado.BORRADOR)
        )
        self.message_user(request, f"{hechas} compras recibidas.")


# =====================================================
# ADMIN: DEVOLUCIONES, CAMBIOS Y SALDO A FAVOR
# =====================================================

@admin.register(SaldoAFavor)
class SaldoAFavorAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion')
    search_fields = ('codigo', 'nombre_cliente', 'cliente__username', 'cliente__email')
    readonly_fields = ('codigo', 'cliente', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion')

    def has_add_permission(self, request):
        return False  # Los crea una devolución

    def has_delete_permission(self, request, obj=None):
        return False


class LineaDevolucionInline(admin.TabularInline):
    model = LineaDevolucion
    extra = 1
    fields = ('detalle_venta', 'cantidad', 'reingresa_stock', 'precio_unitario', 'subtotal_display')
    readonly_fields = ('precio_unitario', 'subtotal_display')

    def subtotal_display(self, obj):
        if obj is None or obj.pk is None or not obj.precio_unitario:
            return "-"
        return f"${float(obj.subtotal):,.0f}"
    subtotal_display.short_description = 'Subtotal'

    def get_formset(self, request, obj=None, **kwargs):
        self._devolucion = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'detalle_venta':
            devolucion = getattr(self, '_devolucion', None)
            kwargs['queryset'] = DetalleVenta.objects.filter(
                venta_id=devolucion.venta_id if devolucion else None
            ).select_related('variacion__producto', 'variacion__color', 'variacion__talla')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)


class DevolucionAdminForm(forms.ModelForm):
    confirmar_devolucion = forms.BooleanField(
        required=False, label="Confirmar al guardar",
        help_text="Aplica la devolución o el cambio. Después ya no se modifica.",
    )

    class Meta:
        model = Devolucion
        fields = '__all__'


@admin.register(Devolucion)
class DevolucionAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = DevolucionAdminForm
    list_display = ('numero', 'tipo', 'venta', 'estado', 'valor_total_display', 'forma_reembolso',
                    'metodo_reembolso', 'fecha_creacion')
    list_filter = ('tipo', 'estado', 'forma_reembolso', 'metodo_reembolso')
    search_fields = ('venta__nombre_cliente', 'motivo', 'saldo_a_favor__codigo')
    list_select_related = ('venta',)
    autocomplete_fields = ('venta',)
    readonly_fields = (
        'estado', 'valor_total_display', 'saldo_a_favor', 'venta_nueva_link', 'registrada_por',
        'confirmada_por', 'fecha_confirmacion', 'fecha_creacion',
    )

    def get_inlines(self, request, obj):
        # Los productos se eligen después de guardar, cuando ya se sabe la venta
        return [LineaDevolucionInline] if obj is not None else []

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('↩️ Devolución o cambio', {
                'fields': ('venta', 'tipo', 'motivo', 'forma_reembolso', 'metodo_reembolso'),
                'description': "Se devuelve el precio pagado con IVA; el envío no se devuelve. "
                               "En un cambio, si lo nuevo cuesta menos no se reembolsa la diferencia.",
            }),
        ]
        if obj is None:
            fieldsets[0][1]['description'] += " Guarda para elegir los productos."
        elif obj.es_editable:
            fieldsets.append(('✓ Confirmar', {'fields': ('confirmar_devolucion',)}))
        if obj is not None:
            fieldsets.append(('Resultado', {'fields': (
                'estado', 'valor_total_display', 'saldo_a_favor', 'venta_nueva_link',
                'registrada_por', 'confirmada_por', 'fecha_confirmacion', 'fecha_creacion',
            )}))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            campos.append('venta')
            if not obj.es_editable:
                campos += ['tipo', 'motivo', 'forma_reembolso', 'metodo_reembolso']
        return campos

    def has_change_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False  # Confirmada: solo lectura
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False
        return super().has_delete_permission(request, obj)

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'N.º'

    def valor_total_display(self, obj):
        return f"${float(obj.valor_total):,.0f}" if obj and obj.valor_total else "-"
    valor_total_display.short_description = 'Valor devuelto (con IVA)'

    def venta_nueva_link(self, obj):
        if not obj or not obj.venta_nueva_id:
            return "-"
        url = reverse('admin:productos_venta_change', args=[obj.venta_nueva_id])
        return format_html('<a href="{}">Venta #{}</a>', url, obj.venta_nueva_id)
    venta_nueva_link.short_description = 'Venta nueva del cambio'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.registrada_por = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        devolucion = form.instance
        if form.cleaned_data.get('confirmar_devolucion'):
            if self._ejecutar(request, devolucion.confirmar, request.user) and devolucion.venta_nueva_id:
                url = reverse('admin:productos_venta_change', args=[devolucion.venta_nueva_id])
                self.message_user(request, format_html(
                    'Se creó la <a href="{}">venta #{}</a> con un crédito de ${}: agrega los productos '
                    'nuevos y confirma el crédito (y el pago de la diferencia, si la hay).',
                    url, devolucion.venta_nueva_id, f"{float(devolucion.valor_total):,.0f}",
                ))


# =====================================================
# ADMIN: CAJA POR TURNO
# =====================================================

class MovimientoCajaInline(admin.TabularInline):
    model = MovimientoCaja
    extra = 0
    fields = ('tipo', 'monto', 'motivo', 'usuario', 'fecha')
    readonly_fields = ('usuario', 'fecha')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return obj is not None and obj.esta_abierto and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return False  # Los movimientos de caja no se modifican


class TurnoCajaForm(forms.ModelForm):
    cerrar_turno = forms.BooleanField(required=False, label="Cerrar el turno al guardar")
    efectivo_contado_cierre = forms.DecimalField(
        required=False, min_value=0, max_digits=12, decimal_places=2, label="Efectivo contado",
        help_text="Cuenta el efectivo de la caja y escribe el total (cierre ciego).",
    )
    nota_de_cierre = forms.CharField(
        required=False, label="Nota", widget=forms.Textarea(attrs={'rows': 2}),
        help_text="Obligatoria si lo contado no coincide con lo esperado.",
    )
    usuario_actual = None  # Lo asigna el admin

    class Meta:
        model = TurnoCaja
        fields = ('efectivo_inicial',)

    def clean(self):
        datos = super().clean()
        if self.instance.pk is None and TurnoCaja.abierto_de(self.usuario_actual):
            raise ValidationError("Ya tienes un turno de caja abierto: ciérralo antes de abrir otro.")
        if datos.get('cerrar_turno') and datos.get('efectivo_contado_cierre') is None:
            self.add_error('efectivo_contado_cierre', "Escribe el efectivo contado.")
        return datos


@admin.register(TurnoCaja)
class TurnoCajaAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = TurnoCajaForm
    list_display = ('numero', 'usuario', 'estado', 'fecha_apertura', 'fecha_cierre',
                    'efectivo_inicial', 'efectivo_contado', 'efectivo_esperado', 'diferencia_display')
    list_filter = ('estado', 'usuario')
    list_select_related = ('usuario',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs if es_administrador(request) else qs.filter(usuario=request.user)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        return type('TurnoCajaFormConUsuario', (form,), {'usuario_actual': request.user})

    def get_inlines(self, request, obj):
        return [MovimientoCajaInline] if obj is not None else []

    def _ve_esperado(self, request, obj):
        # Cierre ciego: mientras el turno está abierto, solo el administrador ve el esperado
        return obj is not None and (not obj.esta_abierto or es_administrador(request))

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return [('Abrir turno', {
                'fields': ('efectivo_inicial',),
                'description': "Cuenta la base de efectivo con la que empiezas.",
            })]
        fieldsets = [('Turno', {'fields': ('usuario', 'estado', 'fecha_apertura', 'efectivo_inicial')})]
        if self._ve_esperado(request, obj):
            fieldsets.append(('Resumen', {'fields': ('resumen_html',)}))
        if obj.esta_abierto:
            fieldsets.append(('Cerrar turno', {
                'fields': ('cerrar_turno', 'efectivo_contado_cierre', 'nota_de_cierre'),
            }))
        else:
            fieldsets.append(('Cierre', {'fields': (
                'fecha_cierre', 'cerrado_por', 'efectivo_contado', 'efectivo_esperado',
                'diferencia_display', 'nota_cierre',
            )}))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return ('usuario', 'estado', 'fecha_apertura', 'efectivo_inicial', 'resumen_html',
                'fecha_cierre', 'cerrado_por', 'efectivo_contado', 'efectivo_esperado',
                'diferencia_display', 'nota_cierre')

    def has_change_permission(self, request, obj=None):
        if obj is not None and not obj.esta_abierto:
            return False  # Cerrado: solo lectura
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'Turno'

    def diferencia_display(self, obj):
        if obj.diferencia is None:
            return "-"
        if obj.diferencia == 0:
            return "Sin diferencia"
        color, texto = ('#4CAF50', 'Sobrante') if obj.diferencia > 0 else ('#F44336', 'Faltante')
        return format_html('<strong style="color: {};">{} ${}</strong>', color, texto,
                           f"{abs(float(obj.diferencia)):,.0f}")
    diferencia_display.short_description = 'Diferencia'

    def resumen_html(self, obj):
        r = obj.resumen()
        metodos = dict(Pago.Metodo.choices)
        filas = [("Efectivo inicial", r['efectivo_inicial'])]
        filas += [(f"Cobros · {metodos.get(m, m)}", v) for m, v in sorted(r['cobros_por_metodo'].items())]
        filas += [(f"Reembolsos · {metodos.get(m, m)}", -v) for m, v in sorted(r['reembolsos_por_metodo'].items())]
        filas += [("Ingresos de efectivo", r['ingresos']), ("Retiros de efectivo", -r['retiros'])]
        cuerpo = format_html_join(
            '', '<tr><td style="padding: 2px 12px 2px 0;">{}</td><td style="text-align: right;">{}</td></tr>',
            ((texto, f"${float(valor):,.0f}") for texto, valor in filas),
        )
        return format_html(
            '<table>{}<tr><th style="padding-top: 6px; text-align: left;">Efectivo esperado</th>'
            '<th style="text-align: right;">{}</th></tr></table>',
            cuerpo, f"${float(r['efectivo_esperado']):,.0f}",
        )
    resumen_html.short_description = 'Resumen del turno'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.usuario = request.user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        if formset.model is not MovimientoCaja:
            return super().save_formset(request, form, formset, change)
        # Pasan por el modelo: motivo, permiso y que el retiro no supere el efectivo en caja
        turno = form.instance
        formset.new_objects, formset.changed_objects, formset.deleted_objects = [], [], []
        for f in formset.forms:
            if f.instance.pk is None and f.has_changed() and f.cleaned_data and not f.cleaned_data.get('DELETE'):
                try:
                    formset.new_objects.append(turno.registrar_movimiento(
                        f.cleaned_data['tipo'], f.cleaned_data['monto'], f.cleaned_data['motivo'], request.user,
                    ))
                except ValidationError as e:
                    self.message_user(request, " ".join(e.messages), level=messages.ERROR)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if form.cleaned_data.get('cerrar_turno'):
            turno = form.instance
            if self._ejecutar(request, turno.cerrar, form.cleaned_data['efectivo_contado_cierre'],
                              form.cleaned_data.get('nota_de_cierre'), request.user):
                turno.refresh_from_db()
                self.message_user(request, f"Turno cerrado. Esperado ${float(turno.efectivo_esperado):,.0f}, "
                                           f"contado ${float(turno.efectivo_contado):,.0f}.")


@admin.register(HistorialPrecio)
class HistorialPrecioAdmin(admin.ModelAdmin):
    list_display = ('variacion_info', 'tipo_cambio_display', 'precios_cambio', 'fecha_cambio', 'usuario')
    list_filter = ('tipo_cambio', 'fecha_cambio')
    search_fields = ('variacion__producto__nombre', 'razon_cambio', 'usuario__username')
    readonly_fields = ('fecha_cambio', 'usuario')
    list_per_page = 50
    
    def variacion_info(self, obj):
        if obj.variacion:
            return f"{obj.variacion.producto.nombre} - {obj.variacion.color.nombre} - {obj.variacion.talla.nombre}"
        return "Variación eliminada"
    variacion_info.short_description = 'Variación'
    
    def tipo_cambio_display(self, obj):
        colores = {
            'compra': '#2196F3',
            'venta': '#4CAF50',
            'ganancia': '#FF9800',
            'iva': '#9C27B0',
            'descuento': '#F44336'
        }
        color = colores.get(obj.tipo_cambio, '#666')
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            color, obj.get_tipo_cambio_display()
        )
    tipo_cambio_display.short_description = 'Tipo'
    
    def precios_cambio(self, obj):
        if obj.tipo_cambio == 'compra':
            ant = obj.precio_compra_anterior or 0
            nuevo = obj.precio_compra_nuevo or 0
            return format_html(
                '${} → <strong>${}</strong>',
                f"{float(ant):,.0f}", f"{float(nuevo):,.0f}"
            )
        elif obj.tipo_cambio == 'venta':
            ant = obj.precio_venta_anterior or 0
            nuevo = obj.precio_venta_nuevo or 0
            return format_html(
                '${} → <strong>${}</strong>',
                f"{float(ant):,.0f}", f"{float(nuevo):,.0f}"
            )
        return "Varios cambios"
    precios_cambio.short_description = 'Cambios'
    
    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'variacion__producto', 'variacion__color', 'variacion__talla', 'usuario'
        )

# =====================================================
# ADMIN: CONFIGURACIÓN DEL SISTEMA
# =====================================================

@admin.register(ConfiguracionSistema)
class ConfiguracionSistemaAdmin(admin.ModelAdmin):
    list_display = ('margen_default', 'iva_porcentaje_display', 'unidad_redondeo', 'actualizado')
    
    def iva_porcentaje_display(self, obj):
        return f"{obj.iva_porcentaje}%"
    iva_porcentaje_display.short_description = 'IVA %'
    
    def actualizado(self, obj):
        return obj.fecha_actualizacion.strftime('%d/%m/%Y %H:%M') if obj.fecha_actualizacion else ""
    actualizado.short_description = 'Actualizado'
    
    def has_add_permission(self, request):
        return not ConfiguracionSistema.objects.exists()

# =====================================================
# CONFIGURACIÓN DEL SITIO ADMIN
# =====================================================

admin.site.site_header = "Administración de Productos"
admin.site.site_title = "Sistema de Productos"
admin.site.index_title = "Panel de Administración"