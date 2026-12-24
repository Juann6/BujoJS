"""Registro de clientes, sesión JWT, datos del usuario actual y contraseña."""
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from drf_spectacular.utils import extend_schema
from django.db import transaction
from django.db.models import Q
from rest_framework import generics, mixins, serializers, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

Usuario = get_user_model()


class UsuarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'rol', 'debe_cambiar_clave']
        read_only_fields = ['id', 'username', 'rol', 'debe_cambiar_clave']


class RegistroSerializer(serializers.ModelSerializer):
    """La cuenta queda siempre con rol Cliente (vendedores y administradores los crea un administrador)."""
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    class Meta:
        model = Usuario
        fields = ['id', 'username', 'email', 'password', 'first_name', 'last_name', 'rol']
        read_only_fields = ['id', 'rol']
        extra_kwargs = {'email': {'required': True, 'allow_blank': False}}

    def validate_email(self, valor):
        valor = valor.strip().lower()
        if Usuario.objects.filter(email__iexact=valor).exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese correo.")
        return valor

    def validate(self, attrs):
        usuario = Usuario(username=attrs.get('username'), email=attrs.get('email'),
                          first_name=attrs.get('first_name', ''), last_name=attrs.get('last_name', ''))
        try:
            validate_password(attrs['password'], usuario)
        except Exception as e:  # django.core.exceptions.ValidationError
            raise serializers.ValidationError({'password': list(getattr(e, 'messages', [str(e)]))})
        return attrs

    def create(self, datos):
        return Usuario.objects.create_user(rol=Usuario.Rol.CLIENTE, is_staff=False, is_superuser=False, **datos)


@extend_schema(tags=['Cuenta'], summary="Crear una cuenta de cliente")
class RegistroView(generics.CreateAPIView):
    serializer_class = RegistroSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'registro'


@extend_schema(tags=['Cuenta'], summary="Mis datos")
class YoView(generics.RetrieveUpdateAPIView):
    serializer_class = UsuarioSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch']

    def get_object(self):
        return self.request.user


# ---------- Recuperar y cambiar la contraseña ----------

def _validar_clave(clave, usuario):
    try:
        validate_password(clave, usuario)
    except DjangoValidationError as e:
        raise serializers.ValidationError({'nueva': list(e.messages)})


class RecuperarSerializer(serializers.Serializer):
    correo = serializers.EmailField()


class ConfirmarRecuperacionSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    nueva = serializers.CharField(write_only=True, style={'input_type': 'password'})

    def validate(self, attrs):
        try:
            pk = force_str(urlsafe_base64_decode(attrs['uid']))
            usuario = Usuario.objects.get(pk=pk, is_active=True)
        except (ValueError, TypeError, OverflowError, Usuario.DoesNotExist):
            usuario = None
        if usuario is None or not default_token_generator.check_token(usuario, attrs['token']):
            raise serializers.ValidationError("El enlace no es válido o ya venció. Pide uno nuevo.")
        _validar_clave(attrs['nueva'], usuario)
        attrs['usuario'] = usuario
        return attrs


class CambiarClaveSerializer(serializers.Serializer):
    actual = serializers.CharField(write_only=True, style={'input_type': 'password'})
    nueva = serializers.CharField(write_only=True, style={'input_type': 'password'})

    def validate(self, attrs):
        usuario = self.context['request'].user
        if not usuario.check_password(attrs['actual']):
            raise serializers.ValidationError({'actual': ["La contraseña actual no es correcta."]})
        _validar_clave(attrs['nueva'], usuario)
        return attrs


class MensajeSerializer(serializers.Serializer):
    detail = serializers.CharField()


MENSAJE_RECUPERAR = "Si hay una cuenta con ese correo, te enviamos un enlace para cambiar la contraseña."


class LimiteClave:
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'clave'


@extend_schema(tags=['Cuenta'], request=RecuperarSerializer, responses=MensajeSerializer,
               summary="Recuperar la contraseña (siempre responde 200)")
class RecuperarClaveView(LimiteClave, APIView):
    def post(self, request):
        datos = RecuperarSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        correo = datos.validated_data['correo'].strip()
        for usuario in Usuario.objects.filter(email__iexact=correo, is_active=True):
            if not usuario.has_usable_password():
                continue
            uid = urlsafe_base64_encode(force_bytes(usuario.pk))
            token = default_token_generator.make_token(usuario)
            enlace = f"{settings.FRONTEND_URL}/recuperar-clave?{urlencode({'uid': uid, 'token': token})}"
            horas = settings.PASSWORD_RESET_TIMEOUT // 3600
            send_mail(
                subject="Tienda Búho: cambia tu contraseña",
                message=(
                    f"Hola {usuario.first_name or usuario.username}:\n\n"
                    f"Para cambiar tu contraseña abre este enlace (vence en {horas} horas):\n{enlace}\n\n"
                    "Si no lo pediste, ignora este correo: tu contraseña no cambia."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[usuario.email], fail_silently=True,
            )
        return Response({'detail': MENSAJE_RECUPERAR})


@extend_schema(tags=['Cuenta'], request=ConfirmarRecuperacionSerializer, responses=MensajeSerializer,
               summary="Cambiar la contraseña con el enlace del correo")
class ConfirmarRecuperacionView(LimiteClave, APIView):
    def post(self, request):
        datos = ConfirmarRecuperacionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        usuario = datos.validated_data['usuario']
        usuario.set_password(datos.validated_data['nueva'])
        usuario.save(update_fields=['password'])
        return Response({'detail': "Listo: ya puedes iniciar sesión con tu nueva contraseña."})


@extend_schema(tags=['Cuenta'], request=CambiarClaveSerializer, responses=MensajeSerializer,
               summary="Cambiar mi contraseña (con sesión)")
class CambiarClaveView(LimiteClave, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        datos = CambiarClaveSerializer(data=request.data, context={'request': request})
        datos.is_valid(raise_exception=True)
        request.user.set_password(datos.validated_data['nueva'])
        request.user.save(update_fields=['password'])
        return Response({'detail': "Tu contraseña cambió."})


# ---------- Usuarios (solo administradores) ----------

class UsuarioAdminSerializer(serializers.ModelSerializer):
    """
    Crear: usuario, nombre, correo, rol y contraseña temporal (debe cambiarla al entrar).
    Editar: nombre, correo, rol y activo. No se borra: se desactiva.
    """
    password = serializers.CharField(
        write_only=True, required=False, style={'input_type': 'password'},
        help_text="Contraseña temporal (solo al crear). El usuario debe cambiarla al entrar.",
    )

    class Meta:
        model = Usuario
        fields = ['id', 'username', 'first_name', 'last_name', 'email', 'rol', 'is_active',
                  'debe_cambiar_clave', 'password', 'last_login', 'date_joined']
        read_only_fields = ['id', 'debe_cambiar_clave', 'last_login', 'date_joined']
        extra_kwargs = {'email': {'required': True, 'allow_blank': False}}

    def get_fields(self):
        campos = super().get_fields()
        if self.instance is not None:
            campos['username'].read_only = True  # El usuario no cambia
            campos['password'].read_only = True  # La contraseña la cambia el propio usuario
        return campos

    def validate_email(self, valor):
        valor = valor.strip().lower()
        otros = Usuario.objects.filter(email__iexact=valor)
        if self.instance is not None:
            otros = otros.exclude(pk=self.instance.pk)
        if otros.exists():
            raise serializers.ValidationError("Ya existe una cuenta con ese correo.")
        return valor

    def validate(self, attrs):
        if self.instance is None:
            if not attrs.get('password'):
                raise serializers.ValidationError({'password': ["Escribe una contraseña temporal."]})
            temporal = Usuario(username=attrs.get('username'), email=attrs.get('email'),
                               first_name=attrs.get('first_name', ''), last_name=attrs.get('last_name', ''))
            try:
                validate_password(attrs['password'], temporal)
            except DjangoValidationError as e:
                raise serializers.ValidationError({'password': list(e.messages)})
        return attrs

    def create(self, datos):
        clave = datos.pop('password')
        usuario = Usuario(**datos)
        usuario.is_staff = usuario.rol in Usuario.ROLES_CON_PANEL
        usuario.set_password(clave)
        usuario.debe_cambiar_clave = True
        usuario._clave_temporal = True
        usuario.save()
        return usuario

    def update(self, usuario, datos):
        quien = self.context['request'].user
        nuevo_rol = datos.get('rol', usuario.rol)
        nuevo_activo = datos.get('is_active', usuario.is_active)
        with transaction.atomic():
            # Bloquea a los administradores para que dos cambios a la vez no dejen la tienda sin ninguno
            admins = list(Usuario.objects.select_for_update().filter(
                Q(is_superuser=True) | Q(rol=Usuario.Rol.ADMINISTRADOR), is_active=True).order_by('pk'))
            usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
            if usuario.pk == quien.pk:
                if nuevo_rol != usuario.rol:
                    raise serializers.ValidationError({'rol': ["No puedes cambiar tu propio rol."]})
                if not nuevo_activo:
                    raise serializers.ValidationError({'is_active': ["No puedes desactivar tu propia cuenta."]})
            seguira_admin = nuevo_activo and (usuario.is_superuser or nuevo_rol == Usuario.Rol.ADMINISTRADOR)
            if usuario.es_administrador_activo() and not seguira_admin:
                if not [a for a in admins if a.pk != usuario.pk]:
                    raise serializers.ValidationError(
                        "No se puede: es el último administrador activo de la tienda.")
            if usuario.is_active and not nuevo_activo:
                from productos.models import TurnoCaja
                if TurnoCaja.abierto_de(usuario):
                    raise serializers.ValidationError(
                        {'is_active': ["Tiene un turno de caja abierto: ciérralo antes de desactivarlo."]})
            for campo, valor in datos.items():
                setattr(usuario, campo, valor)
            if 'rol' in datos and not usuario.is_superuser:
                usuario.is_staff = usuario.rol in Usuario.ROLES_CON_PANEL
            usuario.save()
        return usuario


@extend_schema(tags=['Usuarios'])
class UsuarioAdminViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                          mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Solo administradores. No hay borrado: un usuario se desactiva con is_active=false."""
    serializer_class = UsuarioAdminSerializer
    filterset_fields = ['rol', 'is_active']
    search_fields = ['username', 'first_name', 'last_name', 'email']
    ordering_fields = ['username', 'date_joined', 'last_login']
    ordering = ['username']
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_permissions(self):
        from productos.api.permisos import EsAdministrador
        return [EsAdministrador()]

    def get_queryset(self):
        return Usuario.objects.all()
