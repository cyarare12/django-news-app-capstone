"""
Let publishers own newsletters and record real publication dates.

Existing data is kept:

* ``Newsletter.publisher`` pointed at the journalist, so it is renamed to
  ``author``; ``publisher`` now optionally points at a Publisher.
* ``Article.published_date`` held the submission time, so it is copied to
  the new ``created_at`` and emptied for articles still awaiting approval.
"""

import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from django.db.models import F


def split_dates(apps, schema_editor):
    """Copy submission times and empty them on pending articles."""
    article = apps.get_model('news', 'Article')
    article.objects.update(created_at=F('published_date'))
    article.objects.filter(approved=False).update(published_date=None)


def merge_dates(apps, schema_editor):
    """Give pending articles a date again when migrating backwards."""
    article = apps.get_model('news', 'Article')
    article.objects.filter(published_date=None).update(
        published_date=F('created_at')
    )


class Migration(migrations.Migration):
    """Add newsletter publishers and separate the article dates."""

    dependencies = [('news', '0001_initial')]

    operations = [
        migrations.RenameField(
            model_name='newsletter',
            old_name='publisher',
            new_name='author',
        ),
        migrations.AddField(
            model_name='newsletter',
            name='publisher',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name='newsletters',
                to='news.publisher',
            ),
        ),
        migrations.AddField(
            model_name='article',
            name='created_at',
            field=models.DateTimeField(
                auto_now_add=True, default=django.utils.timezone.now
            ),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name='article',
            name='published_date',
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.RunPython(split_dates, merge_dates),
        migrations.AlterField(
            model_name='customuser',
            name='independent_newsletters',
            field=models.ManyToManyField(
                blank=True,
                related_name='independent_authors',
                to='news.newsletter',
            ),
        ),
        migrations.AlterField(
            model_name='publisher',
            name='editors',
            field=models.ManyToManyField(
                blank=True,
                limit_choices_to={'role': 'editor'},
                related_name='publisher_editors',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name='publisher',
            name='journalists',
            field=models.ManyToManyField(
                blank=True,
                limit_choices_to={'role': 'journalist'},
                related_name='publisher_journalists',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
