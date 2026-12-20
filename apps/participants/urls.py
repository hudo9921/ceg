from django.urls import path

from . import colecao, enderecos_views, login_views, seguindo_views
from .privacy_views import ExportMyDataView, RequestDataDeletionView
from .views import (
    MyClaimsView, LogoutView, ProfileUpdateView,
    MarkNotificationReadView, MarkAllNotificationsReadView,
    ConfirmarEntregaPacoteView,
    SolicitarEnvioNacionalView, CancelarSolicitacaoEnvioView
)

urlpatterns = [
    path('login/', login_views.LoginView.as_view(), name='login_otp'),
    path('cadastro/', login_views.CadastroView.as_view(), name='joiner_cadastro'),
    path('enderecos/salvar/', enderecos_views.salvar, name='endereco_salvar'),
    path('enderecos/<int:endereco_id>/excluir/', enderecos_views.excluir, name='endereco_excluir'),
    path('cep/<str:cep>/', enderecos_views.cep, name='endereco_cep'),
    path('profile/', ProfileUpdateView.as_view(), name='update_profile'),
    path('notifications/<int:notification_id>/read/', MarkNotificationReadView.as_view(), name='mark_notification_read'),
    path('notifications/read-all/', MarkAllNotificationsReadView.as_view(), name='mark_all_notifications_read'),
    path('pacotes/<int:pacote_id>/confirmar-entrega/', ConfirmarEntregaPacoteView.as_view(), name='confirmar_entrega_pacote'),
    path('pacotes/<int:pacote_id>/cancelar-solicitacao/', CancelarSolicitacaoEnvioView.as_view(), name='cancelar_solicitacao_envio'),
    path('envios/solicitar/', SolicitarEnvioNacionalView.as_view(), name='solicitar_envio_nacional'),
    path('meus-dados/exportar/', ExportMyDataView.as_view(), name='export_my_data'),
    path('meus-dados/excluir/', RequestDataDeletionView.as_view(), name='request_data_deletion'),
    path('colecao/', colecao.pagina, name='minha_colecao'),
    path('colecao/compartilhar/', colecao.compartilhar, name='colecao_compartilhar'),
    path('colecao/fichario/', colecao.escolher_modo, name='colecao_modo'),
    path('seguindo/', seguindo_views.pagina, name='seguindo'),
    path('seguindo/buscar/', seguindo_views.buscar, name='seguindo_buscar'),
    path('seguindo/alternar/', seguindo_views.alternar_view, name='seguindo_alternar'),
    path('', MyClaimsView.as_view(), name='my_claims'),
    path('logout/', LogoutView.as_view(), name='logout_participant'),
]
