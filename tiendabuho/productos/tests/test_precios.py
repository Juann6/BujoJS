from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from productos.models import Descuento

from .factories import crear_descuento, crear_producto, crear_variacion


class MargenSinIvaTests(TestCase):
    def test_margen_y_markup_no_cuentan_el_iva(self):
        v = crear_variacion()  # costo 70.000, margen 30%, IVA 19%
        self.assertEqual(v.precio_final_calculado, Decimal('119000.00'))
        self.assertEqual(v.ganancia_neta, Decimal('30000.00'))
        # Antes: (119.000 - 70.000) / 119.000 = 41,18 %  (contaba el IVA)
        self.assertEqual(v.margen_real_porcentaje, Decimal('30.00'))
        # Antes: 49.000 / 70.000 = 70 %
        self.assertEqual(v.markup_real_porcentaje, Decimal('42.86'))

    def test_margen_con_descuento_usa_el_precio_descontado(self):
        v = crear_variacion(descuento=crear_descuento(valor="10"))
        self.assertEqual(v.subtotal, Decimal('90000.00'))
        self.assertEqual(v.ganancia_neta, Decimal('20000.00'))
        self.assertEqual(v.margen_real_porcentaje, Decimal('22.22'))
        self.assertEqual(v.markup_real_porcentaje, Decimal('28.57'))

    def test_margen_no_cambia_con_el_iva(self):
        con_iva = crear_variacion(iva="19")
        sin_iva = crear_variacion(producto=con_iva.producto, talla="L", iva="0")
        self.assertEqual(con_iva.margen_real_porcentaje, sin_iva.margen_real_porcentaje)
        self.assertEqual(con_iva.markup_real_porcentaje, sin_iva.markup_real_porcentaje)


class PrecioRealTests(TestCase):
    def test_sin_variaciones_es_cero(self):
        self.assertEqual(crear_producto().precio_real, Decimal('0.00'))

    def test_toma_la_variacion_mas_barata(self):
        p = crear_producto()
        crear_variacion(producto=p, talla="M", precio_compra="70000")
        crear_variacion(producto=p, talla="S", precio_compra="35000")
        self.assertEqual(p.precio_real, Decimal('59500.00'))

    def test_descuento_vigente_se_aplica(self):
        v = crear_variacion(descuento=crear_descuento(valor="10"))
        self.assertEqual(v.producto.precio_real, Decimal('107100.00'))

    def test_descuento_vencido_no_se_aplica(self):
        descuento = crear_descuento(valor="10")
        v = crear_variacion(descuento=descuento)
        self.assertEqual(v.precio_final, Decimal('107100.00'))  # guardado con descuento

        # El descuento vence después de guardar la variación
        Descuento.objects.filter(pk=descuento.pk).update(
            fecha_fin=timezone.now() - timedelta(days=1)
        )
        self.assertEqual(v.producto.precio_real, Decimal('119000.00'))

    def test_descuento_futuro_no_se_aplica(self):
        descuento = crear_descuento(valor="10", fecha_inicio=timezone.now() + timedelta(days=3))
        v = crear_variacion(descuento=descuento)
        self.assertEqual(v.producto.precio_real, Decimal('119000.00'))

    def test_descuento_inactivo_no_se_aplica(self):
        v = crear_variacion(descuento=crear_descuento(valor="10", activo=False))
        self.assertEqual(v.producto.precio_real, Decimal('119000.00'))


class ValidacionesVariacionTests(TestCase):
    def test_costo_fijo_negativo_no_es_valido(self):
        v = crear_variacion()
        v.costo_fijo_unitario = Decimal('-1.00')
        with self.assertRaises(ValidationError) as ctx:
            v.full_clean()
        self.assertIn('costo_fijo_unitario', ctx.exception.message_dict)

    def test_costo_fijo_cero_es_valido(self):
        v = crear_variacion(costo_fijo="0")
        v.full_clean()

    def test_porcentaje_ganancia_100_no_es_valido(self):
        v = crear_variacion()
        v.porcentaje_ganancia = Decimal('100.00')
        with self.assertRaises(ValidationError) as ctx:
            v.full_clean()
        self.assertIn('porcentaje_ganancia', ctx.exception.message_dict)

    def test_porcentaje_ganancia_99_99_es_valido(self):
        v = crear_variacion()
        v.porcentaje_ganancia = Decimal('99.99')
        v.full_clean()
