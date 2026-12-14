import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boomdata
from app import SCHEMA, create_app


def main():
    instance = os.path.join(os.path.dirname(os.path.abspath(__file__)), "instance")
    os.makedirs(instance, exist_ok=True)
    db_path = os.path.join(instance, "boomregister.db")
    create_app()
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        n = boomdata.plant(conn)
    if n:
        print(f"{n} bomen ingelezen -> {db_path}")
    else:
        print(f"Database bevat al bomen, niets gewijzigd ({db_path}).")


if __name__ == "__main__":
    main()
