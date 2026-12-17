from django.db import models
from django.db.models.functions import Lower, Upper

class Color(models.Model):
    nombre = models.CharField(
        max_length=50,
        help_text="Nombre del color (ej: Rojo, Azul Marino, Verde Lima)"
    )
    codigo_hex = models.CharField(
        max_length=7,
        default='#FF0000',
        help_text="Código HEX en formato #RRGGBB. Haz clic en el cuadro para seleccionar color visualmente."
    )
    
    class Meta:
        verbose_name = "Color"
        verbose_name_plural = "Colores"
        ordering = ['nombre']
        constraints = [
            # Sin distinguir mayúsculas: 'Rojo' = 'rojo' y '#ff0000' = '#FF0000'
            models.UniqueConstraint(
                Lower('nombre'), name='color_nombre_unico',
                violation_error_message="Ya existe un color con ese nombre.",
            ),
            models.UniqueConstraint(
                Upper('codigo_hex'), name='color_hex_unico',
                violation_error_message="Ya existe un color con ese código HEX.",
            ),
        ]

    def _normalizar(self):
        self.nombre = (self.nombre or '').strip()
        self.codigo_hex = (self.codigo_hex or '').strip().upper()

    def clean(self):
        # Se normaliza antes de validar las restricciones de unicidad
        self._normalizar()
        super().clean()

    def save(self, *args, **kwargs):
        self._normalizar()
        super().save(*args, **kwargs)
        
    def __str__(self):
        return f"{self.nombre} ({self.codigo_hex})"
    
    @property
    def muestra_html(self):
        """Retorna HTML para mostrar el color visualmente"""
        return f'''
        <div style="
            display: inline-block;
            width: 25px;
            height: 25px;
            background-color: {self.codigo_hex};
            border: 2px solid #333;
            border-radius: 4px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.2);
            margin-right: 8px;
        "></div>
        '''
    
    @property
    def es_color_valido(self):
        """Verifica si el código HEX es válido"""
        import re
        pattern = r'^#[0-9A-Fa-f]{6}$'
        return bool(re.match(pattern, self.codigo_hex)) if self.codigo_hex else False

# Lista de colores comunes para facilitar la creación
COLORES_PREDEFINIDOS = [
    # Rojo
    ('#FF0000', 'Rojo'),
    ('#8B0000', 'Rojo Oscuro'),
    ('#DC143C', 'Carmesí'),
    ('#FF4500', 'Naranja Rojo'),
    ('#FF6347', 'Tomate'),
    
    # Verde
    ('#00FF00', 'Verde'),
    ('#008000', 'Verde Oscuro'),
    ('#32CD32', 'Verde Lima'),
    ('#90EE90', 'Verde Claro'),
    ('#006400', 'Verde Bosque'),
    
    # Azul
    ('#0000FF', 'Azul'),
    ('#000080', 'Azul Marino'),
    ('#1E90FF', 'Azul Dodger'),
    ('#4169E1', 'Azul Real'),
    ('#87CEEB', 'Azul Cielo'),
    
    # Amarillo/Naranja
    ('#FFFF00', 'Amarillo'),
    ('#FFD700', 'Oro'),
    ('#FFA500', 'Naranja'),
    ('#FF8C00', 'Naranja Oscuro'),
    ('#DAA520', 'Dorado'),
    
    # Púrpura/Rosa
    ('#800080', 'Púrpura'),
    ('#8A2BE2', 'Azul Violeta'),
    ('#9370DB', 'Púrpura Medio'),
    ('#FF00FF', 'Magenta'),
    ('#FFC0CB', 'Rosa'),
    
    # Café/Marrón
    ('#A52A2A', 'Marrón'),
    ('#8B4513', 'Marrón Silla'),
    ('#D2691E', 'Chocolate'),
    ('#CD853F', 'Marrón Peru'),
    ('#F4A460', 'Marrón Arena'),
    
    # Gris/Neutros
    ('#000000', 'Negro'),
    ('#FFFFFF', 'Blanco'),
    ('#808080', 'Gris'),
    ('#A9A9A9', 'Gris Oscuro'),
    ('#C0C0C0', 'Plata'),
    
    # Otros
    ('#00FFFF', 'Cian'),
    ('#40E0D0', 'Turquesa'),
    ('#00CED1', 'Turquesa Oscuro'),
    ('#008B8B', 'Cian Oscuro'),
    ('#2E8B57', 'Verde Mar'),
]

def crear_colores_predeterminados():
    """
    Crea los colores predeterminados que falten. Omite los que ya existan
    con el mismo nombre o el mismo código HEX (sin distinguir mayúsculas).
    """
    creados = 0
    for hex_code, nombre in COLORES_PREDEFINIDOS:
        existe = Color.objects.filter(
            models.Q(nombre__iexact=nombre) | models.Q(codigo_hex__iexact=hex_code)
        ).exists()
        if not existe:
            Color.objects.create(nombre=nombre, codigo_hex=hex_code)
            creados += 1
    return f"Creados {creados} colores predeterminados ({len(COLORES_PREDEFINIDOS) - creados} ya existían)"