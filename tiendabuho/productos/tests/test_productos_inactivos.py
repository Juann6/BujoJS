"""Un producto inactivo nunca se vende: ni en la web, ni en la caja, ni desde el panel."""
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from productos.models import DetalleVenta, Producto, Venta

from .factories import (
    abrir_turno, crear_pedido_online, crear_producto, crear_usuario, crear_variacion, crear_vendedor,
    crear_venta,
)
from . import test_admin_ventas
from .test_api_catalogo import BaseApi


class ProductoInactivoApiTests(BaseApi):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.oculto = crear_variacion(crear_producto("Oculto", activo=False), stock=5)
        self.activo = crear_variacion(crear_producto("Visible"), stock=5)
        self.vendedor = crear_vendedor()

    def test_pedido_web_lo_rechaza(self):
        resp = self.api.post('/api/v1/pedidos/', {
            'nombre_cliente': 'Ana', 'email_cliente': 'ana@correo.com', 'telefono_cliente': '300',
            'productos': [{'variacion': self.activo.pk, 'cantidad': 1}, {'variacion': self.oculto.pk, 'cantidad': 1}],
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Oculto', str(resp.data))
        self.assertFalse(Venta.objects.exists())  # No queda un pedido a medias

    def test_venta_en_caja_lo_rechaza(self):
        api = self.como(self.vendedor)
        resp = api.post('/api/v1/ventas/', {'productos': [{'variacion': self.oculto.pk, 'cantidad': 1}]},
                        format='json')
        self.assertEqual(resp.status_code, 400)
        venta = crear_venta(self.vendedor)
        resp = api.post(f'/api/v1/ventas/{venta.pk}/productos/', {'variacion': self.oculto.pk, 'cantidad': 1},
                        format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(DetalleVenta.objects.exists())

    def test_ni_siquiera_el_administrador(self):
        resp = self.como(crear_usuario("jefe", rol='ADMINISTRADOR')).post(
            '/api/v1/ventas/', {'productos': [{'variacion': self.oculto.pk, 'cantidad': 1}]}, format='json')
        self.assertEqual(resp.status_code, 400)


class ProductoInactivoModeloTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion(stock=10)
        self.venta = crear_venta(crear_vendedor())

    def desactivar(self):
        Producto.objects.filter(pk=self.v.producto_id).update(activo=False)

    def test_linea_nueva_rechazada_tambien_en_pedidos(self):
        self.desactivar()
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=crear_pedido_online(), variacion=self.v, cantidad=1)

    def test_si_se_desactiva_despues_no_suma_unidades_pero_se_puede_bajar(self):
        detalle = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        self.desactivar()
        detalle.cantidad = 4
        with self.assertRaises(ValidationError):
            detalle.save()
        detalle.cantidad = 2
        detalle.save()  # Bajar la cantidad sí se permite
        self.assertEqual(DetalleVenta.objects.get(pk=detalle.pk).cantidad, 2)
        detalle.delete()  # Y quitar la línea también


class ProductoInactivoAdminTests(TestCase):
    datos = test_admin_ventas.AdminVentasTests.datos  # Mismo formulario del panel, sin repetir aquellas pruebas

    def setUp(self):
        self.admin = crear_usuario("jefe", superuser=True)
        self.client.force_login(self.admin)
        abrir_turno(self.admin)

    def test_panel_muestra_error_y_no_guarda(self):
        oculto = crear_variacion(crear_producto("Oculto", activo=False), talla="L", stock=5)
        resp = self.client.post(reverse('admin:productos_venta_add'), self.datos(
            detalles=[{'variacion': oculto.pk, 'cantidad': 1}],
        ))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "no está disponible para la venta")
        self.assertFalse(Venta.objects.exists())
