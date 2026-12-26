# News App: Django capstone

A Django news application:
* **Journalists** write articles and newsletters, either independently or for a publisher.
* **Editors** create publishers, assign their staff, and review and approve articles.
* **Readers** subscribe to publishers and journalists.

Approving an article emails every subscriber and posts it to X. A REST API gives third-party clients the articles from their subscriptions.

The app uses **MariaDB**. It can run in a Python virtual environment or with **Docker**, and has **Sphinx** documentation in `docs/`.

![Reader feed](docs/screenshots/03_reader_feed.png)

## Contents

- [Secrets and configuration](#secrets-and-configuration)
- [Run with a virtual environment (venv)](#run-with-a-virtual-environment-venv)
- [Run with Docker](#run-with-docker)
- [Run in GitHub Codespaces](#run-in-github-codespaces)
- [First use](#first-use)
- [Troubleshooting](#troubleshooting)
- [Roles and permissions](#roles-and-permissions)
- [Testing](#testing)
- [Documentation (Sphinx)](#documentation-sphinx)
- [Git branches](#git-branches)

## Secrets and configuration

No passwords or keys are stored in this repository. All settings that are secret, or that differ between machines, are read from a **`.env`** file next to `manage.py`. `.env` is listed in `.gitignore`, so it's never committed.

To create yours, copy the template:

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Then fill in the values:

| Setting | What to put | Where to get it |
|---|---|---|
| `DB_PASSWORD` | Password for the app's MariaDB user | You choose it. With venv, use the password from the `CREATE USER` step. With Docker, any password works, because the database is created for you |
| `DB_ROOT_PASSWORD` | MariaDB root password (Docker only) | You choose it |
| `DJANGO_SECRET_KEY` | Optional while developing; required when `DJANGO_DEBUG=False`. A long random string | Generate one with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_TOKEN_SECRET` | Optional: keys for posting to X | [X Developer Console](https://developer.x.com/), under *Keys and tokens* (see "Posting to X" below) |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Optional: SMTP login for real email | Your email provider. For Gmail, use an app password |

Without the optional values, the app still runs fully: emails are printed in the terminal, and posting to X is switched off.

## Prerequisites

* Python 3.10 or newer
* MariaDB Server 10.5 or newer, installed and running: https://mariadb.org/download/
* Git
* For the Docker option instead: Docker Desktop (or GitHub Codespaces)
* Build headers for the `mysqlclient` database driver:
  * **Windows:** nothing extra; `pip` installs a ready-made wheel.
  * **macOS:** `brew install mariadb pkg-config`
  * **Ubuntu/Debian:** `sudo apt install libmariadb-dev pkg-config build-essential`

## Run with a virtual environment (venv)

### 1. Clone the repository

```bash
git clone https://github.com/cyarare12/django-news-app-capstone.git
```

### 2. Enter the project folder

This is the folder that contains `manage.py`.

```bash
cd django-news-app-capstone
```

### 3. Create and activate a virtual environment

```bash
python -m venv venv
```

| Operating system | Activate with |
|---|---|
| Windows (PowerShell) | `venv\Scripts\Activate.ps1` |
| Windows (Command Prompt) | `venv\Scripts\activate.bat` |
| Windows (Git Bash) | `source venv/Scripts/activate` |
| macOS / Linux | `source venv/bin/activate` |

### 4. Install the dependencies

```bash
pip install -r requirements.txt
```

### 5. Create the database in MariaDB

Log in to MariaDB as root. On newer installs, `mariadb` is the same command as `mysql`.

```bash
mysql -u root -p
```

Then create the database and a user for the app, replacing `your-password` with a password of your choice:

```sql
CREATE DATABASE news_app_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'news_app_user'@'localhost' IDENTIFIED BY 'your-password';
GRANT ALL PRIVILEGES ON news_app_db.* TO 'news_app_user'@'localhost';
-- lets `python manage.py test` create and remove its own test database
GRANT ALL PRIVILEGES ON test_news_app_db.* TO 'news_app_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

### 6. Configure the environment

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Open `.env` and set `DB_PASSWORD` to the password from step 5. The X settings can stay as they are; posting to X is off until you set it up.

### 7. Apply the migrations

```bash
python manage.py migrate
```

This creates all the tables in MariaDB. It also automatically creates the **Reader**, **Editor** and **Journalist** groups with their permissions.

### 8. Create an admin account (optional)

Only needed for Django's admin site at `/admin/`:

```bash
python manage.py createsuperuser
```

### 9. Start the server

```bash
python manage.py runserver
```

### 10. Open the application

Go to **http://127.0.0.1:8000/**. You'll be taken to the login page. Click **Register** to create an account, then follow [First use](#first-use).

## Run with Docker

Docker runs the app and its MariaDB database in two containers, so you don't need Python or MariaDB installed. You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), or [GitHub Codespaces](#run-in-github-codespaces).

### 1. Clone the repository and enter the folder

```bash
git clone https://github.com/cyarare12/django-news-app-capstone.git
cd django-news-app-capstone
```

### 2. Create `.env`

```bash
cp .env.example .env          # Windows: copy .env.example .env
```

Open `.env` and set `DB_PASSWORD` and `DB_ROOT_PASSWORD` to passwords of your choice. Leave `DB_HOST` as it is; Docker Compose points the app at the database container itself.

### 3. Build and start

```bash
docker compose up --build
```

The first start downloads the images and builds the app, which takes a few minutes. The web container waits for MariaDB, runs the migrations (which also create the role groups) and starts the server.

### 4. Open the application

Go to **http://localhost:8000** and click **Register** to create an account, then follow [First use](#first-use).

### Useful commands

| Command | What it does |
|---|---|
| `docker compose up -d --build` | Start in the background |
| `docker compose logs -f web` | Follow the app's output, including emails and X posts printed in dry-run mode |
| `docker compose exec web python manage.py createsuperuser` | Create an admin account |
| `docker compose exec web sh -c 'DB_USER=root DB_PASSWORD=$DB_ROOT_PASSWORD python manage.py test news'` | Run the tests inside the container (as root, because they create a test database). On Windows, use PowerShell or Git Bash |
| `docker compose down` | Stop and remove the containers. The database is kept in the `mariadb_data` volume |
| `docker compose down -v` | Stop, and delete the database too |

### How the Docker setup works

| File | Purpose |
|---|---|
| `Dockerfile` | Builds the web image: Python 3.13, the MariaDB client library, and `requirements.txt` |
| `docker-entrypoint.sh` | Waits for the database, runs `migrate`, then starts the server |
| `docker-compose.yml` | Runs the `web` and `db` (MariaDB 11) services, with a health check and a data volume |
| `.dockerignore` | Keeps `.env`, `.git` and the docs out of the image |

## Run in GitHub Codespaces

A codespace is a free online machine with Docker installed, so you can check that the app runs on a computer that isn't yours. (Play with Docker, which was often used for this, closed in March 2026.)

1. On this repository's GitHub page, click **Code**, open the **Codespaces** tab and click **Create codespace**. The project is already cloned for you.
2. In the terminal at the bottom, run:

   ```bash
   cp .env.example .env
   sed -i "s/^DB_PASSWORD=.*/DB_PASSWORD=$(openssl rand -hex 16)/; s/^DB_ROOT_PASSWORD=.*/DB_ROOT_PASSWORD=$(openssl rand -hex 16)/" .env
   docker compose up -d --build
   docker compose logs -f web
   ```

   The `sed` line sets two random database passwords.

3. When the log shows `Starting development server at http://0.0.0.0:8000/`, press `Ctrl+C` to stop following the log. Then open the **Ports** tab and click the globe icon next to port **8000**.
4. Click **Register** to create an account, then follow [First use](#first-use).
5. When you've finished, delete the codespace at https://github.com/codespaces so it doesn't use up your free hours.

## First use

1. **Register** a journalist, a reader and an editor, logging out after each one.
2. As the **editor**, open **Publishers** and click **Create Publisher**. Give it a name, tick the journalist and save. You're made one of its editors automatically.
3. As the **reader**, open **Publishers** and click **Subscribe**.
4. As the **journalist**, open **My work** and click **Create Article**. The publisher list shows only the publishers you've been assigned to. Submit the article.
5. As the **editor**, open the **Review queue**, click **Approve** and confirm. The message says how many subscribers were emailed and what happened on X. In the terminal running the server (with Docker: `docker compose logs web`) you'll see the email, and the post that would go to X.
6. As the **reader**, open **My feed** to see the article.

To add or remove staff later, an editor of the publisher clicks **Manage staff** on the Publishers page.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Access denied for user 'news_app_user'` | Check that `DB_PASSWORD` in `.env` matches step 5, and that `DB_HOST=localhost` (the user was created for `localhost`). |
| `pip install` fails on `mysqlclient` | Install the build headers listed under Prerequisites, then run `pip install -r requirements.txt` again. |
| Pages show no styling | Keep `DJANGO_DEBUG=True` in `.env`. With `DEBUG` off, `runserver` doesn't serve CSS and JavaScript. |
| Logged-in user sees "403 Forbidden" everywhere | Run `python manage.py migrate` (it creates the groups), or `python manage.py setup_groups`. |
| Docker build fails at `apt-get` | Usually a network problem. Check your connection, restart Docker Desktop and run `docker compose build --no-cache`. |
| `docker compose up` stops with "required variable DB_PASSWORD is missing" | Create `.env` from `.env.example` and set `DB_PASSWORD` and `DB_ROOT_PASSWORD`. |
| Web container exits with "Database not reachable" | Check `docker compose logs db`. If you changed `DB_PASSWORD` after the first start, run `docker compose down -v` to recreate the database. |
| `/bin/sh^M: not found` | The script got Windows line endings. Run `git config core.autocrlf false` and clone again (`.gitattributes` normally prevents this). |
| "403 Forbidden (CSRF)" when logging in through a proxy address | Add the address to `CSRF_TRUSTED_ORIGINS` (already set for GitHub Codespaces in `docker-compose.yml`). |

## Roles and permissions

| Role / group | Articles and newsletters |
|---|---|
| Reader | view |
| Editor | view, change, delete |
| Journalist | add, view, change, delete |

On top of the group permissions, `news/access.py` adds rules that the website and the API share:

| Role | Rules |
|---|---|
| Reader | Browses publishers and journalists and subscribes to them. Never sees pending articles. |
| Journalist | Writes for the publishers an editor assigned them to, or independently. Edits their own articles until they're approved, and can delete their own. Can't create or browse publishers. |
| Editor | Creates publishers and assigns their editors and journalists. Reviews, edits and deletes the content of the publishers they edit, and independent content. |

A publisher that has no editor is open to every editor, so its articles can't get stuck and any editor can take it on. The navigation bar shows each role only what it can use.

A user's group follows their role: saving the user puts them in the matching group and empties the fields that belong to other roles. These are many-to-many fields, so "no linked rows" is their equivalent of `None`. To rebuild the groups by hand, run `python manage.py setup_groups`.

## Approval: email and X

Approval is handled with **Django signals** (`news/signals.py`):

1. `pre_save` remembers whether the article was already approved, and sets the publication date when it becomes approved.
2. `post_save` detects the change from pending to approved. After the database commit it:
   * emails every reader subscribed to the article's publisher or journalist, one private email each (`news/notifications.py`)
   * posts the article to X with `requests.post` to `https://api.x.com/2/tweets`, signed with OAuth 1.0a (`news/x_client.py`)

Editing an article that's already approved never sends it again. If email or X fails, the error is logged, the editor is told and the approval stands. New newsletters are also emailed to the subscribers of their journalist and publisher, and the journalist is told how many emails were sent. Restoring a backup with `loaddata` never emails or posts anything.

Posts are shortened using X's own way of counting, where emoji, `…` and Chinese characters count as 2 and links as 23.

### Posting to X

> **Cost:** X ended its free API tier for new developers in February 2026; new accounts pay per request with prepaid credits. By default posting is off. With `X_ENABLED=True` and `X_DRY_RUN=True`, posts are printed in the terminal instead of sent.

1. In the [X Developer Console](https://developer.x.com/), create an app and give it **Read and write** permission.
2. Under *Keys and tokens*, copy the **API Key** and **Secret**. Then generate an **Access Token** and **Secret** for the account that should post.
3. Put all four values in `.env`, then set `X_ENABLED=True` and `X_DRY_RUN=False`.

### Sending real email

By default, emails are printed in the terminal. To send real ones, set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` in `.env`, along with `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`. For Gmail, use an app password.

## REST API

Get a token:

```bash
curl -X POST http://127.0.0.1:8000/api/token/ -d "username=your-username&password=your-password"
```

Then send it with each request as `Authorization: Token <token>`. A request without a login gets **401**; a logged-in user who isn't allowed to do something gets **403**. Responses are JSON by default; send `Accept: application/xml` or add `?format=xml` for XML.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/token/` | Exchange username and password for a token |
| GET | `/api/articles/` | **Approved articles from the reader's subscribed publishers and journalists** |
| GET | `/api/articles/<id>/` | One article (pending articles are only shown to their author and to editors) |
| GET | `/api/newsletters/` | Newsletters from the reader's subscribed publishers and journalists |
| GET | `/api/publishers/` | All publishers |
| GET | `/api/publishers/<id>/articles/` | A publisher's approved articles |
| POST / DELETE | `/api/publishers/<id>/subscribe/` | Subscribe or unsubscribe (readers only) |
| GET | `/api/journalists/` | All journalists |
| GET | `/api/journalists/<id>/articles/` | A journalist's approved articles |
| POST / DELETE | `/api/journalists/<id>/subscribe/` | Subscribe or unsubscribe (readers only) |

## Testing

### Demo data (optional)

> **For testing on your own computer only.** The demo accounts have a password that is published here, so never load them on a server other people can reach. The command refuses to run when `DJANGO_DEBUG=False`.

```bash
python manage.py seed_demo
```

With Docker: `docker compose exec web python manage.py seed_demo`

This creates a publisher, some articles, two newsletters and these accounts, all with the password **`NewsApp#2026`** (choose another with `--password`):

| Username | Role | Notes |
|---|---|---|
| `editor_ella` | Editor | Editor of Tech Tribune |
| `jordan_writes` | Journalist | Writes for Tech Tribune |
| `sam_indie` | Journalist | Independent journalist |
| `reader_rita` | Reader | Follows Tech Tribune and sam_indie |
| `reader_ben` | Reader | Follows sam_indie |

### Unit tests

```bash
python manage.py test news
```

The 77 tests run on MariaDB. They cover:
* models and groups
* registration and password reset
* access control for every role
* subscriptions and the feed
* newsletters and staff of a publisher
* email and X failures, and what the editor is told
* the approval signals, with `requests.post` mocked so nothing reaches X
* the API as a third-party client: tokens, the subscription feed, XML, subscribe and unsubscribe

### Postman

Import `docs/postman/News_App_API.postman_collection.json` into Postman. Run `seed_demo`, start the server, then run the collection with the **Collection Runner**. The last run passed all 28 assertions across 19 requests; the output is in `docs/postman/newman_run.txt`.

![Postman run](docs/postman/postman_run.png)

### Code style

```bash
pip install flake8 pydocstyle
flake8 .        # PEP 8
pydocstyle .    # PEP 257 docstrings
```

## Documentation (Sphinx)

The documentation is generated with Sphinx and committed in **`docs/_build/html`**. Open `docs/_build/html/index.html` in a browser. It contains:
* **Overview:** roles, the publishing workflow and configuration
* **REST API:** endpoints and authentication
* **Code reference:** every module, class and function, built from their docstrings

To rebuild it after changing the code, with your virtual environment active and `.env` in place:

```bash
pip install -r docs/requirements.txt
cd docs
sphinx-build -b html -d _build/doctrees . _build/html
```

## Git branches

| Branch | Purpose |
|---|---|
| `master` | The working application. `docs` and `container` are merged into it |
| `docs` | Docstrings (one commit per documented script) and the Sphinx documentation |
| `container` | `Dockerfile`, `docker-compose.yml` and the container entrypoint |

## Project structure

```
django-news-app-capstone/
├── manage.py
├── requirements.txt            # pinned with pip freeze
├── .env.example                # copy to .env and fill in (never commit .env)
├── Dockerfile / docker-compose.yml / docker-entrypoint.sh / .dockerignore
├── design.md                   # requirements, database and UI design
├── capstone.txt                # link to this repository
├── docs/
│   ├── conf.py, *.rst          # Sphinx sources
│   ├── _build/html/            # generated documentation (open index.html)
│   ├── screenshots/            # UI screenshots
│   └── postman/                # Postman collection and test run
├── news_app/                   # settings and URLs
└── news/                       # the application (models, views, API, signals, tests)
```
