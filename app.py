import csv
import io
import hmac
import os
import secrets
import sqlite3
import uuid
from datetime import date
from functools import wraps
from pathlib import Path

import segno
from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, send_from_directory, session, url_for)

SPECIES = ["Walnoot", "Hazelnoten", "Appel", "Peer", "Pruim", "Kers",
           "Nectarine", "Perzik", "Abrikoos", "Overig"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS trees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE NOT NULL,
    species TEXT NOT NULL,
    variety TEXT,
    rootstock TEXT,
    planted_year INTEGER,
    planted_on TEXT,
    latitude REAL,
    longitude REAL,
    row_label TEXT,
    public_note TEXT,
    private_note TEXT,
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS photos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tree_id INTEGER NOT NULL REFERENCES trees(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    caption TEXT,
    uploaded_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS yields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tree_id INTEGER NOT NULL REFERENCES trees(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    kg REAL,
    harvested_on TEXT,
    quality TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS diseases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tree_id INTEGER NOT NULL REFERENCES trees(id) ON DELETE CASCADE,
    observed_on TEXT,
    name TEXT,
    treatment TEXT,
    result TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS feedings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tree_id INTEGER NOT NULL REFERENCES trees(id) ON DELETE CASCADE,
    done_on TEXT,
    product TEXT,
    amount TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tree_id INTEGER NOT NULL REFERENCES trees(id) ON DELETE CASCADE,
    done_on TEXT,
    kind TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS idx_yields_tree ON yields(tree_id, year);
CREATE INDEX IF NOT EXISTS idx_diseases_tree ON diseases(tree_id);
CREATE INDEX IF NOT EXISTS idx_feedings_tree ON feedings(tree_id);
CREATE INDEX IF NOT EXISTS idx_tasks_tree ON tasks(tree_id);
CREATE INDEX IF NOT EXISTS idx_photos_tree ON photos(tree_id);
"""

EXPORTS = {
    "bomen": {
        "sql": """SELECT t.code, t.species, t.variety, t.rootstock, t.planted_year,
                         t.planted_on, t.latitude, t.longitude, t.row_label,
                         t.public_note, t.private_note, t.archived
                  FROM trees t ORDER BY t.code""",
        "headers": ["code", "soort", "ras", "onderstam", "plantjaar", "plantdatum",
                    "breedtegraad", "lengtegraad", "rij", "publieke_notitie",
                    "prive_notitie", "archief"],
    },
    "opbrengsten": {
        "sql": """SELECT t.code, y.year, y.kg, y.harvested_on, y.quality, y.note
                  FROM yields y JOIN trees t ON t.id = y.tree_id
                  ORDER BY t.code, y.year""",
        "headers": ["code", "jaar", "kilogram", "oogstdatum", "kwaliteit", "notitie"],
    },
    "ziektes": {
        "sql": """SELECT t.code, d.observed_on, d.name, d.treatment, d.result, d.note
                  FROM diseases d JOIN trees t ON t.id = d.tree_id
                  ORDER BY t.code, d.observed_on""",
        "headers": ["code", "waargenomen_op", "naam", "behandeling", "resultaat", "notitie"],
    },
    "voedingen": {
        "sql": """SELECT t.code, f.done_on, f.product, f.amount, f.note
                  FROM feedings f JOIN trees t ON t.id = f.tree_id
                  ORDER BY t.code, f.done_on""",
        "headers": ["code", "datum", "product", "hoeveelheid", "notitie"],
    },
    "werkzaamheden": {
        "sql": """SELECT t.code, k.done_on, k.kind, k.note
                  FROM tasks k JOIN trees t ON t.id = k.tree_id
                  ORDER BY t.code, k.done_on""",
        "headers": ["code", "datum", "soort", "notitie"],
    },
}


def normalize_code(raw):
    code = (raw or "").strip().upper().replace(" ", "-")
    code = "-".join(p for p in code.split("-") if p)
    return code


def parse_int(raw):
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def parse_float(raw):
    try:
        return float(str(raw).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def parse_date(raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y"):
        try:
            from datetime import datetime
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw


def create_app(instance_path=None):
    instance_path = instance_path or os.environ.get("BOOMREGISTER_DATA_DIR")
    app = Flask(__name__, instance_path=instance_path, instance_relative_config=True)
    os.makedirs(app.instance_path, exist_ok=True)
    (Path(app.instance_path) / "uploads").mkdir(exist_ok=True)

    secret_path = Path(app.instance_path) / "secret_key"
    if not secret_path.exists():
        secret_path.write_text(secrets.token_hex(32))
    app.secret_key = secret_path.read_text().strip()
    app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

    with sqlite3.connect(os.path.join(app.instance_path, "boomregister.db")) as db:
        db.executescript(SCHEMA)
        if os.environ.get("SEED_ON_START", "1") != "0":
            import boomdata
            boomdata.plant(db)

    def db():
        if "db" not in g:
            conn = sqlite3.connect(os.path.join(app.instance_path, "boomregister.db"))
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            g.db = conn
        return g.db

    @app.teardown_appcontext
    def close_db(exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def admin_password():
        pw = os.environ.get("ADMIN_PASSWORD")
        if pw:
            return pw
        path = Path(app.instance_path) / "admin_password.txt"
        if not path.exists():
            path.write_text(secrets.token_urlsafe(12) + "\n")
        return path.read_text().strip()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("admin"):
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    def base_url():
        configured = os.environ.get("PUBLIC_BASE_URL")
        if configured:
            return configured.rstrip("/")
        root = request.host_url.rstrip("/")
        forwarded = request.headers.get("X-Forwarded-Proto", "")
        if forwarded and request.scheme != forwarded:
            root = root.replace(f"{request.scheme}://", f"{forwarded}://", 1)
        return root

    @app.route("/")
    def index():
        species = request.args.get("soort", "")
        archived = request.args.get("archief") == "1" and session.get("admin")
        params = []
        where = ""
        if not archived:
            where = "WHERE archived = 0"
        if species in SPECIES:
            where = ("AND" if where else "WHERE") + " species = ?"
            params.append(species)
        trees = db().execute(
            f"SELECT * FROM trees {where} ORDER BY code", params
        ).fetchall()
        counts = {r["species"]: r["c"] for r in db().execute(
            "SELECT species, COUNT(*) c FROM trees WHERE archived = 0 GROUP BY species"
        ).fetchall()}
        coords = [t for t in trees if t["latitude"] and t["longitude"]]
        return render_template("index.html", trees=trees, counts=counts,
                               species=species, archived=archived, coords=coords)

    @app.route("/boom/<code>")
    def tree_public(code):
        tree = db().execute(
            "SELECT * FROM trees WHERE code = ?", (normalize_code(code),)
        ).fetchone()
        if tree is None:
            abort(404)
        photos = db().execute(
            "SELECT * FROM photos WHERE tree_id = ? ORDER BY id", (tree["id"],)
        ).fetchall()
        current_year = date.today().year
        return render_template("tree_public.html", tree=tree, photos=photos,
                               current_year=current_year)

    @app.route("/qr/<code>.svg")
    def qr_svg(code):
        url = f"{base_url()}/boom/{normalize_code(code)}"
        out = io.BytesIO()
        segno.make(url, error="m").save(out, kind="svg", scale=8, border=2, light=None)
        return Response(out.getvalue().decode("utf-8"), mimetype="image/svg+xml")

    @app.route("/tags")
    def tags():
        species = request.args.get("soort", "")
        params, where = [], "WHERE archived = 0"
        if species in SPECIES:
            where += " AND species = ?"
            params.append(species)
        trees = db().execute(
            f"SELECT code, species, variety, planted_year FROM trees {where} ORDER BY code",
            params,
        ).fetchall()
        return render_template("tags.html", trees=trees, species=species)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            if hmac.compare_digest(request.form.get("wachtwoord", ""), admin_password()):
                session["admin"] = True
                flash("Welkom! Je bent ingelogd.", "ok")
                return redirect(request.args.get("next") or url_for("admin_dashboard"))
            flash("Onjuist wachtwoord.", "err")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/beheer")
    @login_required
    def admin_dashboard():
        q = request.args.get("q", "").strip()
        if q:
            trees = db().execute(
                "SELECT * FROM trees WHERE code LIKE ? OR variety LIKE ? OR species LIKE ? "
                "ORDER BY code", (f"%{q}%", f"%{q}%", f"%{q}%")
            ).fetchall()
        else:
            trees = db().execute("SELECT * FROM trees ORDER BY code").fetchall()
        stats = {}
        for table, label in (("yields", "opbrengsten"), ("diseases", "ziektes"),
                             ("feedings", "voedingen"), ("tasks", "werkzaamheden"),
                             ("photos", "foto's")):
            stats[label] = db().execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"]
        total = db().execute("SELECT COUNT(*) c FROM trees").fetchone()["c"]
        return render_template("admin_dashboard.html", trees=trees, q=q,
                               stats=stats, total=total)

    @app.route("/beheer/nieuw", methods=["GET", "POST"])
    @login_required
    def tree_new():
        if request.method == "POST":
            code = normalize_code(request.form.get("code"))
            if not code:
                flash("Een boomnummer is verplicht.", "err")
            elif db().execute("SELECT 1 FROM trees WHERE code = ?", (code,)).fetchone():
                flash(f"Boomnummer {code} bestaat al.", "err")
            else:
                db().execute(
                    "INSERT INTO trees (code, species, variety, rootstock, planted_year, "
                    "planted_on, latitude, longitude, row_label, public_note, private_note) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (code, request.form.get("species") or "Overig",
                     request.form.get("variety") or None,
                     request.form.get("rootstock") or None,
                     parse_int(request.form.get("planted_year")),
                     parse_date(request.form.get("planted_on")),
                     parse_float(request.form.get("latitude")),
                     parse_float(request.form.get("longitude")),
                     request.form.get("row_label") or None,
                     request.form.get("public_note") or None,
                     request.form.get("private_note") or None),
                )
                db().commit()
                flash(f"Boom {code} is toegevoegd.", "ok")
                return redirect(url_for("tree_admin", tree_id=db().execute(
                    "SELECT id FROM trees WHERE code = ?", (code,)).fetchone()["id"]))
        tree = {"code": suggest_next_code(), "species": "Walnoot"}
        return render_template("tree_form.html", tree=tree, species_list=SPECIES, nieuw=True)

    def suggest_next_code():
        prefixes = {"Walnoot": "WN", "Hazelnoten": "HZ", "Appel": "AP",
                    "Peer": "PE", "Pruim": "PR", "Kers": "KE",
                    "Nectarine": "NC", "Perzik": "PZ", "Abrikoos": "AB",
                    "Overig": "OV"}
        for species, prefix in prefixes.items():
            row = db().execute(
                "SELECT code FROM trees WHERE code LIKE ? ORDER BY code DESC LIMIT 1",
                (prefix + "-%",)
            ).fetchone()
            if row is None:
                return f"{prefix}-001"
            try:
                number = int(row["code"].split("-")[1])
            except (IndexError, ValueError):
                continue
            if number < 999:
                return f"{prefix}-{number + 1:03d}"
        return "OV-001"

    @app.route("/beheer/boom/<int:tree_id>/bewerken", methods=["GET", "POST"])
    @login_required
    def tree_edit(tree_id):
        tree = db().execute("SELECT * FROM trees WHERE id = ?", (tree_id,)).fetchone()
        if tree is None:
            abort(404)
        if request.method == "POST":
            db().execute(
                "UPDATE trees SET species = ?, variety = ?, rootstock = ?, "
                "planted_year = ?, planted_on = ?, latitude = ?, longitude = ?, "
                "row_label = ?, public_note = ?, private_note = ?, archived = ? "
                "WHERE id = ?",
                (request.form.get("species") or "Overig",
                 request.form.get("variety") or None,
                 request.form.get("rootstock") or None,
                 parse_int(request.form.get("planted_year")),
                 parse_date(request.form.get("planted_on")),
                 parse_float(request.form.get("latitude")),
                 parse_float(request.form.get("longitude")),
                 request.form.get("row_label") or None,
                 request.form.get("public_note") or None,
                 request.form.get("private_note") or None,
                 1 if request.form.get("archived") else 0,
                 tree_id),
            )
            db().commit()
            flash("Wijzigingen opgeslagen.", "ok")
            return redirect(url_for("tree_admin", tree_id=tree_id))
        return render_template("tree_form.html", tree=tree, species_list=SPECIES,
                               nieuw=False)

    @app.route("/beheer/boom/<int:tree_id>", methods=["GET", "POST"])
    @login_required
    def tree_admin(tree_id):
        tree = db().execute("SELECT * FROM trees WHERE id = ?", (tree_id,)).fetchone()
        if tree is None:
            abort(404)
        if request.method == "POST":
            action = request.form.get("action")
            if action == "opbrengst":
                year = parse_int(request.form.get("year")) or date.today().year
                db().execute(
                    "INSERT INTO yields (tree_id, year, kg, harvested_on, quality, note) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (tree_id, year, parse_float(request.form.get("kg")),
                     parse_date(request.form.get("harvested_on")),
                     request.form.get("quality") or None,
                     request.form.get("note") or None),
                )
            elif action == "ziekte":
                db().execute(
                    "INSERT INTO diseases (tree_id, observed_on, name, treatment, result, note) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (tree_id, parse_date(request.form.get("observed_on")),
                     request.form.get("name") or None,
                     request.form.get("treatment") or None,
                     request.form.get("result") or None,
                     request.form.get("note") or None),
                )
            elif action == "voeding":
                db().execute(
                    "INSERT INTO feedings (tree_id, done_on, product, amount, note) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (tree_id, parse_date(request.form.get("done_on")),
                     request.form.get("product") or None,
                     request.form.get("amount") or None,
                     request.form.get("note") or None),
                )
            elif action == "werk":
                db().execute(
                    "INSERT INTO tasks (tree_id, done_on, kind, note) VALUES (?, ?, ?, ?)",
                    (tree_id, parse_date(request.form.get("done_on")),
                     request.form.get("kind") or None,
                     request.form.get("note") or None),
                )
            elif action == "foto":
                files = request.files.getlist("fotos")
                saved = 0
                for f in files:
                    ext = Path(f.filename or "").suffix.lower()
                    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                        continue
                    folder = Path(app.instance_path) / "uploads" / str(tree_id)
                    folder.mkdir(exist_ok=True)
                    name = uuid.uuid4().hex + ext
                    f.save(folder / name)
                    db().execute(
                        "INSERT INTO photos (tree_id, filename, caption) VALUES (?, ?, ?)",
                        (tree_id, name, request.form.get("caption") or None),
                    )
                    saved += 1
                flash(f"{saved} foto('s) opgeslagen." if saved else
                      "Geen geldige afbeelding gevonden (jpg, png, webp of gif).",
                      "ok" if saved else "err")
                db().commit()
                return redirect(url_for("tree_admin", tree_id=tree_id))
            db().commit()
            flash("Registratie toegevoegd.", "ok")
            return redirect(url_for("tree_admin", tree_id=tree_id))
        yields = db().execute(
            "SELECT * FROM yields WHERE tree_id = ? ORDER BY year DESC, id DESC", (tree_id,)
        ).fetchall()
        diseases = db().execute(
            "SELECT * FROM diseases WHERE tree_id = ? ORDER BY observed_on DESC, id DESC",
            (tree_id,)).fetchall()
        feedings = db().execute(
            "SELECT * FROM feedings WHERE tree_id = ? ORDER BY done_on DESC, id DESC",
            (tree_id,)).fetchall()
        tasks = db().execute(
            "SELECT * FROM tasks WHERE tree_id = ? ORDER BY done_on DESC, id DESC",
            (tree_id,)).fetchall()
        photos = db().execute(
            "SELECT * FROM photos WHERE tree_id = ? ORDER BY id", (tree_id,)).fetchall()
        total_kg = db().execute(
            "SELECT SUM(kg) s FROM yields WHERE tree_id = ?", (tree_id,)
        ).fetchone()["s"]
        return render_template("tree_admin.html", tree=tree, yields=yields,
                               diseases=diseases, feedings=feedings, tasks=tasks,
                               photos=photos, species_list=SPECIES,
                               total_kg=total_kg, current_year=date.today().year)

    @app.route("/beheer/boom/<int:tree_id>/verwijder", methods=["POST"])
    @login_required
    def tree_delete(tree_id):
        tree = db().execute("SELECT * FROM trees WHERE id = ?", (tree_id,)).fetchone()
        if tree is None:
            abort(404)
        if request.form.get("bevestig") != tree["code"]:
            flash(f"Typ '{tree['code']}' in het bevestigingsveld om te verwijderen.", "err")
            return redirect(url_for("tree_admin", tree_id=tree_id))
        db().execute("DELETE FROM trees WHERE id = ?", (tree_id,))
        db().commit()
        import shutil
        shutil.rmtree(Path(app.instance_path) / "uploads" / str(tree_id), ignore_errors=True)
        flash(f"Boom {tree['code']} is verwijderd.", "ok")
        return redirect(url_for("admin_dashboard"))

    @app.route("/beheer/foto/<int:photo_id>/verwijder", methods=["POST"])
    @login_required
    def photo_delete(photo_id):
        photo = db().execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if photo is None:
            abort(404)
        (Path(app.instance_path) / "uploads" / str(photo["tree_id"]) /
         photo["filename"]).unlink(missing_ok=True)
        db().execute("DELETE FROM photos WHERE id = ?", (photo_id,))
        db().commit()
        flash("Foto verwijderd.", "ok")
        return redirect(url_for("tree_admin", tree_id=photo["tree_id"]))

    @app.route("/uploads/<int:tree_id>/<name>")
    def uploads(tree_id, name):
        return send_from_directory(
            os.path.join(app.instance_path, "uploads", str(tree_id)), name)

    @app.route("/beheer/import", methods=["GET", "POST"])
    @login_required
    def import_csv():
        if request.method == "POST":
            file = request.files.get("bestand")
            if file is None or not file.filename:
                flash("Kies eerst een CSV-bestand.", "err")
                return redirect(url_for("import_csv"))
            try:
                text = file.stream.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                text = file.stream.read().decode("latin-1")
            reader = csv.DictReader(io.StringIO(text))
            added, updated, skipped = 0, 0, []
            for row in reader:
                row = {(k or "").strip().lower(): (v or "").strip()
                       for k, v in row.items()}
                code = normalize_code(row.get("code"))
                if not code:
                    skipped.append("(leeg boomnummer)")
                    continue
                values = (
                    row.get("soort") or "Overig",
                    row.get("ras") or None,
                    row.get("onderstam") or None,
                    parse_int(row.get("plantjaar")),
                    parse_date(row.get("plantdatum")),
                    parse_float(row.get("breedtegraad")),
                    parse_float(row.get("lengtegraad")),
                    row.get("rij") or None,
                    row.get("publieke_notitie") or None,
                    row.get("prive_notitie") or None,
                    1 if row.get("archief") in ("1", "ja", "true") else 0,
                )
                existing = db().execute(
                    "SELECT id FROM trees WHERE code = ?", (code,)).fetchone()
                if existing:
                    db().execute(
                        "UPDATE trees SET species = ?, variety = ?, rootstock = ?, "
                        "planted_year = ?, planted_on = ?, latitude = ?, longitude = ?, "
                        "row_label = ?, public_note = ?, private_note = ?, archived = ? "
                        "WHERE id = ?", values + (existing["id"],))
                    updated += 1
                else:
                    db().execute(
                        "INSERT INTO trees (code, species, variety, rootstock, planted_year, "
                        "planted_on, latitude, longitude, row_label, public_note, "
                        "private_note, archived) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (code,) + values)
                    added += 1
            db().commit()
            msg = f"{added} boom(en) toegevoegd, {updated} bijgewerkt."
            if skipped:
                msg += f" Overgeslagen: {', '.join(skipped[:5])}"
                if len(skipped) > 5:
                    msg += f" en {len(skipped) - 5} meer."
            flash(msg, "ok" if added or updated else "err")
            return redirect(url_for("admin_dashboard"))
        return render_template("import.html")

    @app.route("/beheer/export/<naam>.csv")
    @login_required
    def export_csv(naam):
        if naam not in EXPORTS:
            abort(404)
        spec = EXPORTS[naam]
        rows = db().execute(spec["sql"]).fetchall()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(spec["headers"])
        for row in rows:
            writer.writerow(["" if v is None else v for v in tuple(row)])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition":
                                 f'attachment; filename="{naam}.csv"'})

    @app.errorhandler(404)
    def not_found(exc):
        return render_template("404.html"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
