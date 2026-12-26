"""
Database models for the news app.

Users with roles, publishers, articles and newsletters.
"""

from django.db import models
from django.contrib.auth.models import AbstractUser, Group
from django.urls import reverse


class CustomUser(AbstractUser):
    """
    Custom user model extending AbstractUser with a role.

    Attributes:
        role (str): User's role - 'reader', 'editor', or 'journalist'
        subscribed_publishers (ManyToMany): Publishers the user is
            subscribed to (for readers)
        subscribed_journalists (ManyToMany): Journalists the user is
            subscribed to (for readers)
        independent_articles (ManyToMany): Articles published
            independently (for journalists)
        independent_newsletters (ManyToMany): Newsletters published
            independently (for journalists)
    """

    ROLE_CHOICES = [
        ('reader', 'Reader'),
        ('editor', 'Editor'),
        ('journalist', 'Journalist'),
    ]
    role = models.CharField(
        max_length=20, choices=ROLE_CHOICES, default='reader'
    )

    # For readers
    subscribed_publishers = models.ManyToManyField(
        'Publisher', blank=True, related_name='subscribers'
    )
    subscribed_journalists = models.ManyToManyField(
        'self',
        blank=True,
        related_name='journalist_subscribers',
        symmetrical=False,
    )

    # For journalists
    independent_articles = models.ManyToManyField(
        'Article', blank=True, related_name='independent_authors'
    )
    independent_newsletters = models.ManyToManyField(
        'Newsletter', blank=True, related_name='independent_authors'
    )

    @property
    def is_reader(self):
        """Return True if the user's role is reader."""
        return self.role == 'reader'

    @property
    def is_journalist(self):
        """Return True if the user's role is journalist."""
        return self.role == 'journalist'

    @property
    def is_editor(self):
        """Return True if the user's role is editor."""
        return self.role == 'editor'

    def save(self, *args, **kwargs):
        """
        Save the user, then apply the rules of their role.

        Saves that don't touch the role (such as the login timestamp) skip
        the extra work.
        """
        super().save(*args, **kwargs)
        update_fields = kwargs.get('update_fields')
        if update_fields is None or 'role' in update_fields:
            self.apply_role()

    def apply_role(self):
        """
        Put the user in their role's group and empty other roles' fields.

        A many-to-many field can't hold a literal ``None``; having no
        linked rows is its equivalent, so ``clear()`` is used. Editors
        have neither the reader fields nor the journalist fields. Someone
        who stops being a journalist also loses their followers.
        """
        group_name = self.role.capitalize()
        try:
            group = Group.objects.get(name=group_name)
            self.groups.set([group])
        except Group.DoesNotExist:
            pass  # setup_groups() creates the groups after migrate
        if not self.is_reader:
            self.subscribed_publishers.clear()
            self.subscribed_journalists.clear()
        if not self.is_journalist:
            self.independent_articles.clear()
            self.independent_newsletters.clear()
            self.publisher_journalists.clear()
            self.journalist_subscribers.clear()
        if not self.is_editor:
            self.publisher_editors.clear()


class Publisher(models.Model):
    """
    Model representing a news publisher.

    Attributes:
        name (str): Name of the publisher
        editors (ManyToMany): Editors associated with this publisher
        journalists (ManyToMany): Journalists associated with this publisher
    """

    name = models.CharField(max_length=100)
    editors = models.ManyToManyField(
        CustomUser,
        blank=True,
        related_name='publisher_editors',
        limit_choices_to={'role': 'editor'},
    )
    journalists = models.ManyToManyField(
        CustomUser,
        blank=True,
        related_name='publisher_journalists',
        limit_choices_to={'role': 'journalist'},
    )

    def __str__(self):
        """Return the publisher's name."""
        return self.name

    def get_absolute_url(self):
        """Return the URL of the publisher's page."""
        return reverse('publisher_detail', args=[self.pk])


class Article(models.Model):
    """
    Model representing a news article.

    Attributes:
        title (str): Article title
        content (str): Article content
        author (ForeignKey): Author of the article
        publisher (ForeignKey): Publisher (optional for independent articles)
        approved (bool): Whether the article is approved for publication
        created_at (datetime): When the journalist submitted the article
        published_date (datetime): When it was approved; empty while pending
    """

    title = models.CharField(max_length=200)
    content = models.TextField()
    author = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='articles'
    )
    publisher = models.ForeignKey(
        Publisher, on_delete=models.CASCADE, null=True, blank=True
    )
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    published_date = models.DateTimeField(
        null=True, blank=True, editable=False
    )

    def __str__(self):
        """Return the article title."""
        return self.title

    def get_absolute_url(self):
        """Return the URL of the article's page."""
        return reverse('article_detail', args=[self.pk])


class Newsletter(models.Model):
    """
    Model representing a newsletter.

    Attributes:
        title (str): Newsletter title
        content (str): Newsletter content
        author (ForeignKey): Journalist who wrote the newsletter
        publisher (ForeignKey): Publisher (optional for independent ones)
        published_date (datetime): Date the newsletter was published
    """

    title = models.CharField(max_length=200)
    content = models.TextField()
    author = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='newsletters'
    )
    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='newsletters',
    )
    published_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        """Return the newsletter title."""
        return self.title

    def get_absolute_url(self):
        """Return the URL of the newsletter's page."""
        return reverse('newsletter_detail', args=[self.pk])
