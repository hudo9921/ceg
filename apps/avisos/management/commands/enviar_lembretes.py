from django.core.management.base import BaseCommand

from apps.avisos.lembretes import rodar


class Command(BaseCommand):
    help = 'Envia agora os lembretes de abertura e de prazo de pagamento que já chegaram (sem repetir os enviados).'

    def handle(self, *args, **options):
        self.stdout.write(str(rodar()))
