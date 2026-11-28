"""
Imagens da demonstração (docs/DEMO.md): photocards e capas desenhados com o Pillow, na cor do grupo.
Não usam fotos reais; ficam em media/demo/ e passam pelo mesmo |thumb do resto do site.
"""
import io
import random

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from apps.core.thumbnails import save_thumbnail

CARD = (400, 600)  # 2:3, proporção do photocard (DESIGN_SYSTEM §4.1)


def _cor(hexa, padrao='#8B5CF6'):
    hexa = (hexa or padrao).lstrip('#')
    if len(hexa) != 6:
        hexa = padrao.lstrip('#')
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def _misturar(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _fonte(tamanho):
    for nome in ('arialbd.ttf', 'Arial Bold.ttf', 'DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(nome, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def _fundo(tamanho, cor, semente):
    rnd = random.Random(semente)
    w, h = tamanho
    topo, base = _misturar(cor, (255, 255, 255), 0.35), _misturar(cor, (20, 12, 40), 0.45)
    img = Image.new('RGB', tamanho)
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_misturar(topo, base, y / h))
    brilho = Image.new('RGBA', tamanho, (0, 0, 0, 0))
    b = ImageDraw.Draw(brilho)
    for _ in range(7):
        r = rnd.randint(w // 6, w // 2)
        x, y = rnd.randint(-r // 2, w), rnd.randint(-r // 2, h)
        b.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rnd.randint(25, 60)))
    brilho = brilho.filter(ImageFilter.GaussianBlur(w // 14))
    return Image.alpha_composite(img.convert('RGBA'), brilho)


def _texto_centro(d, y, texto, fonte, largura, cor=(255, 255, 255)):
    caixa = d.textbbox((0, 0), texto, font=fonte)
    d.text(((largura - (caixa[2] - caixa[0])) / 2, y), texto, font=fonte, fill=cor)


def _salvar(img, nome):
    out = io.BytesIO()
    img.convert('RGB').save(out, format='WEBP', quality=86)
    if default_storage.exists(nome):
        default_storage.delete(nome)
    salvo = default_storage.save(nome, ContentFile(out.getvalue()))
    save_thumbnail(salvo, raw=out.getvalue(), overwrite=True)  # o banner do GOM não passa pelo generate_thumbnails
    return default_storage.url(salvo)


def photocard(slug, membro, era, grupo, cor_hex, versao=''):
    """Photocard 2:3 com o nome do integrante grande e a era embaixo."""
    w, h = CARD
    img = _fundo(CARD, _cor(cor_hex), slug)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([18, 18, w - 18, h - 18], radius=22, outline=(255, 255, 255, 200), width=3)
    # O topo fica livre: a Vitrine e a página da CEG põem selos ("Destaque") no canto de cima.
    fonte = _fonte(64 if len(membro) <= 8 else 48)
    _texto_centro(d, h // 2 - 60, membro, fonte, w)
    if versao:
        _texto_centro(d, h // 2 + 20, versao, _fonte(28), w, (255, 255, 255, 230))
    _texto_centro(d, h - 128, grupo.upper(), _fonte(24), w, (255, 255, 255, 230))
    _texto_centro(d, h - 92, era, _fonte(28), w, (255, 255, 255, 235))
    _texto_centro(d, h - 52, 'DEMO', _fonte(18), w, (255, 255, 255, 150))
    return _salvar(img, f'demo/cards/{slug}.webp')


def capa(slug, titulo, subtitulo, cor_hex, tamanho=(1200, 675)):
    """Capa 16:9 para CEG sem banner ou item da Vitrine."""
    w, h = tamanho
    img = _fundo(tamanho, _cor(cor_hex), slug)
    d = ImageDraw.Draw(img)
    _texto_centro(d, h // 2 - 70, titulo, _fonte(84 if len(titulo) <= 16 else 60), w)
    _texto_centro(d, h // 2 + 40, subtitulo, _fonte(36), w, (255, 255, 255, 230))
    return _salvar(img, f'demo/capas/{slug}.webp')
