from decimal import Decimal

from django.contrib import admin
from django.test import RequestFactory, TestCase

from productos.admin import VariacionAdmin
from productos.models import HistorialPrecio, Variacion

from .factories import crear_descuento, crear_usuario, crear_variacion


class HistorialPrecioTests(TestCase):
    def setUp(self):
        self.v = crear_variacion()  # compra 70.000 -> final 119.000

    def test_crear_una_variacion_no_registra_cambios(self):
        self.assertFalse(HistorialPrecio.objects.exists())

    def test_cambiar_el_precio_de_compra_registra_ambos(self):
        self.v.precio_compra = Decimal('35000')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.variacion, self.v)
        self.assertEqual(h.tipo_cambio, 'ambos')
        self.assertEqual(h.precio_compra_anterior, Decimal('70000.00'))
        self.assertEqual(h.precio_compra_nuevo, Decimal('35000.00'))
        self.assertEqual(h.precio_venta_anterior, Decimal('119000.00'))
        self.assertEqual(h.precio_venta_nuevo, Decimal('59500.00'))

    def test_cambiar_solo_la_compra_sin_cambiar_el_final_registra_compra(self):
        # El costo total no cambia: 60.000 + 10.000 = 70.000
        self.v.precio_compra = Decimal('60000')
        self.v.costo_fijo_unitario = Decimal('10000')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.tipo_cambio, 'compra')
        self.assertEqual(h.precio_venta_anterior, h.precio_venta_nuevo)

    def test_cambiar_el_margen_registra_venta(self):
        self.v.porcentaje_ganancia = Decimal('50')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.tipo_cambio, 'venta')
        self.assertEqual(h.precio_venta_nuevo, Decimal('166600.00'))

    def test_asignar_un_descuento_registra_el_precio_final_al_cliente(self):
        self.v.descuento_aplicado = crear_descuento(valor="20")
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.tipo_cambio, 'venta')
        self.assertEqual(h.precio_venta_nuevo, Decimal('95200.00'))

    def test_cambiar_el_iva_registra_venta(self):
        self.v.iva_porcentaje = Decimal('5')
        self.v.save()
        self.assertEqual(HistorialPrecio.objects.get().precio_venta_nuevo, Decimal('105000.00'))

    def test_cambios_que_no_afectan_el_precio_no_se_registran(self):
        from productos.models import Talla
        self.v.talla = Talla.objects.create(nombre="XL")
        self.v.save()
        self.v.save()
        self.assertFalse(HistorialPrecio.objects.exists())

    def test_guarda_usuario_y_razon(self):
        usuario = crear_usuario("jefe", superuser=True)
        self.v.precio_compra = Decimal('35000')
        self.v._usuario_cambio = usuario
        self.v._razon_cambio = "Nuevo proveedor"
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.usuario, usuario)
        self.assertEqual(h.razon_cambio, "Nuevo proveedor")

    def test_varios_cambios_quedan_en_orden(self):
        for compra in ('60000', '50000', '40000'):
            self.v.precio_compra = Decimal(compra)
            self.v.save()
        nuevos = list(
            HistorialPrecio.objects.order_by('id').values_list('precio_compra_nuevo', flat=True)
        )
        self.assertEqual(nuevos, [Decimal('60000.00'), Decimal('50000.00'), Decimal('40000.00')])

    def test_el_admin_registra_el_usuario_que_cambia_el_precio(self):
        usuario = crear_usuario("jefe", superuser=True)
        request = RequestFactory().post('/')
        request.user = usuario
        obj = Variacion.objects.get(pk=self.v.pk)
        obj.precio_compra = Decimal('35000')
        VariacionAdmin(Variacion, admin.site).save_model(request, obj, form=None, change=True)
        self.assertEqual(HistorialPrecio.objects.get().usuario, usuario)
