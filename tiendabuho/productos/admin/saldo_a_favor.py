"""Vales de saldo a favor."""
from django.contrib import admin

from ..models import SaldoAFavor


@admin.register(SaldoAFavor)
class SaldoAFavorAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion')
    search_fields = ('codigo', 'nombre_cliente', 'cliente__username', 'cliente__email')
    readonly_fields = ('codigo', 'cliente', 'nombre_cliente', 'monto_inicial', 'saldo', 'fecha_creacion')

    def has_add_permission(self, request):
        return False  # Los crea una devolución

    def has_delete_permission(self, request, obj=None):
        return False
