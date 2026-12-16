"""Datos de prueba reutilizables."""
from decimal import Decimal

from django.contrib.auth import get_user_model

from productos.models import (
    Categoria, Color, Descuento, Producto, Talla, Variacion, Venta,
)


def crear_producto(nombre="Camiseta", activo=True, categoria=None):
    if categoria is None:
        categoria, _ = Categoria.objects.get_or_create(nombre="Ropa", slug="ropa")
    return Producto.objects.create(nombre=nombre, activo=activo, categoria=categoria)


def crear_variacion(producto=None, color="Rojo", talla="M", stock=10,
                    precio_compra="70000", costo_fijo="0",
                    porcentaje_ganancia="30", iva="19", descuento=None):
    """Por defecto: costo 70.000, margen 30% -> 100.000 sin IVA -> 119.000 final."""
    producto = producto or crear_producto()
    color_obj, _ = Color.objects.get_or_create(nombre=color, defaults={'codigo_hex': '#FF0000'})
    talla_obj, _ = Talla.objects.get_or_create(nombre=talla)
    return Variacion.objects.create(
        producto=producto,
        color=color_obj,
        talla=talla_obj,
        stock=stock,
        precio_compra=Decimal(precio_compra),
        costo_fijo_unitario=Decimal(costo_fijo),
        porcentaje_ganancia=Decimal(porcentaje_ganancia),
        iva_porcentaje=Decimal(iva),
        descuento_aplicado=descuento,
    )


def crear_descuento(tipo='PORCENTAJE', valor="10", **kwargs):
    return Descuento.objects.create(nombre="Promo", tipo=tipo, valor=Decimal(valor), **kwargs)


def crear_usuario(username="vendedor", staff=False, superuser=False):
    return get_user_model().objects.create_user(
        username=username, password="clave-segura-123",
        is_staff=staff or superuser, is_superuser=superuser,
    )


def crear_venta(vendedor=None, estado='PENDIENTE'):
    vendedor = vendedor or crear_usuario()
    return Venta.objects.create(nombre_cliente="Cliente", vendedor=vendedor, estado=estado)
