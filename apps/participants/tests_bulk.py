from django.test import TestCase, Client
from django.contrib.auth.models import User
from apps.participants.models import Participant, clean_phone_number


class BulkParticipantTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_superuser(
            username='staff_test',
            password='password123',
            email='staff@test.com'
        )
        self.client = Client()

    def test_clean_phone_number_brazilian(self):
        """Testa números brasileiros com e sem DDI 55, incluindo DDDs variados."""
        # 11 dígitos com DDD (celular SP)
        self.assertEqual(clean_phone_number('11 91234-5678'), '5511912345678')
        self.assertEqual(clean_phone_number('11912345678'), '5511912345678')
        self.assertEqual(clean_phone_number('(11) 91234-5678'), '5511912345678')

        # 10 dígitos com DDD (telefone fixo)
        self.assertEqual(clean_phone_number('11 3456-7890'), '551134567890')

        # Celular do RS com DDD 55 (sem DDI inicialmente)
        self.assertEqual(clean_phone_number('55 99999-8888'), '5555999998888')

        # Com DDI explícito +55
        self.assertEqual(clean_phone_number('+55 11 91234-5678'), '5511912345678')
        self.assertEqual(clean_phone_number('5511912345678'), '5511912345678')

        # Com zero ou operadora antes do DDD
        self.assertEqual(clean_phone_number('011 91234-5678'), '5511912345678')
        self.assertEqual(clean_phone_number('011912345678'), '5511912345678')
        self.assertEqual(clean_phone_number('015 11 91234-5678'), '5511912345678')
        self.assertEqual(clean_phone_number('+55 (011) 91234-5678'), '5511912345678')


    def test_clean_phone_number_international(self):
        """Testa números internacionais de diversos países com prefixo '+' ou '00'."""
        # EUA / Canadá (+1)
        self.assertEqual(clean_phone_number('+1 202 555 0199'), '12025550199')
        self.assertEqual(clean_phone_number('+1 (202) 555-0199'), '12025550199')

        # Coreia do Sul (+82)
        self.assertEqual(clean_phone_number('+82 10 1234 5678'), '821012345678')

        # Portugal (+351)
        self.assertEqual(clean_phone_number('+351 912 345 678'), '351912345678')

        # Reino Unido (+44)
        self.assertEqual(clean_phone_number('+44 7911 123456'), '447911123456')

        # Japão (+81)
        self.assertEqual(clean_phone_number('+81 90 1234 5678'), '819012345678')

        # Prefixo internacional com '00'
        self.assertEqual(clean_phone_number('001 202 555 0199'), '12025550199')
        self.assertEqual(clean_phone_number('0082 10 1234 5678'), '821012345678')

        # Com DDI padrão diferente de 55
        self.assertEqual(clean_phone_number('1012345678', default_country='82'), '821012345678')

    def test_participant_model_formatting_and_handles(self):
        """Testa a normalização automática de @ Twitter e formatação amigável de exibição."""
        # Twitter sem @ deve ganhar @
        p1 = Participant.objects.create(
            name='Maria Silva',
            whatsapp='11 98888-7777',
            social_handle='mariasilva'
        )
        self.assertEqual(p1.social_handle, '@mariasilva')
        self.assertEqual(p1.whatsapp, '5511988887777')
        self.assertEqual(p1.formatted_phone, '+55 (11) 98888-7777')

        # Twitter já com @ deve ser mantido
        p2 = Participant.objects.create(
            name='John Walker',
            whatsapp='+1 202 555 0199',
            social_handle='@jwalker'
        )
        self.assertEqual(p2.social_handle, '@jwalker')
        self.assertEqual(p2.whatsapp, '12025550199')
        self.assertEqual(p2.formatted_phone, '+1 (202) 555-0199')

        # Participante coreano
        p3 = Participant.objects.create(
            name='Kim Minji',
            whatsapp='+82 10 1234 5678',
            social_handle='minji_kpop'
        )
        self.assertEqual(p3.social_handle, '@minji_kpop')
        self.assertEqual(p3.whatsapp, '821012345678')
        self.assertEqual(p3.formatted_phone, '+82 10 1234-5678')



