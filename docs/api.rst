REST API
========

Authenticate by getting a token, then send it with each request as
``Authorization: Token <token>``::

    curl -X POST http://127.0.0.1:8000/api/token/ \
         -d "username=your-username&password=your-password"

A request without a login gets ``401``; a logged-in user who isn't allowed to do
something gets ``403``. Responses are JSON by default. Send ``Accept: application/xml`` or add
``?format=xml`` for XML.

.. list-table::
   :header-rows: 1
   :widths: 15 35 50

   * - Method
     - Endpoint
     - Description
   * - POST
     - ``/api/token/``
     - Exchange username and password for a token
   * - GET
     - ``/api/articles/``
     - Approved articles from the reader's subscribed publishers and journalists
   * - GET
     - ``/api/articles/<id>/``
     - One article (pending articles only for their author and the editors responsible)
   * - GET
     - ``/api/newsletters/``
     - Newsletters from the reader's subscribed publishers and journalists
   * - GET
     - ``/api/publishers/``
     - All publishers
   * - GET
     - ``/api/publishers/<id>/articles/``
     - A publisher's approved articles
   * - POST, DELETE
     - ``/api/publishers/<id>/subscribe/``
     - Subscribe or unsubscribe (readers only)
   * - GET
     - ``/api/journalists/``
     - All journalists
   * - GET
     - ``/api/journalists/<id>/articles/``
     - A journalist's approved articles
   * - POST, DELETE
     - ``/api/journalists/<id>/subscribe/``
     - Subscribe or unsubscribe (readers only)

The views are documented in :mod:`news.api_views` and the data formats in
:mod:`news.serializers`.
