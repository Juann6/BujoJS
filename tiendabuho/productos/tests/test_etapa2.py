"""Etapa 2: serializers, admin y datos únicos (colores, tallas, imagen principal)."""
import importlib.util
import re
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from productos.admin import HistorialPrecioAdmin, VariacionAdmin
from productos.models import (
    COLORES_PREDEFINIDOS, Color, Descuento, HistorialPrecio, ImagenProducto, Talla,
    Variacion, crear_colores_predeterminados,
)
from productos.serializers.producto_public import ProductoPublicSerializer
from productos.serializers.variacion_admin import VariacionAdminSerializer
from productos.serializers.variacion_create_update import VariacionCreateUpdateSerializer

from .factories import crear_descuento, crear_producto, crear_usuario, crear_variacion


class SerializersTests(TestCase):
    def test_producto_public_separa_stock_total_y_tiene_stock(self):
        v = crear_variacion(stock=4)
        datos = ProductoPublicSerializer(v.producto).data
        self.assertEqual(datos['stock_total'], 4)
        self.assertIs(datos['tiene_stock'], True)
        self.assertNotIn('stock_totaltiene_stock', datos)

    def test_variacion_admin_serializer_funciona(self):
        datos = VariacionAdminSerializer(crear_variacion()).data
        self.assertIn('precio_compra', datos)
        self.assertEqual(datos['desglose']['precio_final'], Decimal('119000.00'))

    def _datos_variacion(self, **cambios):
        v = crear_variacion()
        datos = {
            'producto': v.producto.pk, 'color': v.color.pk,
            'talla': Talla.objects.create(nombre="XL").pk,
            'stock': 1, 'precio_compra': '50000', 'costo_fijo_unitario': '0',
            'porcentaje_ganancia': '30', 'iva_porcentaje': '19', 'descuento_aplicado': None,
        }
        datos.update(cambios)
        return datos

    def test_create_update_acepta_datos_validos(self):
        s = VariacionCreateUpdateSerializer(data=self._datos_variacion())
        self.assertTrue(s.is_valid(), s.errors)

    def test_create_update_rechaza_precio_de_compra_negativo(self):
        s = VariacionCreateUpdateSerializer(data=self._datos_variacion(precio_compra='-1'))
        self.assertFalse(s.is_valid())
        self.assertIn('precio_compra', s.errors)

    def test_create_update_rechaza_ganancia_de_100(self):
        s = VariacionCreateUpdateSerializer(data=self._datos_variacion(porcentaje_ganancia='100'))
        self.assertFalse(s.is_valid())
        self.assertIn('porcentaje_ganancia', s.errors)


class ColoresPredeterminadosTests(TestCase):
    def test_crea_todos_la_primera_vez_y_ninguno_la_segunda(self):
        self.assertIn(f"Creados {len(COLORES_PREDEFINIDOS)}", crear_colores_predeterminados())
        self.assertEqual(Color.objects.count(), len(COLORES_PREDEFINIDOS))
        self.assertIn("Creados 0", crear_colores_predeterminados())
        self.assertEqual(Color.objects.count(), len(COLORES_PREDEFINIDOS))

    def test_omite_los_que_ya_existen_por_nombre_o_hex(self):
        Color.objects.create(nombre="rojo", codigo_hex="#123456")     # mismo nombre que 'Rojo'
        Color.objects.create(nombre="Mi azul", codigo_hex="#0000ff")  # mismo HEX que 'Azul'
        crear_colores_predeterminados()
        # Los 2 existentes reemplazan a 'Rojo' y 'Azul': el total no cambia
        self.assertEqual(Color.objects.count(), len(COLORES_PREDEFINIDOS))

    def test_el_script_apunta_a_los_settings_del_proyecto(self):
        script = (Path(settings.BASE_DIR) / "crear_colores.py").read_text(encoding="utf-8")
        modulo = re.search(r"DJANGO_SETTINGS_MODULE',\s*'([^']+)'", script).group(1)
        self.assertEqual(modulo, "tiendabuho.settings")
        self.assertIsNotNone(importlib.util.find_spec(modulo))


class AdminFormatoTests(TestCase):
    """Antes, format_html con {:.1f} o {:,.0f} fallaba y se mostraba N/A o 0."""

    def setUp(self):
        self.admin = VariacionAdmin(Variacion, admin.site)
        self.v = crear_variacion()  # margen 30 %, markup 42,86 %

    def test_margen_de_la_lista(self):
        html = str(self.admin.margen_real_display(self.v))
        self.assertIn(">30.0%<", html)
        self.assertIn("green", html)

    def test_margen_real_del_formulario(self):
        self.assertIn(">30.00%<", str(self.admin.margen_real_porcentaje_display(self.v)))

    def test_markup_real_del_formulario(self):
        self.assertIn(">42.86%<", str(self.admin.markup_real_porcentaje_display(self.v)))

    def test_descuento_aplicado(self):
        self.v.descuento_aplicado = crear_descuento(valor="20")
        self.assertIn("-$20,000", str(self.admin.descuento_monto_display(self.v)))

    def test_historial_de_precios(self):
        # Cambia la compra pero no el precio final (tipo 'compra')
        self.v.precio_compra = Decimal('60000')
        self.v.costo_fijo_unitario = Decimal('10000')
        self.v.save()
        h = HistorialPrecio.objects.get()
        self.assertEqual(h.tipo_cambio, 'compra')
        html = str(HistorialPrecioAdmin(HistorialPrecio, admin.site).precios_cambio(h))
        self.assertEqual(html, "$70,000 → <strong>$60,000</strong>")

    def test_valores_vacios_no_rompen_la_lista(self):
        self.v.precio_compra = None
        self.v.iva_porcentaje = None
        self.assertEqual(self.admin.precio_compra_display(self.v), "$0")
        self.assertIn("N/A", str(self.admin.margen_real_display(self.v)))


class DesgloseEscapaHtmlTests(TestCase):
    def desglose(self, nombre_descuento):
        d = crear_descuento(valor="20")
        Descuento.objects.filter(pk=d.pk).update(nombre=nombre_descuento)
        v = crear_variacion(descuento=Descuento.objects.get(pk=d.pk))
        return str(VariacionAdmin(Variacion, admin.site).desglose_completo_html(v))

    def test_el_nombre_del_descuento_se_escapa(self):
        html = self.desglose('<script>alert("x")</script>')
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;', html)

    def test_un_nombre_con_llaves_no_rompe_el_desglose(self):
        html = self.desglose('Promo {2x1}')
        self.assertNotIn('Error en desglose', html)
        self.assertIn('Promo {2x1}', html)


class SinExceptVaciosTests(TestCase):
    def test_no_hay_except_vacios_en_el_codigo(self):
        base = Path(settings.BASE_DIR)
        encontrados = [
            f"{ruta.relative_to(base)}:{n}"
            for ruta in base.rglob("*.py")
            if "venv" not in ruta.parts
            for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1)
            if re.match(r"\s*except\s*:", linea)
        ]
        self.assertEqual(encontrados, [])


class ColoresYTallasUnicosTests(TestCase):
    def test_color_con_el_mismo_nombre_sin_importar_mayusculas(self):
        Color.objects.create(nombre="Rojo", codigo_hex="#FF0000")
        with self.assertRaises(ValidationError):
            Color(nombre=" rojo ", codigo_hex="#00FF00").full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Color.objects.create(nombre="ROJO", codigo_hex="#00FF00")

    def test_color_con_el_mismo_hex_sin_importar_mayusculas(self):
        Color.objects.create(nombre="Rojo", codigo_hex="#FF0000")
        with self.assertRaises(ValidationError):
            Color(nombre="Rojo Fuego", codigo_hex="#ff0000").full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Color.objects.create(nombre="Rojo Fuego", codigo_hex="#ff0000")

    def test_color_se_normaliza_al_guardar(self):
        c = Color.objects.create(nombre="  Verde  ", codigo_hex=" #00ff00 ")
        self.assertEqual((c.nombre, c.codigo_hex), ("Verde", "#00FF00"))

    def test_colores_distintos_son_validos(self):
        Color.objects.create(nombre="Rojo", codigo_hex="#FF0000")
        Color(nombre="Azul", codigo_hex="#0000FF").full_clean()

    def test_talla_repetida_sin_importar_mayusculas_ni_espacios(self):
        Talla.objects.create(nombre="M")
        with self.assertRaises(ValidationError):
            Talla(nombre=" m ").full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Talla.objects.create(nombre=" m ")

    def test_tallas_distintas_son_validas(self):
        Talla.objects.create(nombre="M")
        Talla(nombre="L").full_clean()

    def test_el_admin_muestra_el_error_de_color_repetido(self):
        Color.objects.create(nombre="Rojo", codigo_hex="#FF0000")
        self.client.force_login(crear_usuario("jefe", superuser=True))
        resp = self.client.post(
            reverse('admin:productos_color_add'), {'nombre': 'rojo', 'codigo_hex': '#00FF00'}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Ya existe un color con ese nombre.")
        self.assertEqual(Color.objects.count(), 1)


class ImagenPrincipalTests(TestCase):
    def setUp(self):
        self.p = crear_producto()

    def imagen(self, principal, producto=None, nombre="a.jpg"):
        return ImagenProducto.objects.create(
            producto=producto or self.p, imagen=f"productos/{nombre}", principal=principal
        )

    def test_solo_una_principal_por_producto(self):
        self.imagen(True)
        with self.assertRaises(ValidationError):
            ImagenProducto(producto=self.p, imagen="productos/b.jpg", principal=True).full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.imagen(True, nombre="b.jpg")

    def test_varias_secundarias_estan_permitidas(self):
        self.imagen(True)
        self.imagen(False, nombre="b.jpg")
        self.imagen(False, nombre="c.jpg")
        self.assertEqual(self.p.imagenes.count(), 3)

    def test_otro_producto_puede_tener_su_propia_principal(self):
        self.imagen(True)
        self.imagen(True, producto=crear_producto("Pantalón"))
        self.assertEqual(ImagenProducto.objects.filter(principal=True).count(), 2)


class AdminImagenPrincipalTests(TestCase):
    def setUp(self):
        self.client.force_login(crear_usuario("jefe", superuser=True))
        self.p = crear_producto()
        self.a = ImagenProducto.objects.create(producto=self.p, imagen="productos/a.jpg", principal=True)
        self.b = ImagenProducto.objects.create(producto=self.p, imagen="productos/b.jpg", principal=False)

    def post(self, filas):
        data = {
            'nombre': self.p.nombre, 'descripcion': '', 'categoria': self.p.categoria_id,
            'activo': 'on',
            'imagenes-TOTAL_FORMS': len(filas), 'imagenes-INITIAL_FORMS': len(filas),
            'imagenes-MIN_NUM_FORMS': 0, 'imagenes-MAX_NUM_FORMS': 1000,
        }
        for i, (imagen, principal, borrar) in enumerate(filas):
            data[f'imagenes-{i}-id'] = imagen.pk
            data[f'imagenes-{i}-producto'] = self.p.pk
            if principal:
                data[f'imagenes-{i}-principal'] = 'on'
            if borrar:
                data[f'imagenes-{i}-DELETE'] = 'on'
        return self.client.post(reverse('admin:productos_producto_change', args=[self.p.pk]), data)

    def principales(self):
        return list(self.p.imagenes.filter(principal=True).values_list('pk', flat=True))

    def test_cambiar_la_principal_en_un_solo_guardado(self):
        # La nueva principal va primero: debe funcionar sin chocar con la restricción
        resp = self.post([(self.b, True, False), (self.a, False, False)])
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.principales(), [self.b.pk])

    def test_dos_principales_muestran_error(self):
        resp = self.post([(self.a, True, False), (self.b, True, False)])
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Solo puede haber una imagen principal por producto.")
        self.assertEqual(self.principales(), [self.a.pk])

    def test_borrar_la_principal_y_marcar_otra(self):
        resp = self.post([(self.b, True, False), (self.a, True, True)])
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.principales(), [self.b.pk])
        self.assertFalse(ImagenProducto.objects.filter(pk=self.a.pk).exists())
