# Numberstation Monitor
<img width="2840" height="1606" alt="numberstationsmonitor" src="https://github.com/user-attachments/assets/b219d5fd-2895-4b19-aed8-62e7341b502f" />

Een lokale Flask-webapp voor het bijhouden van HF "number stations" (spionage-, militaire, diplomatieke en utility-zenders): militair &middot; diplomatiek &middot; inlichtingendienst.

De app bevat een gevulde database met publiek gedocumenteerde stations (bronnen: [priyom.org](https://priyom.org), [ENIGMA 2000](https://enigma2000.mimuw.edu.pl/), Wikipedia), met naam, type, land, frequentie, zendschema en een interactieve kaart.

## Functies

- Overzicht van alle stations met zoeken, filteren (type/land/actief) en sorteren
- Interactieve wereldkaart (Leaflet) met clustering van zendlocaties
- Live "on air"-indicatie: een best-effort inschatting of een station volgens zijn eigen schema nu zou moeten uitzenden (UTC)
- Stations toevoegen, bewerken en verwijderen via een formulier
- SQLite-database, automatisch aangemaakt en gevuld bij eerste start

## Starten vanuit broncode

Vereist Python 3.

```bash
pip install flask
python app.py
```

Open daarna [http://127.0.0.1:5000](http://127.0.0.1:5000) in de browser.

## Starten als standalone exe

Zie de [Releases](../../releases) pagina voor een kant-en-klare Windows-exe. Dubbelklikken start de lokale server en opent automatisch de browser.

## Projectstructuur

```
app.py              Flask-app, routes, database-init en seed-data
templates/           Jinja2-templates (overzicht + formulier)
static/style.css     Styling
stations.db          SQLite-database met stationsdata
```

## Disclaimer

Operators van number stations worden nooit officieel bevestigd. Toeschrijvingen in de data zijn "vermoed" tenzij anders vermeld en zijn afkomstig uit publiek beschikbare open-source radiomonitoring-bronnen.
