"""API de catálogo: respuesta pública sin costos, filtros, búsqueda, paginación, N+1 y permisos."""
import io
import json
import shutil
import tempfile

from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from PIL import Image
from rest_framework.test import APIClient

from productos.models import Categoria, Color, DetalleVenta, ImagenProducto, Talla, Variacion

from .factories import (
    crear_admin, crear_cliente, crear_descuento, crear_pedido_online, crear_producto, crear_variacion,
    crear_vendedor,
)

PALABRAS_DE_COSTO = ('precio_compra', 'costo', 'margen', 'ganancia', 'markup')


def png():
    archivo = io.BytesIO()
    Image.new('RGB', (2, 2), 'red').save(archivo, 'PNG')
    archivo.name = 'foto.png'
    archivo.seek(0)
    return archivo


class BaseApi(TestCase):
    def setUp(self):
        self.api = APIClient()

    def como(self, usuario):
        self.api.force_authenticate(usuario)
        return self.api


class CatalogoPublicoTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.camisa = crear_producto("Camisa")
        self.v = crear_variacion(self.camisa, stock=5)  # 119.000
        crear_variacion(self.camisa, talla="L", precio_compra="35000", stock=0)  # 59.500, agotada
        crear_producto("Oculto", activo=False)

    def test_sin_sesion_ve_solo_activos(self):
        resp = self.api.get('/api/v1/productos/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([p['nombre'] for p in resp.data['results']], ['Camisa'])
        p = resp.data['results'][0]
        self.assertEqual(p['precio_desde'], '119000.00')  # La más barata con unidades (texto, como todo monto)
        self.assertTrue(p['disponible'])

    def test_sin_costos_ni_margenes(self):
        for url in ('/api/v1/productos/', f'/api/v1/productos/{self.camisa.pk}/'):
            texto = json.dumps(self.api.get(url).data, default=str)
            for palabra in PALABRAS_DE_COSTO:
                self.assertNotIn(palabra, texto, (url, palabra))

    def test_detalle_con_descripcion_imagenes_y_variaciones(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=2)  # Aparta 2
        resp = self.api.get(f'/api/v1/productos/{self.camisa.pk}/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('descripcion', resp.data)
        self.assertEqual(resp.data['imagenes'], [])
        variaciones = {v['talla']['nombre']: v for v in resp.data['variaciones']}
        self.assertEqual(variaciones['M']['disponibles'], 3)  # 5 - 2 apartadas
        self.assertEqual(variaciones['M']['precio_final'], '119000.00')
        self.assertEqual(variaciones['L']['disponibles'], 0)
        self.assertEqual(variaciones['M']['sku'], self.v.sku)

    def test_descuento_vigente_en_el_precio(self):
        self.v.descuento_aplicado = crear_descuento(valor="20")
        self.v.save()
        resp = self.api.get(f'/api/v1/productos/{self.camisa.pk}/')
        m = next(v for v in resp.data['variaciones'] if v['talla']['nombre'] == 'M')
        self.assertEqual(m['precio_final'], '95200.00')
        self.assertEqual(m['descuento']['tipo'], 'PORCENTAJE')

    def test_inactivo_no_se_ve_en_detalle(self):
        oculto = crear_producto("Oculto 2", activo=False)
        self.assertEqual(self.api.get(f'/api/v1/productos/{oculto.pk}/').status_code, 404)

    def test_paginacion(self):
        for i in range(3):
            crear_variacion(crear_producto(f"Extra {i}"))
        resp = self.api.get('/api/v1/productos/', {'tamano': 2, 'pagina': 2})
        self.assertEqual(resp.data['count'], 4)
        self.assertEqual(len(resp.data['results']), 2)


class FiltrosTests(BaseApi):
    def setUp(self):
        super().setUp()
        ropa = Categoria.objects.create(nombre="Camisetas", slug="camisetas")
        otra = Categoria.objects.create(nombre="Pantalones", slug="pantalones")
        self.a = crear_producto("Camiseta azul", categoria=ropa)
        crear_variacion(self.a, color="Azul", talla="M", precio_compra="70000")   # 119.000
        crear_variacion(self.a, color="Azul", talla="S", precio_compra="35000")   # 59.500
        self.b = crear_producto("Pantalón", categoria=otra)
        crear_variacion(self.b, color="Negro", talla="M", precio_compra="20000", stock=0)  # 34.000

    def nombres(self, **params):
        resp = self.api.get('/api/v1/productos/', params)
        self.assertEqual(resp.status_code, 200, resp.data)
        return sorted(p['nombre'] for p in resp.data['results'])

    def test_por_categoria(self):
        self.assertEqual(self.nombres(categoria_slug='pantalones'), ['Pantalón'])
        self.assertEqual(self.nombres(categoria=self.a.categoria_id), ['Camiseta azul'])

    def test_talla_y_precio_en_la_misma_variacion(self):
        m = Talla.objects.get(nombre="M").pk
        # La camiseta M cuesta 119.000; su versión de 59.500 es talla S
        self.assertEqual(self.nombres(talla=m, precio_max=60000), ['Pantalón'])
        self.assertEqual(self.nombres(talla=m, precio_min=100000), ['Camiseta azul'])

    def test_por_color(self):
        self.assertEqual(self.nombres(color=Color.objects.get(nombre="Negro").pk), ['Pantalón'])

    def test_disponible(self):
        self.assertEqual(self.nombres(disponible='true'), ['Camiseta azul'])

    def test_disponible_descuenta_apartadas(self):
        v = Variacion.objects.get(producto=self.a, talla__nombre="M")
        s = Variacion.objects.get(producto=self.a, talla__nombre="S")
        for variacion in (v, s):
            pedido = crear_pedido_online()
            DetalleVenta.objects.create(venta=pedido, variacion=variacion, cantidad=10)
        self.assertEqual(self.nombres(disponible='true'), [])

    def test_busqueda_y_orden_por_precio(self):
        self.assertEqual(self.nombres(search='pantal'), ['Pantalón'])
        resp = self.api.get('/api/v1/productos/', {'ordering': '-precio'})
        self.assertEqual([p['nombre'] for p in resp.data['results']], ['Camiseta azul', 'Pantalón'])


class SinConsultasNMasUnoTests(BaseApi):
    def contar(self, url):
        with CaptureQueriesContext(connection) as ctx:
            self.assertEqual(self.api.get(url).status_code, 200)
        return len(ctx)

    def test_lista_de_productos_no_crece_con_la_pagina(self):
        crear_variacion(crear_producto("P0"))
        pocas = self.contar('/api/v1/productos/')
        for i in range(1, 8):
            p = crear_producto(f"P{i}")
            crear_variacion(p)
            crear_variacion(p, talla="L")
        self.assertEqual(self.contar('/api/v1/productos/'), pocas)

    def test_lista_de_variaciones_y_ventas_no_crece(self):
        admin = crear_admin()
        self.como(admin)
        crear_variacion(crear_producto("P0"))
        pocas = self.contar('/api/v1/variaciones/')
        for i in range(1, 6):
            crear_variacion(crear_producto(f"P{i}"))
        self.assertEqual(self.contar('/api/v1/variaciones/'), pocas)

        v = Variacion.objects.first()
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=v, cantidad=1)
        pocas = self.contar('/api/v1/ventas/')
        for _ in range(5):
            pedido = crear_pedido_online()
            DetalleVenta.objects.create(venta=pedido, variacion=v, cantidad=1)
        self.assertEqual(self.contar('/api/v1/ventas/'), pocas)


class AdministrarCatalogoTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()
        self.producto = crear_producto()
        self.v = crear_variacion(self.producto)

    def test_solo_el_administrador_cambia_el_catalogo(self):
        datos = {'nombre': 'Nuevo', 'descripcion': '', 'activo': True}
        self.assertEqual(self.api.post('/api/v1/productos/', datos).status_code, 401)
        self.assertEqual(self.como(crear_cliente()).post('/api/v1/productos/', datos).status_code, 403)
        self.assertEqual(self.como(crear_vendedor()).post('/api/v1/productos/', datos).status_code, 403)
        self.assertEqual(self.como(self.admin).post('/api/v1/productos/', datos).status_code, 201)

    def test_admin_ve_productos_inactivos(self):
        crear_producto("Oculto", activo=False)
        resp = self.como(self.admin).get('/api/v1/productos/')
        self.assertIn('Oculto', [p['nombre'] for p in resp.data['results']])

    def datos_variacion(self, **cambios):
        datos = {'producto': self.producto.pk, 'color': self.v.color_id,
                 'talla': Talla.objects.get_or_create(nombre="XL")[0].pk, 'stock': 4, 'precio_compra': '50000',
                 'costo_fijo_unitario': '0', 'porcentaje_ganancia': '30', 'iva_porcentaje': '19'}
        datos.update(cambios)
        return datos

    def test_crear_variacion_con_stock_inicial_y_sku(self):
        resp = self.como(self.admin).post('/api/v1/variaciones/', self.datos_variacion(sku=' cam-xl '))
        self.assertEqual(resp.status_code, 201, resp.data)
        v = Variacion.objects.get(pk=resp.data['id'])
        self.assertEqual((v.sku, v.stock, v.movimientos.count()), ('CAM-XL', 4, 1))
        self.assertEqual(resp.data['precio_final'], '85000.00')

    def test_variacion_validaciones(self):
        api = self.como(self.admin)
        self.v.sku = 'CAM-1'
        self.v.save()
        resp = api.post('/api/v1/variaciones/', self.datos_variacion(sku='cam-1'))
        self.assertIn('sku', resp.data['campos'])
        resp = api.post('/api/v1/variaciones/', self.datos_variacion(precio_compra='-1'))
        self.assertIn('precio_compra', resp.data['campos'])
        resp = api.post('/api/v1/variaciones/', self.datos_variacion(porcentaje_ganancia='100'))
        self.assertIn('porcentaje_ganancia', resp.data['campos'])

    def test_stock_no_se_edita_directamente(self):
        resp = self.como(self.admin).patch(f'/api/v1/variaciones/{self.v.pk}/', {'stock': 99})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_cambio_de_precio_queda_en_el_historial_con_usuario(self):
        self.como(self.admin).patch(f'/api/v1/variaciones/{self.v.pk}/', {'precio_compra': '80000'})
        from productos.models import HistorialPrecio
        historial = HistorialPrecio.objects.get(variacion=self.v)
        self.assertEqual(historial.usuario, self.admin)

    def test_vendedor_consulta_sin_costos_por_codigo_de_barras(self):
        self.v.codigo_barras = '7701234567890'
        self.v.save()
        resp = self.como(crear_vendedor()).get('/api/v1/variaciones/', {'codigo_barras': '7701234567890'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['count'], 1)
        texto = json.dumps(resp.data, default=str)
        for palabra in PALABRAS_DE_COSTO:
            self.assertNotIn(palabra, texto)
        self.assertEqual(self.como(crear_vendedor("v2")).patch(
            f'/api/v1/variaciones/{self.v.pk}/', {'precio_compra': '1'}).status_code, 403)

    def test_cliente_no_ve_variaciones_internas(self):
        self.assertEqual(self.como(crear_cliente()).get('/api/v1/variaciones/').status_code, 403)

    def test_color_repetido_sin_importar_mayusculas(self):
        resp = self.como(self.admin).post('/api/v1/colores/', {'nombre': 'ROJO', 'codigo_hex': '#00FF00'})
        self.assertEqual(resp.status_code, 400)

    def test_borrar_color_en_uso_es_400(self):
        resp = self.como(self.admin).delete(f'/api/v1/colores/{self.v.color_id}/')
        self.assertEqual(resp.status_code, 400)

    def test_descuentos(self):
        api = self.como(self.admin)
        self.assertEqual(api.post('/api/v1/descuentos/', {
            'nombre': 'Mal', 'tipo': 'PORCENTAJE', 'valor': '150'}).status_code, 400)
        resp = api.post('/api/v1/descuentos/', {
            'nombre': 'Fechas', 'tipo': 'FIJO', 'valor': '1000',
            'fecha_inicio': '2026-02-01T00:00:00Z', 'fecha_fin': '2026-01-01T00:00:00Z'})
        self.assertIn('fecha_fin', resp.data['campos'])
        self.assertEqual(self.como(crear_vendedor()).get('/api/v1/descuentos/').status_code, 403)


class ImagenesTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def test_una_sola_principal(self):
        with override_settings(MEDIA_ROOT=self.media):
            producto = crear_producto()
            api = self.como(crear_admin())
            resp = api.post('/api/v1/imagenes/', {'producto': producto.pk, 'imagen': png(), 'principal': True},
                            format='multipart')
            self.assertEqual(resp.status_code, 201, resp.data)
            resp = api.post('/api/v1/imagenes/', {'producto': producto.pk, 'imagen': png(), 'principal': True},
                            format='multipart')
            self.assertEqual(resp.status_code, 400)
            self.assertEqual(ImagenProducto.objects.count(), 1)
            detalle = self.api.get(f'/api/v1/productos/{producto.pk}/')
            self.assertTrue(detalle.data['imagenes'][0]['principal'])
