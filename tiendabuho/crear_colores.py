import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tu_proyecto.settings')
django.setup()

from productos.models import crear_colores_predeterminados

if __name__ == '__main__':
    resultado = crear_colores_predeterminados()
    print(f"✅ {resultado}")