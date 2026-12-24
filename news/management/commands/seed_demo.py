"""
Management command that fills the database with demo data.

Run ``python manage.py seed_demo``. Every demo account uses the password
given with ``--password`` (default ``NewsApp#2026``). Running it again
doesn't create duplicates, and seeding never emails anyone or posts to X.

For testing only: the password is public, so the command refuses to run
unless ``DEBUG`` is on.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from news.models import Article, CustomUser, Newsletter, Publisher

DEFAULT_PASSWORD = 'NewsApp#2026'

# username: role
USERS = {
    'editor_ella': 'editor',
    'jordan_writes': 'journalist',
    'sam_indie': 'journalist',
    'reader_rita': 'reader',
    'reader_ben': 'reader',
}

# (title, author, publisher name or None, approved)
ARTICLES = [
    (
        'Chipmakers race to build cooler processors',
        'jordan_writes',
        'Tech Tribune',
        True,
    ),
    (
        'What new battery rules mean for your phone',
        'jordan_writes',
        'Tech Tribune',
        True,
    ),
    ('Why I left big tech to report independently', 'sam_indie', None, True),
    (
        'Inside a zero-waste grocery store',
        'jordan_writes',
        'Tech Tribune',
        False,
    ),
    (
        'The open-source tools keeping newsrooms online',
        'sam_indie',
        None,
        False,
    ),
]

# (title, author, publisher name or None)
NEWSLETTERS = [
    ("Sam's monthly roundup", 'sam_indie', None),
    ('The Tech Tribune weekly', 'jordan_writes', 'Tech Tribune'),
]

BODY = (
    'This is demo content created by the seed_demo command.\n\n'
    'Replace it with real reporting.'
)


class Command(BaseCommand):
    """Create demo users, a publisher, articles and newsletters."""

    help = 'Create demo data for trying out every role.'

    def add_arguments(self, parser):
        """Accept an optional password for all demo accounts."""
        parser.add_argument('--password', default=DEFAULT_PASSWORD)

    @transaction.atomic
    def handle(self, *args, **options):
        """Create or update all demo objects and print the logins."""
        if not settings.DEBUG:
            raise CommandError(
                'seed_demo creates accounts with a public password, so it '
                'only runs while DJANGO_DEBUG=True.'
            )
        users = {}
        for username, role in USERS.items():
            user, _ = CustomUser.objects.get_or_create(
                username=username,
                defaults={'email': f'{username}@example.com'},
            )
            user.role = role
            user.set_password(options['password'])
            user.save()
            users[username] = user

        publisher, _ = Publisher.objects.get_or_create(name='Tech Tribune')
        publisher.editors.add(users['editor_ella'])
        publisher.journalists.add(users['jordan_writes'])

        for title, author, publisher_name, approved in ARTICLES:
            article = Article.objects.filter(title=title).first() or Article(
                title=title
            )
            article.content = BODY
            article.author = users[author]
            article.publisher = publisher if publisher_name else None
            article.approved = approved
            article._skip_notifications = True
            article.save()

        for title, author, publisher_name in NEWSLETTERS:
            newsletter = Newsletter.objects.filter(
                title=title
            ).first() or Newsletter(title=title)
            newsletter.content = 'The stories we followed this month.'
            newsletter.author = users[author]
            newsletter.publisher = publisher if publisher_name else None
            newsletter._skip_notifications = True
            newsletter.save()

        users['reader_rita'].subscribed_publishers.add(publisher)
        users['reader_rita'].subscribed_journalists.add(users['sam_indie'])
        users['reader_ben'].subscribed_journalists.add(users['sam_indie'])

        self.stdout.write(self.style.SUCCESS('Demo data ready.'))
        self.stdout.write(f"Password for every account: {options['password']}")
        for username, role in USERS.items():
            self.stdout.write(f'  {role:<11} {username}')
