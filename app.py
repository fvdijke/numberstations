import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, g, redirect, render_template, request, url_for

# When frozen by PyInstaller, bundled resources (templates/static) live in a
# temporary extraction dir (sys._MEIPASS), but the database must persist next
# to the exe instead of being wiped on exit.
if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(sys._MEIPASS)
    DATA_DIR = Path(sys.executable).resolve().parent
else:
    RESOURCE_DIR = Path(__file__).resolve().parent
    DATA_DIR = RESOURCE_DIR

DB_PATH = DATA_DIR / "stations.db"

app = Flask(
    __name__,
    template_folder=str(RESOURCE_DIR / "templates"),
    static_folder=str(RESOURCE_DIR / "static"),
)

TYPES = ["Militair", "Diplomatiek", "Inlichtingendienst", "Onbekend", "Tijdsignaal / Utility"]

# Publiek gedocumenteerde number stations (open-source radiomonitoring: ENIGMA 2000,
# priyom.org, Wikipedia e.d.). Operators worden nooit officieel bevestigd - status en
# toeschrijving zijn "vermoed" tenzij anders vermeld. Vul/corrigeer zelf via de interface.
SEED_STATIONS = [
    dict(
        name="UVB-76 \"The Buzzer\"",
        latitude=55.9,
        longitude=36.7,
        type="Militair",
        country="Rusland",
        frequency="4625 kHz",
        schedule="Continu (24/7), sporadisch onderbroken door Russische spraakberichten (\"Monolit\")",
        active=1,
        description="Beroemdste number station: een continue zoemtoon sinds eind jaren '70/'82, "
        "af en toe onderbroken door korte code-berichten in het Russisch. Fungeert vermoedelijk "
        "als kanaalmarkering voor een militair commandonetwerk (Westelijk Militair District).",
        source="https://priyom.org/military-stations/russia/the-buzzer ; https://en.wikipedia.org/wiki/UVB-76",
    ),
    dict(
        name="The Pip / \"Kaplya\"",
        latitude=47.2357,
        longitude=39.7015,
        type="Militair",
        country="Rusland",
        frequency="5448 kHz (dag), 3756 kHz (nacht)",
        schedule="24/7; frequentiewissel dag/nacht rond 06:00-08:30 MSK, seizoensafhankelijk",
        active=1,
        description="Russisch militair commandonetwerk voor het Zuidelijk Militair District, "
        "uitgezonden vanuit Rostov-on-Don (72e communicatieknooppunt). Zendt routinematige "
        "statuschecks en versleutelde 'Monolith'-berichten naar circa 10 eenheden tegelijk. "
        "Werkt nauw samen met 'The Squeaky Wheel'.",
        source="https://priyom.org/military-stations/russia/the-pip",
    ),
    dict(
        name="The Squeaky Wheel",
        latitude=47.3,
        longitude=39.75,
        type="Militair",
        country="Rusland",
        frequency="5367 kHz (dag), 3363.5 kHz (nacht)",
        schedule="24/7; frequentiewissel seizoensafhankelijk, 5-30 min variatie",
        active=1,
        description="Russisch militair commandonetwerk, zeer nauw gelieerd aan 'The Pip': binnen "
        "2-10 minuten na een 'Monolith'-bericht van Pip volgt vaak een vergelijkbaar bericht van "
        "dit station naar dezelfde ontvangers. Zendt naar tientallen roepnamen (bv. Penza07, Serna85).",
        source="https://priyom.org/military-stations/russia/the-squeaky-wheel",
    ),
    dict(
        name="S06s",
        latitude=50.4501,
        longitude=30.5234,
        type="Inlichtingendienst",
        country="Rusland / Oekraïne (operator vermoedelijk Oekraïens)",
        frequency="11545 kHz",
        schedule="Historisch: dinsdag en donderdag 12:00 UTC",
        active=0,
        description="Korte berichten (5-8 groepen) in Russische stijl, met testtonen 10 en 2 "
        "minuten voor uitzending. Ondanks de gelijkenis met Russische stations wordt de operator "
        "als Oekraïens beschouwd. Alle activiteit stopte in de nacht van 23 op 24 februari 2022, "
        "samenvallend met het begin van de Russische invasie van Oekraïne.",
        source="https://priyom.org/number-stations/slavic/s06s",
    ),
    dict(
        name="XSL",
        latitude=55.7558,
        longitude=37.6173,
        type="Militair",
        country="Rusland",
        frequency="4233, 4292, 6419, 6445, 6466, 8555, 8589, 8703.5 kHz (USB)",
        schedule="Dagelijks, meerdere uitzendingen",
        active=1,
        description="Morsecode-station met de identifier 'XSL' gevolgd door cijfergroepen, nog "
        "steeds waargenomen in de VS en Oceanië. Vermoedelijk Russische militaire communicatie.",
        source="https://priyom.org/number-stations/operators/russian-7",
    ),
    dict(
        name="M12",
        latitude=55.8,
        longitude=37.5,
        type="Militair",
        country="Rusland",
        frequency="varieert per uitzending (~6800-10300 kHz), 1-2 MHz hoger/lager per herhaling",
        schedule="Doorgaans 2x per week, 3 identieke uitzendingen 20 minuten na elkaar",
        active=1,
        description="Morsecode-variant van de 'Russian 7'-operator (vergelijkbare familie als "
        "S06/S06s). Cijfer '0' wordt als lange streep ('T') verzonden. Niet te verwarren met "
        "Cubaanse morse-stations, waarmee dit station eerder abusievelijk geassocieerd werd.",
        source="https://priyom.org/number-stations/morse/m12",
    ),
    dict(
        name="Russisch diplomatiek netwerk (\"Network\")",
        latitude=55.75,
        longitude=37.61,
        type="Diplomatiek",
        country="Rusland",
        frequency="circa 4600-22917 kHz, gepaarde Moskou-/doelfrequenties per ambassade",
        schedule="Geen vaste openbare planning; puntpuntverbindingen op afroep",
        active=1,
        description="HF-netwerk van het Russische ministerie van Buitenlandse Zaken voor "
        "verbindingen tussen Moskou en meer dan 80 ambassades, consulaten-generaal en permanente "
        "missies wereldwijd. Gebruikt X06-selectief-oproepsystemen en genummerde adressen per post.",
        source="https://priyom.org/diplomatic-stations/russia/network",
    ),
    dict(
        name="The Lincolnshire Poacher (E03)",
        latitude=34.5904,
        longitude=32.988,
        type="Inlichtingendienst",
        country="Verenigd Koninkrijk (uitgezonden vanaf Cyprus)",
        frequency="5422, 5746, 6485, 6900, 6959, 7337, 7755, 8464, 9251, 10426, 11545, 12603, 13375, 14487, 15682, 16084 kHz",
        schedule="Dagelijks 12:00-22:00 UTC (laatste bekende schema)",
        active=0,
        description="Vrouwenstem leest groepen van 5 cijfers, voorafgegaan door de Engelse "
        "volksmelodie 'Lincolnshire Poacher'. Wordt algemeen toegeschreven aan de Britse "
        "geheime dienst, gezonden vanaf RAF Akrotiri. Laatste opgevangen uitzending: 2 juli 2008.",
        source="https://en.wikipedia.org/wiki/Lincolnshire_Poacher_(numbers_station)",
    ),
    dict(
        name="Cherry Ripe (E03a)",
        latitude=-25.2744,
        longitude=133.7751,
        type="Inlichtingendienst",
        country="Australië",
        frequency="o.a. 7484, 8320, 9263, 10452, 11570, 12056, 13866, 14469, 15616, 15624, 17499, 20474, 21866 kHz",
        schedule="Meerdere vaste tijdsloten per dag; 3 parallelle frequenties per uitzending",
        active=0,
        description="Zelfde format als de Lincolnshire Poacher (mogelijk zelfde operator), met "
        "de melodie 'Cherry Ripe' als intro. Na verhuizing van het zendstation naar Australië in "
        "2009 volgden nog kleine frequentiewijzigingen; laatste uitzendingen december 2009.",
        source="https://en.wikipedia.org/wiki/Cherry_Ripe_(numbers_station)",
    ),
    dict(
        name="Swedish Rhapsody (G02)",
        latitude=52.2297,
        longitude=21.0122,
        type="Inlichtingendienst",
        country="Polen (naam is misleidend)",
        frequency="3825, 4195, 4572, 4779, 4832, 5340, 5748, 6200, 6507, 7250, 8188, 8488 kHz",
        schedule="Historisch, meerdere uitzendingen per week",
        active=0,
        description="Muziekdoosmelodie gevolgd door een meisjesstem die cijfergroepen in het "
        "Duits leest. Ondanks de naam en het Zweeds klinkende deuntje werd dit station "
        "toegeschreven aan het Poolse Ministerie van Openbare Veiligheid. Laatst gehoord op "
        "9 april 1998, daarna opgevolgd door E23.",
        source="https://en.wikipedia.org/wiki/Swedish_Rhapsody_(numbers_station)",
    ),
    dict(
        name="E10",
        latitude=32.0853,
        longitude=34.7818,
        type="Inlichtingendienst",
        country="Onbekend (vermoedelijk Israël / Mossad)",
        frequency="7 parallelle sub-stations (ART, EZI, FTJ, JSR, PCD, ULX, YHF), elk eigen frequentieband",
        schedule="30-minuten-sloten (H+00 en H+30) per sub-station",
        active=0,
        description="Engelstalig cijferstation, vaak toegeschreven aan de Israëlische Mossad. "
        "Bestond uit zeven parallelle netwerken met elk een eigen 3-letter ID, vermoedelijk voor "
        "verschillende doelgebieden. Alle uitzendingen stopten in het voorjaar van 2010.",
        source="https://priyom.org/number-stations/english/e10",
    ),
    dict(
        name="4XZ",
        latitude=32.794,
        longitude=34.9896,
        type="Militair",
        country="Israël",
        frequency="2680, 4331, 6607, 10231 kHz (continu); extra banden tijdens marineoefeningen",
        schedule="24/7 gelijktijdig op de vier hoofdfrequenties",
        active=1,
        description="Vanuit Haifa uitgezonden morsecode-station (CW) met circa 900 "
        "vijf-lettergroepberichten per maand (10-30 nieuwe berichten per dag). Cijferreeksen "
        "worden in omgekeerde volgorde verzonden, vermoedelijk vanwege het Hebreeuwse "
        "schrift van rechts naar links.",
        source="https://priyom.org/military-stations/israel/4xz",
    ),
    dict(
        name="Atención / HM01",
        latitude=23.1136,
        longitude=-82.3666,
        type="Inlichtingendienst",
        country="Cuba",
        frequency="9065, 9155, 9240, 9330, 10345, 10715, 10860, 11435, 11462, 11530, 11635, 12180, 13435, 14375, 16180, 17480 kHz",
        schedule="Voorheen meerdere uitzendingen per dag/nacht, jaarrond",
        active=0,
        description="Opvolger van het klassieke 'Atención'-station; toegeschreven aan de "
        "Cubaanse inlichtingendienst DGI en genoemd in de rechtszaak tegen de 'Cuban Five'. "
        "De gebruikte zender viel op 23 augustus 2024 definitief uit door een storing; sindsdien "
        "grotendeels stil, met slechts sporadische testfragmenten begin 2026.",
        source="https://priyom.org/number-stations/digital/hm01",
    ),
    dict(
        name="Yosemite Sam",
        latitude=35.0844,
        longitude=-106.6504,
        type="Onbekend",
        country="Verenigde Staten (vermoedelijke zenderlocatie: omgeving Albuquerque, New Mexico)",
        frequency="3700, 4300, 6500, 10500 kHz (DSB)",
        schedule="Alleen waargenomen december 2004 - februari 2005; steeds 7 sec. na het hele uur",
        active=0,
        description="Kort actief cijferstation met een databurst gevolgd door een sample van "
        "Yosemite Sam ('Varmint, I'm a-gonna blow yah t'smithereenies!'). Doel en operator nooit "
        "bevestigd; niet meer waargenomen na februari 2005.",
        source="https://en.wikipedia.org/wiki/Yosemite_Sam_(shortwave)",
    ),
    dict(
        name="State Dept. Emergency & Evacuation Network",
        latitude=38.9072,
        longitude=-77.0369,
        type="Diplomatiek",
        country="Verenigde Staten",
        frequency="10 vaste USB-frequenties, 5748.6-24883.6 kHz (2G ALE)",
        schedule="Wekelijkse radiochecks per regionaal netwerk, doorgaans rond 10:00 of 15:00 lokale tijd",
        active=1,
        description="HF-noodnetwerk van het Amerikaanse ministerie van Buitenlandse Zaken voor "
        "ambassades, consulaten en thuisposten wanneer reguliere verbindingen uitvallen. "
        "Regionale netwerken (bv. Caribbean, Centraal-Europa) hebben elk een Network Control "
        "Station; roepnamen volgen het patroon KXX## of WNG###.",
        source="https://priyom.org/diplomatic-stations/united-states",
    ),
    dict(
        name="DPRK-ARQ",
        latitude=39.0392,
        longitude=125.7625,
        type="Diplomatiek",
        country="Noord-Korea",
        frequency="7-25 MHz band (LSB, BFSK 600Bd/600Hz en MSK 1200Bd/600Hz)",
        schedule="Vaste dagelijkse contactmomenten per ambassade, doorgaans 2x per dag overdag",
        active=1,
        description="Noord-Koreaans diplomatiek HF-netwerk met een eigen ARQ-modem (in gebruik "
        "sinds eind 2003) voor verbindingen tussen Pyongyang en ambassades wereldwijd. Verkeer "
        "bestaat vooral uit versleutelde 5-cijfergroepen, met incidentele Koreaanstalige "
        "duidelijke tekst (persberichten).",
        source="https://priyom.org/diplomatic-stations/north-korea",
    ),
    dict(
        name="V24",
        latitude=37.5665,
        longitude=126.978,
        type="Onbekend",
        country="Vermoedelijk Zuid-Korea (ondanks Koreaanstalige inhoud)",
        frequency="4500, 4600, 4900, 5115, 5715, 6215, 6330, 6730 kHz (5115/5715/6215 meest gerapporteerd)",
        schedule="Onregelmatig, historisch vooral 's avonds",
        active=0,
        description="Koreaanstalig cijferstation. Peilingen door Zuid-Koreaanse "
        "radioamateurs plaatsten de zender in de buurt van Seoel, wat erop wijst dat dit station "
        "eerder door Zuid-Korea dan door Noord-Korea wordt geëxploiteerd. Van juni 2015 tot "
        "februari 2016 uit de lucht; laatst gehoord september 2020.",
        source="https://priyom.org/number-stations/other/v24",
    ),
    dict(
        name="Egyptisch MFA-diplomatiek netwerk",
        latitude=30.0444,
        longitude=31.2357,
        type="Diplomatiek",
        country="Egypte",
        frequency="niet publiek gedocumenteerd (SITOR-A / Codan 3012)",
        schedule="Dagelijkse ambassaderapportage, exacte tijden niet gedocumenteerd",
        active=1,
        description="HF-netwerk van het Egyptische ministerie van Buitenlandse Zaken, met "
        "hub-stations in Caïro (codes 99901-99924) en tientallen ambassades/consulaten "
        "wereldwijd (bv. Washington 66601, Moskou 22205, Parijs 11102). Verkeer bestaat uit "
        "administratieve Arabische berichten en 5-cijferige hexadecimale groepen.",
        source="https://priyom.org/diplomatic-stations/egypt",
    ),
    dict(
        name="V13 (New Star Broadcasting)",
        latitude=25.033,
        longitude=121.5654,
        type="Onbekend",
        country="Taiwan",
        frequency="7502, 7688, 8300, 9276, 11430, 13974, 15890, 18040 kHz (USB/AM)",
        schedule="Meerdere vaste tijdsloten",
        active=1,
        description="Taiwanees cijferstation met een kenmerkende fluitmelodie als intro. Operator "
        "niet publiek bevestigd.",
        source="https://www.numbers-stations.com/various/v13-new-star-broadcasting/",
    ),
    dict(
        name="XM \"Whales\" / The Backwards Music Station",
        latitude=None,
        longitude=None,
        type="Onbekend",
        country="Onbekend (waarnemingen wijzen op VS/VK)",
        frequency="3634 kHz (LSB), 10512 kHz, 10363 kHz",
        schedule="Onregelmatig, alleen waargenomen tot 2004",
        active=0,
        description="Muziekfragmenten die achterstevoren worden afgespeeld (vergeleken met "
        "walvisgeluiden), zonder duidelijke cijfercodes. Niet te verwarren met V13 (New Star "
        "Broadcasting), een apart Taiwanees station. Oorsprong en doel nooit vastgesteld.",
        source="https://www.synthtopia.com/content/2010/01/30/the-backward-music-station-enigma-xm/",
    ),
    dict(
        name="Firedrake",
        latitude=39.9042,
        longitude=116.4074,
        type="Militair",
        country="China",
        frequency="o.a. 7185, 9355, 9455, 9530, 9680, 9780, 9905, 9930, 10135, 11520, 11550, 11765, 11785, 11925, 13625, 13715, 13725, 13830, 15510, 17330, 17555, 17560, 17685, 21660 kHz",
        schedule="Circa 10:20-20:20 UTC, gelijktijdig op tientallen frequenties",
        active=1,
        description="Geen klassiek cijferstation maar een Chinese stoorzender die een uur durend "
        "volksliedje uitzendt over doelfrequenties van o.a. Sound of Hope, VOA en BBC World "
        "Service. Signaal getraceerd naar de ChinaSat-satellietvoeding van China National Radio.",
        source="https://www.sigidwiki.com/wiki/Chinese_Firedrake_Jammer",
    ),
    dict(
        name="V32 \"Tavajjoh\" (Farsi-station)",
        latitude=48.7758,
        longitude=9.1829,
        type="Inlichtingendienst",
        country="Doelgebied Iran; vermoedelijke oorsprong VS (zender bij Stuttgart, Duitsland)",
        frequency="7842 kHz (voorheen 7910 kHz, verplaatst na Iraanse jamming)",
        schedule="Dagelijks 02:00 en 18:00 UTC, 6 berichten van 20 minuten (totaal ~2 uur)",
        active=1,
        description="Nieuw Perzischtalig cijferstation, voor het eerst gehoord op 28 februari "
        "2026, circa 12 uur na de eerste aanvallen die de Iran-oorlog van 2026 inluidden. Elke "
        "uitzending begint met drie keer 'Tavajjoh' ('Let op'), gevolgd door een 5-cijferige "
        "header en cijfergroepen. Wordt verondersteld een Amerikaanse inlichtingenoperatie "
        "tegen het Iraanse regime te zijn.",
        source="https://priyom.org/number-stations/other/v32 ; https://en.wikipedia.org/wiki/V32_(numbers_station)",
    ),
    dict(
        name="E06",
        latitude=55.7558,
        longitude=37.6173,
        type="Inlichtingendienst",
        country="Rusland",
        frequency="varieert; gezonden vanaf Moskou, Orenburg, Chita, Chabarovsk en Havana",
        schedule="Doorgaans 2 uitzendingen per dag, 1 uur na elkaar",
        active=1,
        description="Engelstalige mode van de 'Russian 6'-operator (vermoedelijk GRU-gelieerd). "
        "Mannenstem leest cijfergroepen. Vast onderdeel van dezelfde familie als S06 en het "
        "inmiddels gepensioneerde G06.",
        source="https://priyom.org/number-stations/english/e06 ; https://priyom.org/number-stations/operators/russian-6",
    ),
    dict(
        name="S06",
        latitude=55.7,
        longitude=37.55,
        type="Inlichtingendienst",
        country="Rusland",
        frequency="varieert; zelfde zendlocaties als E06",
        schedule="Zelfde schema als E06, afwisselend per taal",
        active=1,
        description="Russischtalige tegenhanger van E06 binnen de 'Russian 6'-operator, "
        "toegeschreven aan de Russische GRU.",
        source="https://priyom.org/number-stations/slavic/s06",
    ),
    dict(
        name="G06",
        latitude=55.8,
        longitude=37.65,
        type="Inlichtingendienst",
        country="Rusland",
        frequency="varieert; zelfde zendlocaties als E06/S06",
        schedule="Historisch, zelfde schema als E06",
        active=0,
        description="Duitstalige mode van de 'Russian 6'-operator. Volledig uit gebruik genomen "
        "in maart 2021; de zendlocatie Smolensk werd in hetzelfde jaar stilgelegd.",
        source="https://priyom.org/number-stations/german/g06",
    ),
    dict(
        name="E11 \"Oblique\"",
        latitude=52.2297,
        longitude=21.0122,
        type="Inlichtingendienst",
        country="Polen",
        frequency="varieert per seizoen (3 vaste frequenties per jaardeel), o.a. 4181, 5082, 6923, 9052 kHz",
        schedule="Frequent, meerdere vaste schema's per week sinds de jaren '80",
        active=1,
        description="Engelstalige cijferstation van de 'Polish 11'-operator (vermoedelijk Poolse "
        "militaire inlichtingendienst SWW). Een van de actiefste nog bestaande cijferstations. "
        "Zendlocatie bij Warschau is door onderzoekers gelokaliseerd.",
        source="https://priyom.org/number-stations/english/e11 ; https://badcyber.com/the-location-of-a-polish-numbers-station-near-warsaw-has-been-discovered/",
    ),
    dict(
        name="S11a",
        latitude=52.2,
        longitude=21.05,
        type="Inlichtingendienst",
        country="Polen",
        frequency="niet volledig gedocumenteerd",
        schedule="Vast weekschema",
        active=1,
        description="Russischtalige mode van dezelfde 'Polish 11'-operator als E11, begonnen in "
        "1994 als vervanger van het Poolstalige S11. Ondanks de Russische taal dus een Pools "
        "station, niet Russisch.",
        source="https://priyom.org/number-stations/slavic/s11a",
    ),
    dict(
        name="E17z",
        latitude=50.4501,
        longitude=30.5234,
        type="Inlichtingendienst",
        country="Onbekend (aanwijzingen richting Oekraïne)",
        frequency="niet volledig gedocumenteerd",
        schedule="Eén vast schema ('217'), vergelijkbaar met S06s",
        active=0,
        description="Cijferstation dat qua gedrag sterk lijkt op S06s (mogelijk zelfde, "
        "Oekraïens vermoede operator). Aangezien S06s alle activiteit staakte bij het begin van "
        "de Russische invasie van Oekraïne (24 februari 2022), wordt aangenomen dat dit station "
        "sindsdien eveneens stil ligt.",
        source="https://priyom.org/number-stations/english/e17z ; https://warontherocks.com/2018/05/explaining-the-mystery-of-numbers-stations/",
    ),
    dict(
        name="V02a \"Atención\" (klassiek)",
        latitude=23.1136,
        longitude=-82.3666,
        type="Inlichtingendienst",
        country="Cuba",
        frequency="5800, 5883, 5898 kHz",
        schedule="Historisch: 1-2x per maand, dinsdag/donderdag",
        active=0,
        description="Voorloper van HM01, actief vanaf 1997 als vervanger van V02. Toegeschreven "
        "aan de Cubaanse inlichtingendienst DGI. Buiten gebruik geraakt na het wegvallen van de "
        "morse-tegenhanger M08a in februari 2019; sindsdien volledig vervangen door HM01.",
        source="https://priyom.org/number-stations/other/v02a",
    ),
    dict(
        name="V07 \"The Spanish Man/Lady\"",
        latitude=48.4827,
        longitude=135.0838,
        type="Inlichtingendienst",
        country="Rusland (doelgebied vermoedelijk Latijns-Amerika)",
        frequency="niet volledig gedocumenteerd; zendlocatie getraceerd naar Chabarovsk",
        schedule="Eén vast Pacifisch schema",
        active=1,
        description="Spaanstalig cijferstation van de 'Russian 7'-operator (vermoedelijk "
        "Russische SVR). Ontdekt in 1995 met een mannenstem, sinds 2001 een vrouwenstem. Niet te "
        "verwarren met een Russischtalige uitzending: de taal is Spaans.",
        source="https://priyom.org/number-stations/other/v07 ; https://priyom.org/blog/priyom-pinpoints-v07-transmissions-to-khabarovsk",
    ),
    dict(
        name="VC01 \"Chinese Robot\"",
        latitude=39.9,
        longitude=116.4,
        type="Militair",
        country="China",
        frequency="o.a. 3623, 7083, 8107 kHz (USB)",
        schedule="Vrijwel continu (24/7) op meerdere frequenties",
        active=1,
        description="Zeer snel uitgesproken Chinese cijfergroepen (circa 3 cijfers per seconde), "
        "vermoedelijk gelieerd aan de Chinese luchtverdediging. Zwak te ontvangen in Europa, "
        "beter via ontvangers in Hongkong.",
        source="https://priyom.org/number-stations/other/vc01",
    ),
    dict(
        name="V22 \"Chinese II\"",
        latitude=39.95,
        longitude=116.45,
        type="Militair",
        country="China",
        frequency="8375 kHz AM (Europa); 8375, 10200, 10520, 16520 kHz (Japan)",
        schedule="Maandag-vrijdag 13:00, 13:30, 14:00, 14:30 UTC",
        active=1,
        description="Chinees cijferstation met 4-cijferige groepen; in Japan voorafgegaan door de "
        "aankondiging 'All listening stations in the country, this is Beijing'. In Europa vrijwel "
        "uitsluitend het nulbericht (QRU) waargenomen.",
        source="https://priyom.org/number-stations/other/v22",
    ),
    dict(
        name="Bulgaars MFA-diplomatiek netwerk",
        latitude=42.6977,
        longitude=23.3219,
        type="Diplomatiek",
        country="Bulgarije",
        frequency="niet onafhankelijk geverifieerd (gemeld: 5145-18520 kHz, RFSM-8000/MIL-STD-188-110)",
        schedule="Dagelijkse geplande uitzendingen (gemeld, niet onafhankelijk geverifieerd)",
        active=1,
        description="HF-netwerk van het Bulgaarse ministerie van Buitenlandse Zaken, Sofia naar "
        "ambassades wereldwijd. Bestaan bevestigd via priyom.org; gedetailleerde frequentielijst "
        "hieronder is afkomstig uit een lokale SIGINT-projectdatabase en nog niet 1-op-1 "
        "geverifieerd tegen priyom.org zelf.",
        source="https://priyom.org/diplomatic-stations/bulgaria",
    ),
    dict(
        name="Tsjechisch MFA-diplomatiek netwerk",
        latitude=50.0755,
        longitude=14.4378,
        type="Diplomatiek",
        country="Tsjechië",
        frequency="niet volledig gedocumenteerd (PACTOR-III, USB)",
        schedule="Vaste verbindingen met niet-Europese ambassades",
        active=1,
        description="HF-netwerk van het Tsjechische ministerie van Buitenlandse Zaken, gebruikt "
        "vooral voor connectiviteit met ambassades buiten Europa via PACTOR-III.",
        source="https://priyom.org/diplomatic-stations/czechia",
    ),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    fresh = not DB_PATH.exists()
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            country TEXT NOT NULL,
            frequency TEXT,
            schedule TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            description TEXT,
            source TEXT,
            latitude REAL,
            longitude REAL
        )
        """
    )
    if fresh:
        conn.executemany(
            """
            INSERT INTO stations (name, type, country, frequency, schedule, active, description, source, latitude, longitude)
            VALUES (:name, :type, :country, :frequency, :schedule, :active, :description, :source, :latitude, :longitude)
            """,
            SEED_STATIONS,
        )
    conn.commit()
    conn.close()


DUTCH_WEEKDAYS = {
    "maandag": 0,
    "dinsdag": 1,
    "woensdag": 2,
    "donderdag": 3,
    "vrijdag": 4,
    "zaterdag": 5,
    "zondag": 6,
}


def _allowed_weekdays(text):
    """Return the set of allowed weekdays (Mon=0) found in the schedule text,
    or None if no weekday restriction is mentioned (= every day)."""
    names = "|".join(DUTCH_WEEKDAYS)
    range_match = re.search(rf"\b({names})\s*-\s*({names})\b", text)
    if range_match:
        start, end = DUTCH_WEEKDAYS[range_match.group(1)], DUTCH_WEEKDAYS[range_match.group(2)]
        if start <= end:
            return set(range(start, end + 1))
        return set(range(start, 7)) | set(range(0, end + 1))

    found = [wd for name, wd in DUTCH_WEEKDAYS.items() if re.search(rf"\b{name}\b", text)]
    return set(found) if found else None


def _hhmm_to_minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _in_range(now_minute, start_s, end_s):
    start, end = _hhmm_to_minutes(start_s), _hhmm_to_minutes(end_s)
    if start <= end:
        return start <= now_minute <= end
    return now_minute >= start or now_minute <= end


def _within_window(now_minute, start_minute, window_minutes):
    if window_minutes >= 1440:
        return True
    end_minute = (start_minute + window_minutes) % 1440
    if start_minute <= end_minute:
        return start_minute <= now_minute <= end_minute
    return now_minute >= start_minute or now_minute <= end_minute


def broadcast_status(schedule, active, now=None):
    """Best-effort check of whether a station's own schedule text says it should
    be transmitting right now (UTC). Returns "online", "offline" or "nb" (niet
    bekend) when the schedule text contains no parseable time at all, in which
    case we simply cannot confirm either state."""
    if not active:
        return "offline"
    if not schedule:
        return "nb"

    text = schedule.lower()
    if "24/7" in text or "continu" in text:
        return "online"

    now = now or datetime.now(timezone.utc)
    weekday = now.weekday()
    minute_now = now.hour * 60 + now.minute

    range_matches = re.findall(r"(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", text)
    times = re.findall(r"\b\d{1,2}:\d{2}\b", text)
    if not range_matches and not times:
        return "nb"

    allowed = _allowed_weekdays(text)
    if allowed is not None and weekday not in allowed:
        return "offline"

    if range_matches:
        online = any(_in_range(minute_now, start, end) for start, end in range_matches)
        return "online" if online else "offline"

    duration_match = re.search(r"totaal\s*~?\s*(\d+(?:[.,]\d+)?)\s*uur", text)
    window_minutes = float(duration_match.group(1).replace(",", ".")) * 60 if duration_match else 20

    online = any(_within_window(minute_now, _hhmm_to_minutes(t), window_minutes) for t in times)
    return "online" if online else "offline"


app.add_template_global(broadcast_status, name="broadcast_status")


SORTABLE_COLUMNS = {
    "name": "name",
    "type": "type",
    "country": "country",
    "active": "active",
    "schedule": "schedule",
}


@app.route("/")
def index():
    db = get_db()

    q = request.args.get("q", "").strip()
    type_filter = request.args.get("type", "")
    country_filter = request.args.get("country", "")
    active_filter = request.args.get("active", "")
    sort = request.args.get("sort", "name")
    direction = request.args.get("dir", "asc")

    if sort not in SORTABLE_COLUMNS and sort != "status":
        sort = "name"
    direction = "desc" if direction == "desc" else "asc"

    where = []
    params = []

    if q:
        where.append("(name LIKE ? OR description LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%"])
    if type_filter:
        where.append("type = ?")
        params.append(type_filter)
    if country_filter:
        where.append("country = ?")
        params.append(country_filter)
    if active_filter in ("0", "1"):
        where.append("active = ?")
        params.append(int(active_filter))

    where_clause = f"WHERE {' AND '.join(where)}" if where else ""

    if sort == "status":
        # Broadcast status is computed live, not stored in the DB, so it can't be
        # sorted via SQL: fetch, then sort in Python (name as stable tiebreaker).
        query = f"SELECT * FROM stations {where_clause}"
        stations = db.execute(query, params).fetchall()
        status_rank = {"online": 0, "nb": 1, "offline": 2}
        stations = sorted(stations, key=lambda s: s["name"].lower())
        stations = sorted(
            stations,
            key=lambda s: status_rank[broadcast_status(s["schedule"], s["active"])],
            reverse=(direction == "desc"),
        )
    else:
        order_col = SORTABLE_COLUMNS[sort]
        query = f"SELECT * FROM stations {where_clause} ORDER BY {order_col} COLLATE NOCASE {direction.upper()}"
        stations = db.execute(query, params).fetchall()

    all_types = [r["type"] for r in db.execute("SELECT DISTINCT type FROM stations ORDER BY type").fetchall()]
    all_countries = [r["country"] for r in db.execute("SELECT DISTINCT country FROM stations ORDER BY country").fetchall()]

    total = db.execute("SELECT COUNT(*) c FROM stations").fetchone()["c"]
    active_count = db.execute("SELECT COUNT(*) c FROM stations WHERE active = 1").fetchone()["c"]

    map_stations = [
        {
            "id": s["id"],
            "name": s["name"],
            "type": s["type"],
            "country": s["country"],
            "active": s["active"],
            "live": broadcast_status(s["schedule"], s["active"]),
            "frequency": s["frequency"],
            "schedule": s["schedule"],
            "lat": s["latitude"],
            "lon": s["longitude"],
        }
        for s in stations
        if s["latitude"] is not None and s["longitude"] is not None
    ]

    return render_template(
        "index.html",
        stations=stations,
        map_stations=map_stations,
        all_types=all_types,
        all_countries=all_countries,
        q=q,
        type_filter=type_filter,
        country_filter=country_filter,
        active_filter=active_filter,
        sort=sort,
        direction=direction,
        total=total,
        active_count=active_count,
        types=TYPES,
    )


@app.route("/station/new", methods=["GET", "POST"])
def new_station():
    if request.method == "POST":
        _save_station(None)
        return redirect(url_for("index"))
    return render_template("form.html", station=None, types=TYPES)


@app.route("/station/<int:station_id>/edit", methods=["GET", "POST"])
def edit_station(station_id):
    db = get_db()
    if request.method == "POST":
        _save_station(station_id)
        return redirect(url_for("index"))
    station = db.execute("SELECT * FROM stations WHERE id = ?", (station_id,)).fetchone()
    return render_template("form.html", station=station, types=TYPES)


@app.route("/station/<int:station_id>/delete", methods=["POST"])
def delete_station(station_id):
    db = get_db()
    db.execute("DELETE FROM stations WHERE id = ?", (station_id,))
    db.commit()
    return redirect(url_for("index"))


def _parse_coord(raw):
    raw = (raw or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _save_station(station_id):
    db = get_db()
    data = dict(
        name=request.form.get("name", "").strip(),
        type=request.form.get("type", "Onbekend"),
        country=request.form.get("country", "").strip(),
        frequency=request.form.get("frequency", "").strip(),
        schedule=request.form.get("schedule", "").strip(),
        active=1 if request.form.get("active") == "on" else 0,
        description=request.form.get("description", "").strip(),
        source=request.form.get("source", "").strip(),
        latitude=_parse_coord(request.form.get("latitude")),
        longitude=_parse_coord(request.form.get("longitude")),
    )
    if station_id is None:
        db.execute(
            """
            INSERT INTO stations (name, type, country, frequency, schedule, active, description, source, latitude, longitude)
            VALUES (:name, :type, :country, :frequency, :schedule, :active, :description, :source, :latitude, :longitude)
            """,
            data,
        )
    else:
        data["id"] = station_id
        db.execute(
            """
            UPDATE stations SET name=:name, type=:type, country=:country, frequency=:frequency,
                schedule=:schedule, active=:active, description=:description, source=:source,
                latitude=:latitude, longitude=:longitude
            WHERE id=:id
            """,
            data,
        )
    db.commit()


class _WebviewApi:
    def exit(self):
        import webview

        webview.windows[0].destroy()


if __name__ == "__main__":
    import threading

    import webview

    init_db()
    threading.Thread(
        target=lambda: app.run(port=5000, use_reloader=False, threaded=True),
        daemon=True,
    ).start()
    webview.create_window(
        "Numberstation Monitor",
        "http://127.0.0.1:5000",
        width=1280,
        height=860,
        min_size=(900, 600),
        js_api=_WebviewApi(),
    )
    webview.start()
