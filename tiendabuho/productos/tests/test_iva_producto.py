"""
Etapa 1 del front: precio con el % de ganancia, IVA por producto (solo lo decide
el administrador) y productos sin talla ni color.
"""
from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from productos.models import (
    Color, ConfiguracionSistema, DetalleVenta, HistorialPrecio, Producto, Talla, Variacion, Venta,
)
from productos.models.variacion import OPCION_UNICA

from .factories import (
    abrir_turno, crear_admin, crear_cliente, crear_descuento, crear_producto, crear_usuario,
    crear_variacion, crear_vendedor, crear_venta, pagar,
)

PEDIDO = {'nombre_cliente': 'Ana', 'email_cliente': 'ana@example.com', 'telefono_cliente': '300'}


def vender(variacion, cantidad=1):
    """Venta en tienda pagada con una línea. Devuelve el detalle."""
    venta = crear_venta()
    detalle = DetalleVenta.objects.create(venta=venta, variacion=variacion, cantidad=cantidad)
    pagar(venta)
    detalle.refresh_from_db()
    return detalle


class PrecioConPorcentajeTests(TestCase):
    def test_costo_y_porcentaje_dan_el_precio_sin_iva(self):
        v = crear_variacion()  # costo 70.000, 30 %
        self.assertEqual(v.precio_venta_sin_iva, Decimal('100000.00'))
        self.assertEqual(v.precio_final, Decimal('119000.00'))

    def test_sin_porcentaje_toma_el_margen_de_la_configuracion(self):
        ConfiguracionSistema.objects.create(margen_default=Decimal('25'))
        v = Variacion.objects.create(
            producto=crear_producto(), color=Color.objects.create(nombre="Azul", codigo_hex="#0000FF"),
            talla=Talla.objects.create(nombre="M"), precio_compra=Decimal('75000'),
        )
        self.assertEqual(v.porcentaje_ganancia, Decimal('25.00'))
        self.assertEqual(v.precio_venta_sin_iva, Decimal('100000.00'))

    def test_margen_real_con_el_costo_por_unidad_vendida(self):
        # Precio sin IVA 100.000; costo promedio 70.000 + fijos 0 -> margen 30 %
        v = crear_variacion()
        self.assertEqual(v.margen_real_porcentaje, Decimal('30.00'))
        # Si las compras suben el costo promedio, el margen real baja (el precio no cambia)
        Variacion.objects.filter(pk=v.pk).update(costo_promedio=Decimal('80000'))
        v.refresh_from_db()
        self.assertEqual(v.margen_real_porcentaje, Decimal('20.00'))

    def test_las_ventas_anteriores_conservan_su_precio(self):
        v = crear_variacion()
        detalle = vender(v)
        v.porcentaje_ganancia = Decimal('50')
        v.save()
        detalle.refresh_from_db()
        self.assertEqual(detalle.precio_final, Decimal('119000.00'))
        self.assertEqual(Variacion.objects.get().precio_final, Decimal('166600.00'))


class HistorialDeCostoYGananciaTests(TestCase):
    def setUp(self):
        self.v = crear_variacion()
        self.v._usuario_cambio = self.jefe = crear_admin()

    def test_cambio_de_porcentaje(self):
        self.v.porcentaje_ganancia = Decimal('40')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual((h.tipo_cambio, h.usuario), ('venta', self.jefe))
        self.assertEqual((h.porcentaje_ganancia_anterior, h.porcentaje_ganancia_nuevo),
                         (Decimal('30.00'), Decimal('40.00')))

    def test_cambio_de_costo_fijo(self):
        self.v.costo_fijo_unitario = Decimal('5000')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.tipo_cambio, 'ambos')
        self.assertEqual((h.costo_fijo_anterior, h.costo_fijo_nuevo), (Decimal('0.00'), Decimal('5000.00')))

    def test_se_registra_aunque_el_redondeo_deje_igual_el_precio(self):
        self.v.porcentaje_ganancia = Decimal('30.01')  # 100.014 sin IVA -> 119.000 redondeado
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.precio_venta_anterior, h.precio_venta_nuevo)
        self.assertEqual(h.porcentaje_ganancia_nuevo, Decimal('30.01'))


class IvaPorProductoTests(TestCase):
    def test_con_y_sin_iva(self):
        con = vender(crear_variacion(crear_producto("Camisa")))
        sin = vender(crear_variacion(crear_producto("Vela", aplica_iva=False)))
        self.assertEqual((con.precio_final, con.iva_monto, con.iva_porcentaje),
                         (Decimal('119000.00'), Decimal('19000.00'), Decimal('19.00')))
        self.assertEqual((sin.precio_final, sin.iva_monto, sin.iva_porcentaje),
                         (Decimal('100000.00'), Decimal('0.00'), Decimal('0.00')))

    def test_las_variaciones_heredan_la_casilla(self):
        producto = crear_producto(aplica_iva=False)
        v = crear_variacion(producto)
        self.assertFalse(v.aplica_iva)
        self.assertEqual(v.tasa_iva, Decimal('0.00'))

    def test_tarifa_por_defecto_de_la_configuracion_y_editable(self):
        ConfiguracionSistema.objects.create(iva_porcentaje=Decimal('19'))
        v = Variacion.objects.create(
            producto=crear_producto(), color=Color.objects.create(nombre="Azul", codigo_hex="#0000FF"),
            talla=Talla.objects.create(nombre="M"), precio_compra=Decimal('70000'),
            porcentaje_ganancia=Decimal('30'),
        )
        self.assertEqual(v.iva_porcentaje, Decimal('19.00'))
        v.iva_porcentaje = Decimal('5')  # Una referencia con otra tarifa
        v.save()
        self.assertEqual(v.precio_final, Decimal('105000.00'))

    def test_cambiar_la_casilla_recalcula_y_no_altera_ventas_pasadas(self):
        producto = crear_producto()
        v = crear_variacion(producto)
        detalle = vender(v)
        producto._usuario_cambio = jefe = crear_admin()
        producto.aplica_iva = False
        producto.save()
        self.assertEqual(Variacion.objects.get().precio_final, Decimal('100000.00'))
        h = HistorialPrecio.objects.get()
        self.assertEqual((h.tipo_cambio, h.usuario, h.precio_venta_nuevo), ('venta', jefe, Decimal('100000.00')))
        detalle.refresh_from_db()
        self.assertEqual((detalle.precio_final, detalle.iva_monto), (Decimal('119000.00'), Decimal('19000.00')))


class SoloElAdministradorTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.producto = crear_producto()
        self.v = crear_variacion(self.producto)

    def test_el_vendedor_no_cambia_porcentaje_ni_costo(self):
        self.api.force_authenticate(crear_vendedor())
        for datos in ({'porcentaje_ganancia': '50'}, {'precio_compra': '1'}, {'costo_fijo_unitario': '9'}):
            with self.subTest(datos=datos):
                resp = self.api.patch(f'/api/v1/variaciones/{self.v.pk}/', datos, format='json')
                self.assertEqual(resp.status_code, 403)
        self.v.refresh_from_db()
        self.assertEqual(self.v.porcentaje_ganancia, Decimal('30.00'))

    def test_el_vendedor_no_ve_costos_ni_porcentaje(self):
        self.api.force_authenticate(crear_vendedor())
        datos = self.api.get(f'/api/v1/variaciones/{self.v.pk}/').data
        prohibidos = {'precio_compra', 'costo_fijo_unitario', 'costo_promedio', 'costo_venta_unitario',
                      'porcentaje_ganancia', 'margen_real_porcentaje', 'desglose'}
        self.assertFalse(prohibidos & set(datos))

    def test_solo_el_administrador_cambia_la_casilla(self):
        for usuario in (crear_vendedor(), crear_cliente()):
            with self.subTest(usuario=usuario.rol):
                self.api.force_authenticate(usuario)
                resp = self.api.patch(f'/api/v1/productos/{self.producto.pk}/', {'aplica_iva': False},
                                      format='json')
                self.assertEqual(resp.status_code, 403)
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.aplica_iva)
        self.api.force_authenticate(crear_admin())
        resp = self.api.patch(f'/api/v1/productos/{self.producto.pk}/', {'aplica_iva': False}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(Variacion.objects.get().precio_final, Decimal('100000.00'))

    def test_la_casilla_llega_marcada_aunque_no_se_envie(self):
        self.api.force_authenticate(crear_admin())
        for formato in ('json', 'multipart'):
            with self.subTest(formato=formato):
                resp = self.api.post('/api/v1/productos/', {'nombre': f'Nuevo {formato}'}, format=formato)
                self.assertEqual(resp.status_code, 201, resp.data)
                self.assertTrue(resp.data['aplica_iva'])

    def test_la_variacion_no_cambia_la_casilla(self):
        self.api.force_authenticate(crear_admin())
        resp = self.api.patch(f'/api/v1/variaciones/{self.v.pk}/', {'aplica_iva': False}, format='json')
        self.assertTrue(resp.data['aplica_iva'])  # Solo lectura: se cambia en el producto

    def test_el_vendedor_no_cambia_la_casilla_desde_el_panel(self):
        self.client.force_login(crear_usuario("caja", staff=True, rol='VENDEDOR'))
        url = reverse('admin:productos_producto_change', args=[self.producto.pk])
        resp = self.client.post(url, {'nombre': self.producto.nombre, 'aplica_iva': ''})
        self.assertEqual(resp.status_code, 403)
        self.producto.refresh_from_db()
        self.assertTrue(self.producto.aplica_iva)

    def test_lo_publico_muestra_precio_final_y_descuento(self):
        self.v.descuento_aplicado = crear_descuento(valor="20")
        self.v.save()
        v = self.api.get(f'/api/v1/productos/{self.producto.pk}/').data['variaciones'][0]
        self.assertEqual(v['precio_final'], '95200.00')            # (100.000 - 20 %) + IVA
        self.assertEqual(v['precio_antes_descuento'], '119000.00')  # Para el precio tachado
        self.assertEqual(v['descuento']['valor'], '20.00')
        prohibidos = {'precio_compra', 'costo_promedio', 'costo_venta_unitario', 'porcentaje_ganancia',
                      'margen_real_porcentaje', 'desglose', 'costo_fijo_unitario', 'aplica_iva',
                      'iva_porcentaje'}
        self.assertFalse(prohibidos & set(v))


class CamposDeIvaRechazadosTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.v = crear_variacion(stock=5)

    def assertRechazado(self, resp, campo):
        self.assertEqual(resp.status_code, 400, resp.data)
        self.assertIn("El IVA lo define el administrador", resp.data['detail'])
        self.assertIn(campo, resp.data['campos'])

    def test_pedido_en_linea(self):
        casos = [
            ('aplica_iva', dict(PEDIDO, aplica_iva=False, productos=[{'variacion': self.v.pk, 'cantidad': 1}])),
            ('iva', dict(PEDIDO, productos=[{'variacion': self.v.pk, 'cantidad': 1, 'iva': 0}])),
            ('iva_porcentaje', dict(PEDIDO, iva_porcentaje='0', productos=[{'variacion': self.v.pk, 'cantidad': 1}])),
            ('impuestos', dict(PEDIDO, impuestos=[], productos=[{'variacion': self.v.pk, 'cantidad': 1}])),
        ]
        for campo, datos in casos:
            with self.subTest(campo=campo):
                self.assertRechazado(self.api.post('/api/v1/pedidos/', datos, format='json'), campo)
        self.assertFalse(Venta.objects.exists())

    def test_venta_en_caja_y_pagos(self):
        vendedor = crear_vendedor()
        abrir_turno(vendedor)
        self.api.force_authenticate(vendedor)
        resp = self.api.post('/api/v1/ventas/', {'nombre_cliente': 'Luis', 'iva_porcentaje': '0'}, format='json')
        self.assertRechazado(resp, 'iva_porcentaje')
        self.assertFalse(Venta.objects.exists())

        venta = self.api.post('/api/v1/ventas/', {'nombre_cliente': 'Luis'}, format='json').data
        url = f"/api/v1/ventas/{venta['id']}/productos/"
        self.assertRechazado(self.api.post(url, {'variacion': self.v.pk, 'cantidad': 1, 'aplica_iva': False},
                                           format='json'), 'aplica_iva')
        venta = self.api.post(url, {'variacion': self.v.pk, 'cantidad': 1}, format='json').data
        detalle = venta['detalles'][0]['id']
        self.assertRechazado(self.api.patch(f"{url}{detalle}/", {'cantidad': 2, 'iva': 0}, format='json'), 'iva')
        resp = self.api.post(f"/api/v1/ventas/{venta['id']}/pagos/",
                             {'metodo': 'EFECTIVO', 'monto': venta['total_venta'], 'total_iva': '0'}, format='json')
        self.assertRechazado(resp, 'total_iva')
        self.assertEqual(Venta.objects.get().total_iva, Decimal('19000.00'))


class ProductosSinOpcionesTests(TestCase):
    def setUp(self):
        self.api = APIClient()

    def test_la_migracion_creo_color_y_talla_unica(self):
        self.assertEqual(Color.objects.get(nombre=OPCION_UNICA).codigo_hex, '#9E9E9E')
        self.assertTrue(Talla.objects.filter(nombre=OPCION_UNICA).exists())

    def test_tiene_opciones(self):
        vela = crear_producto("Vela")
        crear_variacion(vela, color=OPCION_UNICA, talla=OPCION_UNICA)
        camisa = crear_producto("Camisa")
        crear_variacion(camisa, color=OPCION_UNICA, talla=OPCION_UNICA)
        crear_variacion(camisa, color="Rojo", talla="M")
        datos = {p['nombre']: p['tiene_opciones'] for p in self.api.get('/api/v1/productos/').data['results']}
        self.assertEqual(datos, {'Vela': False, 'Camisa': True})
        self.assertFalse(self.api.get(f'/api/v1/productos/{vela.pk}/').data['tiene_opciones'])

    def test_se_crea_y_se_vende_sin_elegir_talla_ni_color(self):
        vela = crear_producto("Vela", aplica_iva=False)
        v = crear_variacion(vela, color=OPCION_UNICA, talla=OPCION_UNICA, precio_compra="17500", stock=3)
        resp = self.api.post('/api/v1/pedidos/', dict(PEDIDO, productos=[{'variacion': v.pk, 'cantidad': 2}]),
                             format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data['total_venta'], '50000.00')  # 2 x 25.000, sin IVA


class MigracionIvaPorProductoTests(TransactionTestCase):
    """0018-0021: los precios no cambian y cada producto queda con el IVA que cobraba."""
    ANTES = [('productos', '0017_caja_por_turno')]
    DESPUES = [('productos', '0021_iva_por_producto')]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.ANTES)
        apps = executor.loader.project_state(self.ANTES).apps
        Producto_ = apps.get_model('productos', 'Producto')
        Color_ = apps.get_model('productos', 'Color')
        Talla_ = apps.get_model('productos', 'Talla')
        Variacion_ = apps.get_model('productos', 'Variacion')
        color = Color_.objects.create(nombre='Rojo', codigo_hex='#FF0000')
        talla = Talla_.objects.create(nombre='M')
        self.con_iva = Producto_.objects.create(nombre='Camisa').pk
        self.sin_iva = Producto_.objects.create(nombre='Libro').pk
        self.vacio = Producto_.objects.create(nombre='Sin variaciones').pk
        self.variaciones = [
            Variacion_.objects.create(
                producto_id=producto, color=color, talla=talla, sku=f'SKU-{producto}',
                precio_compra=Decimal('70000'), costo_fijo_unitario=Decimal('0'),
                porcentaje_ganancia=Decimal('30'), iva_porcentaje=Decimal(iva),
            ).pk
            for producto, iva in ((self.con_iva, '19'), (self.sin_iva, '0'))
        ]
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.DESPUES)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_cada_producto_queda_con_el_iva_que_cobraba(self):
        executor = MigrationExecutor(connection)
        Producto_ = executor.loader.project_state(self.DESPUES).apps.get_model('productos', 'Producto')
        iva = dict(Producto_.objects.values_list('pk', 'aplica_iva'))
        self.assertEqual((iva[self.con_iva], iva[self.sin_iva], iva[self.vacio]), (True, False, True))

    def test_ningun_precio_cambia(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        precios = [Variacion.objects.get(pk=pk).precio_final_calculado for pk in self.variaciones]
        self.assertEqual(precios, [Decimal('119000.00'), Decimal('100000.00')])
        self.assertFalse(Producto.objects.get(pk=self.sin_iva).aplica_iva)

    def test_es_reversible(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([('productos', '0020_color_talla_unica')])
        Variacion_ = executor.loader.project_state([('productos', '0020_color_talla_unica')]).apps.get_model(
            'productos', 'Variacion')
        v = Variacion_.objects.get(pk=self.variaciones[0])
        self.assertEqual((v.precio_lista, v.aplica_iva), (Decimal('100000.00'), True))
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.ANTES)
