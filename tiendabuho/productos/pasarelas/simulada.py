"""
Pasarela simulada para desarrollar el front sin cuenta en una pasarela real.

El enlace de pago lleva al front (FRONTEND_URL/pago-simulado). Para simular la
respuesta de la pasarela se llama al webhook con la clave PASARELA_WEBHOOK_SECRET:

    POST /api/v1/pagos/webhook/   (encabezado X-Webhook-Secret)
    {"referencia": "PAGO-...", "estado": "APROBADO", "monto": "119000.00"}
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.conf import settings

from .base import Evento, EventoInvalido, Pasarela

ESTADOS = {'APROBADO': Evento.APROBADO, 'RECHAZADO': Evento.RECHAZADO}


class PasarelaSimulada(Pasarela):
    nombre = 'simulada'

    def crear_cobro(self, venta, pago):
        consulta = urlencode({'referencia': pago.referencia, 'pedido': venta.codigo, 'monto': f"{pago.monto:.2f}"})
        return {'url_pago': f"{settings.FRONTEND_URL}/pago-simulado?{consulta}", 'referencia': pago.referencia}

    def validar_evento(self, request):
        # La clave compartida ya la revisó la vista del webhook
        datos = request.data
        referencia = str(datos.get('referencia') or '').strip()
        estado = ESTADOS.get(str(datos.get('estado') or '').upper())
        if not referencia or estado is None:
            raise EventoInvalido("Faltan la referencia o el estado (APROBADO o RECHAZADO).")
        monto = datos.get('monto')
        try:
            monto = None if monto in (None, '') else Decimal(str(monto))
        except InvalidOperation:
            raise EventoInvalido("El monto no es un número.")
        return Evento(referencia=referencia, estado=estado, monto=monto)
