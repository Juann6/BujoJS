"""
Grupos de permisos del admin de Django según el rol del usuario.

- "Vendedores": ventas en tienda, pagos, devoluciones y caja; consulta del
  catálogo. No cambia productos, precios, descuentos ni inventario.
- "Administradores": todo lo de la tienda y los usuarios.

Los grupos se crean o actualizan después de cada `migrate`, y cada usuario
entra o sale de ellos automáticamente al cambiar su rol (Usuario.save).
"""
from django.contrib.auth.models import Group, Permission

GRUPO_VENDEDORES = "Vendedores"
GRUPO_ADMINISTRADORES = "Administradores"

PERMISOS_VENDEDOR = {
    'venta': ['view', 'add', 'change'],
    'detalleventa': ['view', 'add', 'change', 'delete'],
    'pago': ['view', 'add', 'change'],
    'devolucion': ['view', 'add', 'change', 'delete'],
    'lineadevolucion': ['view', 'add', 'change', 'delete'],
    'saldoafavor': ['view'],
    'turnocaja': ['view', 'add', 'change'],
    'movimientocaja': ['view', 'add'],
    'producto': ['view'], 'variacion': ['view'], 'categoria': ['view'], 'color': ['view'],
    'talla': ['view'], 'imagenproducto': ['view'], 'descuento': ['view'],
}


def configurar_grupos(**kwargs):
    vendedores, _ = Group.objects.get_or_create(name=GRUPO_VENDEDORES)
    codigos = [f'{accion}_{modelo}' for modelo, acciones in PERMISOS_VENDEDOR.items() for accion in acciones]
    vendedores.permissions.set(Permission.objects.filter(content_type__app_label='productos', codename__in=codigos))

    administradores, _ = Group.objects.get_or_create(name=GRUPO_ADMINISTRADORES)
    administradores.permissions.set(Permission.objects.filter(content_type__app_label__in=['productos', 'usuarios']))
