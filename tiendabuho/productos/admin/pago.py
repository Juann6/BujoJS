"""Pagos."""
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from ..models import Pago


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
