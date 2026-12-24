"""
Subscription queries shared by the website feed and the REST API.

Keeping them in one place means both always show a reader the same items.
"""

from django.db.models import Q

from .models import Article, Newsletter


def from_subscriptions(user):
    """
    Match content by a publisher or journalist ``user`` subscribes to.

    Args:
        user (CustomUser): The reader whose subscriptions to use.

    Returns:
        Q: A filter that works for both articles and newsletters.
    """
    return Q(publisher__in=user.subscribed_publishers.all()) | Q(
        author__in=user.subscribed_journalists.all()
    )


def subscribed_articles(user):
    """
    Return approved articles from the user's subscriptions, newest first.

    Args:
        user (CustomUser): The reader whose subscriptions to use.

    Returns:
        QuerySet: Approved ``Article`` objects.
    """
    return (
        Article.objects.filter(from_subscriptions(user), approved=True)
        .select_related('author', 'publisher')
        .order_by('-published_date')
    )


def subscribed_newsletters(user):
    """
    Return newsletters from the user's subscriptions, newest first.

    Args:
        user (CustomUser): The reader whose subscriptions to use.

    Returns:
        QuerySet: ``Newsletter`` objects.
    """
    return (
        Newsletter.objects.filter(from_subscriptions(user))
        .select_related('author', 'publisher')
        .order_by('-published_date')
    )
