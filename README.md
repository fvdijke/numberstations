# Numberstation Monitor
![Numberstation Monitor screenshot](numberstationsmonitor.png)

Een standalone desktopprogramma (Flask-backend in een eigen native venster, geen browser nodig) voor het bijhouden van HF "number stations" (spionage-, militaire, diplomatieke en utility-zenders): militair &middot; diplomatiek &middot; inlichtingendienst.

De app bevat een gevulde database met publiek gedocumenteerde stations (bronnen: [priyom.org](https://priyom.org), [ENIGMA 2000](https://enigma2000.mimuw.edu.pl/), Wikipedia), met naam, type, land, frequentie, zendschema en een interactieve kaart.

## Functies

- Overzicht van alle stations met zoeken, filteren (type/land/actief) en sorteren
- Interactieve wereldkaart (Leaflet) met clustering van zendlocaties — volledig offline, landcontouren zijn lokaal gebundeld (geen kaart-API-key of internetverbinding nodig)
- Live "on air"-indicatie: een best-effort inschatting of een station volgens zijn eigen schema nu zou moeten uitzenden (UTC)
- Stations toevoegen, bewerken en verwijderen via een formulier
- SQLite-database, automatisch aangemaakt en gevuld bij eerste start
- Draait in een eigen programmavenster (via pywebview/WebView2), inclusief een Afsluiten-knop — geen browser nodig
- Tweetalige interface (Nederlands/Engels) met vlaggetjes om te wisselen; keuze wordt onthouden. Engels is de standaardtaal

## Starten vanuit broncode

Vereist Python 3 en Windows (voor de WebView2-venstercomponent).

```bash
pip install flask pywebview
python app.py
```

Er verschijnt een eigen programmavenster; er hoeft geen browser geopend te worden.

## Starten als standalone exe

Zie de [Releases](../../releases) pagina voor een kant-en-klare Windows-exe. Dubbelklikken opent direct het programmavenster.

## Projectstructuur

```
app.py              Flask-app, routes, database-init en seed-data
templates/           Jinja2-templates (overzicht + formulier)
static/style.css     Styling
stations.db          SQLite-database met stationsdata
```

## Disclaimer

Operators van number stations worden nooit officieel bevestigd. Toeschrijvingen in de data zijn "vermoed" tenzij anders vermeld en zijn afkomstig uit publiek beschikbare open-source radiomonitoring-bronnen.
