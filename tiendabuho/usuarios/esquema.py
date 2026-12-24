"""Documentación (OpenAPI) de las clases de autenticación propias: son las de siempre."""
from drf_spectacular.authentication import SessionScheme
from drf_spectacular.contrib.rest_framework_simplejwt import SimpleJWTScheme


class JWTConClaveTemporalScheme(SimpleJWTScheme):
    target_class = 'usuarios.autenticacion.JWTConClaveTemporal'


class SesionConClaveTemporalScheme(SessionScheme):
    target_class = 'usuarios.autenticacion.SesionConClaveTemporal'
