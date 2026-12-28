from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

# Personalização do cabeçalho do Django Admin
admin.site.site_header = "K-pop CEG Manager"
admin.site.site_title = "Painel do Organizador de CEGs"
admin.site.index_title = "Gestão de Compras em Grupo (K-pop)"


def _platform_admin_only(request):
    """/admin/ do Django é da plataforma: só superusuário (GOMs usam as telas próprias)."""
    return request.user.is_active and request.user.is_superuser


admin.site.has_permission = _platform_admin_only

from django.http import HttpResponse
from apps.participants.colecao import publica as colecao_publica
from apps.participants.privacy_views import PrivacyPolicyView, TermosView

def health_check(request):
    """Usado pelo deploy e pelo monitor externo (aviso de site fora do ar): confere banco e cache (Redis).
    Responde só OK ou o que caiu, sem detalhe técnico."""
    from django.core.cache import cache
    from django.db import connection
    try:
        connection.ensure_connection()
    except Exception:
        return HttpResponse("DB indisponivel", status=503, content_type="text/plain")
    try:
        cache.set('health-check', 1, 10)
        ok_cache = cache.get('health-check') == 1
    except Exception:
        ok_cache = False
    if not ok_cache:
        return HttpResponse("Cache indisponivel", status=503, content_type="text/plain")
    return HttpResponse("OK", content_type="text/plain")

urlpatterns = [
    path('health/', health_check, name='health_check'),
    path('admin/whatsapp/', include('apps.auth_otp.urls')),
    path('admin/seguranca/2fa/', include('apps.core.urls')),
    path('admin/', admin.site.urls),
    path('', include('apps.pagamentos.urls')),
    path('', include('apps.conversas.urls')),  # /me/mensagens/... e /mensagens/  # /me/pagar/... (antes de /me/) e /pagamentos/
    path('', include('apps.repasses.urls')),  # /me/repasses/..., /repasses/ e /gom/repasses/ (antes de /gom/<slug>/)
    path('', include('apps.ajuda.urls')),  # /como-funciona/, /ajuda/sugerir/ e /plataforma/sugestoes/
    path('', include('apps.avisos.urls')),  # /sw.js, /manifest.webmanifest e /push/...
    path('me/', include('apps.participants.urls')),
    path('privacidade/', PrivacyPolicyView.as_view(), name='privacy_policy'),
    path('termos/', TermosView.as_view(), name='termos'),
    path('colecao/<str:token>/', colecao_publica, name='colecao_publica'),
    path('', include('apps.goms.urls')),
    path('analytics/', include('apps.analytics.urls')),
    path('', include('apps.cegs.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
