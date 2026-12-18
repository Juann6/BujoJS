import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0014_datos_sku_y_costo_promedio'),
    ]

    operations = [
        migrations.AlterField(
            model_name='variacion',
            name='sku',
            field=models.CharField(blank=True, help_text='Déjalo vacío para generarlo automáticamente (BUHO-000123). Se guarda en mayúsculas.', max_length=40, unique=True, validators=[django.core.validators.RegexValidator('^[A-Za-z0-9][A-Za-z0-9._/-]*$', 'El SKU solo puede tener letras, números, punto, guion, guion bajo y barra.')], verbose_name='SKU'),
        ),
    ]
