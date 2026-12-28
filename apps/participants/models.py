from django.db import models
from django.db.models.functions import Lower

from apps.goms.scoping import ParticipantQuerySet, scoped_manager
from django.utils import timezone
import re


# Conjunto oficial de DDDs válidos no Brasil (Anatel)
BRAZIL_DDDS = {
    11, 12, 13, 14, 15, 16, 17, 18, 19,
    21, 22, 24, 27, 28,
    31, 32, 33, 34, 35, 37, 38,
    41, 42, 43, 44, 45, 46, 47, 48, 49,
    51, 53, 54, 55,
    61, 62, 63, 64, 65, 66, 67, 68, 69,
    71, 73, 74, 75, 77, 79,
    81, 82, 83, 84, 85, 86, 87, 88, 89,
    91, 92, 93, 94, 95, 96, 97, 98, 99
}


def clean_phone_number(phone: str, default_country: str = '55') -> str:
    """
    Remove caracteres não numéricos e formata o telefone para um padrão canônico único (apenas dígitos internacionais E.164 sem o '+').
    Função idempotente: clean_phone_number(clean_phone_number(x)) == clean_phone_number(x).
    
    Padronização para qualquer formato de entrada:
      - 'DDD 91234-5678', 'DDD912345678', 'DDD91234-5678', '(DDD) 91234-5678' -> '55DDD912345678'
      - '+55 DDD 91234-5678', '+55DDD912345678', '55 DDD 91234-5678' -> '55DDD912345678'
      - '0DDD 91234-5678' (zero comum de discagem) -> '55DDD912345678'
      - '0XX DDD 91234-5678' (código de operadora 015, 021, 031, 041, etc.) -> '55DDD912345678'
      - '+55 (0DDD) 91234-5678' -> '55DDD912345678'
      - Números internacionais com '+' ou '00' (ex: '+1 202 555-0199', '+82 10 1234 5678') -> '12025550199', '821012345678'
    """
    if not phone:
        return ""

    phone_str = str(phone).strip()
    is_explicit_intl = phone_str.startswith('+') or phone_str.startswith('00')
    if phone_str.startswith('00'):
        phone_str = phone_str[2:]

    digits = re.sub(r'\D', '', phone_str)
    if not digits:
        return ""

    # Se começa com 55 e tem zero logo após (ex: +55 011 91234-5678 -> 55011912345678)
    if digits.startswith('550') and len(digits) in (13, 14):
        candidate_ddd = int(digits[3:5]) if digits[3:5].isdigit() else 0
        if candidate_ddd in BRAZIL_DDDS:
            digits = '55' + digits[3:]

    if is_explicit_intl:
        # Usuário informou DDI explicitamente com '+' ou '00'
        return digits

    # Remove zero à esquerda no padrão de discagem nacional (ex: 011 91234-5678 -> 011...)
    if digits.startswith('0'):
        # Caso 1: 0 + DDD (2 dígitos) + 8 ou 9 dígitos (total 11 ou 12 dígitos)
        if len(digits) in (11, 12):
            candidate_ddd = int(digits[1:3]) if digits[1:3].isdigit() else 0
            if candidate_ddd in BRAZIL_DDDS:
                digits = digits[1:]
        # Caso 2: 0 + Operadora (2 dígitos) + DDD (2 dígitos) + 8 ou 9 dígitos (total 13 ou 14 dígitos)
        elif len(digits) in (13, 14):
            candidate_ddd = int(digits[3:5]) if digits[3:5].isdigit() else 0
            if candidate_ddd in BRAZIL_DDDS:
                digits = digits[3:]

    # Se já possui DDI 55 (12 dígitos fixo ou 13 dígitos celular BR): já está normalizado!
    if digits.startswith('55') and len(digits) in (12, 13):
        return digits

    # Se default_country for '55':
    if str(default_country) == '55':
        # Telefone fixo brasileiro com DDD: 10 dígitos (ex: 11 3456-7890)
        if len(digits) == 10:
            ddd = int(digits[:2]) if digits[:2].isdigit() else 0
            if ddd in BRAZIL_DDDS:
                return '55' + digits

        # 11 dígitos: pode ser Celular BR (DDD + 9XXXX-XXXX) ou EUA/Canadá (1 + 10 dígitos)
        elif len(digits) == 11:
            # Verifica se é formato EUA/Canadá (DDI 1 seguido de área 200-999)
            if digits.startswith('1') and digits[1] in '23456789' and digits[2] != '9':
                return digits
            # Se DDD válido do Brasil e o terceiro dígito for 9 (celular BR)
            ddd = int(digits[:2]) if digits[:2].isdigit() else 0
            if ddd in BRAZIL_DDDS and digits[2] == '9':
                return '55' + digits
            elif ddd in BRAZIL_DDDS:
                return '55' + digits

    elif default_country:
        clean_default = re.sub(r'\D', '', str(default_country))
        if clean_default and not digits.startswith(clean_default):
            digits = clean_default + digits

    return digits


class Participant(models.Model):
    # Multi-GOM: o joiner é compartilhado; o GOM o enxerga se o conhece (cadastro) ou tem vínculo
    # por claim/item/voto/pacote (apps.goms.scoping.participant_gom_filter).
    known_by_goms = models.ManyToManyField('goms.Gom', blank=True, related_name='known_participants',
                                           verbose_name='GOMs que conhecem este joiner')
    objects = ParticipantQuerySet.as_manager()
    last_login_at = models.DateTimeField('Último login por WhatsApp', null=True, blank=True)

    name = models.CharField('Nome Completo do Participante', max_length=150)
    username = models.CharField(
        'Nome de Usuário / Apelido',
        max_length=60,
        blank=True,
        help_text='Como você prefere ser chamado(a) no sistema (ex: Bia, Hudo, JihyoStan)'
    )
    # Nick#tag (apps/participants/nick.py): código que a pessoa passa para receber repasse (ex.: bia#4821).
    nick = models.CharField('Nick', max_length=20, blank=True, db_index=True)
    tag = models.CharField('Tag', max_length=4, blank=True)
    # Login por e-mail (apps/auth_otp/email_login.py): o e-mail confirmado por código é a identidade da conta.
    # Contas antigas (só WhatsApp) ficam sem e-mail e não entram mais; seguem no arquivo do GOM.
    email = models.EmailField('E-mail', max_length=254, unique=True, null=True, blank=True)
    # Telefone é contato informado pelo próprio joiner (não confirmado) e pode repetir entre contas.
    # A equipe encontra o joiner pelo número completo (apps/cegs/itens_individuais_views.ParticipantLookupAPIView).
    whatsapp = models.CharField(
        'WhatsApp',
        max_length=30,
        blank=True,
        db_index=True,
        help_text='Apenas números com DDD e DDI (ex: 5511999998888 ou 12025550199)'
    )
    social_handle = models.CharField(
        '@ Rede Social (Twitter / Instagram)',
        max_length=100,
        blank=True,
        help_text='Identificador público na comunidade de K-pop (ex: @jihyolover)'
    )
    # Minha coleção (apps/participants/colecao.py): link público só quando o joiner liga; vazio = desligado.
    colecao_token = models.CharField('Link da coleção', max_length=32, blank=True, db_index=True)
    # Como a coleção aparece (para o dono e no link): um fichário por grupo ou um fichário só com todos.
    COLECAO_MODOS = [('grupos', 'Um fichário por grupo'), ('unico', 'Um fichário só')]
    colecao_modo = models.CharField('Fichário da coleção', max_length=10, choices=COLECAO_MODOS, default='grupos')
    notes = models.TextField('Notas Internas do Organizador', blank=True)
    created_at = models.DateTimeField('Cadastrado em', auto_now_add=True)
    # Idade e aceite dos Termos/Política (apps/core/legal.py). Só o ANO de nascimento: o mínimo para checar a idade.
    ano_nascimento = models.PositiveSmallIntegerField('Ano de nascimento', null=True, blank=True)
    autorizacao_responsavel = models.BooleanField('Declarou autorização do responsável (13 a 17 anos)', default=False)
    termos_versao = models.CharField('Versão dos Termos e da Política aceita', max_length=20, blank=True)
    termos_aceitos_em = models.DateTimeField('Aceitou os Termos em', null=True, blank=True)

    class Meta:
        verbose_name = 'Participante'
        verbose_name_plural = 'Participantes'
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(Lower('nick'), 'tag', condition=~models.Q(nick=''), name='participant_nick_tag_unico'),
        ]

    def __str__(self):
        user = f" [{self.username}]" if self.username else ""
        handle = f" ({self.social_handle})" if self.social_handle else ""
        return f"{self.name}{user}{handle} - {self.whatsapp}"

    @property
    def display_name(self) -> str:
        return self.username or self.name or f"Participante #{self.id}"

    def save(self, *args, **kwargs):
        if self.whatsapp:
            self.whatsapp = clean_phone_number(self.whatsapp)
        self.email = (self.email or '').strip().lower() or None  # vazio vira NULL (o e-mail é único)
        if self.social_handle:
            handle = self.social_handle.strip()
            if handle and not handle.startswith('@'):
                self.social_handle = f"@{handle}"
            else:
                self.social_handle = handle
        if self.name:
            self.name = self.name.strip()
        if self.username:
            self.username = self.username.strip()
        super().save(*args, **kwargs)

    @property
    def display_name(self) -> str:
        """Retorna o nome de usuário/apelido escolhido ou o nome completo."""
        if self.username:
            return self.username
        if self.name:
            return self.name
        return f"Participante {self.whatsapp[-4:]}"

    @property
    def formatted_phone(self):
        """Retorna formato amigável para exibição."""
        w = self.whatsapp
        if not w:
            return ""
        # Brasil celular: +55 (XX) XXXXX-XXXX
        if w.startswith('55') and len(w) == 13:
            return f"+55 ({w[2:4]}) {w[4:9]}-{w[9:]}"
        # Brasil fixo: +55 (XX) XXXX-XXXX
        if w.startswith('55') and len(w) == 12:
            return f"+55 ({w[2:4]}) {w[4:8]}-{w[8:]}"
        # EUA / Canadá: +1 (XXX) XXX-XXXX
        if w.startswith('1') and len(w) == 11:
            return f"+1 ({w[1:4]}) {w[4:7]}-{w[7:]}"
        # Coreia do Sul: +82 XX XXXX-XXXX ou +82 XXX XXXX-XXXX
        if w.startswith('82') and len(w) in (11, 12):
            return f"+82 {w[2:4]} {w[4:8]}-{w[8:]}"
        return f"+{w}"

    @property
    def unread_notifications_count(self) -> int:
        """Retorna a contagem de notificações não lidas deste participante."""
        return self.notifications.filter(is_read=False).count()

    def get_financial_summary(self) -> dict:
        """
        Retorna o resumo financeiro detalhado deste participante:
        - deve_itens: R$ pendente de itens/produtos
        - deve_frete: R$ pendente de frete internacional
        - deve_taxa: R$ pendente de taxa aduaneira
        - deve_frete_nacional: R$ pendente de frete nacional de pacotes
        - total_devido: soma das pendências (itens + frete + taxa + nacional)
        - pago_itens: R$ já pago em itens
        - pago_frete: R$ já pago em frete inter
        - pago_taxa: R$ já pago em taxa aduaneira
        - pago_frete_nacional: R$ já pago em frete nacional
        - total_pago_historico: soma de tudo que já quitou historicamente
        - total_itens_count: contagem de itens sob custódia/reserva
        - unpaid_itens_count: contagem de itens com pendência financeira
        """
        from decimal import Decimal

        deve_itens = Decimal('0.00')
        deve_frete = Decimal('0.00')
        deve_taxa = Decimal('0.00')
        deve_frete_nacional = Decimal('0.00')

        pago_itens = Decimal('0.00')
        pago_frete = Decimal('0.00')
        pago_taxa = Decimal('0.00')
        pago_frete_nacional = Decimal('0.00')

        total_itens_count = 0
        unpaid_itens_count = 0

        # 1. Slots de CEGs
        slots = [s for s in self.reserved_slots.all() if getattr(s, 'status', None) != 'CANCELLED']
        for slot in slots:
            total_itens_count += 1
            has_debt = False

            # Item / Preço
            price = slot.price or Decimal('0.00')
            is_item_paid = slot.is_item_paid or (slot.status == 'PAID')
            if is_item_paid:
                pago_itens += price
            else:
                deve_itens += price
                has_debt = True

            # Frete Inter
            frete = slot.frete_inter or Decimal('0.00')
            if frete > Decimal('0.00'):
                if slot.is_frete_inter_paid:
                    pago_frete += frete
                else:
                    deve_frete += frete
                    has_debt = True

            # Taxa Aduaneira
            taxa = slot.taxa_aduaneira or Decimal('0.00')
            if taxa > Decimal('0.00'):
                if slot.is_taxa_aduaneira_paid:
                    pago_taxa += taxa
                else:
                    deve_taxa += taxa
                    has_debt = True

            if has_debt:
                unpaid_itens_count += 1

        # 2. Itens Individuais Mercari / JP
        itens_ind = self.itens_individuais.all()
        for item in itens_ind:
            total_itens_count += 1
            has_debt = False

            preco = item.preco_produto or Decimal('0.00')
            if item.produto_pago:
                pago_itens += preco
            else:
                deve_itens += preco
                has_debt = True

            frete = item.frete_inter or Decimal('0.00')
            if frete > Decimal('0.00'):
                if item.frete_inter_pago:
                    pago_frete += frete
                else:
                    deve_frete += frete
                    has_debt = True

            taxa = item.taxa_aduaneira or Decimal('0.00')
            if taxa > Decimal('0.00'):
                if item.taxa_aduaneira_paga:
                    pago_taxa += taxa
                else:
                    deve_taxa += taxa
                    has_debt = True

            if has_debt:
                unpaid_itens_count += 1

        # 3. Pacotes Nacionais (Frete Nacional)
        pacotes = self.pacotes_nacionais.all()
        for pac in pacotes:
            fn = pac.valor_frete_nacional or Decimal('0.00')
            if fn > Decimal('0.00'):
                if pac.is_frete_pago:
                    pago_frete_nacional += fn
                else:
                    deve_frete_nacional += fn

        total_devido = deve_itens + deve_frete + deve_taxa + deve_frete_nacional
        total_pago_historico = pago_itens + pago_frete + pago_taxa + pago_frete_nacional

        return {
            'deve_itens': deve_itens,
            'deve_frete': deve_frete,
            'deve_taxa': deve_taxa,
            'deve_frete_nacional': deve_frete_nacional,
            'total_devido': total_devido,
            'pago_itens': pago_itens,
            'pago_frete': pago_frete,
            'pago_taxa': pago_taxa,
            'pago_frete_nacional': pago_frete_nacional,
            'total_pago_historico': total_pago_historico,
            'total_itens_count': total_itens_count,
            'unpaid_itens_count': unpaid_itens_count,
        }



class Claim(models.Model):
    objects = scoped_manager('slot__set__ceg__gom')  # Multi-GOM: dono via slot

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Aguardando Pagamento'
        PAID = 'PAID', 'Pago / Confirmado'
        CANCELLED = 'CANCELLED', 'Cancelado'

    slot = models.OneToOneField(
        'cegs.ItemSlot',
        on_delete=models.CASCADE,
        related_name='claim',
        verbose_name='Slot Reservado'
    )
    participant = models.ForeignKey(
        Participant,
        on_delete=models.CASCADE,
        related_name='claims',
        verbose_name='Participante'
    )
    status = models.CharField(
        'Status do Pagamento',
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )
    total_price = models.DecimalField(
        'Valor da Reserva (R$)',
        max_digits=10,
        decimal_places=2,
        default=0.00
    )
    payment_proof_url = models.URLField('Link do Comprovante (Pix/Drive)', max_length=500, blank=True)
    participant_notes = models.TextField('Observações do Participante', blank=True)
    organizer_notes = models.TextField('Notas do Organizador', blank=True)
    claimed_at = models.DateTimeField('Reservado em', auto_now_add=True, db_index=True)
    paid_at = models.DateTimeField('Data de Confirmação do Pagamento', null=True, blank=True)

    class Meta:
        verbose_name = 'Reserva (Claim)'
        verbose_name_plural = 'Reservas (Claims)'
        ordering = ['-claimed_at']

    def __str__(self):
        return f"Claim #{self.id} - {self.slot} por {self.participant.name} [{self.get_status_display()}]"

    def mark_as_paid(self):
        self.status = self.Status.PAID
        self.paid_at = timezone.now()
        self.save(update_fields=['status', 'paid_at'])
        # Sincroniza o slot
        if self.slot:
            self.slot.status = 'PAID'
            self.slot.save(update_fields=['status'])

    @property
    def lifecycle(self) -> dict:
        """
        Retorna o estágio consolidado do ciclo de vida deste item:
        - stage: int (1 a 5)
        - code: str identificador
        - label: str rótulo legível
        - icon: str emoji
        - badge_class: str classes Tailwind
        - detail: str explicação contextual
        """
        slot = getattr(self, 'slot', None)
        if not slot:
            return {
                'stage': 1, 'code': 'UNKNOWN', 'label': 'Desconhecido',
                'icon': '❓', 'badge_class': 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300', 'detail': ''
            }

        # 1. Envio nacional / pacote
        if slot.pacote_nacional:
            pac = slot.pacote_nacional
            if pac.status == 'ENTREGUE':
                return {
                    'stage': 5, 'code': 'DELIVERED', 'label': 'Entregue',
                    'icon': '🎉', 'badge_class': 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border dark:border-emerald-500/40',
                    'detail': f'Recebido via {pac.identificador}'
                }
            elif pac.status == 'ENVIADO':
                return {
                    'stage': 5, 'code': 'SHIPPED', 'label': 'Enviado',
                    'icon': '🚚', 'badge_class': 'bg-blue-100 text-blue-800 dark:bg-blue-500/20 dark:text-blue-300 dark:border dark:border-blue-500/40',
                    'detail': f'Rastreio: {pac.codigo_rastreio}' if pac.codigo_rastreio else f'Pacote {pac.identificador}'
                }
            else:
                return {
                    'stage': 5, 'code': 'PACKAGING', 'label': 'Embalando',
                    'icon': '📦', 'badge_class': 'bg-indigo-100 text-indigo-800 dark:bg-indigo-500/20 dark:text-indigo-300 dark:border dark:border-indigo-500/40',
                    'detail': f'Em preparação ({pac.identificador})'
                }

        # 2. Elegível para caixinha (já conferido no Brasil e 100% quitado)
        pode_empacotar, _ = slot.check_packaging_eligibility()
        if pode_empacotar:
            return {
                'stage': 4, 'code': 'READY_CAIXINHA', 'label': 'Na Caixinha',
                'icon': '📦', 'badge_class': 'bg-pink-100 text-pink-800 dark:bg-pink-500/20 dark:text-pink-300 dark:border dark:border-pink-500/40',
                'detail': 'Pronto para solicitar envio nacional'
            }

        # 3. Item pendente de pagamento
        is_paid = self.status == self.Status.PAID or slot.is_item_paid or slot.status == 'PAID'
        if not is_paid:
            return {
                'stage': 1, 'code': 'PENDING_PAYMENT', 'label': 'Aguardando Pagamento',
                'icon': '⏳', 'badge_class': 'bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300 dark:border dark:border-amber-500/40',
                'detail': f'R$ {self.total_price:.2f} pendente'
            }

        # 4. Item pago, verificar logística internacional (Caixa)
        ceg = slot.set.ceg
        caixa = ceg.caixa
        if caixa:
            if caixa.status in ['ENVIADA', 'EM_TRANSITO']:
                return {
                    'stage': 2, 'code': 'IN_TRANSIT', 'label': 'Em Trânsito Inter',
                    'icon': '✈️', 'badge_class': 'bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-300 dark:border dark:border-sky-500/40',
                    'detail': f'Na remessa {caixa.nome}'
                }
            elif caixa.status in ['NO_BRASIL', 'TRIBUTADA', 'LIBERADA']:
                unpaid_frete = slot.frete_inter and not slot.is_frete_inter_paid
                unpaid_taxa = slot.taxa_aduaneira and not slot.is_taxa_aduaneira_paid
                if unpaid_frete or unpaid_taxa:
                    return {
                        'stage': 3, 'code': 'CUSTOMS_PENDING', 'label': 'Taxas Pendentes',
                        'icon': '⚠️', 'badge_class': 'bg-purple-100 text-purple-800 dark:bg-purple-500/20 dark:text-purple-300 dark:border dark:border-purple-500/40',
                        'detail': 'Pagar frete/taxa para liberar'
                    }
                return {
                    'stage': 3, 'code': 'CUSTOMS_CLEARING', 'label': 'No Brasil (Conferência)',
                    'icon': '🇧🇷', 'badge_class': 'bg-teal-100 text-teal-800 dark:bg-teal-500/20 dark:text-teal-300 dark:border dark:border-teal-500/40',
                    'detail': 'Chegou ao Brasil, em conferência'
                }
            elif caixa.status in ['ENTREGUE', 'FINALIZADA']:
                unpaid_frete = slot.frete_inter and not slot.is_frete_inter_paid
                unpaid_taxa = slot.taxa_aduaneira and not slot.is_taxa_aduaneira_paid
                if unpaid_frete or unpaid_taxa:
                    return {
                        'stage': 3, 'code': 'CUSTOMS_PENDING', 'label': 'Taxas Pendentes',
                        'icon': '⚠️', 'badge_class': 'bg-purple-100 text-purple-800 dark:bg-purple-500/20 dark:text-purple-300 dark:border dark:border-purple-500/40',
                        'detail': 'Pagar frete/taxa para liberar envio'
                    }
                return {
                    'stage': 4, 'code': 'READY_CAIXINHA', 'label': 'Na Caixinha',
                    'icon': '📦', 'badge_class': 'bg-pink-100 text-pink-800 dark:bg-pink-500/20 dark:text-pink-300 dark:border dark:border-pink-500/40',
                    'detail': 'Pronto para solicitar envio nacional'
                }

        # 5. Quitado, aguardando formação de remessa
        return {
            'stage': 1, 'code': 'ITEM_PAID', 'label': 'Item Quitado',
            'icon': '✔', 'badge_class': 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border dark:border-emerald-500/40',
            'detail': 'Aguardando fechamento da remessa'
        }

    def cancel(self):
        self.status = self.Status.CANCELLED
        self.save(update_fields=['status'])
        # Libera o slot
        if self.slot:
            self.slot.status = 'AVAILABLE'
            self.slot.claimed_by = None
            self.slot.claimed_at = None
            self.slot.save(update_fields=['status', 'claimed_by', 'claimed_at'])


class ParticipantNotification(models.Model):
    class NotificationType(models.TextChoices):
        SET_CANCELLED = 'SET_CANCELLED', 'Set Cancelado'
        CLAIM_UPDATE = 'CLAIM_UPDATE', 'Atualização de Reserva'
        GENERAL = 'GENERAL', 'Aviso Geral'
        ENVIO_NACIONAL = 'ENVIO_NACIONAL', 'Envio Nacional Despachado'

    participant = models.ForeignKey(
        Participant,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='Participante'
    )
    title = models.CharField('Título', max_length=200)
    message = models.TextField('Mensagem / Detalhes')
    notification_type = models.CharField(
        'Tipo de Notificação',
        max_length=40,
        choices=NotificationType.choices,
        default=NotificationType.SET_CANCELLED,
        db_index=True
    )
    # GOM do aviso (vazio = da plataforma). Aviso de GOM arquivado não vai por push nem aparece no /me/ (apps/goms/arquivo.py).
    gom = models.ForeignKey('goms.Gom', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
                            verbose_name='GOM')
    is_read = models.BooleanField('Lida', default=False, db_index=True)
    created_at = models.DateTimeField('Criado em', auto_now_add=True, db_index=True)
    read_at = models.DateTimeField('Lida em', null=True, blank=True)
    # Grupo do aviso para as preferências de push (apps/avisos/preferencias.py). Vazio = segue o tipo.
    categoria = models.CharField('Categoria', max_length=20, blank=True, default='')
    # Para onde o toque leva (ex.: a CEG que vai abrir). Vazio = segue o tipo/categoria (apps/avisos/signals.py).
    url = models.CharField('Link', max_length=300, blank=True, default='')

    class Meta:
        verbose_name = 'Notificação de Participante'
        verbose_name_plural = 'Notificações de Participantes'
        ordering = ['-created_at']

    def __str__(self):
        return f"Notificação para {self.participant.display_name}: {self.title}"

    def mark_as_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])



UF_CHOICES = [(uf, uf) for uf in (
    'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI',
    'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO')]


class Endereco(models.Model):
    """
    Endereço de entrega do joiner (S2, docs/SITE_ONLY_PLAN.md): substitui o Google Forms de cada GOM.
    Tudo criptografado em repouso (regra 6 do AGENTS.md); o pacote guarda uma cópia ao pedir o envio.
    """
    from apps.core.fields import EncryptedTextField

    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name='enderecos')
    apelido = models.CharField('Apelido', max_length=40, blank=True, help_text='Ex.: Casa, Trabalho.')
    nome_destinatario = EncryptedTextField('Quem recebe')
    cep = EncryptedTextField('CEP')
    logradouro = EncryptedTextField('Rua / avenida')
    numero = EncryptedTextField('Número')
    complemento = EncryptedTextField('Complemento', blank=True)
    bairro = EncryptedTextField('Bairro')
    cidade = EncryptedTextField('Cidade')
    uf = models.CharField('UF', max_length=2, choices=UF_CHOICES)
    padrao = models.BooleanField('Endereço principal', default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Endereço'
        verbose_name_plural = 'Endereços'
        ordering = ['-padrao', 'created_at']

    def __str__(self):
        return self.apelido or f'Endereço #{self.pk}'

    @property
    def cep_formatado(self):
        digits = re.sub(r'\D', '', self.cep or '')
        return f'{digits[:5]}-{digits[5:]}' if len(digits) == 8 else self.cep

    @property
    def linha_curta(self):
        return f'{self.logradouro}, {self.numero} · {self.cidade}/{self.uf}'

    def texto_completo(self):
        """Como vai para o pacote (o GOM copia para a etiqueta)."""
        comp = f' — {self.complemento}' if self.complemento else ''
        return (f'{self.nome_destinatario}\n{self.logradouro}, {self.numero}{comp}\n'
                f'{self.bairro} — {self.cidade}/{self.uf}\nCEP {self.cep_formatado}')


class Seguindo(models.Model):
    """
    Grupo ou integrante que o joiner segue (docs/BUSINESS_RULES.md, "Seguir"). `member` vazio = o grupo inteiro.
    Personaliza a home e a loja dos GOMs: quem ele segue aparece primeiro (apps/participants/seguindo.py).
    Sem notificação de CEG nova (seria spam).
    """
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name='seguindo')
    group = models.ForeignKey('groups.KpopGroup', on_delete=models.CASCADE, related_name='seguidores')
    member = models.ForeignKey('groups.GroupMember', on_delete=models.CASCADE, null=True, blank=True, related_name='seguidores')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Seguindo'
        verbose_name_plural = 'Seguindo'
        constraints = [
            models.UniqueConstraint(fields=['participant', 'group'], condition=models.Q(member__isnull=True),
                                    name='seguindo_grupo_unico'),
            models.UniqueConstraint(fields=['participant', 'member'], condition=models.Q(member__isnull=False),
                                    name='seguindo_membro_unico'),
        ]

    def __str__(self):
        return f'{self.participant} segue {self.member or self.group}'
