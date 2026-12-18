"""Todas las páginas del admin cargan (protege la división de admin.py por modelo)."""
from django.contrib import admin
from django.test import RequestFactory, TestCase
from django.urls import reverse

from productos.models import Color

from .factories import crear_usuario, crear_variacion


class PaginasAdminTests(TestCase):
    def setUp(self):
        self.jefe = crear_usuario("jefe", superuser=True)
        self.client.force_login(self.jefe)
        crear_variacion()

    def test_listas_y_formularios_de_todos_los_modelos(self):
        for modelo, model_admin in admin.site._registry.items():
            meta = modelo._meta
            with self.subTest(modelo=meta.model_name):
                lista = reverse(f'admin:{meta.app_label}_{meta.model_name}_changelist')
                self.assertEqual(self.client.get(lista).status_code, 200)
                request = RequestFactory().get('/')
                request.user = self.jefe
                if model_admin.has_add_permission(request):
                    alta = reverse(f'admin:{meta.app_label}_{meta.model_name}_add')
                    self.assertEqual(self.client.get(alta).status_code, 200)

    def test_accion_crear_colores_comunes(self):
        url = reverse('admin:productos_color_changelist')
        resp = self.client.post(url, {
            'action': 'crear_colores_comunes', '_selected_action': [Color.objects.first().pk],
        }, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(Color.objects.count(), 1)
