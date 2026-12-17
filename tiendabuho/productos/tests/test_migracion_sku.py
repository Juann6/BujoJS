"""Migración de datos 0014: SKU automático y costo promedio inicial de las variaciones existentes."""
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

ANTES = [('productos', '0013_proveedores_compras_sku')]
DESPUES = [('productos', '0015_sku_obligatorio')]


class MigracionSkuTests(TransactionTestCase):
    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(ANTES)
        apps = executor.loader.project_state(ANTES).apps
        Producto = apps.get_model('productos', 'Producto')
        Color = apps.get_model('productos', 'Color')
        Talla = apps.get_model('productos', 'Talla')
        Variacion = apps.get_model('productos', 'Variacion')
        producto, color = Producto.objects.create(nombre='Camiseta'), Color.objects.create(nombre='Rojo')
        self.ids = [
            Variacion.objects.create(
                producto=producto, color=color, talla=Talla.objects.create(nombre=t),
                precio_compra=Decimal(p),
            ).pk
            for t, p in (('M', '70000'), ('L', '65000'))
        ]
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(DESPUES)
        self.apps = executor.loader.project_state(DESPUES).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_sku_y_costo(self):
        Variacion = self.apps.get_model('productos', 'Variacion')
        v1, v2 = (Variacion.objects.get(pk=pk) for pk in self.ids)
        self.assertEqual((v1.sku, v1.costo_promedio), (f"BUHO-{v1.pk:06d}", Decimal('70000.00')))
        self.assertEqual((v2.sku, v2.costo_promedio), (f"BUHO-{v2.pk:06d}", Decimal('65000.00')))
