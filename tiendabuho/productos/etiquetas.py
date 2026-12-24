"""
Etiquetas con código de barras en PDF (reportlab).

Cada etiqueta lleva el nombre del producto, el color y la talla (si no son "Única"), el precio
final vigente y el código de barras en Code 128: el código de la variación o, si no tiene, su SKU.
"""
from decimal import Decimal
from io import BytesIO

from reportlab.graphics.barcode.code128 import Code128
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from productos.models import ConfiguracionSistema
from productos.models.variacion import es_opcion_unica

MARGEN_HOJA = 8 * mm       # Borde de la hoja carta que la impresora no alcanza
MARGEN_ETIQUETA = 1.5 * mm
MAX_ANCHO_BARRA = 0.4 * mm  # Más ancho no mejora la lectura y desperdicia espacio
MAX_ETIQUETAS = 1000


class ErrorEtiquetas(ValueError):
    pass


def codigo_de(variacion):
    return variacion.codigo_barras or variacion.sku


def formato_precio(valor):
    """$119.000 (pesos colombianos, sin decimales si son cero)."""
    valor = Decimal(valor or 0)
    entero = f"{int(valor):,}".replace(',', '.')
    centavos = int((valor - int(valor)) * 100)
    return f"${entero}" + (f",{centavos:02d}" if centavos else "")


def _recortar(texto, fuente, tamano, ancho):
    if stringWidth(texto, fuente, tamano) <= ancho:
        return texto
    while texto and stringWidth(texto + "…", fuente, tamano) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def _dibujar(c, v, x, y, ancho, alto):
    """Una etiqueta con su esquina inferior izquierda en (x, y)."""
    m = MARGEN_ETIQUETA
    util = ancho - 2 * m
    tam_nombre = max(5.0, min(8.0, alto / mm * 0.3))
    tam_detalle = tam_nombre - 1
    tam_precio = tam_nombre + 2

    arriba = y + alto - m
    c.setFont('Helvetica-Bold', tam_nombre)
    c.drawString(x + m, arriba - tam_nombre, _recortar(v.producto.nombre, 'Helvetica-Bold', tam_nombre, util))
    opciones = [o for o in (v.color.nombre, v.talla.nombre) if not es_opcion_unica(o)]
    linea = arriba - tam_nombre - 1
    if opciones:
        c.setFont('Helvetica', tam_detalle)
        linea -= tam_detalle
        c.drawString(x + m, linea, _recortar(" / ".join(opciones), 'Helvetica', tam_detalle, util * 0.55))
    precio = formato_precio(v.precio_final_calculado)
    c.setFont('Helvetica-Bold', tam_precio)
    c.drawRightString(x + ancho - m, arriba - tam_nombre - 1 - tam_precio, precio)

    # Código de barras en lo que queda, con el texto legible debajo
    codigo = codigo_de(v)
    tam_codigo = 5.5
    base = y + m + tam_codigo + 1
    alto_barras = (arriba - tam_nombre - 2 - tam_precio - 2) - base
    if alto_barras < 4 * mm:
        raise ErrorEtiquetas("La etiqueta es muy pequeña para el código de barras: aumenta el alto en la configuración.")
    prueba = Code128(codigo, barWidth=1, barHeight=alto_barras, quiet=False)
    ancho_barra = min(MAX_ANCHO_BARRA, util / prueba.width)
    barras = Code128(codigo, barWidth=ancho_barra, barHeight=alto_barras, quiet=False)
    if ancho_barra < 0.17 * mm:
        raise ErrorEtiquetas(f"El código {codigo} no cabe a lo ancho de la etiqueta: aumenta el ancho en la configuración.")
    barras.drawOn(c, x + (ancho - barras.width) / 2, base)
    c.setFont('Helvetica', tam_codigo)
    c.drawCentredString(x + ancho / 2, y + m, codigo)


def generar_pdf(variaciones, configuracion=None):
    """
    variaciones: lista de Variacion (con producto, color y talla), una por cada etiqueta.
    Devuelve los bytes del PDF.
    """
    if not variaciones:
        raise ErrorEtiquetas("No hay etiquetas para imprimir.")
    if len(variaciones) > MAX_ETIQUETAS:
        raise ErrorEtiquetas(f"Se pueden imprimir máximo {MAX_ETIQUETAS} etiquetas a la vez.")
    conf = configuracion or ConfiguracionSistema.obtener_configuracion()
    ancho, alto = float(conf.etiqueta_ancho_mm) * mm, float(conf.etiqueta_alto_mm) * mm
    salida = BytesIO()

    if conf.etiqueta_formato == ConfiguracionSistema.FormatoEtiqueta.ROLLO:
        c = canvas.Canvas(salida, pagesize=(ancho, alto))
        for v in variaciones:
            _dibujar(c, v, 0, 0, ancho, alto)
            c.showPage()
    else:
        hoja_ancho, hoja_alto = letter
        columnas = int((hoja_ancho - 2 * MARGEN_HOJA) // ancho)
        filas = int((hoja_alto - 2 * MARGEN_HOJA) // alto)
        if columnas < 1 or filas < 1:
            raise ErrorEtiquetas("La etiqueta no cabe en una hoja carta.")
        c = canvas.Canvas(salida, pagesize=letter)
        por_hoja = columnas * filas
        for i, v in enumerate(variaciones):
            if i and i % por_hoja == 0:
                c.showPage()
            posicion = i % por_hoja
            fila, columna = divmod(posicion, columnas)
            x = MARGEN_HOJA + columna * ancho
            y = hoja_alto - MARGEN_HOJA - (fila + 1) * alto
            _dibujar(c, v, x, y, ancho, alto)
        c.showPage()
    c.setTitle("Etiquetas Tienda Búho")
    c.save()
    return salida.getvalue()
