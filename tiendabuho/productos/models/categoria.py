from django.db import models

class Categoria(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    activa = models.BooleanField(default=True)
    creada = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name ="Categoría"
        verbose_name_plural = "Categorías"
        
    def __str__(self):
        return self.nombre
        