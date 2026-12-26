"""
Signal handlers that publish approved articles and new newsletters.

* ``pre_save`` remembers whether an article was already approved and
  stamps its publication date when it becomes approved.
* ``post_save`` spots the change from pending to approved and, once the
  database transaction has committed, emails subscribers and posts the
  article to X. Saving an article that was already approved does nothing,
  so editing a published article never re-sends it.
* A newly created newsletter is emailed to the subscribers of its author
  and publisher.
* Articles and newsletters without a publisher are recorded in their
  journalist's ``independent_*`` fields, wherever they were saved from.
"""

from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from news.models import Article, Newsletter
from news.notifications import (
    notify_article_approved,
    notify_newsletter_published,
)


def is_silent(instance, signal_kwargs):
    """
    Return True if saving ``instance`` must not notify anyone.

    That is the case for demo data, and when ``loaddata`` restores a backup
    (Django then sends the signal with ``raw=True``).
    """
    return signal_kwargs.get('raw', False) or getattr(
        instance, '_skip_notifications', False
    )


@receiver(pre_save, sender=Article)
def prepare_approval(sender, instance, **kwargs):
    """Note the previous approval state and set the publication date."""
    if kwargs.get('raw'):
        return  # loaddata is restoring a backup: keep its dates
    was_approved = False
    if instance.pk:
        was_approved = bool(
            Article.objects.filter(pk=instance.pk)
            .values_list('approved', flat=True)
            .first()
        )
    instance._was_approved = was_approved
    if not instance.approved:
        instance.published_date = None
    elif not was_approved:
        instance.published_date = timezone.now()


@receiver(post_save, sender=Article)
def article_approved(sender, instance, created, **kwargs):
    """
    Email subscribers and post to X when an article becomes approved.

    The outcome is kept in ``instance.delivery`` so that the approval view
    can tell the editor what really happened.
    """

    def deliver():
        """Send the notifications and remember their outcome."""
        instance.delivery = notify_article_approved(instance)

    if is_silent(instance, kwargs):
        return
    if instance.approved and not instance._was_approved:
        transaction.on_commit(deliver)


@receiver(post_save, sender=Newsletter)
def newsletter_published(sender, instance, created, **kwargs):
    """
    Email a newly created newsletter to subscribers after commit.

    The numbers sent and failed are kept in ``instance.delivery`` so that
    the view can tell the journalist what really happened.
    """

    def deliver():
        """Send the emails and remember how many got through."""
        instance.delivery = notify_newsletter_published(instance)

    if created and not is_silent(instance, kwargs):
        transaction.on_commit(deliver)


@receiver(post_save, sender=Article)
@receiver(post_save, sender=Newsletter)
def record_independent_work(sender, instance, **kwargs):
    """Keep the journalist's independent articles and newsletters in step."""
    independent = instance.publisher_id is None
    if independent and instance.author.is_journalist:
        instance.independent_authors.set([instance.author])
    else:
        instance.independent_authors.clear()
