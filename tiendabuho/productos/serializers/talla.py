from rest_framework import serializers
from productos.models import Talla

class TallaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Talla
        fields = ['id', 'nombre']
        read_only_fields = ['id', 'nombre']