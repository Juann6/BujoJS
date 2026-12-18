"""Piezas comunes del admin: permisos por rol y acciones que muestran errores como mensajes."""
from django.contrib import messages
from django.core.exceptions import ValidationError


# Errores esperables al calcular o mostrar un número (valor vacío, texto no
# numérico, división por cero o Decimal inválido).
ERRORES_NUMERICOS = (TypeError, ValueError, ArithmeticError)


def es_administrador(request):
    usuario = request.user
    return usuario.is_superuser or getattr(usuario, 'rol', None) == 'ADMINISTRADOR'


class AccionesSegurasMixin:
    def _ejecutar(self, request, accion, *args):
        """Ejecuta una acción del modelo y muestra el error como mensaje, no como error 500."""
        try:
            accion(*args)
            return True
        except ValidationError as e:
            self.message_user(request, " ".join(e.messages), level=messages.ERROR)
            return False


class SoloAdministradoresMixin:
    """Secciones con costos: solo las ven los administradores."""
    def has_module_permission(self, request):
        return es_administrador(request) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return es_administrador(request) and super().has_view_permission(request, obj)

    def has_add_permission(self, request, *args):
        return es_administrador(request) and super().has_add_permission(request, *args)

    def has_change_permission(self, request, obj=None):
        return es_administrador(request) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return es_administrador(request) and super().has_delete_permission(request, obj)
