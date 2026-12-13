"""RiffRate - aplikacija za ocjenjivanje glazbe (Flask + SQLite ili PostgreSQL)."""

import hmac
import os
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, url_for)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError

BASE_DIR = Path(__file__).resolve().parent

GENRES = ["Rock", "Metal", "Pop", "Elektronika", "Hip-hop", "Trep", "Jazz", "Punk",
          "Folk", "R&B", "Klasika", "Ostalo"]

# Četiri kriterija = četiri žice na vratu gitare.
CRITERIA = [
    ("riff", "Riff", "Melodija koja ostane u glavi"),
    ("performance", "Izvedba", "Sviranje i vokal"),
    ("production", "Produkcija", "Zvuk snimke i miks"),
    ("replay", "Replay", "Koliko je puštaš ispočetka"),
]

# Početni ritam na stranici O autoru: 16 koraka po instrumentu, x = udarac.
BEAT = [
    ("hat", "Hi-hat", "x.x.x.x.x.x.x.x."),
    ("roll", "Hat roll", "......x.......xx"),
    ("snare", "Snare", "........x......."),
    ("808", "808", "x..x......x..x.."),
]

SORTS = {
    "ocjena": "Najbolje",
    "broj": "Najviše ocjena",
    "novo": "Zadnje dodane",
    "godina": "Najstarije",
}

MAX_SONGS_PER_DAY = 10  # po pregledniku, da katalog ne zatrpa jedna osoba

db = SQLAlchemy()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Song(db.Model):
    __tablename__ = "songs"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    artist = db.Column(db.String(120), nullable=False)
    album = db.Column(db.String(120), nullable=False, default="")
    year = db.Column(db.Integer, nullable=False)
    genre = db.Column(db.String(30), nullable=False)
    added_by = db.Column(db.String(36), index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    ratings = db.relationship("Rating", back_populates="song",
                              cascade="all, delete-orphan")


class Rating(db.Model):
    __tablename__ = "ratings"
    # Jedan preglednik ima jednu ocjenu po pjesmi; nova ocjena mijenja staru.
    __table_args__ = (db.UniqueConstraint("song_id", "voter"),)
    id = db.Column(db.Integer, primary_key=True)
    song_id = db.Column(db.Integer, db.ForeignKey("songs.id"), nullable=False)
    voter = db.Column(db.String(36), nullable=False)
    nickname = db.Column(db.String(30), nullable=False)
    riff = db.Column(db.Integer, nullable=False)
    performance = db.Column(db.Integer, nullable=False)
    production = db.Column(db.Integer, nullable=False)
    replay = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(500), nullable=False, default="")
    demo = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=now)
    song = db.relationship("Song", back_populates="ratings")

    @property
    def total(self):
        return (self.riff + self.performance + self.production + self.replay) / 4


# --- pomoćne funkcije -------------------------------------------------------

def database_url():
    url = os.environ.get("DATABASE_URL")
    if not url:
        data_dir = Path(os.environ.get("DATA_DIR", BASE_DIR / "data"))
        data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(data_dir / 'riffrate.db').as_posix()}"
    # Render i slični servisi daju postgres://, a SQLAlchemy traži ime drivera.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def normalize(value):
    """Mala slova bez kvačica: 'Maljčiki' se nađe i upitom 'maljciki'."""
    value = value.casefold().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", value)
                   if not unicodedata.combining(c))


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {few}"
    return f"{n} {many}"


def score(value):
    """Jedna decimala, zarez, zaokruživanje 8,25 -> 8,3 (isto kao u app.js)."""
    if value is None:
        return "–"
    return f"{int(value * 10 + 0.5 + 1e-9) / 10:.1f}".replace(".", ",")


def song_rows():
    """Sve pjesme s prosjecima kao lista rječnika."""
    averages = [func.avg(getattr(Rating, key)) for key, _, _ in CRITERIA]
    query = (db.session.query(Song, func.count(Rating.id),
                              func.max(Rating.updated_at), *averages)
             .outerjoin(Rating).group_by(Song.id))
    rows = []
    for song, count, last_rated, *values in query:
        scores = {key: float(v) if count else None
                  for (key, _, _), v in zip(CRITERIA, values)}
        rows.append({
            "id": song.id, "title": song.title, "artist": song.artist,
            "album": song.album, "year": song.year, "genre": song.genre,
            "count": count, "scores": scores,
            "total": sum(scores.values()) / len(scores) if count else None,
            "last_rated": last_rated, "created_at": song.created_at,
        })
    return rows


def sort_rows(rows, sort):
    keys = {
        "ocjena": lambda r: (-(r["total"] or 0), -r["count"], r["id"]),
        "broj": lambda r: (-r["count"], -(r["total"] or 0), r["id"]),
        "novo": lambda r: -r["id"],
        "godina": lambda r: (r["year"], r["id"]),
    }
    return sorted(rows, key=keys[sort])


def stats(rows):
    rated = [r for r in rows if r["count"]]
    best = sort_rows(rated, "ocjena")[0] if rated else None
    return {
        "songs": len(rows),
        "ratings": sum(r["count"] for r in rows),
        "artists": len({normalize(r["artist"]) for r in rows}),
        "best": best,
    }


def clean(name, limit):
    return " ".join(request.form.get(name, "").split())[:limit + 1]


def read_song_form():
    form = {"title": clean("title", 120), "artist": clean("artist", 120),
            "album": clean("album", 120), "year": clean("year", 10),
            "genre": clean("genre", 30)}
    errors = {}
    if not form["title"]:
        errors["title"] = "Upiši naslov pjesme."
    if not form["artist"]:
        errors["artist"] = "Upiši izvođača."
    for key in ("title", "artist", "album"):
        if len(form[key]) > 120:
            errors[key] = "Najviše 120 znakova."
    if not (form["year"].isascii() and form["year"].isdigit()
            and 1000 <= int(form["year"]) <= now().year + 1):
        errors["year"] = f"Upiši godinu između 1000 i {now().year + 1}."
    if form["genre"] not in GENRES:
        errors["genre"] = "Odaberi žanr s popisa."
    return form, errors


def read_rating_form():
    form = {"nickname": clean("nickname", 30), "comment": clean("comment", 500)}
    errors = {}
    if not form["nickname"]:
        errors["nickname"] = "Upiši nadimak."
    elif len(form["nickname"]) > 30:
        errors["nickname"] = "Nadimak može imati najviše 30 znakova."
    if len(form["comment"]) > 500:
        errors["comment"] = "Komentar može imati najviše 500 znakova."
    for key, label, _ in CRITERIA:
        raw = request.form.get(key, "")
        if raw.isascii() and raw.isdigit() and 1 <= int(raw) <= 10:
            form[key] = int(raw)
        else:
            form[key] = 5
            errors[key] = f"{label}: odaberi ocjenu od 1 do 10."
    return form, errors


def save_rating(song_id, form):
    """Upiše ili promijeni ocjenu. Vraća True ako je ocjena nova."""
    for _ in range(2):
        rating = Rating.query.filter_by(song_id=song_id, voter=g.voter).first()
        created = rating is None
        if created:
            rating = Rating(song_id=song_id, voter=g.voter)
            db.session.add(rating)
        for key, value in form.items():
            setattr(rating, key, value)
        rating.updated_at = now()
        try:
            db.session.commit()
            return created
        except IntegrityError:  # dvostruki klik: drugi zahtjev mijenja prvi
            db.session.rollback()
    abort(409)


# --- aplikacija -------------------------------------------------------------

def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=None,
        SECRET_KEY=os.environ.get("SECRET_KEY") or os.urandom(32),
        SESSION_COOKIE_SAMESITE="Lax",
        MAX_CONTENT_LENGTH=32 * 1024,
        SEED_DEMO=os.environ.get("SEED_DEMO", "1") != "0",
        ADMIN_TOKEN=os.environ.get("ADMIN_TOKEN", ""),
        AUTHOR={
            "name": os.environ.get("AUTHOR_NAME", "Lean Landau"),
            "email": os.environ.get("AUTHOR_EMAIL", ""),
            "bio": os.environ.get(
                "AUTHOR_BIO", "3. godina informatike, FIDIT, Sveučilište u Rijeci."),
            "image": os.environ.get("DOCKER_IMAGE", ""),
        },
    )
    app.config.update(config or {})
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        app.config["SQLALCHEMY_DATABASE_URI"] or database_url())
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
        # Baza u oblaku zaspi ili se ponovno pokrene i prekine stare veze, pa se
        # svaka veza provjeri prije upotrebe. prepare_threshold=None je potreban
        # kad je između aplikacije i baze pooler (PgBouncer).
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "pool_pre_ping": True,
            "pool_recycle": 300,
            "connect_args": {"prepare_threshold": None, "connect_timeout": 15},
        }
    db.init_app(app)

    with app.app_context():
        db.create_all()
        if app.config["SEED_DEMO"] and not db.session.query(Song.id).first():
            from seed import seed
            seed(db, Song, Rating)

    app.jinja_env.filters["score"] = score
    app.jinja_env.globals.update(plural=plural, CRITERIA=CRITERIA)

    @app.before_request
    def identify_voter():
        try:
            g.voter = str(uuid.UUID(request.cookies.get("riffrate_id", "")))
            g.new_voter = False
        except ValueError:
            g.voter, g.new_voter = str(uuid.uuid4()), True

    @app.after_request
    def finish(response):
        if g.get("new_voter") and request.endpoint not in ("static", "health"):
            response.set_cookie("riffrate_id", g.voter, max_age=365 * 24 * 3600,
                                httponly=True, samesite="Lax",
                                secure=request.headers.get(
                                    "X-Forwarded-Proto", request.scheme) == "https")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.get("/")
    def index():
        rows = song_rows()
        q = request.args.get("q", "").strip()[:80]
        genre = request.args.get("zanr", "")
        sort = request.args.get("sort", "ocjena")
        sort = sort if sort in SORTS else "ocjena"
        shown = rows
        if genre in GENRES:
            shown = [r for r in shown if r["genre"] == genre]
        else:
            genre = ""
        for word in normalize(q).split():
            shown = [r for r in shown
                     if word in normalize(f"{r['title']} {r['artist']} {r['album']}")]
        latest = sorted((r for r in rows if r["count"]),
                        key=lambda r: (r["last_rated"], r["id"]), reverse=True)[:6]
        used = {r["genre"] for r in rows}
        return render_template(
            "index.html", rows=sort_rows(shown, sort), latest=latest,
            stats=stats(rows), q=q, genre=genre, sort=sort, sorts=SORTS,
            genres=[x for x in GENRES if x in used])

    @app.route("/pjesma/<int:song_id>", methods=["GET", "POST"])
    def song(song_id):
        row = next((r for r in song_rows() if r["id"] == song_id), None)
        if row is None:
            abort(404)
        mine = Rating.query.filter_by(song_id=song_id, voter=g.voter).first()
        errors = {}
        if request.method == "POST":
            form, errors = read_rating_form()
            if not errors:
                created = save_rating(song_id, form)
                flash("Ocjena je spremljena." if created else "Ocjena je promijenjena.")
                response = redirect(url_for("song", song_id=song_id) + "#ocjene")
                return response
        elif mine:
            form = {key: getattr(mine, key) for key in
                    ("nickname", "comment", *(c[0] for c in CRITERIA))}
        else:
            last = (Rating.query.filter_by(voter=g.voter)
                    .order_by(Rating.updated_at.desc()).first())
            form = {"nickname": last.nickname if last else "", "comment": "",
                    **{key: 5 for key, _, _ in CRITERIA}}
        ratings = (Rating.query.filter_by(song_id=song_id)
                   .order_by(Rating.updated_at.desc(), Rating.id.desc()).all())
        return render_template("song.html", song=row, ratings=ratings, mine=mine,
                               form=form, errors=errors), 422 if errors else 200

    @app.route("/nova", methods=["GET", "POST"])
    def new_song():
        form, errors = {"genre": ""}, {}
        if request.method == "POST":
            form, errors = read_song_form()
            if not errors:
                wanted = (normalize(form["title"]), normalize(form["artist"]))
                for existing in Song.query:
                    if (normalize(existing.title), normalize(existing.artist)) == wanted:
                        flash("Ta je pjesma već u katalogu. Ocijeni je ovdje.")
                        return redirect(url_for("song", song_id=existing.id))
                recent = Song.query.filter(
                    Song.added_by == g.voter,
                    Song.created_at > now() - timedelta(days=1)).count()
                if recent >= MAX_SONGS_PER_DAY:
                    errors["form"] = (f"Dnevno možeš dodati najviše "
                                      f"{MAX_SONGS_PER_DAY} pjesama. Nastavi sutra.")
            if not errors:
                added = Song(**{**form, "year": int(form["year"])}, added_by=g.voter)
                db.session.add(added)
                db.session.commit()
                flash("Pjesma je dodana. Daj joj prvu ocjenu.")
                return redirect(url_for("song", song_id=added.id))
        return render_template("new.html", form=form, errors=errors,
                               genres=GENRES), 422 if errors else 200

    @app.get("/o-autoru")
    def about():
        author = app.config["AUTHOR"]
        # Adresa ide u HTML obrnuto, pa je jednostavni botovi ne pročitaju.
        return render_template("about.html", author=author,
                               email_reversed=author["email"][::-1],
                               stats=stats(song_rows()), beat=BEAT,
                               database=db.engine.dialect.name)

    # --- JSON API ---

    def as_json(row):
        return {**{k: row[k] for k in ("id", "title", "artist", "album", "year",
                                       "genre", "count")},
                "total": None if row["total"] is None else round(row["total"], 2),
                "scores": {k: None if v is None else round(v, 2)
                           for k, v in row["scores"].items()}}

    @app.get("/api/songs")
    def api_songs():
        return jsonify([as_json(r) for r in sort_rows(song_rows(), "ocjena")])

    @app.get("/api/stats")
    def api_stats():
        data = stats(song_rows())
        return jsonify({**data, "best": as_json(data["best"]) if data["best"] else None})

    @app.delete("/api/songs/<int:song_id>")
    def api_delete_song(song_id):
        """Brisanje neprimjerenih unosa; radi samo ako je postavljen ADMIN_TOKEN."""
        token = app.config["ADMIN_TOKEN"]
        given = request.headers.get("X-Admin-Token", "")
        if not token or not hmac.compare_digest(token.encode(), given.encode()):
            abort(403)
        db.session.delete(db.get_or_404(Song, song_id))
        db.session.commit()
        return "", 204

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok")

    @app.errorhandler(404)
    def not_found(_):
        return render_template("404.html"), 404

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 8080)))
