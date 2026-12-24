"""Gastos del negocio (solo administradores: la nómina es información sensible)."""
from django import forms
from django.contrib import admin
from django.utils.html import format_html

from ..models import CategoriaGasto, Gasto
from .base import AccionesSegurasMixin, SoloAdministradoresMixin


@admin.register(CategoriaGasto)
class CategoriaGastoAdmin(SoloAdministradoresMixin, admin.ModelAdmin):
    list_display = ('nombre', 'es_nomina', 'activa')
    list_filter = ('es_nomina', 'activa')
    search_fields = ('nombre',)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.gastos.exists():
            return False  # Con gastos registrados se desactiva, no se borra
        return super().has_delete_permission(request, obj)


class GastoAdminForm(forms.ModelForm):
    anular_gasto = forms.BooleanField(required=False, label="Anular este gasto")
    motivo_de_anulacion = forms.CharField(
        required=False, label="Motivo de la anulación", widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Gasto
        fields = '__all__'

    def clean(self):
        datos = super().clean()
        if datos.get('anular_gasto') and not (datos.get('motivo_de_anulacion') or '').strip():
            self.add_error('motivo_de_anulacion', "Indica el motivo de la anulación.")
        return datos


@admin.register(Gasto)
class GastoAdmin(SoloAdministradoresMixin, AccionesSegurasMixin, admin.ModelAdmin):
    form = GastoAdminForm
    list_display = ('fecha', 'categoria', 'descripcion', 'valor_display', 'medio_pago', 'proveedor', 'estado_display')
    list_filter = ('anulado', 'categoria', 'medio_pago', 'fecha')
    search_fields = ('descripcion', 'proveedor__nombre', 'categoria__nombre')
    list_select_related = ('categoria', 'proveedor')
    autocomplete_fields = ('proveedor',)
    date_hierarchy = 'fecha'
    readonly_fields = ('estado_display', 'registrado_por', 'motivo_anulacion', 'fecha_anulacion', 'anulado_por',
                       'fecha_creacion', 'fecha_actualizacion')

    def get_fieldsets(self, request, obj=None):
        fieldsets = [('💸 Gasto', {'fields': ('fecha', 'categoria', 'descripcion', 'valor', 'medio_pago',
                                             'proveedor', 'comprobante', 'estado_display')})]
        if obj is not None and not obj.anulado:
            fieldsets.append(('❌ Anular', {'fields': ('anular_gasto', 'motivo_de_anulacion'),
                                           'classes': ('collapse',)}))
        if obj is not None and obj.anulado:
            fieldsets.append(('❌ Anulación', {'fields': ('motivo_anulacion', 'fecha_anulacion', 'anulado_por')}))
        if obj is not None:
            fieldsets.append(('📝 Auditoría', {'fields': ('registrado_por', 'fecha_creacion', 'fecha_actualizacion'),
                                              'classes': ('collapse',)}))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.anulado:
            campos += ['fecha', 'categoria', 'descripcion', 'valor', 'medio_pago', 'proveedor', 'comprobante']
        return campos

    def has_delete_permission(self, request, obj=None):
        return False  # Los gastos se anulan, nunca se borran

    def valor_display(self, obj):
        return f"${float(obj.valor):,.0f}"
    valor_display.short_description = 'Valor'

    def estado_display(self, obj):
        if obj is None or obj.pk is None:
            return "Nuevo"
        if obj.anulado:
            return format_html('<span style="color: #F44336; font-weight: bold;">Anulado</span>')
        return format_html('<span style="color: #4CAF50; font-weight: bold;">Vigente</span>')
    estado_display.short_description = 'Estado'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.registrado_por = request.user
        if change and form.cleaned_data.get('anular_gasto'):
            # Primero se anula (sin guardar otros cambios del formulario sobre un gasto que se cierra)
            self._ejecutar(request, obj.anular, form.cleaned_data['motivo_de_anulacion'], request.user)
            return
        super().save_model(request, obj, form, change)
