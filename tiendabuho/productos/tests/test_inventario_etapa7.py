"""Etapa 7 del front: variaciones en bloque, códigos de barras, etiquetas y lector."""
from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase
from reportlab.graphics.barcode.code128 import Code128

from productos.etiquetas import formato_precio, generar_pdf
from productos.models import (
    Color, ConfiguracionSistema, DetalleCompra, MovimientoInventario, Talla, Variacion,
)

from .factories import (
    crear_admin, crear_cliente, crear_compra, crear_producto, crear_variacion, crear_vendedor,
)
from .test_api_catalogo import BaseApi


def colores(*nombres):
    return [Color.objects.get_or_create(nombre=n, defaults={'codigo_hex': f'#{i:06d}'})[0].pk
            for i, n in enumerate(nombres)]


def tallas(*nombres):
    return [Talla.objects.get_or_create(nombre=n)[0].pk for n in nombres]


class CodigoBarrasTests(TestCase):
    def test_variacion_nueva_usa_su_sku(self):
        v = crear_variacion()
        v.refresh_from_db()
        self.assertTrue(v.sku.startswith('BUHO-'))
        self.assertEqual(v.codigo_barras, v.sku)

    def test_sku_propio_y_codigo_de_proveedor(self):
        p = crear_producto()
        propio = Variacion.objects.create(producto=p, color=Color.objects.create(nombre="Azul", codigo_hex="#0000FF"),
                                          talla=Talla.objects.create(nombre="S"), sku="bho086")
        self.assertEqual((propio.sku, propio.codigo_barras), ("BHO086", "BHO086"))
        proveedor = Variacion.objects.create(producto=p, color=propio.color, talla=Talla.objects.create(nombre="L"),
                                             codigo_barras="7701234567890")
        proveedor.refresh_from_db()
        self.assertEqual(proveedor.codigo_barras, "7701234567890")  # Se respeta

    def test_borrar_el_codigo_lo_vuelve_a_generar(self):
        v = crear_variacion()
        v.refresh_from_db()
        v.codigo_barras = ''
        v.save()
        v.refresh_from_db()
        self.assertEqual(v.codigo_barras, v.sku)

    def test_codigo_no_puede_ser_el_sku_de_otra(self):
        a = crear_variacion()
        a.refresh_from_db()
        b = crear_variacion(talla="L")
        b.refresh_from_db()
        b.codigo_barras = a.sku.lower()
        with self.assertRaises(ValidationError):
            b.save()
        b.refresh_from_db()
        b.sku = a.codigo_barras
        with self.assertRaises(ValidationError):
            b.full_clean()

    def test_codigo_sin_espacios_ni_tildes(self):
        v = crear_variacion()
        v.refresh_from_db()
        v.codigo_barras = "AÑO 1"
        with self.assertRaises(ValidationError):
            v.full_clean()

    def test_motivo_inventario_inicial(self):
        v = crear_variacion(stock=4)
        self.assertEqual(MovimientoInventario.objects.get(variacion=v).motivo, "Inventario inicial")


class GenerarVariacionesTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()
        self.producto = crear_producto("Buzo")
        self.colores = colores("Negro", "Blanco", "Verde")
        self.tallas = tallas("S", "M", "L", "XL")
        self.url = f'/api/v1/productos/{self.producto.pk}/variaciones/generar/'
        self.datos = {'colores': self.colores, 'tallas': self.tallas, 'costo': '70000', 'stock_inicial': 2}

    def test_crea_12_de_una_vez_y_no_duplica(self):
        api = self.como(self.admin)
        resp = api.post(self.url, self.datos, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(len(resp.data['creadas']), 12)
        self.assertEqual(resp.data['omitidas'], [])
        v = resp.data['creadas'][0]
        self.assertEqual(v['precio_compra'], '70000.00')
        self.assertEqual(v['codigo_barras'], v['sku'])
        self.assertEqual(Variacion.objects.filter(producto=self.producto).count(), 12)
        movimientos = MovimientoInventario.objects.filter(variacion__producto=self.producto)
        self.assertEqual(movimientos.count(), 12)
        self.assertEqual(set(movimientos.values_list('motivo', flat=True)), {"Inventario inicial"})
        self.assertEqual(set(movimientos.values_list('usuario', flat=True)), {self.admin.pk})

        resp = api.post(self.url, self.datos, format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual((len(resp.data['creadas']), len(resp.data['omitidas'])), (0, 12))
        self.assertEqual(Variacion.objects.filter(producto=self.producto).count(), 12)

    def test_vista_previa_coincide(self):
        api = self.como(self.admin)
        crear_variacion(self.producto, color="Negro", talla="S")
        previa = api.post(self.url + '?simular=true', self.datos, format='json')
        self.assertEqual(previa.status_code, 200, previa.data)
        self.assertTrue(previa.data['simulado'])
        self.assertEqual((len(previa.data['crear']), len(previa.data['omitidas'])), (11, 1))
        self.assertEqual(Variacion.objects.filter(producto=self.producto).count(), 1)  # No guardó nada
        real = api.post(self.url, self.datos, format='json')
        self.assertEqual([(v['color'], v['talla']) for v in real.data['creadas']],
                         [(f['color'], f['talla']) for f in previa.data['crear']])
        self.assertEqual(real.data['omitidas'], previa.data['omitidas'])

    def test_margen_por_defecto_e_iva_del_producto(self):
        ConfiguracionSistema.objects.create(margen_default=Decimal('40'))
        sin_iva = crear_producto("Vela", aplica_iva=False)
        resp = self.como(self.admin).post(f'/api/v1/productos/{sin_iva.pk}/variaciones/generar/',
                                          {'colores': self.colores[:1], 'tallas': self.tallas[:1], 'costo': '60000'},
                                          format='json')
        v = resp.data['creadas'][0]
        self.assertEqual(v['porcentaje_ganancia'], '40.00')
        self.assertFalse(v['aplica_iva'])
        self.assertEqual(v['precio_final'], '100000.00')  # 60.000 / (1 − 0,40), sin IVA
        self.assertEqual(v['stock'], 0)

    def test_stock_por_combinacion(self):
        datos = {**self.datos, 'colores': self.colores[:1], 'tallas': self.tallas[:2],
                 'stock_inicial': [{'color': self.colores[0], 'talla': self.tallas[1], 'stock': 5}]}
        resp = self.como(self.admin).post(self.url, datos, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(sorted(v['stock'] for v in resp.data['creadas']), [0, 5])
        datos['stock_inicial'] = [{'color': self.colores[2], 'talla': self.tallas[0], 'stock': 1}]
        self.assertEqual(self.como(self.admin).post(self.url, datos, format='json').status_code, 400)

    def test_si_una_falla_no_se_crea_ninguna(self):
        original = Variacion.full_clean
        llamadas = []

        def falla_la_tercera(variacion, *args, **kwargs):
            llamadas.append(1)
            if len(llamadas) == 3:
                raise ValidationError("Combinación inválida")
            return original(variacion, *args, **kwargs)

        with mock.patch.object(Variacion, 'full_clean', falla_la_tercera):
            resp = self.como(self.admin).post(self.url, self.datos, format='json')
        self.assertEqual(resp.status_code, 400, resp.data)
        self.assertEqual(Variacion.objects.filter(producto=self.producto).count(), 0)
        self.assertFalse(MovimientoInventario.objects.exists())

    def test_solo_administradores(self):
        self.assertEqual(self.como(crear_vendedor()).post(self.url, self.datos, format='json').status_code, 403)


class PorCodigoTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion()
        self.v.refresh_from_db()
        self.proveedor = crear_variacion(talla="L")
        self.proveedor.codigo_barras = "7701234567890"
        self.proveedor.save()

    def test_busca_por_codigo_o_sku_sin_mayusculas(self):
        api = self.como(crear_vendedor())
        resp = api.get(f'/api/v1/variaciones/por-codigo/{self.v.sku.lower()}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data['id'], self.v.pk)
        self.assertNotIn('precio_compra', resp.data)  # El vendedor no ve costos
        resp = api.get('/api/v1/variaciones/por-codigo/7701234567890/')
        self.assertEqual(resp.data['id'], self.proveedor.pk)
        # Su SKU también sirve
        self.assertEqual(api.get(f'/api/v1/variaciones/por-codigo/{self.proveedor.sku}/').data['id'], self.proveedor.pk)

    def test_no_encontrado(self):
        resp = self.como(crear_vendedor()).get('/api/v1/variaciones/por-codigo/NO-EXISTE/')
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data['codigo'], 'codigo_no_encontrado')
        self.assertEqual(resp.data['codigo_leido'], 'NO-EXISTE')

    def test_sku_con_barra(self):
        v = crear_variacion(talla="XL")
        v.sku = "CAM/01"
        v.codigo_barras = None
        v.save()
        self.assertEqual(self.como(crear_admin()).get('/api/v1/variaciones/por-codigo/cam/01/').data['id'], v.pk)

    def test_clientes_no(self):
        self.assertEqual(self.como(crear_cliente()).get(f'/api/v1/variaciones/por-codigo/{self.v.sku}/').status_code, 403)
        self.assertEqual(self.api.logout() or self.api.get(f'/api/v1/variaciones/por-codigo/{self.v.sku}/').status_code, 401)


class EscanearCompraTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()
        self.v = crear_variacion(precio_compra="70000")
        self.v.refresh_from_db()
        self.compra = crear_compra()
        self.url = f'/api/v1/compras/{self.compra.pk}/escanear/'

    def test_tres_escaneos_una_linea_con_3(self):
        api = self.como(self.admin)
        for _ in range(3):
            resp = api.post(self.url, {'codigo': self.v.codigo_barras}, format='json')
            self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['linea']['cantidad'], 3)
        self.assertEqual(resp.data['unidades_totales'], 3)
        self.assertEqual(resp.data['total'], '210000.00')
        self.assertEqual(DetalleCompra.objects.filter(compra=self.compra).count(), 1)

    def test_usa_el_costo_de_la_ultima_compra_recibida(self):
        anterior = crear_compra([(self.v, 1, "65000")])
        anterior.recibir(self.admin)
        resp = self.como(self.admin).post(self.url, {'codigo': self.v.sku, 'cantidad': 2}, format='json')
        self.assertEqual(resp.data['linea']['costo_unitario'], '65000.00')
        self.assertEqual(resp.data['linea']['cantidad'], 2)

    def test_sin_compras_usa_el_precio_de_compra(self):
        resp = self.como(self.admin).post(self.url, {'codigo': self.v.sku}, format='json')
        self.assertEqual(resp.data['linea']['costo_unitario'], '70000.00')

    def test_codigo_desconocido_no_cambia_la_compra(self):
        resp = self.como(self.admin).post(self.url, {'codigo': 'XYZ-999'}, format='json')
        self.assertEqual(resp.status_code, 404)
        self.assertEqual((resp.data['codigo'], resp.data['codigo_leido']), ('codigo_no_encontrado', 'XYZ-999'))
        self.assertFalse(DetalleCompra.objects.filter(compra=self.compra).exists())

    def test_solo_en_borrador(self):
        compra = crear_compra([(self.v, 1, "70000")])
        compra.recibir(self.admin)
        resp = self.como(self.admin).post(f'/api/v1/compras/{compra.pk}/escanear/', {'codigo': self.v.sku}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_producto_inactivo_si_se_puede_comprar(self):
        self.v.producto.activo = False
        self.v.producto.save()
        resp = self.como(self.admin).post(self.url, {'codigo': self.v.sku}, format='json')
        self.assertEqual(resp.status_code, 200)

    def test_solo_administradores(self):
        self.assertEqual(self.como(crear_vendedor()).post(self.url, {'codigo': self.v.sku}, format='json').status_code, 403)


class EtiquetasTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.v = crear_variacion(crear_producto("Buzo flor con capota y bolsillos grandes"))  # 119.000
        self.v.refresh_from_db()

    def test_pdf_para_el_personal(self):
        resp = self.como(crear_vendedor()).post('/api/v1/variaciones/etiquetas/',
                                                [{'variacion': self.v.pk, 'copias': 3}], format='json')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/pdf')
        pdf = resp.content
        self.assertTrue(pdf.startswith(b'%PDF'))
        self.assertEqual(pdf.count(b'/Type /Page\n') + pdf.count(b'/Type /Page '), 3)  # Rollo: 1 por página

    def test_tamano_configurado(self):
        ConfiguracionSistema.objects.create(etiqueta_ancho_mm=Decimal('60'), etiqueta_alto_mm=Decimal('30'))
        pdf = generar_pdf([self.v])
        # 60 × 30 mm = 170,08 × 85,04 puntos
        self.assertIn(b'/MediaBox [ 0 0 170.0787 85.03937 ]', pdf)

    def test_hoja_carta_en_cuadricula(self):
        ConfiguracionSistema.objects.create(etiqueta_formato='HOJA')
        pdf = generar_pdf([self.v] * 50)  # 50 × 25 mm en carta: 4 columnas × 10 filas = 40 por hoja
        self.assertIn(b'/MediaBox [ 0 0 612 792 ]', pdf)
        self.assertEqual(pdf.count(b'/Type /Page\n') + pdf.count(b'/Type /Page '), 2)

    def test_etiqueta_muy_pequena(self):
        ConfiguracionSistema.objects.create(etiqueta_ancho_mm=Decimal('25'), etiqueta_alto_mm=Decimal('15'))
        resp = self.como(crear_vendedor()).post('/api/v1/variaciones/etiquetas/', [{'variacion': self.v.pk}],
                                                format='json')
        self.assertEqual(resp.status_code, 400)

    def test_el_codigo_impreso_es_el_de_la_variacion(self):
        """El código de barras se arma con el código de la variación, que el lector busca después."""
        barras = Code128(self.v.codigo_barras)
        self.assertEqual(barras.value, self.v.codigo_barras)
        self.assertGreater(barras.width, 0)
        resp = self.como(crear_vendedor()).get(f'/api/v1/variaciones/por-codigo/{barras.value}/')
        self.assertEqual(resp.data['id'], self.v.pk)

    def test_formato_precio(self):
        self.assertEqual(formato_precio(Decimal('119000')), "$119.000")
        self.assertEqual(formato_precio(Decimal('1500.50')), "$1.500,50")

    def test_etiquetas_de_compra_recibida(self):
        admin = crear_admin()
        otra = crear_variacion(talla="L")
        compra = crear_compra([(self.v, 2, "70000"), (otra, 3, "70000")])
        api = self.como(admin)
        self.assertEqual(api.get(f'/api/v1/compras/{compra.pk}/etiquetas/').status_code, 400)  # Aún en borrador
        compra.recibir(admin)
        resp = api.get(f'/api/v1/compras/{compra.pk}/etiquetas/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content.count(b'/Type /Page\n') + resp.content.count(b'/Type /Page '), 5)

    def test_limites(self):
        api = self.como(crear_vendedor())
        self.assertEqual(api.post('/api/v1/variaciones/etiquetas/', [], format='json').status_code, 400)
        muchas = [{'variacion': self.v.pk, 'copias': 500}] * 3
        self.assertEqual(api.post('/api/v1/variaciones/etiquetas/', muchas, format='json').status_code, 400)
        self.assertEqual(self.como(crear_cliente()).post('/api/v1/variaciones/etiquetas/',
                                                         [{'variacion': self.v.pk}], format='json').status_code, 403)
