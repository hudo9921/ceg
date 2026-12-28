"""Toda notificação do site também vai por push para quem ativou no aparelho (regras em push.py)."""
from django.db.models.signals import post_save
from django.dispatch import receiver

# Para onde o toque na notificação leva o joiner, por tipo.
URL_JOINER = {'ENVIO_NACIONAL': '/me/?tab=envios', 'SET_CANCELLED': '/me/?tab=itens', 'CLAIM_UPDATE': '/me/?tab=itens'}
# Aviso geral com categoria (ex.: frete nacional informado → Pagar).
URL_CATEGORIA = {'pagamentos': '/me/?tab=pagar'}


def _gom_fora_do_ar(gom_id):
    """GOM arquivado ou desativado (consulta o banco: o objeto em memória pode estar velho)."""
    from apps.goms.models import Gom
    return bool(gom_id) and Gom.objects.filter(pk=gom_id, is_active=False).exists()


@receiver(post_save, sender='participants.ParticipantNotification')
def push_joiner(sender, instance, created, **kwargs):
    if created and not _gom_fora_do_ar(instance.gom_id):  # GOM arquivado: sem push
        from .preferencias import categoria_joiner
        from .push import para_joiner
        para_joiner(instance.participant, instance.title, instance.message,
                    instance.url or URL_JOINER.get(instance.notification_type) or URL_CATEGORIA.get(instance.categoria, '/me/'),
                    tag=f'pn{instance.pk}',
                    categoria=categoria_joiner(instance))


@receiver(post_save, sender='cegs.GOMNotification')
def push_gom(sender, instance, created, **kwargs):
    from .preferencias import categoria_gom
    from .push import TIPOS_GOM, para_gom
    if created and instance.notification_type in TIPOS_GOM and instance.gom_id:
        para_gom(instance.gom, instance.title, instance.message, instance.action_url or '', tag=f'gn{instance.pk}',
                 categoria=categoria_gom(instance))
