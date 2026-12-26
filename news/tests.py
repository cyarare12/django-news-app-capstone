"""
Tests for the news app.

Covers models, groups, registration, the website, the approval signals
(email and X) and the REST API.
"""

import re
from io import StringIO
from smtplib import SMTPRecipientsRefused
from unittest import mock

import requests
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages import get_messages
from django.core import mail, serializers
from django.core.management import CommandError, call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from news.models import Article, CustomUser, Newsletter, Publisher
from news.x_client import (
    X_POST_URL,
    build_article_post,
    post_to_x,
    weighted_length,
)


class ArticleAPITestCase(APITestCase):
    """Test cases for the Article API endpoints."""

    def setUp(self):
        """Set up test data for API tests."""
        self.reader = CustomUser.objects.create_user(
            username='reader',
            password='pass',
            role='reader',
            email='reader@example.com',
        )
        self.publisher = Publisher.objects.create(name='Test Publisher')
        self.journalist = CustomUser.objects.create_user(
            username='journalist',
            password='pass',
            role='journalist',
            email='journalist@example.com',
        )
        self.article = Article.objects.create(
            title='Test Article',
            content='Content',
            author=self.journalist,
            publisher=self.publisher,
            approved=True,
        )
        self.reader.subscribed_publishers.add(self.publisher)

    def test_get_articles_for_subscribed_reader(self):
        """Readers get articles from subscribed publishers."""
        self.client.login(username='reader', password='pass')
        response = self.client.get(reverse('api_articles'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], 'Test Article')

    def test_get_articles_for_subscribed_journalist(self):
        """Test that readers get articles from subscribed journalists."""
        self.reader.subscribed_journalists.add(self.journalist)
        self.client.login(username='reader', password='pass')
        response = self.client.get(reverse('api_articles'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_unauthenticated_access_denied(self):
        """Test that unauthenticated users cannot access the API."""
        response = self.client.get(reverse('api_articles'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_only_approved_articles_returned(self):
        """Test that only approved articles are returned."""
        Article.objects.create(
            title='Unapproved',
            content='Content',
            author=self.journalist,
            publisher=self.publisher,
            approved=False,
        )
        self.client.login(username='reader', password='pass')
        response = self.client.get(reverse('api_articles'))
        self.assertEqual(len(response.data), 1)  # Only the approved one


class ModelTestCase(TestCase):
    """Test cases for models."""

    @classmethod
    def setUpTestData(cls):
        """Create the role groups with their permissions."""
        # Create groups
        article_ct = ContentType.objects.get_for_model(Article)
        newsletter_ct = ContentType.objects.get_for_model(Newsletter)
        view_article = Permission.objects.get(
            content_type=article_ct, codename='view_article'
        )
        add_article = Permission.objects.get(
            content_type=article_ct, codename='add_article'
        )
        change_article = Permission.objects.get(
            content_type=article_ct, codename='change_article'
        )
        delete_article = Permission.objects.get(
            content_type=article_ct, codename='delete_article'
        )
        view_newsletter = Permission.objects.get(
            content_type=newsletter_ct, codename='view_newsletter'
        )
        add_newsletter = Permission.objects.get(
            content_type=newsletter_ct, codename='add_newsletter'
        )
        change_newsletter = Permission.objects.get(
            content_type=newsletter_ct, codename='change_newsletter'
        )
        delete_newsletter = Permission.objects.get(
            content_type=newsletter_ct, codename='delete_newsletter'
        )

        reader_group, _ = Group.objects.get_or_create(name='Reader')
        reader_group.permissions.set([view_article, view_newsletter])

        editor_group, _ = Group.objects.get_or_create(name='Editor')
        editor_group.permissions.set(
            [
                view_article,
                change_article,
                delete_article,
                view_newsletter,
                change_newsletter,
                delete_newsletter,
            ]
        )

        journalist_group, _ = Group.objects.get_or_create(name='Journalist')
        journalist_group.permissions.set(
            [
                add_article,
                view_article,
                change_article,
                delete_article,
                add_newsletter,
                view_newsletter,
                change_newsletter,
                delete_newsletter,
            ]
        )

    def test_custom_user_creation(self):
        """Test creating a custom user."""
        user = CustomUser.objects.create_user(
            username='testuser', password='pass', role='reader'
        )
        self.assertEqual(user.role, 'reader')
        self.assertIn(user, Group.objects.get(name='Reader').user_set.all())

    def test_publisher_creation(self):
        """Test creating a publisher."""
        publisher = Publisher.objects.create(name='Test Pub')
        self.assertEqual(str(publisher), 'Test Pub')

    def test_article_creation(self):
        """Test creating an article."""
        user = CustomUser.objects.create_user(
            username='author', password='pass', role='journalist'
        )
        article = Article.objects.create(
            title='Title', content='Content', author=user, approved=True
        )
        self.assertEqual(str(article), 'Title')

    def test_newsletter_creation(self):
        """Test creating a newsletter."""
        user = CustomUser.objects.create_user(
            username='publisher', password='pass', role='journalist'
        )
        newsletter = Newsletter.objects.create(
            title='Newsletter', content='Content', author=user
        )
        self.assertEqual(str(newsletter), 'Newsletter')


class GroupSetupTestCase(TestCase):
    """Test that the role groups exist automatically after migrating."""

    def test_groups_created_by_migrate(self):
        """The three role groups exist with the right permissions."""
        expected = {
            'Reader': {'view_article', 'view_newsletter'},
            'Editor': {
                'view_article',
                'change_article',
                'delete_article',
                'view_newsletter',
                'change_newsletter',
                'delete_newsletter',
            },
            'Journalist': {
                'add_article',
                'view_article',
                'change_article',
                'delete_article',
                'add_newsletter',
                'view_newsletter',
                'change_newsletter',
                'delete_newsletter',
            },
        }
        for name, codenames in expected.items():
            group = Group.objects.get(name=name)
            actual = set(group.permissions.values_list('codename', flat=True))
            self.assertEqual(actual, codenames)


class RegistrationTestCase(TestCase):
    """Test the login page's Register button and the registration page."""

    def test_login_page_has_register_button(self):
        """The login page and the menu link to registration.

        Both are plain links, so they work even if scripts are blocked.
        """
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        register_url = reverse('register')
        self.assertContains(
            response,
            f'<a href="{register_url}" '
            'class="btn btn-outline-dark">Register</a>',
            html=True,
        )
        self.assertContains(
            response,
            f'<a class="nav-link" href="{register_url}">Register</a>',
            html=True,
        )
        self.assertNotContains(response, 'onclick')

    def test_first_visit_reaches_register(self):
        """A first visit leads to the login page, which offers Register."""
        response = self.client.get('/', follow=True)
        self.assertEqual(response.request['PATH_INFO'], reverse('login'))
        self.assertContains(response, reverse('register'))

    def test_register_then_login_then_use_app(self):
        """A new journalist registers, logs back in and submits an article."""
        password = 'Fresh-pass-2026!'
        response = self.client.post(
            reverse('register'),
            {
                'username': 'newbie',
                'email': 'newbie@example.com',
                'role': 'journalist',
                'password1': password,
                'password2': password,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.client.logout()
        self.assertTrue(
            self.client.login(username='newbie', password=password)
        )
        response = self.client.post(
            reverse('create_article'),
            {
                'title': 'Hello',
                'content': 'First post',
                'publisher': '',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            Article.objects.filter(
                title='Hello', author__username='newbie'
            ).exists()
        )

    def test_register_page_loads(self):
        """The registration page shows the sign-up form."""
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="role"')

    def test_register_each_role(self):
        """
        Registering works for every role.

        The user lands in the right group, is logged in and can open the
        article list.
        """
        for role in ('reader', 'journalist', 'editor'):
            username = f'new_{role}'
            response = self.client.post(
                reverse('register'),
                {
                    'username': username,
                    'email': f'{username}@example.com',
                    'role': role,
                    'password1': 'Str0ng-pass-123',
                    'password2': 'Str0ng-pass-123',
                },
            )
            self.assertRedirects(response, reverse('article_list'))
            user = CustomUser.objects.get(username=username)
            self.assertEqual(user.role, role)
            self.assertTrue(
                user.groups.filter(name=role.capitalize()).exists()
            )
            self.assertEqual(
                self.client.get(reverse('article_list')).status_code, 200
            )
            self.client.logout()

    def test_journalist_can_open_create_article(self):
        """A newly registered journalist has permission to write articles."""
        self.client.post(
            reverse('register'),
            {
                'username': 'writer',
                'email': 'writer@example.com',
                'role': 'journalist',
                'password1': 'Str0ng-pass-123',
                'password2': 'Str0ng-pass-123',
            },
        )
        self.assertEqual(
            self.client.get(reverse('create_article')).status_code, 200
        )

    def test_duplicate_email_rejected(self):
        """Two accounts can't share an email address."""
        CustomUser.objects.create_user(
            username='first', email='same@example.com', password='x'
        )
        response = self.client.post(
            reverse('register'),
            {
                'username': 'second',
                'email': 'SAME@example.com',
                'role': 'reader',
                'password1': 'Str0ng-pass-123',
                'password2': 'Str0ng-pass-123',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username='second').exists())

    def test_password_mismatch_rejected(self):
        """Mismatched passwords show the form again without creating a user."""
        response = self.client.post(
            reverse('register'),
            {
                'username': 'oops',
                'email': 'oops@example.com',
                'role': 'reader',
                'password1': 'Str0ng-pass-123',
                'password2': 'different-pass-9',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username='oops').exists())


class ApprovalEmailTestCase(TestCase):
    """Test that approving an article emails the right subscribers."""

    def test_publisher_and_journalist_subscribers_emailed(self):
        """Publisher and journalist subscribers get the email."""
        journalist = CustomUser.objects.create_user(
            username='jo',
            password='x',
            role='journalist',
            email='jo@example.com',
        )
        publisher = Publisher.objects.create(name='Daily')
        follows_publisher = CustomUser.objects.create_user(
            username='r1', password='x', role='reader', email='r1@example.com'
        )
        follows_journalist = CustomUser.objects.create_user(
            username='r2', password='x', role='reader', email='r2@example.com'
        )
        CustomUser.objects.create_user(
            username='r3', password='x', role='reader', email='r3@example.com'
        )
        follows_publisher.subscribed_publishers.add(publisher)
        follows_journalist.subscribed_journalists.add(journalist)

        article = Article.objects.create(
            title='Big news',
            content='Body',
            author=journalist,
            publisher=publisher,
        )
        article.approved = True
        with self.captureOnCommitCallbacks(execute=True):
            article.save()

        # One private email per subscriber; the non-subscriber gets nothing.
        recipients = sorted(message.to[0] for message in mail.outbox)
        self.assertEqual(recipients, ['r1@example.com', 'r2@example.com'])


# ---------------------------------------------------------------------------
# Tests for the added features
# ---------------------------------------------------------------------------
PASSWORD = 'Str0ng-pass-123'

X_LIVE = dict(
    X_ENABLED=True,
    X_DRY_RUN=False,
    X_API_KEY='k',
    X_API_SECRET='s',
    X_ACCESS_TOKEN='t',
    X_ACCESS_TOKEN_SECRET='ts',
)


def make_user(username, role):
    """Create a user with ``role`` and the shared test password."""
    return CustomUser.objects.create_user(
        username=username,
        email=f'{username}@example.com',
        password=PASSWORD,
        role=role,
    )


class NewsDataMixin:
    """
    Shared test data for the feature tests.

    A publisher, an editor, two journalists, two readers and a mix of
    approved and pending articles.
    """

    def setUp(self):
        """Create the users, publisher and articles."""
        super().setUp()
        self.editor = make_user('ella', 'editor')
        self.journalist = make_user('jordan', 'journalist')
        self.other_journalist = make_user('sam', 'journalist')
        self.reader = make_user('rita', 'reader')
        self.other_reader = make_user('ben', 'reader')
        self.publisher = Publisher.objects.create(name='Tech Tribune')
        self.publisher.editors.add(self.editor)
        self.publisher.journalists.add(self.journalist)
        self.live = Article.objects.create(
            title='Live story',
            content='Body',
            author=self.journalist,
            publisher=self.publisher,
            approved=True,
        )
        self.pending = Article.objects.create(
            title='Pending story',
            content='Body',
            author=self.journalist,
            publisher=self.publisher,
        )
        self.indie = Article.objects.create(
            title='Indie story',
            content='Body',
            author=self.other_journalist,
            approved=True,
        )


class ApprovalTransitionTestCase(NewsDataMixin, TestCase):
    """Approval sends email and posts to X exactly once."""

    def approve(self, article):
        """Approve ``article`` and run the on-commit notifications."""
        article.approved = True
        with self.captureOnCommitCallbacks(execute=True):
            article.save()

    @override_settings(**X_LIVE)
    @mock.patch('news.x_client.requests.post')
    def test_approval_posts_to_x_with_requests(self, post):
        """Approving calls X's API with requests and an OAuth1 signer."""
        post.return_value = mock.Mock(status_code=201, text='{}')
        post.return_value.json.return_value = {'data': {'id': '1'}}
        self.approve(self.pending)
        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], X_POST_URL)
        self.assertIn('Pending story', kwargs['json']['text'])
        self.assertIsNotNone(kwargs['auth'])

    @override_settings(**X_LIVE)
    @mock.patch('news.x_client.requests.post')
    def test_editing_approved_article_does_not_resend(self, post):
        """Saving an already approved article sends nothing again."""
        post.return_value = mock.Mock(status_code=201, text='{}')
        self.reader.subscribed_publishers.add(self.publisher)
        self.approve(self.pending)
        mail.outbox.clear()
        post.reset_mock()
        self.pending.title = 'Corrected title'
        with self.captureOnCommitCallbacks(execute=True):
            self.pending.save()
        self.assertEqual(mail.outbox, [])
        post.assert_not_called()

    @override_settings(**X_LIVE)
    @mock.patch('news.x_client.requests.post')
    def test_x_outage_keeps_approval_and_email(self, post):
        """
        An X outage is logged and doesn't undo anything.

        The article stays approved and subscribers are still emailed.
        """
        post.side_effect = requests.ConnectionError('down')
        self.reader.subscribed_publishers.add(self.publisher)
        with self.assertLogs('news.notifications', 'ERROR'):
            self.approve(self.pending)
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.approved)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(X_ENABLED=True, X_DRY_RUN=True)
    @mock.patch('news.x_client.requests.post')
    def test_dry_run_does_not_call_x(self, post):
        """Dry-run mode only logs the post."""
        with self.assertLogs('news.x_client', 'INFO'):
            result = post_to_x('hello')
        self.assertTrue(result['dry_run'])
        post.assert_not_called()

    def test_post_text_fits_280_characters(self):
        """Long articles are trimmed so the post fits X's limit."""
        self.live.content = 'word ' * 200
        text = build_article_post(self.live)
        self.assertIn('…', text)
        self.assertLessEqual(weighted_length(text), 280)

    def test_post_length_counted_like_x(self):
        """Wide characters count as 2 and links as at least 23."""
        self.assertEqual(weighted_length('abc'), 3)
        self.assertEqual(weighted_length('…'), 2)
        self.assertEqual(weighted_length('新聞'), 4)
        self.assertEqual(weighted_length('see bbc.com'), 27)
        self.live.title = '新聞' * 100
        self.live.content = '😀 booking.com ' * 60
        text = build_article_post(self.live)
        self.assertLessEqual(weighted_length(text), 280)
        self.assertTrue(text.endswith('By jordan for Tech Tribune'))

    def test_newsletter_emailed_to_followers(self):
        """A new newsletter is emailed to readers who follow its author."""
        self.reader.subscribed_journalists.add(self.other_journalist)
        with self.captureOnCommitCallbacks(execute=True):
            Newsletter.objects.create(
                title='Monthly', content='Hi', author=self.other_journalist
            )
        self.assertEqual([m.to for m in mail.outbox], [[self.reader.email]])


@override_settings(X_ENABLED=False)
class WebAccessTestCase(NewsDataMixin, TestCase):
    """Pages, subscriptions and access control on the website."""

    def test_pages_open_only_for_their_role(self):
        """Each role can open its own pages and no others."""
        everyone = [
            reverse('article_list'),
            reverse('newsletter_list'),
            reverse('article_detail', args=[self.live.id]),
        ]
        publishers = [
            reverse('publisher_list'),
            reverse('publisher_detail', args=[self.publisher.id]),
        ]
        journalists = [
            reverse('journalist_list'),
            reverse('journalist_detail', args=[self.journalist.id]),
        ]
        create = [reverse('create_publisher')]
        write = [
            reverse('my_articles'),
            reverse('create_article'),
            reverse('create_newsletter'),
        ]
        pages = everyone + publishers + journalists + create + write
        allowed = {
            self.reader: everyone + publishers + journalists,
            self.editor: everyone + publishers + create,
            self.journalist: everyone + write,
        }
        for user, urls in allowed.items():
            self.client.force_login(user)
            for url in pages:
                with self.subTest(user=user.username, url=url):
                    status_code = self.client.get(url).status_code
                    if url in urls:
                        self.assertEqual(status_code, 200)
                    else:
                        self.assertIn(status_code, (302, 403))

    def test_menu_matches_role(self):
        """The navigation bar only offers what the role can use."""
        menus = {
            self.reader: ['Articles', 'My feed', 'Publishers', 'Journalists'],
            self.editor: ['Review queue', 'Publishers'],
            self.journalist: ['Articles', 'My work'],
        }
        for user, items in menus.items():
            self.client.force_login(user)
            page = self.client.get(reverse('newsletter_list'))
            found = re.findall(
                r'class="nav-link" href="[^"]*">([^<]+)<',
                page.content.decode(),
            )
            with self.subTest(user=user.username):
                self.assertCountEqual(found, items + ['Newsletters'])

    def test_reader_subscribes_and_sees_feed(self):
        """Subscribing to a publisher puts its articles in the feed."""
        self.client.force_login(self.reader)
        self.client.post(
            reverse('toggle_publisher_subscription', args=[self.publisher.id])
        )
        response = self.client.get(reverse('feed'))
        self.assertContains(response, 'Live story')
        self.assertNotContains(response, 'Pending story')
        self.assertNotContains(response, 'Indie story')
        self.client.post(
            reverse('toggle_publisher_subscription', args=[self.publisher.id])
        )
        self.assertFalse(self.reader.subscribed_publishers.exists())

    def test_reader_subscribes_to_journalist(self):
        """Following a journalist adds their articles to the feed."""
        self.client.force_login(self.reader)
        self.client.post(
            reverse(
                'toggle_journalist_subscription',
                args=[self.other_journalist.id],
            )
        )
        self.assertContains(self.client.get(reverse('feed')), 'Indie story')

    def test_only_readers_subscribe(self):
        """Journalists are turned away from subscribing."""
        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse('toggle_publisher_subscription', args=[self.publisher.id])
        )
        self.assertRedirects(response, reverse('article_list'))
        self.assertFalse(self.journalist.subscribed_publishers.exists())

    def test_offsite_next_ignored(self):
        """A ``next`` URL pointing to another site is ignored."""
        self.client.force_login(self.reader)
        response = self.client.post(
            reverse('toggle_publisher_subscription', args=[self.publisher.id]),
            {'next': 'https://evil.example/'},
        )
        self.assertRedirects(
            response, reverse('publisher_detail', args=[self.publisher.id])
        )

    def test_journalist_cannot_approve(self):
        """Journalists can change articles but can't approve them."""
        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse('approve_article', args=[self.pending.id])
        )
        self.assertEqual(response.status_code, 403)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.approved)

    def test_editor_approves_via_page(self):
        """Editors approve through the confirmation page's POST."""
        self.client.force_login(self.editor)
        url = reverse('approve_article', args=[self.pending.id])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url)
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.approved)

    def test_pending_article_hidden_from_readers(self):
        """Readers get 403 for an article that isn't approved."""
        self.client.force_login(self.reader)
        url = reverse('article_detail', args=[self.pending.id])
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_journalist_edit_rules(self):
        """Journalists edit their own pending articles only."""
        self.client.force_login(self.journalist)
        ok = reverse('edit_article', args=[self.pending.id])
        approved = reverse('edit_article', args=[self.live.id])
        other = reverse('edit_article', args=[self.indie.id])
        self.assertEqual(self.client.get(ok).status_code, 200)
        self.assertEqual(self.client.get(approved).status_code, 403)
        self.assertEqual(self.client.get(other).status_code, 403)

    def test_journalist_publisher_choices_limited(self):
        """Journalists can only submit for publishers they belong to."""
        other = Publisher.objects.create(name='Other Daily')
        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse('create_article'),
            {'title': 'Sneaky', 'content': 'x', 'publisher': other.id},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Article.objects.filter(title='Sneaky').exists())

    def test_independent_article_recorded_on_journalist(self):
        """An article without a publisher is added to independent_articles."""
        self.client.force_login(self.journalist)
        self.client.post(
            reverse('create_article'),
            {'title': 'Solo', 'content': 'x', 'publisher': ''},
        )
        article = Article.objects.get(title='Solo')
        self.assertIn(article, self.journalist.independent_articles.all())
        self.assertFalse(article.approved)

    def test_editor_and_author_can_delete(self):
        """The author or an editor can delete; other readers cannot."""
        self.client.force_login(self.reader)
        url = reverse('delete_article', args=[self.live.id])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.editor)
        self.client.post(url)
        self.assertFalse(Article.objects.filter(id=self.live.id).exists())

    def test_only_editors_create_publishers(self):
        """Readers and journalists can't create a publisher."""
        for user in (self.reader, self.journalist):
            self.client.force_login(user)
            response = self.client.post(
                reverse('create_publisher'),
                {'name': 'Rogue Times', 'editors': [self.editor.id]},
            )
            with self.subTest(user=user.username):
                self.assertRedirects(response, reverse('article_list'))
                self.assertFalse(
                    Publisher.objects.filter(name='Rogue Times').exists()
                )

    def test_password_reset_email(self):
        """The password reset form emails a reset link."""
        self.client.post(
            reverse('password_reset'), {'email': self.reader.email}
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('/reset/', mail.outbox[0].body)


@override_settings(X_ENABLED=False)
class ApiClientTestCase(NewsDataMixin, APITestCase):
    """The REST API used as a third-party client would use it."""

    def setUp(self):
        """Create the data and an API client with a reader token."""
        super().setUp()
        self.api = APIClient()
        response = self.api.post(
            reverse('api_token'), {'username': 'rita', 'password': PASSWORD}
        )
        self.assertEqual(response.status_code, 200)
        self.api.credentials(
            HTTP_AUTHORIZATION=f"Token {response.data['token']}"
        )

    def titles(self, response):
        """Return the sorted titles in a list response."""
        return sorted(item['title'] for item in response.data)

    def test_token_feed_follows_subscriptions(self):
        """With a token, the client gets only its subscriptions."""
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))), []
        )
        self.reader.subscribed_publishers.add(self.publisher)
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))), ['Live story']
        )
        self.reader.subscribed_journalists.add(self.other_journalist)
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))),
            ['Indie story', 'Live story'],
        )

    def test_bad_token_and_bad_password(self):
        """A wrong password gets no token, and a fake token is refused."""
        response = APIClient().post(
            reverse('api_token'), {'username': 'rita', 'password': 'wrong'}
        )
        self.assertEqual(response.status_code, 400)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION='Token fake')
        self.assertIn(
            client.get(reverse('api_articles')).status_code, (401, 403)
        )

    def test_xml_format(self):
        """The feed can be requested as XML."""
        self.reader.subscribed_publishers.add(self.publisher)
        response = self.api.get(
            reverse('api_articles'), HTTP_ACCEPT='application/xml'
        )
        self.assertIn('application/xml', response['Content-Type'])
        self.assertIn(b'<title>Live story</title>', response.content)

    def test_subscribe_through_api(self):
        """POST subscribes, DELETE unsubscribes, and the feed follows."""
        url = reverse('api_publisher_subscribe', args=[self.publisher.id])
        self.assertEqual(self.api.post(url).status_code, 201)
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))), ['Live story']
        )
        self.assertEqual(self.api.delete(url).status_code, 204)
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))), []
        )
        url = reverse(
            'api_journalist_subscribe', args=[self.other_journalist.id]
        )
        self.assertEqual(self.api.post(url).status_code, 201)
        self.assertEqual(
            self.titles(self.api.get(reverse('api_articles'))), ['Indie story']
        )

    def test_article_detail_and_pending_hidden(self):
        """Approved articles are readable; pending ones are refused."""
        ok = self.api.get(reverse('api_article_detail', args=[self.live.id]))
        self.assertEqual(ok.data['author_username'], 'jordan')
        self.assertEqual(ok.data['publisher_name'], 'Tech Tribune')
        hidden = self.api.get(
            reverse('api_article_detail', args=[self.pending.id])
        )
        self.assertEqual(hidden.status_code, 403)

    def test_publisher_and_journalist_endpoints(self):
        """List publishers and journalists, and their approved articles."""
        self.assertEqual(
            self.api.get(reverse('api_publishers')).data[0]['name'],
            'Tech Tribune',
        )
        response = self.api.get(
            reverse('api_publisher_articles', args=[self.publisher.id])
        )
        self.assertEqual(self.titles(response), ['Live story'])
        response = self.api.get(
            reverse('api_journalist_articles', args=[self.journalist.id])
        )
        self.assertEqual(self.titles(response), ['Live story'])
        names = [
            j['username']
            for j in self.api.get(reverse('api_journalists')).data
        ]
        self.assertEqual(names, ['jordan', 'sam'])
        self.assertNotIn(
            'email', self.api.get(reverse('api_journalists')).data[0]
        )

    def test_subscribed_newsletters(self):
        """Readers receive newsletters from journalists they follow."""
        Newsletter.objects.create(
            title='Sam weekly', content='x', author=self.other_journalist
        )
        self.assertEqual(self.api.get(reverse('api_newsletters')).data, [])
        self.reader.subscribed_journalists.add(self.other_journalist)
        response = self.api.get(reverse('api_newsletters'))
        self.assertEqual(self.titles(response), ['Sam weekly'])

    def test_only_readers_subscribe_via_api(self):
        """Journalists get 403 when subscribing through the API."""
        client = APIClient()
        client.force_authenticate(self.journalist)
        url = reverse('api_publisher_subscribe', args=[self.publisher.id])
        self.assertEqual(client.post(url).status_code, 403)


class RoleFieldsTestCase(NewsDataMixin, TestCase):
    """Each role only keeps the fields that belong to it."""

    def test_reader_fields_emptied_for_other_roles(self):
        """Becoming a journalist or an editor removes subscriptions."""
        for user, role in (
            (self.reader, 'journalist'),
            (self.other_reader, 'editor'),
        ):
            with self.subTest(role=role):
                user.subscribed_publishers.add(self.publisher)
                user.subscribed_journalists.add(self.journalist)
                user.role = role
                user.save()
                self.assertFalse(user.subscribed_publishers.exists())
                self.assertFalse(user.subscribed_journalists.exists())
                self.assertEqual(
                    [group.name for group in user.groups.all()],
                    [role.capitalize()],
                )

    def test_journalist_fields_emptied_for_other_roles(self):
        """Becoming an editor removes independent work and staff links."""
        self.assertIn(
            self.indie, self.other_journalist.independent_articles.all()
        )
        self.journalist.role = 'editor'
        self.journalist.save()
        self.other_journalist.role = 'editor'
        self.other_journalist.save()
        self.assertFalse(self.other_journalist.independent_articles.exists())
        self.assertFalse(self.publisher.journalists.exists())

    def test_login_keeps_subscriptions(self):
        """Logging in saves the user but changes no subscriptions."""
        self.reader.subscribed_publishers.add(self.publisher)
        self.client.login(username='rita', password=PASSWORD)
        self.assertTrue(self.reader.subscribed_publishers.exists())

    def test_independent_record_follows_publisher(self):
        """Moving an article to a publisher ends its independence."""
        self.indie.publisher = self.publisher
        self.indie.save()
        self.assertFalse(self.other_journalist.independent_articles.exists())


class PublicationDateTestCase(NewsDataMixin, TestCase):
    """The publication date is the approval date."""

    def test_date_set_on_approval_only(self):
        """Pending articles have no date; later edits don't change it."""
        self.assertIsNone(self.pending.published_date)
        self.pending.approved = True
        self.pending.save()
        published = self.pending.published_date
        self.assertGreater(published, self.pending.created_at)
        self.pending.title = 'Corrected'
        self.pending.save()
        self.assertEqual(self.pending.published_date, published)

    def test_newly_approved_article_tops_the_list(self):
        """An older submission approved last is listed first."""
        self.pending.approved = True
        self.pending.save()
        self.client.force_login(self.reader)
        page = self.client.get(reverse('article_list')).context['articles']
        self.assertEqual(page[0], self.pending)


@override_settings(X_ENABLED=False)
class DeliveryTestCase(NewsDataMixin, TransactionTestCase):
    """
    Emails reach everyone and the editor sees the true outcome.

    A TransactionTestCase really commits, so the on-commit notifications
    run during the request, exactly as they do on the live site.
    """

    def setUp(self):
        """Subscribe both readers to the publisher."""
        super().setUp()
        self.reader.subscribed_publishers.add(self.publisher)
        self.other_reader.subscribed_publishers.add(self.publisher)

    def approve_on_site(self):
        """Approve the pending article as the editor; return messages."""
        self.client.force_login(self.editor)
        response = self.client.post(
            reverse('approve_article', args=[self.pending.id])
        )
        return ' '.join(str(m) for m in get_messages(response.wsgi_request))

    def test_email_contains_whole_article(self):
        """Subscribers receive the full text, not an extract."""
        self.pending.content = 'word ' * 300 + 'THE END'
        self.pending.save()
        self.approve_on_site()
        self.assertIn('THE END', mail.outbox[0].body)

    def test_one_bad_address_does_not_stop_the_rest(self):
        """A refused recipient is logged; the others get their email."""
        with (
            mock.patch(
                'news.notifications.EmailMessage.send',
                side_effect=[SMTPRecipientsRefused({}), 1],
            ),
            self.assertLogs('news.notifications', 'ERROR'),
        ):
            text = self.approve_on_site()
        self.assertIn('Subscribers emailed: 1.', text)
        self.assertIn('emails failed: 1', text)

    def test_mail_server_down_keeps_approval(self):
        """If the mail server is unreachable, the approval still stands."""
        with (
            mock.patch('news.notifications.get_connection') as connect,
            self.assertLogs('news.notifications', 'ERROR'),
        ):
            connect.return_value.open.side_effect = ConnectionRefusedError
            text = self.approve_on_site()
        self.pending.refresh_from_db()
        self.assertTrue(self.pending.approved)
        self.assertIn('emails failed: 2', text)

    def test_message_does_not_claim_x_when_off(self):
        """With X off, the editor isn't told the article was shared."""
        text = self.approve_on_site()
        self.assertIn('Subscribers emailed: 2.', text)
        self.assertIn('switched off', text)

    @override_settings(**X_LIVE)
    @mock.patch('news.x_client.requests.post')
    def test_message_reports_x_outcome(self, post):
        """A rejected X post is reported to the editor as failed."""
        post.return_value = mock.Mock(status_code=403, text='Forbidden')
        with self.assertLogs('news.notifications', 'ERROR'):
            text = self.approve_on_site()
        self.assertIn('Sharing on X failed.', text)

    @override_settings(**X_LIVE)
    @mock.patch('news.x_client.requests.post')
    def test_message_confirms_x_post(self, post):
        """A successful X post is confirmed to the editor."""
        post.return_value = mock.Mock(status_code=201)
        post.return_value.json.return_value = {'data': {'id': '1'}}
        self.assertIn('Shared on X.', self.approve_on_site())


@override_settings(X_ENABLED=False)
class PublisherWorkTestCase(NewsDataMixin, TestCase):
    """Publication newsletters, staff and editing publisher content."""

    def test_publication_newsletter_reaches_its_subscribers(self):
        """A publisher's newsletter is emailed to and shown in the feed."""
        self.reader.subscribed_publishers.add(self.publisher)
        self.client.force_login(self.journalist)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse('create_newsletter'),
                {
                    'title': 'Tribune weekly',
                    'content': 'Hello',
                    'publisher': self.publisher.id,
                },
            )
        self.assertEqual([m.to for m in mail.outbox], [[self.reader.email]])
        self.assertFalse(self.journalist.independent_newsletters.exists())
        self.client.force_login(self.reader)
        self.assertContains(self.client.get(reverse('feed')), 'Tribune weekly')
        api = APIClient()
        api.force_authenticate(self.reader)
        data = api.get(reverse('api_newsletters')).data
        self.assertEqual(data[0]['publisher_name'], 'Tech Tribune')

    def test_newsletter_ownership(self):
        """Only the author and editors change or delete a newsletter."""
        newsletter = Newsletter.objects.create(
            title='Mine', content='x', author=self.journalist
        )
        edit = reverse('edit_newsletter', args=[newsletter.id])
        delete = reverse('delete_newsletter', args=[newsletter.id])
        for user, expected in (
            (self.reader, 403),
            (self.other_journalist, 403),
            (self.journalist, 200),
            (self.editor, 200),
        ):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(edit).status_code, expected)
                self.assertEqual(self.client.get(delete).status_code, expected)

    def test_edit_keeps_publisher_the_author_left(self):
        """Editing keeps the publisher after its author leaves the staff."""
        self.publisher.journalists.clear()
        self.client.force_login(self.editor)
        url = reverse('edit_article', args=[self.pending.id])
        self.assertContains(self.client.get(url), 'selected>Tech Tribune')

    def test_editor_manages_staff(self):
        """A publisher's editor can add a journalist to it."""
        self.client.force_login(self.editor)
        url = reverse('edit_publisher_staff', args=[self.publisher.id])
        self.client.post(
            url,
            {
                'editors': [self.editor.id],
                'journalists': [self.journalist.id, self.other_journalist.id],
            },
        )
        self.assertEqual(self.publisher.journalists.count(), 2)
        self.client.post(url, {'journalists': [self.journalist.id]})
        self.assertEqual(self.publisher.editors.count(), 1)

    def test_only_own_editors_manage_staff(self):
        """Editors of other publishers and journalists are refused."""
        url = reverse('edit_publisher_staff', args=[self.publisher.id])
        for user, expected in (
            (make_user('eve', 'editor'), 403),
            (self.journalist, 302),
            (self.reader, 302),
        ):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(url).status_code, expected)

    def test_editor_takes_on_publisher_without_editors(self):
        """Any editor can assign themselves if a publisher has no editor."""
        publisher = Publisher.objects.create(name='Orphan Post')
        self.client.force_login(self.editor)
        self.client.post(
            reverse('edit_publisher_staff', args=[publisher.id]),
            {'editors': [self.editor.id]},
        )
        self.assertIn(self.editor, publisher.editors.all())

    def test_new_publisher_is_ready_for_its_journalist(self):
        """
        An editor creates a publisher and a journalist writes for it.

        The journalist only sees the publishers they were assigned to.
        """
        self.client.force_login(self.editor)
        page = self.client.get(reverse('create_publisher'))
        self.assertContains(page, 'sam')
        self.client.post(
            reverse('create_publisher'),
            {
                'name': 'Morning Post',
                'editors': [self.editor.id],
                'journalists': [self.other_journalist.id],
            },
        )
        publisher = Publisher.objects.get(name='Morning Post')
        self.assertIn(self.editor, publisher.editors.all())
        self.assertIn(self.other_journalist, publisher.journalists.all())

        self.client.force_login(self.other_journalist)
        for name in ('create_article', 'create_newsletter'):
            with self.subTest(page=name):
                page = self.client.get(reverse(name))
                self.assertContains(page, 'Morning Post')
                self.assertNotContains(page, 'Tech Tribune')
        self.client.post(
            reverse('create_article'),
            {'title': 'First', 'content': 'x', 'publisher': publisher.id},
        )
        self.client.force_login(self.editor)
        self.assertContains(self.client.get(reverse('article_list')), 'First')

    def test_editor_of_another_publisher_is_refused(self):
        """Editors only handle their publishers' and independent work."""
        eve = make_user('eve', 'editor')
        solo = Article.objects.create(
            title='Solo pending', content='x', author=self.other_journalist
        )
        self.client.force_login(eve)
        queue = self.client.get(reverse('article_list'))
        self.assertContains(queue, 'Solo pending')
        self.assertNotContains(queue, 'Pending story')
        for name in ('approve_article', 'edit_article', 'delete_article'):
            with self.subTest(page=name):
                refused = reverse(name, args=[self.pending.id])
                self.assertEqual(self.client.post(refused).status_code, 403)
                allowed = reverse(name, args=[solo.id])
                self.assertEqual(self.client.get(allowed).status_code, 200)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.approved)

    def test_editor_finds_approved_articles(self):
        """The Approved tab lists published articles the editor oversees."""
        self.client.force_login(self.editor)
        page = self.client.get(reverse('article_list'), {'status': 'approved'})
        self.assertContains(page, 'Live story')
        self.assertNotContains(page, 'Pending story')


class SeedDemoTestCase(TestCase):
    """The demo data is for testing only."""

    def test_refused_unless_debug(self):
        """With DEBUG off, no accounts with a public password are made."""
        with self.assertRaises(CommandError):
            call_command('seed_demo')
        self.assertFalse(CustomUser.objects.exists())

    @override_settings(DEBUG=True)
    def test_creates_accounts_while_developing(self):
        """With DEBUG on, every demo account is created."""
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(CustomUser.objects.count(), 5)


class EdgeCaseTestCase(NewsDataMixin, TestCase):
    """Role changes, restored backups, odd titles and honest messages."""

    def test_former_journalist_has_no_broken_links_or_followers(self):
        """After a role change, readers aren't sent to a missing page."""
        self.reader.subscribed_journalists.add(self.other_journalist)
        self.other_journalist.role = 'editor'
        self.other_journalist.save()
        self.assertFalse(self.reader.subscribed_journalists.exists())
        self.client.force_login(self.reader)
        link = reverse('journalist_detail', args=[self.other_journalist.pk])
        for url in (self.indie.get_absolute_url(), reverse('article_list')):
            self.assertNotContains(self.client.get(url), link)

    def test_restoring_a_backup_sends_nothing(self):
        """Loading saved articles keeps their dates and emails nobody."""
        self.reader.subscribed_journalists.add(self.journalist)
        date = self.live.published_date
        saved = serializers.serialize('json', [self.live])
        self.live.delete()
        with self.captureOnCommitCallbacks(execute=True):
            for item in serializers.deserialize('json', saved):
                item.save()
        self.assertEqual(mail.outbox, [])
        restored = Article.objects.get(title='Live story')
        # A JSON backup keeps milliseconds, not microseconds.
        self.assertLess(abs(restored.published_date - date).seconds, 1)

    def test_line_break_in_title_still_emails(self):
        """A line break in a title doesn't stop the email."""
        self.reader.subscribed_journalists.add(self.journalist)
        with self.captureOnCommitCallbacks(execute=True):
            Newsletter.objects.create(
                title='Two\nlines', content='Body', author=self.journalist
            )
        self.assertEqual(mail.outbox[0].subject, 'Newsletter: Two lines')

    def test_logged_in_user_skips_login_page(self):
        """Opening the login page while logged in goes to the articles."""
        self.client.force_login(self.reader)
        self.assertRedirects(
            self.client.get(reverse('login')), reverse('home')
        )


class NewsletterDeliveryTestCase(NewsDataMixin, TransactionTestCase):
    """The journalist is told how many newsletter emails were sent."""

    def setUp(self):
        """Give the journalist a subscriber, then log in as them."""
        super().setUp()
        self.reader.subscribed_journalists.add(self.journalist)
        self.client.force_login(self.journalist)

    def publish(self):
        """Publish a newsletter on the website and return the next page."""
        return self.client.post(
            reverse('create_newsletter'),
            {'title': 'Weekly', 'content': 'Body'},
            follow=True,
        )

    def test_message_counts_emails(self):
        """The message gives the number of subscribers emailed."""
        self.assertContains(self.publish(), 'Subscribers emailed: 1.')

    @mock.patch('news.notifications.EmailMessage.send', side_effect=OSError)
    def test_message_admits_failure(self, send):
        """If the email fails, the message says so."""
        with self.assertLogs('news.notifications', 'ERROR'):
            response = self.publish()
        self.assertContains(response, 'Subscribers emailed: 0.')
        self.assertContains(response, 'Emails that could not be sent: 1.')
