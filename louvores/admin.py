from django.contrib import admin

from .models import Encontro, ItemSequencia, Louvor


@admin.register(Louvor)
class LouvorAdmin(admin.ModelAdmin):
    list_display = ("titulo", "autor", "ativo", "revisar", "atualizado_em")
    list_filter = ("ativo", "revisar")
    search_fields = ("titulo", "autor")


class ItemSequenciaInline(admin.TabularInline):
    model = ItemSequencia
    extra = 0
    autocomplete_fields = ("louvor",)


@admin.register(Encontro)
class EncontroAdmin(admin.ModelAdmin):
    list_display = ("__str__", "data", "codigo_publico", "criado_por", "encerrado_em")
    readonly_fields = ("codigo_publico", "criado_em")
    inlines = [ItemSequenciaInline]
