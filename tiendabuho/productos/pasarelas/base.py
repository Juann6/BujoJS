"""
Interfaz común de las pasarelas de pago.

Cada pasarela sabe dos cosas:
- crear_cobro(venta, pago): prepara el cobro de un pago pendiente y devuelve
  {'url_pago': ..., 'referencia': ...}. La referencia es la del pago en la tienda.
- validar_evento(request): revisa que el aviso venga de verdad de la pasarela
  (firma) y lo traduce a un Evento. Si la firma no es válida, lanza EventoInvalido.
"""
from dataclasses import dataclass
from decimal import Decimal


class ErrorPasarela(Exception):
    """La pasarela no está configurada o no se pudo preparar el cobro."""


class EventoInvalido(Exception):
    """El aviso no trae una firma válida o le faltan datos."""


@dataclass(frozen=True)
class Evento:
    referencia: str          # Referencia del pago en la tienda
    estado: str              # APROBADO, RECHAZADO o PENDIENTE
    monto: Decimal | None    # En pesos (no en centavos)
    id_externo: str = ''     # Id de la transacción en la pasarela

    APROBADO = 'APROBADO'
    RECHAZADO = 'RECHAZADO'
    PENDIENTE = 'PENDIENTE'


class Pasarela:
    nombre = ''

    def crear_cobro(self, venta, pago):
        raise NotImplementedError

    def validar_evento(self, request):
        raise NotImplementedError

    @staticmethod
    def es_evento_propio(datos):
        """¿El cuerpo del aviso tiene la forma de esta pasarela?"""
        return False
