"""Etapa 4: configuración completa de la tienda (solo administradores)."""
from decimal import Decimal

from django.urls import reverse

from productos.models import ConfiguracionSistema

from .factories import crear_admin, crear_cliente, crear_usuario, crear_vendedor
from .test_api_catalogo import BaseApi

URL = '/api/v1/tienda/configuracion/completa/'


class ConfiguracionCompletaTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()

    def test_solo_administradores(self):
        for usuario in (crear_vendedor(), crear_cliente()):
            self.assertEqual(self.como(usuario).get(URL).status_code, 403)
        self.api.force_authenticate(None)
        self.assertEqual(self.api.get(URL).status_code, 401)

    def test_trae_todos_los_campos_incluidos_los_nuevos(self):
        resp = self.como(self.admin).get(URL)
        self.assertEqual(resp.status_code, 200)
        campos = {f.name for f in ConfiguracionSistema._meta.concrete_fields} - {'id'}
        self.assertEqual(set(resp.data), campos)
        for nuevo in ('whatsapp_tienda', 'descuento_max_vendedor', 'actualizado_por'):
            self.assertIn(nuevo, resp.data)

    def test_cambiar_registra_quien(self):
        resp = self.como(self.admin).patch(URL, {'descuento_max_vendedor': '15', 'whatsapp_tienda': '+57 300 1'},
                                           format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual((resp.data['descuento_max_vendedor'], resp.data['actualizado_por']),
                         ('15.00', self.admin.username))
        config = ConfiguracionSistema.obtener_configuracion()
        self.assertEqual((config.descuento_max_vendedor, config.actualizado_por), (Decimal('15.00'), self.admin))

    def test_valida_rangos(self):
        api = self.como(self.admin)
        malos = [
            {'descuento_max_vendedor': '101'}, {'descuento_max_vendedor': '-1'},
            {'iva_porcentaje': '150'}, {'alerta_margen_bajo': '120'}, {'alerta_margen_alto': '-5'},
            {'margen_default': '100'},  # 100 % haría infinito el precio
            {'minutos_reserva': 0}, {'dias_devolucion': 0}, {'costo_envio_fijo': '-1'},
            {'alerta_margen_bajo': '40', 'alerta_margen_alto': '30'},
        ]
        for datos in malos:
            resp = api.patch(URL, datos, format='json')
            self.assertEqual(resp.status_code, 400, (datos, resp.data))
        self.assertEqual(api.patch(URL, {'margen_default': '99.99', 'iva_porcentaje': '100'}, format='json').status_code,
                         200)

    def test_campos_de_solo_lectura(self):
        otro = crear_usuario('otro', rol='ADMINISTRADOR')
        self.como(self.admin).patch(URL, {'actualizado_por': otro.pk, 'fecha_actualizacion': '2000-01-01T00:00:00Z'},
                                    format='json')
        config = ConfiguracionSistema.obtener_configuracion()
        self.assertEqual(config.actualizado_por, self.admin)
        self.assertNotEqual(config.fecha_actualizacion.year, 2000)

    def test_el_panel_tambien_registra_quien(self):
        jefe = crear_usuario('raiz', superuser=True)
        self.client.force_login(jefe)
        ConfiguracionSistema.obtener_configuracion()
        datos = {f.name: getattr(ConfiguracionSistema.obtener_configuracion(), f.name)
                 for f in ConfiguracionSistema._meta.concrete_fields
                 if f.editable and f.name not in ('id', 'fecha_actualizacion')}
        datos = {k: ('' if v is None else v) for k, v in datos.items()}
        datos['minutos_reserva'] = 45
        resp = self.client.post(reverse('admin:productos_configuracionsistema_change', args=[1]), datos)
        self.assertEqual(resp.status_code, 302, getattr(resp, 'context', None) and resp.context['adminform'].errors)
        config = ConfiguracionSistema.obtener_configuracion()
        self.assertEqual((config.minutos_reserva, config.actualizado_por), (45, jefe))
