from django.urls import path

from . import views

urlpatterns = [
    path('como-funciona/', views.como_funciona, name='como_funciona'),
    path('ajuda/sugerir/', views.sugerir, name='sugerir'),
    path('plataforma/sugestoes/', views.plataforma_sugestoes, name='plataforma_sugestoes'),
    path('plataforma/sugestoes/<int:pk>/', views.plataforma_sugestao_situacao, name='plataforma_sugestao_situacao'),
]
