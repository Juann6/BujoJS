"""
Adaptador de Wompi (Colombia), con el Web Checkout por redirección.

Cobro: el cliente va a https://checkout.wompi.co/p/ con la llave pública, el
monto en centavos, la referencia del pago y la firma de integridad:
    SHA256(referencia + monto_en_centavos + moneda + secreto_de_integridad)

Eventos: Wompi avisa a la URL de eventos con un JSON firmado:
    {"event": "transaction.updated",
     "data": {"transaction": {"id", "reference", "status", "amount_in_cents", ...}},
     "signature": {"properties": ["transaction.id", "transaction.status", ...],
                   "checksum": "..."},
     "timestamp": 1530291411, "environment": "test"}
    checksum = SHA256(valores de `properties`, en orden + timestamp + secreto_de_eventos)

Las llaves van en el .env (PASARELA_WOMPI_*). Con PASARELA_MODO_PRUEBAS=True
solo se aceptan llaves de pruebas (pub_test_...) y eventos del entorno "test".
"""
import hashlib
import hmac
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings

from .base import ErrorPasarela, Evento, EventoInvalido, Pasarela

URL_CHECKOUT = "https://checkout.wompi.co/p/"
MONEDA = "COP"
ESTADOS = {
    'APPROVED': Evento.APROBADO,
    'DECLINED': Evento.RECHAZADO,
    'VOIDED': Evento.RECHAZADO,
    'ERROR': Evento.RECHAZADO,
    'PENDING': Evento.PENDIENTE,
}


def a_centavos(monto):
    return int((Decimal(monto) * 100).quantize(Decimal('1')))


def firma_integridad(referencia, centavos, secreto, moneda=MONEDA):
    return hashlib.sha256(f"{referencia}{centavos}{moneda}{secreto}".encode()).hexdigest()


def _valor(datos, ruta):
    """Lee 'transaction.status' dentro de data."""
    valor = datos
    for parte in ruta.split('.'):
        if not isinstance(valor, dict) or parte not in valor:
            raise EventoInvalido(f"Al evento le falta {ruta}.")
        valor = valor[parte]
    return valor


def checksum_evento(cuerpo, secreto):
    firma = cuerpo.get('signature') or {}
    propiedades = firma.get('properties') or []
    if not propiedades or 'timestamp' not in cuerpo:
        raise EventoInvalido("El evento no trae firma.")
    texto = "".join(str(_valor(cuerpo.get('data') or {}, p)) for p in propiedades)
    return hashlib.sha256(f"{texto}{cuerpo['timestamp']}{secreto}".encode()).hexdigest()


class PasarelaWompi(Pasarela):
    nombre = 'wompi'

    def __init__(self):
        self.llave_publica = settings.PASARELA_WOMPI_LLAVE_PUBLICA
        self.secreto_integridad = settings.PASARELA_WOMPI_SECRETO_INTEGRIDAD
        self.secreto_eventos = settings.PASARELA_WOMPI_SECRETO_EVENTOS
        self.modo_pruebas = settings.PASARELA_MODO_PRUEBAS

    def _revisar_configuracion(self):
        if not (self.llave_publica and self.secreto_integridad and self.secreto_eventos):
            raise ErrorPasarela("Wompi no está configurado: faltan llaves en el .env (PASARELA_WOMPI_*).")
        if self.modo_pruebas and not self.llave_publica.startswith('pub_test_'):
            raise ErrorPasarela("Con PASARELA_MODO_PRUEBAS=True solo se aceptan llaves de pruebas de Wompi.")

    def crear_cobro(self, venta, pago):
        self._revisar_configuracion()
        centavos = a_centavos(pago.monto)
        parametros = {
            'public-key': self.llave_publica,
            'currency': MONEDA,
            'amount-in-cents': centavos,
            'reference': pago.referencia,
            'signature:integrity': firma_integridad(pago.referencia, centavos, self.secreto_integridad),
            'redirect-url': f"{settings.FRONTEND_URL}/pedido/{venta.codigo}",
        }
        if venta.email_cliente:
            parametros['customer-data:email'] = venta.email_cliente
        if venta.nombre_cliente:
            parametros['customer-data:full-name'] = venta.nombre_cliente
        return {'url_pago': f"{URL_CHECKOUT}?{urlencode(parametros)}", 'referencia': pago.referencia}

    @staticmethod
    def es_evento_propio(datos):
        return isinstance(datos, dict) and 'signature' in datos and 'event' in datos

    def validar_evento(self, request):
        self._revisar_configuracion()
        cuerpo = request.data
        if not self.es_evento_propio(cuerpo):
            raise EventoInvalido("El aviso no tiene la forma de un evento de Wompi.")
        esperado = checksum_evento(cuerpo, self.secreto_eventos)
        recibido = str((cuerpo.get('signature') or {}).get('checksum') or '')
        if not hmac.compare_digest(esperado, recibido.lower()):
            raise EventoInvalido("La firma del evento de Wompi no es válida.")
        if self.modo_pruebas and cuerpo.get('environment') not in (None, 'test'):
            raise EventoInvalido("En modo de pruebas solo se aceptan eventos del entorno de pruebas.")
        if cuerpo.get('event') != 'transaction.updated':
            raise EventoInvalido(f"Evento no manejado: {cuerpo.get('event')}.")
        transaccion = _valor(cuerpo.get('data') or {}, 'transaction')
        estado = ESTADOS.get(str(transaccion.get('status')))
        if estado is None:
            raise EventoInvalido(f"Estado de Wompi desconocido: {transaccion.get('status')}.")
        centavos = transaccion.get('amount_in_cents')
        return Evento(
            referencia=str(transaccion.get('reference') or ''),
            estado=estado,
            monto=(Decimal(int(centavos)) / 100).quantize(Decimal('0.01')) if centavos is not None else None,
            id_externo=str(transaccion.get('id') or ''),
        )
