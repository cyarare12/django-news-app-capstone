"""App configuration for the news app."""

from django.apps import AppConfig
from django.db.models.signals import post_migrate


class NewsConfig(AppConfig):
    """Configuration for the news app."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'news'

    def ready(self):
        """
        Connect the signal handlers.

        After every ``migrate``, the Reader, Editor and Journalist groups
        are created (or updated) with their permissions, so newly
        registered users always land in a group.
        """
        from . import signals  # noqa
        from .groups import setup_groups

        post_migrate.connect(setup_groups, sender=self)
