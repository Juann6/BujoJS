"""Caja por turno."""
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html, format_html_join

from ..models import MovimientoCaja, Pago, TurnoCaja
from .base import es_administrador, AccionesSegurasMixin


class MovimientoCajaInline(admin.TabularInline):
    model = MovimientoCaja
    extra = 0
    fields = ('tipo', 'monto', 'motivo', 'usuario', 'fecha')
    readonly_fields = ('usuario', 'fecha')
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return obj is not None and obj.esta_abierto and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return False  # Los movimientos de caja no se modifican


class TurnoCajaForm(forms.ModelForm):
    cerrar_turno = forms.BooleanField(required=False, label="Cerrar el turno al guardar")
    efectivo_contado_cierre = forms.DecimalField(
        required=False, min_value=0, max_digits=12, decimal_places=2, label="Efectivo contado",
        help_text="Cuenta el efectivo de la caja y escribe el total (cierre ciego).",
    )
    nota_de_cierre = forms.CharField(
        required=False, label="Nota", widget=forms.Textarea(attrs={'rows': 2}),
        help_text="Obligatoria si lo contado no coincide con lo esperado.",
    )
    usuario_actual = None  # Lo asigna el admin

    class Meta:
        model = TurnoCaja
        fields = ('efectivo_inicial',)

    def clean(self):
        datos = super().clean()
        if self.instance.pk is None and TurnoCaja.abierto_de(self.usuario_actual):
            raise ValidationError("Ya tienes un turno de caja abierto: ciérralo antes de abrir otro.")
        if datos.get('cerrar_turno') and datos.get('efectivo_contado_cierre') is None:
            self.add_error('efectivo_contado_cierre', "Escribe el efectivo contado.")
        return datos


@admin.register(TurnoCaja)
class TurnoCajaAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = TurnoCajaForm
    list_display = ('numero', 'usuario', 'estado', 'fecha_apertura', 'fecha_cierre',
                    'efectivo_inicial', 'efectivo_contado', 'efectivo_esperado', 'diferencia_display')
    list_filter = ('estado', 'usuario')
    list_select_related = ('usuario',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs if es_administrador(request) else qs.filter(usuario=request.user)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        return type('TurnoCajaFormConUsuario', (form,), {'usuario_actual': request.user})

    def get_inlines(self, request, obj):
        return [MovimientoCajaInline] if obj is not None else []

    def _ve_esperado(self, request, obj):
        # Cierre ciego: mientras el turno está abierto, solo el administrador ve el esperado
        return obj is not None and (not obj.esta_abierto or es_administrador(request))

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return [('Abrir turno', {
                'fields': ('efectivo_inicial',),
                'description': "Cuenta la base de efectivo con la que empiezas.",
            })]
        fieldsets = [('Turno', {'fields': ('usuario', 'estado', 'fecha_apertura', 'efectivo_inicial')})]
        if self._ve_esperado(request, obj):
            fieldsets.append(('Resumen', {'fields': ('resumen_html',)}))
        if obj.esta_abierto:
            fieldsets.append(('Cerrar turno', {
                'fields': ('cerrar_turno', 'efectivo_contado_cierre', 'nota_de_cierre'),
            }))
        else:
            fieldsets.append(('Cierre', {'fields': (
                'fecha_cierre', 'cerrado_por', 'efectivo_contado', 'efectivo_esperado',
                'diferencia_display', 'nota_cierre',
            )}))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return ('usuario', 'estado', 'fecha_apertura', 'efectivo_inicial', 'resumen_html',
                'fecha_cierre', 'cerrado_por', 'efectivo_contado', 'efectivo_esperado',
                'diferencia_display', 'nota_cierre')

    def has_change_permission(self, request, obj=None):
        if obj is not None and not obj.esta_abierto:
            return False  # Cerrado: solo lectura
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def numero(self, obj):
        return f"#{obj.pk}"
    numero.short_description = 'Turno'

    def diferencia_display(self, obj):
        if obj.diferencia is None:
            return "-"
        if obj.diferencia == 0:
            return "Sin diferencia"
        color, texto = ('#4CAF50', 'Sobrante') if obj.diferencia > 0 else ('#F44336', 'Faltante')
        return format_html('<strong style="color: {};">{} ${}</strong>', color, texto,
                           f"{abs(float(obj.diferencia)):,.0f}")
    diferencia_display.short_description = 'Diferencia'

    def resumen_html(self, obj):
        r = obj.resumen()
        metodos = dict(Pago.Metodo.choices)
        filas = [("Efectivo inicial", r['efectivo_inicial'])]
        filas += [(f"Cobros · {metodos.get(m, m)}", v) for m, v in sorted(r['cobros_por_metodo'].items())]
        filas += [(f"Reembolsos · {metodos.get(m, m)}", -v) for m, v in sorted(r['reembolsos_por_metodo'].items())]
        filas += [("Ingresos de efectivo", r['ingresos']), ("Retiros de efectivo", -r['retiros'])]
        cuerpo = format_html_join(
            '', '<tr><td style="padding: 2px 12px 2px 0;">{}</td><td style="text-align: right;">{}</td></tr>',
            ((texto, f"${float(valor):,.0f}") for texto, valor in filas),
        )
        return format_html(
            '<table>{}<tr><th style="padding-top: 6px; text-align: left;">Efectivo esperado</th>'
            '<th style="text-align: right;">{}</th></tr></table>',
            cuerpo, f"${float(r['efectivo_esperado']):,.0f}",
        )
    resumen_html.short_description = 'Resumen del turno'

    def save_model(self, request, obj, form, change):
        if not change:
            obj.usuario = request.user
        super().save_model(request, obj, form, change)

    def save_formset(self, request, form, formset, change):
        if formset.model is not MovimientoCaja:
            return super().save_formset(request, form, formset, change)
        # Pasan por el modelo: motivo, permiso y que el retiro no supere el efectivo en caja
        turno = form.instance
        formset.new_objects, formset.changed_objects, formset.deleted_objects = [], [], []
        for f in formset.forms:
            if f.instance.pk is None and f.has_changed() and f.cleaned_data and not f.cleaned_data.get('DELETE'):
                try:
                    formset.new_objects.append(turno.registrar_movimiento(
                        f.cleaned_data['tipo'], f.cleaned_data['monto'], f.cleaned_data['motivo'], request.user,
                    ))
                except ValidationError as e:
                    self.message_user(request, " ".join(e.messages), level=messages.ERROR)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        if form.cleaned_data.get('cerrar_turno'):
            turno = form.instance
            if self._ejecutar(request, turno.cerrar, form.cleaned_data['efectivo_contado_cierre'],
                              form.cleaned_data.get('nota_de_cierre'), request.user):
                turno.refresh_from_db()
                self.message_user(request, f"Turno cerrado. Esperado ${float(turno.efectivo_esperado):,.0f}, "
                                           f"contado ${float(turno.efectivo_contado):,.0f}.")
