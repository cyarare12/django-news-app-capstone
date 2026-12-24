"""Serializers that convert news models to and from JSON or XML."""

from rest_framework import serializers

from news.models import Article, CustomUser, Newsletter, Publisher


class ArticleSerializer(serializers.ModelSerializer):
    """
    Serializer for Article model to convert to/from JSON or XML.

    Includes the author's username and the publisher's name so API
    clients don't need extra requests to show them.
    """

    author_username = serializers.CharField(
        source='author.username', read_only=True
    )
    publisher_name = serializers.CharField(
        source='publisher.name', read_only=True, default=None
    )

    class Meta:
        """Fields exposed for an article."""

        model = Article
        fields = [
            'id',
            'title',
            'content',
            'author',
            'author_username',
            'publisher',
            'publisher_name',
            'approved',
            'published_date',
        ]
        read_only_fields = ['author', 'approved', 'published_date']


class NewsletterSerializer(serializers.ModelSerializer):
    """Serializer for Newsletter model."""

    author_username = serializers.CharField(
        source='author.username', read_only=True
    )
    publisher_name = serializers.CharField(
        source='publisher.name', read_only=True, default=None
    )

    class Meta:
        """Fields exposed for a newsletter."""

        model = Newsletter
        fields = [
            'id',
            'title',
            'content',
            'author',
            'author_username',
            'publisher',
            'publisher_name',
            'published_date',
        ]
        read_only_fields = ['author', 'published_date']


class PublisherSerializer(serializers.ModelSerializer):
    """Serializer for Publisher model, with its staff's usernames."""

    editors = serializers.SlugRelatedField(
        many=True, read_only=True, slug_field='username'
    )
    journalists = serializers.SlugRelatedField(
        many=True, read_only=True, slug_field='username'
    )

    class Meta:
        """Fields exposed for a publisher."""

        model = Publisher
        fields = ['id', 'name', 'editors', 'journalists']


class JournalistSerializer(serializers.ModelSerializer):
    """Public details of a journalist (no email address)."""

    class Meta:
        """Fields exposed for a journalist."""

        model = CustomUser
        fields = ['id', 'username', 'first_name', 'last_name']
