"""Početni katalog. Pjesme su stvarne, a ocjene su demo (oznaka "demo" na stranici)."""

from datetime import datetime, timedelta, timezone

# naslov, izvođač, album ili izdanje, godina, žanr
SONGS = [
    ("Smoke on the Water", "Deep Purple", "Machine Head", 1972, "Rock"),
    ("Bohemian Rhapsody", "Queen", "A Night at the Opera", 1975, "Rock"),
    ("Balkan", "Azra", "singl", 1979, "Rock"),
    ("Master of Puppets", "Metallica", "Master of Puppets", 1986, "Metal"),
    ("Take Five", "The Dave Brubeck Quartet", "Time Out", 1959, "Jazz"),
    ("Billie Jean", "Michael Jackson", "Thriller", 1982, "Pop"),
    ("Smells Like Teen Spirit", "Nirvana", "Nevermind", 1991, "Rock"),
    ("Seven Nation Army", "The White Stripes", "Elephant", 2003, "Rock"),
    ("Lose Yourself", "Eminem", "8 Mile", 2002, "Hip-hop"),
    ("Get Lucky", "Daft Punk", "Random Access Memories", 2013, "Elektronika"),
    ("Mama ŠČ!", "Let 3", "singl", 2023, "Rock"),
    ("Rim Tim Tagi Dim", "Baby Lasagna", "singl", 2024, "Elektronika"),
]

# indeks pjesme, nadimak, riff, izvedba, produkcija, replay, komentar
RATINGS = [
    (0, "demo_ana", 10, 8, 7, 6, "Prvi riff koji svatko nauči."),
    (0, "demo_ivan", 10, 8, 8, 8, ""),
    (1, "demo_ana", 8, 10, 10, 9, "Šest minuta, a nijedna viška."),
    (1, "demo_luka", 9, 10, 9, 7, ""),
    (2, "demo_ivan", 8, 8, 5, 9, "Snimka je sirova, ali baš zato radi."),
    (3, "demo_luka", 10, 9, 8, 8, "Desna ruka zaslužuje odmor."),
    (4, "demo_ana", 9, 10, 9, 8, "Pet četvrtina, a svejedno lupkaš nogom."),
    (5, "demo_ivan", 9, 9, 10, 9, "Bas linija nosi sve."),
    (6, "demo_luka", 9, 7, 7, 6, ""),
    (7, "demo_ana", 10, 6, 6, 4, "Riff super, ali čula sam ga previše puta."),
    (8, "demo_ivan", 7, 9, 8, 8, ""),
    (9, "demo_luka", 7, 8, 10, 5, "Produkcija bez greške."),
    (10, "demo_ana", 5, 8, 5, 3, "Uživo bolje nego na snimci."),
    (11, "demo_ivan", 7, 7, 7, 9, "Zalijepi se odmah."),
]


def seed(db, Song, Rating):
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    start = today - timedelta(days=len(RATINGS))
    songs = [Song(title=t, artist=a, album=al, year=y, genre=ge)
             for t, a, al, y, ge in SONGS]
    db.session.add_all(songs)
    db.session.flush()
    for i, (song, nick, riff, perf, prod, replay, comment) in enumerate(RATINGS):
        db.session.add(Rating(
            song_id=songs[song].id, voter=f"demo-{nick}", nickname=nick, riff=riff,
            performance=perf, production=prod, replay=replay, comment=comment,
            demo=True, updated_at=start + timedelta(days=i)))
    db.session.commit()
