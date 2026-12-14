import io
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from app import create_app

tmp = tempfile.mkdtemp()
os.environ["ADMIN_PASSWORD"] = "test-wachtwoord"
os.environ["SEED_ON_START"] = "0"
app = create_app(instance_path=tmp)
c = app.test_client()

ok = True


def check(label, cond, extra=""):
    global ok
    status = "OK " if cond else "FAAL"
    if not cond:
        ok = False
    print(f"[{status}] {label} {extra}")


r = c.get("/")
check("GET / (overzicht)", r.status_code == 200)
check("overzicht leeg zonder data", b"Nog geen bomen" in r.data)

r = c.get("/boom/WN-001")
check("onbekende boom -> 404", r.status_code == 404)

r = c.get("/beheer")
check("beheer zonder login -> redirect", r.status_code == 302)

r = c.post("/login", data={"wachtwoord": "fout"})
check("login met fout wachtwoord", r.status_code == 200 and b"Onjuist" in r.data)

r = c.post("/login", data={"wachtwoord": "test-wachtwoord"}, follow_redirects=True)
check("login met goed wachtwoord", r.status_code == 200)

r = c.post("/beheer/nieuw", data={
    "code": "wn 001", "species": "Walnoot", "variety": "Broadview",
    "planted_year": "2025", "planted_on": "2025-10-04",
    "latitude": "50,09341", "longitude": "16.46029", "row_label": "Rij 1",
}, follow_redirects=True)
check("boom wn 001 toegevoegd (normalisatie + komma-GPS)", b"WN-001" in r.data)

r = c.post("/beheer/nieuw", data={"code": "WN-001", "species": "Walnoot"},
           follow_redirects=True)
check("dubbel nummer geweigerd", b"bestaat al" in r.data)

r = c.get("/boom/WN-001")
check("publieke boompagina", r.status_code == 200 and b"Broadview" in r.data)
check("publiek ziet geen privé-notitie", b"geheim" not in r.data)

r = c.post("/beheer/boom/1", data={
    "action": "opbrengst", "year": "2029", "kg": "12,5",
    "harvested_on": "2029-10-02", "quality": "goed", "note": "eerste oogst",
}, follow_redirects=True)
check("opbrengst geregistreerd", b"12.5" in r.data or b"12,5" in r.data)

r = c.post("/beheer/boom/1", data={
    "action": "ziekte", "observed_on": "2029-05-01", "name": "bacteriebrand",
    "treatment": "koper", "result": "verbeterd", "note": "",
}, follow_redirects=True)
check("ziekte geregistreerd", b"bacteriebrand" in r.data)

r = c.post("/beheer/boom/1", data={
    "action": "voeding", "done_on": "2029-03-01", "product": "compost",
    "amount": "2 emmers", "note": "",
}, follow_redirects=True)
check("voeding geregistreerd", b"compost" in r.data)

r = c.post("/beheer/boom/1", data={
    "action": "werk", "done_on": "2029-02-01", "kind": "snoei", "note": "vormsnoei",
}, follow_redirects=True)
check("werkzaamheid geregistreerd", b"snoei" in r.data)

r = c.post("/beheer/boom/1/bewerken", data={
    "species": "Walnoot", "variety": "Broadview", "private_note": "geheim notitie",
    "planted_year": "2025", "public_note": "Mooie gezonde boom langs het pad.",
}, follow_redirects=True)
check("boom bewerkt", b"opgeslagen" in r.data)

r = c.get("/boom/WN-001")
check("publiek ziet publieke notitie", b"Mooie gezonde boom" in r.data)
check("publiek ziet privé-notitie niet", b"geheim" not in r.data)

r = c.get("/qr/WN-001.svg")
check("QR SVG gegenereerd", r.status_code == 200 and b"<svg" in r.data)

r = c.get("/tags")
check("tags-pagina", r.status_code == 200 and b"WN-001" in r.data)

r = c.get("/beheer/export/bomen.csv")
check("export bomen.csv", r.status_code == 200 and b"WN-001,Walnoot" in r.data)

csv_data = (
    "code,soort,ras,plantjaar,plantdatum,breedtegraad,lengtegraad,rij\n"
    "WN-002,Fernor,Fernor,2025,2025-10-04,50.09348,16.46041,Rij 1\n"
    "HZ-001,Hazelnoten,Cosford,2025,2025-11-01,,,Rij 4\n"
).encode()
r = c.post("/beheer/import",
           data={"bestand": (io.BytesIO(csv_data), "bomen.csv")},
           follow_redirects=True)
check("CSV import: 2 toegevoegd", b"2 boom(en) toegevoegd" in r.data)

r = c.get("/boom/HZ-001")
check("geimporteerde boom publiek", r.status_code == 200 and b"Cosford" in r.data)

r = c.get("/beheer/export/opbrengsten.csv")
check("export opbrengsten", r.status_code == 200 and b"WN-001,2029" in r.data)

r = c.post("/beheer/boom/1/verwijder", data={"bevestig": "verkeerd"},
           follow_redirects=True)
check("verwijderen zonder bevestiging geweigerd", b"Typ" in r.data and b"WN-001" in r.data)

r = c.post("/beheer/boom/1/verwijder", data={"bevestig": "WN-001"},
           follow_redirects=True)
check("boom verwijderd na bevestiging", b"verwijderd" in r.data)

r = c.get("/logout", follow_redirects=True)
check("uitgelogd", r.status_code == 200)

shutil.rmtree(tmp, ignore_errors=True)
print()
print("ALLE TESTEN GESLAAGD" if ok else "ER ZIJN FALENDE TESTEN")
sys.exit(0 if ok else 1)
