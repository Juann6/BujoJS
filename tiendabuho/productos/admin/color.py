"""Colores (con selector de color)."""
from django import forms
from django.contrib import admin
from django.utils.html import format_html

from ..models import Color


class ColorForm(forms.ModelForm):
    """Formulario con selector de color HTML5 nativo"""
    class Meta:
        model = Color
        fields = '__all__'
        widgets = {
            'codigo_hex': forms.TextInput(attrs={
                'type': 'color',
                'style': '''
                    width: 60px; 
                    height: 40px; 
                    padding: 2px;
                    border-radius: 6px;
                    border: 2px solid #ddd;
                    cursor: pointer;
                    transition: all 0.3s;
                ''',
                'onmouseover': "this.style.border='2px solid #666'",
                'onmouseout': "this.style.border='2px solid #ddd'",
                'title': 'Haz clic para seleccionar un color de la paleta'
            }),
            'nombre': forms.TextInput(attrs={
                'placeholder': 'Ej: Rojo Fuego, Azul Marino...',
                'style': 'width: 200px;'
            })
        }


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    form = ColorForm
    list_display = ('muestra_color_lista', 'nombre', 'codigo_hex', 'acciones_rapidas')
    list_display_links = ('muestra_color_lista', 'nombre')
    search_fields = ('nombre', 'codigo_hex')
    list_per_page = 20
    
    fieldsets = (
        ('Información del Color', {
            'fields': ('nombre', 'codigo_hex'),
            'description': '''
                <div style="
                    background: #f8f9fa;
                    padding: 10px;
                    border-radius: 5px;
                    margin-bottom: 15px;
                    border-left: 4px solid #007bff;
                ">
                <strong>💡 Consejo:</strong> Haz clic en el cuadro de color para abrir el selector visual.
                También puedes escribir manualmente el código HEX (ej: #FF0000 para rojo).
                </div>
            '''
        }),
    )
    
    def muestra_color_lista(self, obj):
        if obj.codigo_hex:
            return format_html(
                '<div style="display: flex; align-items: center; justify-content: center; height: 40px;">'
                '<div style="'
                'width: 35px; '
                'height: 35px; '
                'background-color: {}; '
                'border: 2px solid {}; '
                'border-radius: 6px; '
                'box-shadow: 0 3px 6px rgba(0,0,0,0.16); '
                'cursor: pointer; '
                '" title="{} - {}"></div>'
                '</div>',
                obj.codigo_hex,
                '#333' if obj.codigo_hex.upper() != '#FFFFFF' else '#ccc',
                obj.nombre,
                obj.codigo_hex
            )
        return "❌ Sin color"
    muestra_color_lista.short_description = 'Color Visual'
    
    def acciones_rapidas(self, obj):
        return format_html(
            '<div style="display: flex; gap: 5px;">'
            '<a href="{}" class="button" title="Usar en variación" style="padding: 3px 8px; background: #28a745; color: white; border-radius: 3px; text-decoration: none;">➕</a>'
            '</div>',
            f'/admin/productos/variacion/add/?color={obj.id}',
        )
    acciones_rapidas.short_description = 'Acciones'
    
    actions = ['crear_colores_comunes']
    
    @admin.action(description="✨ Crear colores comunes predeterminados")
    def crear_colores_comunes(self, request, queryset):
        from ..models import crear_colores_predeterminados
        resultado = crear_colores_predeterminados()
        self.message_user(request, resultado)
