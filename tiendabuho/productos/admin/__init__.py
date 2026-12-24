"""
Admin de la tienda, dividido por modelo. Importar cada módulo registra sus modelos.

Las clases se reexportan para que `from productos.admin import VariacionAdmin`
siga funcionando como cuando todo estaba en un solo admin.py.
"""
from django.contrib import admin

from .caja import TurnoCajaAdmin
from .categoria import CategoriaAdmin
from .color import ColorAdmin
from .compra import CompraAdmin
from .configuracion import ConfiguracionSistemaAdmin
from .descuento import DescuentoAdmin
from .gastos import CategoriaGastoAdmin, GastoAdmin
from .devolucion import DevolucionAdmin
from .historial_precio import HistorialPrecioAdmin
from .imagen import ImagenProductoAdmin
from .inventario import MovimientoInventarioAdmin
from .pago import PagoAdmin
from .producto import ProductoAdmin
from .proveedor import ProveedorAdmin
from .saldo_a_favor import SaldoAFavorAdmin
from .talla import TallaAdmin
from .variacion import VariacionAdmin
from .venta import VentaAdmin

__all__ = [
    'CategoriaAdmin', 'ColorAdmin', 'CompraAdmin', 'ConfiguracionSistemaAdmin',
    'CategoriaGastoAdmin', 'DescuentoAdmin', 'DevolucionAdmin', 'GastoAdmin', 'HistorialPrecioAdmin', 'ImagenProductoAdmin',
    'MovimientoInventarioAdmin', 'PagoAdmin', 'ProductoAdmin', 'ProveedorAdmin',
    'SaldoAFavorAdmin', 'TallaAdmin', 'TurnoCajaAdmin', 'VariacionAdmin', 'VentaAdmin',
]

admin.site.site_header = "Administración de Productos"
admin.site.site_title = "Sistema de Productos"
admin.site.index_title = "Panel de Administración"
