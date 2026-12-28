"""
Termos de uso, política de privacidade e idade mínima (decisões de 2026-12-28, docs/SECURITY_PLAN.md Fase 7).

- Uma versão só para Termos + Política (`VERSAO`). Mudou o texto de um deles de forma relevante: troque a data aqui e
  todo joiner aceita de novo na próxima entrada (o middleware manda para /me/cadastro/).
- Idade: o cadastro pergunta só o ANO de nascimento (minimização de dados). A idade usada é a menor possível naquele
  ano (ano atual - ano - 1, quem ainda não fez aniversário), para não deixar passar alguém mais novo do que o limite.
  Abaixo de IDADE_MINIMA não cria conta; de IDADE_MINIMA até 17 precisa marcar que tem autorização do responsável.
"""
from django.utils import timezone

VERSAO = '2026-12-28'
IDADE_MINIMA = 13
MAIORIDADE = 18


def idade_minima_no_ano(ano):
    """A menor idade que alguém nascido em `ano` pode ter hoje."""
    return timezone.localdate().year - int(ano) - 1


def validar_idade(ano_texto, autorizacao):
    """Devolve (ano, erro). `erro` vazio quando pode seguir."""
    try:
        ano = int(str(ano_texto).strip())
    except (TypeError, ValueError):
        return None, 'Escolha o ano em que você nasceu.'
    atual = timezone.localdate().year
    if ano < atual - 110 or ano > atual:
        return None, 'Escolha o ano em que você nasceu.'
    idade = idade_minima_no_ano(ano)
    if idade < IDADE_MINIMA:
        return None, f'Para criar conta é preciso ter {IDADE_MINIMA} anos ou mais.'
    if idade < MAIORIDADE and not autorizacao:
        return ano, 'Quem tem menos de 18 anos precisa da autorização do responsável para comprar. Marque a caixa abaixo.'
    return ano, ''


def anos_para_escolher():
    """Do mais novo permitido ao mais velho, para o <select> do cadastro."""
    atual = timezone.localdate().year
    return list(range(atual - IDADE_MINIMA, atual - 100, -1))


def aceitou_versao_atual(participant):
    return (participant.termos_versao or '') == VERSAO
