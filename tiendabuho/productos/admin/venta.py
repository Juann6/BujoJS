"""Ventas con sus productos y pagos."""
from collections import defaultdict

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils.html import format_html

from ..models import DetalleVenta, Pago, Variacion, Venta, unidades_apartadas
from ..models.inventario import mensaje_sin_unidades
from ..models.ventas import mensaje_producto_inactivo
from .base import es_administrador, AccionesSegurasMixin


class DetalleVentaInlineFormSet(BaseInlineFormSet):
    """
    Valida las unidades de TODAS las filas a la vez (sumando por variación),
    para que la falta de unidades se muestre como error y no como un error 500.
    Disponibles = stock - unidades apartadas por otros pedidos en línea.
    """

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        venta = self.instance
        if venta.pk and not venta.es_editable:
            return  # Venta pagada o cerrada: el inline es de solo lectura
        if venta.pk and venta.canal == Venta.Canal.ONLINE and not venta.reserva_activa:
            if any(f.has_changed() for f in self.forms):
                raise ValidationError("La reserva de este pedido venció: ya no se pueden cambiar sus productos.")
            return

        # Un producto inactivo nunca se vende (sí se puede bajar la cantidad o quitar la línea)
        for form in self.forms:
            if not getattr(form, 'cleaned_data', None):
                continue
            if self.can_delete and self._should_delete_form(form):
                continue
            variacion = form.cleaned_data.get('variacion')
            if variacion is None or variacion.producto.activo:
                continue
            original = form.instance
            agrega = (not original.pk or 'variacion' in form.changed_data
                      or (form.cleaned_data.get('cantidad') or 0) > (form.initial.get('cantidad') or 0))
            if agrega:
                form.add_error('variacion', mensaje_producto_inactivo(variacion))
        if any(self.errors):
            return

        # Bajar la cantidad no puede dejar el descuento manual por encima del precio de la línea
        for form in self.forms:
            detalle = form.instance
            if not getattr(form, 'cleaned_data', None) or not detalle.pk or not detalle.descuento_manual:
                continue
            if self.can_delete and self._should_delete_form(form):
                continue
            cantidad = form.cleaned_data.get('cantidad') or 0
            if detalle.precio_final * cantidad < detalle.descuento_manual:
                form.add_error('cantidad', (
                    f"Esta línea tiene un descuento manual de ${float(detalle.descuento_manual):,.0f}: "
                    "quítalo o redúcelo antes de bajar la cantidad."
                ))
        if any(self.errors):
            return

        pedidas = defaultdict(int)
        for form in self.forms:
            if not getattr(form, 'cleaned_data', None):
                continue  # Fila extra vacía
            if self.can_delete and self._should_delete_form(form):
                continue
            variacion = form.cleaned_data.get('variacion')
            if variacion:
                pedidas[variacion.pk] += form.cleaned_data.get('cantidad') or 0
        if not pedidas:
            return

        variaciones = Variacion.objects.select_related('producto', 'color', 'talla').in_bulk(pedidas.keys())
        apartadas = unidades_apartadas(pedidas.keys(), excluir_venta_id=venta.pk)
        errores = []
        for vid, cantidad in pedidas.items():
            disponibles = variaciones[vid].stock - apartadas.get(vid, 0)
            if cantidad > disponibles:
                errores.append(mensaje_sin_unidades(variaciones[vid], disponibles, cantidad))
        if errores:
            raise ValidationError(errores)


class DetalleVentaInline(admin.TabularInline):
    model = DetalleVenta
    formset = DetalleVentaInlineFormSet
    extra = 1
    # El descuento manual se da desde la caja (API), que aplica el límite del vendedor;
    # aquí solo se muestra.
    readonly_fields = ('precio_sin_iva', 'iva_monto', 'precio_final', 'descuento_manual_display',
                       'sin_iva_con_descuento', 'total_linea_display', 'costo_unitario')

    def get_fields(self, request, obj=None):
        campos = ['variacion', 'cantidad', 'precio_sin_iva', 'iva_monto', 'precio_final',
                  'descuento_manual_display', 'sin_iva_con_descuento', 'total_linea_display']
        if es_administrador(request):
            campos.append('costo_unitario')  # Los vendedores no ven costos
        return campos

    @admin.display(description="Descuento manual")
    def descuento_manual_display(self, obj):
        if not obj or not obj.pk or not obj.descuento_manual:
            return "—"
        quien = obj.descuento_manual_por.username if obj.descuento_manual_por else "?"
        return f"${float(obj.descuento_manual):,.0f} ({obj.descuento_manual_motivo}; {quien})"

    @admin.display(description="Prenda sin IVA (con descuento)")
    def sin_iva_con_descuento(self, obj):
        if not obj or not obj.pk:
            return "—"
        return f"${float(obj.precio_sin_iva_pagado_por_unidad()):,.2f}"

    @admin.display(description="Total línea")
    def total_linea_display(self, obj):
        if not obj or not obj.pk:
            return "—"
        return f"${float(obj.total_linea):,.0f}"

    def _editable(self, obj):
        return obj is None or obj.es_editable

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            'variacion__producto', 'variacion__color', 'variacion__talla'
        )


class PagoInlineForm(forms.ModelForm):
    confirmar_ahora = forms.BooleanField(
        required=False, label="Confirmar",
        help_text="Marca para confirmar el pago al guardar",
    )

    class Meta:
        model = Pago
        fields = ('metodo', 'monto', 'saldo_a_favor', 'referencia')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            # Un pago guardado no se edita; solo se puede confirmar si está pendiente
            for nombre in ('metodo', 'monto', 'saldo_a_favor', 'referencia'):
                self.fields[nombre].disabled = True
            if self.instance.estado != Pago.Estado.PENDIENTE:
                self.fields['confirmar_ahora'].disabled = True
        else:
            self.fields['confirmar_ahora'].initial = True
            # El crédito por cambio solo lo crea el sistema
            self.fields['metodo'].choices = [
                c for c in self.fields['metodo'].choices if c[0] != Pago.Metodo.CAMBIO
            ]


class PagoInline(admin.TabularInline):
    model = Pago
    form = PagoInlineForm
    extra = 1
    can_delete = False
    fields = ('metodo', 'monto', 'saldo_a_favor', 'referencia', 'estado', 'confirmar_ahora')
    readonly_fields = ('estado',)
    autocomplete_fields = ('saldo_a_favor',)

    def has_add_permission(self, request, obj=None):
        acepta = obj is None or obj.estado in Venta.ESTADOS_QUE_ACEPTAN_PAGOS
        return acepta and super().has_add_permission(request, obj)


class VentaAdminForm(forms.ModelForm):
    cancelar_venta = forms.BooleanField(required=False, label="Cancelar esta venta")
    motivo_de_cancelacion = forms.CharField(
        required=False, label="Motivo de la cancelación",
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Venta
        fields = '__all__'

    def clean(self):
        datos = super().clean()
        if datos.get('cancelar_venta'):
            if not (datos.get('motivo_de_cancelacion') or '').strip():
                self.add_error('motivo_de_cancelacion', "Indica el motivo de la cancelación.")
            if self.instance.pk is None:
                self.add_error('cancelar_venta', "Una venta nueva no se puede cancelar.")
            elif self.instance.estado not in Venta.ESTADOS_CANCELABLES:
                self.add_error(
                    'cancelar_venta',
                    f"No se puede cancelar una venta {self.instance.get_estado_display().lower()}.",
                )
        return datos


@admin.register(Venta)
class VentaAdmin(AccionesSegurasMixin, admin.ModelAdmin):
    form = VentaAdminForm
    inlines = [DetalleVentaInline, PagoInline]

    list_display = (
        'numero_venta', 'canal', 'origen', 'nombre_cliente', 'vendedor', 'fecha_venta_display',
        'estado_display', 'total_venta_display', 'saldo_display',
    )
    list_filter = ('canal', 'origen', 'estado', 'tipo_envio', 'fecha_venta')
    search_fields = ('nombre_cliente', 'email_cliente', 'telefono_cliente', 'vendedor__username')
    list_select_related = ('vendedor',)
    list_per_page = 30
    actions = ['confirmar_pagos_pendientes', 'marcar_enviadas', 'marcar_entregadas', 'marcar_reservas_vencidas']

    readonly_fields = (
        'estado_display', 'subtotal_display', 'total_iva_display', 'costo_envio_display',
        'total_venta_display', 'saldo_display', 'reserva_vence_en', 'fecha_pago', 'costo_envio_confirmado',
        'motivo_cancelacion', 'fecha_cancelacion', 'cancelada_por',
        'fecha_creacion', 'fecha_actualizacion',
    )

    def get_fieldsets(self, request, obj=None):
        fieldsets = [
            ('📋 Venta', {'fields': ('canal', 'origen', 'estado_display', 'vendedor', 'fecha_venta')}),
            ('👤 Cliente', {'fields': ('cliente', 'nombre_cliente', 'email_cliente', 'telefono_cliente')}),
            ('🚚 Entrega', {'fields': ('tipo_envio', 'direccion_envio', 'ciudad_envio',
                                      'costo_envio_confirmado')}),
            ('💰 Totales (los calcula el sistema)', {'fields': (
                'subtotal_display', 'total_iva_display', 'costo_envio_display',
                'total_venta_display', 'saldo_display', 'reserva_vence_en', 'fecha_pago', 'costo_envio_confirmado',
            )}),
            ('📝 Notas', {'fields': ('notas',), 'classes': ('collapse',)}),
        ]
        if obj is not None:
            if obj.esta_cancelada:
                fieldsets.append(('❌ Cancelación', {
                    'fields': ('motivo_cancelacion', 'fecha_cancelacion', 'cancelada_por'),
                }))
            elif obj.estado in Venta.ESTADOS_CANCELABLES:
                fieldsets.append(('❌ Cancelar', {
                    'fields': ('cancelar_venta', 'motivo_de_cancelacion'),
                    'classes': ('collapse',),
                    'description': "Si la venta ya descontó stock, las unidades regresan al inventario.",
                }))
            fieldsets.append(('📝 Auditoría', {
                'fields': ('fecha_creacion', 'fecha_actualizacion'), 'classes': ('collapse',),
            }))
        return fieldsets

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        if obj is not None:
            campos.append('canal')  # El canal no cambia después de crear la venta
            if obj.canal == Venta.Canal.ONLINE or obj.estado != Venta.Estado.ABIERTA:
                campos.append('origen')  # Solo se cambia en ventas de tienda abiertas
        return campos

    def get_changeform_initial_data(self, request):
        datos = super().get_changeform_initial_data(request)
        datos.setdefault('vendedor', request.user.pk)
        return datos

    def has_delete_permission(self, request, obj=None):
        return False  # Las ventas no se borran: se cancelan

    # --- Display ---

    def numero_venta(self, obj):
        return format_html('<strong style="color: #2196F3;">#{}</strong>', obj.pk)
    numero_venta.short_description = 'Venta'

    def fecha_venta_display(self, obj):
        return obj.fecha_venta.strftime('%d/%m/%Y %H:%M')
    fecha_venta_display.short_description = 'Fecha'

    COLORES_ESTADO = {
        'ABIERTA': ('#607D8B', '🛒'),
        'PENDIENTE_PAGO': ('#FF9800', '⏳'),
        'PAGADA': ('#2196F3', '✓'),
        'ENVIADA': ('#9C27B0', '🚚'),
        'ENTREGADA': ('#4CAF50', '✅'),
        'VENCIDA': ('#9E9E9E', '⌛'),
        'REQUIERE_REEMBOLSO': ('#E91E63', '↩️'),
        'CANCELADA': ('#F44336', '❌'),
    }

    def estado_display(self, obj):
        if obj is None or obj.pk is None:
            return "Nueva"
        color, icono = self.COLORES_ESTADO.get(obj.estado, ('#999', '•'))
        return format_html(
            '<span style="color: {}; font-weight: bold;">{} {}</span>',
            color, icono, obj.get_estado_display()
        )
    estado_display.short_description = 'Estado'

    @staticmethod
    def _dinero(valor):
        return f"${float(valor):,.0f}"

    def total_venta_display(self, obj):
        return format_html(
            '<strong style="color: #2196F3; font-size: 1.1em;">{}</strong>', self._dinero(obj.total_venta)
        )
    total_venta_display.short_description = 'Total'

    def subtotal_display(self, obj):
        return self._dinero(obj.subtotal)
    subtotal_display.short_description = 'Subtotal (sin IVA)'

    def total_iva_display(self, obj):
        return self._dinero(obj.total_iva)
    total_iva_display.short_description = 'Total IVA'

    def costo_envio_display(self, obj):
        return self._dinero(obj.costo_envio)
    costo_envio_display.short_description = 'Envío (sin IVA)'

    def saldo_display(self, obj):
        if obj is None or obj.pk is None or obj.estado not in Venta.ESTADOS_QUE_ACEPTAN_PAGOS:
            return "-"
        return self._dinero(obj.saldo_pendiente)
    saldo_display.short_description = 'Saldo por pagar'

    # --- Guardar ---

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        venta = form.instance
        venta.actualizar_totales()

        # Pagos marcados para confirmar (después de guardar productos y totales)
        for formset in formsets:
            if formset.model is not Pago:
                continue
            for f in formset.forms:
                if f.instance.pk and getattr(f, 'cleaned_data', {}).get('confirmar_ahora'):
                    if f.instance.estado == Pago.Estado.PENDIENTE:
                        self._ejecutar(request, f.instance.confirmar, request.user)

        if form.cleaned_data.get('cancelar_venta'):
            self._ejecutar(
                request, venta.cancelar, form.cleaned_data['motivo_de_cancelacion'], request.user
            )

    # --- Acciones ---

    @admin.action(description="✓ Confirmar pagos pendientes")
    def confirmar_pagos_pendientes(self, request, queryset):
        confirmados = 0
        for pago in Pago.objects.filter(venta__in=queryset, estado=Pago.Estado.PENDIENTE):
            if self._ejecutar(request, pago.confirmar, request.user):
                confirmados += 1
        self.message_user(request, f"{confirmados} pagos confirmados.")

    @admin.action(description="🚚 Marcar como enviadas")
    def marcar_enviadas(self, request, queryset):
        hechas = sum(self._ejecutar(request, v.marcar_enviada, request.user) for v in queryset)
        self.message_user(request, f"{hechas} ventas marcadas como enviadas.")

    @admin.action(description="✅ Marcar como entregadas")
    def marcar_entregadas(self, request, queryset):
        hechas = sum(self._ejecutar(request, v.marcar_entregada, request.user) for v in queryset)
        self.message_user(request, f"{hechas} ventas marcadas como entregadas.")

    @admin.action(description="⌛ Marcar pedidos con reserva vencida (todos)")
    def marcar_reservas_vencidas(self, request, queryset):
        cantidad = Venta.marcar_reservas_vencidas()
        self.message_user(request, f"{cantidad} pedidos pasaron a vencidos.")
