# News App: design

## 1. Requirements

### Functional requirements

| # | The system must |
|---|---|
| F1 | Let people register as a Reader, Editor or Journalist, log in, log out and reset a forgotten password |
| F2 | Put each user in the group for their role, with that group's permissions |
| F3 | Let journalists write, edit and delete articles and newsletters, independently or for a publisher they work for |
| F4 | Let editors review, edit, approve and delete articles, and edit and delete newsletters, for their publishers and for independent journalists |
| F5 | Keep articles hidden from readers until an editor approves them |
| F6 | Let readers subscribe to publishers and to individual journalists, and show them a feed of that content |
| F7 | Email an approved article to every subscriber of its publisher or journalist |
| F8 | Post an approved article to the site's X account |
| F9 | Email a new newsletter to every subscriber of its publisher or journalist |
| F10 | Let editors create publishers and assign several editors and journalists to each |
| F11 | Offer a REST API that returns articles based on the API client's subscriptions, as JSON or XML |

### Non-functional requirements

| Area | Requirement | How it is met |
|---|---|---|
| Security | Only permitted users can perform an action | Group permissions plus ownership rules in `news/access.py`; CSRF protection; hashed passwords |
| Security | Secrets stay out of the repository | Read from `.env`, which git ignores |
| Reliability | An email or X failure must not undo an approval | Notifications run after the database commit; errors are logged and shown to the editor |
| Reliability | Nothing is sent twice | Only the change from pending to approved triggers sending; the row is locked during approval |
| Data integrity | MariaDB is the database, in third normal form | Foreign keys and join tables; strict SQL mode |
| Usability | Pages work on phones and desktops | Bootstrap's responsive grid; one navigation bar that adapts to the role |
| Performance | Lists stay fast as content grows | Pagination and `select_related` / `prefetch_related` |
| Maintainability | Code is modular, documented and tested | One module per concern; docstrings; PEP 8; unit tests |

## 2. Roles and access control

Group permissions say what each role may do in general. Ownership rules
(`news/access.py`) then check the specific item.

| Action | Reader | Journalist | Editor |
|---|---|---|---|
| View approved articles and newsletters | Yes | Yes | Yes |
| View a pending article | No | Own only | Overseen* |
| Create articles and newsletters | No | Independently, or for publishers they're assigned to | No |
| Edit an article | No | Own, while pending | Overseen* |
| Delete an article | No | Own | Overseen* |
| Approve an article | No | No | Overseen* |
| Edit or delete a newsletter | No | Own | Overseen* |
| Browse publishers | Yes | No | Yes |
| Create a publisher | No | No | Yes |
| Assign a publisher's editors and journalists | No | No | Publishers they edit* |
| Browse journalists | Yes | No | Only when assigning them |
| Subscribe to publishers and journalists | Yes | No | No |

\* An editor oversees the publishers they edit, plus independent work. A
publisher without an editor is open to every editor, so nothing gets stuck.

**Role versus group:** the role is one field on the user and says what kind of
user this is. The group holds the Django permissions. Saving a user puts them in
the group that matches their role, so the two can't drift apart.

## 3. Database design

```mermaid
erDiagram
    CustomUser ||--o{ Article : writes
    CustomUser ||--o{ Newsletter : writes
    Publisher |o--o{ Article : publishes
    Publisher |o--o{ Newsletter : publishes
    Publisher }o--o{ CustomUser : "has editors"
    Publisher }o--o{ CustomUser : "has journalists"
    CustomUser }o--o{ Publisher : "subscribes to"
    CustomUser }o--o{ CustomUser : "subscribes to journalist"
    CustomUser }o--o{ Article : "independent articles"
    CustomUser }o--o{ Newsletter : "independent newsletters"

    CustomUser {
        bigint id PK
        varchar username UK
        varchar email
        varchar role "reader, editor or journalist"
    }
    Publisher {
        bigint id PK
        varchar name
    }
    Article {
        bigint id PK
        varchar title
        longtext content
        bigint author_id FK
        bigint publisher_id FK "empty = independent"
        bool approved
        datetime created_at
        datetime published_date "empty while pending"
    }
    Newsletter {
        bigint id PK
        varchar title
        longtext content
        bigint author_id FK
        bigint publisher_id FK "empty = independent"
        datetime published_date
    }
```

### Normalisation

* **First normal form:** every column holds one value. Lists, such as a
  publisher's editors or a reader's subscriptions, are rows in join tables.
* **Second normal form:** every table has a single-column primary key, so no
  column can depend on part of a key.
* **Third normal form:** columns depend only on their own table's key. An
  article stores `author_id` and `publisher_id`, never their names.

**One deliberate exception.** The brief asks for fields on the user that list a
journalist's independent articles and newsletters. The same fact can be worked
out from "the author is this user and the publisher is empty", so these two join
tables are redundant. A signal updates them on every save, which prevents them
from contradicting the articles and newsletters themselves.

### Role-specific fields and `None`

The brief asks for the fields of other roles to be `None`. They are
many-to-many fields, which can't store `None`; their equivalent is having no
linked rows. `CustomUser.apply_role()` therefore clears the reader fields for
journalists and editors, and the journalist fields for readers and editors.

## 4. Approval flow

```mermaid
sequenceDiagram
    actor Editor
    participant View as approve_article
    participant DB as MariaDB
    participant Signal as signals.py
    participant Mail as Email server
    participant X as X API
    Editor->>View: POST approve
    View->>DB: lock row, set approved
    Signal->>Signal: pending to approved? set publication date
    DB-->>Signal: committed
    Signal->>Mail: one private email per subscriber
    Signal->>X: requests.post /2/tweets
    View-->>Editor: emails sent and X outcome
```

## 5. UI/UX plan

Principles: one navigation bar that shows only what the role can use, one main
button per page, a message after every action, and a confirmation page before
anything is deleted.

| Role | After login | Navigation |
|---|---|---|
| Reader | Approved articles | Articles, My feed, Publishers, Journalists, Newsletters |
| Journalist | Approved articles | Articles, Newsletters, My work (where they create articles and newsletters) |
| Editor | Articles waiting for approval | Review queue, Publishers (where they create publishers and assign staff), Newsletters |

### Wireframes

```
Reader: My feed                          Editor: Review queue
+--------------------------------------+ +--------------------------------------+
| News App  Articles  My feed ...  Out | | News App  Review queue ...      Out  |
+--------------------------------------+ +--------------------------------------+
| My feed                 | Publishers | | Articles            [search] [Search]|
| +---------------------+ | you follow | | +----------------------------------+ |
| | PUBLISHER           | +------------+ | | PUBLISHER  (Awaiting approval)   | |
| | Title               | | Journalists| | | Title                            | |
| | First 30 words...   | | you follow | | | First 30 words...                | |
| | By author - date    | +------------+ | | By author - submitted date       | |
| +---------------------+ | Latest     | | | [Approve]                        | |
| [Newer] 1 of 3 [Older]  | newsletters| | +----------------------------------+ |
+--------------------------------------+ +--------------------------------------+

Journalist: Write                        Editor: Approve
+--------------------------------------+ +--------------------------------------+
| Create Article                       | | Approve Article                      |
| Title      [______________________]  | | PUBLISHER                            |
| Content    [                      ]  | | Title                                |
|            [______________________]  | | Author - submitted date              |
| Publisher  [Independent         v ]  | | Full text                            |
| [Submit for approval]  Cancel        | | [Approve] [Edit first] Back to List  |
+--------------------------------------+ +--------------------------------------+
```

On phones the side column moves below the main column and the navigation
collapses into a menu button. Screenshots are in `docs/screenshots/`.

## 6. API design

Clients log in with a token, HTTP Basic or the browser session.

| Method | Endpoint | Returns |
|---|---|---|
| POST | `/api/token/` | A login token |
| GET | `/api/articles/` | Approved articles from the client's subscriptions |
| GET | `/api/articles/<id>/` | One article; pending ones only for their author and editors |
| GET | `/api/newsletters/` | Newsletters from the client's subscriptions |
| GET | `/api/publishers/`, `/api/publishers/<id>/articles/` | Publishers; one publisher's approved articles |
| GET | `/api/journalists/`, `/api/journalists/<id>/articles/` | Journalists; one journalist's approved articles |
| POST, DELETE | `/api/publishers/<id>/subscribe/`, `/api/journalists/<id>/subscribe/` | Subscribe or unsubscribe (readers only) |

```json
{
  "id": 1,
  "title": "Article title",
  "content": "Article content",
  "author": 2,
  "author_username": "jordan_writes",
  "publisher": 1,
  "publisher_name": "Tech Tribune",
  "approved": true,
  "published_date": "2026-01-01T00:00:00Z"
}
```

## 7. Testing plan

* **Unit tests** (`news/tests.py`) run on MariaDB and cover models, access rules
  for each role, subscriptions, approval, email and the API. X is mocked, so no
  test posts anything.
* **Postman** tests the running API as a third-party client would.
* **Manual testing** of each role's pages in a browser, on desktop and phone
  widths.
