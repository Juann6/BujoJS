"""
Convierte los datos anteriores al modelo de dos canales:

- Todas las ventas existentes eran de tienda (tenían vendedor): canal TIENDA.
- Con la lógica anterior el stock se descontaba al crear la venta, así que:
  PENDIENTE y CONFIRMADA -> PAGADA (stock ya descontado); ENVIADA y ENTREGADA
  conservan su estado; CANCELADA conserva su estado con un motivo genérico.
- contacto_cliente se copia a email_cliente (si tiene @) o a telefono_cliente.
- Cada variación con stock recibe un movimiento de "saldo inicial", para que
  la suma de los movimientos coincida con el stock.
- Los detalles antiguos toman como costo el costo actual de la variación
  (no se guardaba antes).
"""
from django.db import migrations

ESTADOS = {
    'PENDIENTE': ('PAGADA', True),
    'CONFIRMADA': ('PAGADA', True),
    'ENVIADA': ('ENVIADA', True),
    'ENTREGADA': ('ENTREGADA', True),
    'CANCELADA': ('CANCELADA', False),
}


def convertir(apps, schema_editor):
    Venta = apps.get_model('productos', 'Venta')
    DetalleVenta = apps.get_model('productos', 'DetalleVenta')
    Variacion = apps.get_model('productos', 'Variacion')
    MovimientoInventario = apps.get_model('productos', 'MovimientoInventario')

    for venta in Venta.objects.all():
        venta.canal = 'TIENDA'
        estado, descontado = ESTADOS.get(venta.estado, (venta.estado, False))
        venta.estado = estado
        venta.stock_descontado = descontado
        if estado == 'CANCELADA' and not venta.motivo_cancelacion:
            venta.motivo_cancelacion = "Cancelada antes de que se exigiera un motivo."
        if estado in ('PAGADA', 'ENVIADA', 'ENTREGADA') and venta.fecha_pago is None:
            venta.fecha_pago = venta.fecha_venta
        contacto = (venta.contacto_cliente or '').strip()
        if contacto:
            if '@' in contacto:
                venta.email_cliente = venta.email_cliente or contacto[:254]
            else:
                venta.telefono_cliente = venta.telefono_cliente or contacto[:30]
        venta.save()

    for detalle in DetalleVenta.objects.select_related('variacion'):
        v = detalle.variacion
        detalle.costo_unitario = (v.precio_compra or 0) + (v.costo_fijo_unitario or 0)
        detalle.save(update_fields=['costo_unitario'])

    for variacion in Variacion.objects.filter(stock__gt=0):
        if not MovimientoInventario.objects.filter(variacion=variacion).exists():
            MovimientoInventario.objects.create(
                variacion=variacion, tipo='ENTRADA', cantidad=variacion.stock,
                stock_anterior=0, stock_nuevo=variacion.stock,
                motivo="Saldo inicial al activar los movimientos de inventario",
            )


class Migration(migrations.Migration):

    dependencies = [
        ('productos', '0010_canales_pagos_movimientos'),
    ]

    operations = [
        migrations.RunPython(convertir, migrations.RunPython.noop),
    ]
