"""Ventas en dos canales, pagos, reservas y cancelaciones (Etapa 3a)."""
from datetime import timedelta
from io import StringIO
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from productos.models import (
    ConfiguracionSistema, DetalleVenta, MovimientoInventario, Pago, Variacion, Venta,
)

from .factories import (
    abrir_turno, crear_descuento, crear_pedido_online, crear_producto, crear_usuario, crear_variacion,
    crear_venta, pagar, registrar_pago,
)


def stock(variacion):
    return Variacion.objects.get(pk=variacion.pk).stock


def disponibles(variacion):
    return Variacion.objects.get(pk=variacion.pk).disponibles


def vencer_reserva(venta):
    Venta.objects.filter(pk=venta.pk).update(reserva_vence_en=timezone.now() - timedelta(minutes=1))


class PreciosCongeladosTests(TestCase):
    def test_venta_con_descuento_cobra_el_precio_descontado(self):
        v = crear_variacion(descuento=crear_descuento(valor="10"))
        venta = crear_venta()
        detalle = DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=2)

        self.assertEqual(detalle.precio_sin_iva, Decimal('90000.00'))
        self.assertEqual(detalle.descuento_unitario, Decimal('10000.00'))
        self.assertEqual(detalle.iva_monto, Decimal('17100.00'))
        self.assertEqual(detalle.precio_final, Decimal('107100.00'))
        self.assertEqual(detalle.costo_unitario, Decimal('70000.00'))

        venta.refresh_from_db()
        self.assertEqual(venta.subtotal, Decimal('180000.00'))
        self.assertEqual(venta.total_iva, Decimal('34200.00'))
        self.assertEqual(venta.total_venta, Decimal('214200.00'))

    def test_cambiar_el_precio_despues_no_altera_la_venta(self):
        v = crear_variacion()
        venta = crear_venta()
        detalle = DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=1)
        v.precio_compra = Decimal('35000')
        v.save()
        detalle.cantidad = 2
        detalle.save()
        detalle.refresh_from_db()
        self.assertEqual(detalle.precio_final, Decimal('119000.00'))
        self.assertEqual(detalle.costo_unitario, Decimal('70000.00'))

    def test_cambiar_de_variacion_congela_el_precio_nuevo(self):
        p = crear_producto()
        cara = crear_variacion(producto=p, talla="M", precio_compra="70000")
        barata = crear_variacion(producto=p, talla="S", precio_compra="35000")
        detalle = DetalleVenta.objects.create(venta=crear_venta(), variacion=cara, cantidad=1)
        detalle.variacion = barata
        detalle.save()
        detalle.refresh_from_db()
        self.assertEqual(detalle.precio_sin_iva, Decimal('50000.00'))
        self.assertEqual(detalle.costo_unitario, Decimal('35000.00'))


class VentaEnTiendaTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=10)
        self.vendedor = crear_usuario("caja1")
        self.venta = crear_venta(self.vendedor)

    def test_la_venta_empieza_abierta_y_no_aparta_unidades(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        self.assertEqual(self.venta.estado, Venta.Estado.ABIERTA)
        self.assertEqual(stock(self.v), 10)
        self.assertEqual(disponibles(self.v), 10)

    def test_cobrar_descuenta_el_stock_y_registra_el_movimiento(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        venta = pagar(self.venta, usuario=self.vendedor)
        self.assertEqual(venta.estado, Venta.Estado.PAGADA)
        self.assertTrue(venta.stock_descontado)
        self.assertIsNotNone(venta.fecha_pago)
        self.assertEqual(stock(self.v), 7)
        mov = MovimientoInventario.objects.get(tipo=MovimientoInventario.Tipo.VENTA)
        self.assertEqual((mov.cantidad, mov.stock_anterior, mov.stock_nuevo), (-3, 10, 7))
        self.assertEqual(mov.venta, venta)
        self.assertEqual(mov.usuario, self.vendedor)
        self.assertIn(f"Venta #{venta.pk}", mov.motivo)

    def test_un_pago_parcial_no_descuenta_el_stock(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)  # 119.000
        cajero = self.venta.vendedor
        abrir_turno(cajero)
        registrar_pago(self.venta, monto="100000").confirmar(cajero)
        self.venta.refresh_from_db()
        self.assertEqual(self.venta.estado, Venta.Estado.ABIERTA)
        self.assertEqual(self.venta.saldo_pendiente, Decimal('19000.00'))
        self.assertEqual(stock(self.v), 10)
        registrar_pago(self.venta, monto="19000", metodo=Pago.Metodo.TARJETA).confirmar(cajero)
        self.venta.refresh_from_db()
        self.assertEqual(self.venta.estado, Venta.Estado.PAGADA)
        self.assertEqual(stock(self.v), 9)

    def test_no_se_puede_agregar_mas_de_lo_disponible(self):
        with self.assertRaises(ValidationError) as ctx:
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=11)
        self.assertIn("Stock insuficiente", str(ctx.exception))

    def test_dos_lineas_de_la_misma_variacion_suman(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=6)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=5)

    def test_cobrar_sin_unidades_falla_y_no_cambia_nada(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        otra = crear_venta(crear_usuario("caja2"))
        DetalleVenta.objects.create(venta=otra, variacion=self.v, cantidad=9)
        pagar(otra)  # se lleva 9 de 10
        pago = registrar_pago(self.venta)
        with self.assertRaises(ValidationError):
            pago.confirmar()
        pago.refresh_from_db()
        self.venta.refresh_from_db()
        self.assertEqual(pago.estado, Pago.Estado.PENDIENTE)
        self.assertEqual(self.venta.estado, Venta.Estado.ABIERTA)
        self.assertEqual(stock(self.v), 1)

    def test_la_tienda_no_puede_usar_unidades_apartadas_en_linea(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=9)
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=crear_venta(crear_usuario("caja2")), variacion=self.v, cantidad=2)
        pagar(self.venta)
        self.assertEqual(stock(self.v), 9)
        self.assertEqual(disponibles(self.v), 0)

    def test_la_venta_en_tienda_exige_vendedor(self):
        venta = Venta(canal=Venta.Canal.TIENDA, nombre_cliente="X")
        with self.assertRaises(ValidationError) as ctx:
            venta.full_clean()
        self.assertIn('vendedor', ctx.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Venta.objects.create(canal=Venta.Canal.TIENDA, nombre_cliente="X")

    def test_no_se_cambian_productos_despues_de_pagar(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)
        pagar(self.venta)
        d.cantidad = 2
        with self.assertRaises(ValidationError):
            d.save()
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.get(pk=d.pk).delete()
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)

    def test_quitar_un_producto_de_una_venta_abierta_recalcula_el_total(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=2)
        d.delete()
        self.venta.refresh_from_db()
        self.assertEqual(self.venta.total_venta, Decimal('0.00'))
        self.assertEqual(stock(self.v), 10)

    def test_la_pasarela_no_se_usa_en_tienda(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            registrar_pago(self.venta, metodo=Pago.Metodo.PASARELA)

    def test_entregar_una_venta_pagada(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=1)
        venta = pagar(self.venta)
        with self.assertRaises(ValidationError):
            venta.marcar_enviada()  # es para recoger en tienda
        venta.marcar_entregada()
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, Venta.Estado.ENTREGADA)


class PedidoEnLineaTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=5)

    def test_crear_el_pedido_aparta_unidades_sin_tocar_el_stock(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=3)
        self.assertEqual(pedido.estado, Venta.Estado.PENDIENTE_PAGO)
        self.assertEqual(stock(self.v), 5)
        self.assertEqual(disponibles(self.v), 2)
        self.assertIsNone(pedido.vendedor)

    def test_la_reserva_dura_30_minutos_por_defecto(self):
        antes = timezone.now()
        pedido = crear_pedido_online()
        self.assertAlmostEqual(
            (pedido.reserva_vence_en - antes).total_seconds(), 30 * 60, delta=5
        )

    def test_el_plazo_de_reserva_es_configurable(self):
        ConfiguracionSistema.objects.create(minutos_reserva=10)
        antes = timezone.now()
        pedido = crear_pedido_online()
        self.assertAlmostEqual((pedido.reserva_vence_en - antes).total_seconds(), 600, delta=5)

    def test_otro_pedido_no_puede_usar_unidades_apartadas(self):
        DetalleVenta.objects.create(venta=crear_pedido_online(), variacion=self.v, cantidad=4)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=crear_pedido_online(), variacion=self.v, cantidad=2)

    def test_pagar_descuenta_el_stock_y_libera_la_reserva(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=3)
        pedido = pagar(pedido)
        self.assertEqual(pedido.estado, Venta.Estado.PAGADA)
        self.assertIsNone(pedido.reserva_vence_en)
        self.assertEqual(stock(self.v), 2)
        self.assertEqual(disponibles(self.v), 2)

    def test_una_reserva_vencida_deja_de_apartar_sin_ejecutar_nada(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=5)
        self.assertEqual(disponibles(self.v), 0)
        vencer_reserva(pedido)
        self.assertEqual(disponibles(self.v), 5)
        DetalleVenta.objects.create(venta=crear_pedido_online(), variacion=self.v, cantidad=5)

    def test_el_comando_marca_los_pedidos_vencidos(self):
        pedido = crear_pedido_online()
        vigente = crear_pedido_online()
        vencer_reserva(pedido)
        salida = StringIO()
        call_command('marcar_reservas_vencidas', stdout=salida)
        self.assertIn("1 pedidos marcados", salida.getvalue())
        self.assertEqual(Venta.objects.get(pk=pedido.pk).estado, Venta.Estado.VENCIDA)
        self.assertEqual(Venta.objects.get(pk=vigente.pk).estado, Venta.Estado.PENDIENTE_PAGO)

    def test_no_se_agregan_productos_a_un_pedido_vencido(self):
        pedido = crear_pedido_online()
        vencer_reserva(pedido)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)

    def test_pago_tardio_con_unidades_se_acepta(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=2)
        vencer_reserva(pedido)
        Venta.marcar_reservas_vencidas()
        pedido = pagar(pedido)
        self.assertEqual(pedido.estado, Venta.Estado.PAGADA)
        self.assertEqual(stock(self.v), 3)

    def test_pago_tardio_sin_unidades_requiere_reembolso(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=4)
        vencer_reserva(pedido)
        otro = crear_pedido_online()
        DetalleVenta.objects.create(venta=otro, variacion=self.v, cantidad=3)
        pago = registrar_pago(pedido)
        self.assertTrue(pago.confirmar())
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Venta.Estado.REQUIERE_REEMBOLSO)
        self.assertEqual(Pago.objects.get(pk=pago.pk).estado, Pago.Estado.CONFIRMADO)
        self.assertEqual(stock(self.v), 5)
        self.assertFalse(MovimientoInventario.objects.filter(tipo='VENTA').exists())

    def test_el_pedido_exige_nombre_correo_y_telefono(self):
        pedido = Venta(canal=Venta.Canal.ONLINE, nombre_cliente="Ana")
        with self.assertRaises(ValidationError) as ctx:
            pedido.full_clean()
        self.assertIn('email_cliente', ctx.exception.message_dict)
        self.assertIn('telefono_cliente', ctx.exception.message_dict)

    def test_el_pedido_no_lleva_vendedor(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            crear_pedido_online(vendedor=crear_usuario("intruso"))

    def test_la_cuenta_del_cliente_es_opcional(self):
        cliente = crear_usuario("ana")
        pedido = crear_pedido_online(cliente=cliente)
        self.assertEqual(pedido.cliente, cliente)
        self.assertIsNone(crear_pedido_online().cliente)

    def test_efectivo_no_se_usa_en_linea(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            registrar_pago(pedido, metodo=Pago.Metodo.EFECTIVO)

    def test_enviar_y_entregar(self):
        pedido = crear_pedido_online(tipo_envio='ENVIO', direccion_envio="Calle 1", ciudad_envio="Bogotá")
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        with self.assertRaises(ValidationError):
            pedido.marcar_enviada()  # todavía no está pagado
        pedido.fijar_costo_envio(Decimal('0'))  # La tienda confirma el envío de la zona
        pedido = pagar(pedido)
        pedido.marcar_enviada()
        pedido.marcar_entregada()
        self.assertEqual(Venta.objects.get(pk=pedido.pk).estado, Venta.Estado.ENTREGADA)


class EnvioTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=5)  # 119.000 por unidad
        ConfiguracionSistema.objects.create(costo_envio_fijo=Decimal('12000'))

    def pedido(self, cantidad=1, **kwargs):
        datos = {'tipo_envio': 'ENVIO', 'direccion_envio': "Calle 1", 'ciudad_envio': "Bogotá"}
        datos.update(kwargs)
        pedido = crear_pedido_online(**datos)
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=cantidad)
        pedido.refresh_from_db()
        return pedido

    def test_el_envio_se_suma_aparte_sin_iva(self):
        p = self.pedido()
        self.assertEqual(p.costo_envio, Decimal('12000.00'))
        self.assertEqual(p.total_iva, Decimal('19000.00'))
        self.assertEqual(p.total_venta, Decimal('131000.00'))

    def test_recoger_en_tienda_no_paga_envio(self):
        p = self.pedido(tipo_envio='LOCAL', direccion_envio='', ciudad_envio='')
        self.assertEqual(p.costo_envio, Decimal('0.00'))
        self.assertEqual(p.total_venta, Decimal('119000.00'))

    def test_envio_gratis_desde_un_monto(self):
        ConfiguracionSistema.objects.filter(pk=1).update(envio_gratis_desde=Decimal('200000'))
        self.assertEqual(self.pedido(cantidad=1).costo_envio, Decimal('12000.00'))
        self.assertEqual(self.pedido(cantidad=2).costo_envio, Decimal('0.00'))

    def test_el_envio_exige_direccion_y_ciudad(self):
        pedido = Venta(
            canal=Venta.Canal.ONLINE, nombre_cliente="Ana", email_cliente="a@a.co",
            telefono_cliente="300", tipo_envio='ENVIO',
        )
        with self.assertRaises(ValidationError) as ctx:
            pedido.full_clean()
        self.assertIn('direccion_envio', ctx.exception.message_dict)
        self.assertIn('ciudad_envio', ctx.exception.message_dict)

    def test_el_envio_queda_congelado_al_pagar(self):
        p = self.pedido()
        p.fijar_costo_envio(Decimal('12000'))  # La tienda confirma el envío sugerido
        p = pagar(p)
        ConfiguracionSistema.objects.filter(pk=1).update(costo_envio_fijo=Decimal('99000'))
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.costo_envio, Decimal('12000.00'))
        self.assertEqual(p.total_venta, Decimal('131000.00'))


class PagosIdempotentesTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=5)
        self.pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=self.pedido, variacion=self.v, cantidad=2)
        self.pago = registrar_pago(self.pedido, referencia="PASARELA-123")

    def test_confirmar_dos_veces_no_tiene_efecto_la_segunda(self):
        self.assertTrue(self.pago.confirmar())
        self.assertFalse(self.pago.confirmar())
        self.assertEqual(stock(self.v), 3)
        self.assertEqual(MovimientoInventario.objects.filter(tipo='VENTA').count(), 1)

    def test_confirmar_por_referencia_dos_veces(self):
        Pago.confirmar_por_referencia("PASARELA-123")
        Pago.confirmar_por_referencia("PASARELA-123")
        self.assertEqual(stock(self.v), 3)
        self.assertEqual(Venta.objects.get(pk=self.pedido.pk).estado, Venta.Estado.PAGADA)

    def test_la_referencia_es_unica(self):
        with self.assertRaises(ValidationError):
            registrar_pago(self.pedido, referencia="PASARELA-123")

    def test_un_pago_rechazado_no_se_puede_confirmar(self):
        self.pago.rechazar()
        with self.assertRaises(ValidationError):
            self.pago.confirmar()
        self.assertEqual(stock(self.v), 5)

    def test_solo_se_reembolsa_un_pago_confirmado(self):
        with self.assertRaises(ValidationError):
            self.pago.marcar_reembolsado()
        self.pago.confirmar()
        self.assertTrue(self.pago.marcar_reembolsado())
        self.assertEqual(self.pago.estado, Pago.Estado.REEMBOLSADO)

    def test_no_se_registran_pagos_en_una_venta_cancelada(self):
        self.pedido.cancelar("El cliente se arrepintió")
        with self.assertRaises(ValidationError):
            registrar_pago(self.pedido, monto="1000")


class CancelacionTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=10)
        self.venta = crear_venta()
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=4)

    def test_cancelar_exige_motivo(self):
        with self.assertRaises(ValidationError):
            self.venta.cancelar("  ")
        self.assertEqual(Venta.objects.get(pk=self.venta.pk).estado, Venta.Estado.ABIERTA)

    def test_cancelar_una_venta_abierta_no_mueve_stock(self):
        usuario = crear_usuario("jefe")
        self.venta.cancelar("Cliente se fue", usuario)
        venta = Venta.objects.get(pk=self.venta.pk)
        self.assertEqual(venta.estado, Venta.Estado.CANCELADA)
        self.assertEqual(venta.motivo_cancelacion, "Cliente se fue")
        self.assertEqual(venta.cancelada_por, usuario)
        self.assertEqual(stock(self.v), 10)
        self.assertEqual(MovimientoInventario.objects.exclude(motivo="Inventario inicial").count(), 0)

    def test_cancelar_una_venta_pagada_devuelve_las_unidades_una_vez(self):
        venta = pagar(self.venta)
        self.assertEqual(stock(self.v), 6)
        venta.cancelar("Error en el cobro")
        self.assertEqual(stock(self.v), 10)
        mov = MovimientoInventario.objects.get(tipo=MovimientoInventario.Tipo.DEVOLUCION)
        self.assertEqual(mov.cantidad, 4)
        self.assertIn("Error en el cobro", mov.motivo)
        with self.assertRaises(ValidationError):
            venta.cancelar("Otra vez")
        self.assertEqual(stock(self.v), 10)
        self.assertFalse(Venta.objects.get(pk=venta.pk).stock_descontado)

    def test_cancelar_un_pedido_en_linea_libera_la_reserva(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=6)
        self.assertEqual(disponibles(self.v), 4)
        pedido.cancelar("Pago fallido")
        self.assertEqual(disponibles(self.v), 10)

    def test_no_se_cancela_una_venta_entregada(self):
        venta = pagar(self.venta)
        venta.marcar_entregada()
        with self.assertRaises(ValidationError) as ctx:
            venta.cancelar("Ya no la quiere")
        self.assertIn("devolución", str(ctx.exception))
        self.assertEqual(stock(self.v), 6)

    def test_el_estado_no_se_cambia_a_mano(self):
        self.venta.estado = Venta.Estado.PAGADA
        with self.assertRaises(ValidationError):
            self.venta.save()
        self.assertEqual(stock(self.v), 10)

    def test_las_ventas_no_se_borran(self):
        with self.assertRaises(ValidationError):
            self.venta.delete()
        with self.assertRaises(ValidationError):
            Venta.objects.all().delete()
        self.assertTrue(Venta.objects.filter(pk=self.venta.pk).exists())

    def test_una_venta_cancelada_debe_tener_motivo_en_la_base(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Venta.objects.filter(pk=self.venta.pk).update(estado=Venta.Estado.CANCELADA)
