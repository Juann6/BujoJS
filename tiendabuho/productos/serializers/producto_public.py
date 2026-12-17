from rest_framework import serializers
from productos.models import Producto
from productos.serializers.categoria import CategoriaSerializer

class ProductoPublicSerializer(serializers.ModelSerializer):
    categoria = CategoriaSerializer(read_only=True)
    
    es_nuevo = serializers.ReadOnlyField()
    es_actualizado = serializers.ReadOnlyField()
    stock_total = serializers.ReadOnlyField()
    tiene_stock = serializers.ReadOnlyField()
    precio_real = serializers.ReadOnlyField()
    estado = serializers.ReadOnlyField()
    
    class Meta:
        model = Producto
        fields = [
            'id',
            'nombre',
            'categoria',
            'precio_real',
            'stock_total',
            'tiene_stock',
            'estado',
            'es_nuevo',
            'es_actualizado',
            'es_destacado',
        ]