# SPDX-License-Identifier: GPL-3.0-or-later
"""Settlement rules, Selbstbehalt and database upgrades. No GTK needed."""

import sqlite3
from datetime import datetime

import pytest

from docpaid import database
from docpaid.database import Database, Erstattung, Person, Rechnung, RechnungStatus as S

D = datetime(2026, 5, 1)


@pytest.fixture
def db(tmp_path):
    db = Database(tmp_path / "test.db")
    yield db
    db.close()


@pytest.fixture
def anna(db):
    return db.create_person(Person(name="Anna", anteil_beihilfe=0.5, anteil_pkv=0.5, selbstbehalt=500))


def rechnung(db, person, betrag, datum=D, bezahlt=False):
    return db.create_rechnung(Rechnung(person_id=person, datum=datum, arzt="Dr. Test", betrag=betrag,
                                       zahlungsdatum=D if bezahlt else None))


def erstattung(db, rid, wer, betrag=0.0, sb=0.0):
    db.create_erstattung(Erstattung(rechnung_id=rid, einreicher=wer, erstattungsbetrag=betrag,
                                    selbstbehalt_betrag=sb, einreichungsdatum=D, erstattungsdatum=D))


def status(db, rid):
    return db.get_rechnung(rid).status


def test_shares_rounded_to_cents_count_as_reimbursed(db, anna):
    r = rechnung(db, anna, 100.01)
    erstattung(db, r, "Beihilfe", 50.00)
    erstattung(db, r, "PKV", 50.00)
    assert status(db, r) == S.ERSTATTET


def test_float_sums_do_not_matter(db):
    p = db.create_person(Person(name="Kind", anteil_beihilfe=0.8, anteil_pkv=0.2))
    r = rechnung(db, p, 0.3)
    erstattung(db, r, "Beihilfe", 0.1)
    erstattung(db, r, "Beihilfe", 0.14)
    erstattung(db, r, "PKV", 0.06)
    assert status(db, r) == S.ERSTATTET


def test_missing_money_stays_open(db, anna):
    r = rechnung(db, anna, 100.00)
    erstattung(db, r, "Beihilfe", 50.00)
    erstattung(db, r, "PKV", 49.97)
    assert status(db, r) == S.EINGEREICHT


def test_selbstbehalt_settles_invoice(db, anna):
    # Beihilfe pays less than its share; the PKV counts the rest against the
    # Selbstbehalt after receiving the Beihilfebescheid.
    r = rechnung(db, anna, 200.00, bezahlt=True)
    erstattung(db, r, "Beihilfe", 80.00)
    erstattung(db, r, "PKV", 100.00)
    assert status(db, r) == S.BEZAHLT
    erstattung(db, r, "PKV", 0.0, sb=20.00)
    assert status(db, r) == S.ABGESCHLOSSEN

    a = db.get_abrechnung(db.get_rechnung(r))
    assert (a['erstattet'], a['selbstbehalt'], a['offen']) == (18000, 2000, 0)


def test_selbstbehalt_per_year(db, anna):
    r = rechnung(db, anna, 200.00)
    erstattung(db, r, "PKV", 0.0, sb=20.00)
    r = rechnung(db, anna, 50.00, datum=datetime(2025, 12, 20))
    erstattung(db, r, "PKV", 0.0, sb=25.00)
    assert db.get_selbstbehalt_by_year(anna) == {2026: 2000, 2025: 2500}
    assert db.get_person_statistics(anna)['selbstbehalt'] == pytest.approx(45.0)


def test_old_database_is_upgraded_and_statuses_recalculated(tmp_path):
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE person (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, geburtsdatum TEXT,
      anteil_beihilfe REAL NOT NULL, anteil_pkv REAL NOT NULL);
    CREATE TABLE rechnung (id INTEGER PRIMARY KEY AUTOINCREMENT, person_id INTEGER NOT NULL, datum TEXT NOT NULL,
      arzt TEXT NOT NULL, betrag REAL NOT NULL, faelligkeit TEXT, zahlungsdatum TEXT, kategorie TEXT,
      dokument_pfad TEXT, status TEXT NOT NULL);
    CREATE TABLE erstattung (id INTEGER PRIMARY KEY AUTOINCREMENT, rechnung_id INTEGER NOT NULL,
      einreicher TEXT NOT NULL, einreichungsdatum TEXT, erstattungsdatum TEXT, erstattungsbetrag REAL NOT NULL);
    INSERT INTO person VALUES (1,'Alt',NULL,0.5,0.5);
    INSERT INTO rechnung VALUES (1,1,'2026-03-01T00:00:00','Dr. Rund',100.01,NULL,NULL,NULL,NULL,'eingereicht');
    INSERT INTO erstattung VALUES (1,1,'Beihilfe','2026-03-02T00:00:00','2026-03-10T00:00:00',50.0);
    INSERT INTO erstattung VALUES (2,1,'PKV','2026-03-02T00:00:00','2026-03-12T00:00:00',50.0);
    """)
    c.commit()
    c.close()

    db = Database(path)
    assert db.get_person(1).selbstbehalt == 0
    assert db.get_erstattungen_by_rechnung(1)[0].selbstbehalt_betrag == 0
    assert db.get_rechnung(1).status == S.ERSTATTET
    db.close()


def test_database_lives_below_xdg_data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "app-data"))
    path = database.default_db_path()
    assert path == tmp_path / "app-data/docpaid/rechnungen.db"
    assert path.parent.is_dir()


# ---------- export / import ----------

def test_export_import_round_trip(tmp_path, db, anna):
    r = rechnung(db, anna, 200.00)
    erstattung(db, r, "PKV", 0.0, sb=20.00)
    backup = tmp_path / "backup.db"
    db.export_to(backup)
    assert Database.check_import_file(backup) == {'person': 1, 'rechnung': 1, 'erstattung': 1}

    other = Database(tmp_path / "other.db")
    other.create_person(Person(name="Wird ersetzt", anteil_beihilfe=0.5, anteil_pkv=0.5))
    safety = other.import_from(backup)
    assert [p.name for p in other.get_all_persons()] == ["Anna"]
    assert other.get_selbstbehalt_by_year(anna) == {2026: 2000}
    # the replaced data was kept as a safety copy
    assert Database.check_import_file(safety)['person'] == 1
    assert safety.parent == tmp_path and "vor-import" in safety.name
    other.close()


def test_export_overwrites_existing_file(tmp_path, db, anna):
    target = tmp_path / "backup.db"
    target.write_text("old content")
    db.export_to(target)
    assert Database.check_import_file(target)['person'] == 1


@pytest.mark.parametrize("content", [b"", b"hello world", b"SQLite format 3\x00" + b"\x00" * 100])
def test_import_rejects_other_files(tmp_path, db, anna, content):
    bad = tmp_path / "bad.db"
    bad.write_bytes(content)
    with pytest.raises(ValueError):
        db.import_from(bad)
    assert [p.name for p in db.get_all_persons()] == ["Anna"]


def test_import_rejects_other_sqlite_databases(tmp_path, db):
    other = tmp_path / "other.db"
    c = sqlite3.connect(other)
    c.execute("CREATE TABLE notes (id INTEGER)")
    c.commit()
    c.close()
    with pytest.raises(ValueError, match="keine Docpaid-Datenbank"):
        Database.check_import_file(other)


def test_import_of_old_version_is_upgraded(tmp_path, db):
    old = tmp_path / "old version.db"  # space in the name on purpose
    c = sqlite3.connect(old)
    c.executescript("""
    CREATE TABLE person (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, geburtsdatum TEXT,
      anteil_beihilfe REAL NOT NULL, anteil_pkv REAL NOT NULL);
    CREATE TABLE rechnung (id INTEGER PRIMARY KEY AUTOINCREMENT, person_id INTEGER NOT NULL, datum TEXT NOT NULL,
      arzt TEXT NOT NULL, betrag REAL NOT NULL, faelligkeit TEXT, zahlungsdatum TEXT, kategorie TEXT,
      dokument_pfad TEXT, status TEXT NOT NULL);
    CREATE TABLE erstattung (id INTEGER PRIMARY KEY AUTOINCREMENT, rechnung_id INTEGER NOT NULL,
      einreicher TEXT NOT NULL, einreichungsdatum TEXT, erstattungsdatum TEXT, erstattungsbetrag REAL NOT NULL);
    INSERT INTO person VALUES (1,'Alt',NULL,0.5,0.5);
    INSERT INTO rechnung VALUES (1,1,'2026-03-01T00:00:00','Dr. Rund',100.01,NULL,NULL,NULL,NULL,'offen');
    INSERT INTO erstattung VALUES (1,1,'Beihilfe','2026-03-02T00:00:00','2026-03-10T00:00:00',50.0);
    INSERT INTO erstattung VALUES (2,1,'PKV','2026-03-02T00:00:00','2026-03-12T00:00:00',50.0);
    """)
    c.commit()
    c.close()
    db.import_from(old)
    assert db.get_person(1).selbstbehalt == 0
    assert db.get_rechnung(1).status == S.ERSTATTET


# ---------- manual closing ----------

def test_manual_close_with_uncovered_rest(db, anna):
    r = rechnung(db, anna, 250.00)
    erstattung(db, r, "Beihilfe", 100.00)
    erstattung(db, r, "PKV", 125.00)
    erstattung(db, r, "PKV", 0.0, sb=10.00)
    assert status(db, r) == S.EINGEREICHT
    assert db.get_abrechnung(db.get_rechnung(r))['offen'] == 1500

    db.set_manuell_abgeschlossen(r, True)
    assert status(db, r) == S.ABGESCHLOSSEN
    a = db.get_abrechnung(db.get_rechnung(r))
    assert (a['offen'], a['eigenanteil'], a['manuell_abgeschlossen']) == (0, 1500, True)

    st = db.get_person_statistics(anna)
    assert st['offen'] == 0 and st['eigenanteil'] == pytest.approx(15.0)
    assert db.get_overall_statistics()['eigenanteil'] == pytest.approx(15.0)

    db.set_manuell_abgeschlossen(r, False)
    assert status(db, r) == S.EINGEREICHT
    a = db.get_abrechnung(db.get_rechnung(r))
    assert (a['offen'], a['eigenanteil']) == (1500, 0)


def test_manual_close_survives_editing_the_invoice(db, anna):
    r = rechnung(db, anna, 80.00)
    db.set_manuell_abgeschlossen(r, True)
    inv = db.get_rechnung(r)
    inv.arzt = "Dr. Geändert"
    db.update_rechnung(inv)
    db.update_rechnung_status(r)
    assert db.get_rechnung(r).manuell_abgeschlossen and status(db, r) == S.ABGESCHLOSSEN


def test_manual_close_is_kept_in_export(tmp_path, db, anna):
    r = rechnung(db, anna, 80.00)
    db.set_manuell_abgeschlossen(r, True)
    backup = tmp_path / "b.db"
    db.export_to(backup)
    other = Database(tmp_path / "o.db")
    other.import_from(backup)
    assert other.get_rechnung(r).manuell_abgeschlossen
    other.close()
