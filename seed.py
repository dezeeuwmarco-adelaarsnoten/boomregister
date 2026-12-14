import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import SCHEMA, create_app

TREES = [
    ("WN-001", "Walnoot", "Broadview", None, 2025, "2025-10-04", 50.09341, 16.46029, "Rij 1"),
    ("WN-002", "Walnoot", "Fernor", None, 2025, "2025-10-04", 50.09348, 16.46041, "Rij 1"),
    ("WN-003", "Walnoot", "Chandler", None, 2025, "2025-10-05", 50.09355, 16.46052, "Rij 1"),
    ("WN-004", "Walnoot", "Franquette", None, 2025, "2025-10-05", 50.09362, 16.46063, "Rij 1"),
    ("WN-005", "Walnoot", "Milotai 10", None, 2025, "2025-10-11", 50.09370, 16.46075, "Rij 2"),
    ("WN-006", "Walnoot", "Alsószentiváni 117", None, 2025, "2025-10-11", 50.09377, 16.46086, "Rij 2"),
    ("WN-007", "Walnoot", "Jupiter", None, 2025, "2025-10-12", 50.09384, 16.46097, "Rij 2"),
    ("WN-008", "Walnoot", "Fernette", None, 2025, "2025-10-12", 50.09391, 16.46108, "Rij 2"),
    ("WN-009", "Walnoot", "Lara", None, 2025, "2025-10-18", 50.09398, 16.46119, "Rij 3"),
    ("WN-010", "Walnoot", "Ronde van Montignac", None, 2025, "2025-10-18", 50.09405, 16.46130, "Rij 3"),
    ("HZ-001", "Hazelnoten", "Cosford", None, 2025, "2025-11-01", 50.09412, 16.46141, "Rij 4"),
    ("HZ-002", "Hazelnoten", "Nottingham Frühe", None, 2025, "2025-11-01", 50.09419, 16.46152, "Rij 4"),
    ("HZ-003", "Hazelnoten", "Gunslebert", None, 2025, "2025-11-02", 50.09426, 16.46163, "Rij 4"),
    ("HZ-004", "Hazelnoten", "Web's Price", None, 2025, "2025-11-02", 50.09433, 16.46174, "Rij 4"),
    ("AP-001", "Appel", "Schone van Boskoop", None, 2025, "2025-11-08", 50.09440, 16.46185, "Rij 5"),
    ("AP-002", "Appel", "Elstar", None, 2025, "2025-11-08", 50.09447, 16.46196, "Rij 5"),
    ("PR-001", "Pruim", "Opal", None, 2025, "2025-11-09", 50.09454, 16.46207, "Rij 5"),
]

YIELDS = [
    ("WN-001", 2026, None, None, None, "Eerste nootjes verwacht vanaf ± 2029"),
]

DISEASES = [
    ("HZ-002", "2026-06-14", "Hazelnootboorder", "Verwijderen van aangetaste twijgen", "in de gaten houden", "Eén twijg verwelkt"),
]

FEEDINGS = [
    ("WN-001", "2026-03-20", "Compost", "1 emmer rond de voet", "eerste bemesting na plant"),
    ("WN-002", "2026-03-20", "Compost", "1 emmer rond de voet", None),
]

TASKS = [
    ("WN-001", "2025-10-04", "Planten", "Boomhol 60x60, aangewaterd"),
    ("WN-002", "2025-10-04", "Planten", "Boomhol 60x60, aangewaterd"),
    ("WN-003", "2025-10-05", "Planten", None),
    ("WN-004", "2025-10-05", "Planten", None),
    ("HZ-001", "2025-11-01", "Planten", None),
    ("AP-001", "2025-11-08", "Planten", "Met wortelgoten"),
    ("WN-001", "2026-04-11", "Stamcontrole", "Stambeschermer zit goed"),
]


def main():
    instance = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance")
    os.makedirs(instance, exist_ok=True)
    db_path = os.path.join(instance, "boomregister.db")
    app = create_app()
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        existing = conn.execute("SELECT COUNT(*) FROM trees").fetchone()[0]
        if existing:
            print(f"Er staan al {existing} bomen in de database, niets gewijzigd.")
            return
        for code, species, variety, rootstock, year, planted, lat, lon, rij in TREES:
            conn.execute(
                "INSERT INTO trees (code, species, variety, rootstock, planted_year, "
                "planted_on, latitude, longitude, row_label) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (code, species, variety, rootstock, year, planted, lat, lon, rij))
        for code, year, kg, day, quality, note in YIELDS:
            conn.execute(
                "INSERT INTO yields (tree_id, year, kg, harvested_on, quality, note) "
                "SELECT id, ?, ?, ?, ?, ? FROM trees WHERE code = ?",
                (year, kg, day, quality, note, code))
        for code, day, name, treatment, result, note in DISEASES:
            conn.execute(
                "INSERT INTO diseases (tree_id, observed_on, name, treatment, result, note) "
                "SELECT id, ?, ?, ?, ?, ? FROM trees WHERE code = ?",
                (day, name, treatment, result, note, code))
        for code, day, product, amount, note in FEEDINGS:
            conn.execute(
                "INSERT INTO feedings (tree_id, done_on, product, amount, note) "
                "SELECT id, ?, ?, ?, ? FROM trees WHERE code = ?",
                (day, product, amount, note, code))
        for code, day, kind, note in TASKS:
            conn.execute(
                "INSERT INTO tasks (tree_id, done_on, kind, note) "
                "SELECT id, ?, ?, ? FROM trees WHERE code = ?",
                (day, kind, note, code))
    print(f"{len(TREES)} voorbeeldbomen toegevoegd aan {db_path}")
    pw = os.path.join(instance, "admin_password.txt")
    if os.path.exists(pw):
        print(f"Beheerderswachtwoord staat in: {pw}")


if __name__ == "__main__":
    main()
