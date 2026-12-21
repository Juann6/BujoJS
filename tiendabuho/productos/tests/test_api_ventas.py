"""API de pedidos en línea, ventas en tienda y pagos."""
from decimal import Decimal

from django.test import override_settings

from productos.models import DetalleVenta, Pago, SaldoAFavor, Variacion, Venta

from .factories import (
    abrir_turno, crear_admin, crear_cliente, crear_pedido_online, crear_variacion, crear_vendedor,
    crear_venta, registrar_pago,
)
from .test_api_catalogo import BaseApi


def stock(v):
    return Variacion.objects.get(pk=v.pk).stock


class PedidoEnLineaTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion(stock=5)  # 119.000

    def datos(self, **extra):
        datos = {
            'nombre_cliente': 'Ana', 'email_cliente': 'ana@correo.com', 'telefono_cliente': '3001234567',
            'tipo_envio': 'LOCAL', 'productos': [{'variacion': self.v.pk, 'cantidad': 2}],
        }
        datos.update(extra)
        return datos

    def test_sin_cuenta_crea_pedido_y_aparta(self):
        resp = self.api.post('/api/v1/pedidos/', self.datos(), format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data['estado'], 'PENDIENTE_PAGO')
        self.assertEqual(resp.data['total_venta'], '238000.00')
        self.assertIsNotNone(resp.data['reserva_vence_en'])
        self.assertIsNone(resp.data['cliente'])
        pago = resp.data['pagos'][0]
        self.assertEqual((pago['metodo'], pago['estado'], pago['monto']), ('PASARELA', 'PENDIENTE', '238000.00'))
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).disponibles, 3)
        self.assertEqual(stock(self.v), 5)  # Se descuenta al pagar

    def test_el_precio_lo_calcula_el_servidor(self):
        datos = self.datos(total_venta='1', subtotal='1')
        datos['productos'][0]['precio_final'] = '1'
        resp = self.api.post('/api/v1/pedidos/', datos, format='json')
        self.assertEqual(resp.data['total_venta'], '238000.00')
        self.assertEqual(resp.data['detalles'][0]['precio_final'], '119000.00')

    def test_sin_costos_en_la_respuesta(self):
        resp = self.api.post('/api/v1/pedidos/', self.datos(), format='json')
        self.assertNotIn('costo_unitario', resp.data['detalles'][0])

    def test_misma_variacion_dos_veces_se_suma(self):
        datos = self.datos(productos=[{'variacion': self.v.pk, 'cantidad': 1}, {'variacion': self.v.pk, 'cantidad': 2}])
        resp = self.api.post('/api/v1/pedidos/', datos, format='json')
        self.assertEqual([d['cantidad'] for d in resp.data['detalles']], [3])

    def test_sin_unidades_no_crea_nada(self):
        resp = self.api.post('/api/v1/pedidos/', self.datos(productos=[{'variacion': self.v.pk, 'cantidad': 6}]),
                             format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Stock insuficiente", str(resp.data))
        self.assertFalse(Venta.objects.exists())
        self.assertFalse(Pago.objects.exists())

    def test_datos_obligatorios(self):
        resp = self.api.post('/api/v1/pedidos/', self.datos(email_cliente='', productos=[]), format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('email_cliente', resp.data['campos'])
        self.assertIn('productos', resp.data['campos'])
        resp = self.api.post('/api/v1/pedidos/', self.datos(tipo_envio='ENVIO'), format='json')
        self.assertIn('direccion_envio', resp.data['campos'])

    def test_envio_se_suma_sin_iva(self):
        from productos.models import ConfiguracionSistema
        ConfiguracionSistema.objects.create(pk=1, costo_envio_fijo=Decimal('12000'))
        resp = self.api.post('/api/v1/pedidos/', self.datos(
            tipo_envio='ENVIO', direccion_envio='Cra 1', ciudad_envio='Bogotá'), format='json')
        self.assertEqual((resp.data['costo_envio'], resp.data['total_venta']), ('12000.00', '250000.00'))

    def test_cliente_ve_solo_sus_pedidos(self):
        ana, luis = crear_cliente("ana"), crear_cliente("luis")
        propio = self.como(ana).post('/api/v1/pedidos/', self.datos(), format='json').data['id']
        self.assertEqual(Venta.objects.get(pk=propio).cliente, ana)
        ajeno = crear_pedido_online(cliente=luis)
        resp = self.api.get('/api/v1/pedidos/')
        self.assertEqual([p['id'] for p in resp.data['results']], [propio])
        self.assertEqual(self.api.get(f'/api/v1/pedidos/{ajeno.pk}/').status_code, 404)

    def test_sin_sesion_no_ve_pedidos(self):
        self.assertEqual(self.api.get('/api/v1/pedidos/').status_code, 401)

    def test_cliente_no_entra_a_ventas(self):
        self.assertEqual(self.como(crear_cliente()).get('/api/v1/ventas/').status_code, 403)


class VentaEnTiendaTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.como(self.vendedor)
        self.v = crear_variacion(stock=5)

    def crear(self, **extra):
        datos = {'productos': [{'variacion': self.v.pk, 'cantidad': 1}]}
        datos.update(extra)
        resp = self.api.post('/api/v1/ventas/', datos, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data

    def test_crear_venta_abierta_sin_apartar(self):
        venta = self.crear()
        self.assertEqual((venta['canal'], venta['estado'], venta['vendedor']), ('TIENDA', 'ABIERTA', 'caja'))
        self.assertEqual(venta['nombre_cliente'], "Cliente de mostrador")
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).disponibles, 5)

    def test_agregar_cambiar_y_quitar_productos(self):
        venta = self.crear()
        url = f"/api/v1/ventas/{venta['id']}/productos/"
        resp = self.api.post(url, {'variacion': self.v.pk, 'cantidad': 2}, format='json')
        self.assertEqual(resp.data['detalles'][0]['cantidad'], 3)  # Se suma a la misma línea
        detalle = resp.data['detalles'][0]['id']
        resp = self.api.patch(f"{url}{detalle}/", {'cantidad': 1}, format='json')
        self.assertEqual(resp.data['total_venta'], '119000.00')
        resp = self.api.patch(f"{url}{detalle}/", {'cantidad': 9}, format='json')
        self.assertEqual(resp.status_code, 400)
        resp = self.api.delete(f"{url}{detalle}/")
        self.assertEqual((resp.data['detalles'], resp.data['total_venta']), ([], '0.00'))

    def test_cobrar_exige_turno(self):
        venta = self.crear()
        url = f"/api/v1/ventas/{venta['id']}/pagos/"
        resp = self.api.post(url, {'metodo': 'EFECTIVO'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn("turno", str(resp.data))
        self.assertFalse(Pago.objects.exists())  # No queda un pago a medias

        abrir_turno(self.vendedor)
        resp = self.api.post(url, {'metodo': 'EFECTIVO'}, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual((resp.data['estado'], resp.data['saldo_pendiente']), ('PAGADA', '0.00'))
        self.assertEqual(stock(self.v), 4)

    def test_pago_parcial_y_pago_con_vale(self):
        abrir_turno(self.vendedor)
        vale = SaldoAFavor.objects.create(nombre_cliente="Ana", monto_inicial=Decimal('50000'), saldo=Decimal('50000'))
        venta = self.crear()
        url = f"/api/v1/ventas/{venta['id']}/pagos/"
        resp = self.api.post(url, {'metodo': 'SALDO_A_FAVOR', 'saldo_a_favor': vale.codigo}, format='json')
        self.assertEqual(resp.status_code, 400)  # El vale no alcanza para el total
        resp = self.api.post(url, {'metodo': 'SALDO_A_FAVOR', 'monto': '50000', 'saldo_a_favor': vale.codigo},
                             format='json')
        self.assertEqual((resp.data['estado'], resp.data['saldo_pendiente']), ('ABIERTA', '69000.00'))
        resp = self.api.post(url, {'metodo': 'TARJETA'}, format='json')
        self.assertEqual(resp.data['estado'], 'PAGADA')
        resp = self.api.get(f'/api/v1/saldos-a-favor/{vale.codigo}/')
        self.assertEqual(resp.data['saldo'], '0.00')

    def test_credito_por_cambio_no_se_registra_a_mano(self):
        venta = self.crear()
        resp = self.api.post(f"/api/v1/ventas/{venta['id']}/pagos/", {'metodo': 'CAMBIO'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_cancelar_enviar_entregar(self):
        abrir_turno(self.vendedor)
        venta = self.crear()
        base = f"/api/v1/ventas/{venta['id']}"
        self.api.post(f"{base}/pagos/", {'metodo': 'EFECTIVO'}, format='json')
        self.assertEqual(self.api.post(f"{base}/enviar/").status_code, 400)  # Es para recoger
        self.assertEqual(self.api.post(f"{base}/entregar/").data['estado'], 'ENTREGADA')
        self.assertEqual(self.api.post(f"{base}/cancelar/", {'motivo': 'x'}, format='json').status_code, 400)

        otra = self.crear()
        resp = self.api.post(f"/api/v1/ventas/{otra['id']}/cancelar/", {}, format='json')
        self.assertIn('motivo', resp.data['campos'])
        resp = self.api.post(f"/api/v1/ventas/{otra['id']}/cancelar/", {'motivo': 'Error'}, format='json')
        self.assertEqual(resp.data['estado'], 'CANCELADA')

    def test_costos_solo_para_el_administrador(self):
        venta = self.crear()
        self.assertNotIn('costo_unitario', self.api.get(f"/api/v1/ventas/{venta['id']}/").data['detalles'][0])
        resp = self.como(crear_admin()).get(f"/api/v1/ventas/{venta['id']}/")
        self.assertEqual(resp.data['detalles'][0]['costo_unitario'], '70000.00')

    def test_vendedor_ve_ventas_de_otros_y_pedidos_en_linea(self):
        crear_venta(crear_vendedor("otro"))
        crear_pedido_online()
        resp = self.api.get('/api/v1/ventas/')
        self.assertEqual(resp.data['count'], 2)
        resp = self.api.get('/api/v1/ventas/', {'canal': 'ONLINE'})
        self.assertEqual(resp.data['count'], 1)

    def test_marcar_vencidas_solo_administrador(self):
        self.assertEqual(self.api.post('/api/v1/ventas/marcar-vencidas/').status_code, 403)
        resp = self.como(crear_admin()).post('/api/v1/ventas/marcar-vencidas/')
        self.assertEqual(resp.data, {'vencidos': 0})


class PagosApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.v = crear_variacion(stock=5)

    def test_confirmar_y_rechazar(self):
        abrir_turno(self.vendedor)
        venta = crear_venta(self.vendedor)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        p1, p2 = registrar_pago(venta, monto="100000"), registrar_pago(venta, monto="19000")
        api = self.como(self.vendedor)
        self.assertEqual(api.post(f'/api/v1/pagos/{p1.pk}/confirmar/').data['estado'], 'CONFIRMADO')
        self.assertEqual(api.post(f'/api/v1/pagos/{p1.pk}/confirmar/').data['estado'], 'CONFIRMADO')  # Sin efecto
        self.assertEqual(api.post(f'/api/v1/pagos/{p2.pk}/rechazar/').data['estado'], 'RECHAZADO')
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, 'ABIERTA')
        self.assertEqual(self.como(crear_cliente()).get('/api/v1/pagos/').status_code, 403)


@override_settings(PASARELA_WEBHOOK_SECRET='clave-de-prueba')
class WebhookTests(BaseApi):
    url = '/api/v1/pagos/webhook/'

    def setUp(self):
        super().setUp()
        self.v = crear_variacion(stock=5)
        self.pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=self.pedido, variacion=self.v, cantidad=1)
        self.pago = registrar_pago(self.pedido)

    def avisar(self, clave='clave-de-prueba', **datos):
        cuerpo = {'referencia': self.pago.referencia, 'estado': 'APROBADO'}
        cuerpo.update(datos)
        return self.api.post(self.url, cuerpo, format='json', HTTP_X_WEBHOOK_SECRET=clave)

    def test_aprobado_confirma_una_sola_vez(self):
        self.assertEqual(self.avisar().data['estado'], 'CONFIRMADO')
        self.assertEqual(self.avisar().status_code, 200)
        self.assertEqual(Venta.objects.get(pk=self.pedido.pk).estado, 'PAGADA')
        self.assertEqual(stock(self.v), 4)

    def test_clave_incorrecta(self):
        self.assertEqual(self.avisar(clave='otra').status_code, 403)
        self.assertEqual(self.avisar(clave='').status_code, 403)
        self.assertEqual(Pago.objects.get(pk=self.pago.pk).estado, 'PENDIENTE')

    def test_rechazado_y_monto_distinto(self):
        self.assertEqual(self.avisar(monto='1').status_code, 400)
        self.assertEqual(self.avisar(estado='RECHAZADO').data['estado'], 'RECHAZADO')

    def test_referencia_desconocida_y_pago_de_tienda(self):
        self.assertEqual(self.avisar(referencia='NO-EXISTE').status_code, 404)
        venta = crear_venta()
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        pago_tienda = registrar_pago(venta)
        self.assertEqual(self.avisar(referencia=pago_tienda.referencia).status_code, 400)

    @override_settings(PASARELA_WEBHOOK_SECRET='')
    def test_desactivado_sin_clave(self):
        self.assertEqual(self.avisar().status_code, 503)
