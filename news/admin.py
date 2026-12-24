"""Django admin setup for users, publishers, articles and newsletters."""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin

from news.models import Article, CustomUser, Newsletter, Publisher


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """
    Manage users, their role and their role-specific fields.

    Built on Django's UserAdmin for proper password handling. Saving a user
    moves them into the group for their role.
    """

    list_display = ('username', 'email', 'role', 'is_active')
    list_filter = ('role', 'is_active', 'is_staff')
    search_fields = ('username', 'email')
    fieldsets = UserAdmin.fieldsets + (
        ('Role', {'fields': ('role',)}),
        (
            'Reader subscriptions',
            {
                'fields': ('subscribed_publishers', 'subscribed_journalists'),
            },
        ),
        (
            'Journalist content',
            {
                'fields': ('independent_articles', 'independent_newsletters'),
            },
        ),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Role', {'fields': ('email', 'role')}),
    )
    filter_horizontal = (
        'groups',
        'user_permissions',
        'subscribed_publishers',
        'subscribed_journalists',
        'independent_articles',
        'independent_newsletters',
    )

    def save_related(self, request, form, formsets, change):
        """
        Re-apply the role group after the many-to-many fields are saved.

        The admin form rewrites the groups after CustomUser.save runs.
        """
        super().save_related(request, form, formsets, change)
        form.instance.save()


@admin.register(Publisher)
class PublisherAdmin(admin.ModelAdmin):
    """Manage publishers and their editors and journalists."""

    list_display = ('name',)
    search_fields = ('name',)
    filter_horizontal = ('editors', 'journalists')


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    """Manage articles; the bulk action approves and notifies subscribers."""

    list_display = (
        'title',
        'author',
        'publisher',
        'approved',
        'created_at',
        'published_date',
    )
    list_filter = ('approved', 'published_date')
    search_fields = ('title', 'content')
    readonly_fields = ('created_at', 'published_date')
    actions = ['approve_selected']

    @admin.action(description='Approve selected articles (emails and X)')
    def approve_selected(self, request, queryset):
        """Approve each pending article one by one so the signals fire."""
        count = 0
        for article in queryset.filter(approved=False):
            article.approved = True
            article.save()
            count += 1
        self.message_user(
            request, f'{count} article(s) approved.', messages.SUCCESS
        )


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    """Manage newsletters."""

    list_display = ('title', 'author', 'publisher', 'published_date')
    list_filter = ('published_date',)
    search_fields = ('title', 'content')
