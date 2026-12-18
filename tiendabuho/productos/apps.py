from django.apps import AppConfig
from django.db.models.signals import post_migrate


class ProductosConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "productos"

    def ready(self):
        from .roles import configurar_grupos

        # Después de migrar ya existen los permisos de todos los modelos
        post_migrate.connect(configurar_grupos, sender=self, dispatch_uid='productos_configurar_grupos')
