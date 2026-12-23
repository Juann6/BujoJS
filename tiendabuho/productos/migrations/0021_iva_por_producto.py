"""
El IVA se decide por producto y el precio vuelve a salir del costo y el % de ganancia.

- Agrega `Producto.aplica_iva`. Cada producto queda activo si alguna de sus
  variaciones cobraba IVA (casilla marcada y tarifa mayor que 0); los productos
  sin variaciones quedan activos. Hoy todas cobran IVA, así que ningún precio cambia.
- Quita `Variacion.precio_lista` y `Variacion.aplica_iva` (migraciones 0018 y 0019).
  El precio de lista era igual al que da el costo y el % de ganancia, así que el
  precio al cliente no cambia.
- El historial de precios guarda el costo fijo y el % de ganancia en lugar del
  precio de lista.

Es reversible: al revertir, cada variación recupera la casilla de su producto y un
precio de lista igual a su precio actual sin IVA (costo total / (1 - margen)).
"""
from decimal import ROUND_HALF_UP, Decimal

import django.core.validators
from django.db import migrations, models

import productos.models.configuracion


def precio_sin_iva(v):
    costo_total = (v.precio_compra or Decimal('0')) + (v.costo_fijo_unitario or Decimal('0'))
    margen = v.porcentaje_ganancia or Decimal('0')
    if margen >= 100:
        return Decimal('0.00')
    return (costo_total / (Decimal('1') - margen / Decimal('100'))).quantize(
        Decimal('0.01'), rounding=ROUND_HALF_UP)


def iva_al_producto(apps, schema_editor):
    Producto = apps.get_model('productos', 'Producto')
    Variacion = apps.get_model('productos', 'Variacion')
    con_iva = set(
        Variacion.objects.filter(aplica_iva=True, iva_porcentaje__gt=0)
        .values_list('producto_id', flat=True)
    )
    con_variaciones = set(Variacion.objects.values_list('producto_id', flat=True))
    sin_iva = con_variaciones - con_iva
    Producto.objects.filter(pk__in=sin_iva).update(aplica_iva=False)


def iva_a_las_variaciones(apps, schema_editor):
    Variacion = apps.get_model('productos', 'Variacion')
    for v in Variacion.objects.select_related('producto'):
        precio = precio_sin_iva(v)
        Variacion.objects.filter(pk=v.pk).update(
            aplica_iva=v.producto.aplica_iva,
            precio_lista=precio if precio > 0 else Decimal('0.01'),
        )


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0020_color_talla_unica'),
    ]

    operations = [
        migrations.AddField(
            model_name='producto',
            name='aplica_iva',
            field=models.BooleanField(
                default=True, verbose_name='aplica IVA',
                help_text='Marcada: a cada variación se le suma su tarifa de IVA. Sin marcar: '
                          'el cliente paga el precio sin IVA y la venta no lleva IVA.',
            ),
        ),
        # Antes de copiar los datos, el precio de lista deja de ser obligatorio
        # (así, al revertir, se puede volver a llenar antes de exigirlo).
        migrations.RemoveConstraint(
            model_name='variacion',
            name='variacion_precio_lista_positivo',
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_lista',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True,
                                      verbose_name='precio de lista'),
        ),
        migrations.RunPython(iva_al_producto, iva_a_las_variaciones),
        migrations.RemoveField(model_name='variacion', name='precio_lista'),
        migrations.RemoveField(model_name='variacion', name='aplica_iva'),
        migrations.RemoveField(model_name='historialprecio', name='precio_lista_anterior'),
        migrations.RemoveField(model_name='historialprecio', name='precio_lista_nuevo'),
        migrations.AddField(
            model_name='historialprecio',
            name='costo_fijo_anterior',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='historialprecio',
            name='costo_fijo_nuevo',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.AddField(
            model_name='historialprecio',
            name='porcentaje_ganancia_anterior',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True),
        ),
        migrations.AddField(
            model_name='historialprecio',
            name='porcentaje_ganancia_nuevo',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True),
        ),
        # Textos de ayuda y nombres de las opciones (sin efecto en los datos)
        migrations.AlterField(
            model_name='historialprecio',
            name='tipo_cambio',
            field=models.CharField(choices=[('compra', 'Cambio de costo (compra o costos fijos)'), ('venta', 'Cambio de precio de venta (ganancia, IVA o descuento)'), ('ambos', 'Cambio de costo y de precio de venta')], max_length=10),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='iva_porcentaje',
            field=models.DecimalField(decimal_places=2, default=productos.models.configuracion.iva_por_defecto, help_text='Tarifa de IVA de esta referencia (ej: 19 para 19%). Solo se cobra si el producto tiene marcada la casilla Aplica IVA.', max_digits=5, validators=[django.core.validators.MinValueValidator(Decimal('0.00'))]),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='porcentaje_ganancia',
            field=models.DecimalField(decimal_places=2, default=productos.models.configuracion.margen_por_defecto, help_text='MARGEN deseado: % del precio sin IVA que será ganancia (ej: 30 para 30% de margen)', max_digits=5, validators=[django.core.validators.MinValueValidator(Decimal('0.00')), django.core.validators.MaxValueValidator(Decimal('99.99'), message='El porcentaje de ganancia (margen) debe ser menor que 100.')]),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_final',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, help_text='Calculado: (precio sin IVA - descuento) + IVA si el producto lo aplica, redondeado', max_digits=12),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_venta_sin_iva',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, help_text='Calculado: costo total / (1 - margen), sin IVA y antes de descuento', max_digits=12),
        ),
    ]
