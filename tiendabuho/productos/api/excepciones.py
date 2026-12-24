"""
Todos los errores de la API salen con la misma forma, para que el front los maneje igual:

    {
        "detail": "Mensaje para mostrar al usuario",   # siempre (texto)
        "codigo": "invalid",                           # siempre (estable, para decidir qué hacer)
        "campos": {"email_cliente": ["..."]}           # solo si hay errores de campos concretos
    }

Los errores del modelo (reglas del negocio) salen como 400 legibles, nunca como error 500.
"""
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError, RestrictedError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler

from productos.serializers.base import a_error_drf

MENSAJE_CAMPOS = "Revisa los datos marcados."


class RegistroProtegido(exceptions.APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "No se puede borrar porque hay registros que dependen de este."
    default_code = 'protected'


class ServicioNoDisponible(exceptions.APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "El servicio no está disponible."
    default_code = 'service_unavailable'


def _mensajes(valor):
    """Todos los textos de un error, en orden (recorre listas y diccionarios anidados)."""
    if isinstance(valor, dict):
        return [m for v in valor.values() for m in _mensajes(v)]
    if isinstance(valor, (list, tuple)):
        return [m for v in valor for m in _mensajes(v)]
    return [str(valor)]


def _a_texto(valor):
    """Quita los ErrorDetail de DRF y deja solo textos, listas y diccionarios."""
    if isinstance(valor, dict):
        return {str(k): _a_texto(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_a_texto(v) for v in valor]
    return str(valor)


def _codigo(exc, datos):
    if isinstance(datos, dict) and datos.get('code'):
        return str(datos['code'])  # simplejwt: token_not_valid, no_active_account...
    codigos = exc.get_codes()
    return codigos if isinstance(codigos, str) else exc.default_code


def _formatear(exc, datos):
    if isinstance(exc, exceptions.ValidationError):
        if isinstance(datos, dict):
            datos = dict(datos)
            generales = _mensajes(datos.pop('non_field_errors', [])) + _mensajes(datos.pop('detail', []))
            cuerpo = {'detail': " ".join(generales) or MENSAJE_CAMPOS, 'codigo': 'invalid'}
            if datos:
                cuerpo['campos'] = _a_texto(datos)
            return cuerpo
        return {'detail': " ".join(_mensajes(datos)), 'codigo': 'invalid'}

    if isinstance(datos, dict) and 'detail' in datos:
        detalle = datos['detail']
    else:
        detalle = datos
    cuerpo = {'detail': " ".join(_mensajes(detalle)), 'codigo': _codigo(exc, datos)}
    if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
        cuerpo['espera_segundos'] = int(exc.wait)
    return cuerpo


def manejar_errores(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = a_error_drf(exc)
    elif isinstance(exc, (ProtectedError, RestrictedError)):
        exc = RegistroProtegido()
    elif isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        # Conserva el mensaje de la regla (p. ej. el límite de descuento del vendedor)
        exc = exceptions.PermissionDenied(str(exc) or None)

    respuesta = exception_handler(exc, context)
    if respuesta is not None:
        respuesta.data = _formatear(exc, respuesta.data)
    return respuesta
