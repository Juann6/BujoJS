from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase

from productos.models import HistorialPrecio, Venta
from usuarios.models import Usuario


class UsuarioTests(TestCase):
    def test_auth_user_model_es_el_usuario_propio(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "usuarios.Usuario")
        self.assertIs(get_user_model(), Usuario)

    def test_rol_por_defecto_es_cliente(self):
        u = Usuario.objects.create_user(username="ana", password="clave-segura-123")
        self.assertEqual(u.rol, Usuario.Rol.CLIENTE)
        self.assertTrue(u.es_cliente)
        self.assertFalse(u.es_administrador)

    def test_superusuario_es_administrador(self):
        u = Usuario.objects.create_superuser(username="jefe", password="clave-segura-123")
        self.assertEqual(u.rol, Usuario.Rol.ADMINISTRADOR)
        self.assertTrue(u.is_superuser and u.is_staff)

    def test_se_puede_crear_un_vendedor(self):
        u = Usuario.objects.create_user(
            username="vendedor", password="clave-segura-123", rol=Usuario.Rol.VENDEDOR
        )
        self.assertTrue(u.es_vendedor)

    def test_la_contrasena_se_guarda_cifrada(self):
        u = Usuario.objects.create_user(username="ana", password="clave-segura-123")
        self.assertNotEqual(u.password, "clave-segura-123")
        self.assertTrue(u.check_password("clave-segura-123"))

    def test_ventas_e_historial_apuntan_al_usuario_propio(self):
        self.assertIs(Venta._meta.get_field("vendedor").related_model, Usuario)
        self.assertIs(HistorialPrecio._meta.get_field("usuario").related_model, Usuario)


class AdminUsuarioTests(TestCase):
    def test_el_admin_de_usuarios_carga(self):
        admin = Usuario.objects.create_superuser(username="jefe", password="clave-segura-123")
        self.client.force_login(admin)
        resp = self.client.get("/admin/usuarios/usuario/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "jefe")
