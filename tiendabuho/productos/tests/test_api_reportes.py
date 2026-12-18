"""Reportes: ventas, más vendidos, ganancia, inventario y caja (solo administradores)."""
from decimal import Decimal

from productos.models import DetalleVenta, Devolucion, LineaDevolucion, TurnoCaja

from .factories import (
    crear_admin, crear_pedido_online, crear_producto, crear_variacion, crear_vendedor, crear_venta, pagar,
)
from .test_api_catalogo import BaseApi


class ReportesTests(BaseApi):
    """
    Datos: camiseta 119.000 (100.000 sin IVA, costo 70.000) y gorra 59.500
    (50.000 sin IVA, costo 35.000).
    - Tienda: 2 camisetas + 1 gorra = 297.500
    - En línea: 1 camiseta = 119.000
    - Devolución de 1 camiseta de la venta de tienda (vuelve al stock).
    """

    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.camiseta = crear_variacion(crear_producto("Camiseta"), stock=10)
        self.gorra = crear_variacion(crear_producto("Gorra"), precio_compra="35000", stock=3)

        tienda = crear_venta(self.vendedor)
        self.d_camiseta = DetalleVenta.objects.create(venta=tienda, variacion=self.camiseta, cantidad=2)
        DetalleVenta.objects.create(venta=tienda, variacion=self.gorra, cantidad=1)
        self.tienda = pagar(tienda)

        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.camiseta, cantidad=1)
        pagar(pedido)

        dev = Devolucion.objects.create(venta=self.tienda, motivo="x", forma_reembolso='REEMBOLSO',
                                        metodo_reembolso='EFECTIVO')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=self.d_camiseta, cantidad=1)
        dev.confirmar(self.vendedor)
        self.como(crear_admin())

    def test_ventas_por_canal(self):
        resp = self.api.get('/api/v1/reportes/ventas/')
        self.assertEqual(resp.status_code, 200)
        t = resp.data['totales']
        self.assertEqual((t['numero_ventas'], t['total_vendido'], t['devoluciones'], t['neto']),
                         (2, '416500.00', '119000.00', '297500.00'))
        canales = {c['canal']: c for c in resp.data['por_canal']}
        self.assertEqual(canales['TIENDA']['neto'], '178500.00')
        self.assertEqual(canales['ONLINE']['ticket_promedio'], '119000.00')
        self.assertEqual(len(resp.data['por_periodo']), 2)

    def test_mas_vendidos(self):
        resp = self.api.get('/api/v1/reportes/mas-vendidos/', {'agrupar': 'producto'})
        primero = resp.data['resultados'][0]
        self.assertEqual((primero['producto'], primero['unidades_vendidas'], primero['unidades_devueltas'],
                          primero['unidades_netas']), ('Camiseta', 3, 1, 2))
        resp = self.api.get('/api/v1/reportes/mas-vendidos/', {'limite': 1})
        self.assertEqual(len(resp.data['resultados']), 1)
        self.assertEqual(resp.data['resultados'][0]['sku'], self.camiseta.sku)

    def test_ganancia(self):
        resp = self.api.get('/api/v1/reportes/ganancia/')
        t = resp.data['totales']
        # Ingresos: 3×100.000 + 50.000 − 100.000 devuelto = 250.000. Costo: 3×70.000 + 35.000 − 70.000 = 175.000
        self.assertEqual((t['ingresos_sin_iva'], t['costo'], t['ganancia'], t['margen_porcentaje']),
                         ('250000.00', '175000.00', '75000.00', '30.00'))
        por_producto = {r['nombre']: r for r in resp.data['resultados']}
        self.assertEqual(por_producto['Gorra']['ganancia'], '15000.00')
        resp = self.api.get('/api/v1/reportes/ganancia/', {'agrupar': 'mes'})
        self.assertEqual(len(resp.data['resultados']), 1)

    def test_producto_danado_es_perdida(self):
        dev = Devolucion.objects.create(venta=self.tienda, motivo="roto", forma_reembolso='SALDO_A_FAVOR')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=self.d_camiseta, cantidad=1, reingresa_stock=False)
        dev.confirmar(self.vendedor)
        t = self.api.get('/api/v1/reportes/ganancia/').data['totales']
        # Se devuelven 100.000 más de ingresos y el costo (70.000) no se recupera
        self.assertEqual((t['ingresos_sin_iva'], t['costo'], t['ganancia']), ('150000.00', '175000.00', '-25000.00'))

    def test_inventario(self):
        resp = self.api.get('/api/v1/reportes/inventario/', {'umbral': 2})
        # Camiseta: 10 − 3 + 1 = 8 × 70.000; gorra: 3 − 1 = 2 × 35.000
        self.assertEqual(resp.data['totales'], {'unidades': 10, 'valor_inventario': '630000.00'})
        self.assertEqual([p['producto'] for p in resp.data['poco_stock']], ['Gorra'])

    def test_caja(self):
        turno = TurnoCaja.abierto_de(self.vendedor)
        turno.cerrar(Decimal('170000'), 'Faltante', self.vendedor)  # Esperado 297.500 − 119.000 = 178.500
        resp = self.api.get('/api/v1/reportes/caja/')
        self.assertEqual(resp.data['totales']['faltantes'], '-8500.00')
        self.assertEqual(resp.data['turnos'][0]['usuario'], 'caja')

    def test_parametros_invalidos(self):
        self.assertEqual(self.api.get('/api/v1/reportes/ventas/', {'agrupar': 'semana'}).status_code, 400)
        self.assertEqual(self.api.get('/api/v1/reportes/ventas/',
                                      {'desde': '2026-02-01', 'hasta': '2026-01-01'}).status_code, 400)
        resp = self.api.get('/api/v1/reportes/ventas/', {'desde': '2020-01-01', 'hasta': '2020-01-31'})
        self.assertEqual(resp.data['totales']['numero_ventas'], 0)

    def test_solo_administradores(self):
        for url in ('ventas', 'mas-vendidos', 'ganancia', 'inventario', 'caja'):
            self.assertEqual(self.como(self.vendedor).get(f'/api/v1/reportes/{url}/').status_code, 403, url)
