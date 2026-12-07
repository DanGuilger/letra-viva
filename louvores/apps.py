from django.apps import AppConfig


class LouvoresConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "louvores"
    verbose_name = "Louvores"

    def ready(self):
        from . import sinais

        sinais.conectar()
