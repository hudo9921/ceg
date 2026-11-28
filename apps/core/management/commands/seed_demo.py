"""
Monta a demonstração (docs/DEMO.md) no banco demo.sqlite3: Fake Gom, equipe, 24 joiners e CEGs de SHINee,
BIGBANG e Baekhyun em todas as etapas. Use pelo scripts/demo.ps1, que apaga o banco e roda tudo do zero.

    $env:DEMO_MODE='1'; $env:DATABASE_URL='sqlite:///demo.sqlite3'; python manage.py seed_demo
"""
import sqlite3

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.core.demo import cenario, construir, dados, vida
from apps.goms.models import Gom
from apps.groups.models import KpopGroup

TABELAS_CATALOGO = ('groups_kpopgroup', 'groups_groupmember', 'groups_era')


class Command(BaseCommand):
    help = 'Cria a Fake Gom da demonstração (só com DEMO_MODE e o banco demo.sqlite3).'

    def add_arguments(self, parser):
        parser.add_argument('--catalogo', default=str(settings.BASE_DIR / 'db.sqlite3'),
                            help='Banco SQLite de onde copiar o catálogo de grupos e eras (padrão: db.sqlite3).')

    def handle(self, *args, **opts):
        nome = str(connection.settings_dict.get('NAME', ''))
        if not settings.DEMO_MODE or not nome.endswith('demo.sqlite3'):
            raise CommandError('Só roda com DEMO_MODE=1 e DATABASE_URL apontando para demo.sqlite3 (use scripts/demo.ps1).')
        if Gom.objects.filter(slug=dados.GOM_SLUG).exists():
            raise CommandError('A demonstração já existe. Para recomeçar: scripts/demo.ps1 -Reset')
        if not KpopGroup.objects.exists():
            self._copiar_catalogo(opts['catalogo'])
        for nome_artista in ('SHINee', 'BIGBANG', 'Byun Baek-hyun'):
            if not KpopGroup.objects.filter(name__iexact=nome_artista).exists():
                raise CommandError(f'{nome_artista} não está no catálogo copiado.')

        self.stdout.write('Montando a Fake Gom...')
        with transaction.atomic():
            construir.AGORA = None
            gom = construir.criar_gom()
            equipe = construir.criar_equipe(gom)
            joiners = construir.criar_joiners(gom)
            ctx = cenario.montar(gom, equipe, joiners)
            vida.montar(gom, equipe, joiners, ctx, lambda msg: self.stdout.write(self.style.WARNING(f'  aviso: {msg}')))
        call_command('generate_thumbnails', verbosity=0)
        self.stdout.write(self.style.SUCCESS('Pronto.'))
        self.stdout.write(f'  Painel: fake.gom / {dados.SENHA}  ·  ajudante / {dados.SENHA}')
        self.stdout.write('  Troca de conta sem senha: http://127.0.0.1:8000/demo/')

    def _copiar_catalogo(self, origem):
        self.stdout.write(f'Copiando o catálogo de {origem}...')
        cur = connection.cursor()
        try:
            sqlite3.connect(f'file:{origem}?mode=ro', uri=True).close()
        except sqlite3.Error as exc:
            raise CommandError(f'Não consegui abrir {origem}: {exc}')
        cur.execute('ATTACH DATABASE %s AS origem', [origem])
        try:
            for tabela in TABELAS_CATALOGO:
                cur.execute(f'PRAGMA main.table_info({tabela})')
                colunas = ', '.join(f'"{c[1]}"' for c in cur.fetchall())
                cur.execute(f'INSERT INTO main.{tabela} ({colunas}) SELECT {colunas} FROM origem.{tabela}')
        finally:
            cur.execute('DETACH DATABASE origem')
        self.stdout.write(f'  {KpopGroup.objects.count()} grupos copiados.')
