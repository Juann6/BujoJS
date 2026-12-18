from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from productos.models import ConfiguracionSistema, Descuento, Variacion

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


class TablaDelPlanTests(TestCase):
    """Valores del plan: compra 70.000, costo fijo 0, ganancia 30 %, IVA 19 %."""

    def comprobar(self, v, subtotal, iva, final):
        self.assertEqual(v.subtotal, Decimal(subtotal))
        self.assertEqual(v.iva_monto, Decimal(iva))
        self.assertEqual(v.precio_final_calculado, Decimal(final))
        self.assertEqual(v.precio_final, Decimal(final))  # valor guardado

    def test_sin_descuento(self):
        self.comprobar(crear_variacion(), '100000.00', '19000.00', '119000.00')

    def test_descuento_de_20_por_ciento(self):
        v = crear_variacion(descuento=crear_descuento(valor="20"))
        self.comprobar(v, '80000.00', '15200.00', '95200.00')

    def test_descuento_fijo_de_10000(self):
        v = crear_variacion(descuento=crear_descuento(tipo='FIJO', valor="10000"))
        self.comprobar(v, '90000.00', '17100.00', '107100.00')

    def test_venta_de_2_unidades_con_20_por_ciento(self):
        from productos.models import DetalleVenta
        from .factories import crear_venta

        v = crear_variacion(descuento=crear_descuento(valor="20"))
        venta = crear_venta()
        DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=2)
        venta.refresh_from_db()
        self.assertEqual(venta.subtotal, Decimal('160000.00'))
        self.assertEqual(venta.total_iva, Decimal('30400.00'))
        self.assertEqual(venta.total_venta, Decimal('190400.00'))


class RedondeoTests(TestCase):
    """El precio final se redondea al múltiplo más cercano de unidad_redondeo."""

    def configurar(self, unidad):
        ConfiguracionSistema.objects.create(unidad_redondeo=Decimal(unidad))

    def test_redondea_hacia_arriba_al_mas_cercano(self):
        # Sin redondeo: 93.000 + 17.670 = 110.670
        v = crear_variacion(descuento=crear_descuento(valor="7"))
        self.assertEqual(v.precio_final_sin_redondeo, Decimal('110670.00'))
        self.assertEqual(v.precio_final_calculado, Decimal('110700.00'))

    def test_redondea_hacia_abajo_al_mas_cercano(self):
        # Sin redondeo: 94.990 + 18.048,10 = 113.038,10
        v = crear_variacion(descuento=crear_descuento(tipo='FIJO', valor="5010"))
        self.assertEqual(v.precio_final_calculado, Decimal('113000.00'))

    def test_subtotal_e_iva_se_recalculan_desde_el_final(self):
        v = crear_variacion(descuento=crear_descuento(valor="7"))
        self.assertEqual(v.subtotal, Decimal('93025.21'))   # 110.700 / 1,19
        self.assertEqual(v.iva_monto, Decimal('17674.79'))
        self.assertEqual(v.subtotal + v.iva_monto, v.precio_final_calculado)
        self.assertEqual(v.ajuste_redondeo, Decimal('25.21'))

    def test_el_detalle_de_venta_congela_los_valores_redondeados(self):
        from productos.models import DetalleVenta
        from .factories import crear_venta

        v = crear_variacion(descuento=crear_descuento(valor="7"))
        d = DetalleVenta.objects.create(venta=crear_venta(), variacion=v, cantidad=1)
        self.assertEqual(d.precio_sin_iva, Decimal('93025.21'))
        self.assertEqual(d.iva_monto, Decimal('17674.79'))
        self.assertEqual(d.precio_final, Decimal('110700.00'))
        self.assertEqual(d.venta.total_venta, Decimal('110700.00'))

    def test_otra_unidad_de_redondeo(self):
        self.configurar("1000")
        v = crear_variacion(descuento=crear_descuento(valor="7"))
        self.assertEqual(v.precio_final_calculado, Decimal('111000.00'))

    def test_unidad_cero_no_redondea(self):
        self.configurar("0")
        v = crear_variacion(descuento=crear_descuento(valor="7"))
        self.assertEqual(v.precio_final_calculado, Decimal('110670.00'))
        self.assertEqual(v.subtotal, Decimal('93000.00'))
        self.assertEqual(v.iva_monto, Decimal('17670.00'))

    def test_un_precio_positivo_nunca_se_redondea_a_cero(self):
        v = crear_variacion(precio_compra="10")  # final sin redondeo: 17,01
        self.assertEqual(v.precio_final_calculado, Decimal('17.01'))

    def test_margen_usa_el_subtotal_redondeado(self):
        v = crear_variacion(descuento=crear_descuento(valor="7"))
        self.assertEqual(v.ganancia_neta, Decimal('23025.21'))


class ConfiguracionPorDefectoTests(TestCase):
    def test_sin_configuracion_usa_20_y_19(self):
        v = Variacion()
        self.assertEqual(v.porcentaje_ganancia, Decimal('20.00'))
        self.assertEqual(v.iva_porcentaje, Decimal('19.00'))
        self.assertFalse(ConfiguracionSistema.objects.exists())  # leer no la crea

    def test_variaciones_nuevas_usan_la_configuracion(self):
        ConfiguracionSistema.objects.create(margen_default=Decimal('25.00'), iva_porcentaje=Decimal('5.00'))
        v = Variacion()
        self.assertEqual(v.porcentaje_ganancia, Decimal('25.00'))
        self.assertEqual(v.iva_porcentaje, Decimal('5.00'))

    def test_cambiar_la_configuracion_no_altera_variaciones_existentes(self):
        v = crear_variacion(porcentaje_ganancia="30", iva="19")
        ConfiguracionSistema.objects.create(margen_default=Decimal('25.00'), iva_porcentaje=Decimal('5.00'))
        v = Variacion.objects.get(pk=v.pk)
        self.assertEqual(v.porcentaje_ganancia, Decimal('30.00'))
        self.assertEqual(v.iva_porcentaje, Decimal('19.00'))


class ValidacionesDescuentoTests(TestCase):
    def nuevo(self, **kwargs):
        datos = {'nombre': 'Promo', 'tipo': 'PORCENTAJE', 'valor': Decimal('10')}
        datos.update(kwargs)
        return Descuento(**datos)

    def test_porcentaje_de_100_es_valido(self):
        self.nuevo(valor=Decimal('100')).full_clean()

    def test_porcentaje_mayor_que_100_no_es_valido(self):
        with self.assertRaises(ValidationError) as ctx:
            self.nuevo(valor=Decimal('100.01')).full_clean()
        self.assertIn('valor', ctx.exception.message_dict)

    def test_descuento_fijo_puede_superar_100(self):
        self.nuevo(tipo='FIJO', valor=Decimal('15000')).full_clean()

    def test_fecha_fin_anterior_al_inicio_no_es_valida(self):
        inicio = timezone.now()
        with self.assertRaises(ValidationError) as ctx:
            self.nuevo(fecha_inicio=inicio, fecha_fin=inicio - timedelta(days=1)).full_clean()
        self.assertIn('fecha_fin', ctx.exception.message_dict)

    def test_fecha_fin_igual_al_inicio_no_es_valida(self):
        inicio = timezone.now()
        with self.assertRaises(ValidationError):
            self.nuevo(fecha_inicio=inicio, fecha_fin=inicio).full_clean()

    def test_fecha_fin_posterior_o_vacia_es_valida(self):
        inicio = timezone.now()
        self.nuevo(fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=1)).full_clean()
        self.nuevo(fecha_inicio=inicio, fecha_fin=None).full_clean()
