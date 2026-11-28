from django.urls import path

from . import views

urlpatterns = [
    path('', views.painel, name='demo_painel'),
    path('entrar/', views.entrar, name='demo_entrar'),
    path('reiniciar/', views.reiniciar_contagem, name='demo_reiniciar'),
]
