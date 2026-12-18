"""Devoluciones y cambios."""
from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from ..models import DetalleVenta, Devolucion, LineaDevolucion
from .base import AccionesSegurasMixin


class LineaDevolucionInline(admin.TabularInline):
    model = LineaDevolucion
    extra = 1
    fields = ('detalle_venta', 'cantidad', 'reingresa_stock', 'precio_unitario', 'subtotal_display')
    readonly_fields = ('precio_unitario', 'subtotal_display')

    def subtotal_display(self, obj):
        if obj is None or obj.pk is None or not obj.precio_unitario:
            return "-"
        return f"${float(obj.subtotal):,.0f}"
    subtotal_display.short_description = 'Subtotal'

    def get_formset(self, request, obj=None, **kwargs):
        self._devolucion = obj
        return super().get_formset(request, obj, **kwargs)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'detalle_venta':
            devolucion = getattr(self, '_devolucion', None)
            kwargs['queryset'] = DetalleVenta.objects.filter(
                venta_id=devolucion.venta_id if devolucion else None
            ).select_related('variacion__producto', 'variacion__color', 'variacion__talla')
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)


class DevolucionAdminForm(forms.ModelForm):
    confirmar_devolucion = forms.BooleanField(
        required=False, label="Confirmar al guardar",
        help_text="Aplica la devolución o el cambio. Después ya no se modifica.",
    )

    class Meta:
        model = Devolucion
        fields = '__all__'


@admin.register(Devolucion)
class DevolucionAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = DevolucionAdminForm
    list_display = ('numero', 'tipo', 'venta', 'estado', 'valor_total_display', 'forma_reembolso',
                    'metodo_reembolso', 'fecha_creacion')
    list_filter = ('tipo', 'estado', 'forma_reembolso', 'metodo_reembolso')
    search_fields = ('venta__nombre_cliente', 'motivo', 'saldo_a_favor__codigo')
    list_select_related = ('venta',)
    autocomplete_fields = ('venta',)
    readonly_fields = (
        'estado', 'valor_total_display', 'saldo_a_favor', 'venta_nueva_link', 'registrada_por',
        'confirmada_por', 'fecha_confirmacion', 'fecha_creacion',
    )

    def get_inlines(self, request, obj):
        # Los productos se eligen después de guardar, cuando ya se sabe la venta
        return [LineaDevolucionInline] if obj is not None else []

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('↩️ Devolución o cambio', {
                'fields': ('venta', 'tipo', 'motivo', 'forma_reembolso', 'metodo_reembolso'),
                'description': "Se devuelve el precio pagado con IVA; el envío no se devuelve. "
                               "En un cambio, si lo nuevo cuesta menos no se reembolsa la diferencia.",
            }),
        ]
        if obj is None:
            fieldsets[0][1]['description'] += " Guarda para elegir los productos."
        elif obj.es_editable:
            fieldsets.append(('✓ Confirmar', {'fields': ('confirmar_devolucion',)}))
        if obj is not None:
            fieldsets.append(('Resultado', {'fields': (
                'estado', 'valor_total_display', 'saldo_a_favor', 'venta_nueva_link',
                'registrada_por', 'confirmada_por', 'fecha_confirmacion', 'fecha_creacion',
            )}))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            campos.append('venta')
            if not obj.es_editable:
                campos += ['tipo', 'motivo', 'forma_reembolso', 'metodo_reembolso']
        return campos

    def has_change_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False  # Confirmada: solo lectura
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False
        return super().has_delete_permission(request, obj)

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'N.º'

    def valor_total_display(self, obj):
        return f"${float(obj.valor_total):,.0f}" if obj and obj.valor_total else "-"
    valor_total_display.short_description = 'Valor devuelto (con IVA)'

    def venta_nueva_link(self, obj):
        if not obj or not obj.venta_nueva_id:
            return "-"
        url = reverse('admin:productos_venta_change', args=[obj.venta_nueva_id])
        return format_html('<a href="{}">Venta #{}</a>', url, obj.venta_nueva_id)
    venta_nueva_link.short_description = 'Venta nueva del cambio'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.registrada_por = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        devolucion = form.instance
        if form.cleaned_data.get('confirmar_devolucion'):
            if self._ejecutar(request, devolucion.confirmar, request.user) and devolucion.venta_nueva_id:
                url = reverse('admin:productos_venta_change', args=[devolucion.venta_nueva_id])
                self.message_user(request, format_html(
                    'Se creó la <a href="{}">venta #{}</a> con un crédito de ${}: agrega los productos '
                    'nuevos y confirma el crédito (y el pago de la diferencia, si la hay).',
                    url, devolucion.venta_nueva_id, f"{float(devolucion.valor_total):,.0f}",
                ))
