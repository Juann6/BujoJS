from rest_framework import serializers
from productos.models import Variacion

class VariacionAdminSerializer(serializers.ModelSerializer):
    
    desglose = serializers.SerializerMethodField()
    
    class Meta:
        model = Variacion
        Fields = '__all__'
        
    def get_desglose(self, obj):
        return obj.desglose_completo
    