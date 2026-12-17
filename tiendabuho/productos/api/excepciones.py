"""Errores del modelo como respuestas 400 legibles, nunca como error 500."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import ProtectedError, RestrictedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from productos.serializers.base import a_error_drf


def manejar_errores(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = a_error_drf(exc)
    elif isinstance(exc, (ProtectedError, RestrictedError)):
        return Response(
            {'detail': "No se puede borrar porque hay registros que dependen de este."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return exception_handler(exc, context)
