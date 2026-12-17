"""Piezas comunes de los serializers."""
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


def a_error_drf(error):
    """Convierte un ValidationError de Django en uno de DRF (por campo si se puede)."""
    if hasattr(error, 'error_dict'):
        return serializers.ValidationError({
            ('non_field_errors' if campo == '__all__' else campo): mensajes
            for campo, mensajes in error.message_dict.items()
        })
    return serializers.ValidationError(error.messages)


class ValidarModeloMixin:
    """
    Ejecuta las reglas del modelo (clean() y Meta.constraints) que DRF no revisa
    por sí solo: nombres repetidos sin importar mayúsculas, fechas, porcentajes...
    """

    def validate(self, attrs):
        attrs = super().validate(attrs)
        modelo = self.Meta.model
        instancia = modelo(pk=self.instance.pk) if self.instance is not None else modelo()
        if self.instance is not None:
            for campo in modelo._meta.concrete_fields:
                setattr(instancia, campo.attname, getattr(self.instance, campo.attname))
            instancia._state.adding = False  # Para que las restricciones no lo comparen consigo mismo
        for campo, valor in attrs.items():
            if campo in {f.name for f in modelo._meta.concrete_fields}:
                setattr(instancia, campo, valor)
        try:
            instancia.clean()
            instancia.validate_constraints()
        except DjangoValidationError as e:
            raise a_error_drf(e)
        return attrs


def montos_a_texto(valor):
    """Decimales como texto con 2 decimales (igual que los campos de dinero de la API)."""
    if isinstance(valor, Decimal):
        return f"{valor:.2f}"
    if isinstance(valor, dict):
        return {k: montos_a_texto(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [montos_a_texto(v) for v in valor]
    return valor
