"""Datos de prueba reutilizables."""
import hashlib
from decimal import Decimal

from django.contrib.auth import get_user_model

from productos.models import (
    Categoria, Color, Compra, DetalleCompra, Descuento, Pago, Producto, Proveedor, Talla,
    TurnoCaja, Variacion, Venta,
)


def crear_producto(nombre="Camiseta", activo=True, categoria=None, aplica_iva=True):
    if categoria is None:
        categoria, _ = Categoria.objects.get_or_create(nombre="Ropa", slug="ropa")
    return Producto.objects.create(nombre=nombre, activo=activo, categoria=categoria, aplica_iva=aplica_iva)


def crear_variacion(producto=None, color="Rojo", talla="M", stock=10,
                    precio_compra="70000", costo_fijo="0",
                    porcentaje_ganancia="30", iva="19", descuento=None):
    """Por defecto: costo 70.000, margen 30% -> 100.000 sin IVA -> 119.000 final."""
    producto = producto or crear_producto()
    color_obj = Color.objects.filter(nombre__iexact=color).first() or Color.objects.create(
        nombre=color, codigo_hex='#' + hashlib.md5(color.encode()).hexdigest()[:6].upper(),
    )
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


def crear_usuario(username="vendedor", staff=False, superuser=False, rol=None):
    extra = {'rol': rol} if rol else {}
    return get_user_model().objects.create_user(
        username=username, password="clave-segura-123",
        is_staff=staff or superuser, is_superuser=superuser, **extra,
    )


def crear_admin(username="jefe"):
    return crear_usuario(username, rol='ADMINISTRADOR')


def crear_vendedor(username="caja"):
    return crear_usuario(username, rol='VENDEDOR')


def crear_cliente(username="cliente"):
    return crear_usuario(username, rol='CLIENTE')


def crear_venta(vendedor=None, **kwargs):
    """Venta de TIENDA (queda ABIERTA, sin apartar unidades)."""
    if vendedor is None:
        vendedor = crear_usuario(f"vendedor{Venta.objects.count() + 1}")
    datos = {'nombre_cliente': "Cliente"}
    datos.update(kwargs)
    return Venta.objects.create(canal=Venta.Canal.TIENDA, vendedor=vendedor, **datos)


def crear_pedido_online(**kwargs):
    """Pedido EN LÍNEA (queda PENDIENTE_PAGO, aparta unidades)."""
    datos = {
        'nombre_cliente': "Cliente en línea", 'email_cliente': "cliente@example.com",
        'telefono_cliente': "3001234567",
    }
    datos.update(kwargs)
    return Venta.objects.create(canal=Venta.Canal.ONLINE, **datos)


def registrar_pago(venta, monto=None, metodo=None, **kwargs):
    """Registra un pago PENDIENTE (por defecto, por el total de la venta)."""
    if metodo is None:
        metodo = Pago.Metodo.EFECTIVO if venta.canal == Venta.Canal.TIENDA else Pago.Metodo.PASARELA
    venta.refresh_from_db()
    return Pago.objects.create(
        venta=venta, metodo=metodo, monto=Decimal(monto) if monto else venta.total_venta, **kwargs
    )


def abrir_turno(usuario, efectivo_inicial="0"):
    """Turno de caja abierto del usuario (lo abre si no tiene)."""
    return TurnoCaja.abierto_de(usuario) or TurnoCaja.abrir(usuario, Decimal(efectivo_inicial))


def pagar(venta, usuario=None, **kwargs):
    """
    Registra y confirma un pago por el total. Devuelve la venta recargada.
    En la tienda cobra el vendedor (o `usuario`) y se le abre el turno si no tiene.
    """
    if venta.canal == Venta.Canal.TIENDA:
        usuario = usuario or venta.vendedor
        abrir_turno(usuario)
    pago = registrar_pago(venta, **kwargs)
    pago.confirmar(usuario)
    venta.refresh_from_db()
    return venta


def crear_proveedor(nombre="Textiles Andinos", **kwargs):
    return Proveedor.objects.create(nombre=nombre, **kwargs)


def crear_compra(lineas=(), proveedor=None, **kwargs):
    """Compra en BORRADOR. lineas: [(variacion, cantidad, costo_unitario sin IVA), ...]"""
    if proveedor is None:
        proveedor, _ = Proveedor.objects.get_or_create(nombre="Textiles Andinos")
    compra = Compra.objects.create(proveedor=proveedor, **kwargs)
    for variacion, cantidad, costo in lineas:
        DetalleCompra.objects.create(
            compra=compra, variacion=variacion, cantidad=cantidad, costo_unitario=Decimal(costo),
        )
    compra.refresh_from_db()
    return compra
