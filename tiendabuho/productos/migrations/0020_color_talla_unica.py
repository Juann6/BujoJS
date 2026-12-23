"""
Color "Única" y talla "Única", para productos sin opciones (velas, aretes...).

Solo se crean si no existen (sin distinguir mayúsculas). Es reversible: al
revertir se borran, pero solo si ninguna variación los usa.
"""
from django.db import migrations

OPCION_UNICA = "Única"
HEX_COLOR_UNICO = "#9E9E9E"


def crear_unicas(apps, schema_editor):
    Color = apps.get_model('productos', 'Color')
    Talla = apps.get_model('productos', 'Talla')
    if not Color.objects.filter(nombre__iexact=OPCION_UNICA).exists():
        hex_libre = not Color.objects.filter(codigo_hex__iexact=HEX_COLOR_UNICO).exists()
        if not hex_libre:
            raise RuntimeError(
                f"El código {HEX_COLOR_UNICO} ya lo usa otro color. Cámbialo y vuelve a migrar."
            )
        Color.objects.create(nombre=OPCION_UNICA, codigo_hex=HEX_COLOR_UNICO)
    if not Talla.objects.filter(nombre__iexact=OPCION_UNICA).exists():
        Talla.objects.create(nombre=OPCION_UNICA)


def borrar_unicas_sin_uso(apps, schema_editor):
    Color = apps.get_model('productos', 'Color')
    Talla = apps.get_model('productos', 'Talla')
    Variacion = apps.get_model('productos', 'Variacion')
    for color in Color.objects.filter(nombre__iexact=OPCION_UNICA):
        if not Variacion.objects.filter(color=color).exists():
            color.delete()
    for talla in Talla.objects.filter(nombre__iexact=OPCION_UNICA):
        if not Variacion.objects.filter(talla=talla).exists():
            talla.delete()


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0019_precio_lista_obligatorio'),
    ]

    operations = [
        migrations.RunPython(crear_unicas, borrar_unicas_sin_uso),
    ]
