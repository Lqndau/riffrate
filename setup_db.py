"""Pripremi bazu iz DATABASE_URL: napravi tablice i početni katalog ako je prazna.

Ne briše i ne mijenja postojeće podatke. Lozinka se nigdje ne ispisuje.
"""

import os
import sys

from sqlalchemy.exc import SQLAlchemyError

if not os.environ.get("DATABASE_URL", "").startswith(("postgres://", "postgresql://")):
    sys.exit("DATABASE_URL nije PostgreSQL adresa. Na Neonu klikni Copy snippet pa pokušaj ponovno.")

from app import Rating, Song, create_app, db  # noqa: E402

try:
    app = create_app()
    with app.app_context():
        print("Baza:", db.engine.url.host, "/", db.engine.url.database)
        print("Pjesama:", Song.query.count(), " Ocjena:", Rating.query.count())
        print("Baza je spremna.")
except SQLAlchemyError as error:
    sys.exit(f"Spajanje nije uspjelo: {str(getattr(error, 'orig', error)).splitlines()[0]}")
