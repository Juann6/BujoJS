"""Etapa 2 del front: origen de la venta, métodos de pago y descuento manual en caja."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from productos.models import (
    ConfiguracionSistema, DetalleVenta, Devolucion, LineaDevolucion, Pago, TurnoCaja, Venta,
)

from .factories import (
    abrir_turno, crear_admin, crear_cliente, crear_pedido_online, crear_producto, crear_variacion,
    crear_vendedor, crear_venta, pagar, registrar_pago,
)
from .test_api_catalogo import BaseApi


def prenda_120000(stock=10):
    """Producto sin IVA: costo 84.000 con 30 % de ganancia -> 120.000 al cliente."""
    return crear_variacion(crear_producto("Chaqueta", aplica_iva=False), precio_compra="84000", stock=stock)


class OrigenVentaTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.v = crear_variacion(stock=5)  # 119.000

    def test_valores_por_defecto_segun_canal(self):
        self.assertEqual(crear_venta(self.vendedor).origen, 'TIENDA_FISICA')
        self.assertEqual(crear_pedido_online().origen, 'WEB')

    def test_pedido_web_siempre_es_web(self):
        resp = self.api.post('/api/v1/pedidos/', {
            'nombre_cliente': 'Ana', 'email_cliente': 'ana@correo.com', 'telefono_cliente': '300',
            'origen': 'INSTAGRAM', 'productos': [{'variacion': self.v.pk, 'cantidad': 1}],
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data['origen'], 'WEB')

    def test_vendedor_elige_origen_al_crear(self):
        resp = self.como(self.vendedor).post('/api/v1/ventas/', {
            'origen': 'WHATSAPP', 'productos': [{'variacion': self.v.pk, 'cantidad': 1}],
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data['origen'], 'WHATSAPP')

    def test_venta_de_tienda_no_puede_ser_web(self):
        resp = self.como(self.vendedor).post('/api/v1/ventas/', {'origen': 'WEB'}, format='json')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('origen', resp.data['campos'])
        with self.assertRaises(ValidationError):
            Venta(canal='TIENDA', vendedor=self.vendedor, nombre_cliente='x', origen='WEB').full_clean()

    def test_la_base_impide_origen_incoherente(self):
        venta = crear_venta(self.vendedor)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Venta.objects.filter(pk=venta.pk).update(origen='WEB')

    def test_cambiar_origen_en_venta_abierta(self):
        venta = crear_venta(self.vendedor)
        resp = self.como(self.vendedor).patch(f'/api/v1/ventas/{venta.pk}/', {'origen': 'FERIA'}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['origen'], 'FERIA')

    def test_no_cambia_origen_de_venta_pagada_ni_de_pedido(self):
        venta = crear_venta(self.vendedor)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        pagar(venta)
        api = self.como(self.vendedor)
        self.assertEqual(api.patch(f'/api/v1/ventas/{venta.pk}/', {'origen': 'FERIA'}, format='json').status_code, 400)
        pedido = crear_pedido_online()
        self.assertEqual(api.patch(f'/api/v1/ventas/{pedido.pk}/', {'origen': 'FERIA'}, format='json').status_code, 400)
        self.assertEqual(Venta.objects.get(pk=pedido.pk).origen, 'WEB')

    def test_filtro_por_origen(self):
        crear_venta(self.vendedor, origen='INSTAGRAM')
        crear_venta(self.vendedor)
        resp = self.como(self.vendedor).get('/api/v1/ventas/?origen=INSTAGRAM')
        self.assertEqual([v['origen'] for v in resp.data['results']], ['INSTAGRAM'])


class MetodosDePagoTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.v = crear_variacion(stock=10)  # 119.000

    def _cobrar(self, turno, metodo):
        venta = crear_venta(self.vendedor)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        registrar_pago(venta, metodo=metodo).confirmar(self.vendedor)

    def test_turno_separa_cada_metodo_y_solo_el_efectivo_cuenta(self):
        turno = abrir_turno(self.vendedor, "50000")
        for metodo in ('EFECTIVO', 'NEQUI', 'TARJETA', 'DAVIPLATA', 'QR', 'LLAVE'):
            self._cobrar(turno, metodo)
        resumen = TurnoCaja.objects.get(pk=turno.pk).resumen()
        self.assertEqual(resumen['cobros_por_metodo'], {
            m: Decimal('119000.00') for m in ('EFECTIVO', 'NEQUI', 'TARJETA', 'DAVIPLATA', 'QR', 'LLAVE')
        })
        self.assertEqual(resumen['efectivo_esperado'], Decimal('169000.00'))

        resp = self.como(crear_admin()).get('/api/v1/reportes/caja/')
        self.assertEqual(resp.data['turnos'][0]['cobros_por_metodo']['NEQUI'], '119000.00')
        self.assertEqual(resp.data['totales']['cobros_por_metodo']['EFECTIVO'], '119000.00')

    def test_metodos_nuevos_solo_en_tienda(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            registrar_pago(pedido, metodo='NEQUI').full_clean()

    def test_transferencia_es_bancaria(self):
        self.assertEqual(Pago.Metodo.TRANSFERENCIA.label, 'Transferencia bancaria')

    def test_reembolso_por_nequi(self):
        venta = crear_venta(self.vendedor)
        detalle = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        pagar(venta)
        dev = Devolucion.objects.create(venta=venta, motivo="talla", forma_reembolso='REEMBOLSO',
                                        metodo_reembolso='NEQUI')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=detalle, cantidad=1)
        dev.full_clean()
        dev.confirmar(self.vendedor)
        self.assertEqual(Devolucion.objects.get(pk=dev.pk).valor_total, Decimal('119000.00'))


class DescuentoManualTests(BaseApi):
    def setUp(self):
        super().setUp()
        self.vendedor = crear_vendedor()
        self.admin = crear_admin()
        self.venta = crear_venta(self.vendedor)
        self.detalle = DetalleVenta.objects.create(venta=self.venta, variacion=prenda_120000(), cantidad=1)

    def url(self, detalle=None):
        return f'/api/v1/ventas/{self.venta.pk}/productos/{(detalle or self.detalle).pk}/'

    def descontar(self, usuario, monto, motivo="Cliente frecuente", **extra):
        return self.como(usuario).patch(self.url(), {'descuento_manual': monto, 'motivo': motivo, **extra},
                                        format='json')

    def test_vendedor_puede_hasta_el_limite(self):
        resp = self.descontar(self.vendedor, '12000')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['total_venta'], '108000.00')
        linea = resp.data['detalles'][0]
        self.assertEqual((linea['descuento_manual'], linea['descuento_manual_por'], linea['subtotal']),
                         ('12000.00', self.vendedor.username, '108000.00'))

    def test_vendedor_no_puede_pasar_el_limite(self):
        resp = self.descontar(self.vendedor, '20000')
        self.assertEqual(resp.status_code, 403)
        self.assertIn("10 %", resp.data['detail'])
        self.assertEqual(DetalleVenta.objects.get(pk=self.detalle.pk).descuento_manual, 0)

    def test_admin_no_tiene_limite_pero_no_baja_de_cero(self):
        self.assertEqual(self.descontar(self.admin, '20000').status_code, 200)
        self.assertEqual(self.descontar(self.admin, '120000').status_code, 200)
        self.assertEqual(Venta.objects.get(pk=self.venta.pk).total_venta, Decimal('0.00'))
        resp = self.descontar(self.admin, '120000.01')
        self.assertEqual(resp.status_code, 400)

    def test_el_limite_sale_de_la_configuracion(self):
        config = ConfiguracionSistema.obtener_configuracion()
        config.descuento_max_vendedor = Decimal('20')
        config.save()
        self.assertEqual(self.descontar(self.vendedor, '20000').status_code, 200)

    def test_motivo_obligatorio(self):
        resp = self.descontar(self.vendedor, '1000', motivo='')
        self.assertEqual(resp.status_code, 400)
        self.assertIn('motivo', resp.data['campos'])

    def test_cero_quita_el_descuento(self):
        self.descontar(self.vendedor, '5000')
        resp = self.descontar(self.vendedor, '0', motivo='')
        self.assertEqual(resp.status_code, 200)
        linea = resp.data['detalles'][0]
        self.assertEqual((linea['descuento_manual'], linea['descuento_manual_por']), ('0.00', None))

    def test_solo_en_ventas_de_tienda_abiertas(self):
        pagar(self.venta)
        self.assertEqual(self.descontar(self.admin, '1000').status_code, 400)
        pedido = crear_pedido_online()
        detalle = DetalleVenta.objects.create(venta=pedido, variacion=crear_variacion(stock=3), cantidad=1)
        resp = self.como(self.admin).patch(f'/api/v1/ventas/{pedido.pk}/productos/{detalle.pk}/',
                                           {'descuento_manual': '1000', 'motivo': 'x'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_se_suma_al_descuento_automatico_y_reparte_el_iva(self):
        # 119.000 con IVA -> 10 % automático = 107.100 (90.000 + 17.100 de IVA)
        from .factories import crear_descuento
        v = crear_variacion(talla="L", descuento=crear_descuento(valor="10"), stock=5)
        detalle = DetalleVenta.objects.create(venta=self.venta, variacion=v, cantidad=1)
        self.assertEqual(detalle.precio_final, Decimal('107100.00'))
        resp = self.como(self.vendedor).patch(self.url(detalle), {'descuento_manual': '10710', 'motivo': 'x'},
                                              format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        linea = next(d for d in resp.data['detalles'] if d['id'] == detalle.pk)
        # El descuento manual (con IVA) se reparte: 9.000 sin IVA + 1.710 de IVA
        self.assertEqual(linea['descuento_manual_sin_iva'], '9000.00')
        self.assertEqual(linea['subtotal_sin_iva'], '81000.00')
        self.assertEqual(linea['precio_sin_iva_con_descuento'], '81000.00')
        self.assertEqual(linea['subtotal'], '96390.00')
        venta = Venta.objects.get(pk=self.venta.pk)
        self.assertEqual(venta.subtotal + venta.total_iva, venta.total_venta)
        self.assertEqual(venta.total_venta, Decimal('120000.00') + Decimal('96390.00'))

    def test_admin_ve_el_valor_real_sin_iva(self):
        self.descontar(self.vendedor, '12000')
        resp = self.como(self.admin).get(f'/api/v1/ventas/{self.venta.pk}/')
        linea = resp.data['detalles'][0]
        for campo in ('precio_sin_iva', 'precio_sin_iva_con_descuento', 'subtotal_sin_iva', 'costo_unitario'):
            self.assertIn(campo, linea)
        self.assertEqual(linea['precio_sin_iva'], '120000.00')  # Producto sin IVA
        self.assertEqual(linea['precio_sin_iva_con_descuento'], '108000.00')

    def test_cliente_no_ve_motivo_ni_quien(self):
        cliente = crear_cliente()
        pedido = crear_pedido_online(cliente=cliente)
        DetalleVenta.objects.create(venta=pedido, variacion=crear_variacion(stock=3), cantidad=1)
        linea = self.como(cliente).get(f'/api/v1/pedidos/{pedido.pk}/').data['detalles'][0]
        self.assertNotIn('descuento_manual_motivo', linea)
        self.assertNotIn('descuento_manual_por', linea)
        self.assertIn('descuento_manual', linea)

    def test_bajar_la_cantidad_revisa_el_descuento(self):
        self.detalle.variacion.stock = 10
        api = self.como(self.vendedor)
        self.assertEqual(api.patch(self.url(), {'cantidad': 2}, format='json').status_code, 200)
        self.assertEqual(self.descontar(self.vendedor, '24000').status_code, 200)  # 10 % de 240.000
        # Con 1 unidad, 24.000 supera el 10 % de quien lo dio (vendedor)
        self.assertEqual(api.patch(self.url(), {'cantidad': 1}, format='json').status_code, 403)
        self.assertEqual(DetalleVenta.objects.get(pk=self.detalle.pk).cantidad, 2)

    def test_bajar_la_cantidad_con_descuento_del_admin(self):
        self.como(self.vendedor).patch(self.url(), {'cantidad': 2}, format='json')
        self.assertEqual(self.descontar(self.admin, '200000').status_code, 200)
        # El admin no tiene límite, pero la línea no puede quedar en negativo
        resp = self.como(self.vendedor).patch(self.url(), {'cantidad': 1}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_precio_y_campos_de_impuesto_rechazados(self):
        resp = self.como(self.vendedor).patch(self.url(), {'descuento_manual': '100', 'motivo': 'x',
                                                           'iva_porcentaje': '0'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_envia_algo(self):
        self.assertEqual(self.como(self.vendedor).patch(self.url(), {}, format='json').status_code, 400)

    def test_devolucion_reembolsa_lo_pagado(self):
        self.como(self.vendedor).patch(self.url(), {'cantidad': 3}, format='json')
        self.descontar(self.vendedor, '10000')  # 360.000 - 10.000 = 350.000
        venta = pagar(Venta.objects.get(pk=self.venta.pk))
        dev = Devolucion.objects.create(venta=venta, motivo="x", forma_reembolso='REEMBOLSO',
                                        metodo_reembolso='EFECTIVO')
        LineaDevolucion.objects.create(devolucion=dev, detalle_venta=self.detalle, cantidad=1)
        dev.confirmar(self.vendedor)
        # 350.000 / 3 = 116.666,666... -> se reembolsa 116.666,66
        self.assertEqual(Devolucion.objects.get(pk=dev.pk).valor_total, Decimal('116666.66'))

    def test_reporte_muestra_quien_dio_cada_descuento(self):
        self.descontar(self.vendedor, '12000', motivo="Prenda con detalle")
        pagar(Venta.objects.get(pk=self.venta.pk))
        resp = self.como(self.admin).get('/api/v1/reportes/ventas/')
        descuentos = resp.data['descuentos_manuales']
        self.assertEqual((descuentos['cantidad'], descuentos['total']), (1, '12000.00'))
        fila = descuentos['detalle'][0]
        self.assertEqual((fila['dado_por'], fila['motivo'], fila['descuento_manual']),
                         (self.vendedor.username, "Prenda con detalle", '12000.00'))
        self.assertEqual(resp.data['totales']['total_vendido'], '108000.00')
        origen = resp.data['por_origen'][0]
        self.assertEqual((origen['origen'], origen['numero_ventas']), ('TIENDA_FISICA', 1))

        ganancia = self.como(self.admin).get('/api/v1/reportes/ganancia/').data['totales']
        self.assertEqual(ganancia['ingresos_sin_iva'], '108000.00')
        mas = self.como(self.admin).get('/api/v1/reportes/mas-vendidos/').data['resultados'][0]
        self.assertEqual(mas['valor_vendido'], '108000.00')

    def test_el_vendedor_no_lo_cambia_en_el_panel(self):
        from django.contrib.admin.sites import site
        from django.test import RequestFactory
        from productos.admin.venta import DetalleVentaInline
        request = RequestFactory().get('/')
        request.user = self.vendedor
        inline = DetalleVentaInline(Venta, site)
        campos_formulario = set(inline.get_fields(request)) - set(inline.readonly_fields)
        self.assertEqual(campos_formulario, {'variacion', 'cantidad'})
        campos = [f.name for f in DetalleVenta._meta.get_fields() if getattr(f, 'editable', False)]
        for campo in ('descuento_manual', 'descuento_manual_sin_iva', 'descuento_manual_motivo', 'descuento_manual_por'):
            self.assertNotIn(campo, campos)


class EnvioPorZonaTests(BaseApi):
    def setUp(self):
        super().setUp()
        config = ConfiguracionSistema.obtener_configuracion()
        config.costo_envio_fijo = Decimal('10000')
        config.whatsapp_tienda = '+57 300 123 4567'
        config.save()
        self.v = crear_variacion(stock=5)  # 119.000
        self.vendedor = crear_vendedor()

    def crear_pedido(self, tipo_envio='ENVIO'):
        return self.api.post('/api/v1/pedidos/', {
            'nombre_cliente': 'Ana', 'email_cliente': 'ana@correo.com', 'telefono_cliente': '300',
            'tipo_envio': tipo_envio, 'direccion_envio': 'Calle 1', 'ciudad_envio': 'Medellín',
            'productos': [{'variacion': self.v.pk, 'cantidad': 1}],
        }, format='json')

    def test_pedido_con_envio_queda_por_confirmar_con_el_whatsapp(self):
        resp = self.crear_pedido()
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(resp.data['envio_por_confirmar'])
        self.assertIn('+57 300 123 4567', resp.data['mensaje_envio'])
        self.assertEqual(resp.data['costo_envio'], '10000.00')  # Sugerido

    def test_recoger_en_tienda_no_espera_confirmacion(self):
        resp = self.crear_pedido('LOCAL')
        self.assertFalse(resp.data['envio_por_confirmar'])
        self.assertEqual(resp.data['mensaje_envio'], '')

    def test_no_se_paga_hasta_confirmar_el_envio(self):
        venta = Venta.objects.get(pk=self.crear_pedido().data['id'])
        pago = venta.pagos.get()
        with self.assertRaises(ValidationError):
            pago.confirmar()
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, 'PENDIENTE_PAGO')

    def test_personal_confirma_el_costo_y_el_cliente_paga_todo(self):
        venta = Venta.objects.get(pk=self.crear_pedido().data['id'])
        resp = self.como(self.vendedor).post(f'/api/v1/ventas/{venta.pk}/envio/', {'costo_envio': '18000'},
                                             format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual((resp.data['costo_envio'], resp.data['total_venta']), ('18000.00', '137000.00'))
        self.assertFalse(resp.data['envio_por_confirmar'])
        pago = venta.pagos.get()
        self.assertEqual(pago.monto, Decimal('137000.00'))  # El pago pendiente cubre productos + envío
        pago.confirmar()
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, 'PAGADA')

    def test_cliente_no_confirma_el_envio(self):
        venta_id = self.crear_pedido().data['id']
        cliente = crear_cliente()
        resp = self.como(cliente).post(f'/api/v1/ventas/{venta_id}/envio/', {'costo_envio': '0'}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_envio_en_venta_de_tienda(self):
        venta = crear_venta(self.vendedor, tipo_envio='ENVIO', direccion_envio='Calle 1', ciudad_envio='Bello')
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        resp = self.como(self.vendedor).post(f'/api/v1/ventas/{venta.pk}/envio/', {'costo_envio': '7000'},
                                             format='json')
        self.assertEqual(resp.data['total_venta'], '126000.00')

    def test_sin_envio_a_domicilio_no_aplica(self):
        venta = crear_venta(self.vendedor)
        resp = self.como(self.vendedor).post(f'/api/v1/ventas/{venta.pk}/envio/', {'costo_envio': '7000'},
                                             format='json')
        self.assertEqual(resp.status_code, 400)


class MigracionCajaTests(TransactionTestCase):
    ANTES = [('productos', '0021_iva_por_producto')]
    DESPUES = [('productos', '0023_envio_por_zona')]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.ANTES)
        apps = executor.loader.project_state(self.ANTES).apps
        Usuario = apps.get_model('usuarios', 'Usuario')
        Venta_ = apps.get_model('productos', 'Venta')
        vendedor = Usuario.objects.create(username='antiguo')
        self.tienda = Venta_.objects.create(canal='TIENDA', vendedor=vendedor, nombre_cliente='A').pk
        self.online = Venta_.objects.create(canal='ONLINE', nombre_cliente='B', email_cliente='b@b.co',
                                            telefono_cliente='1', tipo_envio='ENVIO', direccion_envio='x',
                                            ciudad_envio='y', costo_envio=Decimal('9000')).pk
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.DESPUES)
        self.apps = executor.loader.project_state(self.DESPUES).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_origen_segun_canal_y_reversible(self):
        origen = dict(self.apps.get_model('productos', 'Venta').objects.values_list('pk', 'origen'))
        self.assertEqual((origen[self.tienda], origen[self.online]), ('TIENDA_FISICA', 'WEB'))
        # Los envíos que ya existían quedan confirmados con su costo: ningún total cambia
        online = self.apps.get_model('productos', 'Venta').objects.get(pk=self.online)
        self.assertEqual((online.costo_envio_confirmado, online.costo_envio_manual), (True, Decimal('9000.00')))
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.ANTES)
        Venta_ = executor.loader.project_state(self.ANTES).apps.get_model('productos', 'Venta')
        self.assertEqual(Venta_.objects.count(), 2)
