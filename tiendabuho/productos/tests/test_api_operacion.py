"""API de inventario, compras, devoluciones y caja."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from productos.models import Compra, DetalleVenta, Devolucion, MovimientoInventario, TurnoCaja, Variacion, Venta

from .factories import (
    abrir_turno, crear_admin, crear_cliente, crear_compra, crear_pedido_online, crear_proveedor,
    crear_variacion, crear_vendedor, crear_venta, pagar,
)
from .test_api_catalogo import BaseApi


def variacion(v):
    return Variacion.objects.get(pk=v.pk)


class InventarioApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion(stock=10)
        self.como(crear_admin())

    def test_entrada_y_ajuste(self):
        resp = self.api.post('/api/v1/inventario/movimientos/', {
            'variacion': self.v.pk, 'tipo': 'ENTRADA', 'cantidad': 5, 'motivo': 'Conteo'}, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual((resp.data['stock_anterior'], resp.data['stock_nuevo'], resp.data['usuario']), (10, 15, 'jefe'))
        resp = self.api.post('/api/v1/inventario/movimientos/', {
            'variacion': self.v.pk, 'tipo': 'AJUSTE', 'cantidad': -3, 'motivo': 'Prenda perdida'}, format='json')
        self.assertEqual(variacion(self.v).stock, 12)

    def test_validaciones(self):
        url = '/api/v1/inventario/movimientos/'
        self.assertEqual(self.api.post(url, {'variacion': self.v.pk, 'tipo': 'ENTRADA', 'cantidad': -1,
                                             'motivo': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.api.post(url, {'variacion': self.v.pk, 'tipo': 'VENTA', 'cantidad': -1,
                                             'motivo': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.api.post(url, {'variacion': self.v.pk, 'tipo': 'AJUSTE', 'cantidad': -11,
                                             'motivo': 'x'}, format='json').status_code, 400)
        # No se pueden quitar unidades apartadas por un pedido en línea
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=8)
        resp = self.api.post(url, {'variacion': self.v.pk, 'tipo': 'AJUSTE', 'cantidad': -3, 'motivo': 'x'},
                             format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(variacion(self.v).stock, 10)

    def test_vendedor_no_cambia_inventario(self):
        self.assertEqual(self.como(crear_vendedor()).get('/api/v1/inventario/movimientos/').status_code, 403)


class ComprasApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion(stock=10)  # costo promedio 70.000
        self.proveedor = crear_proveedor()
        self.como(crear_admin())

    def crear(self, **extra):
        datos = {'proveedor': self.proveedor.pk, 'numero_factura': 'F-1',
                 'detalles': [{'variacion': self.v.pk, 'cantidad': 10, 'costo_unitario': '80000'}]}
        datos.update(extra)
        return self.api.post('/api/v1/compras/', datos, format='json')

    def test_crear_editar_recibir(self):
        resp = self.crear()
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual((resp.data['estado'], resp.data['total']), ('BORRADOR', '800000.00'))
        url = f"/api/v1/compras/{resp.data['id']}/"
        resp = self.api.patch(url, {'detalles': [{'variacion': self.v.pk, 'cantidad': 5, 'costo_unitario': '90000'}]},
                              format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['total'], '450000.00')
        resp = self.api.post(f'{url}recibir/')
        self.assertEqual(resp.data['estado'], 'RECIBIDA')
        v = variacion(self.v)
        self.assertEqual((v.stock, v.costo_promedio), (15, Decimal('76666.67')))
        self.assertEqual(self.api.patch(url, {'notas': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.api.delete(url).status_code, 400)
        resp = self.api.post(f'{url}anular/', {'motivo': 'Devuelta'}, format='json')
        self.assertEqual(resp.data['estado'], 'ANULADA')
        self.assertEqual(variacion(self.v).stock, 10)

    def test_validaciones(self):
        dos_veces = [{'variacion': self.v.pk, 'cantidad': 1, 'costo_unitario': '1'}] * 2
        self.assertEqual(self.crear(detalles=dos_veces).status_code, 400)
        self.crear()
        self.assertEqual(self.crear().status_code, 400)  # Factura repetida del mismo proveedor
        inactivo = crear_proveedor("Viejo", activo=False)
        self.assertEqual(self.crear(proveedor=inactivo.pk, numero_factura='').status_code, 400)

    def test_borrador_se_borra(self):
        compra = self.crear().data['id']
        self.assertEqual(self.api.delete(f'/api/v1/compras/{compra}/').status_code, 204)
        self.assertFalse(Compra.objects.exists())

    def test_proveedores(self):
        self.assertEqual(self.api.post('/api/v1/proveedores/', {'nombre': ' textiles andinos '}).status_code, 400)
        crear_compra(proveedor=self.proveedor)
        self.assertEqual(self.api.delete(f'/api/v1/proveedores/{self.proveedor.pk}/').status_code, 400)

    def test_vendedor_no_ve_compras(self):
        api = self.como(crear_vendedor())
        self.assertEqual(api.get('/api/v1/compras/').status_code, 403)
        self.assertEqual(api.get('/api/v1/proveedores/').status_code, 403)


class DevolucionesApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.v = crear_variacion(stock=10)
        venta = crear_venta(self.vendedor)
        self.detalle = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=2)
        self.venta = pagar(venta)  # Abre el turno del vendedor; stock 8
        self.como(self.vendedor)

    def devolver(self, **extra):
        datos = {'venta': self.venta.pk, 'tipo': 'DEVOLUCION', 'motivo': 'No le quedó',
                 'forma_reembolso': 'REEMBOLSO', 'metodo_reembolso': 'EFECTIVO',
                 'lineas': [{'detalle_venta': self.detalle.pk, 'cantidad': 1, 'reingresa_stock': True}]}
        datos.update(extra)
        return self.api.post('/api/v1/devoluciones/', datos, format='json')

    def test_devolucion_en_efectivo(self):
        resp = self.devolver()
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual((resp.data['estado'], resp.data['valor_total']), ('CONFIRMADA', '119000.00'))
        self.assertEqual(variacion(self.v).stock, 9)
        turno = TurnoCaja.abierto_de(self.vendedor)
        # Turno con base 0: cobró 238.000 en efectivo y devolvió 119.000
        self.assertEqual(turno.resumen()['efectivo_esperado'], Decimal('119000.00'))

    def test_sin_turno_no_queda_nada(self):
        TurnoCaja.abierto_de(self.vendedor).cerrar(Decimal('238000'), '', self.vendedor)
        resp = self.devolver()
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(Devolucion.objects.exists())
        self.assertEqual(variacion(self.v).stock, 8)

    def test_saldo_a_favor_y_cambio(self):
        resp = self.devolver(forma_reembolso='SALDO_A_FAVOR', metodo_reembolso='')
        self.assertTrue(resp.data['saldo_a_favor'].startswith('SAF-'))
        resp = self.devolver(tipo='CAMBIO', forma_reembolso='', metodo_reembolso='')
        self.assertEqual(resp.status_code, 201, resp.data)
        nueva = Venta.objects.get(pk=resp.data['venta_nueva'])
        self.assertEqual((nueva.canal, nueva.estado), ('TIENDA', 'ABIERTA'))

    def test_validaciones(self):
        resp = self.devolver(lineas=[{'detalle_venta': self.detalle.pk, 'cantidad': 3}])
        self.assertEqual(resp.status_code, 400)
        otra = crear_venta(self.vendedor)
        ajeno = DetalleVenta.objects.create(venta=otra, variacion=self.v, cantidad=1)
        self.assertEqual(self.devolver(lineas=[{'detalle_venta': ajeno.pk, 'cantidad': 1}]).status_code, 400)
        Venta.objects.filter(pk=self.venta.pk).update(fecha_pago=timezone.now() - timedelta(days=31))
        resp = self.devolver()
        self.assertEqual(resp.status_code, 400)
        self.assertIn("plazo", str(resp.data))
        self.assertFalse(Devolucion.objects.exists())

    def test_cliente_no_registra_devoluciones(self):
        self.assertEqual(self.como(crear_cliente()).get('/api/v1/devoluciones/').status_code, 403)


class CajaApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.como(self.vendedor)

    def abrir(self, monto='100000'):
        return self.api.post('/api/v1/caja/turnos/', {'efectivo_inicial': monto}, format='json')

    def test_abrir_actual_y_un_solo_turno(self):
        self.assertEqual(self.api.get('/api/v1/caja/turnos/actual/').status_code, 404)
        resp = self.abrir()
        self.assertEqual((resp.status_code, resp.data['estado'], resp.data['usuario']), (201, 'ABIERTO', 'caja'))
        self.assertEqual(self.abrir().status_code, 400)
        self.assertEqual(self.api.get('/api/v1/caja/turnos/actual/').data['id'], resp.data['id'])

    def test_cierre_ciego(self):
        turno = self.abrir().data['id']
        url = f'/api/v1/caja/turnos/{turno}/'
        self.assertIsNone(self.api.get(url).data['resumen'])
        self.assertEqual(self.como(crear_admin()).get(url).data['resumen']['efectivo_esperado'], '100000.00')

        self.como(self.vendedor)
        resp = self.api.post(f'{url}movimientos/', {'tipo': 'RETIRO', 'monto': '200000', 'motivo': 'Banco'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.api.post(f'{url}movimientos/', {'tipo': 'RETIRO', 'monto': '30000', 'motivo': 'Banco'}, format='json')
        resp = self.api.post(f'{url}cerrar/', {'efectivo_contado': '60000'}, format='json')
        self.assertEqual(resp.status_code, 400)  # Hay diferencia y no hay nota
        resp = self.api.post(f'{url}cerrar/', {'efectivo_contado': '60000', 'nota': 'Faltan 10.000'}, format='json')
        self.assertEqual((resp.data['estado'], resp.data['efectivo_esperado'], resp.data['diferencia']),
                         ('CERRADO', '70000.00', '-10000.00'))
        self.assertIsNotNone(resp.data['resumen'])  # Cerrado: ya se ve

    def test_vendedor_solo_ve_sus_turnos(self):
        ajeno = abrir_turno(crear_vendedor("otro"))
        self.abrir()
        resp = self.api.get('/api/v1/caja/turnos/')
        self.assertEqual(resp.data['count'], 1)
        self.assertEqual(self.api.get(f'/api/v1/caja/turnos/{ajeno.pk}/').status_code, 404)
        self.assertEqual(self.como(crear_admin()).get('/api/v1/caja/turnos/').data['count'], 2)

    def test_cliente_no_maneja_caja(self):
        self.assertEqual(self.como(crear_cliente()).post('/api/v1/caja/turnos/', {'efectivo_inicial': '0'}).status_code, 403)
