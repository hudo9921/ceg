"""
Ajuda (2026-12-28): a página "Como funciona" (só template) e o canal de problemas e sugestões para a plataforma.
Quem manda precisa estar logado (joiner ou equipe de GOM): evita spam e dá para responder. Quem lê é o administrador
da plataforma em /plataforma/sugestoes/ e no admin.
"""
from django.conf import settings
from django.db import models


class Sugestao(models.Model):
    class Tipo(models.TextChoices):
        PROBLEMA = 'problema', 'Algo deu errado'
        IDEIA = 'ideia', 'Sugestão'

    class Situacao(models.TextChoices):
        NOVA = 'nova', 'Nova'
        VENDO = 'vendo', 'Vendo'
        FEITA = 'feita', 'Resolvida'
        ARQUIVADA = 'arquivada', 'Arquivada'

    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    texto = models.TextField('O que aconteceu ou o que sugere', max_length=2000)
    pagina = models.CharField('Página', max_length=300, blank=True)
    aparelho = models.CharField('Navegador/aparelho', max_length=200, blank=True)
    participant = models.ForeignKey('participants.Participant', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='sugestoes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='sugestoes')
    situacao = models.CharField(max_length=10, choices=Situacao.choices, default=Situacao.NOVA)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-criada_em']
        verbose_name = 'Problema ou sugestão'
        verbose_name_plural = 'Problemas e sugestões'

    def __str__(self):
        return f'{self.get_tipo_display()} #{self.pk}'

    @property
    def quem(self):
        if self.participant_id:
            p = self.participant
            return f'{p.nick}#{p.tag}' if p.nick else f'joiner #{p.pk}'
        return f'equipe: {self.user.get_username()}' if self.user_id else 'conta apagada'
