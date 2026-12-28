from django.urls import path

from . import abertura_views, comunicado_views, views

urlpatterns = [
    path('sw.js', views.service_worker, name='service_worker'),
    path('manifest.webmanifest', views.manifesto, name='webmanifest'),
    path('ajuda/notificacoes/', views.ajuda, name='ajuda_notificacoes'),
    path('push/chave/', views.chave, name='push_chave'),
    path('push/inscrever/', views.inscrever, name='push_inscrever'),
    path('push/cancelar/', views.cancelar, name='push_cancelar'),
    path('push/testar/', views.testar, name='push_testar'),
    path('push/preferencias/', views.preferencias, name='push_preferencias'),
    path('ceg/<slug:slug>/avisar-abertura/', abertura_views.alternar, name='aviso_abertura'),
    # Equipe do GOM: comunicado e "lembrar quem não pagou" (permissão joiners.avisar).
    path('ceg/<slug:slug>/avisar-joiners/', comunicado_views.avisar_ceg, name='avisar_ceg'),
    path('caixas/<slug:slug>/avisar-joiners/', comunicado_views.avisar_caixa, name='avisar_caixa'),
]
