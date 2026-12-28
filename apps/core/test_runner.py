"""
Runner de testes do projeto.

Usa storage de estáticos sem manifest e desliga o 2FA obrigatório de staff por padrão para que os testes de funcionalidade
possam usar `force_login(staff)` diretamente. O 2FA é testado explicitamente com
`@override_settings(STAFF_2FA_REQUIRED=True)` em `apps/core/tests_two_factor.py`
e na matriz de permissões (`apps/core/tests.py`).
"""
from django.conf import settings
from django.test.runner import DiscoverRunner
from django.test.utils import override_settings


class ProjectTestRunner(DiscoverRunner):
    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        # Storage sem manifest: os testes não dependem de um `collectstatic` prévio.
        storages = {**settings.STORAGES, 'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
        self._two_factor_override = override_settings(STAFF_2FA_REQUIRED=False, STORAGES=storages)
        self._two_factor_override.enable()
        # Testes antigos criam usuários `is_staff` sem GOM: viram admins do ValCegs, como a
        # migração goms.0002 faz em produção. Testes de isolamento usam membros explícitos.
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save
        post_save.connect(_legacy_staff_joins_valcegs, sender=get_user_model(),
                          dispatch_uid='tests-legacy-staff-valcegs')
        # Fixtures criam joiners soltos; como dados legados, eles são conhecidos pelo ValCegs.
        from apps.participants.models import Participant
        post_save.connect(_legacy_joiner_known_by_valcegs, sender=Participant,
                          dispatch_uid='tests-legacy-joiner-valcegs')
        # Testes antigos logam como superusuário e operam o ValCegs. A plataforma agora precisa
        # escolher o GOM ("Abrir painel"); aqui o login de superusuário já abre o painel do ValCegs.
        # Os testes da escolha (apps/goms/tests_platform_entry.py) saem do painel explicitamente.
        from django.test import Client
        self._original_client_login = Client._login
        original = self._original_client_login

        def _login(client, user, backend=None):
            original(client, user, backend)
            if getattr(user, 'is_superuser', False):
                from apps.goms.access import ACTIVE_GOM_SESSION_KEY
                from apps.goms.scoping import default_gom_id
                session = client.session
                session[ACTIVE_GOM_SESSION_KEY] = default_gom_id()
                session.save()
        Client._login = _login

    def teardown_test_environment(self, **kwargs):
        self._two_factor_override.disable()
        from django.test import Client
        Client._login = self._original_client_login
        super().teardown_test_environment(**kwargs)


def _legacy_staff_joins_valcegs(sender, instance, created, **kwargs):
    # Toda conta da equipe precisa de e-mail e do aceite dos Termos (apps/goms/equipe_legal.py). Fixtures já nascem
    # com os dois; os testes do aceite (apps/goms/tests_equipe_legal.py) apagam.
    if created:
        from apps.core.legal import VERSAO
        from apps.goms.models import AceiteTermosEquipe
        if not instance.email:
            instance.email = f'equipe{instance.pk}@teste.local'
            type(instance).objects.filter(pk=instance.pk).update(email=instance.email)
        AceiteTermosEquipe.objects.get_or_create(user=instance, defaults={'versao': VERSAO, 'aceito_em': instance.date_joined})
    if not (instance.is_staff and not instance.is_superuser):
        return
    from apps.goms.models import Gom, GomMembership
    from apps.goms.scoping import default_gom_id
    GomMembership.objects.get_or_create(user=instance, gom=Gom.objects.get(pk=default_gom_id()),
                                        defaults={'role': GomMembership.Role.ADMIN})


def _legacy_joiner_known_by_valcegs(sender, instance, created, **kwargs):
    if created:
        from apps.goms.scoping import default_gom_id
        instance.known_by_goms.add(default_gom_id())
        # Toda conta agora entra pelo e-mail (apps/auth_otp/email_login.py). Fixtures criam o joiner só com
        # telefone: ganham um e-mail de teste. Testes de conta antiga (sem e-mail) apagam o e-mail com update().
        if not instance.email:
            instance.email = f'joiner{instance.pk}@teste.local'
            type(instance).objects.filter(pk=instance.pk).update(email=instance.email)
        # Toda conta precisa de nick#tag para usar o site (apps/participants/nick.py). Fixtures ganham um de teste;
        # os testes do cadastro do nick apagam com update().
        if not instance.nick:
            instance.nick, instance.tag = f'joiner{instance.pk}', '1000'
            type(instance).objects.filter(pk=instance.pk).update(nick=instance.nick, tag=instance.tag)
        # Idade e aceite dos Termos (apps/core/legal.py): fixtures nascem adultas e com a versão atual aceita;
        # os testes do cadastro (apps/participants/tests_legal.py) apagam com update().
        if not instance.ano_nascimento or not instance.termos_versao:
            from apps.core.legal import VERSAO
            instance.ano_nascimento = instance.ano_nascimento or 1995
            instance.termos_versao = instance.termos_versao or VERSAO
            type(instance).objects.filter(pk=instance.pk).update(ano_nascimento=instance.ano_nascimento,
                                                                 termos_versao=instance.termos_versao)
