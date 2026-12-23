from django.core.management.base import BaseCommand, CommandError

from institucion.verificacion import verificar


class Command(BaseCommand):
    help = "Revisa choques de horario, cupos, promedios y estatus."

    def handle(self, *args, **options):
        errores = verificar()
        if errores:
            raise CommandError("\n".join(errores[:30]) + f"\nTotal de problemas: {len(errores)}")
        self.stdout.write(self.style.SUCCESS("Sin choques, sin cupos rebasados y promedios coherentes."))
