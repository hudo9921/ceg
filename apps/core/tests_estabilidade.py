"""Estabilidade: /health/ confere banco e cache, bot de WhatsApp desligado não envia nem loga dado pessoal,
contagem de e-mails do dia na página da plataforma."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings


class HealthTests(TestCase):
    def test_ok_com_banco_e_cache(self):
        res = self.client.get('/health/')
        self.assertEqual((res.status_code, res.content), (200, b'OK'))

    def test_cache_fora_do_ar_da_503(self):
        with mock.patch('django.core.cache.cache.get', side_effect=ConnectionError('redis caiu')):
            res = self.client.get('/health/')
        self.assertEqual((res.status_code, res.content), (503, b'Cache indisponivel'))


class WhatsAppDesligadoTests(TestCase):
    @override_settings(WHATSAPP_PROVIDER='off')
    def test_nao_envia_nem_loga_telefone(self):
        from apps.auth_otp.providers import DesligadoWhatsAppProvider, get_whatsapp_provider
        provider = get_whatsapp_provider()
        self.assertIsInstance(provider, DesligadoWhatsAppProvider)
        with self.assertLogs('apps.auth_otp.providers', level='INFO') as logs:
            self.assertFalse(provider.send_message('5511999998888', 'Seu set foi cancelado'))
        self.assertNotIn('5511999998888', '\n'.join(logs.output))
        self.assertNotIn('cancelado', '\n'.join(logs.output))


class EmailsHojeTests(TestCase):
    def test_contagem_na_pagina_da_plataforma(self):
        from apps.auth_otp.email_login import enviar_codigo
        enviar_codigo('a@teste.local')
        enviar_codigo('b@teste.local')
        admin = get_user_model().objects.create_superuser('plat-est', 'x@teste.local', 'x')
        self.client.force_login(admin)
        self.assertContains(self.client.get('/plataforma/goms/'), 'E-mails de código hoje: <b class="ui-mono">2</b>')
