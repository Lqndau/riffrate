# RiffRate: web aplikacija za ocjenjivanje glazbe (Python Flask).
# Autor:  Lean Landau, https://github.com/Lqndau
# Opis:   Aplikacija na portu 8080. Podatke sprema u SQLite (volumen /data),
#         a ako je zadana varijabla DATABASE_URL, u PostgreSQL.
# Build:  docker build -t KORISNIK/riffrate:v1.0 .
# Run:    docker run -d --name riffrate -p 8080:8080 -v riffrate-data:/data KORISNIK/riffrate:v1.0

# FROM: polazna slika. Zadana je točna verzija Pythona, a ne "latest", da build
# i kasnije da isti rezultat. Varijanta "slim" je manja jer nema suvišnih paketa.
FROM python:3.12-slim

# LABEL: podaci o slici. Vide se naredbom "docker inspect".
LABEL org.opencontainers.image.title="RiffRate" \
      org.opencontainers.image.description="Web aplikacija za ocjenjivanje glazbe" \
      org.opencontainers.image.authors="Lean Landau (https://github.com/Lqndau)" \
      org.opencontainers.image.source="https://github.com/Lqndau/riffrate" \
      org.opencontainers.image.version="1.0"

# ENV: varijable okoline, mogu se promijeniti pri pokretanju (docker run -e).
#   PYTHONDONTWRITEBYTECODE  ne sprema .pyc datoteke u kontejner
#   PYTHONUNBUFFERED         ispis odmah ide u "docker logs"
#   DATA_DIR                 mapa u kojoj je SQLite baza
#   PORT                     port aplikacije (Render ga sam postavi)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/data \
    PORT=8080

# WORKDIR: mapa u kojoj se izvode sve sljedeće naredbe. Ako ne postoji, nastane.
WORKDIR /app

# COPY + RUN: prvo samo popis paketa, pa instalacija. Dok se requirements.txt ne
# promijeni, Docker ovaj sloj uzima iz cachea i promjena koda ne instalira sve ponovno.
# --no-cache-dir ne ostavlja preuzete pakete u slici.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# COPY: kod se najčešće mijenja, zato dolazi nakon paketa. Kopira se samo ono što
# aplikaciji treba; .dockerignore dodatno izostavlja testove, .env i lokalnu bazu.
COPY app.py seed.py setup_db.py ./
COPY templates templates
COPY static static

# RUN: sistemski korisnik bez lozinke i mapa za bazu koja pripada njemu.
RUN useradd --system --no-create-home riffrate \
    && mkdir /data \
    && chown riffrate /data

# USER: od ove točke ništa se ne izvodi kao root, što je sigurnije.
USER riffrate

# VOLUME: podaci iz /data žive izvan kontejnera i prežive njegovo brisanje.
VOLUME /data

# EXPOSE: dokumentira port. Prema van ga objavljuje tek "docker run -p".
EXPOSE 8080

# HEALTHCHECK: svakih 30 s provjeri odgovara li aplikacija (stupac STATUS u "docker ps").
# Koristi Python jer slim slika nema curl.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=4)"]

# CMD: naredba pri pokretanju kontejnera. Gunicorn je poslužitelj za produkciju.
# "sh -c" je potreban da se pročita $PORT, a "exec" da Gunicorn izravno dobije
# signal od "docker stop" i uredno se ugasi.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 8 --no-control-socket 'app:create_app()'"]
