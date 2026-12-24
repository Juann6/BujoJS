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
    debe_cambiar_clave = models.BooleanField(
        "debe cambiar la contraseña", default=False, db_default=False,
        help_text="La contraseña es temporal (la puso un administrador): hasta cambiarla solo "
                  "puede cambiar la contraseña.",
    )

    objects = UsuarioManager()

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

    GRUPOS_POR_ROL = {"VENDEDOR": "Vendedores", "ADMINISTRADOR": "Administradores"}

    ROLES_CON_PANEL = {"VENDEDOR", "ADMINISTRADOR"}

    def es_administrador_activo(self):
        return self.is_active and (self.is_superuser or self.rol == self.Rol.ADMINISTRADOR)

    def save(self, *args, **kwargs):
        # Al cambiar la contraseña deja de ser temporal, salvo que la ponga un administrador
        if self.pk and self.debe_cambiar_clave and not getattr(self, '_clave_temporal', False):
            guardada = type(self).objects.filter(pk=self.pk).values_list('password', flat=True).first()
            if guardada is not None and guardada != self.password:
                self.debe_cambiar_clave = False
                update_fields = kwargs.get('update_fields')
                if update_fields is not None:
                    kwargs['update_fields'] = set(update_fields) | {'debe_cambiar_clave'}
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
