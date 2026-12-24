"""Etapa 3 del front: configuración pública, cotización, consultar sin cuenta y pasarela Wompi."""
import hashlib
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from productos.models import ConfiguracionSistema, DetalleVenta, Pago, Variacion, Venta
from productos.models.ventas import ALFABETO_CODIGO
from productos.pasarelas.wompi import a_centavos, firma_integridad

from .factories import crear_cliente, crear_pedido_online, crear_producto, crear_variacion, crear_vendedor
from .test_api_catalogo import BaseApi

WOMPI = dict(
    PASARELA='wompi', PASARELA_MODO_PRUEBAS=True, PASARELA_WEBHOOK_SECRET='clave-webhook',
    PASARELA_WOMPI_LLAVE_PUBLICA='pub_test_abc', PASARELA_WOMPI_SECRETO_INTEGRIDAD='test_integrity_x',
    PASARELA_WOMPI_SECRETO_EVENTOS='test_events_y', FRONTEND_URL='http://localhost:5173',
)


class BaseTienda(BaseApi):
    def setUp(self):
        super().setUp()
        cache.clear()  # Los límites de peticiones viven en la caché
        config = ConfiguracionSistema.obtener_configuracion()
        config.costo_envio_fijo = Decimal('10000')
        config.whatsapp_tienda = '+57 300 123 4567'
        config.save()
        self.v = crear_variacion(stock=5)  # 119.000

    def crear_pedido(self, tipo_envio='LOCAL', cantidad=1, **extra):
        datos = {
            'nombre_cliente': 'Ana', 'email_cliente': 'Ana@Correo.com', 'telefono_cliente': '300',
            'tipo_envio': tipo_envio, 'productos': [{'variacion': self.v.pk, 'cantidad': cantidad}],
        }
        if tipo_envio == 'ENVIO':
            datos.update(direccion_envio='Calle 1', ciudad_envio='Medellín')
        datos.update(extra)
        resp = self.api.post('/api/v1/pedidos/', datos, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data


class ConfiguracionPublicaTests(BaseTienda):
    def test_sin_sesion_y_sin_iva_ni_costos(self):
        resp = self.api.get('/api/v1/tienda/configuracion/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(set(resp.data), {'costo_envio_fijo', 'envio_gratis_desde', 'minutos_reserva',
                                          'dias_devolucion', 'whatsapp_tienda', 'mensaje_envio'})
        self.assertEqual(resp.data['costo_envio_fijo'], '10000.00')
        self.assertIn('+57 300 123 4567', resp.data['mensaje_envio'])


class CotizarTests(BaseTienda):
    url = '/api/v1/pedidos/cotizar/'

    def test_total_sin_apartar_unidades(self):
        resp = self.api.post(self.url, {'productos': [{'variacion': self.v.pk, 'cantidad': 2}]}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        linea = resp.data['lineas'][0]
        self.assertEqual((linea['precio_final'], linea['subtotal'], linea['disponibles'], linea['alcanza']),
                         ('119000.00', '238000.00', 5, True))
        self.assertEqual((resp.data['costo_envio'], resp.data['total']), ('0.00', '238000.00'))
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).disponibles, 5)
        self.assertEqual(Venta.objects.count(), 0)

    def test_con_envio_sugerido_y_por_confirmar(self):
        resp = self.api.post(self.url, {'productos': [{'variacion': self.v.pk, 'cantidad': 1}],
                                        'tipo_envio': 'ENVIO'}, format='json')
        self.assertEqual((resp.data['costo_envio'], resp.data['total']), ('10000.00', '129000.00'))
        self.assertTrue(resp.data['envio_por_confirmar'])
        self.assertIn('WhatsApp', resp.data['mensaje_envio'])

    def test_avisa_si_no_alcanza_y_suma_repetidos(self):
        resp = self.api.post(self.url, {'productos': [{'variacion': self.v.pk, 'cantidad': 4},
                                                      {'variacion': self.v.pk, 'cantidad': 3}]}, format='json')
        self.assertEqual(len(resp.data['lineas']), 1)
        self.assertEqual((resp.data['lineas'][0]['cantidad'], resp.data['todo_disponible']), (7, False))

    def test_producto_inactivo_se_rechaza(self):
        oculto = crear_variacion(crear_producto("Oculto", activo=False), stock=5)
        resp = self.api.post(self.url, {'productos': [{'variacion': oculto.pk, 'cantidad': 1}]}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('no está disponible', str(resp.data))

    def test_no_muestra_iva_ni_costos(self):
        resp = self.api.post(self.url, {'productos': [{'variacion': self.v.pk, 'cantidad': 1}]}, format='json')
        texto = str(resp.data)
        for palabra in ('iva', 'costo_unitario', 'margen', 'precio_compra'):
            self.assertNotIn(palabra, texto)

    def test_rechaza_campos_de_impuesto(self):
        resp = self.api.post(self.url, {'productos': [{'variacion': self.v.pk, 'cantidad': 1}],
                                        'iva_porcentaje': '0'}, format='json')
        self.assertEqual(resp.status_code, 400)


class ConsultarPedidoTests(BaseTienda):
    url = '/api/v1/pedidos/consultar/'

    def test_el_pedido_trae_un_codigo_publico(self):
        pedido = self.crear_pedido()
        self.assertRegex(pedido['codigo'], r'^BUHO-[' + ALFABETO_CODIGO + ']{8}$')

    def test_con_codigo_y_correo(self):
        pedido = self.crear_pedido('ENVIO')
        resp = self.api.post(self.url, {'referencia': pedido['codigo'].lower(), 'correo': 'ana@correo.com'},
                             format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual((resp.data['estado'], resp.data['total_venta'], resp.data['direccion_envio']),
                         ('PENDIENTE_PAGO', '129000.00', 'Calle 1'))
        self.assertEqual(len(resp.data['detalles']), 1)
        self.assertNotIn('costo_unitario', resp.data['detalles'][0])

    def test_mismo_mensaje_si_no_coincide(self):
        pedido = self.crear_pedido()
        mal_correo = self.api.post(self.url, {'referencia': pedido['codigo'], 'correo': 'otro@correo.com'},
                                   format='json')
        no_existe = self.api.post(self.url, {'referencia': 'BUHO-XXXXXXXX', 'correo': 'ana@correo.com'},
                                  format='json')
        self.assertEqual((mal_correo.status_code, no_existe.status_code), (404, 404))
        self.assertEqual(mal_correo.data['detail'], no_existe.data['detail'])

    def test_limite_estricto_de_peticiones(self):
        for _ in range(10):
            self.api.post(self.url, {'referencia': 'BUHO-XXXXXXXX', 'correo': 'a@b.co'}, format='json')
        resp = self.api.post(self.url, {'referencia': 'BUHO-XXXXXXXX', 'correo': 'a@b.co'}, format='json')
        self.assertEqual(resp.status_code, 429)


@override_settings(**WOMPI)
class PagarConWompiTests(BaseTienda):
    def pagar(self, pedido, **datos):
        return self.api.post(f"/api/v1/pedidos/{pedido['id']}/pagar/", datos, format='json')

    def evento(self, referencia, estado='APPROVED', centavos=11900000, secreto='test_events_y',
               environment='test', id_transaccion='12345-1668624561-38705'):
        timestamp = 1700000000
        transaccion = {'id': id_transaccion, 'reference': referencia, 'status': estado,
                       'amount_in_cents': centavos, 'currency': 'COP', 'payment_method_type': 'NEQUI'}
        texto = f"{id_transaccion}{estado}{centavos}{timestamp}{secreto}"
        return {
            'event': 'transaction.updated', 'data': {'transaction': transaccion}, 'environment': environment,
            'signature': {'properties': ['transaction.id', 'transaction.status', 'transaction.amount_in_cents'],
                          'checksum': hashlib.sha256(texto.encode()).hexdigest()},
            'timestamp': timestamp, 'sent_at': '2026-12-24T12:00:00.000Z',
        }

    def avisar(self, cuerpo, clave='clave-webhook'):
        return self.api.post(f'/api/v1/pagos/webhook/?clave={clave}', cuerpo, format='json')

    def test_invitado_obtiene_el_enlace_de_wompi_firmado(self):
        pedido = self.crear_pedido()
        resp = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual((resp.data['pasarela'], resp.data['monto']), ('wompi', '119000.00'))
        url = urlparse(resp.data['url_pago'])
        self.assertEqual(f"{url.scheme}://{url.netloc}{url.path}", 'https://checkout.wompi.co/p/')
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual((q['public-key'], q['currency'], q['amount-in-cents']), ('pub_test_abc', 'COP', '11900000'))
        self.assertEqual(q['reference'], resp.data['referencia'])
        self.assertEqual(q['signature:integrity'], firma_integridad(q['reference'], 11900000, 'test_integrity_x'))
        self.assertEqual(q['redirect-url'], f"http://localhost:5173/pedido/{pedido['codigo']}")
        # Usa el pago pendiente que se creó con el pedido
        self.assertEqual(Pago.objects.filter(venta_id=pedido['id']).count(), 1)

    def test_pedido_pagado_en_pruebas_y_evento_repetido_no_cambia_nada(self):
        pedido = self.crear_pedido()
        referencia = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').data['referencia']
        resp = self.avisar(self.evento(referencia))
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['estado'], 'CONFIRMADO')
        self.assertEqual(resp.data['referencia_pasarela'], '12345-1668624561-38705')
        self.assertEqual(Venta.objects.get(pk=pedido['id']).estado, 'PAGADA')
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 4)
        # Repetir el mismo evento no cambia nada
        self.assertEqual(self.avisar(self.evento(referencia)).status_code, 200)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 4)
        self.assertEqual(Pago.objects.filter(venta_id=pedido['id'], estado='CONFIRMADO').count(), 1)

    def test_firma_invalida_o_sin_clave(self):
        pedido = self.crear_pedido()
        referencia = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').data['referencia']
        self.assertEqual(self.avisar(self.evento(referencia, secreto='otro')).status_code, 403)
        self.assertEqual(self.avisar(self.evento(referencia), clave='otra').status_code, 403)
        cambiado = self.evento(referencia)
        cambiado['data']['transaction']['status'] = 'APPROVED'
        cambiado['data']['transaction']['amount_in_cents'] = 100
        self.assertEqual(self.avisar(cambiado).status_code, 403)  # El monto cambiado rompe la firma
        self.assertEqual(Venta.objects.get(pk=pedido['id']).estado, 'PENDIENTE_PAGO')

    def test_monto_distinto_y_entorno_de_produccion(self):
        pedido = self.crear_pedido()
        referencia = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').data['referencia']
        self.assertEqual(self.avisar(self.evento(referencia, centavos=100)).status_code, 400)
        self.assertEqual(self.avisar(self.evento(referencia, environment='prod')).status_code, 403)

    def test_rechazado_permite_intentar_de_nuevo(self):
        pedido = self.crear_pedido()
        referencia = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').data['referencia']
        self.assertEqual(self.avisar(self.evento(referencia, estado='DECLINED')).data['estado'], 'RECHAZADO')
        otra = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com')
        self.assertEqual(otra.status_code, 200)
        self.assertNotEqual(otra.data['referencia'], referencia)

    def test_dueno_con_sesion_no_envia_datos(self):
        cliente = crear_cliente()
        pedido = crear_pedido_online(cliente=cliente)
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        resp = self.como(cliente).post(f'/api/v1/pedidos/{pedido.pk}/pagar/', {}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)

    def test_sin_codigo_o_correo_no_paga(self):
        pedido = self.crear_pedido()
        self.assertEqual(self.pagar(pedido).status_code, 404)
        self.assertEqual(self.pagar(pedido, referencia=pedido['codigo'], correo='otro@b.co').status_code, 404)
        self.assertEqual(self.como(crear_cliente()).post(f"/api/v1/pedidos/{pedido['id']}/pagar/", {},
                                                         format='json').status_code, 404)

    def test_envio_por_confirmar_no_se_paga(self):
        pedido = self.crear_pedido('ENVIO')
        resp = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('WhatsApp', resp.data['detail'])
        self.como(crear_vendedor()).post(f"/api/v1/ventas/{pedido['id']}/envio/", {'costo_envio': '15000'},
                                         format='json')
        self.api.force_authenticate(None)
        resp = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com')
        self.assertEqual((resp.status_code, resp.data['monto']), (200, '134000.00'))

    def test_reserva_vencida(self):
        pedido = self.crear_pedido()
        from django.utils import timezone
        Venta.objects.filter(pk=pedido['id']).update(reserva_vence_en=timezone.now())
        self.assertEqual(self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').status_code, 400)

    @override_settings(PASARELA_WOMPI_LLAVE_PUBLICA='pub_prod_abc')
    def test_modo_pruebas_exige_llave_de_pruebas(self):
        pedido = self.crear_pedido()
        resp = self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com')
        self.assertEqual(resp.status_code, 503)

    @override_settings(PASARELA_WOMPI_SECRETO_INTEGRIDAD='')
    def test_sin_llaves_responde_503(self):
        pedido = self.crear_pedido()
        self.assertEqual(self.pagar(pedido, referencia=pedido['codigo'], correo='ana@correo.com').status_code, 503)

    def test_centavos(self):
        self.assertEqual(a_centavos(Decimal('119000.00')), 11900000)
        self.assertEqual(a_centavos(Decimal('0.01')), 1)


@override_settings(PASARELA='simulada', PASARELA_WEBHOOK_SECRET='clave-webhook', FRONTEND_URL='http://front')
class PasarelaSimuladaTests(BaseTienda):
    def test_enlace_al_front_y_aviso_manual(self):
        pedido = self.crear_pedido()
        resp = self.api.post(f"/api/v1/pedidos/{pedido['id']}/pagar/",
                             {'referencia': pedido['codigo'], 'correo': 'ana@correo.com'}, format='json')
        self.assertEqual(resp.data['pasarela'], 'simulada')
        self.assertTrue(resp.data['url_pago'].startswith('http://front/pago-simulado?'))
        aviso = self.api.post('/api/v1/pagos/webhook/', {'referencia': resp.data['referencia'], 'estado': 'APROBADO'},
                              format='json', HTTP_X_WEBHOOK_SECRET='clave-webhook')
        self.assertEqual(aviso.data['estado'], 'CONFIRMADO')


class MigracionCodigoTests(TransactionTestCase):
    ANTES = [('productos', '0023_envio_por_zona')]
    DESPUES = [('productos', '0024_codigo_pedido_pago_pasarela')]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.ANTES)
        apps = executor.loader.project_state(self.ANTES).apps
        Usuario = apps.get_model('usuarios', 'Usuario')
        Venta_ = apps.get_model('productos', 'Venta')
        vendedor = Usuario.objects.create(username='antiguo')
        self.ids = [Venta_.objects.create(canal='TIENDA', origen='TIENDA_FISICA', vendedor=vendedor,
                                          nombre_cliente=f'C{i}').pk for i in range(5)]
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.DESPUES)
        self.apps = executor.loader.project_state(self.DESPUES).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_cada_venta_recibe_un_codigo_distinto_y_es_reversible(self):
        codigos = list(self.apps.get_model('productos', 'Venta').objects.values_list('codigo', flat=True))
        self.assertEqual(len(codigos), 5)
        self.assertEqual(len(set(codigos)), 5)
        self.assertTrue(all(c.startswith('BUHO-') for c in codigos))
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.ANTES)
        self.assertEqual(executor.loader.project_state(self.ANTES).apps.get_model('productos', 'Venta')
                         .objects.count(), 5)
