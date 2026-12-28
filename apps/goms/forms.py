from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.core.validators import URLValidator

from .models import Gom, GomMembership
from .permissions import DEFAULT_PRESET, PRESETS

INPUT_CLASS = 'ui-input w-full'  # design system (static/css/ui.css)


def _style(form):
    for field in form.fields.values():
        field.widget.attrs.setdefault('class', INPUT_CLASS)
    return form


class GomCreateForm(forms.Form):
    name = forms.CharField(label='Nome do GOM', max_length=80)
    slug = forms.SlugField(label='Endereço da página (opcional)', max_length=60, required=False,
                           help_text='Ex.: valcegs → /gom/valcegs/. Em branco, é gerado pelo nome.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)


def _url_ou_midia(valor):
    """Link http(s) ou arquivo deste site (/media/...): sem o R2, o upload do logo/banner guarda o caminho local."""
    midia = settings.MEDIA_URL or ''
    if midia.startswith('/') and not midia.startswith('//') and valor.startswith(midia) and not any(c.isspace() for c in valor):
        return
    URLValidator(schemes=['http', 'https'])(valor)


IMAGEM_FIELDS = ('logo_url', 'banner_url')


class GomProfileForm(forms.ModelForm):
    """Perfil do GOM (página pública e padrões). Endereço (slug) só a plataforma muda."""

    # Fora do Meta.fields: o URLField do modelo recusaria /media/... (upload sem R2) e o perfil não salvaria mais.
    logo_url = forms.CharField(label='Logo', max_length=500, required=False, validators=[_url_ou_midia],
                               widget=forms.TextInput(attrs={'inputmode': 'url'}))
    banner_url = forms.CharField(label='Banner', max_length=500, required=False, validators=[_url_ou_midia],
                                 widget=forms.TextInput(attrs={'inputmode': 'url'}))

    class Meta:
        model = Gom
        fields = ['name', 'bio', 'whatsapp_contato', 'instagram', 'cor_marca',
                  'default_pix_key', 'default_pix_instructions',
                  'default_pix_key_frete', 'default_pix_instructions_frete',
                  'default_pix_key_taxa', 'default_pix_instructions_taxa',
                  'default_pix_key_frete_nacional', 'default_pix_instructions_frete_nacional',
                  'pix_nome_recebedor', 'pix_cidade']
        widgets = {'bio': forms.Textarea(attrs={'rows': 3}),
                   **{f'default_pix_instructions{s}': forms.Textarea(attrs={'rows': 2})
                      for s in ('', '_frete', '_taxa', '_frete_nacional')}}

    PROFILE_FIELDS = ('name', 'bio', 'whatsapp_contato', 'instagram', 'logo_url', 'banner_url', 'cor_marca')

    def __init__(self, *args, can_edit_profile=True, can_edit_pix=True, **kwargs):
        super().__init__(*args, **kwargs)
        # Permissões do admin (apps.goms.permissions): campos sem permissão nem entram no form.
        for name in list(self.fields):
            is_pix = name.startswith('default_pix_') or name.startswith('pix_')
            if (is_pix and not can_edit_pix) or (not is_pix and not can_edit_profile):
                del self.fields[name]
        if 'cor_marca' in self.fields:
            self.fields['cor_marca'].required = False  # sem a cor no POST, mantém a atual
        for name in IMAGEM_FIELDS:
            if name in self.fields:
                self.fields[name].initial = getattr(self.instance, name, '')
        _style(self)

    def save(self, commit=True):
        for name in IMAGEM_FIELDS:
            if name in self.fields:
                setattr(self.instance, name, (self.cleaned_data.get(name) or '').strip())
        return super().save(commit)

    def clean(self):
        """Chaves Pix precisam ser só a chave (o QR do Pix não funciona com texto livre)."""
        from apps.pagamentos.pix import normalize_key

        data = super().clean()
        for suffix in ('', '_frete', '_taxa', '_frete_nacional'):
            name = f'default_pix_key{suffix}'
            value = (data.get(name) or '').strip()
            if name in self.fields and value and normalize_key(value)[0] is None:
                self.add_error(name, 'Isso não parece uma chave Pix. Use só a chave (CPF, CNPJ, e-mail, celular com DDD '
                                     'ou chave aleatória); explicações vão em Instruções.')
        return data

    def clean_cor_marca(self):
        return self.cleaned_data.get('cor_marca') or self.instance.cor_marca or 'padrao'


class InviteForm(forms.Form):
    name = forms.CharField(label='Para quem (apelido)', max_length=80, required=False)
    role = forms.ChoiceField(label='Papel', choices=GomMembership.Role.choices,
                             initial=GomMembership.Role.ADMIN)
    preset = forms.ChoiceField(label='Começa com o modelo', required=False,
                               choices=[(k, v[0]) for k, v in PRESETS.items()], initial=DEFAULT_PRESET)

    def invite_permissions(self):
        """Permissões iniciais do convite: o modelo escolhido (dono não usa)."""
        if self.cleaned_data['role'] == GomMembership.Role.OWNER:
            return None
        return list(PRESETS[self.cleaned_data.get('preset') or DEFAULT_PRESET][2])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style(self)


EMAIL_AJUDA = 'Só para recuperar a senha. Mesmo com o e-mail, entrar no painel continua pedindo o autenticador.'
TERMOS_ROTULO = 'Li e aceito os Termos de uso (inclusive o que a GOM se compromete a fazer com os dados dos joiners) e a Política de privacidade.'


def _email_livre(email, user=None):
    """Um e-mail por conta da equipe: a recuperação de senha manda o link para a conta dona dele."""
    from django.contrib.auth import get_user_model
    email = (email or '').strip().lower()
    outras = get_user_model().objects.filter(email__iexact=email)
    if user is not None and user.pk:
        outras = outras.exclude(pk=user.pk)
    if outras.exists():
        raise forms.ValidationError('Este e-mail já está em outra conta da equipe.')
    return email


class InviteSignupForm(UserCreationForm):
    """Cria a conta de quem recebeu o convite (senha validada pelos validadores do Django), com e-mail para
    recuperar a senha e o aceite dos Termos (apps/goms/equipe_legal.py)."""
    email = forms.EmailField(label='E-mail', max_length=254, help_text=EMAIL_AJUDA)
    termos = forms.BooleanField(label=TERMOS_ROTULO, error_messages={'required': 'Marque o aceite para entrar na equipe.'})

    class Meta(UserCreationForm.Meta):
        fields = ('username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].label = 'Usuário para entrar'
        self.fields['username'].help_text = 'Letras, números e @/./+/-/_ . Ex.: bia.valcegs'
        _style(self)
        self.fields['termos'].widget.attrs['class'] = 'w-5 h-5 accent-[var(--ui-accent)]'

    def clean_email(self):
        return _email_livre(self.cleaned_data.get('email'))


class EquipeTermosForm(forms.Form):
    """Quem já é da equipe: confirma o e-mail de recuperação e aceita a versão atual dos Termos."""
    email = forms.EmailField(label='E-mail', max_length=254, help_text=EMAIL_AJUDA)
    termos = forms.BooleanField(label=TERMOS_ROTULO, error_messages={'required': 'Marque o aceite para continuar.'})

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        _style(self)
        self.fields['termos'].widget.attrs['class'] = 'w-5 h-5 accent-[var(--ui-accent)]'

    def clean_email(self):
        return _email_livre(self.cleaned_data.get('email'), self.user)
