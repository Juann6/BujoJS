"""Pasarelas de pago. La activa se elige con PASARELA en el .env ("wompi" o "simulada")."""
from django.conf import settings

from .base import ErrorPasarela, Evento, EventoInvalido, Pasarela
from .simulada import PasarelaSimulada
from .wompi import PasarelaWompi

PASARELAS = {'simulada': PasarelaSimulada, 'wompi': PasarelaWompi}


def pasarela_activa():
    clase = PASARELAS.get(settings.PASARELA)
    if clase is None:
        raise ErrorPasarela(f"Pasarela desconocida: {settings.PASARELA!r}. Usa una de: {', '.join(PASARELAS)}.")
    return clase()


__all__ = ['ErrorPasarela', 'Evento', 'EventoInvalido', 'Pasarela', 'PASARELAS', 'pasarela_activa']
