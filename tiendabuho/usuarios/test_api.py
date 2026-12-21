"""Cuenta: registro de clientes, sesión JWT, grupos del admin por rol y documentación."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

Usuario = get_user_model()


class RegistroYSesionTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def registrar(self, **extra):
        datos = {'username': 'ana', 'email': 'Ana@Correo.com', 'password': 'Una-clave-larga-2026'}
        datos.update(extra)
        return self.api.post('/api/v1/auth/registro/', datos, format='json')

    def test_registro_crea_cliente_aunque_pida_otro_rol(self):
        resp = self.registrar(rol='ADMINISTRADOR', is_staff=True, is_superuser=True)
        self.assertEqual(resp.status_code, 201, resp.data)
        ana = Usuario.objects.get(username='ana')
        self.assertEqual((ana.rol, ana.is_staff, ana.is_superuser, ana.email), ('CLIENTE', False, False, 'ana@correo.com'))
        self.assertNotIn('password', resp.data)

    def test_correo_repetido_y_clave_debil(self):
        self.registrar()
        self.assertIn('email', self.registrar(username='otra', email='ANA@correo.com').data['campos'])
        self.assertIn('password', self.registrar(username='luis', email='l@x.com', password='123').data['campos'])

    def test_token_y_renovacion(self):
        self.registrar()
        resp = self.api.post('/api/v1/auth/token/', {'username': 'ana', 'password': 'Una-clave-larga-2026'}, format='json')
        self.assertEqual(resp.status_code, 200)
        acceso, renovar = resp.data['access'], resp.data['refresh']
        self.assertEqual(self.api.get('/api/v1/auth/yo/').status_code, 401)
        self.api.credentials(HTTP_AUTHORIZATION=f'Bearer {acceso}')
        resp = self.api.get('/api/v1/auth/yo/')
        self.assertEqual((resp.data['username'], resp.data['rol']), ('ana', 'CLIENTE'))
        resp = self.api.patch('/api/v1/auth/yo/', {'rol': 'ADMINISTRADOR', 'first_name': 'Ana'}, format='json')
        self.assertEqual((resp.data['rol'], resp.data['first_name']), ('CLIENTE', 'Ana'))
        self.api.credentials()
        resp = self.api.post('/api/v1/auth/token/renovar/', {'refresh': renovar}, format='json')
        self.assertIn('access', resp.data)

    def test_clave_incorrecta(self):
        self.registrar()
        resp = self.api.post('/api/v1/auth/token/', {'username': 'ana', 'password': 'otra'}, format='json')
        self.assertEqual(resp.status_code, 401)


class GruposPorRolTests(TestCase):
    def test_el_rol_define_el_grupo(self):
        u = Usuario.objects.create_user('pepe', password='x', rol='VENDEDOR')
        self.assertEqual([g.name for g in u.groups.all()], ['Vendedores'])
        u.rol = 'ADMINISTRADOR'
        u.save()
        self.assertEqual([g.name for g in u.groups.all()], ['Administradores'])
        u.rol = 'CLIENTE'
        u.save()
        self.assertFalse(u.groups.exists())

    def test_permisos_del_vendedor(self):
        u = Usuario.objects.create_user('pepe', password='x', rol='VENDEDOR', is_staff=True)
        self.assertTrue(u.has_perm('productos.add_venta'))
        self.assertTrue(u.has_perm('productos.add_turnocaja'))
        self.assertTrue(u.has_perm('productos.view_variacion'))
        self.assertFalse(u.has_perm('productos.change_variacion'))
        self.assertFalse(u.has_perm('productos.view_compra'))
        self.assertFalse(u.has_perm('productos.add_movimientoinventario'))
        self.assertTrue(Group.objects.get(name='Administradores').permissions.filter(codename='change_compra').exists())

    def test_vendedor_no_ve_costos_en_el_admin(self):
        from productos.tests.factories import crear_variacion

        v = crear_variacion()
        u = Usuario.objects.create_user('pepe', password='x', rol='VENDEDOR', is_staff=True)
        self.client.force_login(u)
        lista = self.client.get('/admin/productos/variacion/')
        self.assertEqual(lista.status_code, 200)
        self.assertContains(lista, v.sku)
        self.assertNotContains(lista, 'Costo')
        detalle = self.client.get(f'/admin/productos/variacion/{v.pk}/change/')
        self.assertEqual(detalle.status_code, 200)
        self.assertNotContains(detalle, 'precio_compra')
        self.assertNotContains(detalle, 'Costo')


class DocumentacionTests(TestCase):
    def test_esquema_y_swagger_publicos(self):
        api = APIClient()
        resp = api.get('/api/v1/esquema/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'/api/v1/pedidos/', resp.content)
        self.assertEqual(api.get('/api/v1/docs/').status_code, 200)

    def test_editar_sin_cambiar_el_nombre(self):
        """Regresión: al editar, el registro no debe chocar consigo mismo en las restricciones."""
        from productos.models import Color

        admin = Usuario.objects.create_user('jefe', password='x', rol='ADMINISTRADOR')
        color = Color.objects.create(nombre='Rojo', codigo_hex='#FF0000')
        api = APIClient()
        api.force_authenticate(admin)
        resp = api.put(f'/api/v1/colores/{color.pk}/', {'nombre': 'Rojo', 'codigo_hex': '#FF0000'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
