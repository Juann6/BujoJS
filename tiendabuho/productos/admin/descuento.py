"""Descuentos."""
from django.contrib import admin
from django.utils.safestring import mark_safe

from ..models import Descuento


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
