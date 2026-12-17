from django.core.management.base import BaseCommand

from productos.models import Venta


class Command(BaseCommand):
    help = (
        "Marca como VENCIDA los pedidos en línea cuya reserva ya venció. "
        "Las unidades ya no contaban como apartadas; esto solo actualiza el estado. "
        "Se puede programar cada pocos minutos (Programador de tareas o cron)."
    )

    def handle(self, *args, **options):
        cantidad = Venta.marcar_reservas_vencidas()
        self.stdout.write(self.style.SUCCESS(f"{cantidad} pedidos marcados como vencidos."))
