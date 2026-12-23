"""Productos con sus imágenes."""
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from ..models import ImagenProducto, Producto


class ImagenProductoInlineFormSet(BaseInlineFormSet):
    """
    Permite cambiar la imagen principal en un solo guardado (desmarcar la
    anterior y marcar la nueva), pero nunca dejar dos principales.
    """

    def _forms_que_quedan(self):
        for form in self.forms:
            if not getattr(form, 'cleaned_data', None):
                continue  # Fila extra vacía
            if self.can_delete and self._should_delete_form(form):
                continue
            yield form

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        principales = [f for f in self._forms_que_quedan() if f.cleaned_data.get('principal')]
        if len(principales) > 1:
            raise ValidationError("Solo puede haber una imagen principal por producto.")

    def save(self, commit=True):
        if commit:
            # Desmarcar primero las que dejan de ser principales (o se van a
            # borrar), para que la restricción de la base no falle si la nueva
            # principal se guarda antes que ellas.
            dejan_de_serlo = [
                f.instance.pk for f in self.forms
                if f.instance.pk and getattr(f, 'cleaned_data', None)
                and f.initial.get('principal')
                and (not f.cleaned_data.get('principal')
                     or (self.can_delete and self._should_delete_form(f)))
            ]
            if dejan_de_serlo:
                ImagenProducto.objects.filter(pk__in=dejan_de_serlo).update(principal=False)
        return super().save(commit=commit)


class ImagenProductoInline(admin.TabularInline):
    model = ImagenProducto
    formset = ImagenProductoInlineFormSet
    extra = 1
    fields = ('imagen', 'principal')
    classes = ('collapse',)


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'categoria', 'aplica_iva', 'etiquetas_display', 'variaciones_count', 'activo_display')
    list_filter = ('activo', 'categoria', 'aplica_iva', 'es_destacado')
    search_fields = ('nombre', 'descripcion')
    inlines = [ImagenProductoInline]
    
    readonly_fields = ('fecha_creacion', 'fecha_actualizacion')
    
    fieldsets = (
        ('Información básica', {
            'fields': ('nombre', 'descripcion', 'categoria', 'activo')
        }),
        ('🧾 IVA', {
            'fields': ('aplica_iva',),
            'description': '''
                <div style="background: #e8f4fd; padding: 10px; border-radius: 5px; margin: 10px 0; border-left: 4px solid #2196F3;">
                <strong>Aplica IVA:</strong> marcada, a cada variación se le suma su tarifa de IVA (por defecto 19%,
                se cambia en la variación). Sin marcar, el cliente paga el precio sin IVA.
                Cambiarla recalcula el precio de las variaciones; las ventas ya hechas no cambian.
                </div>
            '''
        }),
        ('⭐ Visibilidad', {
            'fields': ('es_destacado',),
            'description': '''
                <div style="background: #fff3cd; padding: 10px; border-radius: 5px; margin: 10px 0; border-left: 4px solid #ffc107;">
                <strong>💡 Destacado:</strong> Activa esta casilla para que el producto aparezca en la sección de destacados de la tienda.<br>
                <strong>Nuevo / Actualizado:</strong> Estas etiquetas se asignan automáticamente según las fechas.
                </div>
            '''
        }),
        ('📝 Auditoría', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',),
        }),
    )
    
    def save_model(self, request, obj, form, change):
        obj._usuario_cambio = request.user  # Queda en el historial si cambia la casilla de IVA
        super().save_model(request, obj, form, change)

    # --- Display methods ---
    
    def etiquetas_display(self, obj):
        etiquetas = []
        if obj.es_nuevo:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #28a745; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">🆕 Nuevo</span>'
            )
        if obj.es_actualizado:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #2196F3; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">🔄 Actualizado</span>'
            )
        if obj.es_destacado:
            etiquetas.append(
                '<span style="padding: 3px 8px; background: #FF9800; color: white; border-radius: 12px; font-size: 11px; font-weight: bold;">⭐ Destacado</span>'
            )
        if not etiquetas:
            return mark_safe('<span style="color: #999; font-size: 12px;">Sin etiquetas</span>')
        return mark_safe(' '.join(etiquetas))  # etiquetas fijas, sin datos del usuario
    etiquetas_display.short_description = 'Etiquetas'
    
    def variaciones_count(self, obj):
        count = obj.variaciones.count() if hasattr(obj, 'variaciones') else 0
        url = reverse('admin:productos_variacion_changelist') + f'?producto__id={obj.id}'
        if count == 0:
            return format_html(
                '<span style="color: #999;">0</span> '
                '<a href="{}" style="margin-left: 10px; font-size: 12px; padding: 2px 8px; background: #28a745; color: white; text-decoration: none; border-radius: 3px;">'
                '➕ Crear primera variación</a>',
                reverse('admin:productos_variacion_add') + f'?producto={obj.id}'
            )
        return format_html(
            '<a href="{}" style="font-weight: bold;">📦 {} variaciones</a>',
            url, count
        )
    variaciones_count.short_description = 'Variaciones'
    
    def activo_display(self, obj):
        if obj.activo:
            return mark_safe('<span style="color: green;">✓ Activo</span>')
        return mark_safe('<span style="color: red;">✗ Inactivo</span>')
    activo_display.short_description = 'Estado'
    
    # --- Acciones masivas ---
    
    actions = ['activar_productos', 'desactivar_productos', 'destacar_productos', 'quitar_destacado']
    
    @admin.action(description="✅ Activar productos seleccionados")
    def activar_productos(self, request, queryset):
        updated = queryset.update(activo=True)
        self.message_user(request, f"{updated} productos activados.")
    
    @admin.action(description="❌ Desactivar productos seleccionados")
    def desactivar_productos(self, request, queryset):
        updated = queryset.update(activo=False)
        self.message_user(request, f"{updated} productos desactivados.")
    
    @admin.action(description="⭐ Destacar productos seleccionados")
    def destacar_productos(self, request, queryset):
        updated = queryset.update(es_destacado=True)
        self.message_user(request, f"{updated} productos destacados.")
    
    @admin.action(description="➖ Quitar destacado de productos seleccionados")
    def quitar_destacado(self, request, queryset):
        updated = queryset.update(es_destacado=False)
        self.message_user(request, f"{updated} productos ya no son destacados.")
