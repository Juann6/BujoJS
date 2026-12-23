"""Variaciones: precios, costos (solo administradores) y stock por movimientos."""
from decimal import Decimal

from django import forms
from django.contrib import admin
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe

from ..models import Variacion
from .base import ERRORES_NUMERICOS, es_administrador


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
        'aplica_iva_display',
        'precio_final_calculado_display',
        'stock_display',
        'margen_real_display'
    )
    list_filter = ('producto__categoria', 'producto__aplica_iva', 'color', 'talla', 'descuento_aplicado')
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
        'aplica_iva_display',
        'precio_antes_descuento_display',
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
                'aplica_iva_display',
                'iva_porcentaje',
                'descuento_aplicado',
                'precio_antes_descuento_display',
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
                → Ganancia real = $100.000 - $70.000 = $30.000 (30% del precio)<br>
                <br>
                <strong>IVA:</strong> la casilla <strong>Aplica IVA</strong> está en el producto. Marcada, se suma la
                tarifa de esta variación (por defecto 19%): $100.000 → $119.000. Sin marcar, el cliente paga $100.000.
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
    
    @admin.display(description='Aplica IVA (del producto)', boolean=True)
    def aplica_iva_display(self, obj):
        return obj.aplica_iva

    def precio_antes_descuento_display(self, obj):
        try:
            return f"${float(obj.precio_antes_descuento):,.0f}"
        except ERRORES_NUMERICOS:
            return "$0"
    precio_antes_descuento_display.short_description = 'Precio al cliente sin descuento'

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
            aplica_iva = desglose.get('aplica_iva', True)
            costo_venta = get_val('costo_venta_unitario')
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
                ((f"🧾 + IVA ({iva_porcentaje:.1f}%)", f"${iva_monto:,.0f}") if aplica_iva
                 else ("🧾 IVA (el producto no aplica IVA)", "$0")),
                ("<strong style='font-size: 1.1em; color: #2196F3;'>💰 PRECIO FINAL AL CLIENTE</strong>", 
                 f"<strong style='font-size: 1.1em; color: #2196F3;'>${precio_final:,.0f}</strong>"),
                ("", ""),
                ("📦 Costo por unidad vendida (promedio + fijos)", f"${costo_venta:,.0f}"),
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
            
        except Exception:
            import traceback
            return format_html(
                '<div style="color: #d32f2f; padding: 15px; background: #ffebee; border-radius: 5px;">'
                '<strong>⚠️ Error en desglose:</strong><br>'
                '<code style="font-size: 11px;">{}</code>'
                '</div>',
                traceback.format_exc()
            )
    desglose_completo_html.short_description = 'Desglose Completo'
