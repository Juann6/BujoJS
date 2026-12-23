"""
El precio de lista pasa a ser obligatorio y mayor que 0. La migración 0018 ya
lo llenó en todas las variaciones existentes, por eso no necesita un valor por
defecto. Los demás cambios son textos de ayuda.
"""

import django.core.validators
import productos.models.configuracion
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0018_precio_lista_aplica_iva'),
    ]

    operations = [
        migrations.AlterField(
            model_name='variacion',
            name='porcentaje_ganancia',
            field=models.DecimalField(decimal_places=2, default=productos.models.configuracion.margen_por_defecto, help_text='MARGEN deseado: % del precio sin IVA que será ganancia (ej: 30 para 30% de margen). Solo se usa para sugerir el precio de lista.', max_digits=5, validators=[django.core.validators.MinValueValidator(Decimal('0.00')), django.core.validators.MaxValueValidator(Decimal('99.99'), message='El porcentaje de ganancia (margen) debe ser menor que 100.')]),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_final',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, help_text='Calculado: (precio de lista - descuento) + IVA si aplica, redondeado', max_digits=12),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_lista',
            field=models.DecimalField(blank=True, decimal_places=2, help_text='Precio de venta sin IVA y antes de descuentos. Si lo dejas vacío al crear la variación, se calcula con el costo y el % de ganancia.', max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0.01'), message='El precio de lista debe ser mayor que 0.')], verbose_name='precio de lista'),
        ),
        migrations.AlterField(
            model_name='variacion',
            name='precio_venta_sin_iva',
            field=models.DecimalField(decimal_places=2, default=Decimal('0.00'), editable=False, help_text='Calculado: precio de lista (sin IVA, antes de descuento)', max_digits=12),
        ),
        migrations.AddConstraint(
            model_name='variacion',
            constraint=models.CheckConstraint(condition=models.Q(('precio_lista__gt', 0)), name='variacion_precio_lista_positivo', violation_error_message='El precio de lista debe ser mayor que 0.'),
        ),
    ]
