from rest_framework import serializers
from productos.models import Variacion
from productos.serializers.color import ColorSerializer
from productos.serializers.talla import TallaSerializer

class VariacionPublicSerializer(serializers.ModelSerializer):
    color = ColorSerializer(read_only=True)
    talla = TallaSerializer(read_only=True)

    precio_final = serializers.DecimalField(
        source='precio_final_calculado',
        max_digits=12,
        decimal_places=2,
        read_only=True
    )

    descuento = serializers.SerializerMethodField()

    class Meta:
        model = Variacion
        fields = [
            'id',
            'color',
            'talla',
            'stock',
            'precio_final',
            'descuento',
        ]

    def get_descuento(self, obj):
        if obj.descuento_monto > 0:
            return {
                'monto': obj.descuento_monto,
                'porcentaje': obj.descuento_porcentaje,
            }
        return None
