"""
Código público del pedido y datos de la pasarela en cada pago.

El código se agrega primero vacío, luego cada venta existente recibe uno
distinto y al final se vuelve obligatorio y único. Es reversible: al revertir,
los campos nuevos se eliminan y no hay datos anteriores que restaurar.
"""
from django.db import migrations, models

import productos.models.ventas


def dar_codigos(apps, schema_editor):
    Venta = apps.get_model('productos', 'Venta')
    usados = set(Venta.objects.exclude(codigo__isnull=True).values_list('codigo', flat=True))
    for venta in Venta.objects.filter(codigo__isnull=True).only('pk'):
        codigo = productos.models.ventas.generar_codigo_venta()
        while codigo in usados:
            codigo = productos.models.ventas.generar_codigo_venta()
        usados.add(codigo)
        Venta.objects.filter(pk=venta.pk).update(codigo=codigo)


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0023_envio_por_zona'),
    ]

    operations = [
        migrations.AddField(
            model_name='venta',
            name='codigo',
            field=models.CharField(editable=False, max_length=20, null=True, verbose_name='código'),
        ),
        migrations.RunPython(dar_codigos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='venta',
            name='codigo',
            field=models.CharField(
                default=productos.models.ventas.generar_codigo_venta, editable=False,
                help_text='Código público del pedido: con él y el correo, el cliente consulta su pedido sin cuenta.',
                max_length=20, unique=True, verbose_name='código',
            ),
        ),
        migrations.AddField(
            model_name='pago',
            name='referencia_pasarela',
            field=models.CharField(
                blank=True, editable=False, max_length=100, verbose_name='id en la pasarela',
                help_text='Id de la transacción en la pasarela (llega con el aviso del pago).',
            ),
        ),
        migrations.AddField(
            model_name='pago',
            name='url_pago',
            field=models.URLField(
                blank=True, editable=False, max_length=1000, verbose_name='enlace de pago',
                help_text='Enlace de la pasarela donde el cliente paga.',
            ),
        ),
    ]
