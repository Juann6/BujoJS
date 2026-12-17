"""
Permisos según la tabla de roles del plan:

| Acción                                         | Admin | Vendedor | Cliente | Sin sesión |
| Ver catálogo                                   |  Sí   |   Sí     |   Sí    |    Sí      |
| Crear pedido en línea                          |  Sí   |   Sí     |   Sí    |    Sí      |
| Ver sus propios pedidos                        |  Sí   |   Sí     |   Sí    |    No      |
| Registrar ventas en tienda y manejar caja      |  Sí   |   Sí     |   No    |    No      |
| Cambiar productos, precios, descuentos, inventario | Sí |  No      |   No    |    No      |
| Ver costos, márgenes y reportes                |  Sí   |   No     |   No    |    No      |
"""
from rest_framework.permissions import SAFE_METHODS, BasePermission


def es_administrador(usuario):
    return bool(usuario and usuario.is_authenticated) and (
        usuario.is_superuser or getattr(usuario, 'rol', None) == 'ADMINISTRADOR'
    )


def es_personal(usuario):
    """Administrador o vendedor: puede vender en tienda y manejar caja."""
    return es_administrador(usuario) or (
        bool(usuario and usuario.is_authenticated) and getattr(usuario, 'rol', None) == 'VENDEDOR'
    )


class EsAdministrador(BasePermission):
    message = "Solo un administrador puede hacer esto."

    def has_permission(self, request, view):
        return es_administrador(request.user)


class EsPersonal(BasePermission):
    message = "Solo administradores y vendedores pueden hacer esto."

    def has_permission(self, request, view):
        return es_personal(request.user)


class LecturaPublicaEscrituraAdmin(BasePermission):
    """Cualquiera lee (catálogo); solo el administrador crea, cambia o borra."""
    message = "Solo un administrador puede cambiar el catálogo."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or es_administrador(request.user)


class LecturaPersonalEscrituraAdmin(BasePermission):
    """Vendedores y administradores leen; solo el administrador escribe."""
    message = "Solo un administrador puede hacer cambios aquí."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return es_personal(request.user)
        return es_administrador(request.user)
