"""
Vazamento de dados entre pessoas: um joiner nunca alcança o dado de outro trocando um número na URL, e a página
pública da CEG não mostra quem reservou ou votou (só a equipe do GOM e a própria pessoa).

Rota nova de joiner com id na URL? Acrescente em `ROTAS_COM_DONO`: o teste exige "não encontrado" para quem não é dono.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, Era, ItemSlot, ItemVitrine, PacoteNacional
from apps.conversas.models import Conversa, ReservaVitrine
from apps.goms.scoping import default_gom_id
from apps.goms.models import Gom, GomMembership
from apps.groups.models import KpopGroup
from apps.pagamentos.models import Cobranca
from apps.participants.models import Endereco, Participant, ParticipantNotification
from apps.repasses.models import Repasse


def conta(nome, numero, email):
    return Participant.objects.create(name=nome, whatsapp=numero, email=email, social_handle=f'@{nome.lower()}')


class Base(TestCase):
    def setUp(self):
        self.gom = Gom.objects.get(pk=default_gom_id())
        self.ana = conta('Ana', '5511911110001', 'ana@teste.local')
        self.bia = conta('Bia', '5511911110002', 'bia@teste.local')
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo Vaz'), name='Era Vaz')
        self.ceg = CEG.objects.create(era=era, title='CEG Vaz', status=CEG.Status.OPEN, gom=self.gom,
                                      opens_at=timezone.now() - timedelta(minutes=1), pix_key='pix@teste.local')
        item = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC Vaz', default_price=Decimal('30.00'))
        cset = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        self.slot = ItemSlot.objects.create(set=cset, item_definition=item, price=Decimal('30.00'),
                                            status=ItemSlot.Status.RESERVED, claimed_by=self.ana)

    def entrar(self, participant):
        session = self.client.session
        session['participant_id'] = participant.id
        session.save()


class RotasComDonoTests(Base):
    """A Bia tenta mexer no que é da Ana pelo id: sempre "não encontrado" e nada muda."""

    def objetos_da_ana(self):
        ana, gom = self.ana, self.gom
        item_vitrine = ItemVitrine.objects.create(titulo='Álbum', preco=Decimal('80.00'), gom=gom)
        return {
            'endereco': Endereco.objects.create(participant=ana, nome_destinatario='Ana', cep='01001000',
                                                logradouro='Rua A', numero='1', bairro='Centro', cidade='SP', uf='SP'),
            'aviso': ParticipantNotification.objects.create(participant=ana, title='Oi', message='Aviso da Ana'),
            'pacote': PacoteNacional.objects.create(participant=ana, status=PacoteNacional.Status.SOLICITADO),
            'cobranca': Cobranca.objects.create(gom=gom, participant=ana, chave_pix='pix@teste.local',
                                                valor_total=Decimal('30.00'), copia_e_cola='000201'),
            'conversa': Conversa.objects.create(gom=gom, participant=ana, assunto='Conversa da Ana'),
            'reserva': ReservaVitrine.objects.create(item=item_vitrine, participant=ana, preco=Decimal('80.00')),
            'repasse': Repasse.objects.create(gom=gom, slot=self.slot, de=ana,
                                              status=Repasse.Status.AGUARDANDO_ACEITE, para=self.ana),
        }

    def ROTAS_COM_DONO(self, o):
        """(método, url) de cada rota de joiner que recebe o id de um objeto que tem dono."""
        return [
            ('post', reverse('endereco_excluir', args=[o['endereco'].pk])),
            ('post', reverse('mark_notification_read', args=[o['aviso'].pk])),
            ('post', reverse('confirmar_entrega_pacote', args=[o['pacote'].pk])),
            ('post', reverse('cancelar_solicitacao_envio', args=[o['pacote'].pk])),
            ('get', reverse('pix_ver', args=[o['cobranca'].referencia])),
            ('post', reverse('pix_paguei', args=[o['cobranca'].referencia])),
            ('post', reverse('pix_cancelar', args=[o['cobranca'].referencia])),
            ('post', reverse('joiner_mensagem_enviar', args=[o['conversa'].pk])),
            ('get', reverse('joiner_mensagens_novas', args=[o['conversa'].pk])),
            ('post', reverse('joiner_reserva_cancelar', args=[o['reserva'].pk])),
            ('post', reverse('repasse_cancelar', args=[o['repasse'].pk])),
            ('post', reverse('repasse_responder', args=[o['repasse'].pk])),
        ]

    def test_outro_joiner_nao_alcanca_objetos_pelo_id(self):
        objetos = self.objetos_da_ana()
        antes = {nome: _foto(obj) for nome, obj in objetos.items()}
        self.entrar(self.bia)
        for metodo, url in self.ROTAS_COM_DONO(objetos):
            with self.subTest(url=url):
                resp = getattr(self.client, metodo)(url, {'texto': 'oi', 'aceitar': '1'})
                # 302 só serve se nada mudou (conferido abaixo) e nada do dono aparece na resposta.
                self.assertIn(resp.status_code, (302, 400, 403, 404), url)
                self.assertNotContains(resp, 'Ana', status_code=resp.status_code)
        for nome, obj in objetos.items():
            with self.subTest(objeto=nome):
                self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists(), f'{nome} foi apagado')
                self.assertEqual(_foto(type(obj).objects.get(pk=obj.pk)), antes[nome], f'{nome} mudou')


def _foto(obj):
    """Campos simples do objeto, para conferir que nada mudou."""
    return {f.attname: getattr(obj, f.attname) for f in obj._meta.concrete_fields
            if f.get_internal_type() not in ('DateTimeField',)}


class PaginaPublicaDaCegTests(Base):
    """Quem reservou ou votou só aparece para a equipe do GOM e para a própria pessoa."""

    def pagina(self):
        return self.client.get(reverse('ceg_detail', args=[self.ceg.slug])).content.decode()

    def test_visitante_nao_ve_quem_reservou(self):
        page = self.pagina()
        self.assertNotIn('@ana', page)
        self.assertNotIn('Ana', page)

    def test_outro_joiner_nao_ve_quem_reservou(self):
        self.entrar(self.bia)
        page = self.pagina()
        self.assertNotIn('@ana', page)
        self.assertNotIn('Reservado por você', page)

    def test_a_propria_pessoa_ve_a_reserva_dela(self):
        self.entrar(self.ana)
        self.assertIn('Reservado por você', self.pagina())

    def test_equipe_do_gom_ve_quem_reservou(self):
        staff = get_user_model().objects.create_user('equipe-vaz', password='x')
        GomMembership.objects.create(user=staff, gom=self.gom, role='OWNER')
        self.client.force_login(staff)
        self.assertIn('@ana', self.pagina())

    def test_conta_da_equipe_com_apelido_igual_nao_herda_dados_do_joiner(self):
        # Antes, a equipe logada "virava" o joiner de mesmo apelido e via nome e telefone dele no formulário.
        self.bia.username = 'juno'
        self.bia.save()
        staff = get_user_model().objects.create_user('juno', password='x')
        GomMembership.objects.create(user=staff, gom=Gom.objects.create(name='Outro GOM', slug='outro-vaz'),
                                     role='OWNER')
        self.client.force_login(staff)
        page = self.pagina()
        self.assertNotIn('11911110002', page)
        self.assertNotIn('Reservando com sua Conta: Bia', page)
