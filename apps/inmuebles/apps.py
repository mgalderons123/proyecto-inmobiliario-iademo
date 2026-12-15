from django.apps import AppConfig


class InmueblesConfig(AppConfig):
    name = "apps.inmuebles"
    verbose_name = "Inmuebles"

    def ready(self):
        from . import signals  # noqa: F401
