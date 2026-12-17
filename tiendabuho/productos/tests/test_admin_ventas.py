"""Admin de ventas: errores como mensajes de formulario, nunca como error 500."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from productos.models import DetalleVenta, Pago, Variacion, Venta

from .factories import abrir_turno, crear_usuario, crear_variacion, crear_venta, pagar, registrar_pago


class AdminVentasTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario("jefe", superuser=True)
        self.client.force_login(self.admin)
        abrir_turno(self.admin)  # Para cobrar en la tienda
        self.v = crear_variacion(stock=5)  # 119.000 por unidad

    def datos(self, detalles=(), pagos=(), venta=None, **extra):
        ahora = timezone.localtime()
        data = {
            'vendedor': self.admin.pk, 'cliente': '', 'nombre_cliente': 'Cliente',
            'email_cliente': '', 'telefono_cliente': '',
            'fecha_venta_0': ahora.strftime('%d/%m/%Y'), 'fecha_venta_1': ahora.strftime('%H:%M:%S'),
            'tipo_envio': 'LOCAL', 'direccion_envio': '', 'ciudad_envio': '', 'notas': '',
        }
        if venta is None:
            data['canal'] = 'TIENDA'
        data.update(extra)
        for prefijo, filas, iniciales in (
            ('detalles', detalles, sum(1 for f in detalles if 'id' in f)),
            ('pagos', pagos, sum(1 for f in pagos if 'id' in f)),
        ):
            data[f'{prefijo}-TOTAL_FORMS'] = len(filas)
            data[f'{prefijo}-INITIAL_FORMS'] = iniciales
            data[f'{prefijo}-MIN_NUM_FORMS'] = 0
            data[f'{prefijo}-MAX_NUM_FORMS'] = 1000
            for i, fila in enumerate(filas):
                for campo, valor in fila.items():
                    data[f'{prefijo}-{i}-{campo}'] = valor
                if venta is not None:
                    data[f'{prefijo}-{i}-venta'] = venta.pk
        return data

    def stock(self):
        return Variacion.objects.get(pk=self.v.pk).stock

    def test_crear_y_cobrar_una_venta_en_un_solo_guardado(self):
        resp = self.client.post(reverse('admin:productos_venta_add'), self.datos(
            detalles=[{'variacion': self.v.pk, 'cantidad': 2}],
            pagos=[{'metodo': 'EFECTIVO', 'monto': '238000', 'referencia': 'CAJA-1', 'confirmar_ahora': 'on'}],
        ))
        self.assertEqual(resp.status_code, 302)
        venta = Venta.objects.get()
        self.assertEqual(venta.estado, Venta.Estado.PAGADA)
        self.assertEqual(venta.total_venta, Decimal('238000.00'))
        self.assertEqual(self.stock(), 3)

    def test_agregar_mas_de_lo_disponible_muestra_error(self):
        resp = self.client.post(reverse('admin:productos_venta_add'), self.datos(
            detalles=[{'variacion': self.v.pk, 'cantidad': 3}, {'variacion': self.v.pk, 'cantidad': 3}],
        ))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertFalse(Venta.objects.exists())

    def test_bajar_la_cantidad_y_cobrar_en_el_mismo_guardado(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        otra = crear_venta(crear_usuario("caja2"))
        DetalleVenta.objects.create(venta=otra, variacion=self.v, cantidad=4)
        pagar(otra)  # quedan 1
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos(
                detalles=[{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 1}],
                pagos=[{'metodo': 'EFECTIVO', 'monto': '119000', 'referencia': 'CAJA-2', 'confirmar_ahora': 'on'}],
                venta=venta,
            ), follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        venta.refresh_from_db()
        # La cantidad bajó a 1 y había 1 disponible: se cobra
        self.assertEqual(venta.estado, Venta.Estado.PAGADA)
        self.assertEqual(self.stock(), 0)

    def test_pago_que_no_alcanza_por_falta_de_unidades_queda_pendiente(self):
        venta = crear_venta(self.admin)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=3)
        pago = registrar_pago(venta, referencia='CAJA-3')
        otra = crear_venta(crear_usuario("caja2"))
        DetalleVenta.objects.create(venta=otra, variacion=self.v, cantidad=2)
        pagar(otra)
        Variacion.objects.filter(pk=self.v.pk).update(stock=2)  # alguien más se llevó unidades
        resp = self.client.post(
            reverse('admin:productos_venta_changelist'),
            {'action': 'confirmar_pagos_pendientes', '_selected_action': [venta.pk]}, follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Stock insuficiente")
        self.assertEqual(Pago.objects.get(pk=pago.pk).estado, Pago.Estado.PENDIENTE)
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, Venta.Estado.ABIERTA)

    def test_cancelar_desde_el_admin_exige_motivo(self):
        venta = crear_venta(self.admin)
        url = reverse('admin:productos_venta_change', args=[venta.pk])
        resp = self.client.post(url, self.datos(venta=venta, cancelar_venta='on', motivo_de_cancelacion=''))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Indica el motivo")
        self.assertEqual(Venta.objects.get(pk=venta.pk).estado, Venta.Estado.ABIERTA)

    def test_cancelar_una_venta_pagada_desde_el_admin(self):
        venta = crear_venta(self.admin)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=2)
        venta = pagar(venta)
        resp = self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos(venta=venta, cancelar_venta='on', motivo_de_cancelacion='Cobro duplicado'),
        )
        self.assertEqual(resp.status_code, 302)
        venta.refresh_from_db()
        self.assertEqual(venta.estado, Venta.Estado.CANCELADA)
        self.assertEqual(venta.motivo_cancelacion, 'Cobro duplicado')
        self.assertEqual(venta.cancelada_por, self.admin)
        self.assertEqual(self.stock(), 5)

    def test_una_venta_pagada_no_cambia_sus_productos_desde_el_admin(self):
        venta = crear_venta(self.admin)
        d = DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        venta = pagar(venta)
        self.client.post(
            reverse('admin:productos_venta_change', args=[venta.pk]),
            self.datos(detalles=[{'id': d.pk, 'variacion': self.v.pk, 'cantidad': 4}], venta=venta),
        )
        self.assertEqual(DetalleVenta.objects.get(pk=d.pk).cantidad, 1)
        self.assertEqual(self.stock(), 4)

    def test_las_ventas_no_se_borran_desde_el_admin(self):
        venta = crear_venta(self.admin)
        resp = self.client.get(reverse('admin:productos_venta_delete', args=[venta.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_un_vendedor_no_ve_el_costo_en_el_detalle(self):
        vendedor = crear_usuario("vende")
        vendedor.is_staff = True
        vendedor.save()
        from django.contrib.auth.models import Permission
        vendedor.user_permissions.set(Permission.objects.filter(
            codename__in=['view_venta', 'change_venta', 'view_detalleventa', 'view_pago']
        ))
        venta = crear_venta(vendedor)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=1)
        url = reverse('admin:productos_venta_change', args=[venta.pk])

        self.client.force_login(vendedor)
        self.assertNotContains(self.client.get(url), "Costo unitario")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(url), "Costo unitario")
