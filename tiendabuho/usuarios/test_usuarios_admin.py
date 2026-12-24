"""Etapa 4: usuarios (solo administradores) y contraseña temporal."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from productos.models import TurnoCaja

Usuario = get_user_model()
TEMPORAL = "Temporal-Buho-2026"
NUEVA = "Mi-clave-propia-2027"


def crear(username, rol='CLIENTE', **extra):
    return Usuario.objects.create_user(username, f'{username}@correo.com', 'Clave-larga-2026', rol=rol, **extra)


class BaseUsuarios(TestCase):
    url = '/api/v1/usuarios/'

    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.admin = crear('jefe', 'ADMINISTRADOR')
        self.api.force_authenticate(self.admin)

    def detalle(self, usuario):
        return f'{self.url}{usuario.pk}/'


class UsuariosAdminTests(BaseUsuarios):
    def test_solo_administradores(self):
        for rol in ('VENDEDOR', 'CLIENTE'):
            self.api.force_authenticate(crear(f'u-{rol}', rol))
            self.assertEqual(self.api.get(self.url).status_code, 403)
        self.api.force_authenticate(None)
        self.assertEqual(self.api.get(self.url).status_code, 401)

    def test_crear_vendedor_con_contrasena_temporal(self):
        resp = self.api.post(self.url, {'username': 'caja2', 'first_name': 'Luis', 'email': 'Luis@Correo.com',
                                        'rol': 'VENDEDOR', 'password': TEMPORAL}, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertNotIn('password', resp.data)
        self.assertTrue(resp.data['debe_cambiar_clave'])
        u = Usuario.objects.get(username='caja2')
        self.assertTrue(u.check_password(TEMPORAL))
        self.assertEqual((u.email, u.is_staff), ('luis@correo.com', True))
        self.assertTrue(u.groups.filter(name='Vendedores').exists())

    def test_crear_valida_clave_y_correo(self):
        debil = self.api.post(self.url, {'username': 'x', 'email': 'x@c.co', 'rol': 'VENDEDOR', 'password': '123'},
                              format='json')
        self.assertEqual(debil.status_code, 400)
        self.assertIn('password', debil.data['campos'])
        sin_clave = self.api.post(self.url, {'username': 'y', 'email': 'y@c.co', 'rol': 'VENDEDOR'}, format='json')
        self.assertEqual(sin_clave.status_code, 400)
        repetido = self.api.post(self.url, {'username': 'z', 'email': 'JEFE@correo.com', 'rol': 'VENDEDOR',
                                            'password': TEMPORAL}, format='json')
        self.assertEqual(repetido.status_code, 400)

    def test_filtros_por_rol_y_activo(self):
        crear('v1', 'VENDEDOR')
        crear('v2', 'VENDEDOR', is_active=False)
        crear('c1')
        nombres = lambda q: sorted(u['username'] for u in self.api.get(self.url + q).data['results'])  # noqa: E731
        self.assertEqual(nombres('?rol=VENDEDOR'), ['v1', 'v2'])
        self.assertEqual(nombres('?rol=VENDEDOR&is_active=true'), ['v1'])

    def test_editar_y_desactivar_sin_borrar(self):
        v = crear('v1', 'VENDEDOR')
        resp = self.api.patch(self.detalle(v), {'first_name': 'Vera', 'rol': 'ADMINISTRADOR', 'is_active': False},
                              format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        v.refresh_from_db()
        self.assertEqual((v.first_name, v.rol, v.is_active), ('Vera', 'ADMINISTRADOR', False))
        self.assertTrue(v.groups.filter(name='Administradores').exists())
        self.assertEqual(self.api.delete(self.detalle(v)).status_code, 405)
        self.assertTrue(Usuario.objects.filter(pk=v.pk).exists())

    def test_usuario_y_clave_no_se_editan(self):
        v = crear('v1', 'VENDEDOR')
        self.api.patch(self.detalle(v), {'username': 'otro', 'password': 'Hackeada-2026'}, format='json')
        v.refresh_from_db()
        self.assertEqual(v.username, 'v1')
        self.assertTrue(v.check_password('Clave-larga-2026'))

    def test_cliente_a_vendedor_le_da_panel(self):
        c = crear('c1')
        self.api.patch(self.detalle(c), {'rol': 'VENDEDOR'}, format='json')
        c.refresh_from_db()
        self.assertTrue(c.is_staff)
        self.api.patch(self.detalle(c), {'rol': 'CLIENTE'}, format='json')
        c.refresh_from_db()
        self.assertFalse(c.is_staff)

    def test_desactivado_no_puede_usar_su_token(self):
        v = crear('v1', 'VENDEDOR')
        token = APIClient().post('/api/v1/auth/token/', {'username': 'v1', 'password': 'Clave-larga-2026'},
                                 format='json').data['access']
        self.api.patch(self.detalle(v), {'is_active': False}, format='json')
        otro = APIClient()
        otro.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(otro.get('/api/v1/auth/yo/').status_code, 401)


class ReglasDeAdministradoresTests(BaseUsuarios):
    def test_no_cambia_su_propio_rol_ni_se_desactiva(self):
        crear('jefe2', 'ADMINISTRADOR')
        self.assertEqual(self.api.patch(self.detalle(self.admin), {'rol': 'VENDEDOR'}, format='json').status_code, 400)
        self.assertEqual(self.api.patch(self.detalle(self.admin), {'is_active': False}, format='json').status_code, 400)
        self.assertEqual(self.api.patch(self.detalle(self.admin), {'first_name': 'Ana'}, format='json').status_code, 200)

    def test_con_dos_administradores_uno_puede_quitarle_el_rol_al_otro(self):
        otro = crear('jefe2', 'ADMINISTRADOR')
        self.assertEqual(self.api.patch(self.detalle(otro), {'rol': 'VENDEDOR'}, format='json').status_code, 200)
        self.assertEqual(self.api.patch(self.detalle(otro), {'rol': 'ADMINISTRADOR'}, format='json').status_code, 200)
        self.assertEqual(self.api.patch(self.detalle(otro), {'is_active': False}, format='json').status_code, 200)

    def test_superusuario_cuenta_como_administrador(self):
        su = crear('su', 'CLIENTE', is_superuser=True)
        self.api.force_authenticate(su)
        self.assertEqual(self.api.patch(self.detalle(self.admin), {'rol': 'VENDEDOR'}, format='json').status_code, 200)
        self.api.force_authenticate(Usuario.objects.get(pk=self.admin.pk))
        self.assertEqual(self.api.get(self.url).status_code, 403)  # jefe ya no administra

    def test_regla_del_ultimo_administrador_en_el_serializador(self):
        from usuarios.api import UsuarioAdminSerializer
        from rest_framework.exceptions import ValidationError
        from rest_framework.test import APIRequestFactory
        # Simula que otro administrador (ya desactivado en ese instante) intenta quitarle el rol a jefe
        otro = crear('jefe2', 'ADMINISTRADOR', is_active=False)
        request = APIRequestFactory().patch('/')
        request.user = otro
        serializador = UsuarioAdminSerializer(self.admin, data={'rol': 'VENDEDOR'}, partial=True,
                                              context={'request': request})
        self.assertTrue(serializador.is_valid(), serializador.errors)
        with self.assertRaises(ValidationError):
            serializador.save()
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, 'ADMINISTRADOR')

    def test_vendedor_con_turno_abierto_no_se_desactiva(self):
        v = crear('v1', 'VENDEDOR')
        turno = TurnoCaja.abrir(v, 0)
        resp = self.api.patch(self.detalle(v), {'is_active': False}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('turno', str(resp.data))
        turno.cerrar(Decimal('0'), '', v)
        self.assertEqual(self.api.patch(self.detalle(v), {'is_active': False}, format='json').status_code, 200)


class ContrasenaTemporalTests(BaseUsuarios):
    def setUp(self):
        super().setUp()
        self.api.post(self.url, {'username': 'caja2', 'email': 'caja2@correo.com', 'rol': 'VENDEDOR',
                                 'password': TEMPORAL}, format='json')
        self.usuario = Usuario.objects.get(username='caja2')
        self.cliente = APIClient()
        token = self.cliente.post('/api/v1/auth/token/', {'username': 'caja2', 'password': TEMPORAL},
                                  format='json').data['access']
        self.cliente.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_solo_puede_ver_sus_datos_y_cambiar_la_clave(self):
        yo = self.cliente.get('/api/v1/auth/yo/')
        self.assertEqual(yo.status_code, 200)
        self.assertTrue(yo.data['debe_cambiar_clave'])
        bloqueado = self.cliente.get('/api/v1/ventas/')
        self.assertEqual(bloqueado.status_code, 403)
        self.assertEqual(bloqueado.data['codigo'], 'debe_cambiar_clave')
        self.assertEqual(self.cliente.patch('/api/v1/auth/yo/', {'first_name': 'X'}, format='json').status_code, 403)
        self.assertEqual(self.cliente.get('/api/v1/productos/').status_code, 403)

    def test_al_cambiarla_queda_libre(self):
        resp = self.cliente.post('/api/v1/auth/cambiar-clave/', {'actual': TEMPORAL, 'nueva': NUEVA}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.debe_cambiar_clave)
        self.assertEqual(self.cliente.get('/api/v1/ventas/').status_code, 200)

    def test_recuperarla_por_correo_tambien_la_libera(self):
        self.usuario.set_password(NUEVA)
        self.usuario.save(update_fields=['password'])
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.debe_cambiar_clave)

    def test_panel_lo_lleva_a_cambiarla(self):
        self.client.force_login(self.usuario)
        resp = self.client.get(reverse('admin:index'))
        self.assertRedirects(resp, reverse('admin:password_change'), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse('admin:password_change')).status_code, 200)

    def test_admin_le_pone_otra_temporal_desde_el_panel(self):
        self.usuario.set_password(NUEVA)
        self.usuario.save()
        self.client.force_login(Usuario.objects.create_superuser('raiz', 'raiz@c.co', 'Raiz-clave-2026'))
        url = reverse('admin:auth_user_password_change', args=[self.usuario.pk])
        resp = self.client.post(url, {'password1': TEMPORAL + 'x', 'password2': TEMPORAL + 'x',
                                      'usable_password': 'true'})
        self.assertEqual(resp.status_code, 302)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.debe_cambiar_clave)
