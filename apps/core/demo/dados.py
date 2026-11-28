"""
Pessoas e textos inventados da demonstração (docs/DEMO.md). Nada aqui é de gente real:
telefones na faixa 55 11 90000-0xxx, endereços genéricos e e-mails em example.com.
"""

GOM_NOME = 'Fake Gom'
GOM_SLUG = 'fake-gom'
SENHA = 'demo1234'

# Contas do painel (username, nome, papel, preset de permissões ou None = todas).
EQUIPE = [
    ('fake.gom', 'Dona da Fake Gom', 'OWNER', None),
    ('ajudante', 'Ajudante da logística', 'ADMIN', 'logistica'),
]

# (nome, @rede, cidade, UF, CEP, bairro). Os dois primeiros são os joiners do roteiro (docs/DEMO.md §3).
JOINERS = [
    ('Marina Costa', '@marina.shawol', 'São Paulo', 'SP', '01310100', 'Bela Vista'),
    ('Lucas Andrade', '@lucas.vip', 'Campinas', 'SP', '13010000', 'Centro'),
    ('Beatriz Lima', '@bia.lima', 'Rio de Janeiro', 'RJ', '20040002', 'Centro'),
    ('Gabriel Souza', '@gabs.kpop', 'Belo Horizonte', 'MG', '30130000', 'Funcionários'),
    ('Júlia Ferreira', '@ju.taemin', 'Curitiba', 'PR', '80010000', 'Centro'),
    ('Rafael Oliveira', '@rafa.gd', 'Porto Alegre', 'RS', '90010000', 'Centro Histórico'),
    ('Camila Rocha', '@cami.exol', 'Salvador', 'BA', '40020000', 'Comércio'),
    ('Pedro Santos', '@pedro.bb', 'Recife', 'PE', '50030000', 'Boa Vista'),
    ('Larissa Mendes', '@lari.key', 'Fortaleza', 'CE', '60060000', 'Centro'),
    ('Thiago Alves', '@thi.onew', 'Brasília', 'DF', '70040000', 'Asa Norte'),
    ('Isabela Martins', '@isa.minho', 'Goiânia', 'GO', '74003010', 'Setor Central'),
    ('Mateus Ribeiro', '@mateus.vip', 'Florianópolis', 'SC', '88010000', 'Centro'),
    ('Ana Clara Dias', '@aninha.bh', 'Vitória', 'ES', '29010000', 'Centro'),
    ('Felipe Carvalho', '@lipe.tae', 'Manaus', 'AM', '69005000', 'Centro'),
    ('Sofia Gomes', '@sofi.shinee', 'Belém', 'PA', '66010000', 'Campina'),
    ('Bruno Teixeira', '@bruno.dae', 'Natal', 'RN', '59010000', 'Ribeira'),
    ('Letícia Barbosa', '@leti.baek', 'João Pessoa', 'PB', '58010000', 'Centro'),
    ('Vinícius Moura', '@vini.top', 'Santos', 'SP', '11010000', 'Centro'),
    ('Manuela Pires', '@manu.exo', 'Niterói', 'RJ', '24020000', 'Centro'),
    ('Eduardo Cunha', '@edu.kings', 'Uberlândia', 'MG', '38400000', 'Centro'),
    ('Helena Castro', '@helena.cb', 'Londrina', 'PR', '86010000', 'Centro'),
    ('Daniel Freitas', '@dani.gd', 'Ribeirão Preto', 'SP', '14010000', 'Centro'),
    ('Yasmin Nunes', '@yas.key', 'São Luís', 'MA', '65010000', 'Centro'),
    ('Gustavo Lopes', '@gus.minho', 'Campo Grande', 'MS', '79002000', 'Centro'),
]


def telefone(i):
    return f'551190000{i:04d}'


REGRAS = """1. Pagamento do item em até 3 dias depois do claim. Frete e taxa são cobrados quando a caixa chega.
2. Desistência só por repasse: passe sua vaga para outra pessoa pelo site.
3. Envios nacionais saem às segundas e quintas. O frete é cotado na hora do pedido.
4. Item com defeito de fábrica: avise em até 7 dias depois de receber, com fotos."""

BIO = 'GOM de demonstração: SHINee, BIGBANG e Baekhyun. Tudo aqui é inventado para mostrar o site.'

RESPOSTAS = [
    ('Pix recebido', 'Oi, {nome}! Recebi seu Pix, obrigada. Já está marcado como pago.'),
    ('Caixa chegou', 'Oi, {nome}! A caixa chegou. Você tem {valor} em aberto (frete e taxa). É só pagar pelo site em Pagar.'),
    ('Envio postado', 'Oi, {nome}! Seu pacote foi postado. O rastreio está em Envios.'),
]
