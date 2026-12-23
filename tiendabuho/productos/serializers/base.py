"""Piezas comunes de los serializers."""
from collections.abc import Mapping
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


# El IVA lo decide solo el administrador en cada producto. Si un cliente o un
# vendedor manda uno de estos campos, se rechaza la petición (no se ignora).
CAMPOS_IMPUESTO = frozenset({
    'aplica_iva', 'iva', 'iva_porcentaje', 'iva_monto', 'total_iva', 'modo_iva', 'impuesto', 'impuestos',
})
MENSAJE_IMPUESTOS = "El IVA lo define el administrador en cada producto; no se puede enviar en esta petición."


def campos_de_impuesto(datos):
    """Nombres de campos de impuesto en la petición, también dentro de listas (líneas del pedido)."""
    encontrados = set()
    if isinstance(datos, Mapping):
        for clave, valor in datos.items():
            if str(clave).strip().lower() in CAMPOS_IMPUESTO:
                encontrados.add(str(clave))
            encontrados |= campos_de_impuesto(valor)
    elif isinstance(datos, (list, tuple)):
        for valor in datos:
            encontrados |= campos_de_impuesto(valor)
    return encontrados


class SinCamposDeImpuestoMixin:
    """Responde 400 si la petición trae algún campo de IVA o de impuestos."""

    def to_internal_value(self, data):
        if self.parent is None:  # Se revisa una vez, en el serializer de la petición
            encontrados = sorted(campos_de_impuesto(data))
            if encontrados:
                errores = {'non_field_errors': [MENSAJE_IMPUESTOS]}
                errores.update({campo: ["No se puede enviar."] for campo in encontrados})
                raise serializers.ValidationError(errores)
        return super().to_internal_value(data)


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
