"""
Entrada do joiner por código no e-mail (substitui o código no WhatsApp; docs/SITE_ONLY_PLAN.md §4).

- O e-mail é a identidade: quem confirma o código entra na conta daquele e-mail, ou cria uma conta nova.
- Telefone não serve para entrar (não é confirmado e pode repetir). Contas antigas, só com WhatsApp, não têm
  e-mail e ficam paradas no arquivo do GOM.
- Limites iguais aos do código de WhatsApp: 3 códigos em 15 min e 10 por dia por e-mail, 20 por hora por IP,
  5 tentativas por código e 10 erros por dia por e-mail. Só o hash do código fica no banco.
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import IntegrityError
from django.db.models import Sum
from django.utils import timezone

from .models import EmailOTP

logger = logging.getLogger(__name__)

VALIDO_MINUTOS = 10
LIMITES_POR_EMAIL = ((timedelta(minutes=15), 3), (timedelta(hours=24), 10))
LIMITE_POR_IP = (timedelta(hours=1), 20)
MAX_TENTATIVAS_CODIGO = 5
MAX_ERROS_DIA = 10

MSG_LIMITE = 'Muitos códigos pedidos para este e-mail. Espere alguns minutos e tente de novo.'
MSG_BLOQUEADO = 'Muitas tentativas erradas para este e-mail. Tente de novo em algumas horas.'


def normalizar_email(texto):
    """E-mail em minúsculas e sem espaços, ou '' se for inválido."""
    email = (texto or '').strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return ''
    return email


def _hash(codigo):
    return hashlib.sha256(f'{settings.SECRET_KEY}:{codigo}'.encode()).hexdigest()


def _bloqueado(email):
    desde = timezone.now() - timedelta(hours=24)
    erros = EmailOTP.objects.filter(email=email, created_at__gte=desde).aggregate(t=Sum('attempts'))['t'] or 0
    return erros >= MAX_ERROS_DIA


def _no_limite(email, ip):
    agora = timezone.now()
    for janela, limite in LIMITES_POR_EMAIL:
        if EmailOTP.objects.filter(email=email, created_at__gte=agora - janela).count() >= limite:
            return True
    if ip:
        janela, limite = LIMITE_POR_IP
        if EmailOTP.objects.filter(ip_address=ip, created_at__gte=agora - janela).count() >= limite:
            return True
    return False


def enviar_codigo(texto_email, ip=None):
    """Gera e manda o código. Devolve (ok, mensagem, código). O código só volta para testes e para a tela
    em desenvolvimento (apps.participants.session_auth.can_expose_dev_otp); nunca para o navegador em produção."""
    email = normalizar_email(texto_email)
    if not email:
        return False, 'Digite um e-mail válido.', None
    if _bloqueado(email):
        logger.warning('Código por e-mail bloqueado por erros (%s***)', email[:2])
        return False, MSG_BLOQUEADO, None
    if _no_limite(email, ip):
        logger.warning('Limite de códigos por e-mail (%s***, ip %s)', email[:2], ip)
        return False, MSG_LIMITE, None
    codigo = f'{secrets.randbelow(900000) + 100000}'
    EmailOTP.objects.filter(email=email, is_used=False).update(is_used=True)  # um código válido por vez
    EmailOTP.objects.create(email=email, code_hash=_hash(codigo), ip_address=ip,
                            expires_at=timezone.now() + timedelta(minutes=VALIDO_MINUTOS))
    try:
        send_mail(
            subject=f'Seu código de entrada: {codigo}',
            message=(f'Seu código para entrar no site é {codigo}.\n\n'
                     f'Ele vale por {VALIDO_MINUTOS} minutos. Se não foi você que pediu, ignore este e-mail.'),
            from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[email], fail_silently=False)
    except Exception:
        logger.exception('Falha ao enviar o código por e-mail')
        return False, 'Não conseguimos enviar o e-mail agora. Tente de novo em instantes.', None
    if emails_hoje() in (LIMITE_AVISO, LIMITE_DIA - 50):
        logger.warning('E-mails de código hoje: %s (o Gmail para perto de %s por dia)', emails_hoje(), LIMITE_DIA)
    return True, 'Mandamos um código de 6 números para o seu e-mail.', codigo


LIMITE_DIA = 500  # Gmail gratuito: perto de 500 e-mails por dia
LIMITE_AVISO = 300


def emails_hoje():
    """Códigos mandados hoje (cada um é um e-mail). Aparece em /plataforma/goms/ com aviso perto do limite."""
    inicio = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return EmailOTP.objects.filter(created_at__gte=inicio).count()


def confirmar_codigo(texto_email, codigo):
    """Confere o código. Devolve (ok, mensagem, participante); cria a conta se o e-mail ainda não tem uma."""
    from apps.participants.models import Participant

    email = normalizar_email(texto_email)
    codigo = (codigo or '').strip()
    if not email:
        return False, 'Digite um e-mail válido.', None
    if _bloqueado(email):
        return False, MSG_BLOQUEADO, None
    otp = EmailOTP.objects.filter(email=email, is_used=False).first()
    if otp is None:
        return False, 'Nenhum código ativo para este e-mail. Peça um novo.', None
    if timezone.now() > otp.expires_at:
        return False, 'O código expirou. Peça um novo.', None
    if otp.attempts >= MAX_TENTATIVAS_CODIGO:
        return False, 'Tentativas esgotadas para este código. Peça um novo.', None
    if not secrets.compare_digest(otp.code_hash, _hash(codigo)):
        otp.attempts += 1
        otp.save(update_fields=['attempts'])
        return False, f'Código errado. Restam {MAX_TENTATIVAS_CODIGO - otp.attempts} tentativa(s).', None
    otp.is_used = True
    otp.save(update_fields=['is_used'])
    participant = Participant.objects.filter(email=email).first()
    if participant is None:
        try:
            participant = Participant.objects.create(email=email, name='')
        except IntegrityError:  # dois cliques ao mesmo tempo
            participant = Participant.objects.get(email=email)
    return True, 'Pronto, você entrou!', participant


def cadastro_completo(participant):
    """Conta só usa o site depois de informar nome, telefone, nick e ano de nascimento e de aceitar a versão atual
    dos Termos e da Política (/me/cadastro/; regras de idade e versão em apps/core/legal.py)."""
    from apps.core.legal import aceitou_versao_atual
    return bool(participant.name and participant.whatsapp and participant.nick and participant.tag
                and participant.ano_nascimento and aceitou_versao_atual(participant))
