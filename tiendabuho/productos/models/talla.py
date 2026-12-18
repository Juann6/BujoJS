from django.db import models
from django.db.models.functions import Lower

class Talla(models.Model):
    nombre = models.CharField(max_length=10)
    
    class Meta:
        verbose_name = "Talla"
        verbose_name_plural = "Tallas"
        constraints = [
            # Sin distinguir mayúsculas: 'M' = 'm' (los espacios se quitan al guardar)
            models.UniqueConstraint(
                Lower('nombre'), name='talla_nombre_unico',
                violation_error_message="Ya existe una talla con ese nombre.",
            ),
        ]

    def clean(self):
        self.nombre = (self.nombre or '').strip()
        super().clean()

    def save(self, *args, **kwargs):
        self.nombre = (self.nombre or '').strip()
        super().save(*args, **kwargs)
        
    def __str__(self):
        return self.nombre