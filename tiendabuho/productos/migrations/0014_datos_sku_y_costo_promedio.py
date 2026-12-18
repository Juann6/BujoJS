"""
Datos para SKU y costo promedio:

- Cada variación existente recibe el SKU automático BUHO-<id con 6 dígitos>.
- Su costo promedio arranca en el precio de compra (no había compras
  registradas con las que calcularlo).
- Los detalles de venta guardados conservan su costo; no se recalculan.
"""
from django.db import migrations


def asignar(apps, schema_editor):
    Variacion = apps.get_model('productos', 'Variacion')
    for v in Variacion.objects.filter(sku__isnull=True).only('pk', 'precio_compra'):
        Variacion.objects.filter(pk=v.pk).update(
            sku=f"BUHO-{v.pk:06d}", costo_promedio=v.precio_compra or 0,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0013_proveedores_compras_sku'),
    ]

    operations = [
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
