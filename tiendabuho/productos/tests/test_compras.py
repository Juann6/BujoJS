"""Etapa 3b: proveedores, compras, costo promedio ponderado, SKU y código de barras."""
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from productos.models import (
    Compra, DetalleCompra, DetalleVenta, MovimientoInventario, Proveedor,
)
from productos.models.compras import promedio_ponderado, revertir_promedio

from .factories import (
    crear_compra, crear_pedido_online, crear_proveedor, crear_usuario,
    crear_variacion, crear_venta,
)


def recargar(obj):
    return type(obj).objects.get(pk=obj.pk)


class SkuYCodigoDeBarrasTests(TestCase):
    def test_sku_automatico_si_se_deja_vacio(self):
        v = crear_variacion()
        self.assertEqual(v.sku, f"BUHO-{v.pk:06d}")
        self.assertEqual(recargar(v).sku, v.sku)

    def test_sku_manual_se_guarda_en_mayusculas(self):
        v = crear_variacion()
        v.sku = "  cam-roja-m "
        v.save()
        self.assertEqual(recargar(v).sku, "CAM-ROJA-M")

    def test_sku_repetido_sin_importar_mayusculas(self):
        v1 = crear_variacion()
        v1.sku = "CAM-1"
        v1.save()
        v2 = crear_variacion(talla="L")
        v2.sku = "cam-1"
        with self.assertRaises(ValidationError) as ctx:
            v2.full_clean()
        self.assertIn('sku', ctx.exception.message_dict)

    def test_borrar_el_sku_lo_vuelve_a_generar(self):
        v = crear_variacion()
        v.sku = ""
        v.save()
        self.assertEqual(recargar(v).sku, f"BUHO-{v.pk:06d}")

    def test_sku_automatico_no_choca_con_uno_manual(self):
        v1 = crear_variacion()
        siguiente = f"BUHO-{v1.pk + 1:06d}"
        v1.sku = siguiente
        v1.save()
        v2 = crear_variacion(talla="L")
        self.assertEqual(v2.pk, v1.pk + 1)
        self.assertEqual(v2.sku, f"{siguiente}-2")

    def test_sku_con_caracteres_invalidos(self):
        v = crear_variacion()
        v.sku = "CAM ROJA"
        with self.assertRaises(ValidationError):
            v.full_clean()

    def test_codigo_de_barras_vacio_usa_el_sku(self):
        """Etapa 7: sin código de barras, la variación usa su SKU (Code 128)."""
        v1, v2 = crear_variacion(), crear_variacion(talla="L")
        v1.codigo_barras = "   "
        v1.save()
        self.assertEqual(recargar(v1).codigo_barras, recargar(v1).sku)
        self.assertEqual(recargar(v2).codigo_barras, recargar(v2).sku)

    def test_codigo_de_barras_unico(self):
        v1, v2 = crear_variacion(), crear_variacion(talla="L")
        v1.codigo_barras = "7701234567890"
        v1.save()
        v2.codigo_barras = " 7701234567890 "
        with self.assertRaises(ValidationError) as ctx:
            v2.full_clean()
        self.assertIn('codigo_barras', ctx.exception.message_dict)


class CostoPromedioTests(TestCase):
    def test_formula(self):
        self.assertEqual(promedio_ponderado(10, Decimal('70000'), 10, Decimal('80000')), Decimal('75000.00'))
        self.assertEqual(promedio_ponderado(0, Decimal('70000'), 5, Decimal('80000')), Decimal('80000.00'))
        self.assertEqual(promedio_ponderado(1, Decimal('10'), 2, Decimal('20')), Decimal('16.67'))
        self.assertEqual(revertir_promedio(20, Decimal('75000'), 10, Decimal('80000')), Decimal('70000.00'))
        self.assertEqual(revertir_promedio(10, Decimal('75000'), 10, Decimal('80000')), Decimal('75000'))

    def test_arranca_en_el_precio_de_compra(self):
        v = crear_variacion(precio_compra="70000")
        self.assertEqual(recargar(v).costo_promedio, Decimal('70000.00'))

    def test_es_independiente_del_precio_de_compra(self):
        v = crear_variacion(precio_compra="70000")
        crear_compra([(v, 10, "80000")]).recibir()
        v = recargar(v)
        self.assertEqual(v.costo_promedio, Decimal('75000.00'))
        self.assertEqual(v.precio_compra, Decimal('70000.00'))  # El precio no cambia
        self.assertEqual(v.precio_final, Decimal('119000.00'))

    def test_editar_la_variacion_no_pisa_el_costo_promedio(self):
        v = crear_variacion()
        abierta = recargar(v)  # Formulario abierto antes de la compra
        crear_compra([(v, 10, "80000")]).recibir()
        abierta.porcentaje_ganancia = Decimal('40')
        abierta.save()
        self.assertEqual(recargar(v).costo_promedio, Decimal('75000.00'))

    def test_costo_de_la_venta_es_promedio_mas_costo_fijo(self):
        v = crear_variacion(precio_compra="70000", costo_fijo="2000")
        crear_compra([(v, 10, "80000")]).recibir()
        venta = crear_venta()
        detalle = DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=1)
        self.assertEqual(detalle.costo_unitario, Decimal('77000.00'))


class RecibirCompraTests(TestCase):
    def setUp(self):
        self.usuario = crear_usuario("jefe", superuser=True)
        self.v = crear_variacion(stock=10)
        self.compra = crear_compra([(self.v, 10, "80000")], numero_factura="F-1")

    def test_borrador_no_toca_el_stock(self):
        self.assertEqual(self.compra.estado, Compra.Estado.BORRADOR)
        self.assertEqual(self.compra.total, Decimal('800000.00'))
        self.assertEqual(recargar(self.v).stock, 10)

    def test_recibir_suma_stock_y_registra_movimiento(self):
        self.assertTrue(self.compra.recibir(self.usuario))
        compra = recargar(self.compra)
        self.assertEqual(compra.estado, Compra.Estado.RECIBIDA)
        self.assertEqual(compra.recibida_por, self.usuario)
        self.assertIsNotNone(compra.fecha_recepcion)
        self.assertEqual(recargar(self.v).stock, 20)
        mov = MovimientoInventario.objects.get(compra=compra)
        self.assertEqual((mov.tipo, mov.cantidad, mov.stock_anterior, mov.stock_nuevo), ('ENTRADA', 10, 10, 20))
        self.assertEqual(mov.usuario, self.usuario)
        self.assertIn("F-1", mov.motivo)

    def test_recibir_dos_veces_no_tiene_efecto(self):
        self.compra.recibir()
        self.assertFalse(recargar(self.compra).recibir())
        v = recargar(self.v)
        self.assertEqual((v.stock, v.costo_promedio), (20, Decimal('75000.00')))
        self.assertEqual(MovimientoInventario.objects.filter(compra=self.compra).count(), 1)

    def test_compra_sin_productos(self):
        with self.assertRaises(ValidationError):
            crear_compra().recibir()

    def test_compra_recibida_no_se_edita_ni_se_borra(self):
        self.compra.recibir()
        detalle = self.compra.detalles.get()
        detalle.cantidad = 1
        with self.assertRaises(ValidationError):
            detalle.save()
        with self.assertRaises(ValidationError):
            detalle.delete()
        with self.assertRaises(ValidationError):
            DetalleCompra.objects.filter(pk=detalle.pk).delete()
        with self.assertRaises(ValidationError):
            DetalleCompra.objects.create(compra=self.compra, variacion=crear_variacion(talla="L"),
                                         cantidad=1, costo_unitario=1)
        with self.assertRaises(ValidationError):
            recargar(self.compra).delete()
        with self.assertRaises(ValidationError):
            Compra.objects.all().delete()
        self.assertEqual(recargar(detalle).cantidad, 10)

    def test_el_estado_no_se_cambia_a_mano(self):
        self.compra.estado = Compra.Estado.RECIBIDA
        with self.assertRaises(ValidationError):
            self.compra.save()
        self.assertEqual(recargar(self.v).stock, 10)

    def test_borrador_se_edita_y_se_borra(self):
        detalle = self.compra.detalles.get()
        detalle.cantidad = 5
        detalle.save()
        self.assertEqual(recargar(self.compra).total, Decimal('400000.00'))
        detalle.delete()
        self.assertEqual(recargar(self.compra).total, Decimal('0.00'))
        self.compra.delete()
        self.assertFalse(Compra.objects.exists())

    def test_variacion_repetida_en_la_compra(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            DetalleCompra.objects.create(compra=self.compra, variacion=self.v, cantidad=1, costo_unitario=1)


class AnularCompraTests(TestCase):
    def setUp(self):
        self.v = crear_variacion(stock=10)  # costo promedio 70.000
        self.compra = crear_compra([(self.v, 10, "80000")])

    def test_anular_borrador_no_toca_el_stock(self):
        self.compra.anular("Pedido duplicado")
        self.assertEqual(recargar(self.compra).estado, Compra.Estado.ANULADA)
        self.assertEqual(recargar(self.v).stock, 10)
        self.assertFalse(MovimientoInventario.objects.filter(compra=self.compra).exists())

    def test_anular_recibida_retira_unidades_y_revierte_costo(self):
        usuario = crear_usuario("jefe", superuser=True)
        self.compra.recibir()
        recargar(self.compra).anular("Mercancía devuelta al proveedor", usuario)
        compra = recargar(self.compra)
        self.assertEqual((compra.estado, compra.anulada_por), (Compra.Estado.ANULADA, usuario))
        v = recargar(self.v)
        self.assertEqual((v.stock, v.costo_promedio), (10, Decimal('70000.00')))
        ajuste = MovimientoInventario.objects.get(compra=compra, tipo='AJUSTE')
        self.assertEqual(ajuste.cantidad, -10)
        self.assertIn("Mercancía devuelta", ajuste.motivo)

    def test_motivo_obligatorio(self):
        with self.assertRaises(ValidationError):
            self.compra.anular("  ")
        self.assertEqual(recargar(self.compra).estado, Compra.Estado.BORRADOR)

    def test_no_se_anula_si_las_unidades_ya_se_vendieron(self):
        self.compra.recibir()
        venta = crear_venta()
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=15)
        from .factories import pagar
        pagar(venta)  # Quedan 5 en stock; la compra trajo 10
        with self.assertRaises(ValidationError):
            recargar(self.compra).anular("Error")
        self.assertEqual(recargar(self.compra).estado, Compra.Estado.RECIBIDA)
        self.assertEqual(recargar(self.v).stock, 5)

    def test_no_usa_unidades_apartadas_por_pedidos_en_linea(self):
        self.compra.recibir()
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=15)
        with self.assertRaises(ValidationError):
            recargar(self.compra).anular("Error")
        self.assertEqual(recargar(self.v).stock, 20)

    def test_no_se_anula_dos_veces_ni_se_recibe_anulada(self):
        self.compra.anular("Error")
        with self.assertRaises(ValidationError):
            recargar(self.compra).anular("Otra vez")
        with self.assertRaises(ValidationError):
            recargar(self.compra).recibir()


class ProveedorTests(TestCase):
    def test_nombre_unico_sin_importar_mayusculas(self):
        crear_proveedor("Textiles Andinos")
        with self.assertRaises(ValidationError):
            Proveedor(nombre=" textiles andinos ").full_clean()

    def test_nit_opcional_y_unico(self):
        crear_proveedor("A", nit="")
        crear_proveedor("B", nit="")
        crear_proveedor("C", nit="900123")
        with self.assertRaises(ValidationError):
            Proveedor(nombre="D", nit="900123").full_clean()

    def test_proveedor_inactivo_no_recibe_compras_nuevas(self):
        p = crear_proveedor(activo=False)
        with self.assertRaises(ValidationError):
            Compra(proveedor=p).full_clean()

    def test_factura_unica_por_proveedor_salvo_anulada(self):
        p = crear_proveedor()
        c1 = crear_compra(proveedor=p, numero_factura="F-9")
        with self.assertRaises(ValidationError):
            Compra(proveedor=p, numero_factura="F-9").full_clean()
        crear_compra(proveedor=crear_proveedor("Otro"), numero_factura="F-9")  # Otro proveedor: sí
        c1.anular("Mal digitada")
        Compra(proveedor=p, numero_factura="F-9").full_clean()  # Ya no choca

    def test_proveedor_con_compras_no_se_borra(self):
        compra = crear_compra()
        with self.assertRaises(Exception):
            compra.proveedor.delete()


class AdminComprasTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario("jefe", superuser=True)
        self.v = crear_variacion(stock=10)
        self.proveedor = crear_proveedor()

    def datos(self, detalles=(), compra=None, **extra):
        data = {
            'proveedor': self.proveedor.pk, 'numero_factura': '',
            'fecha_compra': timezone.localdate().strftime('%d/%m/%Y'), 'notas': '',
        }
        data.update(extra)
        iniciales = sum(1 for f in detalles if 'id' in f)
        data.update({
            'detalles-TOTAL_FORMS': len(detalles), 'detalles-INITIAL_FORMS': iniciales,
            'detalles-MIN_NUM_FORMS': 0, 'detalles-MAX_NUM_FORMS': 1000,
        })
        for i, fila in enumerate(detalles):
            for campo, valor in fila.items():
                data[f'detalles-{i}-{campo}'] = valor
            if compra is not None:
                data[f'detalles-{i}-compra'] = compra.pk
        return data

    def test_crear_y_recibir_en_un_solo_guardado(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('admin:productos_compra_add'), self.datos(
            detalles=[{'variacion': self.v.pk, 'cantidad': 10, 'costo_unitario': '80000'}],
            recibir_compra='on',
        ))
        self.assertEqual(resp.status_code, 302)
        compra = Compra.objects.get()
        self.assertEqual((compra.estado, compra.creada_por, compra.recibida_por),
                         (Compra.Estado.RECIBIDA, self.admin, self.admin))
        v = recargar(self.v)
        self.assertEqual((v.stock, v.costo_promedio), (20, Decimal('75000.00')))

    def test_recibir_sin_productos_muestra_mensaje(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse('admin:productos_compra_add'),
                                self.datos(recibir_compra='on'), follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "La compra no tiene productos.")
        self.assertEqual(Compra.objects.get().estado, Compra.Estado.BORRADOR)

    def test_anular_desde_el_formulario(self):
        compra = crear_compra([(self.v, 10, "80000")], proveedor=self.proveedor)
        compra.recibir()
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('admin:productos_compra_change', args=[compra.pk]),
            self.datos(anular_compra='on', motivo_de_anulacion='Devuelta'),
        )
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(recargar(compra).estado, Compra.Estado.ANULADA)
        self.assertEqual(recargar(self.v).stock, 10)

    def test_anular_sin_motivo_es_error_del_formulario(self):
        compra = crear_compra([(self.v, 10, "80000")], proveedor=self.proveedor)
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse('admin:productos_compra_change', args=[compra.pk]),
            self.datos(
                detalles=[{'id': compra.detalles.get().pk, 'variacion': self.v.pk,
                           'cantidad': 10, 'costo_unitario': '80000'}],
                compra=compra, anular_compra='on',
            ),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Indica el motivo de la anulación.")

    def test_vendedor_no_ve_compras_ni_proveedores(self):
        vendedor = crear_usuario("vende", staff=True)
        vendedor.rol = 'VENDEDOR'
        vendedor.save()
        vendedor.user_permissions.set(Permission.objects.filter(
            content_type__app_label='productos',
            content_type__model__in=['compra', 'detallecompra', 'proveedor'],
        ))
        self.client.force_login(vendedor)
        self.assertEqual(self.client.get(reverse('admin:productos_compra_changelist')).status_code, 403)
        self.assertEqual(self.client.get(reverse('admin:productos_proveedor_changelist')).status_code, 403)

    def test_variacion_muestra_sku_y_costo_promedio(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('admin:productos_variacion_change', args=[self.v.pk]))
        self.assertContains(resp, self.v.sku)
        self.assertContains(resp, "Costo por unidad vendida")
        resp = self.client.get(reverse('admin:productos_variacion_changelist'), {'q': self.v.sku})
        self.assertContains(resp, self.v.sku)
