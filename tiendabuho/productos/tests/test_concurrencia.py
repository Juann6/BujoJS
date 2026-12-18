"""
Sobreventa con operaciones simultáneas reales (hilos con conexiones distintas
a PostgreSQL). Comprueba que select_for_update serializa el acceso al stock.
"""
import threading

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TransactionTestCase

from productos.models import DetalleVenta, MovimientoInventario, Variacion, Venta

from .factories import abrir_turno, crear_pedido_online, crear_usuario, crear_variacion, crear_venta, registrar_pago


def en_paralelo(*funciones):
    """Ejecuta las funciones a la vez y devuelve 'ok' o el tipo de error de cada una."""
    barrera = threading.Barrier(len(funciones))
    resultados = [None] * len(funciones)

    def correr(i, funcion):
        try:
            barrera.wait()
            funcion()
            resultados[i] = 'ok'
        except ValidationError:
            resultados[i] = 'sin_stock'
        finally:
            connection.close()

    hilos = [threading.Thread(target=correr, args=(i, f)) for i, f in enumerate(funciones)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=30)
    return resultados


class SobreventaConcurrenteTests(TransactionTestCase):
    def test_dos_cajas_cobran_la_ultima_unidad_a_la_vez(self):
        v = crear_variacion(stock=1)
        pagos = []
        for nombre in ("caja1", "caja2"):
            cajero = crear_usuario(nombre)
            abrir_turno(cajero)
            venta = crear_venta(cajero)
            DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=1)
            pagos.append((registrar_pago(venta), cajero))

        resultados = en_paralelo(*((lambda p=p, c=c: p.confirmar(c)) for p, c in pagos))

        self.assertEqual(sorted(resultados), ['ok', 'sin_stock'])
        self.assertEqual(Variacion.objects.get(pk=v.pk).stock, 0)
        self.assertEqual(Venta.objects.filter(estado=Venta.Estado.PAGADA).count(), 1)
        self.assertEqual(MovimientoInventario.objects.filter(tipo='VENTA').count(), 1)

    def test_dos_pedidos_en_linea_apartan_la_ultima_unidad_a_la_vez(self):
        v = crear_variacion(stock=1)
        pedidos = [crear_pedido_online(), crear_pedido_online()]

        resultados = en_paralelo(*(
            (lambda p=p: DetalleVenta.objects.create(venta=p, variacion=v, cantidad=1))
            for p in pedidos
        ))

        self.assertEqual(sorted(resultados), ['ok', 'sin_stock'])
        self.assertEqual(DetalleVenta.objects.count(), 1)
        self.assertEqual(Variacion.objects.get(pk=v.pk).disponibles, 0)


class CompraConcurrenteTests(TransactionTestCase):
    def test_recibir_la_misma_compra_dos_veces_a_la_vez(self):
        from productos.models import Compra

        from .factories import crear_compra

        v = crear_variacion(stock=10)
        compra = crear_compra([(v, 10, "80000")])
        copias = [Compra.objects.get(pk=compra.pk) for _ in range(2)]

        resultados = en_paralelo(*(c.recibir for c in copias))

        self.assertEqual(resultados, ['ok', 'ok'])  # La segunda no hace nada
        v = Variacion.objects.get(pk=v.pk)
        self.assertEqual(v.stock, 20)
        self.assertEqual(str(v.costo_promedio), '75000.00')
        self.assertEqual(MovimientoInventario.objects.filter(compra=compra).count(), 1)


class DevolucionConcurrenteTests(TransactionTestCase):
    def test_dos_devoluciones_de_las_mismas_unidades_a_la_vez(self):
        from productos.models import Devolucion, LineaDevolucion

        from .factories import pagar

        usuario = crear_usuario("caja")
        v = crear_variacion(stock=5)
        venta = crear_venta(usuario)
        detalle = DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=2)
        pagar(venta)
        devoluciones = []
        for _ in range(2):
            d = Devolucion.objects.create(venta=venta, motivo="x", forma_reembolso='SALDO_A_FAVOR')
            LineaDevolucion.objects.create(devolucion=d, detalle_venta=detalle, cantidad=2)
            devoluciones.append(d)

        resultados = en_paralelo(*(lambda d=d: d.confirmar(usuario) for d in devoluciones))

        self.assertEqual(sorted(resultados), ['ok', 'sin_stock'])  # La segunda: "máximo 0"
        self.assertEqual(Variacion.objects.get(pk=v.pk).stock, 5)
        self.assertEqual(Devolucion.objects.filter(estado='CONFIRMADA').count(), 1)


class CajaConcurrenteTests(TransactionTestCase):
    def test_cerrar_el_turno_mientras_se_cobra(self):
        from decimal import Decimal

        from django.db.models import Sum

        from productos.models import Pago, TurnoCaja

        cajero = crear_usuario("caja")
        turno = abrir_turno(cajero, "100000")
        v = crear_variacion(stock=5)
        venta = crear_venta(cajero)
        DetalleVenta.objects.create(venta=venta, variacion=v, cantidad=1)
        pago = registrar_pago(venta)

        resultados = en_paralelo(
            lambda: pago.confirmar(cajero),
            lambda: TurnoCaja.objects.get(pk=turno.pk).cerrar(Decimal('100000'), 'conteo', cajero),
        )

        self.assertEqual(resultados[1], 'ok')
        turno = TurnoCaja.objects.get(pk=turno.pk)
        cobrado = Pago.objects.filter(turno=turno).aggregate(t=Sum('monto'))['t'] or Decimal('0')
        # El cierre incluye exactamente lo que quedó cobrado en el turno
        self.assertEqual(turno.efectivo_esperado, Decimal('100000') + cobrado)
        if resultados[0] == 'ok':
            self.assertEqual(cobrado, Decimal('119000.00'))
        else:
            self.assertEqual(Pago.objects.get(pk=pago.pk).estado, 'PENDIENTE')
