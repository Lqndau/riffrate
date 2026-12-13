# RiffRate

Web aplikacija za ocjenjivanje glazbe. Autor: Lean Landau.

- **Web aplikacija:** <https://riffrate.online>
- **Docker slika:** <https://hub.docker.com/r/lqndau/riffrate>

Svaka pjesma dobiva četiri ocjene od 1 do 10 (riff, izvedba, produkcija, replay), a ukupna ocjena je njihov prosjek. Ocjene se prikazuju kao prsti na vratu gitare: viša ocjena, dalje polje.

Backend je Python Flask. Sam kontejner koristi SQLite, a Docker Compose uz aplikaciju pokreće PostgreSQL.

## Pokretanje

### Docker Compose (aplikacija + PostgreSQL)

```bash
cp .env.example .env      # upiši ime, e-mail i svoju sliku
docker compose up -d --build
docker compose ps
```

Aplikacija je na <http://localhost:8080>, a u Docker labu na `http://stNN-8080.37.27.193.216.sslip.io`.

```bash
docker compose down       # podaci ostaju u volumenu postgres_data
docker compose down -v    # briše i podatke
```

### Samo jedan kontejner (SQLite u volumenu)

```bash
docker build -t riffrate:v1.0 .
docker run -d --name riffrate -p 8080:8080 -v riffrate-data:/data \
  -e AUTHOR_NAME="Lean Landau" riffrate:v1.0
```

### Bez Dockera

```bash
python -m pip install -r requirements-dev.txt
python app.py
python -m pytest
```

## Objava

### 1. Docker Hub

Umjesto `korisnik` upiši svoje korisničko ime.

```bash
docker login
docker build -t korisnik/riffrate:v1.0 .
docker push korisnik/riffrate:v1.0
```

### 2. Render

1. New, Web Service, Existing Image: `korisnik/riffrate:v1.0`
2. Instance type: Free
3. Pod Environment dodaj `AUTHOR_NAME` i ostalo iz tablice ispod. `PORT` ne treba, Render ga sam postavi.
4. Health Check Path: `/health`

Besplatni Render nema trajni disk, pa se SQLite baza vrati na početni katalog pri svakom gašenju ili novom deployu. Zato aplikaciju na Renderu spoji na PostgreSQL, kako piše u nastavku.

### 3. Vlastita domena

Aplikacija koristi domenu `riffrate.online`, registriranu na Namecheapu.

1. Na Renderu otvori servis, pa Settings, Custom Domains, i dodaj `riffrate.online`. Render sam doda i `www.riffrate.online`.
2. Na Namecheapu pod Advanced DNS obriši postojeće zapise za `@` i `www`, pa dodaj ove:

   | Type | Host | Value |
   |---|---|---|
   | `A` | `@` | `216.24.57.1` |
   | `CNAME` | `www` | `lean-landau-riffrate.onrender.com` |

3. Na Renderu klikni Verify. HTTPS certifikat Render izda sam.

### 4. Privremena javna adresa (Cloudflare tunel)

```bash
docker run --rm --network host cloudflare/cloudflared:latest tunnel --url http://localhost:8080
```

Na Docker Desktopu izostavi `--network host` i koristi `http://host.docker.internal:8080`.

## PostgreSQL baza

U bazu se spremaju sve pjesme (tablica `songs`) i sve ocjene s komentarima (tablica `ratings`). Tablice i početni katalog aplikacija napravi sama kad se prvi put spoji na praznu bazu.

### Lokalno ili u Docker labu

Ne treba ništa podešavati: `docker compose up -d --build` pokrene i bazu, a podaci su u volumenu `postgres_data`.

```bash
# sve ocjene
docker compose exec db psql -U riffrate -c "SELECT s.title, r.nickname, r.comment FROM ratings r JOIN songs s ON s.id = r.song_id;"

# sigurnosna kopija
docker compose exec -T db pg_dump -U riffrate riffrate > kopija.sql
```

### U oblaku (Neon), za aplikaciju na Renderu

Besplatna PostgreSQL baza na samom Renderu istječe nakon 30 dana. Neon ima besplatni plan bez tog roka i bez kartice.

1. Otvori račun na <https://neon.com> i napravi projekt `riffrate`. Za regiju odaberi Frankfurt, a istu regiju odaberi i na Renderu.
2. Klikni Connect i kopiraj adresu koja počinje s `postgresql://`.
3. Na Renderu otvori svoj servis, pa Environment, i dodaj varijablu `DATABASE_URL` s tom adresom.
4. Spremi i pričekaj deploy. Na stranici O autoru pod Baza mora pisati PostgreSQL.

U adresi je lozinka baze. Ne stavljaj je u kod, na GitHub ni u Docker sliku.

Podatke možeš gledati na Neonu pod Tables ili upitom u SQL Editoru:

```sql
SELECT s.title, r.nickname, r.riff, r.performance, r.production, r.replay, r.comment
FROM ratings r JOIN songs s ON s.id = r.song_id
ORDER BY r.updated_at DESC;
```

## Postavke

| Varijabla | Značenje | Zadano |
|---|---|---|
| `AUTHOR_NAME`, `AUTHOR_BIO` | Stranica O autoru | Lean Landau |
| `AUTHOR_EMAIL` | E-mail, prikazuje se tek na klik | skriven |
| `DOCKER_IMAGE` | Poveznica na Docker Hub, npr. `korisnik/riffrate` | skriveno |
| `DATABASE_URL` | PostgreSQL adresa | SQLite u `DATA_DIR` |
| `DATA_DIR` | Mapa za SQLite | `/data` u kontejneru |
| `SEED_DEMO` | `0` isključuje početne pjesme i demo ocjene | `1` |
| `ADMIN_TOKEN` | Uključuje brisanje pjesama | isključeno |
| `PORT` | Port aplikacije | `8080` |

Brisanje neprimjerenog unosa:

```bash
curl -X DELETE -H "X-Admin-Token: tvoj-token" http://localhost:8080/api/songs/13
```

## Što je s kojih vježbi

| Vježba | U projektu |
|---|---|
| 04 Docker osnove | pokretanje, logovi i čišćenje kontejnera |
| 05 Dockerfile | `python:3.12-slim`, slojevi za cache, `ENV`, `USER`, `CMD` |
| 06 Networking i volumes | vlastita bridge mreža, baza bez objavljenog porta, imenovani volumeni |
| 08 Objava slika, cloud | Docker Hub, Render, Cloudflare tunel |
| 09 Compose | `docker-compose.yml` s web i db servisom |

## API

| Putanja | Vraća |
|---|---|
| `GET /api/songs` | sve pjesme s prosjecima |
| `GET /api/stats` | broj pjesama, ocjena i izvođača te najbolju pjesmu |
| `GET /health` | provjeru aplikacije i baze |

Početne pjesme su stvarne, a ocjene uz njih su izmišljene i na stranici nose oznaku „demo”.
