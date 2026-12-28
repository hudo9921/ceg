"""
Inscrição de push (S4, docs/SITE_ONLY_PLAN.md): um navegador/celular que aceitou receber notificações.
Pertence a um joiner (avisos de /me/) ou a alguém da equipe de um GOM (avisos do painel). Sem dados pessoais além
do endereço que o próprio navegador gera (endpoint + chaves de criptografia).
"""
from django.conf import settings
from django.db import models


class Inscricao(models.Model):
    participant = models.ForeignKey('participants.Participant', on_delete=models.CASCADE, null=True, blank=True,
                                    related_name='inscricoes_push')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                             related_name='inscricoes_push')
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    aparelho = models.CharField('Aparelho', max_length=120, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    ultimo_envio = models.DateTimeField(null=True, blank=True)
    falhas = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = 'Inscrição de notificação'
        verbose_name_plural = 'Inscrições de notificação'

    def __str__(self):
        return f'{self.participant or self.user} · {self.aparelho or "navegador"}'

    def como_webpush(self):
        return {'endpoint': self.endpoint, 'keys': {'p256dh': self.p256dh, 'auth': self.auth}}


class Preferencia(models.Model):
    """Categorias de push que a pessoa desligou (apps/avisos/preferencias.py). Sem linha = recebe tudo."""
    participant = models.OneToOneField('participants.Participant', on_delete=models.CASCADE, null=True, blank=True,
                                       related_name='preferencia_avisos')
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                                related_name='preferencia_avisos')
    desligados = models.JSONField(default=list, blank=True)
    atualizada_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Preferência de avisos'
        verbose_name_plural = 'Preferências de avisos'


class PedidoAvisoAbertura(models.Model):
    """'Me avisa quando abrir' numa CEG: push 1 h e 5 min antes de opens_at (apps/avisos/lembretes.py).
    Só existe porque a pessoa tocou no botão; seguir um grupo nunca gera aviso (decisão: seria spam)."""
    participant = models.ForeignKey('participants.Participant', on_delete=models.CASCADE, related_name='avisos_abertura')
    ceg = models.ForeignKey('cegs.CEG', on_delete=models.CASCADE, related_name='+')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Pedido de aviso de abertura'
        verbose_name_plural = 'Pedidos de aviso de abertura'
        constraints = [models.UniqueConstraint(fields=['participant', 'ceg'], name='aviso_abertura_unico')]


class LembreteEnviado(models.Model):
    """Marca de lembrete já enviado (abertura ou prazo de pagamento). A chave única impede o mesmo lembrete duas
    vezes, mesmo com vários processos do site rodando o agendador ao mesmo tempo."""
    chave = models.CharField(max_length=160, unique=True)
    enviado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lembrete enviado'
        verbose_name_plural = 'Lembretes enviados'


class Comunicado(models.Model):
    """
    Aviso que a GOM mandou para quem tem item numa CEG ou caixa (apps/avisos/comunicados.py): um comunicado escrito
    por ela ou o lembrete "quem ainda não pagou" de item, frete ou taxa. Fica guardado para a equipe ver o que já
    saiu e para segurar repetição (10 min entre comunicados; 24 h entre lembretes do mesmo tipo).
    """
    class Tipo(models.TextChoices):
        AVISO = 'aviso', 'Comunicado'
        ITEM = 'item', 'Lembrete: item'
        FRETE = 'frete', 'Lembrete: frete internacional'
        TAXA = 'taxa', 'Lembrete: taxa'

    gom = models.ForeignKey('goms.Gom', on_delete=models.CASCADE, related_name='comunicados')
    ceg = models.ForeignKey('cegs.CEG', on_delete=models.CASCADE, null=True, blank=True, related_name='comunicados')
    caixa = models.ForeignKey('cegs.Caixa', on_delete=models.CASCADE, null=True, blank=True, related_name='comunicados')
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.AVISO)
    titulo = models.CharField('Título', max_length=80)
    texto = models.TextField('Texto', max_length=500)
    destinatarios = models.PositiveIntegerField('Quantas pessoas', default=0)
    enviado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='+')
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criado_em']
        verbose_name = 'Comunicado'
        verbose_name_plural = 'Comunicados'

    def __str__(self):
        return f'{self.get_tipo_display()} · {self.titulo}'
