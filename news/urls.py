"""URL routes for the news website pages and its REST API."""

from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from . import api_views, views

urlpatterns = [
    # Accounts
    path('register/', views.register, name='register'),
    # Articles
    path('', views.article_list, name='home'),
    path('articles/', views.article_list, name='article_list'),
    path('articles/mine/', views.my_articles, name='my_articles'),
    path('articles/create/', views.create_article, name='create_article'),
    path(
        'articles/<int:article_id>/',
        views.article_detail,
        name='article_detail',
    ),
    path(
        'articles/<int:article_id>/edit/',
        views.edit_article,
        name='edit_article',
    ),
    path(
        'articles/<int:article_id>/delete/',
        views.delete_article,
        name='delete_article',
    ),
    path(
        'articles/approve/<int:article_id>/',
        views.approve_article,
        name='approve_article',
    ),
    # Readers
    path('feed/', views.feed, name='feed'),
    path('publishers/', views.publisher_list, name='publisher_list'),
    path(
        'publishers/create/', views.create_publisher, name='create_publisher'
    ),
    path(
        'publishers/<int:publisher_id>/',
        views.publisher_detail,
        name='publisher_detail',
    ),
    path(
        'publishers/<int:publisher_id>/staff/',
        views.edit_publisher_staff,
        name='edit_publisher_staff',
    ),
    path(
        'publishers/<int:publisher_id>/subscribe/',
        views.toggle_publisher_subscription,
        name='toggle_publisher_subscription',
    ),
    path('journalists/', views.journalist_list, name='journalist_list'),
    path(
        'journalists/<int:user_id>/',
        views.journalist_detail,
        name='journalist_detail',
    ),
    path(
        'journalists/<int:user_id>/subscribe/',
        views.toggle_journalist_subscription,
        name='toggle_journalist_subscription',
    ),
    # Newsletters
    path('newsletters/', views.newsletter_list, name='newsletter_list'),
    path(
        'newsletters/create/',
        views.create_newsletter,
        name='create_newsletter',
    ),
    path(
        'newsletters/<int:newsletter_id>/',
        views.newsletter_detail,
        name='newsletter_detail',
    ),
    path(
        'newsletters/<int:newsletter_id>/edit/',
        views.edit_newsletter,
        name='edit_newsletter',
    ),
    path(
        'newsletters/<int:newsletter_id>/delete/',
        views.delete_newsletter,
        name='delete_newsletter',
    ),
    # REST API
    path('api/token/', obtain_auth_token, name='api_token'),
    path(
        'api/articles/',
        api_views.ArticleListAPI.as_view(),
        name='api_articles',
    ),
    path(
        'api/articles/<int:article_id>/',
        api_views.ArticleDetailAPI.as_view(),
        name='api_article_detail',
    ),
    path(
        'api/newsletters/',
        api_views.SubscribedNewslettersAPI.as_view(),
        name='api_newsletters',
    ),
    path(
        'api/publishers/',
        api_views.PublisherListAPI.as_view(),
        name='api_publishers',
    ),
    path(
        'api/publishers/<int:publisher_id>/articles/',
        api_views.PublisherArticlesAPI.as_view(),
        name='api_publisher_articles',
    ),
    path(
        'api/publishers/<int:publisher_id>/subscribe/',
        api_views.SubscriptionAPI.as_view(),
        name='api_publisher_subscribe',
    ),
    path(
        'api/journalists/',
        api_views.JournalistListAPI.as_view(),
        name='api_journalists',
    ),
    path(
        'api/journalists/<int:user_id>/articles/',
        api_views.JournalistArticlesAPI.as_view(),
        name='api_journalist_articles',
    ),
    path(
        'api/journalists/<int:user_id>/subscribe/',
        api_views.SubscriptionAPI.as_view(),
        name='api_journalist_subscribe',
    ),
]
