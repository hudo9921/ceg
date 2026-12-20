"""
Arquiva um GOM e cria o GOM novo no lugar dele (apps/goms/arquivo.py).

Sem --confirmar só mostra o que vai acontecer. Exemplo:
    python manage.py arquivar_gom valcegs --equipe Val:OWNER Juno:ADMIN Lisa:ADMIN --site https://exemplo.com.br --confirmar

Os convites saem com 7 dias de validade; cada pessoa cria o próprio usuário e senha e ativa o 2FA.
"""
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse

from apps.goms.arquivo import arquivar
from apps.goms.models import Gom, GomMembership


class Command(BaseCommand):
    help = 'Guarda os dados do GOM num arquivo (só a equipe vê) e começa um GOM novo com as mesmas configurações.'

    def add_arguments(self, parser):
        parser.add_argument('slug', help='Endereço do GOM a arquivar (ex.: valcegs).')
        parser.add_argument('--equipe', nargs='*', default=[],
                            help='Convites no GOM novo, como Nome:OWNER ou Nome:ADMIN (admin com acesso completo).')
        parser.add_argument('--site', default='', help='Endereço do site para montar os links dos convites.')
        parser.add_argument('--confirmar', action='store_true', help='Sem isto, só mostra o que seria feito.')

    def handle(self, *args, slug, equipe, site, confirmar, **options):
        gom = Gom.objects.filter(slug=slug).first()
        if gom is None:
            raise CommandError(f'Nenhum GOM com o endereço "{slug}".')
        if gom.arquivado:
            raise CommandError(f'{gom.name} já é um arquivo.')
        pessoas = []
        for item in equipe:
            nome, _, papel = item.partition(':')
            papel = (papel or 'ADMIN').upper()
            if not nome.strip() or papel not in GomMembership.Role.values:
                raise CommandError(f'Use Nome:OWNER ou Nome:ADMIN (recebi "{item}").')
            pessoas.append((nome.strip(), papel))
        if pessoas and not any(p == GomMembership.Role.OWNER for _, p in pessoas):
            raise CommandError('Inclua pelo menos uma pessoa como OWNER (dono do GOM novo).')

        self.stdout.write(f'GOM: {gom.name} ({gom.slug})')
        self.stdout.write(f'  CEGs: {gom.cegs.count()} · caixas: {gom.caixas.count()} · '
                          f'vitrine: {gom.itens_vitrine.count()} · equipe: {gom.memberships.filter(is_active=True).count()}')
        self.stdout.write(f'Vai virar "{gom.name} (arquivo)" e um GOM novo "{gom.name}" fica com o endereço /gom/{gom.slug}/.')
        for nome, papel in pessoas:
            self.stdout.write(f'  Convite: {nome} ({GomMembership.Role(papel).label})')
        if not confirmar:
            self.stdout.write(self.style.WARNING('Nada foi feito. Rode de novo com --confirmar.'))
            return

        novo, convites = arquivar(gom, equipe=pessoas)
        self.stdout.write(self.style.SUCCESS(f'Pronto: arquivo #{gom.pk} e GOM novo #{novo.pk} ({novo.slug}).'))
        for nome, papel, token in convites:
            self.stdout.write(f'  {nome}: {site.rstrip("/")}{reverse("gom_invite_accept", args=[token])}')
