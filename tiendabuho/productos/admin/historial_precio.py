"""Historial de precios."""
from django.contrib import admin
from django.utils.html import format_html

from ..models import HistorialPrecio


@admin.register(HistorialPrecio)
class HistorialPrecioAdmin(admin.ModelAdmin):
    list_display = ('variacion_info', 'tipo_cambio_display', 'precios_cambio', 'ganancia_cambio',
                    'costo_fijo_cambio', 'fecha_cambio', 'usuario')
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
    
    @staticmethod
    def _cambio(anterior, nuevo, formato):
        if anterior is None and nuevo is None:
            return "-"
        if anterior == nuevo:
            return formato(nuevo)
        return format_html('{} → <strong>{}</strong>', formato(anterior or 0), formato(nuevo or 0))

    def ganancia_cambio(self, obj):
        return self._cambio(obj.porcentaje_ganancia_anterior, obj.porcentaje_ganancia_nuevo,
                            lambda v: f"{float(v):.2f}%")
    ganancia_cambio.short_description = '% ganancia'

    def costo_fijo_cambio(self, obj):
        return self._cambio(obj.costo_fijo_anterior, obj.costo_fijo_nuevo, lambda v: f"${float(v):,.0f}")
    costo_fijo_cambio.short_description = 'Costos fijos'

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'variacion__producto', 'variacion__color', 'variacion__talla', 'usuario'
        )
