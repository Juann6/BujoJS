"""
Forma única de los errores de la API ({detail, codigo, campos?}) y CORS para el front.
"""
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .factories import crear_admin, crear_cliente, crear_variacion, crear_vendedor


class FormaDeErroresTests(TestCase):
    def setUp(self):
        cache.clear()  # Los límites de peticiones se guardan en la caché
        self.api = APIClient()

    def assertForma(self, resp, status, codigo):
        self.assertEqual(resp.status_code, status, resp.data)
        self.assertIsInstance(resp.data, dict)
        self.assertIsInstance(resp.data['detail'], str)
        self.assertTrue(resp.data['detail'])
        self.assertEqual(resp.data['codigo'], codigo)

    def test_errores_de_campos(self):
        resp = self.api.post('/api/v1/pedidos/', {'nombre_cliente': 'Ana'}, format='json')
        self.assertForma(resp, 400, 'invalid')
        self.assertEqual(resp.data['detail'], "Revisa los datos marcados.")
        self.assertEqual(resp.data['campos']['email_cliente'], ["Este campo es requerido."])
        self.assertIn('productos', resp.data['campos'])

    def test_errores_de_campos_anidados(self):
        v = crear_variacion()
        resp = self.api.post('/api/v1/pedidos/', {
            'nombre_cliente': 'Ana', 'email_cliente': 'a@x.com', 'telefono_cliente': '300',
            'productos': [{'variacion': v.pk, 'cantidad': 0}]}, format='json')
        self.assertForma(resp, 400, 'invalid')
        self.assertIn('cantidad', resp.data['campos']['productos']['0'])

    def test_regla_del_negocio_sin_campo(self):
        """Antes llegaba como una lista suelta; ahora el mensaje va en detail."""
        v = crear_variacion(stock=1)
        resp = self.api.post('/api/v1/pedidos/', {
            'nombre_cliente': 'Ana', 'email_cliente': 'a@x.com', 'telefono_cliente': '300',
            'productos': [{'variacion': v.pk, 'cantidad': 5}]}, format='json')
        self.assertForma(resp, 400, 'invalid')
        self.assertIn("Stock insuficiente", resp.data['detail'])
        self.assertNotIn('campos', resp.data)

    def test_sin_sesion_y_token_invalido(self):
        self.assertForma(self.api.get('/api/v1/auth/yo/'), 401, 'not_authenticated')
        self.api.credentials(HTTP_AUTHORIZATION='Bearer basura')
        resp = self.api.get('/api/v1/auth/yo/')
        self.assertForma(resp, 401, 'token_not_valid')
        self.assertNotIn('messages', resp.data)

    def test_credenciales_incorrectas(self):
        resp = self.api.post('/api/v1/auth/token/', {'username': 'nadie', 'password': 'x'}, format='json')
        self.assertForma(resp, 401, 'no_active_account')

    def test_sin_permiso_y_no_encontrado(self):
        self.api.force_authenticate(crear_cliente())
        self.assertForma(self.api.get('/api/v1/ventas/'), 403, 'permission_denied')
        self.assertForma(self.api.get('/api/v1/pedidos/999/'), 404, 'not_found')

    def test_sin_turno_abierto(self):
        self.api.force_authenticate(crear_vendedor())
        resp = self.api.get('/api/v1/caja/turnos/actual/')
        self.assertForma(resp, 404, 'not_found')
        self.assertEqual(resp.data['detail'], "No tienes un turno de caja abierto.")

    def test_borrado_protegido(self):
        v = crear_variacion()
        self.api.force_authenticate(crear_admin())
        resp = self.api.delete(f'/api/v1/tallas/{v.talla_id}/')
        self.assertForma(resp, 400, 'protected')

    def test_limite_de_peticiones(self):
        for i in range(10):
            self.api.post('/api/v1/auth/registro/', {'username': f'u{i}', 'password': 'x'}, format='json')
        resp = self.api.post('/api/v1/auth/registro/', {'username': 'u11', 'password': 'x'}, format='json')
        self.assertForma(resp, 429, 'throttled')
        self.assertGreater(resp.data['espera_segundos'], 0)

    @override_settings(PASARELA_WEBHOOK_SECRET='')
    def test_webhook_desactivado(self):
        resp = self.api.post('/api/v1/pagos/webhook/', {}, format='json')
        self.assertForma(resp, 503, 'service_unavailable')

    @override_settings(PASARELA_WEBHOOK_SECRET='clave-de-prueba')
    def test_webhook_clave_invalida(self):
        resp = self.api.post('/api/v1/pagos/webhook/', {}, format='json', HTTP_X_WEBHOOK_SECRET='otra')
        self.assertForma(resp, 403, 'permission_denied')


@override_settings(CORS_ALLOWED_ORIGINS=['http://localhost:5173'])
class CorsTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_el_front_puede_llamar_a_la_api(self):
        resp = self.api.options('/api/v1/productos/', HTTP_ORIGIN='http://localhost:5173',
                                HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
                                HTTP_ACCESS_CONTROL_REQUEST_HEADERS='authorization, content-type')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers['Access-Control-Allow-Origin'], 'http://localhost:5173')
        self.assertIn('authorization', resp.headers['Access-Control-Allow-Headers'])
        resp = self.api.get('/api/v1/productos/', HTTP_ORIGIN='http://localhost:5173')
        self.assertEqual(resp.headers['Access-Control-Allow-Origin'], 'http://localhost:5173')

    def test_otro_origen_no(self):
        resp = self.api.get('/api/v1/productos/', HTTP_ORIGIN='http://sitio-ajeno.com')
        self.assertNotIn('Access-Control-Allow-Origin', resp.headers)

    def test_el_admin_no_se_abre(self):
        resp = self.api.get('/admin/login/', HTTP_ORIGIN='http://localhost:5173')
        self.assertNotIn('Access-Control-Allow-Origin', resp.headers)
