"""
Migración de datos 0011: las ventas antiguas pasan al modelo de dos canales
sin perder información y el stock existente queda como saldo inicial.
"""
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

ANTES = [('productos', '0009_colores_tallas_imagen_unicos')]
DESPUES = [('productos', '0012_quitar_contacto_y_restricciones_venta')]


class MigracionCanalesTests(TransactionTestCase):
    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(ANTES)
        apps = executor.loader.project_state(ANTES).apps

        Usuario = apps.get_model('usuarios', 'Usuario')
        Producto = apps.get_model('productos', 'Producto')
        Color = apps.get_model('productos', 'Color')
        Talla = apps.get_model('productos', 'Talla')
        Variacion = apps.get_model('productos', 'Variacion')
        Venta = apps.get_model('productos', 'Venta')
        DetalleVenta = apps.get_model('productos', 'DetalleVenta')

        vendedor = Usuario.objects.create(username='antiguo')
        self.variacion_id = Variacion.objects.create(
            producto=Producto.objects.create(nombre='Camiseta'),
            color=Color.objects.create(nombre='Rojo'),
            talla=Talla.objects.create(nombre='M'),
            precio_compra=Decimal('50000'), costo_fijo_unitario=Decimal('5000'), stock=7,
        ).pk

        def venta(estado, contacto=''):
            v = Venta.objects.create(
                vendedor=vendedor, nombre_cliente='Ana', estado=estado, contacto_cliente=contacto,
            )
            DetalleVenta.objects.create(venta=v, variacion_id=self.variacion_id, cantidad=1)
            return v.pk

        self.ids = {
            'pendiente': venta('PENDIENTE', 'ana@correo.com'),
            'confirmada': venta('CONFIRMADA', '3001234567'),
            'entregada': venta('ENTREGADA'),
            'cancelada': venta('CANCELADA'),
        }

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(DESPUES)
        self.apps = executor.loader.project_state(DESPUES).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def venta(self, clave):
        return self.apps.get_model('productos', 'Venta').objects.get(pk=self.ids[clave])

    def test_estados_y_canal(self):
        esperados = {
            'pendiente': ('PAGADA', True),
            'confirmada': ('PAGADA', True),
            'entregada': ('ENTREGADA', True),
            'cancelada': ('CANCELADA', False),
        }
        for clave, (estado, descontado) in esperados.items():
            v = self.venta(clave)
            self.assertEqual((v.canal, v.estado, v.stock_descontado), ('TIENDA', estado, descontado), clave)
        self.assertTrue(self.venta('cancelada').motivo_cancelacion)
        self.assertIsNotNone(self.venta('pendiente').fecha_pago)

    def test_contacto_va_a_correo_o_telefono(self):
        self.assertEqual(self.venta('pendiente').email_cliente, 'ana@correo.com')
        self.assertEqual(self.venta('confirmada').telefono_cliente, '3001234567')

    def test_costo_del_detalle_y_saldo_inicial(self):
        DetalleVenta = self.apps.get_model('productos', 'DetalleVenta')
        Movimiento = self.apps.get_model('productos', 'MovimientoInventario')
        self.assertTrue(all(d.costo_unitario == Decimal('55000') for d in DetalleVenta.objects.all()))
        mov = Movimiento.objects.get(variacion_id=self.variacion_id)
        self.assertEqual((mov.tipo, mov.cantidad, mov.stock_nuevo), ('ENTRADA', 7, 7))
