"""
Reportes (solo administradores). Parámetros comunes: ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD
(por defecto, los últimos 30 días, incluidos).

- Una venta cuenta en la fecha en que se pagó (pagada, enviada o entregada).
- Una devolución o cambio cuenta en la fecha en que se confirmó y se descuenta.
- Los montos de ganancia van SIN IVA; el envío no entra en la ganancia por producto.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.response import Response as RespuestaDRF
from rest_framework.views import APIView

from productos.finanzas import fecha_acreditacion
from productos.models import (
    Compra, DetalleVenta, Devolucion, Gasto, LineaDevolucion, Pago, TurnoCaja, Variacion, Venta,
    unidades_apartadas,
)

from productos.serializers.base import montos_a_texto

from ..permisos import EsAdministrador


def Response(datos):
    """Los montos van como texto con 2 decimales, igual que en el resto de la API."""
    return RespuestaDRF(montos_a_texto(datos))

CERO = Decimal('0.00')
DINERO = DecimalField(max_digits=16, decimal_places=2)
ESTADOS_VENDIDOS = [Venta.Estado.PAGADA, Venta.Estado.ENVIADA, Venta.Estado.ENTREGADA]


def multiplicar(a, b):
    return ExpressionWrapper(F(a) * F(b), output_field=DINERO)


# Valor de una línea vendida con el descuento manual ya restado
VALOR_LINEA_CON_IVA = ExpressionWrapper(F('cantidad') * F('precio_final') - F('descuento_manual'), output_field=DINERO)
INGRESO_LINEA_SIN_IVA = ExpressionWrapper(
    F('cantidad') * F('precio_sin_iva') - F('descuento_manual_sin_iva'), output_field=DINERO,
)
# Ingreso sin IVA que se devuelve: lo pagado por unidad (con el descuento manual repartido)
INGRESO_DEVUELTO_SIN_IVA = ExpressionWrapper(
    F('cantidad') * (F('detalle_venta__precio_sin_iva')
                     - F('detalle_venta__descuento_manual_sin_iva') / F('detalle_venta__cantidad')),
    output_field=DINERO,
)


class RangoFechas(serializers.Serializer):
    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)

    def validate(self, attrs):
        attrs.setdefault('hasta', timezone.localdate())
        attrs.setdefault('desde', attrs['hasta'] - timedelta(days=29))
        if attrs['desde'] > attrs['hasta']:
            raise serializers.ValidationError("'desde' debe ser anterior o igual a 'hasta'.")
        return attrs


PARAMETROS_FECHAS = [
    OpenApiParameter('desde', str, description="AAAA-MM-DD (por defecto, hace 29 días)"),
    OpenApiParameter('hasta', str, description="AAAA-MM-DD (por defecto, hoy)"),
]


class ReporteBase(APIView):
    permission_classes = [EsAdministrador]
    agrupaciones = {}
    agrupar_por_defecto = None

    def parametros(self, request):
        rango = RangoFechas(data=request.query_params)
        rango.is_valid(raise_exception=True)
        datos = dict(rango.validated_data)
        if self.agrupaciones:
            agrupar = request.query_params.get('agrupar', self.agrupar_por_defecto)
            if agrupar not in self.agrupaciones:
                raise serializers.ValidationError(
                    {'agrupar': f"Usa una de: {', '.join(self.agrupaciones)}."}
                )
            datos['agrupar'] = agrupar
        return datos

    @staticmethod
    def ventas(d):
        return Venta.objects.filter(
            estado__in=ESTADOS_VENDIDOS, fecha_pago__date__gte=d['desde'], fecha_pago__date__lte=d['hasta'],
        )

    @staticmethod
    def devoluciones(d):
        return Devolucion.objects.filter(
            estado=Devolucion.Estado.CONFIRMADA,
            fecha_confirmacion__date__gte=d['desde'], fecha_confirmacion__date__lte=d['hasta'],
        )

    @staticmethod
    def periodo(valor):
        return valor.date().isoformat() if hasattr(valor, 'date') else valor


TRUNCAR = {'dia': TruncDay, 'mes': TruncMonth}


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=PARAMETROS_FECHAS + [
    OpenApiParameter('agrupar', str, enum=['dia', 'mes'], description="Por defecto: dia")])
class ReporteVentasView(ReporteBase):
    """
    Total vendido, número de ventas y ticket promedio por período, canal y
    origen, menos devoluciones. Incluye la lista de descuentos manuales dados
    en caja (quién, cuánto y por qué).
    """
    agrupaciones = TRUNCAR
    agrupar_por_defecto = 'dia'

    def get(self, request):
        d = self.parametros(request)
        truncar = TRUNCAR[d['agrupar']]
        filas = {}

        def fila(periodo, canal):
            clave = (self.periodo(periodo), canal)
            return filas.setdefault(clave, {
                'periodo': clave[0], 'canal': canal, 'numero_ventas': 0,
                'total_vendido': CERO, 'envios': CERO, 'devoluciones': CERO,
            })

        for v in (self.ventas(d).annotate(p=truncar('fecha_pago')).values('p', 'canal')
                  .annotate(n=Count('id'), total=Sum('total_venta'), envio=Sum('costo_envio'))):
            f = fila(v['p'], v['canal'])
            f.update(numero_ventas=v['n'], total_vendido=v['total'], envios=v['envio'])
        for x in (self.devoluciones(d).annotate(p=truncar('fecha_confirmacion')).values('p', 'venta__canal')
                  .annotate(total=Sum('valor_total'))):
            fila(x['p'], x['venta__canal'])['devoluciones'] = x['total']

        por_periodo = sorted(filas.values(), key=lambda f: (f['periodo'], f['canal']))
        por_canal = {}
        for f in por_periodo:
            f['neto'] = f['total_vendido'] - f['devoluciones']
            c = por_canal.setdefault(f['canal'], {'canal': f['canal'], 'numero_ventas': 0,
                                                  'total_vendido': CERO, 'devoluciones': CERO})
            c['numero_ventas'] += f['numero_ventas']
            c['total_vendido'] += f['total_vendido']
            c['devoluciones'] += f['devoluciones']
        for c in por_canal.values():
            c['neto'] = c['total_vendido'] - c['devoluciones']
            c['ticket_promedio'] = (c['total_vendido'] / c['numero_ventas']).quantize(CERO) if c['numero_ventas'] else CERO

        por_origen = {}
        for v in self.ventas(d).values('origen').annotate(n=Count('id'), total=Sum('total_venta')):
            por_origen[v['origen']] = {'origen': v['origen'], 'numero_ventas': v['n'],
                                       'total_vendido': v['total'], 'devoluciones': CERO}
        for x in self.devoluciones(d).values('venta__origen').annotate(total=Sum('valor_total')):
            o = por_origen.setdefault(x['venta__origen'], {'origen': x['venta__origen'], 'numero_ventas': 0,
                                                           'total_vendido': CERO, 'devoluciones': CERO})
            o['devoluciones'] = x['total']
        etiquetas = dict(Venta.Origen.choices)
        for o in por_origen.values():
            o['nombre'] = etiquetas.get(o['origen'], o['origen'])
            o['neto'] = o['total_vendido'] - o['devoluciones']
            o['ticket_promedio'] = (o['total_vendido'] / o['numero_ventas']).quantize(CERO) if o['numero_ventas'] else CERO

        descuentos = [{
            'venta': x.venta_id, 'fecha_pago': x.venta.fecha_pago, 'detalle': x.pk,
            'producto': x.variacion.producto.nombre, 'sku': x.variacion.sku, 'cantidad': x.cantidad,
            'precio_linea': x.total_bruto, 'descuento_manual': x.descuento_manual, 'total_linea': x.total_linea,
            'motivo': x.descuento_manual_motivo,
            'dado_por': x.descuento_manual_por.username if x.descuento_manual_por else None,
        } for x in (DetalleVenta.objects.filter(venta__in=self.ventas(d), descuento_manual__gt=0)
                    .select_related('venta', 'variacion__producto', 'descuento_manual_por')
                    .order_by('venta__fecha_pago', 'pk'))]

        numero = sum(c['numero_ventas'] for c in por_canal.values())
        vendido = sum((c['total_vendido'] for c in por_canal.values()), CERO)
        devuelto = sum((c['devoluciones'] for c in por_canal.values()), CERO)
        return Response({
            'desde': d['desde'], 'hasta': d['hasta'], 'agrupar': d['agrupar'],
            'totales': {
                'numero_ventas': numero, 'total_vendido': vendido, 'devoluciones': devuelto,
                'neto': vendido - devuelto,
                'ticket_promedio': (vendido / numero).quantize(CERO) if numero else CERO,
            },
            'por_canal': sorted(por_canal.values(), key=lambda c: c['canal']),
            'por_origen': sorted(por_origen.values(), key=lambda o: -o['total_vendido']),
            'por_periodo': por_periodo,
            'descuentos_manuales': {
                'total': sum((x['descuento_manual'] for x in descuentos), CERO),
                'cantidad': len(descuentos),
                'detalle': descuentos,
            },
        })


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=PARAMETROS_FECHAS + [
    OpenApiParameter('agrupar', str, enum=['variacion', 'producto'], description="Por defecto: variacion"),
    OpenApiParameter('limite', int, description="Cuántos mostrar (1-100, por defecto 20)")])
class ReporteMasVendidosView(ReporteBase):
    """Ranking por unidades netas (vendidas − devueltas) y valor vendido con IVA."""
    agrupaciones = {
        'variacion': ['variacion_id', 'variacion__sku', 'variacion__producto__nombre',
                      'variacion__color__nombre', 'variacion__talla__nombre'],
        'producto': ['variacion__producto_id', 'variacion__producto__nombre'],
    }
    agrupar_por_defecto = 'variacion'

    def get(self, request):
        d = self.parametros(request)
        try:
            limite = min(max(int(request.query_params.get('limite', 20)), 1), 100)
        except ValueError:
            raise serializers.ValidationError({'limite': "Debe ser un número."})
        campos = self.agrupaciones[d['agrupar']]

        filas = {}
        for x in (DetalleVenta.objects.filter(venta__in=self.ventas(d)).values(*campos)
                  .annotate(vendidas=Sum('cantidad'), valor=Sum(VALOR_LINEA_CON_IVA))):
            clave = x[campos[0]]
            filas[clave] = {**self._datos(x, campos), 'unidades_vendidas': x['vendidas'],
                            'unidades_devueltas': 0, 'valor_vendido': x['valor']}
        campos_linea = ['detalle_venta__' + c for c in campos]
        for x in (LineaDevolucion.objects.filter(devolucion__in=self.devoluciones(d))
                  .values(*campos_linea).annotate(devueltas=Sum('cantidad'))):
            clave = x[campos_linea[0]]
            datos = {c: x['detalle_venta__' + c] for c in campos}
            f = filas.setdefault(clave, {**self._datos(datos, campos), 'unidades_vendidas': 0,
                                         'unidades_devueltas': 0, 'valor_vendido': CERO})
            f['unidades_devueltas'] = x['devueltas']
        for f in filas.values():
            f['unidades_netas'] = f['unidades_vendidas'] - f['unidades_devueltas']
        ranking = sorted(filas.values(), key=lambda f: (-f['unidades_netas'], -f['valor_vendido']))
        return Response({'desde': d['desde'], 'hasta': d['hasta'], 'agrupar': d['agrupar'],
                         'resultados': ranking[:limite]})

    @staticmethod
    def _datos(x, campos):
        nombres = {
            'variacion_id': 'variacion', 'variacion__sku': 'sku', 'variacion__producto__nombre': 'producto',
            'variacion__color__nombre': 'color', 'variacion__talla__nombre': 'talla',
            'variacion__producto_id': 'producto_id',
        }
        return {nombres[c]: x[c] for c in campos}


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=PARAMETROS_FECHAS + [
    OpenApiParameter('agrupar', str, enum=['producto', 'categoria', 'dia', 'mes'],
                     description="Por defecto: producto")])
class ReporteGananciaView(ReporteBase):
    """
    Ganancia = ingresos sin IVA − costo guardado en cada venta.
    Las devoluciones restan sus ingresos; su costo se recupera solo si el
    producto volvió al stock (los dañados quedan como pérdida).
    """
    agrupaciones = {
        'producto': ('variacion__producto_id', 'variacion__producto__nombre'),
        'categoria': ('variacion__producto__categoria_id', 'variacion__producto__categoria__nombre'),
        'dia': TruncDay, 'mes': TruncMonth,
    }
    agrupar_por_defecto = 'producto'

    def get(self, request):
        d = self.parametros(request)
        agrupar = self.agrupaciones[d['agrupar']]
        detalles = DetalleVenta.objects.filter(venta__in=self.ventas(d))
        lineas = LineaDevolucion.objects.filter(devolucion__in=self.devoluciones(d))
        if isinstance(agrupar, tuple):
            detalles = detalles.values(*agrupar)
            lineas = lineas.values(*['detalle_venta__' + c for c in agrupar])
            clave_venta = lambda x: (x[agrupar[0]], x[agrupar[1]])  # noqa: E731
            clave_linea = lambda x: (x['detalle_venta__' + agrupar[0]], x['detalle_venta__' + agrupar[1]])  # noqa: E731
        else:
            detalles = detalles.annotate(p=agrupar('venta__fecha_pago')).values('p')
            lineas = lineas.annotate(p=agrupar('devolucion__fecha_confirmacion')).values('p')
            clave_venta = clave_linea = lambda x: (self.periodo(x['p']), None)  # noqa: E731

        filas = {}

        def fila(clave):
            return filas.setdefault(clave, {'id': clave[0], 'nombre': clave[1], 'ingresos': CERO, 'costo': CERO})

        for x in detalles.annotate(ingresos=Sum(INGRESO_LINEA_SIN_IVA),
                                   costo=Sum(multiplicar('cantidad', 'costo_unitario'))):
            f = fila(clave_venta(x))
            f['ingresos'] += x['ingresos'] or CERO
            f['costo'] += x['costo'] or CERO
        for x in lineas.annotate(
            ingresos=Sum(INGRESO_DEVUELTO_SIN_IVA),
            costo=Sum(multiplicar('cantidad', 'detalle_venta__costo_unitario'), filter=Q(reingresa_stock=True)),
        ):
            f = fila(clave_linea(x))
            f['ingresos'] -= x['ingresos'] or CERO
            f['costo'] -= x['costo'] or CERO

        resultados = []
        for f in filas.values():
            ganancia = f['ingresos'] - f['costo']
            margen = (ganancia / f['ingresos'] * 100).quantize(CERO) if f['ingresos'] else CERO
            if isinstance(agrupar, tuple):
                resultados.append({'id': f['id'], 'nombre': f['nombre'], 'ingresos_sin_iva': f['ingresos'],
                                   'costo': f['costo'], 'ganancia': ganancia, 'margen_porcentaje': margen})
            else:
                resultados.append({'periodo': f['id'], 'ingresos_sin_iva': f['ingresos'], 'costo': f['costo'],
                                   'ganancia': ganancia, 'margen_porcentaje': margen})
        if isinstance(agrupar, tuple):
            resultados.sort(key=lambda r: -r['ganancia'])
        else:
            resultados.sort(key=lambda r: r['periodo'])

        ingresos = sum((r['ingresos_sin_iva'] for r in resultados), CERO)
        costo = sum((r['costo'] for r in resultados), CERO)
        return Response({
            'desde': d['desde'], 'hasta': d['hasta'], 'agrupar': d['agrupar'],
            'totales': {
                'ingresos_sin_iva': ingresos, 'costo': costo, 'ganancia': ingresos - costo,
                'margen_porcentaje': ((ingresos - costo) / ingresos * 100).quantize(CERO) if ingresos else CERO,
            },
            'resultados': resultados,
        })


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=[
    OpenApiParameter('umbral', int, description="Poco stock: disponibles ≤ umbral (por defecto 5)")])
class ReporteInventarioView(ReporteBase):
    """Inventario valorizado (stock × costo promedio) y variaciones con poco stock."""

    def get(self, request):
        try:
            umbral = max(int(request.query_params.get('umbral', 5)), 0)
        except ValueError:
            raise serializers.ValidationError({'umbral': "Debe ser un número."})
        variaciones = list(
            Variacion.objects.select_related('producto__categoria', 'color', 'talla')
            .only('id', 'sku', 'stock', 'costo_promedio', 'producto__nombre', 'producto__categoria__nombre',
                  'color__nombre', 'talla__nombre')
            .order_by('producto__nombre', 'id')
        )
        apartadas = unidades_apartadas([v.pk for v in variaciones])
        por_categoria = {}
        poco_stock = []
        for v in variaciones:
            valor = v.stock * v.costo_promedio
            categoria = v.producto.categoria.nombre if v.producto.categoria else "Sin categoría"
            c = por_categoria.setdefault(categoria, {'categoria': categoria, 'unidades': 0, 'valor': CERO})
            c['unidades'] += v.stock
            c['valor'] += valor
            disponibles = max(v.stock - apartadas.get(v.pk, 0), 0)
            if disponibles <= umbral:
                poco_stock.append({'variacion': v.pk, 'sku': v.sku, 'producto': v.producto.nombre,
                                   'color': v.color.nombre, 'talla': v.talla.nombre,
                                   'stock': v.stock, 'disponibles': disponibles})
        return Response({
            'umbral': umbral,
            'totales': {'unidades': sum(c['unidades'] for c in por_categoria.values()),
                        'valor_inventario': sum((c['valor'] for c in por_categoria.values()), CERO)},
            'por_categoria': sorted(por_categoria.values(), key=lambda c: -c['valor']),
            'poco_stock': sorted(poco_stock, key=lambda p: p['disponibles']),
        })


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=PARAMETROS_FECHAS + [
    OpenApiParameter('usuario', int, description="Solo los turnos de este usuario")])
class ReporteCajaView(ReporteBase):
    """
    Turnos de caja abiertos en el período, con sus diferencias (faltantes y
    sobrantes) y lo cobrado con cada método de pago. Solo el efectivo cuenta
    para el cierre.
    """

    def get(self, request):
        d = self.parametros(request)
        turnos = TurnoCaja.objects.select_related('usuario').filter(
            fecha_apertura__date__gte=d['desde'], fecha_apertura__date__lte=d['hasta'],
        ).order_by('fecha_apertura')
        if request.query_params.get('usuario'):
            turnos = turnos.filter(usuario_id=request.query_params['usuario'])
        cobros = {}
        for x in Pago.objects.filter(turno__in=turnos).values('turno_id', 'metodo').annotate(total=Sum('monto')):
            cobros.setdefault(x['turno_id'], {})[x['metodo']] = x['total']
        filas = [{
            'turno': t.pk, 'usuario': t.usuario.username, 'estado': t.estado,
            'fecha_apertura': t.fecha_apertura, 'fecha_cierre': t.fecha_cierre,
            'efectivo_inicial': t.efectivo_inicial, 'efectivo_esperado': t.efectivo_esperado,
            'efectivo_contado': t.efectivo_contado, 'diferencia': t.diferencia, 'nota_cierre': t.nota_cierre,
            'cobros_por_metodo': cobros.get(t.pk, {}),
        } for t in turnos]
        por_metodo = {}
        for metodos in cobros.values():
            for metodo, total in metodos.items():
                por_metodo[metodo] = por_metodo.get(metodo, CERO) + total
        cerrados = [f for f in filas if f['diferencia'] is not None]
        return Response({
            'desde': d['desde'], 'hasta': d['hasta'],
            'totales': {
                'turnos': len(filas), 'abiertos': len(filas) - len(cerrados),
                'faltantes': sum((f['diferencia'] for f in cerrados if f['diferencia'] < 0), CERO),
                'sobrantes': sum((f['diferencia'] for f in cerrados if f['diferencia'] > 0), CERO),
                'turnos_con_diferencia': sum(1 for f in cerrados if f['diferencia'] != 0),
                'cobros_por_metodo': por_metodo,
            },
            'turnos': filas,
        })


# ---------- Finanzas ----------

MAX_DIAS_FLUJO = 366
METODOS_SIN_DINERO = [Pago.Metodo.SALDO_A_FAVOR, Pago.Metodo.CAMBIO]  # Créditos: el dinero ya había entrado


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=PARAMETROS_FECHAS)
class ReporteFlujoCajaView(ReporteBase):
    """
    Dinero que entra y sale, día por día.

    - Entradas: pagos confirmados (también los que después se reembolsaron), en la fecha en
      que el dinero se acredita: tarjeta y pasarela el día hábil siguiente (sin festivos de
      Colombia), los demás el mismo día. El saldo a favor y el crédito por cambio no son
      dinero nuevo y no cuentan.
    - Salidas: gastos no anulados, compras pagadas (en su fecha de pago) y reembolsos en
      dinero. Los retiros de efectivo de la caja no cuentan como salida.
    """

    def get(self, request):
        d = self.parametros(request)
        if (d['hasta'] - d['desde']).days >= MAX_DIAS_FLUJO:
            raise serializers.ValidationError({'hasta': f"El rango puede ser de máximo {MAX_DIAS_FLUJO} días."})
        dias = {}
        fecha = d['desde']
        while fecha <= d['hasta']:
            dias[fecha] = {'fecha': fecha, 'entradas': CERO, 'salidas': CERO}
            fecha += timedelta(days=1)
        entradas_por_metodo, salidas_por_categoria = {}, {}

        def entrada(fecha, metodo, monto):
            if fecha in dias:
                dias[fecha]['entradas'] += monto
                entradas_por_metodo[metodo] = entradas_por_metodo.get(metodo, CERO) + monto

        def salida(fecha, categoria, monto):
            if fecha in dias:
                dias[fecha]['salidas'] += monto
                salidas_por_categoria[categoria] = salidas_por_categoria.get(categoria, CERO) + monto

        # Entradas: un pago con tarjeta del último día del rango anterior puede acreditarse dentro
        margen = d['desde'] - timedelta(days=15)
        for p in (Pago.objects.filter(estado__in=[Pago.Estado.CONFIRMADO, Pago.Estado.REEMBOLSADO],
                                      fecha_confirmacion__date__gte=margen,
                                      fecha_confirmacion__date__lte=d['hasta'])
                  .exclude(metodo__in=METODOS_SIN_DINERO).values('metodo', 'monto', 'fecha_confirmacion')):
            entrada(fecha_acreditacion(p['metodo'], timezone.localdate(p['fecha_confirmacion'])), p['metodo'], p['monto'])

        # Salidas
        for g in (Gasto.objects.vigentes().filter(fecha__gte=d['desde'], fecha__lte=d['hasta'])
                  .values('fecha', 'categoria__nombre', 'valor')):
            salida(g['fecha'], g['categoria__nombre'], g['valor'])
        for c in (Compra.objects.exclude(estado=Compra.Estado.ANULADA)
                  .filter(fecha_pago__gte=d['desde'], fecha_pago__lte=d['hasta']).values('fecha_pago', 'total')):
            salida(c['fecha_pago'], "Compras a proveedores", c['total'])
        for x in (self.devoluciones(d).filter(forma_reembolso=Devolucion.Forma.REEMBOLSO)
                  .values('fecha_confirmacion', 'valor_total')):
            salida(timezone.localdate(x['fecha_confirmacion']), "Reembolsos a clientes", x['valor_total'])
        for p in (Pago.objects.filter(estado=Pago.Estado.REEMBOLSADO, fecha_reembolso__date__gte=d['desde'],
                                      fecha_reembolso__date__lte=d['hasta'])
                  .exclude(metodo__in=METODOS_SIN_DINERO).values('fecha_reembolso', 'monto')):
            salida(timezone.localdate(p['fecha_reembolso']), "Reembolsos a clientes", p['monto'])

        saldo = CERO
        filas = []
        for fila in dias.values():
            fila['neto'] = fila['entradas'] - fila['salidas']
            saldo += fila['neto']
            fila['saldo_acumulado'] = saldo
            filas.append(fila)

        por_pagar = Compra.objects.filter(estado=Compra.Estado.RECIBIDA, fecha_pago__isnull=True)
        vencidas = por_pagar.filter(fecha_limite_pago__lt=timezone.localdate())
        entradas = sum(entradas_por_metodo.values(), CERO)
        salidas = sum(salidas_por_categoria.values(), CERO)
        return Response({
            'desde': d['desde'], 'hasta': d['hasta'],
            'totales': {'entradas': entradas, 'salidas': salidas, 'neto': entradas - salidas},
            'entradas_por_metodo': dict(sorted(entradas_por_metodo.items())),
            'salidas_por_categoria': dict(sorted(salidas_por_categoria.items())),
            'cuentas_por_pagar': {
                'compras': por_pagar.count(), 'total': por_pagar.aggregate(t=Sum('total'))['t'] or CERO,
                'vencidas': vencidas.count(), 'total_vencido': vencidas.aggregate(t=Sum('total'))['t'] or CERO,
            },
            'dias': filas,
        })


class MesSerializer(serializers.Serializer):
    mes = serializers.RegexField(r'^\d{4}-(0[1-9]|1[0-2])$', required=False,
                                 error_messages={'invalid': "Usa el formato AAAA-MM."})


def _limites_mes(anio, mes):
    inicio = date(anio, mes, 1)
    siguiente = date(anio + (mes == 12), mes % 12 + 1, 1)
    return inicio, siguiente - timedelta(days=1)


def _porcentaje(parte, total):
    return (parte / total * 100).quantize(Decimal('0.01')) if total else CERO


def estado_resultados(inicio, fin):
    """Ventas netas, costo, utilidad bruta, gastos y utilidad operacional de un período (sin IVA)."""
    rango = {'desde': inicio, 'hasta': fin}
    ventas = ReporteBase.ventas(rango)
    categoria = 'variacion__producto__categoria__nombre'
    filas = {}

    def fila(nombre):
        nombre = nombre or "Sin categoría"
        return filas.setdefault(nombre, {'categoria': nombre, 'ventas_brutas': CERO, 'devoluciones': CERO,
                                         'costo_ventas': CERO})

    for x in (DetalleVenta.objects.filter(venta__in=ventas).values(categoria)
              .annotate(ingresos=Sum(INGRESO_LINEA_SIN_IVA), costo=Sum(multiplicar('cantidad', 'costo_unitario')))):
        f = fila(x[categoria])
        f['ventas_brutas'] += x['ingresos'] or CERO
        f['costo_ventas'] += x['costo'] or CERO
    for x in (LineaDevolucion.objects.filter(devolucion__in=ReporteBase.devoluciones(rango))
              .values('detalle_venta__' + categoria)
              .annotate(ingresos=Sum(INGRESO_DEVUELTO_SIN_IVA),
                        costo=Sum(multiplicar('cantidad', 'detalle_venta__costo_unitario'),
                                  filter=Q(reingresa_stock=True)))):
        f = fila(x['detalle_venta__' + categoria])
        f['devoluciones'] += (x['ingresos'] or CERO).quantize(Decimal('0.01'))
        f['costo_ventas'] -= x['costo'] or CERO  # Lo que volvió al stock recupera su costo

    por_categoria = []
    for f in sorted(filas.values(), key=lambda f: f['categoria']):
        f['ventas_netas'] = f['ventas_brutas'] - f['devoluciones']
        f['utilidad_bruta'] = f['ventas_netas'] - f['costo_ventas']
        por_categoria.append(f)
    ventas_netas = sum((f['ventas_netas'] for f in por_categoria), CERO)
    costo = sum((f['costo_ventas'] for f in por_categoria), CERO)
    envios = ventas.aggregate(t=Sum('costo_envio'))['t'] or CERO
    ingresos = ventas_netas + envios
    utilidad_bruta = ingresos - costo

    gastos = [{'categoria': g['categoria__nombre'], 'es_nomina': g['categoria__es_nomina'], 'total': g['total']}
              for g in (Gasto.objects.vigentes().filter(fecha__gte=inicio, fecha__lte=fin)
                        .values('categoria__nombre', 'categoria__es_nomina').annotate(total=Sum('valor'))
                        .order_by('categoria__nombre'))]
    total_gastos = sum((g['total'] for g in gastos), CERO)
    utilidad_operacional = utilidad_bruta - total_gastos
    return {
        'desde': inicio, 'hasta': fin,
        'ventas_por_categoria': por_categoria,
        'ventas_brutas': sum((f['ventas_brutas'] for f in por_categoria), CERO),
        'devoluciones': sum((f['devoluciones'] for f in por_categoria), CERO),
        'ventas_netas': ventas_netas,
        'ingresos_envios': envios,
        'ingresos_totales': ingresos,
        'costo_ventas': costo,
        'utilidad_bruta': utilidad_bruta,
        'margen_bruto_porcentaje': _porcentaje(utilidad_bruta, ingresos),
        'gastos_por_categoria': gastos,
        'total_gastos': total_gastos,
        'utilidad_operacional': utilidad_operacional,
        'margen_operacional_porcentaje': _porcentaje(utilidad_operacional, ingresos),
    }


@extend_schema(tags=['Reportes'], responses=OpenApiTypes.OBJECT, parameters=[
    OpenApiParameter('mes', str, description="AAAA-MM (por defecto, el mes actual)")])
class ReporteEstadoResultadosView(ReporteBase):
    """
    Estado de resultados de un mes, sin IVA, con el mes anterior para comparar.
    Una venta cuenta en el mes en que se pagó y una devolución en el mes en que se confirmó.
    """

    def get(self, request):
        datos = MesSerializer(data=request.query_params)
        datos.is_valid(raise_exception=True)
        mes = datos.validated_data.get('mes') or timezone.localdate().strftime('%Y-%m')
        anio, numero = (int(p) for p in mes.split('-'))
        inicio, fin = _limites_mes(anio, numero)
        anterior_inicio, anterior_fin = _limites_mes(anio - (numero == 1), (numero - 2) % 12 + 1)
        return Response({
            'mes': mes,
            'actual': estado_resultados(inicio, fin),
            'mes_anterior': {'mes': anterior_inicio.strftime('%Y-%m'),
                             **estado_resultados(anterior_inicio, anterior_fin)},
        })
