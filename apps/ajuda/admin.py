from django.contrib import admin

from .models import Sugestao


@admin.register(Sugestao)
class SugestaoAdmin(admin.ModelAdmin):
    list_display = ('id', 'tipo', 'situacao', 'pagina', 'criada_em')
    list_filter = ('tipo', 'situacao')
    search_fields = ('texto', 'pagina')
    readonly_fields = ('participant', 'user', 'pagina', 'aparelho', 'criada_em')
