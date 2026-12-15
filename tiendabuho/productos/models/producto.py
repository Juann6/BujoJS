# producto.py
from decimal import Decimal
from django.db import models
from django.utils import timezone
from .descuento import Descuento
from .categoria import Categoria

class Producto(models.Model):
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True)
    
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='productos'
    )
    
    activo = models.BooleanField(default=True)
    
    # NUEVO: Campo para destacar productos manualmente
    es_destacado = models.BooleanField(
        default=False,
        help_text="Activa para mostrar este producto en la sección de destacados"
    )
    
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    # ========== PROPIEDADES DE ESTADO (AUTOMÁTICAS) ==========
    
    @property
    def es_nuevo(self):
        """True si fue creado en los últimos 7 días"""
        if self.fecha_creacion:
            return (timezone.now() - self.fecha_creacion).days <= 7
        return False
    
    @property
    def es_actualizado(self):
        """True si fue actualizado en los últimos 7 días, pero ya no es nuevo"""
        if self.fecha_creacion and self.fecha_actualizacion:
            no_es_nuevo = (timezone.now() - self.fecha_creacion).days > 7
            fue_actualizado = (timezone.now() - self.fecha_actualizacion).days <= 7
            return no_es_nuevo and fue_actualizado
        return False

    # ========== MÉTODOS SIMPLIFICADOS ==========
    
    @property
    def stock_total(self):
        """Suma el stock de todas las variaciones"""
        return sum(v.stock for v in self.variaciones.all()) if hasattr(self, 'variaciones') else 0
    
    @property
    def tiene_stock(self):
        """Verifica si al menos una variación tiene stock"""
        if hasattr(self, 'variaciones'):
            return self.variaciones.filter(stock__gt=0).exists()
        return False
    
    @property
    def precio_real(self):
        """
        Precio REAL para mostrar: el de la variación más barata.

        Se calcula en el momento (precio_final_calculado) en lugar de usar el
        campo guardado precio_final, porque ese campo solo se actualiza al
        guardar la variación: si un descuento vence o todavía no empieza,
        el valor guardado queda desactualizado.

        Usa variaciones.all() para aprovechar prefetch_related si existe.
        """
        precios = [
            v.precio_final_calculado
            for v in self.variaciones.all()
            if v.precio_final_calculado > 0
        ]
        return min(precios) if precios else Decimal('0.00')
    
    @property
    def estado(self):
        """Estado del producto para el frontend"""
        if not self.activo:
            return "inactivo"
        if not self.tiene_stock:
            return "agotado"
        return "disponible"
    
    # ========== MÉTODOS MÁGICOS ==========
    
    def __str__(self):
        return self.nombre
    
    class Meta:
        verbose_name = "Producto"
        verbose_name_plural = "Productos"
        ordering = ['nombre']