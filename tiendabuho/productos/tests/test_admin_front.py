"""Lo que el front de administración necesita leer: estado del producto y nombres de la variación."""
from django.core.cache import cache
from rest_framework.test import APIClient

from .factories import crear_admin, crear_producto, crear_variacion, crear_vendedor
from .test_api_catalogo import BaseApi


class ProductoParaAdministradorTests(BaseApi):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.oculto = crear_producto("Oculto", activo=False, aplica_iva=False)
        crear_variacion(self.oculto, stock=3)
        self.visible = crear_producto("Visible")
        crear_variacion(self.visible, stock=3)

    def test_el_administrador_ve_activo_y_aplica_iva(self):
        api = self.como(crear_admin())
        lista = {p['nombre']: p for p in api.get('/api/v1/productos/').data['results']}
        self.assertEqual((lista['Oculto']['activo'], lista['Oculto']['aplica_iva']), (False, False))
        self.assertEqual((lista['Visible']['activo'], lista['Visible']['aplica_iva']), (True, True))
        detalle = api.get(f'/api/v1/productos/{self.oculto.pk}/').data
        self.assertEqual((detalle['activo'], detalle['aplica_iva']), (False, False))

    def test_el_publico_y_el_vendedor_no_los_reciben(self):
        vendedor = APIClient()
        vendedor.force_authenticate(crear_vendedor())
        for api in (APIClient(), vendedor):
            for producto in api.get('/api/v1/productos/').data['results']:
                self.assertNotIn('activo', producto)
                self.assertNotIn('aplica_iva', producto)
            detalle = api.get(f'/api/v1/productos/{self.visible.pk}/').data
            self.assertNotIn('aplica_iva', detalle)


class VariacionParaAdministradorTests(BaseApi):
    def test_trae_los_nombres_de_producto_color_y_talla(self):
        v = crear_variacion(crear_producto("Buzo Flor"), color="Beige", talla="M", stock=2)
        api = self.como(crear_admin())
        for datos in (api.get(f'/api/v1/variaciones/{v.pk}/').data,
                      api.get(f'/api/v1/variaciones/por-codigo/{v.sku}/').data,
                      api.get('/api/v1/variaciones/', {'producto': v.producto_id}).data['results'][0]):
            self.assertEqual(
                (datos['producto'], datos['producto_nombre'], datos['color_nombre'], datos['talla_nombre']),
                (v.producto_id, "Buzo Flor", "Beige", "M"),
            )
