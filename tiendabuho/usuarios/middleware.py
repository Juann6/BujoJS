"""En el panel de Django, quien tiene contraseña temporal solo puede cambiarla o salir."""
from django.shortcuts import redirect
from django.urls import reverse


class ClaveTemporalPanelMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, 'user', None)
        if (usuario is not None and usuario.is_authenticated and getattr(usuario, 'debe_cambiar_clave', False)
                and request.path.startswith(reverse('admin:index'))):
            permitidas = {reverse('admin:password_change'), reverse('admin:password_change_done'),
                          reverse('admin:logout'), reverse('admin:jsi18n')}
            if request.path not in permitidas:
                return redirect('admin:password_change')
        return self.get_response(request)
