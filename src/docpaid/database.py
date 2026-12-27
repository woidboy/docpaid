import os
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum


def to_cents(value) -> int:
    """Convert a Euro amount to whole cents (commercial rounding).

    All comparisons of money are done in cents to avoid floating point
    errors such as 0.1 + 0.2 != 0.3.
    """
    if value is None:
        return 0
    return int((Decimal(str(value)) * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def from_cents(cents: int) -> float:
    """Convert whole cents back to a Euro amount"""
    return cents / 100


class RechnungStatus(Enum):
    OFFEN = "offen"
    EINGEREICHT = "eingereicht"
    ERSTATTET = "erstattet"
    BEZAHLT = "bezahlt"
    ABGESCHLOSSEN = "abgeschlossen"

@dataclass
class Person:
    name: str
    anteil_beihilfe: float
    anteil_pkv: float
    id: Optional[int] = None
    geburtsdatum: Optional[datetime] = None
    selbstbehalt: float = 0.0  # yearly PKV deductible (Selbstbehalt), 0 = none


@dataclass
class Rechnung:
    person_id: int
    datum: datetime
    arzt: str
    betrag: float
    id: Optional[int] = None
    faelligkeit: Optional[datetime] = None
    zahlungsdatum: Optional[datetime] = None
    kategorie: Optional[str] = None
    dokument_pfad: Optional[str] = None
    status: RechnungStatus = RechnungStatus.OFFEN
    # Closed by hand although not everything was reimbursed; the rest is
    # carried by the insured person (Eigenanteil)
    manuell_abgeschlossen: bool = False

    @property
    def is_overdue(self) -> bool:
        if not self.faelligkeit:
            return False
        return datetime.now() > self.faelligkeit and self.status != RechnungStatus.BEZAHLT


@dataclass
class Erstattung:
    rechnung_id: int
    einreicher: str  # "PKV" or "Beihilfe"
    erstattungsbetrag: float
    id: Optional[int] = None
    einreichungsdatum: Optional[datetime] = None
    erstattungsdatum: Optional[datetime] = None
    # Amount the insurer did not pay out but counted against the Selbstbehalt
    selbstbehalt_betrag: float = 0.0


DB_FILE_NAME = "rechnungen.db"


def default_db_path() -> Path:
    """Database location below $XDG_DATA_HOME.

    In the Flatpak, XDG_DATA_HOME points to ~/.var/app/<app id>/data, so the
    database lives in the app's own folder and needs no file system access.
    """
    from . import DATA_DIR_NAME

    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    db_path = data_home / DATA_DIR_NAME / DB_FILE_NAME
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return db_path


class Database:
    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            db_path = default_db_path()
        
        self.db_path = db_path
        self.connection = sqlite3.connect(str(db_path))
        self.connection.row_factory = sqlite3.Row
        self._create_tables()
        # Statuses stored by older versions may be outdated (e.g. rounding
        # errors), so they are recalculated once on every start.
        self.recalculate_all_statuses()

    def _create_tables(self):
        cursor = self.connection.cursor()
        
        # Person table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS person (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                geburtsdatum TEXT,
                anteil_beihilfe REAL NOT NULL,
                anteil_pkv REAL NOT NULL
            )
        """)
        
        # Rechnung table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rechnung (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_id INTEGER NOT NULL,
                datum TEXT NOT NULL,
                arzt TEXT NOT NULL,
                betrag REAL NOT NULL,
                faelligkeit TEXT,
                zahlungsdatum TEXT,
                kategorie TEXT,
                dokument_pfad TEXT,
                status TEXT NOT NULL,
                FOREIGN KEY (person_id) REFERENCES person (id) ON DELETE CASCADE
            )
        """)
        
        # Erstattung table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS erstattung (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rechnung_id INTEGER NOT NULL,
                einreicher TEXT NOT NULL,
                einreichungsdatum TEXT,
                erstattungsdatum TEXT,
                erstattungsbetrag REAL NOT NULL,
                FOREIGN KEY (rechnung_id) REFERENCES rechnung (id) ON DELETE CASCADE
            )
        """)
        
        self.connection.commit()
        self._migrate()

    def _migrate(self):
        """Add columns introduced after the first release to existing databases"""
        cursor = self.connection.cursor()
        new_columns = {
            'person': [("selbstbehalt", "REAL NOT NULL DEFAULT 0")],
            'rechnung': [("manuell_abgeschlossen", "INTEGER NOT NULL DEFAULT 0")],
            'erstattung': [("selbstbehalt_betrag", "REAL NOT NULL DEFAULT 0")],
        }
        for table, columns in new_columns.items():
            cursor.execute(f"PRAGMA table_info({table})")
            existing = {row['name'] for row in cursor.fetchall()}
            for name, definition in columns:
                if name not in existing:
                    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
        self.connection.commit()

    def _row_to_person(self, row) -> Person:
        return Person(
            id=row['id'],
            name=row['name'],
            geburtsdatum=datetime.fromisoformat(row['geburtsdatum']) if row['geburtsdatum'] else None,
            anteil_beihilfe=row['anteil_beihilfe'],
            anteil_pkv=row['anteil_pkv'],
            selbstbehalt=row['selbstbehalt'] or 0.0
        )

    # ========== PERSON OPERATIONS ==========
    
    def create_person(self, person: Person) -> int:
        cursor = self.connection.cursor()
        cursor.execute("""
            INSERT INTO person (name, geburtsdatum, anteil_beihilfe, anteil_pkv, selbstbehalt)
            VALUES (?, ?, ?, ?, ?)
        """, (
            person.name,
            person.geburtsdatum.isoformat() if person.geburtsdatum else None,
            person.anteil_beihilfe,
            person.anteil_pkv,
            person.selbstbehalt or 0.0
        ))
        self.connection.commit()
        return cursor.lastrowid

    def get_all_persons(self) -> List[Person]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM person ORDER BY name")
        return [self._row_to_person(row) for row in cursor.fetchall()]

    def get_person(self, person_id: int) -> Optional[Person]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM person WHERE id = ?", (person_id,))
        row = cursor.fetchone()
        
        if not row:
            return None
        
        return self._row_to_person(row)

    def update_person(self, person: Person):
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE person 
            SET name = ?, geburtsdatum = ?, anteil_beihilfe = ?, anteil_pkv = ?, selbstbehalt = ?
            WHERE id = ?
        """, (
            person.name,
            person.geburtsdatum.isoformat() if person.geburtsdatum else None,
            person.anteil_beihilfe,
            person.anteil_pkv,
            person.selbstbehalt or 0.0,
            person.id
        ))
        self.connection.commit()

    def delete_person(self, person_id: int):
        cursor = self.connection.cursor()
        cursor.execute("DELETE FROM person WHERE id = ?", (person_id,))
        self.connection.commit()

    # ========== RECHNUNG OPERATIONS ==========
    
    def create_rechnung(self, rechnung: Rechnung) -> int:
        cursor = self.connection.cursor()
        cursor.execute("""
            INSERT INTO rechnung (person_id, datum, arzt, betrag, faelligkeit, zahlungsdatum, kategorie, dokument_pfad, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rechnung.person_id,
            rechnung.datum.isoformat(),
            rechnung.arzt,
            rechnung.betrag,
            rechnung.faelligkeit.isoformat() if rechnung.faelligkeit else None,
            rechnung.zahlungsdatum.isoformat() if rechnung.zahlungsdatum else None,
            rechnung.kategorie,
            rechnung.dokument_pfad,
            rechnung.status.value
        ))
        self.connection.commit()
        return cursor.lastrowid

    def get_all_rechnungen(self) -> List[Rechnung]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM rechnung ORDER BY datum DESC")
        return self._rows_to_rechnungen(cursor.fetchall())

    def get_rechnungen_by_person(self, person_id: int) -> List[Rechnung]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM rechnung WHERE person_id = ? ORDER BY datum DESC", (person_id,))
        return self._rows_to_rechnungen(cursor.fetchall())

    def get_rechnung(self, rechnung_id: int) -> Optional[Rechnung]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM rechnung WHERE id = ?", (rechnung_id,))
        row = cursor.fetchone()
        
        if not row:
            return None
        
        return self._row_to_rechnung(row)

    def update_rechnung(self, rechnung: Rechnung):
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE rechnung 
            SET person_id = ?, datum = ?, arzt = ?, betrag = ?, 
                faelligkeit = ?, zahlungsdatum = ?, kategorie = ?, dokument_pfad = ?, status = ?
            WHERE id = ?
        """, (
            rechnung.person_id,
            rechnung.datum.isoformat(),
            rechnung.arzt,
            rechnung.betrag,
            rechnung.faelligkeit.isoformat() if rechnung.faelligkeit else None,
            rechnung.zahlungsdatum.isoformat() if rechnung.zahlungsdatum else None,
            rechnung.kategorie,
            rechnung.dokument_pfad,
            rechnung.status.value,
            rechnung.id
        ))
        self.connection.commit()

    def set_manuell_abgeschlossen(self, rechnung_id: int, abgeschlossen: bool):
        """Close an invoice by hand (the rest is an Eigenanteil) or reopen it"""
        self.connection.execute(
            "UPDATE rechnung SET manuell_abgeschlossen = ? WHERE id = ?",
            (1 if abgeschlossen else 0, rechnung_id))
        self.connection.commit()
        self.update_rechnung_status(rechnung_id)

    def delete_rechnung(self, rechnung_id: int):
        cursor = self.connection.cursor()
        cursor.execute("DELETE FROM rechnung WHERE id = ?", (rechnung_id,))
        self.connection.commit()

    def get_overdue_rechnungen(self) -> List[Rechnung]:
        cursor = self.connection.cursor()
        now = datetime.now().isoformat()
        cursor.execute("""
            SELECT * FROM rechnung 
            WHERE faelligkeit < ? AND status != ?
            ORDER BY faelligkeit ASC
        """, (now, RechnungStatus.BEZAHLT.value))
        return self._rows_to_rechnungen(cursor.fetchall())

    def _row_to_rechnung(self, row) -> Rechnung:
        return Rechnung(
            id=row['id'],
            person_id=row['person_id'],
            datum=datetime.fromisoformat(row['datum']),
            arzt=row['arzt'],
            betrag=row['betrag'],
            faelligkeit=datetime.fromisoformat(row['faelligkeit']) if row['faelligkeit'] else None,
            zahlungsdatum=datetime.fromisoformat(row['zahlungsdatum']) if row['zahlungsdatum'] else None,
            kategorie=row['kategorie'],
            dokument_pfad=row['dokument_pfad'],
            status=RechnungStatus(row['status']),
            manuell_abgeschlossen=bool(row['manuell_abgeschlossen'])
        )

    def _rows_to_rechnungen(self, rows) -> List[Rechnung]:
        return [self._row_to_rechnung(row) for row in rows]

    # ========== ERSTATTUNG OPERATIONS ==========
    
    def create_erstattung(self, erstattung: Erstattung) -> int:
        cursor = self.connection.cursor()
        cursor.execute("""
            INSERT INTO erstattung (rechnung_id, einreicher, einreichungsdatum, erstattungsdatum, erstattungsbetrag, selbstbehalt_betrag)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            erstattung.rechnung_id,
            erstattung.einreicher,
            erstattung.einreichungsdatum.isoformat() if erstattung.einreichungsdatum else None,
            erstattung.erstattungsdatum.isoformat() if erstattung.erstattungsdatum else None,
            erstattung.erstattungsbetrag,
            erstattung.selbstbehalt_betrag or 0.0
        ))
        self.connection.commit()
        erstattung_id = cursor.lastrowid
        
        # Update Rechnung status
        self.update_rechnung_status(erstattung.rechnung_id)
        
        return erstattung_id

    def get_erstattungen_by_rechnung(self, rechnung_id: int) -> List[Erstattung]:
        cursor = self.connection.cursor()
        cursor.execute("SELECT * FROM erstattung WHERE rechnung_id = ?", (rechnung_id,))
        #cursor.execute("SELECT * FROM erstattung WHERE rechnung_id = ? ORDER BY einreichungsdatum DESC", (rechnung_id,))
        rows = cursor.fetchall()
        
        erstattungen = []
        for row in rows:
            erstattungen.append(Erstattung(
                id=row['id'],
                rechnung_id=row['rechnung_id'],
                einreicher=row['einreicher'],
                einreichungsdatum=datetime.fromisoformat(row['einreichungsdatum']) if row['einreichungsdatum'] else None,
                erstattungsdatum=datetime.fromisoformat(row['erstattungsdatum']) if row['erstattungsdatum'] else None,
                erstattungsbetrag=row['erstattungsbetrag'],
                selbstbehalt_betrag=row['selbstbehalt_betrag'] or 0.0
            ))
        return erstattungen

    def update_erstattung(self, erstattung: Erstattung):
        cursor = self.connection.cursor()
        cursor.execute("""
            UPDATE erstattung 
            SET einreicher = ?, einreichungsdatum = ?, erstattungsdatum = ?, erstattungsbetrag = ?, selbstbehalt_betrag = ?
            WHERE id = ?
        """, (
            erstattung.einreicher,
            erstattung.einreichungsdatum.isoformat() if erstattung.einreichungsdatum else None,
            erstattung.erstattungsdatum.isoformat() if erstattung.erstattungsdatum else None,
            erstattung.erstattungsbetrag,
            erstattung.selbstbehalt_betrag or 0.0,
            erstattung.id
        ))
        self.connection.commit()
        self.update_rechnung_status(erstattung.rechnung_id)

    def delete_erstattung(self, erstattung_id: int, rechnung_id: int):
        cursor = self.connection.cursor()
        cursor.execute("DELETE FROM erstattung WHERE id = ?", (erstattung_id,))
        self.connection.commit()
        self.update_rechnung_status(rechnung_id)

    def update_rechnung_status(self, rechnung_id: int):
        """Automatically update Rechnung status based on Erstattungen"""
        rechnung = self.get_rechnung(rechnung_id)
        if not rechnung:
            return

        # Check if money has been transfered
        bezahlt = rechnung.zahlungsdatum != None

        erstattungen = self.get_erstattungen_by_rechnung(rechnung_id)
        
        if not erstattungen:
            # No reimbursements yet
            if rechnung.manuell_abgeschlossen:
                rechnung.status = RechnungStatus.ABGESCHLOSSEN
            elif bezahlt:
                rechnung.status = RechnungStatus.BEZAHLT
            else:
                rechnung.status = RechnungStatus.OFFEN
            self.update_rechnung(rechnung)
            return

        abrechnung = self.get_abrechnung(rechnung, erstattungen)
        beide_eingereicht = abrechnung['beihilfe_eingereicht'] and abrechnung['pkv_eingereicht']

        if rechnung.manuell_abgeschlossen:
            new_status = RechnungStatus.ABGESCHLOSSEN
        elif abrechnung['vollstaendig'] and bezahlt:
            new_status = RechnungStatus.ABGESCHLOSSEN
        elif abrechnung['vollstaendig']:
            new_status = RechnungStatus.ERSTATTET
        elif bezahlt:
            new_status = RechnungStatus.BEZAHLT
        elif beide_eingereicht:
            # Only show "eingereicht" if BOTH PKV AND Beihilfe have been submitted
            new_status = RechnungStatus.EINGEREICHT
        else:
            new_status = RechnungStatus.OFFEN

        if rechnung.status != new_status:
            rechnung.status = new_status
            self.update_rechnung(rechnung)

    # ========== EXPORT / IMPORT ==========

    REQUIRED_TABLES = {"person", "rechnung", "erstattung"}

    def export_to(self, path: Path):
        """Write a consistent copy of the whole database to path.

        Uses SQLite's backup API, so the copy is complete even while the
        app has the database open.
        """
        path = Path(path)
        if path.exists():
            path.unlink()
        dest = sqlite3.connect(str(path))
        try:
            self.connection.commit()
            self.connection.backup(dest)
        finally:
            dest.close()

    @classmethod
    def check_import_file(cls, path: Path) -> Dict[str, int]:
        """Make sure path is a Docpaid database and count what it contains.

        Raises ValueError with a message that can be shown to the user.
        """
        try:
            with open(path, "rb") as f:
                if f.read(16) != b"SQLite format 3\x00":
                    raise ValueError("Die Datei ist keine Docpaid-Datenbank.")
        except OSError as e:
            raise ValueError(f"Die Datei kann nicht gelesen werden: {e}")

        conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not cls.REQUIRED_TABLES <= tables:
                raise ValueError("Die Datei ist keine Docpaid-Datenbank.")
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Die Datei ist beschädigt.")
            return {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("person", "rechnung", "erstattung")
            }
        except sqlite3.DatabaseError as e:
            raise ValueError(f"Die Datei kann nicht gelesen werden: {e}")
        finally:
            conn.close()

    def import_from(self, path: Path) -> Path:
        """Replace all data with the database at path.

        The current data is first saved next to the database file, so an
        import can be undone. Returns the path of that safety copy.
        Databases from older versions are upgraded.
        """
        self.check_import_file(path)

        safety_copy = self.db_path.with_name(
            f"{self.db_path.stem}-vor-import-{datetime.now():%Y%m%d-%H%M%S}{self.db_path.suffix}")
        self.export_to(safety_copy)

        src = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            src.backup(self.connection)
        finally:
            src.close()

        self._migrate()
        self.recalculate_all_statuses()
        return safety_copy

    def recalculate_all_statuses(self):
        cursor = self.connection.cursor()
        cursor.execute("SELECT id FROM rechnung")
        for row in cursor.fetchall():
            self.update_rechnung_status(row['id'])

    # ========== ABRECHNUNG / SELBSTBEHALT ==========

    def get_abrechnung(self, rechnung: Rechnung, erstattungen: Optional[List[Erstattung]] = None) -> Dict:
        """Settlement overview of one invoice. All amounts are in whole cents.

        An invoice is settled ('vollstaendig') when everything paid out by
        Beihilfe and PKV plus everything the PKV counted against the
        Selbstbehalt covers the invoice amount. Because the expected shares
        are rounded to cents separately, a difference of one cent per insurer
        is tolerated (e.g. 100.01 € split 50/50 is reimbursed as 2 x 50.00 €).
        """
        if erstattungen is None:
            erstattungen = self.get_erstattungen_by_rechnung(rechnung.id)
        person = self.get_person(rechnung.person_id)

        betrag = to_cents(rechnung.betrag)
        beihilfe_erwartet = to_cents(rechnung.betrag * person.anteil_beihilfe) if person else 0
        pkv_erwartet = to_cents(rechnung.betrag * person.anteil_pkv) if person else 0

        def summe(einreicher, feld):
            return sum(to_cents(getattr(e, feld)) for e in erstattungen if e.einreicher == einreicher)

        beihilfe_erstattet = summe("Beihilfe", 'erstattungsbetrag')
        pkv_erstattet = summe("PKV", 'erstattungsbetrag')
        selbstbehalt = sum(to_cents(e.selbstbehalt_betrag) for e in erstattungen)

        erstattet = beihilfe_erstattet + pkv_erstattet
        gedeckt = erstattet + selbstbehalt
        toleranz = (1 if beihilfe_erwartet else 0) + (1 if pkv_erwartet else 0)
        rest = max(betrag - gedeckt, 0) if betrag - gedeckt > toleranz else 0
        manuell = rechnung.manuell_abgeschlossen

        return {
            'betrag': betrag,
            'beihilfe_erwartet': beihilfe_erwartet,
            'pkv_erwartet': pkv_erwartet,
            'beihilfe_erstattet': beihilfe_erstattet,
            'pkv_erstattet': pkv_erstattet,
            'selbstbehalt': selbstbehalt,
            'erstattet': erstattet,
            'gedeckt': gedeckt,
            # Still expected from Beihilfe / PKV
            'offen': 0 if manuell else rest,
            # Not reimbursed and carried by the insured person (manually closed)
            'eigenanteil': rest if manuell else 0,
            'manuell_abgeschlossen': manuell,
            'vollstaendig': betrag > 0 and gedeckt + toleranz >= betrag,
            'beihilfe_eingereicht': any(e.einreichungsdatum is not None for e in erstattungen if e.einreicher == "Beihilfe"),
            'pkv_eingereicht': any(e.einreichungsdatum is not None for e in erstattungen if e.einreicher == "PKV"),
        }

    def get_selbstbehalt_by_year(self, person_id: int) -> Dict[int, int]:
        """Amounts counted against the Selbstbehalt per calendar year, in cents.

        The year is taken from the invoice date, as the Selbstbehalt applies to
        the year in which the treatment took place.
        """
        cursor = self.connection.cursor()
        cursor.execute("""
            SELECT r.datum AS datum, e.selbstbehalt_betrag AS betrag
            FROM erstattung e JOIN rechnung r ON r.id = e.rechnung_id
            WHERE r.person_id = ? AND e.selbstbehalt_betrag > 0
        """, (person_id,))
        result: Dict[int, int] = {}
        for row in cursor.fetchall():
            year = datetime.fromisoformat(row['datum']).year
            result[year] = result.get(year, 0) + to_cents(row['betrag'])
        return result

    # ========== STATISTICS ==========

    def _statistics(self, rechnungen: List[Rechnung]) -> Dict[str, float]:
        sums = dict(total=0, erstattet=0, selbstbehalt=0, eigenanteil=0, offen=0)
        for rechnung in rechnungen:
            a = self.get_abrechnung(rechnung)
            sums['total'] += a['betrag']
            for key in ('erstattet', 'selbstbehalt', 'eigenanteil', 'offen'):
                sums[key] += a[key]
        # 'offen' only counts what is still expected from Beihilfe and PKV;
        # amounts counted against the Selbstbehalt and Eigenanteile of
        # manually closed invoices will not be paid out anymore.
        return {key: from_cents(value) for key, value in sums.items()}

    def get_person_statistics(self, person_id: int) -> Dict[str, float]:
        return self._statistics(self.get_rechnungen_by_person(person_id))

    def get_overall_statistics(self) -> Dict[str, float]:
        return self._statistics(self.get_all_rechnungen())

    def close(self):
        self.connection.close()
