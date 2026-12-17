"""Movimientos de inventario (entradas y ajustes manuales)."""
from django import forms
from django.contrib import admin

from ..models import MovimientoInventario, mover_stock


class MovimientoInventarioForm(forms.ModelForm):
    """Entradas y ajustes manuales. Las ventas y devoluciones los crea el sistema."""

    tipo = forms.ChoiceField(choices=[
        (MovimientoInventario.Tipo.ENTRADA, 'Entrada'),
        (MovimientoInventario.Tipo.AJUSTE, 'Ajuste'),
    ])

    class Meta:
        model = MovimientoInventario
        fields = ('variacion', 'tipo', 'cantidad', 'motivo')
        help_texts = {
            'cantidad': "Entrada: positiva. Ajuste: positiva para sumar, negativa para restar.",
        }

    def clean(self):
        datos = super().clean()
        cantidad = datos.get('cantidad')
        variacion = datos.get('variacion')
        if cantidad == 0:
            self.add_error('cantidad', "La cantidad no puede ser 0.")
        elif cantidad is not None and datos.get('tipo') == MovimientoInventario.Tipo.ENTRADA and cantidad < 0:
            self.add_error('cantidad', "Una entrada debe ser positiva; para restar usa un ajuste.")
        elif cantidad is not None and variacion is not None and variacion.stock + cantidad < 0:
            self.add_error('cantidad', f"El stock quedaría negativo (stock actual: {variacion.stock}).")
        return datos


@admin.register(MovimientoInventario)
class MovimientoInventarioAdmin(admin.ModelAdmin):
    form = MovimientoInventarioForm
    list_display = ('fecha', 'variacion', 'tipo', 'cantidad', 'stock_anterior', 'stock_nuevo', 'motivo', 'usuario', 'venta')
    list_filter = ('tipo', 'fecha')
    search_fields = ('variacion__producto__nombre', 'motivo')
    list_select_related = ('variacion__producto', 'variacion__color', 'variacion__talla', 'usuario', 'venta')

    def has_change_permission(self, request, obj=None):
        return False  # Los movimientos no se modifican

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        movimiento = mover_stock(
            {obj.variacion_id: obj.cantidad}, obj.tipo, obj.motivo, usuario=request.user
        )[0]
        obj.pk = movimiento.pk
        obj.stock_anterior = movimiento.stock_anterior
        obj.stock_nuevo = movimiento.stock_nuevo
        obj.usuario = movimiento.usuario
        obj.fecha = movimiento.fecha
        obj._state.adding = False
