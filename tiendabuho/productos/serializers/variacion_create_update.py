from rest_framework import serializers
from productos.models import Variacion

class VariacionCreateUpdateSerializer(serializers.ModelSerializer):
    
    class Meta:
        model= Variacion
        fields = [
            'producto',
            'color',
            'talla',
            'stock',
            'precio_compra',
            'costo_fijo_unitario',
            'porcentaje_ganancia',
            'iva_porcentaje',
            'descuento_aplicado'
        ]
        
    def validate_porcentaje_ganancia(self, value):
        if value >= 100:
            raise serializers.ValidationError(
                "El porcentaje de ganancia no puede ser mayor o igual a 100"
            )
        return value
    
    def validate(self,data):
        if data.get('precio_compra', 0) < 0:
            raise serializers.ValidationError(
                "El precio de compra no puede ser negativo"
            )
        return data