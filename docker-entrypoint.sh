#!/bin/sh
# Start-up script for the web container.
#
# 1. Wait until MariaDB accepts connections (it can take a few seconds to
#    start the first time).
# 2. Apply database migrations (this also creates the role groups).
# 3. Run the container's command (the Django server by default).
set -e

echo "Waiting for the database at ${DB_HOST:-localhost}:${DB_PORT:-3306}..."
python - <<'EOF'
import os
import sys
import time

import MySQLdb

deadline = time.time() + int(os.environ.get("DB_WAIT_SECONDS", "60"))
while True:
    try:
        MySQLdb.connect(
            host=os.environ.get("DB_HOST", "localhost"),
            port=int(os.environ.get("DB_PORT", "3306")),
            user=os.environ.get("DB_USER", "news_app_user"),
            password=os.environ.get("DB_PASSWORD", ""),
            database=os.environ.get("DB_NAME", "news_app_db"),
        ).close()
        print("Database is ready.")
        break
    except MySQLdb.OperationalError as error:
        if time.time() > deadline:
            sys.exit(f"Database not reachable: {error}")
        time.sleep(2)
EOF

python manage.py migrate --noinput

exec "$@"
