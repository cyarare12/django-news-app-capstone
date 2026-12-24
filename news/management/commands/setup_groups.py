"""Management command that creates the role groups and permissions."""

from django.core.management.base import BaseCommand

from news.groups import setup_groups


class Command(BaseCommand):
    """
    Set up the user groups and permissions for the news application.

    The groups are also created automatically after every ``migrate``, so
    running this by hand is only needed to repair them.
    """

    help = 'Set up groups and permissions for the news app'

    def handle(self, *args, **options):
        """Create or update the groups and assign their permissions."""
        for name, created in setup_groups().items():
            action = 'Created' if created else 'Updated'
            self.stdout.write(f'{action} {name} group')
        self.stdout.write('Groups and permissions set up successfully.')
