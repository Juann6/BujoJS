from django.db import models 
from .producto import Producto


class ImagenProducto(models.Model):
    producto = models.ForeignKey(
        Producto,
        on_delete = models.CASCADE,
        related_name= 'imagenes'
    )
    imagen = models.ImageField(upload_to = 'productos/')
    principal = models.BooleanField (default =False)
    
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"Imagen de {self.producto.nombre}"