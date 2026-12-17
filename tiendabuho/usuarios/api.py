"""Registro de clientes, sesión JWT y datos del usuario actual."""
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle

Usuario = get_user_model()


class UsuarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'rol']
        read_only_fields = ['id', 'username', 'rol']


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
