"""
API de Tienda Búho para los recorridos de Playwright, con una base de datos temporal.

Crea la base `e2e_<DB_NAME>` (aparte de la real y de la que usa `manage.py test`),
aplica las migraciones, carga datos mínimos y levanta la API en 127.0.0.1:8001.
Al terminar con Ctrl+C la borra; si el proceso se corta, la próxima corrida la recrea.

No guarda claves: lee del entorno (las pone playwright.config.ts en cada corrida)
  E2E_CLAVE           contraseña de los usuarios de prueba
  E2E_WEBHOOK_SECRET  clave del webhook de la pasarela simulada
y usa la conexión a PostgreSQL de tiendabuho/.env (el usuario necesita CREATEDB).

Uso manual:  python tests/e2e/servidor_api.py
Borrar la base temporal que haya quedado:  python tests/e2e/servidor_api.py --borrar
"""
import os
import sys
from decimal import Decimal as D
from pathlib import Path

API = Path(__file__).resolve().parents[3] / "tiendabuho"
PUERTO = os.environ.get("E2E_PUERTO_API", "8001")
FRONT = os.environ.get("E2E_FRONT", "http://127.0.0.1:5174")

BORRAR = "--borrar" in sys.argv
CLAVE = os.environ.get("E2E_CLAVE", "")
SECRETO = os.environ.get("E2E_WEBHOOK_SECRET", "")
if not BORRAR and (not CLAVE or not SECRETO):
    sys.exit("Faltan E2E_CLAVE y E2E_WEBHOOK_SECRET (los pone playwright.config.ts).")

# Las variables del sistema tienen prioridad sobre tiendabuho/.env.
os.environ.update({
    "DJANGO_SETTINGS_MODULE": "tiendabuho.settings",
    "PASARELA": "simulada",
    "PASARELA_WEBHOOK_SECRET": SECRETO,
    "CORS_ALLOWED_ORIGINS": FRONT,
    "FRONTEND_URL": FRONT,
    "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
})
sys.path.insert(0, str(API))
os.chdir(API)

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import connection, transaction  # noqa: E402

NOMBRE_REAL = settings.DATABASES["default"]["NAME"]
connection.settings_dict.setdefault("TEST", {})["NAME"] = f"e2e_{NOMBRE_REAL}"


def cargar_datos():
    from productos.models import (
        Categoria, Compra, ConfiguracionSistema, DetalleCompra, Producto, Proveedor, Talla,
        Variacion, crear_colores_predeterminados,
    )
    from productos.models import Color
    from usuarios.models import Usuario

    with transaction.atomic():
        crear_colores_predeterminados()
        negro = Color.objects.filter(nombre__iexact="Negro").first()
        blanco = Color.objects.filter(nombre__iexact="Blanco").first()
        tallas = {n: Talla.objects.get_or_create(nombre=n)[0] for n in ["S", "M", "L"]}
        ropa = Categoria.objects.create(nombre="Camisetas", slug="camisetas")

        config = ConfiguracionSistema.obtener_configuracion()
        config.whatsapp_tienda = "573000000000"
        config.save()

        admin = Usuario.objects.create_user(
            username="admin_e2e", password=CLAVE, rol="ADMINISTRADOR", is_staff=True,
            first_name="Ada", email="admin_e2e@example.com")
        Usuario.objects.create_user(
            username="vendedor_e2e", password=CLAVE, rol="VENDEDOR", is_staff=True,
            first_name="Vera", email="vendedor_e2e@example.com")
        Usuario.objects.create_user(
            username="cliente_e2e", password=CLAVE, rol="CLIENTE",
            first_name="Celia", email="cliente_e2e@example.com")

        camiseta = Producto.objects.create(
            nombre="Camiseta búho", categoria=ropa, descripcion="Algodón peinado.",
            es_destacado=True, activo=True)
        variaciones = []
        for color, codigo_color in [(negro, "1"), (blanco, "2")]:
            for talla, codigo_talla in [("S", "1"), ("M", "2"), ("L", "3")]:
                variaciones.append(Variacion.objects.create(
                    producto=camiseta, color=color, talla=tallas[talla], stock=0,
                    codigo_barras=f"77000000{codigo_color}{codigo_talla}",
                    precio_compra=D("20000"), costo_fijo_unitario=D("0"),
                    porcentaje_ganancia=D("50"), iva_porcentaje=D("19")))

        proveedor = Proveedor.objects.create(nombre="Textiles E2E", telefono="6010000000")
        compra = Compra.objects.create(proveedor=proveedor)
        for v in variaciones:
            DetalleCompra.objects.create(compra=compra, variacion=v, cantidad=20,
                                         costo_unitario=D("20000"))
        compra.refresh_from_db()
        compra.recibir(admin)


def borrar():
    from django.db import connections

    nombre = connection.settings_dict["TEST"]["NAME"]
    with connections["default"]._nodb_cursor() as cursor:
        # FORCE cierra las conexiones que el servidor de prueba haya dejado abiertas (PostgreSQL 13+).
        cursor.execute(f'DROP DATABASE IF EXISTS "{nombre}" WITH (FORCE)')
    print(f"Base {nombre} borrada (si existía).")


def main():
    if BORRAR:
        return borrar()
    nombre = connection.creation.create_test_db(verbosity=1, autoclobber=True, keepdb=False)
    try:
        cargar_datos()
        print(f"API de prueba lista con la base {nombre} en http://127.0.0.1:{PUERTO}", flush=True)
        call_command("runserver", f"127.0.0.1:{PUERTO}", use_reloader=False, use_threading=True)
    finally:
        connection.creation.destroy_test_db(NOMBRE_REAL, verbosity=1, keepdb=False)


if __name__ == "__main__":
    main()
