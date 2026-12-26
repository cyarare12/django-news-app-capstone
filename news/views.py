"""
Website views for readers, journalists and editors.

The REST API views live in ``api_views.py``.
"""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .access import (
    can_approve_article,
    can_change_newsletter,
    can_delete_article,
    can_edit_article,
    can_manage_publisher,
    can_view_article,
    overseen_publishers,
    require,
    role_required,
)
from .feeds import subscribed_articles, subscribed_newsletters
from .forms import (
    ArticleForm,
    NewsletterForm,
    PublisherForm,
    PublisherStaffForm,
    RegistrationForm,
)
from .models import Article, CustomUser, Newsletter, Publisher

PAGE_SIZE = 10

# What the editor reads after approving, by outcome of the X post.
X_MESSAGES = {
    'posted': 'Shared on X.',
    'dry_run': 'X is in dry-run mode, so the post was only logged.',
    'off': 'Posting to X is switched off.',
    'failed': 'Sharing on X failed.',
}


def paginate(request, queryset):
    """Return the page of ``queryset`` named by the ``?page=`` parameter."""
    return Paginator(queryset, PAGE_SIZE).get_page(request.GET.get('page'))


def safe_next(request, default):
    """
    Return the POSTed ``next`` URL if it is on this site, else ``default``.

    This prevents redirects to other websites.
    """
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}
    ):
        return target
    return default


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
def register(request):
    """
    Handle account registration.

    Shows the sign-up form; on success creates the user (who is put in the
    group matching their role), logs them in and opens the article list.
    """
    if request.user.is_authenticated:
        return redirect('article_list')
    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(
                request,
                f'Welcome, {user.username}! You are registered as a '
                f'{user.get_role_display().lower()}.',
            )
            return redirect('article_list')
    else:
        form = RegistrationForm()
    return render(request, 'news/register.html', {'form': form})


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------
@login_required
@permission_required('news.view_article', raise_exception=True)
def article_list(request):
    """
    Display list of articles based on user role.

    Editors see the articles they are responsible for: those waiting for
    review, or with ``?status=approved`` the published ones. Others see all
    approved articles. ``?q=`` searches the titles.
    """
    show_approved = request.GET.get('status') == 'approved'
    if request.user.is_editor:
        articles = Article.objects.filter(
            Q(publisher=None)
            | Q(publisher__in=overseen_publishers(request.user)),
            approved=show_approved,
        )
    else:
        show_approved = True
        articles = Article.objects.filter(approved=True)
    newest_first = '-published_date' if show_approved else '-created_at'
    query = request.GET.get('q', '').strip()
    if query:
        articles = articles.filter(title__icontains=query)
    articles = articles.select_related('author', 'publisher').order_by(
        newest_first
    )
    return render(
        request,
        'news/article_list.html',
        {
            'articles': paginate(request, articles),
            'query': query,
            'status': 'approved' if show_approved else 'pending',
        },
    )


@login_required
@permission_required('news.view_article', raise_exception=True)
def article_detail(request, article_id):
    """
    Show one article.

    Pending articles are only shown to their author and to editors.
    """
    article = get_object_or_404(
        Article.objects.select_related('author', 'publisher'), id=article_id
    )
    require(can_view_article(request.user, article))
    context = {
        'article': article,
        'can_edit': can_edit_article(request.user, article),
        'can_delete': can_delete_article(request.user, article),
        'can_approve': can_approve_article(request.user, article),
    }
    return render(request, 'news/article_detail.html', context)


@login_required
@permission_required('news.add_article', raise_exception=True)
def create_article(request):
    """
    Handle article creation by journalists.

    New articles wait for an editor's approval. Leaving the publisher
    empty submits the article as independent work.
    """
    if request.method == 'POST':
        form = ArticleForm(request.POST, author=request.user)
        if form.is_valid():
            article = form.save(commit=False)
            article.author = request.user
            article.approved = False
            article.save()
            messages.success(
                request, 'Article submitted. An editor will review it.'
            )
            return redirect('my_articles')
    else:
        form = ArticleForm(author=request.user)
    return render(request, 'news/create_article.html', {'form': form})


@login_required
def edit_article(request, article_id):
    """Edit an article: its author while it is pending, or any editor."""
    article = get_object_or_404(Article, id=article_id)
    require(can_edit_article(request.user, article))
    form = ArticleForm(
        request.POST or None, instance=article, author=article.author
    )
    if request.method == 'POST' and form.is_valid():
        article = form.save()
        messages.success(request, 'Article updated.')
        return redirect('article_detail', article_id=article.id)
    return render(
        request,
        'news/create_article.html',
        {'form': form, 'article': article},
    )


@login_required
def delete_article(request, article_id):
    """Confirm and delete an article (its author, or any editor)."""
    article = get_object_or_404(Article, id=article_id)
    require(can_delete_article(request.user, article))
    if request.method == 'POST':
        article.delete()
        messages.success(request, f'"{article.title}" was deleted.')
        return redirect('article_list')
    return render(
        request,
        'news/confirm_delete.html',
        {'object': article, 'kind': 'article'},
    )


def report_delivery(request, article):
    """Tell the editor what happened to the email and the X post."""
    delivery = getattr(article, 'delivery', None)
    text = f'"{article.title}" is approved.'
    if delivery is None:
        messages.success(request, text)
        return
    sent, failed = delivery['sent'], delivery['failed']
    text += f' Subscribers emailed: {sent}. ' + X_MESSAGES[delivery['x']]
    messages.success(request, text)
    if failed or delivery['x'] == 'failed':
        messages.warning(
            request,
            f'Not everything was delivered (emails failed: {failed}). '
            'The server log has the details.',
        )


@login_required
@permission_required('news.change_article', raise_exception=True)
def approve_article(request, article_id):
    """
    Handle article approval by editors.

    Shows the article with an Approve button; the POST approves it. Saving
    the approval fires the signal in signals.py, which emails subscribers
    and posts the article to X. The row is locked while saving, so two
    editors approving at once can't send everything twice.
    """
    article = get_object_or_404(Article, id=article_id)
    if article.approved:
        messages.info(request, 'That article is already approved.')
        return redirect('article_list')
    require(can_approve_article(request.user, article))
    if request.method == 'POST':
        with transaction.atomic():
            article = get_object_or_404(
                Article.objects.select_for_update(), id=article_id
            )
            newly_approved = not article.approved
            if newly_approved:
                article.approved = True
                article.save()  # Signals will handle email and X posting
        if newly_approved:
            report_delivery(request, article)
        else:
            messages.info(request, 'That article is already approved.')
        return redirect('article_list')
    return render(request, 'news/approve_article.html', {'article': article})


@role_required('journalist')
def my_articles(request):
    """List the journalist's own articles with their approval status."""
    articles = request.user.articles.select_related('publisher').order_by(
        '-created_at'
    )
    newsletters = request.user.newsletters.order_by('-published_date')
    return render(
        request,
        'news/my_articles.html',
        {
            'articles': articles,
            'newsletters': newsletters,
            'publishers': request.user.publisher_journalists.order_by('name'),
        },
    )


# ---------------------------------------------------------------------------
# Readers: feed and subscriptions
# ---------------------------------------------------------------------------
@role_required('reader')
def feed(request):
    """
    Show the reader's personal feed.

    Approved articles and newsletters from subscribed publishers and
    journalists.
    """
    user = request.user
    context = {
        'articles': paginate(request, subscribed_articles(user)),
        'newsletters': subscribed_newsletters(user)[:5],
        'publishers': user.subscribed_publishers.all(),
        'journalists': user.subscribed_journalists.all(),
    }
    return render(request, 'news/feed.html', context)


@role_required('reader', 'editor')
def publisher_list(request):
    """
    List all publishers with their staff and number of approved articles.

    Readers can subscribe here; editors can manage the staff of the
    publishers they look after.
    """
    publishers = (
        Publisher.objects.annotate(
            article_count=Count('article', filter=Q(article__approved=True))
        )
        .prefetch_related('editors', 'journalists')
        .order_by('name')
    )
    subscribed = set()
    if request.user.role == 'reader':
        subscribed = set(
            request.user.subscribed_publishers.values_list('pk', flat=True)
        )
    return render(
        request,
        'news/publisher_list.html',
        {
            'publishers': publishers,
            'subscribed': subscribed,
            'managed': set(
                overseen_publishers(request.user).values_list('pk', flat=True)
            ),
        },
    )


@role_required('reader', 'editor')
def publisher_detail(request, publisher_id):
    """Show a publisher with its staff and approved articles."""
    publisher = get_object_or_404(Publisher, id=publisher_id)
    articles = (
        publisher.article_set.filter(approved=True)
        .select_related('author')
        .order_by('-published_date')
    )
    is_subscribed = (
        request.user.role == 'reader'
        and request.user.subscribed_publishers.filter(pk=publisher.pk).exists()
    )
    return render(
        request,
        'news/publisher_detail.html',
        {
            'publisher': publisher,
            'articles': paginate(request, articles),
            'newsletters': publisher.newsletters.order_by('-published_date')[
                :5
            ],
            'can_manage': can_manage_publisher(request.user, publisher),
            'is_subscribed': is_subscribed,
        },
    )


@role_required('editor')
def create_publisher(request):
    """
    Let an editor create a publisher and assign its staff.

    The editor who creates it always becomes one of its editors.
    """
    if request.method == 'POST':
        form = PublisherForm(request.POST)
        if form.is_valid():
            publisher = form.save()
            if request.user.is_editor:
                publisher.editors.add(request.user)
            messages.success(request, f'Publisher "{publisher}" created.')
            return redirect('publisher_detail', publisher_id=publisher.id)
    else:
        form = PublisherForm(initial={'editors': [request.user.pk]})
    return render(request, 'news/create_publisher.html', {'form': form})


@role_required('editor')
def edit_publisher_staff(request, publisher_id):
    """Assign editors and journalists to a publisher."""
    publisher = get_object_or_404(Publisher, id=publisher_id)
    require(can_manage_publisher(request.user, publisher))
    form = PublisherStaffForm(request.POST or None, instance=publisher)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, f'Staff of "{publisher}" updated.')
        return redirect('publisher_detail', publisher_id=publisher.id)
    return render(
        request,
        'news/edit_publisher_staff.html',
        {'form': form, 'publisher': publisher},
    )


@role_required('reader')
def journalist_list(request):
    """List all journalists with their number of approved articles."""
    journalists = (
        CustomUser.objects.filter(role='journalist')
        .annotate(
            article_count=Count('articles', filter=Q(articles__approved=True))
        )
        .order_by('username')
    )
    subscribed = set(
        request.user.subscribed_journalists.values_list('pk', flat=True)
    )
    return render(
        request,
        'news/journalist_list.html',
        {'journalists': journalists, 'subscribed': subscribed},
    )


@role_required('reader')
def journalist_detail(request, user_id):
    """Show a journalist with their approved articles and newsletters."""
    journalist = get_object_or_404(CustomUser, id=user_id, role='journalist')
    articles = (
        journalist.articles.filter(approved=True)
        .select_related('publisher')
        .order_by('-published_date')
    )
    is_subscribed = request.user.subscribed_journalists.filter(
        pk=journalist.pk
    ).exists()
    return render(
        request,
        'news/journalist_detail.html',
        {
            'journalist': journalist,
            'articles': paginate(request, articles),
            'newsletters': journalist.newsletters.order_by('-published_date')[
                :5
            ],
            'is_subscribed': is_subscribed,
        },
    )


@role_required('reader')
@require_POST
def toggle_publisher_subscription(request, publisher_id):
    """Subscribe the reader to a publisher, or unsubscribe them."""
    publisher = get_object_or_404(Publisher, id=publisher_id)
    subscriptions = request.user.subscribed_publishers
    if subscriptions.filter(pk=publisher.pk).exists():
        subscriptions.remove(publisher)
        messages.info(request, f'You unsubscribed from {publisher}.')
    else:
        subscriptions.add(publisher)
        messages.success(request, f'You are now subscribed to {publisher}.')
    return redirect(safe_next(request, publisher.get_absolute_url()))


@role_required('reader')
@require_POST
def toggle_journalist_subscription(request, user_id):
    """Subscribe the reader to a journalist, or unsubscribe them."""
    journalist = get_object_or_404(CustomUser, id=user_id, role='journalist')
    subscriptions = request.user.subscribed_journalists
    if subscriptions.filter(pk=journalist.pk).exists():
        subscriptions.remove(journalist)
        messages.info(request, f'You unsubscribed from {journalist}.')
    else:
        subscriptions.add(journalist)
        messages.success(request, f'You are now subscribed to {journalist}.')
    default = reverse('journalist_detail', args=[journalist.pk])
    return redirect(safe_next(request, default))


# ---------------------------------------------------------------------------
# Newsletters
# ---------------------------------------------------------------------------
@login_required
@permission_required('news.view_newsletter', raise_exception=True)
def newsletter_list(request):
    """List all newsletters, newest first."""
    newsletters = Newsletter.objects.select_related(
        'author', 'publisher'
    ).order_by('-published_date')
    return render(
        request,
        'news/newsletter_list.html',
        {'newsletters': paginate(request, newsletters)},
    )


@login_required
@permission_required('news.view_newsletter', raise_exception=True)
def newsletter_detail(request, newsletter_id):
    """Show one newsletter."""
    newsletter = get_object_or_404(
        Newsletter.objects.select_related('author', 'publisher'),
        id=newsletter_id,
    )
    context = {
        'newsletter': newsletter,
        'can_edit': can_change_newsletter(request.user, newsletter),
        'can_delete': can_change_newsletter(
            request.user, newsletter, 'delete'
        ),
    }
    return render(request, 'news/newsletter_detail.html', context)


def report_newsletter_delivery(request, newsletter):
    """Tell the journalist how many subscribers were really emailed."""
    sent, failed = getattr(newsletter, 'delivery', (0, 0))
    messages.success(
        request, f'Newsletter published. Subscribers emailed: {sent}.'
    )
    if failed:
        messages.warning(
            request,
            f'Emails that could not be sent: {failed}. '
            'The server log has the details.',
        )


@login_required
@permission_required('news.add_newsletter', raise_exception=True)
def create_newsletter(request):
    """
    Handle newsletter creation by journalists.

    The newsletter is emailed to the subscribers of the journalist and of
    the chosen publisher (see signals.py).
    """
    if request.method == 'POST':
        form = NewsletterForm(request.POST, author=request.user)
        if form.is_valid():
            newsletter = form.save(commit=False)
            newsletter.author = request.user
            newsletter.save()
            report_newsletter_delivery(request, newsletter)
            return redirect('newsletter_detail', newsletter_id=newsletter.id)
    else:
        form = NewsletterForm(author=request.user)
    return render(request, 'news/create_newsletter.html', {'form': form})


@login_required
def edit_newsletter(request, newsletter_id):
    """Edit a newsletter (its author, or any editor)."""
    newsletter = get_object_or_404(Newsletter, id=newsletter_id)
    require(can_change_newsletter(request.user, newsletter))
    form = NewsletterForm(
        request.POST or None, instance=newsletter, author=newsletter.author
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Newsletter updated.')
        return redirect('newsletter_detail', newsletter_id=newsletter.id)
    return render(
        request,
        'news/create_newsletter.html',
        {'form': form, 'newsletter': newsletter},
    )


@login_required
def delete_newsletter(request, newsletter_id):
    """Confirm and delete a newsletter (its author, or any editor)."""
    newsletter = get_object_or_404(Newsletter, id=newsletter_id)
    require(can_change_newsletter(request.user, newsletter, 'delete'))
    if request.method == 'POST':
        newsletter.delete()
        messages.success(request, f'"{newsletter.title}" was deleted.')
        return redirect('newsletter_list')
    return render(
        request,
        'news/confirm_delete.html',
        {'object': newsletter, 'kind': 'newsletter'},
    )
