from django.apps import AppConfig


class SeedConfig(AppConfig):
    """Development and demo seed commands; installed only when the repository's seed/ folder is importable."""

    name = "seed"
    label = "seed"
