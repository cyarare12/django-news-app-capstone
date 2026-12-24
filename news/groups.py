"""Create the Reader, Editor and Journalist groups with their permissions.

``setup_groups()`` is called automatically after every ``migrate`` (see
``apps.py``) and by the ``setup_groups`` management command, so the groups
always exist before anyone registers.
"""

from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType

# Permission actions each group gets on both Article and Newsletter.
GROUP_ACTIONS = {
    'Reader': ['view'],
    'Editor': ['view', 'change', 'delete'],
    'Journalist': ['add', 'view', 'change', 'delete'],
}


def setup_groups(**kwargs):
    """Create or update each group and give it its permissions.

    Returns a dict of group name -> True if the group was newly created.
    Accepts (and ignores) the keyword arguments sent by ``post_migrate``.
    """
    from .models import Article, Newsletter

    content_types = ContentType.objects.get_for_models(
        Article, Newsletter
    ).values()
    results = {}
    for name, actions in GROUP_ACTIONS.items():
        codenames = [
            f'{action}_{model}'
            for model in ('article', 'newsletter')
            for action in actions
        ]
        permissions = Permission.objects.filter(
            content_type__in=content_types, codename__in=codenames
        )
        group, created = Group.objects.get_or_create(name=name)
        group.permissions.set(permissions)
        results[name] = created
    return results
