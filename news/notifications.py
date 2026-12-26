"""
Email subscribers about approved articles and new newsletters.

These functions are called from signal handlers after the database
transaction commits. Failures are logged and never raised, so an email or
X outage can't undo an approval.
"""

import logging
from smtplib import SMTPException

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db.models import Q
from django.urls import reverse

from .models import CustomUser
from .x_client import XPostError, build_article_post, post_to_x

logger = logging.getLogger(__name__)


def subscribers_of(author, publisher=None):
    """
    Return readers subscribed to ``author`` or to ``publisher``.

    Only active readers with an email address are returned, each once.
    """
    condition = Q(subscribed_journalists=author)
    if publisher is not None:
        condition |= Q(subscribed_publishers=publisher)
    return (
        CustomUser.objects.filter(condition, role='reader', is_active=True)
        .exclude(email='')
        .distinct()
    )


def full_url(path):
    """
    Return ``path`` as a full link using the SITE_URL setting.

    Args:
        path (str): A path on this site, such as ``/articles/1/``.

    Returns:
        str: The link to put in an email.
    """
    return settings.SITE_URL.rstrip('/') + path


def email_each(recipients, subject, body):
    """
    Send one email per recipient so addresses stay private.

    An address that is refused is logged and doesn't stop the others.
    Returns a tuple: the number of emails sent and the number that failed.
    """
    recipients = list(recipients)
    subject = ' '.join(subject.split())  # a subject can't have line breaks
    if not recipients:
        return 0, 0
    connection = get_connection()
    try:
        connection.open()
    except (OSError, SMTPException):
        logger.exception('Could not connect to the email server')
        return 0, len(recipients)

    sent = 0
    try:
        for reader in recipients:
            message = EmailMessage(
                subject=subject,
                body=f'Hi {reader.username},\n\n{body}',
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[reader.email],
                connection=connection,
            )
            try:
                sent += message.send()
            except (OSError, SMTPException, ValueError):
                logger.exception('Emailing user %s failed', reader.pk)
    finally:
        connection.close()
    return sent, len(recipients) - sent


def notify_article_approved(article):
    """
    Email the article's subscribers and post it on X.

    Returns a dict with the number of emails ``sent`` and ``failed``, and
    the outcome on ``x``: 'posted', 'dry_run', 'off' or 'failed'.
    """
    source = (
        article.publisher.name
        if article.publisher
        else article.author.username
    )
    body = (
        f'A new article from {source} has been published.\n\n'
        f'{article.title}\n'
        f'By {article.author.username}\n\n'
        f'{article.content}\n\n'
        f'Read it here: {full_url(article.get_absolute_url())}\n\n'
        'You are receiving this because you subscribed to this publisher '
        'or journalist.'
    )
    sent, failed = email_each(
        subscribers_of(article.author, article.publisher),
        f'New Article Approved: {article.title}',
        body,
    )

    try:
        response = post_to_x(build_article_post(article))
    except XPostError:
        logger.exception('Posting %r to X failed', article)
        x_outcome = 'failed'
    else:
        if response is None:
            x_outcome = 'off'
        elif response.get('dry_run'):
            x_outcome = 'dry_run'
        else:
            x_outcome = 'posted'
    return {'sent': sent, 'failed': failed, 'x': x_outcome}


def notify_newsletter_published(newsletter):
    """
    Email a new newsletter to its author's and publisher's subscribers.

    Returns a tuple: the number of emails sent and the number that failed.
    """
    source = newsletter.author.username
    if newsletter.publisher:
        source += f' at {newsletter.publisher.name}'
    body = (
        f'{source} published a new newsletter.\n\n'
        f'{newsletter.title}\n\n{newsletter.content}\n\n'
        'Read it online: '
        f'{full_url(reverse("newsletter_detail", args=[newsletter.pk]))}'
    )
    return email_each(
        subscribers_of(newsletter.author, newsletter.publisher),
        f'Newsletter: {newsletter.title}',
        body,
    )
