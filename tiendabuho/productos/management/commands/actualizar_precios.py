"""
Recalcula el precio final guardado de las variaciones cuyo descuento empezó o
terminó. El catálogo muestra siempre el precio al momento, pero el filtro por
precio usa el valor guardado: conviene programar este comando (ej. cada hora).
"""
from django.core.management.base import BaseCommand

from productos.models import Variacion
from productos.models.configuracion import unidad_redondeo_actual


class Command(BaseCommand):
    help = "Actualiza el precio guardado de las variaciones cuando cambia la vigencia de un descuento."

    def handle(self, *args, **options):
        unidad = unidad_redondeo_actual()
        actualizadas = 0
        for variacion in Variacion.objects.select_related('descuento_aplicado', 'producto', 'color', 'talla'):
            variacion._cache_unidad_redondeo = unidad
            if variacion.precio_final != variacion.precio_final_calculado:
                variacion._razon_cambio = "Inicio o fin de vigencia del descuento"
                variacion.save()
                actualizadas += 1
        self.stdout.write(f"{actualizadas} variaciones actualizadas.")
