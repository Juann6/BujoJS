"""Etapa 5 del front: gastos, pago de compras, flujo de caja y estado de resultados."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from productos.finanzas import dia_habil_siguiente, es_dia_habil, fecha_acreditacion
from productos.models import CategoriaGasto, DetalleVenta, Devolucion, Gasto, LineaDevolucion

from .factories import (
    crear_admin, crear_cliente, crear_compra, crear_pedido_online, crear_producto, crear_variacion, crear_vendedor,
    crear_venta, pagar,
)
from .test_api_catalogo import BaseApi


def categoria(nombre):
    return CategoriaGasto.objects.get(nombre=nombre)


def gasto(valor, nombre="Arriendo", fecha=None, **kwargs):
    return Gasto.objects.create(categoria=categoria(nombre), descripcion=f"{nombre} del mes",
                                valor=Decimal(valor), medio_pago='TRANSFERENCIA',
                                fecha=fecha or timezone.localdate(), **kwargs)


class DiasHabilesTests(TestCase):
    def test_fines_de_semana_y_festivos(self):
        self.assertFalse(es_dia_habil(date(2026, 12, 26)))      # sábado
        self.assertFalse(es_dia_habil(date(2026, 12, 25)))      # Navidad
        self.assertFalse(es_dia_habil(date(2026, 1, 12)))       # Reyes Magos (lunes festivo)
        self.assertTrue(es_dia_habil(date(2026, 12, 28)))

    def test_dia_habil_siguiente(self):
        self.assertEqual(dia_habil_siguiente(date(2026, 12, 24)), date(2026, 12, 28))  # salta Navidad y fin de semana
        self.assertEqual(dia_habil_siguiente(date(2026, 3, 2)), date(2026, 3, 3))

    def test_acreditacion_por_metodo(self):
        jueves = date(2026, 12, 24)
        self.assertEqual(fecha_acreditacion('TARJETA', jueves), date(2026, 12, 28))
        self.assertEqual(fecha_acreditacion('PASARELA', jueves), date(2026, 12, 28))  # Wompi
        for metodo in ('EFECTIVO', 'TRANSFERENCIA', 'NEQUI', 'DAVIPLATA', 'QR', 'LLAVE'):
            self.assertEqual(fecha_acreditacion(metodo, jueves), jueves)


class GastosTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()

    def test_categorias_iniciales(self):
        nombres = set(CategoriaGasto.objects.values_list('nombre', flat=True))
        self.assertEqual(len(nombres), 8)
        self.assertTrue(categoria("Nómina").es_nomina)
        self.assertEqual(CategoriaGasto.objects.filter(es_nomina=True).count(), 1)

    def test_nombre_de_categoria_unico_sin_mayusculas(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CategoriaGasto.objects.create(nombre="arriendo")

    def test_crear_y_listar_por_api(self):
        api = self.como(self.admin)
        resp = api.post('/api/v1/gastos/', {
            'fecha': str(timezone.localdate()), 'categoria': categoria("Servicios públicos").pk,
            'descripcion': "Energía", 'valor': '180000', 'medio_pago': 'NEQUI',
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data['categoria_nombre'], "Servicios públicos")
        self.assertEqual(resp.data['registrado_por'], self.admin.username)
        gasto("900000", "Nómina")
        resp = api.get('/api/v1/gastos/', {'categoria': categoria("Nómina").pk})
        self.assertEqual(resp.data['count'], 1)
        self.assertTrue(resp.data['results'][0]['es_nomina'])

    def test_valor_positivo(self):
        resp = self.como(self.admin).post('/api/v1/gastos/', {
            'fecha': str(timezone.localdate()), 'categoria': categoria("Servicios públicos").pk,
            'descripcion': "x", 'valor': '0', 'medio_pago': 'EFECTIVO',
        }, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('valor', resp.data['campos'])

    def test_comprobante(self):
        api = self.como(self.admin)
        datos = {'fecha': str(timezone.localdate()), 'categoria': categoria("Publicidad").pk,
                 'descripcion': "Pauta", 'valor': '50000', 'medio_pago': 'TARJETA'}
        malo = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")
        self.assertEqual(api.post('/api/v1/gastos/', {**datos, 'comprobante': malo}).status_code, 400)
        grande = SimpleUploadedFile("factura.pdf", b"0" * (5 * 1024 * 1024 + 1), content_type="application/pdf")
        self.assertEqual(api.post('/api/v1/gastos/', {**datos, 'comprobante': grande}).status_code, 400)

    def test_categoria_inactiva_no_recibe_gastos(self):
        c = categoria("Otros")
        c.activa = False
        c.save()
        with self.assertRaises(ValidationError):
            Gasto(categoria=c, descripcion="x", valor=1, medio_pago='EFECTIVO', fecha=timezone.localdate()).full_clean()

    def test_se_anula_y_no_se_borra(self):
        g = gasto("100000")
        api = self.como(self.admin)
        self.assertEqual(api.delete(f'/api/v1/gastos/{g.pk}/').status_code, 405)
        self.assertEqual(api.post(f'/api/v1/gastos/{g.pk}/anular/', {}, format='json').status_code, 400)
        resp = api.post(f'/api/v1/gastos/{g.pk}/anular/', {'motivo': "Duplicado"}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        g.refresh_from_db()
        self.assertTrue(g.anulado)
        self.assertEqual(g.anulado_por, self.admin)
        # Un gasto anulado ya no se edita ni se vuelve a anular
        self.assertEqual(api.patch(f'/api/v1/gastos/{g.pk}/', {'valor': '5'}, format='json').status_code, 400)
        self.assertEqual(api.post(f'/api/v1/gastos/{g.pk}/anular/', {'motivo': "x"}, format='json').status_code, 400)
        with self.assertRaises(ValidationError):
            g.delete()
        with self.assertRaises(ValidationError):
            Gasto.objects.all().delete()

    def test_categoria_con_gastos_no_se_borra(self):
        gasto("1000", "Empaques")
        resp = self.como(self.admin).delete(f'/api/v1/categorias-gasto/{categoria("Empaques").pk}/')
        self.assertIn(resp.status_code, (400, 409))
        self.assertTrue(CategoriaGasto.objects.filter(nombre="Empaques").exists())

    def test_solo_administradores(self):
        """La nómina y los demás gastos solo los ve un administrador."""
        gasto("900000", "Nómina")
        for usuario in (None, crear_vendedor(), crear_cliente()):
            api = self.como(usuario) if usuario else self.api
            for ruta in ('/api/v1/gastos/', '/api/v1/categorias-gasto/', '/api/v1/reportes/flujo-caja/',
                         '/api/v1/reportes/estado-resultados/'):
                self.assertIn(api.get(ruta).status_code, (401, 403), ruta)


class PagoComprasTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.admin = crear_admin()
        self.v = crear_variacion(stock=0)

    def test_por_defecto_se_paga_al_recibir(self):
        compra = crear_compra([(self.v, 2, "50000")])
        compra.recibir(self.admin)
        compra.refresh_from_db()
        self.assertEqual(compra.fecha_pago, timezone.localdate())
        self.assertFalse(compra.por_pagar)

    def test_recibir_sin_pagar_y_pagar_despues(self):
        compra = crear_compra([(self.v, 2, "50000")], fecha_limite_pago=timezone.localdate() + timedelta(days=30))
        api = self.como(self.admin)
        resp = api.post(f'/api/v1/compras/{compra.pk}/recibir/', {'pagada': False}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(resp.data['por_pagar'])
        self.assertEqual(api.get('/api/v1/compras/', {'por_pagar': True}).data['count'], 1)

        manana = str(timezone.localdate() + timedelta(days=1))
        resp = api.post(f'/api/v1/compras/{compra.pk}/pagar/', {'medio_pago': 'TRANSFERENCIA', 'fecha_pago': manana},
                        format='json')
        self.assertEqual(resp.status_code, 400)  # No se paga en el futuro
        self.assertEqual(api.post(f'/api/v1/compras/{compra.pk}/pagar/', {}, format='json').status_code, 400)
        resp = api.post(f'/api/v1/compras/{compra.pk}/pagar/', {'medio_pago': 'TRANSFERENCIA'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertFalse(resp.data['por_pagar'])
        self.assertEqual(resp.data['medio_pago'], 'TRANSFERENCIA')
        self.assertEqual(api.post(f'/api/v1/compras/{compra.pk}/pagar/', {'medio_pago': 'EFECTIVO'},
                                  format='json').status_code, 400)  # Ya pagada

    def test_no_se_paga_un_borrador(self):
        compra = crear_compra([(self.v, 1, "50000")])
        with self.assertRaises(ValidationError):
            compra.pagar(self.admin, medio_pago='EFECTIVO')


class ReportesFinancierosTests(BaseApi):
    """
    Hoy:
    - Venta de tienda en efectivo: 2 camisetas = 238.000 (200.000 sin IVA, costo 140.000).
    - Pedido web por Wompi: 1 camiseta = 119.000 (se acredita el día hábil siguiente).
    - Devolución en efectivo de 1 camiseta de la venta de tienda (vuelve al stock).
    - Compra recibida y pagada hoy: 300.000. Otra recibida sin pagar: 80.000.
    - Gastos: arriendo 500.000, nómina 900.000 y uno anulado de 70.000.
    - Retiro de efectivo de la caja: no cuenta.
    """

    def setUp(self):
        super().setUp()
        self.hoy = timezone.localdate()
        self.vendedor = crear_vendedor()
        self.camiseta = crear_variacion(crear_producto("Camiseta"), stock=20)

        tienda = crear_venta(self.vendedor)
        detalle = DetalleVenta.objects.create(venta=tienda, variacion=self.camiseta, cantidad=2)
        tienda = pagar(tienda)
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.camiseta, cantidad=1)
        pagar(pedido)

        dev = Devolucion.objects.create(venta=tienda, motivo="talla", forma_reembolso='REEMBOLSO',
                                        metodo_reembolso='EFECTIVO')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=detalle, cantidad=1)
        dev.confirmar(self.vendedor)

        admin = crear_admin()
        crear_compra([(self.camiseta, 3, "100000")]).recibir(admin, medio_pago='TRANSFERENCIA')
        crear_compra([(self.camiseta, 1, "80000")]).recibir(admin, pagar=False)

        gasto("500000", "Arriendo")
        gasto("900000", "Nómina")
        gasto("70000", "Otros").anular("Error", admin)
        from productos.models import TurnoCaja
        TurnoCaja.abierto_de(self.vendedor).registrar_movimiento('RETIRO', '100000', "Consignación", self.vendedor)
        self.como(admin)

    def test_flujo_de_caja(self):
        acredita_wompi = fecha_acreditacion('PASARELA', self.hoy)
        resp = self.api.get('/api/v1/reportes/flujo-caja/', {'desde': str(self.hoy), 'hasta': str(acredita_wompi)})
        self.assertEqual(resp.status_code, 200, resp.data)
        d = resp.data
        self.assertEqual(d['entradas_por_metodo'], {'EFECTIVO': '238000.00', 'PASARELA': '119000.00'})
        self.assertEqual(d['salidas_por_categoria'], {
            'Arriendo': '500000.00', 'Compras a proveedores': '300000.00', 'Nómina': '900000.00',
            'Reembolsos a clientes': '119000.00',
        })
        self.assertEqual(d['totales'], {'entradas': '357000.00', 'salidas': '1819000.00', 'neto': '-1462000.00'})
        dias = {f['fecha']: f for f in d['dias']}
        self.assertEqual(dias[self.hoy]['entradas'], '238000.00')         # Wompi no entra hoy
        self.assertEqual(dias[acredita_wompi]['entradas'], '119000.00')
        self.assertEqual(d['dias'][-1]['saldo_acumulado'], '-1462000.00')
        self.assertEqual(d['cuentas_por_pagar']['compras'], 1)
        self.assertEqual(d['cuentas_por_pagar']['total'], '80000.00')

    def test_wompi_de_ayer_puede_entrar_hoy(self):
        """Sin el día siguiente en el rango, el pago por Wompi de hoy no aparece."""
        d = self.api.get('/api/v1/reportes/flujo-caja/', {'desde': str(self.hoy), 'hasta': str(self.hoy)}).data
        self.assertEqual(d['entradas_por_metodo'], {'EFECTIVO': '238000.00'})

    def test_rango_maximo(self):
        resp = self.api.get('/api/v1/reportes/flujo-caja/',
                            {'desde': str(self.hoy - timedelta(days=400)), 'hasta': str(self.hoy)})
        self.assertEqual(resp.status_code, 400)

    def test_estado_de_resultados(self):
        resp = self.api.get('/api/v1/reportes/estado-resultados/', {'mes': self.hoy.strftime('%Y-%m')})
        self.assertEqual(resp.status_code, 200, resp.data)
        a = resp.data['actual']
        # Ventas sin IVA: 3 × 100.000 − 100.000 devuelto. Costo: 3 × 70.000 − 70.000 (volvió al stock)
        self.assertEqual((a['ventas_brutas'], a['devoluciones'], a['ventas_netas']),
                         ('300000.00', '100000.00', '200000.00'))
        self.assertEqual((a['costo_ventas'], a['utilidad_bruta'], a['margen_bruto_porcentaje']),
                         ('140000.00', '60000.00', '30.00'))
        self.assertEqual(a['gastos_por_categoria'], [
            {'categoria': 'Arriendo', 'es_nomina': False, 'total': '500000.00'},
            {'categoria': 'Nómina', 'es_nomina': True, 'total': '900000.00'},
        ])
        self.assertEqual((a['total_gastos'], a['utilidad_operacional']), ('1400000.00', '-1340000.00'))
        self.assertEqual(a['ventas_por_categoria'][0]['categoria'], 'Ropa')
        anterior = resp.data['mes_anterior']
        self.assertEqual((anterior['ventas_netas'], anterior['total_gastos']), ('0.00', '0.00'))
        self.assertEqual(anterior['mes'], (self.hoy.replace(day=1) - timedelta(days=1)).strftime('%Y-%m'))

    def test_producto_danado_no_recupera_costo(self):
        tienda = DetalleVenta.objects.filter(venta__canal='TIENDA').get()
        dev = Devolucion.objects.create(venta=tienda.venta, motivo="roto", forma_reembolso='SALDO_A_FAVOR')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=tienda, cantidad=1, reingresa_stock=False)
        dev.confirmar(self.vendedor)
        a = self.api.get('/api/v1/reportes/estado-resultados/').data['actual']
        self.assertEqual((a['ventas_netas'], a['costo_ventas']), ('100000.00', '140000.00'))

    def test_mes_invalido(self):
        self.assertEqual(self.api.get('/api/v1/reportes/estado-resultados/', {'mes': '2026-13'}).status_code, 400)


class AdminFinanzasTests(TestCase):
    def setUp(self):
        self.admin = crear_admin()
        self.admin.is_staff = True
        self.admin.save()
        self.client.force_login(self.admin)

    def test_paginas_de_gastos(self):
        g = gasto("1000")
        for ruta in ('/admin/productos/gasto/', '/admin/productos/gasto/add/', f'/admin/productos/gasto/{g.pk}/change/',
                     '/admin/productos/categoriagasto/'):
            self.assertEqual(self.client.get(ruta).status_code, 200, ruta)

    def test_vendedor_no_ve_gastos(self):
        vendedor = crear_vendedor()
        vendedor.is_staff = True
        vendedor.save()
        self.client.force_login(vendedor)
        self.assertNotEqual(self.client.get('/admin/productos/gasto/').status_code, 200)

    def test_compra_por_pagar_se_paga_desde_el_panel(self):
        compra = crear_compra([(crear_variacion(stock=0), 1, "50000")])
        compra.recibir(self.admin, pagar=False)
        resp = self.client.get(f'/admin/productos/compra/{compra.pk}/change/')
        self.assertContains(resp, "Registrar el pago")
        compra.pagar(self.admin, medio_pago='EFECTIVO')
        self.assertNotContains(self.client.get(f'/admin/productos/compra/{compra.pk}/change/'), "Registrar el pago")
