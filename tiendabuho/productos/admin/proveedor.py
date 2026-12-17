"""Proveedores (solo administradores)."""
from django.contrib import admin

from ..models import Proveedor
from .base import SoloAdministradoresMixin


@admin.register(Proveedor)
class ProveedorAdmin(SoloAdministradoresMixin, admin.ModelAdmin):
    list_display = ('nombre', 'nit', 'contacto', 'telefono', 'email', 'activo')
    list_filter = ('activo',)
    search_fields = ('nombre', 'nit', 'contacto', 'email')
