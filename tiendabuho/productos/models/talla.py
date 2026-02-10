from django.db import models

class Talla(models.Model):
    nombre = models.CharField(max_length=10)
    
    class Meta:
        verbose_name = "Talla"
        verbose_name_plural = "Tallas"
        
    def __str__(self):
        return self.nombre