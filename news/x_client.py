"""
Post to the site's X (formerly Twitter) account using ``requests``.

Uses X API v2 ``POST /2/tweets``, signed with OAuth 1.0a user context
(``requests_oauthlib.OAuth1``). The post appears on the account that owns
``X_ACCESS_TOKEN``. Create the four keys in the X Developer Console with
Read and write permission.
"""

import logging
import re

import requests
from django.conf import settings
from requests_oauthlib import OAuth1

logger = logging.getLogger(__name__)

X_POST_URL = 'https://api.x.com/2/tweets'
X_MAX_LENGTH = 280
REQUEST_TIMEOUT = 10  # seconds

# How X measures length: characters in these ranges count as 1 and all
# others (including the ellipsis, emoji and Chinese) count as 2. Anything
# that looks like a link counts as at least 23.
SINGLE_WEIGHT_RANGES = (
    (0, 4351),
    (8192, 8205),
    (8208, 8223),
    (8242, 8247),
)
LINK_WEIGHT = 23
LINK_PATTERN = re.compile(r'\S+\.[a-z]{2,}\S*', re.IGNORECASE)
TITLE_ROOM = 150
BYLINE_ROOM = 80


class XPostError(Exception):
    """Raised when X is not configured, can't be reached or rejects a post."""


def weighted_length(text):
    """
    Return the length of ``text`` as X counts it.

    Args:
        text (str): The text of a post, or part of one.

    Returns:
        int: The weighted length; X accepts at most 280.
    """

    def weigh(part):
        """Add up the weight of each character."""
        return sum(
            (
                1
                if any(
                    low <= ord(char) <= high
                    for low, high in SINGLE_WEIGHT_RANGES
                )
                else 2
            )
            for char in part
        )

    links = LINK_PATTERN.findall(text)
    padding = sum(max(LINK_WEIGHT - weigh(link), 0) for link in links)
    return weigh(text) + padding


def shorten(text, room):
    """
    Trim ``text`` with an ellipsis so X counts at most ``room``.

    Args:
        text (str): The text to shorten.
        room (int): The largest weighted length allowed.

    Returns:
        str: The text, unchanged if it already fits.
    """
    if weighted_length(text) <= room:
        return text
    text = text[:room]
    while text and weighted_length(text + '…') > room:
        text = text[:-1].rstrip()
    return text + '…' if text else ''


def build_article_post(article):
    """
    Return the text posted on X, short enough for X to accept it.

    Args:
        article (Article): The approved article to announce.

    Returns:
        str: The title, a teaser and the byline.
    """
    byline = f'By {article.author.username}'
    if article.publisher:
        byline += f' for {article.publisher.name}'
    header = f'New article: {shorten(article.title, TITLE_ROOM)}\n\n'
    footer = f'\n\n{shorten(byline, BYLINE_ROOM)}'
    room = X_MAX_LENGTH - weighted_length(header + footer)
    teaser = ' '.join(article.content.split())
    return header + shorten(teaser, room) + footer


def _oauth():
    """
    Build the OAuth 1.0a signer from settings.

    Returns:
        OAuth1: The object that signs requests to X.

    Raises:
        XPostError: If any of the four X keys is missing.
    """
    keys = (
        settings.X_API_KEY,
        settings.X_API_SECRET,
        settings.X_ACCESS_TOKEN,
        settings.X_ACCESS_TOKEN_SECRET,
    )
    if not all(keys):
        raise XPostError(
            'Set X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN and '
            'X_ACCESS_TOKEN_SECRET in .env to post to X.'
        )
    return OAuth1(*keys)


def post_to_x(text):
    """
    Publish ``text`` on X and return X's JSON response.

    Returns None when posting is switched off, and a small summary in
    dry-run mode (the text is logged instead of sent). Raises XPostError if
    X rejects the request or can't be reached.
    """
    if not settings.X_ENABLED:
        logger.info('[X disabled] Would post:\n%s', text)
        return None
    if settings.X_DRY_RUN:
        logger.info('[X dry run] Would post:\n%s', text)
        return {'dry_run': True, 'text': text}

    try:
        response = requests.post(
            X_POST_URL,
            json={'text': text},
            auth=_oauth(),
            timeout=REQUEST_TIMEOUT,
        )
    except requests.RequestException as exc:
        raise XPostError(f'Could not reach X: {exc}') from exc

    if response.status_code != 201:
        raise XPostError(
            f'X returned {response.status_code}: {response.text[:300]}'
        )
    try:
        data = response.json()
    except ValueError:
        data = {}  # The post was accepted; only its id is unknown
    logger.info('Posted to X: id=%s', data.get('data', {}).get('id'))
    return data
