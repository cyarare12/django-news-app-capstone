# Dockerfile for the Django News App
#
# Builds the web application image. The app needs a MariaDB database, so run
# it with Docker Compose (docker-compose.yml), which starts both together:
#
#     docker compose up --build
#
# Then open http://localhost:8000

FROM python:3.13-slim

# Don't write .pyc files, and print logs straight away (no buffering).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# System packages needed to build mysqlclient, the MariaDB driver.
# Retry downloads, so that a short network problem doesn't stop the build.
RUN apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends \
        build-essential \
        pkg-config \
        libmariadb-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first, so Docker can cache this layer and only
# reinstall them when requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code (see .dockerignore for what is left out).
COPY . .
RUN chmod +x docker-entrypoint.sh

EXPOSE 8000

# The entrypoint waits for the database, runs the migrations and then runs
# the command below.
ENTRYPOINT ["./docker-entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
