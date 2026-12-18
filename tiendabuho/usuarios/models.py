from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class UsuarioManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("rol", Usuario.Rol.ADMINISTRADOR)
        return super().create_superuser(username, email, password, **extra_fields)


class Usuario(AbstractUser):
    """Usuario de la tienda. El rol define qué puede hacer en la API."""

    class Rol(models.TextChoices):
        ADMINISTRADOR = "ADMINISTRADOR", "Administrador"
        VENDEDOR = "VENDEDOR", "Vendedor"
        CLIENTE = "CLIENTE", "Cliente"

    rol = models.CharField(
        max_length=20,
        choices=Rol.choices,
        default=Rol.CLIENTE,
    )

    objects = UsuarioManager()

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    GRUPOS_POR_ROL = {"VENDEDOR": "Vendedores", "ADMINISTRADOR": "Administradores"}

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        update_fields = kwargs.get('update_fields')
        if update_fields is None or 'rol' in update_fields:
            self._sincronizar_grupos()

    def _sincronizar_grupos(self):
        """El usuario queda solo en el grupo de permisos del admin que corresponde a su rol."""
        from django.contrib.auth.models import Group

        grupos = Group.objects.filter(name__in=self.GRUPOS_POR_ROL.values())
        correcto = self.GRUPOS_POR_ROL.get(self.rol)
        self.groups.remove(*[g for g in grupos if g.name != correcto])
        if correcto:
            grupo, _ = Group.objects.get_or_create(name=correcto)
            self.groups.add(grupo)

    @property
    def es_administrador(self):
        return self.rol == self.Rol.ADMINISTRADOR

    @property
    def es_vendedor(self):
        return self.rol == self.Rol.VENDEDOR

    @property
    def es_cliente(self):
        return self.rol == self.Rol.CLIENTE
