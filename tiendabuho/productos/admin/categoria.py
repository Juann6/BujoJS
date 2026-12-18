"""Categorías."""
from django.contrib import admin
from django.utils.html import format_html

from ..models import Categoria


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'activa', 'productos_count')
    list_filter = ('activa',)
    search_fields = ('nombre',)
    
    def productos_count(self, obj):
        count = obj.productos.count()
        return format_html('<span style="font-weight: bold;">{}</span>', count)
    productos_count.short_description = 'Productos'
