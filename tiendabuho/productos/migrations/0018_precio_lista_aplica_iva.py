"""
Precio de lista fijado por el administrador y casilla "Aplica IVA".

Las variaciones existentes quedan con la casilla marcada y con un precio de lista
igual a su precio actual sin IVA ni descuento (costo total / (1 - margen)), así
que ningún precio al cliente cambia.

Es reversible: al revertir se quitan los campos nuevos y el precio vuelve a
calcularse con el costo y el % de ganancia, como antes.
"""
from decimal import ROUND_HALF_UP, Decimal

import django.core.validators
from django.db import migrations, models


def precio_actual_sin_iva(v):
    costo_total = (v.precio_compra or Decimal('0')) + (v.costo_fijo_unitario or Decimal('0'))
    margen = v.porcentaje_ganancia or Decimal('0')
    if margen >= 100:
        return Decimal('0.00')
    precio = costo_total / (Decimal('1') - margen / Decimal('100'))
    return precio.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def llenar_precio_lista(apps, schema_editor):
    Variacion = apps.get_model('productos', 'Variacion')
    sin_precio = []
    for v in Variacion.objects.only('id', 'precio_compra', 'costo_fijo_unitario', 'porcentaje_ganancia'):
        precio = precio_actual_sin_iva(v)
        if precio <= 0:
            sin_precio.append(v.pk)
            continue
        Variacion.objects.filter(pk=v.pk).update(precio_lista=precio)
    if sin_precio:
        raise RuntimeError(
            "Estas variaciones tienen precio 0 y el precio de lista debe ser mayor que 0: "
            f"{sin_precio}. Corrige su precio de compra o su % de ganancia y vuelve a migrar."
        )


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0017_caja_por_turno'),
    ]

    operations = [
        migrations.AddField(
            model_name='variacion',
            name='aplica_iva',
            field=models.BooleanField(
                default=True, verbose_name='aplica IVA',
                help_text='Marcada: al precio de lista se le suma el IVA. Sin marcar: el cliente paga '
                          'el precio de lista y la venta no lleva IVA.',
            ),
        ),
        migrations.AddField(
            model_name='variacion',
            name='precio_lista',
            field=models.DecimalField(
                blank=True, null=True, decimal_places=2, max_digits=12, verbose_name='precio de lista',
                validators=[django.core.validators.MinValueValidator(
                    Decimal('0.01'), message='El precio de lista debe ser mayor que 0.')],
                help_text='Precio de venta sin IVA y antes de descuentos. Si lo dejas vacío al crear '
                          'la variación, se calcula con el costo y el % de ganancia.',
            ),
        ),
        migrations.AddField(
            model_name='historialprecio',
            name='precio_lista_anterior',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name='historialprecio',
            name='precio_lista_nuevo',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.RunPython(llenar_precio_lista, migrations.RunPython.noop),
    ]
