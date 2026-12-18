"""Tallas."""
from django.contrib import admin

from ..models import Talla


@admin.register(Talla)
class TallaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'variaciones_count')
    search_fields = ('nombre',)
    
    def variaciones_count(self, obj):
        return obj.variacion_set.count()
    variaciones_count.short_description = 'En variaciones'
