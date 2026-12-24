"""
Contraseña temporal: un usuario creado por un administrador debe cambiarla antes de usar
la API. Mientras tanto solo puede ver sus datos (GET auth/yo/) y cambiar la contraseña
(POST auth/cambiar-clave/). Cualquier otra petición con su sesión responde 403 con
codigo "debe_cambiar_clave".
"""
from rest_framework import exceptions
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication

# Nombre de la ruta -> métodos permitidos (None = todos)
RUTAS_PERMITIDAS = {'cambiar-clave': None, 'yo': {'GET', 'HEAD', 'OPTIONS'}}


class ClaveTemporal(exceptions.PermissionDenied):
    default_detail = "Debes cambiar tu contraseña temporal antes de continuar (POST auth/cambiar-clave/)."
    default_code = 'debe_cambiar_clave'


def revisar_clave_temporal(request, usuario):
    if not getattr(usuario, 'debe_cambiar_clave', False):
        return
    coincidencia = getattr(request._request, 'resolver_match', None)
    nombre = getattr(coincidencia, 'url_name', None)
    if nombre in RUTAS_PERMITIDAS:
        metodos = RUTAS_PERMITIDAS[nombre]
        if metodos is None or request.method in metodos:
            return
    raise ClaveTemporal()


class JWTConClaveTemporal(JWTAuthentication):
    def authenticate(self, request):
        resultado = super().authenticate(request)
        if resultado is not None:
            revisar_clave_temporal(request, resultado[0])
        return resultado


class SesionConClaveTemporal(SessionAuthentication):
    def authenticate(self, request):
        resultado = super().authenticate(request)
        if resultado is not None:
            revisar_clave_temporal(request, resultado[0])
        return resultado
