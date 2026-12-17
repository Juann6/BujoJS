"""Etapa 3c: devoluciones y cambios sin modificar la venta original, y saldo a favor."""
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from productos.models import (
    ConfiguracionSistema, DetalleVenta, Devolucion, LineaDevolucion, MovimientoInventario, Pago,
    SaldoAFavor, Variacion, Venta,
)

from .factories import (
    abrir_turno, crear_pedido_online, crear_usuario, crear_variacion, crear_venta, pagar, registrar_pago,
)


def recargar(obj):
    return type(obj).objects.get(pk=obj.pk)


class BaseDevolucion(TestCase):
    def setUp(self):
        self.usuario = crear_usuario("cajero", staff=True)
        self.v = crear_variacion(stock=10)  # 119.000 con IVA
        self.venta = crear_venta(self.usuario)
        self.detalle = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        self.venta = pagar(self.venta)  # Stock queda en 7

    def stock(self, v=None):
        return Variacion.objects.get(pk=(v or self.v).pk).stock

    def devolucion(self, lineas=((None, 1, True),), venta=None, **kwargs):
        datos = {'motivo': "No le quedó", 'forma_reembolso': 'REEMBOLSO', 'metodo_reembolso': 'EFECTIVO'}
        datos.update(kwargs)
        d = Devolucion.objects.create(venta=venta or self.venta, registrada_por=self.usuario, **datos)
        for detalle, cantidad, reingresa in lineas:
            LineaDevolucion.objects.create(
                devolucion=d, detalle_venta=detalle or self.detalle, cantidad=cantidad,
                reingresa_stock=reingresa,
            )
        return d


class DevolucionTests(BaseDevolucion):
    def test_devolucion_con_reembolso(self):
        d = self.devolucion()
        self.assertTrue(d.confirmar(self.usuario))
        d = recargar(d)
        self.assertEqual(d.estado, Devolucion.Estado.CONFIRMADA)
        self.assertEqual(d.valor_total, Decimal('119000.00'))
        self.assertEqual((d.forma_reembolso, d.metodo_reembolso), ('REEMBOLSO', 'EFECTIVO'))
        self.assertEqual(d.lineas.get().precio_unitario, Decimal('119000.00'))
        self.assertEqual(self.stock(), 8)
        mov = MovimientoInventario.objects.get(devolucion=d)
        self.assertEqual((mov.tipo, mov.cantidad, mov.usuario), ('DEVOLUCION', 1, self.usuario))

    def test_la_venta_original_no_cambia(self):
        antes = recargar(self.venta)
        self.devolucion(lineas=((None, 3, True),)).confirmar(self.usuario)
        despues = recargar(self.venta)
        for campo in ('estado', 'subtotal', 'total_iva', 'total_venta', 'stock_descontado'):
            self.assertEqual(getattr(despues, campo), getattr(antes, campo), campo)
        self.assertEqual(recargar(self.detalle).cantidad, 3)

    def test_producto_danado_queda_como_ajuste(self):
        d = self.devolucion(lineas=((None, 1, False),))
        d.confirmar(self.usuario)
        self.assertEqual(self.stock(), 7)
        tipos = sorted(MovimientoInventario.objects.filter(devolucion=d).values_list('tipo', 'cantidad'))
        self.assertEqual(tipos, [('AJUSTE', -1), ('DEVOLUCION', 1)])

    def test_se_elige_por_producto(self):
        v2 = crear_variacion(talla="L", stock=5)
        venta = crear_venta(self.usuario)
        d1 = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        d2 = DetalleVenta.objects.create(venta=venta, variacion=v2, cantidad=1)
        venta = pagar(venta)
        self.devolucion(venta=venta, lineas=((d1, 1, True), (d2, 1, False))).confirmar(self.usuario)
        self.assertEqual((self.stock(), self.stock(v2)), (7, 4))

    def test_no_se_devuelve_mas_de_lo_vendido(self):
        self.devolucion(lineas=((None, 2, True),)).confirmar(self.usuario)
        d = self.devolucion(lineas=((None, 2, True),))
        with self.assertRaises(ValidationError) as ctx:
            d.confirmar(self.usuario)
        self.assertIn("máximo 1", " ".join(ctx.exception.messages))
        self.assertEqual(recargar(d).estado, Devolucion.Estado.BORRADOR)
        self.assertEqual(self.stock(), 9)

    def test_confirmar_dos_veces_no_tiene_efecto(self):
        d = self.devolucion()
        d.confirmar(self.usuario)
        self.assertFalse(recargar(d).confirmar(self.usuario))
        self.assertEqual(self.stock(), 8)

    def test_confirmada_no_se_modifica_ni_se_borra(self):
        d = self.devolucion()
        d.confirmar(self.usuario)
        d = recargar(d)
        d.motivo = "otro"
        with self.assertRaises(ValidationError):
            d.save()
        with self.assertRaises(ValidationError):
            d.delete()
        linea = d.lineas.get()
        with self.assertRaises(ValidationError):
            linea.delete()
        with self.assertRaises(ValidationError):
            LineaDevolucion.objects.filter(pk=linea.pk).delete()

    def test_producto_de_otra_venta(self):
        otra = crear_venta(self.usuario)
        detalle_otra = DetalleVenta.objects.create(venta=otra, variacion=self.v, cantidad=1)
        pagar(otra)
        d = self.devolucion(lineas=())
        with self.assertRaises(ValidationError):
            LineaDevolucion(devolucion=d, detalle_venta=detalle_otra, cantidad=1).full_clean()

    def test_sin_productos(self):
        with self.assertRaises(ValidationError):
            self.devolucion(lineas=()).confirmar(self.usuario)

    def test_forma_de_reembolso_obligatoria(self):
        with self.assertRaises(ValidationError) as ctx:
            Devolucion(venta=self.venta, motivo="x").full_clean()
        self.assertIn('forma_reembolso', ctx.exception.message_dict)
        with self.assertRaises(ValidationError) as ctx:
            Devolucion(venta=self.venta, motivo="x", forma_reembolso='REEMBOLSO').full_clean()
        self.assertIn('metodo_reembolso', ctx.exception.message_dict)

    def test_pasarela_solo_reembolsa_pedidos_en_linea(self):
        with self.assertRaises(ValidationError):
            Devolucion(venta=self.venta, motivo="x", forma_reembolso='REEMBOLSO',
                       metodo_reembolso='PASARELA').full_clean()
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        pedido = pagar(pedido)
        Devolucion(venta=pedido, motivo="x", forma_reembolso='REEMBOLSO',
                   metodo_reembolso='PASARELA').full_clean()

    def test_solo_ventas_pagadas(self):
        abierta = crear_venta(self.usuario)
        with self.assertRaises(ValidationError):
            Devolucion(venta=abierta, motivo="x", forma_reembolso='SALDO_A_FAVOR').full_clean()

    def test_venta_con_devolucion_no_se_cancela(self):
        self.devolucion().confirmar(self.usuario)
        with self.assertRaises(ValidationError):
            recargar(self.venta).cancelar("Error", self.usuario)
        self.assertEqual(self.stock(), 8)  # Las unidades no vuelven dos veces


class PlazoTests(BaseDevolucion):
    def vencer(self, dias):
        Venta.objects.filter(pk=self.venta.pk).update(fecha_pago=timezone.now() - timedelta(days=dias))

    def test_dentro_del_plazo(self):
        self.vencer(29)
        self.assertTrue(self.devolucion().confirmar(self.usuario))

    def test_fuera_del_plazo_sin_excepciones(self):
        d = self.devolucion()  # Creada a tiempo, confirmada tarde
        self.vencer(31)
        with self.assertRaises(ValidationError) as ctx:
            recargar(d).confirmar(self.usuario)
        self.assertIn("30 días", " ".join(ctx.exception.messages))
        admin = crear_usuario("jefe", superuser=True)
        with self.assertRaises(ValidationError):
            recargar(d).confirmar(admin)
        with self.assertRaises(ValidationError):
            Devolucion(venta=recargar(self.venta), motivo="x", forma_reembolso='SALDO_A_FAVOR').full_clean()

    def test_plazo_configurable(self):
        ConfiguracionSistema.objects.create(pk=1, dias_devolucion=60)
        self.vencer(45)
        self.assertTrue(self.devolucion().confirmar(self.usuario))


class SaldoAFavorTests(BaseDevolucion):
    def setUp(self):
        super().setUp()
        d = self.devolucion(forma_reembolso='SALDO_A_FAVOR', metodo_reembolso='EFECTIVO')
        d.confirmar(self.usuario)
        self.vale = recargar(d).saldo_a_favor

    def test_crea_un_vale(self):
        self.assertTrue(self.vale.codigo.startswith("SAF-"))
        self.assertEqual((self.vale.monto_inicial, self.vale.saldo), (Decimal('119000.00'),) * 2)
        self.assertEqual(self.vale.nombre_cliente, self.venta.nombre_cliente)
        self.assertEqual(self.vale.devolucion.metodo_reembolso, '')  # No aplica

    def test_pagar_con_el_vale_descuenta_el_saldo(self):
        venta = crear_venta(self.usuario)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=2)  # 238.000
        pago_vale = registrar_pago(venta, monto="119000", metodo='SALDO_A_FAVOR', saldo_a_favor=self.vale)
        pago_vale.confirmar(self.usuario)
        self.assertEqual(recargar(self.vale).saldo, Decimal('0.00'))
        self.assertEqual(recargar(venta).estado, Venta.Estado.ABIERTA)
        registrar_pago(venta, monto="119000").confirmar(self.usuario)
        self.assertEqual(recargar(venta).estado, Venta.Estado.PAGADA)

    def test_no_se_gasta_mas_de_lo_que_tiene(self):
        venta = crear_venta(self.usuario)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=2)
        with self.assertRaises(ValidationError):
            registrar_pago(venta, monto="200000", metodo='SALDO_A_FAVOR', saldo_a_favor=self.vale)
        # Dos pagos pendientes que juntos superan el saldo: el segundo falla al confirmar
        p1 = registrar_pago(venta, monto="100000", metodo='SALDO_A_FAVOR', saldo_a_favor=self.vale)
        p2 = registrar_pago(venta, monto="100000", metodo='SALDO_A_FAVOR', saldo_a_favor=self.vale)
        p1.confirmar(self.usuario)
        with self.assertRaises(ValidationError):
            p2.confirmar(self.usuario)
        self.assertEqual(recargar(p2).estado, Pago.Estado.PENDIENTE)
        self.assertEqual(recargar(self.vale).saldo, Decimal('19000.00'))

    def test_metodo_saldo_exige_vale(self):
        venta = crear_venta(self.usuario)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            registrar_pago(venta, metodo='SALDO_A_FAVOR')
        with self.assertRaises(ValidationError):
            registrar_pago(venta, metodo='EFECTIVO', saldo_a_favor=self.vale)

    def test_reembolsar_el_pago_devuelve_el_saldo_al_vale(self):
        venta = crear_venta(self.usuario)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        pago = registrar_pago(venta, metodo='SALDO_A_FAVOR', saldo_a_favor=self.vale)
        pago.confirmar(self.usuario)
        self.assertEqual(recargar(self.vale).saldo, Decimal('0.00'))
        recargar(venta).cancelar("Se arrepintió", self.usuario)
        pago.marcar_reembolsado(self.usuario)
        self.assertEqual(recargar(self.vale).saldo, Decimal('119000.00'))


class CambioTests(BaseDevolucion):
    def cambio(self, cantidad=1):
        d = self.devolucion(lineas=((None, cantidad, True),), tipo='CAMBIO',
                            forma_reembolso='', metodo_reembolso='')
        d.confirmar(self.usuario)
        return recargar(d)

    def test_crea_venta_nueva_con_credito(self):
        d = self.cambio()
        nueva = d.venta_nueva
        self.assertEqual((nueva.canal, nueva.estado, nueva.vendedor), ('TIENDA', 'ABIERTA', self.usuario))
        self.assertEqual(nueva.nombre_cliente, self.venta.nombre_cliente)
        credito = nueva.pagos.get()
        self.assertEqual((credito.metodo, credito.estado, credito.monto),
                         ('CAMBIO', 'PENDIENTE', Decimal('119000.00')))
        self.assertEqual(self.stock(), 8)
        self.assertIsNone(d.saldo_a_favor)

    def test_producto_mas_barato_no_reembolsa_la_diferencia(self):
        barata = crear_variacion(talla="S", precio_compra="35000", stock=5)  # 59.500
        nueva = self.cambio().venta_nueva
        DetalleVenta.objects.create(venta=nueva, variacion=barata, cantidad=1)
        nueva.pagos.get().confirmar(self.usuario)
        nueva = recargar(nueva)
        self.assertEqual(nueva.estado, Venta.Estado.PAGADA)
        self.assertEqual(nueva.total_venta, Decimal('59500.00'))
        self.assertEqual(self.stock(barata), 4)
        self.assertFalse(SaldoAFavor.objects.exists())

    def test_producto_mas_caro_cobra_la_diferencia(self):
        cara = crear_variacion(talla="XL", precio_compra="140000", stock=5)  # 238.000
        nueva = self.cambio().venta_nueva
        DetalleVenta.objects.create(venta=nueva, variacion=cara, cantidad=1)
        nueva.pagos.get().confirmar(self.usuario)
        self.assertEqual(recargar(nueva).estado, Venta.Estado.ABIERTA)
        self.assertEqual(recargar(nueva).saldo_pendiente, Decimal('119000.00'))
        registrar_pago(nueva, monto="119000").confirmar(self.usuario)
        self.assertEqual(recargar(nueva).estado, Venta.Estado.PAGADA)

    def test_cambio_necesita_usuario(self):
        d = self.devolucion(tipo='CAMBIO', forma_reembolso='', metodo_reembolso='')
        with self.assertRaises(ValidationError):
            d.confirmar()
        self.assertEqual(self.stock(), 7)

    def test_credito_no_se_crea_a_mano_ni_se_rechaza(self):
        venta = crear_venta(self.usuario)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            registrar_pago(venta, metodo='CAMBIO')
        credito = self.cambio().venta_nueva.pagos.get()
        with self.assertRaises(ValidationError):
            credito.rechazar(self.usuario)

    def test_la_venta_del_cambio_no_se_cancela(self):
        nueva = self.cambio().venta_nueva
        with self.assertRaises(ValidationError):
            nueva.cancelar("No quiere nada", self.usuario)


class AdminDevolucionesTests(BaseDevolucion):
    def setUp(self):
        super().setUp()
        self.admin = crear_usuario("jefe", superuser=True)
        self.client.force_login(self.admin)
        abrir_turno(self.admin)  # Cobra y reembolsa en efectivo

    def test_registrar_y_confirmar_en_dos_pasos(self):
        resp = self.client.post(reverse('admin:productos_devolucion_add'), {
            'venta': self.venta.pk, 'tipo': 'DEVOLUCION', 'motivo': 'Talla equivocada',
            'forma_reembolso': 'REEMBOLSO', 'metodo_reembolso': 'EFECTIVO',
        })
        self.assertEqual(resp.status_code, 302)
        d = Devolucion.objects.get()
        self.assertEqual(d.registrada_por, self.admin)

        url = reverse('admin:productos_devolucion_change', args=[d.pk])
        resp = self.client.get(url)
        self.assertContains(resp, str(self.v))  # El producto de la venta se puede elegir
        resp = self.client.post(url, {
            'tipo': 'DEVOLUCION', 'motivo': 'Talla equivocada',
            'forma_reembolso': 'REEMBOLSO', 'metodo_reembolso': 'EFECTIVO',
            'confirmar_devolucion': 'on',
            'lineas-TOTAL_FORMS': 1, 'lineas-INITIAL_FORMS': 0,
            'lineas-MIN_NUM_FORMS': 0, 'lineas-MAX_NUM_FORMS': 1000,
            'lineas-0-detalle_venta': self.detalle.pk, 'lineas-0-cantidad': 2,
            'lineas-0-reingresa_stock': 'on', 'lineas-0-devolucion': d.pk,
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(recargar(d).estado, Devolucion.Estado.CONFIRMADA)
        self.assertEqual(self.stock(), 9)
        # Confirmada: solo lectura
        self.assertNotContains(self.client.get(url), 'name="_save"')

    def test_venta_fuera_de_plazo_es_error_del_formulario(self):
        Venta.objects.filter(pk=self.venta.pk).update(fecha_pago=timezone.now() - timedelta(days=31))
        resp = self.client.post(reverse('admin:productos_devolucion_add'), {
            'venta': self.venta.pk, 'tipo': 'DEVOLUCION', 'motivo': 'Tarde',
            'forma_reembolso': 'SALDO_A_FAVOR', 'metodo_reembolso': '',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Pasó el plazo")
        self.assertFalse(Devolucion.objects.exists())

    def test_pagar_con_vale_desde_la_venta(self):
        d = self.devolucion(forma_reembolso='SALDO_A_FAVOR')
        d.confirmar(self.usuario)
        vale = recargar(d).saldo_a_favor
        ahora = timezone.localtime()
        resp = self.client.post(reverse('admin:productos_venta_add'), {
            'canal': 'TIENDA', 'vendedor': self.admin.pk, 'cliente': '', 'nombre_cliente': 'Ana',
            'email_cliente': '', 'telefono_cliente': '',
            'fecha_venta_0': ahora.strftime('%d/%m/%Y'), 'fecha_venta_1': ahora.strftime('%H:%M:%S'),
            'tipo_envio': 'LOCAL', 'direccion_envio': '', 'ciudad_envio': '', 'notas': '',
            'detalles-TOTAL_FORMS': 1, 'detalles-INITIAL_FORMS': 0,
            'detalles-MIN_NUM_FORMS': 0, 'detalles-MAX_NUM_FORMS': 1000,
            'detalles-0-variacion': self.v.pk, 'detalles-0-cantidad': 1,
            'pagos-TOTAL_FORMS': 1, 'pagos-INITIAL_FORMS': 0,
            'pagos-MIN_NUM_FORMS': 0, 'pagos-MAX_NUM_FORMS': 1000,
            'pagos-0-metodo': 'SALDO_A_FAVOR', 'pagos-0-monto': '119000',
            'pagos-0-saldo_a_favor': vale.pk, 'pagos-0-referencia': 'VALE-1',
            'pagos-0-confirmar_ahora': 'on',
        })
        self.assertEqual(resp.status_code, 302)
        venta = Venta.objects.exclude(pk=self.venta.pk).get()
        self.assertEqual(venta.estado, Venta.Estado.PAGADA)
        self.assertEqual(recargar(vale).saldo, Decimal('0.00'))
