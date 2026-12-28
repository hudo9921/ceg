"""
Duplicar CEG (decisão de 2026-12-28): a GOM reaproveita o formato de uma CEG (mesma era, itens, fotos, preços, custo
por unidade, frete, taxa e chaves Pix) numa CEG nova em **Rascunho**, com 1 set. Não copia: reservas, datas e prazos
(ficariam no passado), caixa, custo total da compra e enquete. A GOM revisa e abre quando quiser.
"""
from django.db import transaction
from django.views.decorators.http import require_POST

from apps.core.permissions import staff_required

from .models import CEG, CEGItemDefinition, CEGSet

CAMPOS_CEG = ('era', 'description', 'banner_url', 'pix_key', 'pix_instructions', 'pix_key_frete',
              'pix_instructions_frete', 'pix_key_taxa', 'pix_instructions_taxa', 'frete_inter', 'taxa_aduaneira',
              'custo_moeda', 'custo_modo')
CAMPOS_ITEM = ('name', 'member_name', 'item_type', 'tipo_item', 'sub_category', 'default_price', 'image_url',
               'custo_unitario', 'order_index', 'is_avulso', 'quantidade_avulsa')


def titulo_da_copia(titulo):
    base = f'{titulo} (cópia)'
    return base if len(base) <= 200 else f'{titulo[:191]}… (cópia)'


@transaction.atomic
def duplicar_ceg(original):
    nova = CEG.objects.create(gom=original.gom, title=titulo_da_copia(original.title), status=CEG.Status.DRAFT,
                              **{c: getattr(original, c) for c in CAMPOS_CEG})
    defs = list(original.item_definitions.order_by('order_index', 'id'))
    CEGItemDefinition.objects.bulk_create([
        CEGItemDefinition(ceg=nova, **{c: getattr(d, c) for c in CAMPOS_ITEM}) for d in defs])
    if any(not d.is_avulso for d in defs):
        CEGSet.objects.create(ceg=nova, set_number=1, is_active=True, notes='Set #1 inicial').generate_slots()
    if any(d.is_avulso for d in defs):
        nova.get_or_create_avulso_set().generate_slots()
    return nova


@staff_required('ceg.editar')
@require_POST
def duplicar_view(request, slug):
    from django.contrib import messages
    from django.shortcuts import get_object_or_404, redirect
    original = get_object_or_404(CEG.objects.for_gom(request.active_gom).select_related('gom', 'era'), slug=slug)
    nova = duplicar_ceg(original)
    messages.success(request, 'Cópia criada em Rascunho. Ajuste título, datas e prazos e abra quando quiser.')
    return redirect('ceg_detail', slug=nova.slug)
