"""Movimientos de inventario: todo cambio de stock queda registrado (regla 8)."""
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.test import TestCase
from django.urls import reverse

from productos.models import DetalleVenta, MovimientoInventario, Variacion, mover_stock

from .factories import crear_usuario, crear_variacion, crear_venta, pagar

Tipo = MovimientoInventario.Tipo


class MovimientosTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=10)

    def test_el_stock_inicial_queda_como_entrada(self):
        mov = MovimientoInventario.objects.get(variacion=self.v)
        self.assertEqual((mov.tipo, mov.cantidad, mov.stock_anterior, mov.stock_nuevo), (Tipo.ENTRADA, 10, 0, 10))
        self.assertEqual(mov.motivo, "Inventario inicial")

    def test_una_variacion_sin_stock_no_crea_movimiento(self):
        v = crear_variacion(talla="L", stock=0)
        self.assertFalse(MovimientoInventario.objects.filter(variacion=v).exists())

    def test_mover_stock_registra_motivo_usuario_y_fecha(self):
        usuario = crear_usuario("bodega")
        mover_stock({self.v.pk: -3}, Tipo.AJUSTE, "Prendas dañadas", usuario=usuario)
        mov = MovimientoInventario.objects.filter(tipo=Tipo.AJUSTE).get()
        self.assertEqual((mov.cantidad, mov.stock_anterior, mov.stock_nuevo), (-3, 10, 7))
        self.assertEqual(mov.usuario, usuario)
        self.assertEqual(mov.motivo, "Prendas dañadas")
        self.assertIsNotNone(mov.fecha)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 7)

    def test_sin_motivo_no_hay_movimiento(self):
        with self.assertRaises(ValidationError):
            mover_stock({self.v.pk: 5}, Tipo.ENTRADA, "  ")
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_no_deja_el_stock_negativo_y_no_cambia_nada(self):
        otra = crear_variacion(talla="L", stock=2)
        with self.assertRaises(ValidationError):
            mover_stock({self.v.pk: -1, otra.pk: -3}, Tipo.AJUSTE, "Conteo")
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)
        self.assertEqual(Variacion.objects.get(pk=otra.pk).stock, 2)

    def test_los_movimientos_no_se_modifican_ni_se_borran(self):
        mov = MovimientoInventario.objects.get(variacion=self.v)
        mov.motivo = "otro"
        with self.assertRaises(ValidationError):
            mov.save()
        with self.assertRaises(ValidationError):
            mov.delete()

    def test_el_movimiento_debe_cuadrar_en_la_base(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            MovimientoInventario.objects.create(
                variacion=self.v, tipo=Tipo.AJUSTE, cantidad=1,
                stock_anterior=10, stock_nuevo=50, motivo="trampa",
            )

    def test_la_suma_de_movimientos_es_igual_al_stock(self):
        mover_stock({self.v.pk: 5}, Tipo.ENTRADA, "Compra")
        venta = crear_venta()
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=4)
        venta = pagar(venta)
        venta.cancelar("Devuelto en caja")
        mover_stock({self.v.pk: -2}, Tipo.AJUSTE, "Conteo físico")
        total = MovimientoInventario.objects.filter(variacion=self.v).aggregate(t=Sum('cantidad'))['t']
        self.assertEqual(total, Variacion.objects.get(pk=self.v.pk).stock)
        self.assertEqual(total, 13)


class StockNoSeEditaDirectoTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=10)

    def test_cambiar_el_stock_al_guardar_la_variacion_da_error(self):
        v = Variacion.objects.get(pk=self.v.pk)
        v.stock = 50
        with self.assertRaises(ValidationError):
            v.save()
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_guardar_una_variacion_con_stock_viejo_no_pisa_una_venta(self):
        formulario_abierto = Variacion.objects.get(pk=self.v.pk)   # stock 10
        venta = crear_venta()
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        pagar(venta)                                               # stock 7
        formulario_abierto.precio_compra = formulario_abierto.precio_compra + 1
        formulario_abierto.save()
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 7)


class AdminInventarioTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario("jefe", superuser=True)
        self.client.force_login(self.admin)
        self.v = crear_variacion(stock=10)

    def agregar(self, **datos):
        datos.setdefault('variacion', self.v.pk)
        return self.client.post(reverse('admin:productos_movimientoinventario_add'), datos)

    def test_registrar_una_entrada_desde_el_admin(self):
        resp = self.agregar(tipo='ENTRADA', cantidad=5, motivo="Llegó mercancía")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 15)
        mov = MovimientoInventario.objects.get(tipo='ENTRADA', cantidad=5)
        self.assertEqual(mov.usuario, self.admin)
        self.assertEqual(mov.stock_nuevo, 15)

    def test_un_ajuste_que_deja_stock_negativo_muestra_error(self):
        resp = self.agregar(tipo='AJUSTE', cantidad=-11, motivo="Conteo")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "El stock quedaría negativo")
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_una_entrada_negativa_muestra_error(self):
        resp = self.agregar(tipo='ENTRADA', cantidad=-1, motivo="x")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_desde_el_admin_no_se_registran_ventas_a_mano(self):
        resp = self.agregar(tipo='VENTA', cantidad=-1, motivo="x")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_los_movimientos_no_se_editan_ni_borran_en_el_admin(self):
        mov = MovimientoInventario.objects.get(variacion=self.v)
        url = reverse('admin:productos_movimientoinventario_change', args=[mov.pk])
        self.assertEqual(self.client.get(url).status_code, 200)  # se puede ver
        self.client.post(url, {'variacion': self.v.pk, 'tipo': 'AJUSTE', 'cantidad': 99, 'motivo': 'x'})
        self.assertEqual(MovimientoInventario.objects.get(pk=mov.pk).cantidad, 10)
        resp = self.client.get(reverse('admin:productos_movimientoinventario_delete', args=[mov.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_el_stock_no_se_edita_en_el_formulario_de_la_variacion(self):
        resp = self.client.get(reverse('admin:productos_variacion_change', args=[self.v.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'name="stock"')
