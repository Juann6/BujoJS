from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm

from .models import Usuario


class ClaveTemporalForm(AdminPasswordChangeForm):
    """La contraseña que un administrador le pone a otro usuario es temporal."""

    def save(self, commit=True):
        self.user._clave_temporal = True
        self.user.debe_cambiar_clave = True
        usuario = super().save(commit=False)
        if commit:
            usuario.save()
        return usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "email", "first_name", "last_name", "rol", "is_staff", "is_active",
                    "debe_cambiar_clave")
    list_filter = ("rol", "is_staff", "is_superuser", "is_active", "debe_cambiar_clave")
    readonly_fields = ("debe_cambiar_clave",)
    change_password_form = ClaveTemporalForm
    fieldsets = UserAdmin.fieldsets + (
        ("Rol en la tienda", {"fields": ("rol", "debe_cambiar_clave")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Rol en la tienda", {"fields": ("rol",)}),
    )

    def save_model(self, request, obj, form, change):
        if not change:
            # La contraseña que pone el administrador al crear el usuario es temporal
            obj.debe_cambiar_clave = True
            obj._clave_temporal = True
        super().save_model(request, obj, form, change)
