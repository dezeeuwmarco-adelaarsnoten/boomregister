# Boomregister Adelaarsnoten

Een register voor de individuele bomen van de notengaard in Zadní Dul (Kunvald, Tsjechië). Elke boom krijgt een eigen nummer, een publieke pagina en een QR-code voor de fysieke tag in de boomgaard.

## Wat doet het?

**Voor bezoekers** (zonder inloggen):

- Overzichtspagina met alle bomen, filterbaar op soort, met kaartje
- Per boom een pagina met nummer, soort, ras, plantjaar, leeftijd, locatie, foto's en een publieke notitie
- De QR-code op de tag in de boomgaard wijst rechtstreeks naar de pagina van die boom

**Voor jou** (achter login):

- Boom toevoegen, bewerken, archiveren of verwijderen
- Per boom registreren: opbrengst (kg per jaar), ziektes en plagen, voeding/bemesting, werkzaamheden, foto's
- Privé-notities per boom (nooit zichtbaar voor bezoekers)
- **QR-tags printen**: een printklare pagina met per boom QR-code, nummer, ras en plantjaar
- **CSV import**: bomen in Excel/Numbers bijwerken en importeren
- **CSV export** van alle tabellen (bomen, opbrengsten, ziektes, voedingen, werkzaamheden) — jouw data blijft altijd van jou

## Snel starten (op je eigen computer)

```bash
pip install -r requirements.txt
python seed.py            # optioneel: 17 voorbeeldbomen
python app.py
```

Open daarna <http://127.0.0.1:5000>. Bij de eerste start wordt automatisch een wachtwoord gegenereerd in `instance/admin_password.txt`. Verander het met:

```bash
ADMIN_PASSWORD="jouw-eigen-wachtwoord" python app.py
```

## Op een server draaien (productie)

De app is een gewone WSGI-applicatie met één SQLite-bestand (`instance/boomregister.db`). Die draait op vrijwel elke hosting:

```bash
pip install -r requirements.txt
ADMIN_PASSWORD="sterk-wachtwoord" PUBLIC_BASE_URL="https://www.adelaarsnoten.nl" \
  gunicorn -w 2 -b 127.0.0.1:8000 app:app
```

- `PUBLIC_BASE_URL` zorgt dat de QR-codes de juiste publieke URL coderen. Zet hier het adres waar het register publiek bereikbaar is (bijv. een subdomein zoals `bomen.adelaarsnoten.nl`).
- Maak regelmatig een kopie van `instance/boomregister.db` (dat bestand ís de hele database, inclusief foto's in `instance/uploads/`).

### Gratis hosting (Render, Fly.io, …)

1. Zet deze map in een git-repository (GitHub).
2. Maak op het platform een nieuwe web service aan van dat repository.
3. Build command: `pip install -r requirements.txt`
4. Start command: `gunicorn -w 2 -b 0.0.0.0:$PORT app:app`
5. Zet de omgevingsvariabelen `ADMIN_PASSWORD` en `PUBLIC_BASE_URL`.

## QR-tags

Ga in het beheer naar **QR-tags printen**. Print op weerbestendig materiaal:

- **Aluminium tags** met ingegraveerde QR (duurzaamst) — gebruik de getoonde codes
- **Gelamineerde UV-bestendige stickers** op kunststof of aluminium plaatjes
- Bevestig los van de stam (aanbinddraad, niet om de stam heen: de boom groeit door)

Elke QR verwijst naar `https://JOUW-DOMEIN/boom/WN-001` — het nummer op de tag is dus óók direct leesbaar.

## Boomnummering

Voorgestelde conventie (de app doet dit automatisch bij het toevoegen):

| Prefix | Soort |
| --- | --- |
| WN | Walnoot |
| HZ | Hazelnoten |
| AP | Appel |
| PE | Peer |
| PR | Pruim |
| KE | Kers |
| OV | Overig |

## CSV-formaat voor import

Kopregel (alleen `code` is verplicht):

```
code,soort,ras,onderstam,plantjaar,plantdatum,breedtegraad,lengtegraad,rij,publieke_notitie,prive_notitie,archief
```

Bestaande bomen worden bijgewerkt op basis van het boomnummer; nieuwe nummers worden toegevoegd. Datums als `YYYY-MM-DD` of `DD-MM-JJJJ`.

## Tests

```bash
python smoke_test.py
```

## Mappen

```
app.py            de hele applicatie (routes, database, CSV, QR)
seed.py           voorbeelddata laden
smoke_test.py     automatisch rooktest
templates/        paginamodellen (Nederlands)
static/style.css  vormgeving
instance/         database, wachtwoord, foto's (nooit in git opnemen!)
```
