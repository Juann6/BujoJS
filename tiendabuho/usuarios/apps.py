from importlib import import_module

from django.apps import AppConfig


class UsuariosConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "usuarios"

    def ready(self):
        # Registra la autenticación propia en la documentación de la API
        import_module(f"{self.name}.esquema")
