"""Imágenes de productos."""
from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from ..models import ImagenProducto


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
