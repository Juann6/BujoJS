from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from productos.models import DetalleVenta, Variacion, Venta

from .factories import (
    crear_descuento, crear_producto, crear_usuario, crear_variacion, crear_venta,
)


def stock(variacion):
    return Variacion.objects.get(pk=variacion.pk).stock


class PreciosCongeladosTests(TestCase):
    def test_venta_con_descuento_cobra_el_precio_descontado(self):
        v = crear_variacion(descuento=crear_descuento(valor="10"))
        venta = crear_venta()
        detalle = DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=2)

        # Antes guardaba precio_venta_base (100.000) y cobraba de más
        self.assertEqual(detalle.precio_sin_iva, Decimal('90000.00'))
        self.assertEqual(detalle.iva_monto, Decimal('17100.00'))
        self.assertEqual(detalle.precio_final, Decimal('107100.00'))

        venta.refresh_from_db()
        self.assertEqual(venta.subtotal, Decimal('180000.00'))
        self.assertEqual(venta.total_iva, Decimal('34200.00'))
        self.assertEqual(venta.total_venta, Decimal('214200.00'))
        self.assertEqual(venta.total_venta, detalle.precio_final * 2)

    def test_editar_cantidad_mantiene_el_precio_congelado(self):
        v = crear_variacion()
        detalle = DetalleVenta.objects.create(venta=crear_venta(), variacion=v, cantidad=1)
        Variacion.objects.filter(pk=v.pk).update(precio_compra=Decimal('1000'))
        detalle.cantidad = 2
        detalle.save()
        detalle.refresh_from_db()
        self.assertEqual(detalle.precio_sin_iva, Decimal('100000.00'))

    def test_cambiar_variacion_congela_el_precio_nuevo(self):
        p = crear_producto()
        cara = crear_variacion(producto=p, talla="M", precio_compra="70000")
        barata = crear_variacion(producto=p, talla="S", precio_compra="35000")
        detalle = DetalleVenta.objects.create(venta=crear_venta(), variacion=cara, cantidad=1)
        detalle.variacion = barata
        detalle.save()
        detalle.refresh_from_db()
        self.assertEqual(detalle.precio_sin_iva, Decimal('50000.00'))
        self.assertEqual(detalle.venta.total_venta, Decimal('59500.00'))


class StockAlCrearYEditarTests(TestCase):
    def setUp(self):
        self.venta = crear_venta()
        self.v = crear_variacion(stock=10)

    def test_crear_detalle_descuenta_stock(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        self.assertEqual(stock(self.v), 7)

    def test_stock_insuficiente_lanza_validation_error(self):
        with self.assertRaises(ValidationError) as ctx:
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=11)
        self.assertIn("Stock insuficiente", str(ctx.exception))
        self.assertEqual(stock(self.v), 10)
        self.assertFalse(DetalleVenta.objects.exists())

    def test_no_se_fia_del_stock_en_memoria(self):
        Variacion.objects.filter(pk=self.v.pk).update(stock=1)  # otra venta se llevó el stock
        self.assertEqual(self.v.stock, 10)  # el objeto en memoria está desactualizado
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=5)
        self.assertEqual(stock(self.v), 1)

    def test_vender_todo_el_stock_y_luego_uno_mas(self):
        DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=10)
        self.assertEqual(stock(self.v), 0)
        with self.assertRaises(ValidationError):
            DetalleVenta.objects.create(venta=crear_venta(crear_usuario("otro")), variacion=self.v, cantidad=1)
        self.assertEqual(stock(self.v), 0)

    def test_aumentar_cantidad_descuenta_solo_la_diferencia(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        d.cantidad = 5
        d.save()
        self.assertEqual(stock(self.v), 5)

    def test_disminuir_cantidad_devuelve_la_diferencia(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=5)
        d.cantidad = 2
        d.save()
        self.assertEqual(stock(self.v), 8)

    def test_aumentar_cantidad_sin_stock_no_cambia_nada(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=5)
        d.cantidad = 16  # necesita 11 más, hay 5
        with self.assertRaises(ValidationError):
            d.save()
        self.assertEqual(stock(self.v), 5)
        self.assertEqual(DetalleVenta.objects.get(pk=d.pk).cantidad, 5)

    def test_puede_subir_hasta_lo_reservado_mas_lo_disponible(self):
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=5)
        d.cantidad = 10
        d.save()
        self.assertEqual(stock(self.v), 0)

    def test_cambiar_variacion_mueve_el_stock(self):
        otra = crear_variacion(producto=self.v.producto, talla="L", stock=4)
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        d.variacion = otra
        d.save()
        self.assertEqual(stock(self.v), 10)
        self.assertEqual(stock(otra), 1)

    def test_cambiar_a_variacion_sin_stock_no_cambia_nada(self):
        otra = crear_variacion(producto=self.v.producto, talla="L", stock=2)
        d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=3)
        d.variacion = otra
        with self.assertRaises(ValidationError):
            d.save()
        self.assertEqual(stock(self.v), 7)
        self.assertEqual(stock(otra), 2)

    def test_detalle_en_venta_cancelada_no_descuenta(self):
        venta = crear_venta(crear_usuario("otro"), estado='CANCELADA')
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        self.assertEqual(stock(self.v), 10)


class StockAlCancelarYBorrarTests(TestCase):
    def setUp(self):
        self.venta = crear_venta()
        self.v = crear_variacion(stock=10)
        self.d = DetalleVenta.objects.create(venta=self.venta, variacion=self.v, cantidad=4)
        self.assertEqual(stock(self.v), 6)

    def cancelar(self):
        self.venta.estado = 'CANCELADA'
        self.venta.save()

    def test_cancelar_devuelve_el_stock(self):
        self.cancelar()
        self.assertEqual(stock(self.v), 10)

    def test_guardar_dos_veces_cancelada_devuelve_una_sola_vez(self):
        self.cancelar()
        self.venta.notas = "otra edición"
        self.venta.save()
        Venta.objects.get(pk=self.venta.pk).save()
        self.assertEqual(stock(self.v), 10)

    def test_borrar_venta_activa_devuelve_el_stock(self):
        self.venta.delete()
        self.assertEqual(stock(self.v), 10)

    def test_borrar_venta_cancelada_no_devuelve_otra_vez(self):
        self.cancelar()
        self.venta.delete()
        self.assertEqual(stock(self.v), 10)

    def test_borrado_masivo_de_ventas_devuelve_el_stock(self):
        Venta.objects.filter(pk=self.venta.pk).delete()
        self.assertEqual(stock(self.v), 10)

    def test_borrar_detalle_devuelve_el_stock_y_recalcula_totales(self):
        self.d.delete()
        self.assertEqual(stock(self.v), 10)
        self.venta.refresh_from_db()
        self.assertEqual(self.venta.total_venta, Decimal('0.00'))

    def test_borrar_detalle_usa_la_cantidad_guardada(self):
        self.d.cantidad = 99  # cambio sin guardar
        self.d.delete()
        self.assertEqual(stock(self.v), 10)

    def test_borrar_detalle_de_venta_cancelada_no_devuelve_otra_vez(self):
        self.cancelar()
        DetalleVenta.objects.get(pk=self.d.pk).delete()
        self.assertEqual(stock(self.v), 10)

    def test_reactivar_venta_vuelve_a_descontar(self):
        self.cancelar()
        self.venta.estado = 'CONFIRMADA'
        self.venta.save()
        self.assertEqual(stock(self.v), 6)

    def test_reactivar_sin_stock_lanza_validation_error(self):
        self.cancelar()
        Variacion.objects.filter(pk=self.v.pk).update(stock=1)
        self.venta.estado = 'CONFIRMADA'
        with self.assertRaises(ValidationError):
            self.venta.save()
        self.assertEqual(stock(self.v), 1)
        self.assertEqual(Venta.objects.get(pk=self.venta.pk).estado, 'CANCELADA')

    def test_editar_detalle_de_venta_cancelada_no_mueve_stock(self):
        self.cancelar()
        d = DetalleVenta.objects.get(pk=self.d.pk)
        d.cantidad = 8
        d.save()
        self.assertEqual(stock(self.v), 10)


class AdminStockInsuficienteTests(TestCase):
    """El admin debe mostrar el error en el formulario, no un error 500."""

    def setUp(self):
        self.admin = crear_usuario("admin", superuser=True)
        self.client.force_login(self.admin)
        self.v = crear_variacion(stock=5)

    def datos(self, filas, venta=None, estado='PENDIENTE', iniciales=0):
        ahora = timezone.localtime()
        data = {
            'nombre_cliente': 'Cliente',
            'contacto_cliente': '',
            'fecha_venta_0': ahora.strftime('%d/%m/%Y'),
            'fecha_venta_1': ahora.strftime('%H:%M:%S'),
            'vendedor': self.admin.pk,
            'estado': estado,
            'tipo_envio': 'LOCAL',
            'notas': '',
            'detalles-TOTAL_FORMS': len(filas),
            'detalles-INITIAL_FORMS': iniciales,
            'detalles-MIN_NUM_FORMS': 0,
            'detalles-MAX_NUM_FORMS': 1000,
        }
        for i, fila in enumerate(filas):
            for campo, valor in fila.items():
                data[f'detalles-{i}-{campo}'] = valor
            if venta:
                data[f'detalles-{i}-venta'] = venta.pk
        return data

    def test_crear_venta_sin_stock_muestra_error(self):
        resp = self.client.post(
            reverse('admin:productos_venta_add'),
            self.datos([{'variacion': self.v.pk, 'cantidad': 6}]),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertFalse(Venta.objects.exists())
        self.assertEqual(stock(self.v), 5)

    def test_dos_filas_que_juntas_superan_el_stock_muestran_error(self):
        resp = self.client.post(
            reverse('admin:productos_venta_add'),
            self.datos([
                {'variacion': self.v.pk, 'cantidad': 3},
                {'variacion': self.v.pk, 'cantidad': 3},
            ]),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertEqual(stock(self.v), 5)

    def test_crear_venta_con_stock_funciona(self):
        resp = self.client.post(
            reverse('admin:productos_venta_add'),
            self.datos([{'variacion': self.v.pk, 'cantidad': 5}]),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stock(self.v), 0)
        venta = Venta.objects.get()
        self.assertEqual(venta.total_venta, Decimal('595000.00'))

    def test_editar_cantidad_sin_stock_muestra_error(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos([{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 6}],
                       venta=venta, iniciales=1),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertEqual(stock(self.v), 2)

    def test_editar_cantidad_dentro_de_lo_reservado_funciona(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos([{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 5}],
                       venta=venta, iniciales=1),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stock(self.v), 0)

    def test_reactivar_y_bajar_la_cantidad_en_el_mismo_guardado(self):
        # Caso límite: el stock alcanza para la cantidad nueva, no para la anterior
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=5)
        venta.estado = 'CANCELADA'
        venta.save()
        Variacion.objects.filter(pk=self.v.pk).update(stock=3)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos([{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 2}],
                       venta=venta, estado='CONFIRMADA', iniciales=1),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stock(self.v), 1)
        venta.refresh_from_db()
        self.assertEqual(venta.estado, 'CONFIRMADA')
        self.assertEqual(venta.detalles.get().cantidad, 2)
        self.assertEqual(venta.total_venta, Decimal('238000.00'))

    def test_reactivar_sin_stock_desde_el_admin_muestra_error(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=5)
        venta.estado = 'CANCELADA'
        venta.save()
        Variacion.objects.filter(pk=self.v.pk).update(stock=3)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos([{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 5}],
                       venta=venta, estado='CONFIRMADA', iniciales=1),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertEqual(stock(self.v), 3)
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, 'CANCELADA')

    def test_cancelar_desde_el_admin_devuelve_el_stock(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos([{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 3}],
                       venta=venta, estado='CANCELADA', iniciales=1),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(stock(self.v), 5)
