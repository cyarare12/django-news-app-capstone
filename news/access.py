"""
Access-control rules shared by the website views and the REST API.

Two checks decide what a user may do:

1. The **group permission** that comes with their role, for example only
   the Journalist group has ``news.add_article``.
2. The **ownership rules** below, for example a journalist may only edit
   their own articles, and an editor looks after the publishers they
   edit plus independent work.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import redirect

from .models import Publisher


def is_editor(user):
    """
    Return True for editors and superusers.

    Args:
        user (CustomUser): The logged-in user.

    Returns:
        bool: Whether the user may act as an editor.
    """
    return user.is_superuser or getattr(user, 'role', None) == 'editor'


def overseen_publishers(user):
    """
    Return the publishers whose content and staff ``user`` looks after.

    An editor looks after the publishers they edit. A publisher that has
    no editor is open to every editor, so its articles can't get stuck and
    any editor can take it on.
    """
    if user.is_superuser:
        return Publisher.objects.all()
    if not is_editor(user):
        return Publisher.objects.none()
    return Publisher.objects.filter(
        Q(editors=user) | Q(editors=None)
    ).distinct()


def oversees(user, item):
    """
    Return True if ``user`` is an editor responsible for ``item``.

    ``item`` is an article or a newsletter. Independent work has no
    publisher, so every editor may handle it.
    """
    if not is_editor(user):
        return False
    if item.publisher_id is None:
        return True
    return overseen_publishers(user).filter(pk=item.publisher_id).exists()


def can_view_article(user, article):
    """
    Return True if ``user`` may read ``article``.

    Approved articles are visible to everyone who can view articles;
    pending ones only to their author and to the editors responsible.
    """
    if article.approved:
        return True
    return article.author_id == user.pk or oversees(user, article)


def can_edit_article(user, article):
    """
    Return True if ``user`` may edit ``article``.

    Journalists may edit their own articles until they are approved;
    editors may edit the articles they oversee.
    """
    if not user.has_perm('news.change_article'):
        return False
    if oversees(user, article):
        return True
    return article.author_id == user.pk and not article.approved


def can_delete_article(user, article):
    """
    Journalists may delete their own articles, editors any they oversee.

    Args:
        user (CustomUser): The logged-in user.
        article (Article): The article to delete.

    Returns:
        bool: Whether the user may delete the article.
    """
    if not user.has_perm('news.delete_article'):
        return False
    return article.author_id == user.pk or oversees(user, article)


def can_approve_article(user, article):
    """
    Only the responsible editors may approve, and only pending articles.

    Args:
        user (CustomUser): The logged-in user.
        article (Article): The article to approve.

    Returns:
        bool: Whether the user may approve the article.
    """
    return (
        not article.approved
        and user.has_perm('news.change_article')
        and oversees(user, article)
    )


def can_change_newsletter(user, newsletter, action='change'):
    """
    Return True if ``user`` may change or delete ``newsletter``.

    Journalists may manage their own newsletters; editors those they oversee.
    ``action`` is ``'change'`` or ``'delete'``.
    """
    if not user.has_perm(f'news.{action}_newsletter'):
        return False
    return newsletter.author_id == user.pk or oversees(user, newsletter)


def can_manage_publisher(user, publisher):
    """
    Return True if ``user`` may choose the publisher's staff.

    Args:
        user (CustomUser): The logged-in user.
        publisher (Publisher): The publisher whose staff would change.

    Returns:
        bool: Whether the user may assign editors and journalists.
    """
    return overseen_publishers(user).filter(pk=publisher.pk).exists()


def require(allowed):
    """
    Stop the request unless ``allowed`` is True.

    Args:
        allowed (bool): The result of one of the checks above.

    Raises:
        PermissionDenied: If ``allowed`` is False; Django answers with 403.
    """
    if not allowed:
        raise PermissionDenied


def role_required(*roles):
    """
    Allow only logged-in users whose role is in ``roles``.

    Anonymous users are sent to the login page; other users are sent to
    the article list with an explanation.
    """

    def decorator(view_func):
        """Wrap ``view_func`` with the login and role checks."""

        @login_required
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            """Run the view only if the user's role is allowed."""
            if request.user.role not in roles and not (
                request.user.is_superuser
            ):
                messages.error(
                    request, "Your account's role can't use that page."
                )
                return redirect('article_list')
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator
