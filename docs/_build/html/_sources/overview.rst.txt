Overview
========

Roles
-----

Every user has one role. Saving a user puts them in the Django group for
that role, and the group carries the permissions.

============  ===========================================================
Role          What they can do
============  ===========================================================
Reader        View approved articles and newsletters; subscribe to
              publishers and journalists; read a personal feed
Journalist    Write articles and newsletters, independently or for the
              publishers they are assigned to; edit their own articles
              until they are approved; delete their own work
Editor        Create publishers and assign their editors and journalists;
              review, edit, approve and delete articles, and manage
              newsletters, for the publishers they edit and for
              independent journalists
============  ===========================================================

A publisher that has no editor is open to every editor, so its articles
can't get stuck.

The groups are created automatically by ``python manage.py migrate``
(see :mod:`news.groups`). Ownership rules on top of the group permissions
live in :mod:`news.access` and are shared by the website and the API.

Publishing workflow
-------------------

1. An editor creates a publisher and assigns journalists to it.
2. A journalist submits an article. It starts as *pending*.
3. An editor opens the review queue and approves it.
4. The ``post_save`` signal in :mod:`news.signals` notices the change from
   pending to approved and, after the database commit:

   * emails every reader subscribed to the article's publisher or journalist
     (:func:`news.notifications.notify_article_approved`), and
   * posts the article to X with ``requests``
     (:func:`news.x_client.post_to_x`).

Saving an article that is already approved sends nothing again. If email or
X fails, the error is logged, the editor is told and the approval stands.

Configuration
-------------

Settings that differ between machines, or must stay secret, are read from a
``.env`` file next to ``manage.py``. Copy ``.env.example`` to ``.env`` and
fill it in:

* ``DB_NAME``, ``DB_USER``, ``DB_PASSWORD``, ``DB_HOST``, ``DB_PORT``: the
  MariaDB connection
* ``DJANGO_SECRET_KEY``: a long random string (required when
  ``DJANGO_DEBUG=False``)
* ``X_ENABLED``, ``X_DRY_RUN`` and the four ``X_`` keys: posting to X (off
  by default)
* ``EMAIL_BACKEND`` and the SMTP settings: sending real email (by default
  emails are printed in the terminal)
