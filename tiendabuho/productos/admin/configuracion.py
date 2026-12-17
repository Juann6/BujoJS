"""Configuración del sistema."""
from django.contrib import admin

from ..models import ConfiguracionSistema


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
