"""Etapa 3d: caja por turno, obligatoria para cobrar en la tienda."""
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from productos.models import (
    DetalleVenta, Devolucion, LineaDevolucion, MovimientoCaja, Pago, TurnoCaja, Variacion, Venta,
)

from .factories import (
    abrir_turno, crear_pedido_online, crear_usuario, crear_variacion, crear_venta, pagar,
    registrar_pago,
)


def recargar(obj):
    return type(obj).objects.get(pk=obj.pk)


class BaseCaja(TestCase):
    def setUp(self):
        self.cajero = crear_usuario("cajero", staff=True)
        self.v = crear_variacion(stock=10)  # 119.000

    def venta_con(self, cantidad=1, vendedor=None):
        venta = crear_venta(vendedor or self.cajero)
        DetalleVenta.objects.create(venta=venta, variacion=self.v, cantidad=cantidad)
        return venta


class AbrirTurnoTests(BaseCaja):
    def test_un_turno_abierto_por_vendedor(self):
        TurnoCaja.abrir(self.cajero, Decimal('100000'))
        with self.assertRaises(ValidationError):
            TurnoCaja.abrir(self.cajero, Decimal('0'))
        TurnoCaja.abrir(crear_usuario("otro"), Decimal('0'))  # Otro vendedor sí
        self.assertEqual(TurnoCaja.objects.filter(estado='ABIERTO').count(), 2)

    def test_base_no_negativa(self):
        with self.assertRaises(ValidationError):
            TurnoCaja.abrir(self.cajero, Decimal('-1'))

    def test_al_cerrar_puede_abrir_otro(self):
        turno = TurnoCaja.abrir(self.cajero, Decimal('0'))
        turno.cerrar(Decimal('0'), '', self.cajero)
        self.assertIsNotNone(TurnoCaja.abrir(self.cajero, Decimal('0')))


class CobrarExigeTurnoTests(BaseCaja):
    def test_sin_turno_no_se_cobra(self):
        venta = self.venta_con()
        pago = registrar_pago(venta)
        with self.assertRaises(ValidationError) as ctx:
            pago.confirmar(self.cajero)
        self.assertIn("Abre tu turno", " ".join(ctx.exception.messages))
        self.assertEqual(recargar(pago).estado, Pago.Estado.PENDIENTE)
        self.assertEqual(recargar(venta).estado, Venta.Estado.ABIERTA)
        self.assertEqual(Variacion.objects.get(pk=self.v.pk).stock, 10)

    def test_sin_usuario_no_se_cobra(self):
        pago = registrar_pago(self.venta_con())
        with self.assertRaises(ValidationError):
            pago.confirmar()

    def test_el_pago_queda_en_el_turno_de_quien_cobra(self):
        otro = crear_usuario("otro")
        turno_otro = abrir_turno(otro)
        venta = self.venta_con()  # Vendió el cajero, cobra "otro"
        pago = registrar_pago(venta)
        pago.confirmar(otro)
        self.assertEqual(recargar(pago).turno, turno_otro)

    def test_turno_cerrado_no_cobra(self):
        turno = abrir_turno(self.cajero)
        turno.cerrar(Decimal('0'), '', self.cajero)
        with self.assertRaises(ValidationError):
            registrar_pago(self.venta_con()).confirmar(self.cajero)

    def test_pedido_en_linea_no_necesita_turno(self):
        pedido = crear_pedido_online()
        DetalleVenta.objects.create(venta=pedido, variacion=self.v, cantidad=1)
        pago = registrar_pago(pedido)
        pago.confirmar()
        self.assertIsNone(recargar(pago).turno)
        self.assertEqual(recargar(pedido).estado, Venta.Estado.PAGADA)


class ResumenTests(BaseCaja):
    def test_efectivo_esperado(self):
        turno = abrir_turno(self.cajero, "100000")
        pagar(self.venta_con())                                    # + 119.000 efectivo
        pagar(self.venta_con(), metodo=Pago.Metodo.TARJETA)        # tarjeta: solo resumen
        pagar(self.venta_con(), metodo=Pago.Metodo.TRANSFERENCIA)  # transferencia: solo resumen
        turno.registrar_movimiento('INGRESO', '50000', "Monedas para cambio", self.cajero)
        turno.registrar_movimiento('RETIRO', '20000', "Pago de domicilio", self.cajero)

        venta = Venta.objects.filter(pagos__metodo='EFECTIVO').get()
        d = Devolucion.objects.create(venta=venta, motivo="x", forma_reembolso='REEMBOLSO',
                                      metodo_reembolso='EFECTIVO')
        LineaDevolucion.objects.create(devolucion=d, detalle_venta=venta.detalles.get(), cantidad=1)
        d.confirmar(self.cajero)                                   # − 119.000 efectivo

        r = turno.resumen()
        self.assertEqual(r['cobros_por_metodo'], {
            'EFECTIVO': Decimal('119000.00'), 'TARJETA': Decimal('119000.00'),
            'TRANSFERENCIA': Decimal('119000.00'),
        })
        self.assertEqual(r['reembolsos_por_metodo'], {'EFECTIVO': Decimal('119000.00')})
        self.assertEqual(r['efectivo_esperado'], Decimal('130000.00'))  # 100+119+50−20−119

    def test_reembolso_de_pago_en_efectivo_sale_de_la_caja(self):
        turno = abrir_turno(self.cajero, "0")
        venta = pagar(self.venta_con())
        venta.cancelar("Se arrepintió", self.cajero)
        pago = venta.pagos.get()
        otro = crear_usuario("otro")
        with self.assertRaises(ValidationError):
            pago.marcar_reembolsado(otro)  # Sin turno abierto
        pago.marcar_reembolsado(self.cajero)
        self.assertEqual(recargar(pago).turno_reembolso, turno)
        self.assertEqual(turno.resumen()['efectivo_esperado'], Decimal('0.00'))

    def test_devolucion_en_efectivo_exige_turno(self):
        venta = pagar(self.venta_con())
        TurnoCaja.objects.filter(usuario=self.cajero).get().cerrar(Decimal('119000'), '', self.cajero)
        d = Devolucion.objects.create(venta=venta, motivo="x", forma_reembolso='REEMBOLSO',
                                      metodo_reembolso='EFECTIVO')
        LineaDevolucion.objects.create(devolucion=d, detalle_venta=venta.detalles.get(), cantidad=1)
        with self.assertRaises(ValidationError):
            d.confirmar(self.cajero)
        # Con tarjeta no hace falta turno
        d2 = Devolucion.objects.create(venta=venta, motivo="x", forma_reembolso='REEMBOLSO',
                                       metodo_reembolso='TARJETA')
        LineaDevolucion.objects.create(devolucion=d2, detalle_venta=venta.detalles.get(), cantidad=1)
        d2.confirmar(self.cajero)
        self.assertIsNone(recargar(d2).turno)


class MovimientosCajaTests(BaseCaja):
    def setUp(self):
        super().setUp()
        self.turno = abrir_turno(self.cajero, "50000")

    def test_retiro_no_supera_el_efectivo(self):
        with self.assertRaises(ValidationError):
            self.turno.registrar_movimiento('RETIRO', '50001', "Banco", self.cajero)
        self.turno.registrar_movimiento('RETIRO', '50000', "Banco", self.cajero)
        self.assertEqual(self.turno.resumen()['efectivo_esperado'], Decimal('0.00'))

    def test_motivo_y_monto(self):
        with self.assertRaises(ValidationError):
            self.turno.registrar_movimiento('INGRESO', '1000', "  ", self.cajero)
        with self.assertRaises(ValidationError):
            self.turno.registrar_movimiento('INGRESO', '0', "x", self.cajero)

    def test_otro_vendedor_no_mueve_mi_caja(self):
        with self.assertRaises(ValidationError):
            self.turno.registrar_movimiento('INGRESO', '1000', "x", crear_usuario("otro"))
        admin = crear_usuario("jefe", superuser=True)
        self.turno.registrar_movimiento('INGRESO', '1000', "x", admin)

    def test_no_se_modifican_ni_borran(self):
        mov = self.turno.registrar_movimiento('INGRESO', '1000', "x", self.cajero)
        with self.assertRaises(ValidationError):
            mov.save()
        with self.assertRaises(ValidationError):
            mov.delete()


class CerrarTurnoTests(BaseCaja):
    def setUp(self):
        super().setUp()
        self.turno = abrir_turno(self.cajero, "100000")
        pagar(self.venta_con())  # Esperado 219.000

    def test_cierre_sin_diferencia(self):
        self.assertEqual(self.turno.cerrar(Decimal('219000'), '', self.cajero), 0)
        t = recargar(self.turno)
        self.assertEqual((t.estado, t.efectivo_esperado, t.diferencia, t.cerrado_por),
                         ('CERRADO', Decimal('219000.00'), Decimal('0.00'), self.cajero))

    def test_con_diferencia_exige_nota(self):
        with self.assertRaises(ValidationError):
            self.turno.cerrar(Decimal('210000'), '  ', self.cajero)
        self.assertEqual(recargar(self.turno).estado, 'ABIERTO')
        self.turno.cerrar(Decimal('210000'), 'Se dio mal un cambio', self.cajero)
        t = recargar(self.turno)
        self.assertEqual((t.diferencia, t.nota_cierre), (Decimal('-9000.00'), 'Se dio mal un cambio'))

    def test_cerrado_no_se_modifica(self):
        self.turno.cerrar(Decimal('219000'), '', self.cajero)
        with self.assertRaises(ValidationError):
            recargar(self.turno).cerrar(Decimal('219000'), '', self.cajero)
        with self.assertRaises(ValidationError):
            self.turno.registrar_movimiento('INGRESO', '1', "x", self.cajero)
        t = recargar(self.turno)
        t.efectivo_inicial = Decimal('0')
        with self.assertRaises(ValidationError):
            t.save()
        with self.assertRaises(ValidationError):
            t.delete()
        with self.assertRaises(ValidationError):
            TurnoCaja.objects.all().delete()

    def test_solo_el_dueno_o_un_administrador_cierra(self):
        with self.assertRaises(ValidationError):
            self.turno.cerrar(Decimal('219000'), '', crear_usuario("otro"))
        self.turno.cerrar(Decimal('219000'), '', crear_usuario("jefe", superuser=True))
        self.assertEqual(recargar(self.turno).estado, 'CERRADO')


class AdminCajaTests(BaseCaja):
    def setUp(self):
        super().setUp()
        self.cajero.rol = 'VENDEDOR'
        self.cajero.save()
        self.cajero.user_permissions.set(Permission.objects.filter(
            content_type__app_label='productos', content_type__model__in=['turnocaja', 'movimientocaja'],
        ))
        self.client.force_login(self.cajero)

    def test_abrir_desde_el_admin(self):
        url = reverse('admin:productos_turnocaja_add')
        resp = self.client.post(url, {'efectivo_inicial': '80000'})
        self.assertEqual(resp.status_code, 302)
        turno = TurnoCaja.objects.get()
        self.assertEqual((turno.usuario, turno.efectivo_inicial), (self.cajero, Decimal('80000.00')))
        resp = self.client.post(url, {'efectivo_inicial': '0'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ya tienes un turno de caja abierto")

    def test_cierre_ciego_para_el_vendedor(self):
        turno = abrir_turno(self.cajero, "80000")
        url = reverse('admin:productos_turnocaja_change', args=[turno.pk])
        self.assertNotContains(self.client.get(url), "Efectivo esperado")
        admin = crear_usuario("jefe", superuser=True)
        self.client.force_login(admin)
        self.assertContains(self.client.get(url), "Efectivo esperado")

    def datos_cierre(self, **extra):
        datos = {
            'movimientos-TOTAL_FORMS': 0, 'movimientos-INITIAL_FORMS': 0,
            'movimientos-MIN_NUM_FORMS': 0, 'movimientos-MAX_NUM_FORMS': 1000,
        }
        datos.update(extra)
        return datos

    def test_cerrar_desde_el_admin(self):
        turno = abrir_turno(self.cajero, "80000")
        url = reverse('admin:productos_turnocaja_change', args=[turno.pk])
        resp = self.client.post(url, self.datos_cierre(cerrar_turno='on', efectivo_contado_cierre='70000'),
                                follow=True)
        self.assertContains(resp, "escribe una nota")
        self.assertEqual(recargar(turno).estado, 'ABIERTO')
        resp = self.client.post(url, self.datos_cierre(
            cerrar_turno='on', efectivo_contado_cierre='70000', nota_de_cierre='Faltante'), follow=True)
        self.assertEqual(recargar(turno).estado, 'CERRADO')
        self.assertContains(resp, "Faltante")
        # Cerrado: ya se ve el esperado y la diferencia, pero no se edita
        resp = self.client.get(url)
        self.assertContains(resp, "Efectivo esperado")
        self.assertNotContains(resp, 'name="_save"')

    def test_retiro_desde_el_admin_respeta_el_efectivo(self):
        turno = abrir_turno(self.cajero, "10000")
        url = reverse('admin:productos_turnocaja_change', args=[turno.pk])
        fila = {'movimientos-TOTAL_FORMS': 1, 'movimientos-0-tipo': 'RETIRO',
                'movimientos-0-monto': '20000', 'movimientos-0-motivo': 'Banco',
                'movimientos-0-turno': turno.pk}
        resp = self.client.post(url, self.datos_cierre(**fila), follow=True)
        self.assertContains(resp, "No se puede retirar más")
        self.assertFalse(MovimientoCaja.objects.exists())
        fila['movimientos-0-monto'] = '5000'
        self.client.post(url, self.datos_cierre(**fila))
        self.assertEqual(MovimientoCaja.objects.get().usuario, self.cajero)

    def test_vendedor_solo_ve_sus_turnos(self):
        abrir_turno(self.cajero)
        ajeno = abrir_turno(crear_usuario("otro"))
        resp = self.client.get(reverse('admin:productos_turnocaja_changelist'))
        self.assertContains(resp, "cajero")
        self.assertEqual(
            self.client.get(reverse('admin:productos_turnocaja_change', args=[ajeno.pk])).status_code, 302,
        )
