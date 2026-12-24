"""
Fechas de acreditación del dinero: el datáfono (tarjeta) y la pasarela (Wompi) consignan
el día hábil siguiente; los demás medios, el mismo día. Día hábil = de lunes a viernes,
sin los festivos de Colombia.
"""
from datetime import timedelta
from functools import lru_cache

import holidays

# Métodos de pago que llegan al banco el día hábil siguiente
SE_ACREDITAN_DIA_HABIL_SIGUIENTE = {'TARJETA', 'PASARELA'}


@lru_cache(maxsize=32)
def _festivos(anio):
    return holidays.Colombia(years=anio)


def es_dia_habil(fecha):
    return fecha.weekday() < 5 and fecha not in _festivos(fecha.year)


def dia_habil_siguiente(fecha):
    siguiente = fecha + timedelta(days=1)
    while not es_dia_habil(siguiente):
        siguiente += timedelta(days=1)
    return siguiente


def fecha_acreditacion(metodo, fecha):
    """Día en que el dinero de un pago queda disponible."""
    return dia_habil_siguiente(fecha) if metodo in SE_ACREDITAN_DIA_HABIL_SIGUIENTE else fecha
