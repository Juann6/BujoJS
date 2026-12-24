"""Compras a proveedores (solo administradores)."""
from functools import partial

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.utils.html import format_html

from ..models import MEDIOS_PAGO_EGRESO, Compra, DetalleCompra
from .base import AccionesSegurasMixin, SoloAdministradoresMixin


class DetalleCompraInline(SoloAdministradoresMixin, admin.TabularInline):
    model = DetalleCompra
    extra = 1
    fields = ('variacion', 'cantidad', 'costo_unitario', 'subtotal_display')
    readonly_fields = ('subtotal_display',)
    autocomplete_fields = ('variacion',)

    def subtotal_display(self, obj):
        if obj is None or obj.pk is None:
            return "-"
        return f"${float(obj.subtotal):,.0f}"
    subtotal_display.short_description = 'Subtotal (sin IVA)'

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)


class CompraAdminForm(forms.ModelForm):
    recibir_compra = forms.BooleanField(
        required=False, label="Recibir la mercancía al guardar",
        help_text="Suma las unidades al stock y recalcula el costo promedio. Después ya no se edita.",
    )
    pagada_al_recibir = forms.BooleanField(
        required=False, initial=True, label="Pagada al recibir",
        help_text="Desmárcala si se paga después: la compra queda como cuenta por pagar.",
    )
    registrar_pago = forms.BooleanField(required=False, label="Registrar el pago de esta compra")
    fecha_del_pago = forms.DateField(
        required=False, label="Fecha del pago", help_text="Vacía = hoy. No puede ser futura.",
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
    medio_del_pago = forms.ChoiceField(
        required=False, label="Medio de pago", choices=[('', '---------')] + list(MEDIOS_PAGO_EGRESO),
    )
    anular_compra = forms.BooleanField(required=False, label="Anular esta compra")
    motivo_de_anulacion = forms.CharField(
        required=False, label="Motivo de la anulación", widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Compra
        fields = '__all__'

    def clean(self):
        datos = super().clean()
        if datos.get('recibir_compra') and datos.get('anular_compra'):
            raise ValidationError("Elige recibir o anular, no las dos.")
        paga = (datos.get('recibir_compra') and datos.get('pagada_al_recibir')) or datos.get('registrar_pago')
        if paga and not datos.get('medio_del_pago'):
            self.add_error('medio_del_pago', "Indica con qué medio se pagó.")
        if datos.get('anular_compra'):
            if self.instance.pk is None:
                self.add_error('anular_compra', "Una compra nueva no se anula; simplemente no la guardes.")
            if not (datos.get('motivo_de_anulacion') or '').strip():
                self.add_error('motivo_de_anulacion', "Indica el motivo de la anulación.")
        return datos


@admin.register(Compra)
class CompraAdmin(SoloAdministradoresMixin, AccionesSegurasMixin, admin.ModelAdmin):
    form = CompraAdminForm
    inlines = [DetalleCompraInline]
    list_display = ('numero', 'proveedor', 'numero_factura', 'fecha_compra', 'estado_display', 'total_display',
                    'pago_display')
    list_filter = ('estado', 'proveedor', 'fecha_compra', 'medio_pago')
    search_fields = ('proveedor__nombre', 'numero_factura')
    list_select_related = ('proveedor',)
    actions = ['recibir_compras']
    readonly_fields = (
        'estado_display', 'total_display', 'creada_por', 'fecha_recepcion', 'recibida_por',
        'fecha_pago', 'medio_pago', 'pagada_por', 'pago_display',
        'motivo_anulacion', 'fecha_anulacion', 'anulada_por', 'fecha_creacion', 'fecha_actualizacion',
    )

    COLORES_ESTADO = {'BORRADOR': '#607D8B', 'RECIBIDA': '#4CAF50', 'ANULADA': '#F44336'}

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('🧾 Compra', {'fields': ('proveedor', 'numero_factura', 'fecha_compra', 'fecha_limite_pago',
                                     'estado_display', 'total_display')}),
            ('📝 Notas', {'fields': ('notas',), 'classes': ('collapse',)}),
        ]
        if obj is None or obj.es_editable:
            fieldsets.append(('📦 Recibir', {
                'fields': ('recibir_compra', 'pagada_al_recibir', 'fecha_del_pago', 'medio_del_pago'),
                'description': "Los costos se escriben SIN IVA.",
            }))
        if obj is not None and obj.estado == Compra.Estado.RECIBIDA:
            fieldsets.append(('📦 Recepción', {'fields': ('fecha_recepcion', 'recibida_por')}))
            if obj.por_pagar:
                fieldsets.append(('💸 Registrar pago', {
                    'fields': ('pago_display', 'registrar_pago', 'fecha_del_pago', 'medio_del_pago'),
                }))
            else:
                fieldsets.append(('💸 Pago', {'fields': ('fecha_pago', 'medio_pago', 'pagada_por')}))
        if obj is not None and obj.estado != Compra.Estado.ANULADA:
            fieldsets.append(('❌ Anular', {
                'fields': ('anular_compra', 'motivo_de_anulacion'),
                'classes': ('collapse',),
                'description': "Si ya se recibió, las unidades salen del inventario "
                               "(solo si siguen disponibles) y se revierte el costo promedio.",
            }))
        if obj is not None and obj.estado == Compra.Estado.ANULADA:
            fieldsets.append(('❌ Anulación', {'fields': ('motivo_anulacion', 'fecha_anulacion', 'anulada_por')}))
        if obj is not None:
            fieldsets.append(('📝 Auditoría', {
                'fields': ('creada_por', 'fecha_creacion', 'fecha_actualizacion'), 'classes': ('collapse',),
            }))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None and not obj.es_editable:
            campos += ['proveedor', 'numero_factura', 'fecha_compra']
        return campos

    def has_delete_permission(self, request, obj=None):
        if obj is not None and not obj.es_editable:
            return False  # Las compras recibidas se anulan
        return super().has_delete_permission(request, obj)

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'Compra'

    def estado_display(self, obj):
        if obj is None or obj.pk is None:
            return "Nueva (borrador)"
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            self.COLORES_ESTADO.get(obj.estado, '#999'), obj.get_estado_display(),
        )
    estado_display.short_description = 'Estado'

    def total_display(self, obj):
        return f"${float(obj.total):,.0f}" if obj and obj.pk else "-"
    total_display.short_description = 'Total (sin IVA)'

    def pago_display(self, obj):
        if obj is None or obj.pk is None or obj.estado != Compra.Estado.RECIBIDA:
            return "-"
        if obj.fecha_pago:
            return f"Pagada el {obj.fecha_pago:%d/%m/%Y}"
        return format_html('<span style="color: #F44336; font-weight: bold;">Por pagar</span>')
    pago_display.short_description = 'Pago'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.creada_por = request.user
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        compra = form.instance
        datos = form.cleaned_data
        pago = {'fecha_pago': datos.get('fecha_del_pago'), 'medio_pago': datos.get('medio_del_pago') or ''}
        if datos.get('recibir_compra'):
            self._ejecutar(request, partial(compra.recibir, pagar=bool(datos.get('pagada_al_recibir')), **pago),
                           request.user)
        elif datos.get('registrar_pago'):
            self._ejecutar(request, partial(compra.pagar, **pago), request.user)
        elif form.cleaned_data.get('anular_compra'):
            self._ejecutar(request, compra.anular, form.cleaned_data['motivo_de_anulacion'], request.user)

    @admin.action(description="📦 Recibir compras seleccionadas")
    def recibir_compras(self, request, queryset):
        hechas = sum(
            self._ejecutar(request, c.recibir, request.user)
            for c in queryset.filter(estado=Compra.Estado.BORRADOR)
        )
        self.message_user(request, f"{hechas} compras recibidas.")
