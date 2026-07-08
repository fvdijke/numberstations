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

APP_VERSION = "1.2"

app = Flask(
    __name__,
    template_folder=str(RESOURCE_DIR / "templates"),
    static_folder=str(RESOURCE_DIR / "static"),
)

TYPES = ["Militair", "Diplomatiek", "Inlichtingendienst", "Onbekend", "Tijdsignaal / Utility"]

TYPE_LABELS = {
    "nl": {t: t for t in TYPES},
    "en": {
        "Militair": "Military",
        "Diplomatiek": "Diplomatic",
        "Inlichtingendienst": "Intelligence Service",
        "Onbekend": "Unknown",
        "Tijdsignaal / Utility": "Time Signal / Utility",
    },
}

TRANSLATIONS = {
    "nl": {
        "app_subtitle": "Spy · Militair · Diplomatiek — HF Number Stations Tracker",
        "stat_total": "Totaal",
        "stat_active": "Actief",
        "stat_inactive": "Inactief",
        "exit_button": "Afsluiten",
        "exit_title": "Programma afsluiten",
        "lbl_search": "Zoeken",
        "search_placeholder": "naam of omschrijving...",
        "lbl_type": "Type",
        "all_types": "Alle types",
        "lbl_country": "Land",
        "all_countries": "Alle landen",
        "lbl_status": "Status",
        "all_statuses": "Alle statussen",
        "status_active": "Actief",
        "status_inactive": "Inactief",
        "filter_button": "Filter",
        "reset_button": "Reset",
        "new_station_button": "Nieuw station",
        "col_name": "Naam",
        "col_type": "Type",
        "col_country": "Land",
        "col_schedule": "Uitzendtijden",
        "col_status": "Status",
        "col_live": "Live",
        "col_description": "Omschrijving",
        "col_frequency": "Frequentie",
        "col_actions": "Acties",
        "edit_button": "Bewerk",
        "delete_button": "Verwijder",
        "delete_confirm_prefix": "Station '",
        "delete_confirm_suffix": "' verwijderen?",
        "empty_results": "Geen stations gevonden met deze filters.",
        "live_online": "ONLINE",
        "live_offline": "OFFLINE",
        "live_nb": "NB",
        "map_frequency_label": "Frequentie:",
        "map_schedule_label": "Schema:",
        "form_title_new": "Nieuw station",
        "form_title_edit": "Station bewerken",
        "lbl_name": "Naam",
        "lbl_frequency": "Frequentie",
        "field_frequency_placeholder": "bv. 4625 kHz",
        "lbl_schedule": "Uitzendtijden",
        "field_schedule_placeholder": "bv. dagelijks 20:00-21:00 UTC",
        "lbl_lat": "Breedtegraad (lat)",
        "field_lat_placeholder": "bv. 55.7558",
        "lbl_lon": "Lengtegraad (lon)",
        "field_lon_placeholder": "bv. 37.6173",
        "lbl_description": "Omschrijving",
        "lbl_source": "Bron / notitie",
        "field_active_label": "Station is momenteel actief",
        "save_button": "Opslaan",
        "cancel_button": "Annuleren",
        "lang_nl_title": "Nederlands",
        "lang_en_title": "English",
    },
    "en": {
        "app_subtitle": "Spy · Military · Diplomatic — HF Number Stations Tracker",
        "stat_total": "Total",
        "stat_active": "Active",
        "stat_inactive": "Inactive",
        "exit_button": "Exit",
        "exit_title": "Close the program",
        "lbl_search": "Search",
        "search_placeholder": "name or description...",
        "lbl_type": "Type",
        "all_types": "All types",
        "lbl_country": "Country",
        "all_countries": "All countries",
        "lbl_status": "Status",
        "all_statuses": "All statuses",
        "status_active": "Active",
        "status_inactive": "Inactive",
        "filter_button": "Filter",
        "reset_button": "Reset",
        "new_station_button": "New station",
        "col_name": "Name",
        "col_type": "Type",
        "col_country": "Country",
        "col_schedule": "Schedule",
        "col_status": "Status",
        "col_live": "Live",
        "col_description": "Description",
        "col_frequency": "Frequency",
        "col_actions": "Actions",
        "edit_button": "Edit",
        "delete_button": "Delete",
        "delete_confirm_prefix": "Delete station '",
        "delete_confirm_suffix": "'?",
        "empty_results": "No stations found with these filters.",
        "live_online": "ONLINE",
        "live_offline": "OFFLINE",
        "live_nb": "N/A",
        "map_frequency_label": "Frequency:",
        "map_schedule_label": "Schedule:",
        "form_title_new": "New station",
        "form_title_edit": "Edit station",
        "lbl_name": "Name",
        "lbl_frequency": "Frequency",
        "field_frequency_placeholder": "e.g. 4625 kHz",
        "lbl_schedule": "Schedule",
        "field_schedule_placeholder": "e.g. daily 20:00-21:00 UTC",
        "lbl_lat": "Latitude (lat)",
        "field_lat_placeholder": "e.g. 55.7558",
        "lbl_lon": "Longitude (lon)",
        "field_lon_placeholder": "e.g. 37.6173",
        "lbl_description": "Description",
        "lbl_source": "Source / note",
        "field_active_label": "Station is currently active",
        "save_button": "Save",
        "cancel_button": "Cancel",
        "lang_nl_title": "Nederlands",
        "lang_en_title": "English",
    },
}

# Publiek gedocumenteerde number stations (open-source radiomonitoring: ENIGMA 2000,
# priyom.org, Wikipedia e.d.). Operators worden nooit officieel bevestigd - status en
# toeschrijving zijn "vermoed" tenzij anders vermeld. Vul/corrigeer zelf via de interface.
SEED_STATIONS = [
    dict(
        name="UVB-76 \"The Buzzer\"",
        name_en="UVB-76 \"The Buzzer\"",
        latitude=55.9,
        longitude=36.7,
        type="Militair",
        country="Rusland",
        country_en="Russia",
        frequency="4625 kHz",
        frequency_en="4625 kHz",
        schedule="Continu (24/7), sporadisch onderbroken door Russische spraakberichten (\"Monolit\")",
        schedule_en="Continuous (24/7), occasionally interrupted by Russian voice messages (\"Monolit\")",
        active=1,
        description="Beroemdste number station: een continue zoemtoon sinds eind jaren '70/'82, "
        "af en toe onderbroken door korte code-berichten in het Russisch. Fungeert vermoedelijk "
        "als kanaalmarkering voor een militair commandonetwerk (Westelijk Militair District).",
        description_en="The most famous number station: a continuous buzz tone since the late "
        "1970s/1982, occasionally interrupted by short coded messages in Russian. Presumed to "
        "serve as a channel marker for a military command network (Western Military District).",
        source="https://priyom.org/military-stations/russia/the-buzzer ; https://en.wikipedia.org/wiki/UVB-76",
    ),
    dict(
        name="The Pip / \"Kaplya\"",
        name_en="The Pip / \"Kaplya\"",
        latitude=47.2357,
        longitude=39.7015,
        type="Militair",
        country="Rusland",
        country_en="Russia",
        frequency="5448 kHz (dag), 3756 kHz (nacht)",
        frequency_en="5448 kHz (day), 3756 kHz (night)",
        schedule="24/7; frequentiewissel dag/nacht rond 06:00-08:30 MSK, seizoensafhankelijk",
        schedule_en="24/7; day/night frequency switch around 06:00-08:30 MSK, season-dependent",
        active=1,
        description="Russisch militair commandonetwerk voor het Zuidelijk Militair District, "
        "uitgezonden vanuit Rostov-on-Don (72e communicatieknooppunt). Zendt routinematige "
        "statuschecks en versleutelde 'Monolith'-berichten naar circa 10 eenheden tegelijk. "
        "Werkt nauw samen met 'The Squeaky Wheel'.",
        description_en="Russian military command network for the Southern Military District, "
        "transmitted from Rostov-on-Don (72nd communications hub). Sends routine status checks "
        "and encrypted 'Monolith' messages to roughly 10 units at once. Works closely together "
        "with 'The Squeaky Wheel'.",
        source="https://priyom.org/military-stations/russia/the-pip",
    ),
    dict(
        name="The Squeaky Wheel",
        name_en="The Squeaky Wheel",
        latitude=47.3,
        longitude=39.75,
        type="Militair",
        country="Rusland",
        country_en="Russia",
        frequency="5367 kHz (dag), 3363.5 kHz (nacht)",
        frequency_en="5367 kHz (day), 3363.5 kHz (night)",
        schedule="24/7; frequentiewissel seizoensafhankelijk, 5-30 min variatie",
        schedule_en="24/7; frequency switch season-dependent, 5-30 min variation",
        active=1,
        description="Russisch militair commandonetwerk, zeer nauw gelieerd aan 'The Pip': binnen "
        "2-10 minuten na een 'Monolith'-bericht van Pip volgt vaak een vergelijkbaar bericht van "
        "dit station naar dezelfde ontvangers. Zendt naar tientallen roepnamen (bv. Penza07, Serna85).",
        description_en="Russian military command network, very closely affiliated with 'The "
        "Pip': within 2-10 minutes of a 'Monolith' message from Pip, a similar message from this "
        "station to the same recipients often follows. Transmits to dozens of callsigns (e.g. "
        "Penza07, Serna85).",
        source="https://priyom.org/military-stations/russia/the-squeaky-wheel",
    ),
    dict(
        name="S06s",
        name_en="S06s",
        latitude=50.4501,
        longitude=30.5234,
        type="Inlichtingendienst",
        country="Rusland / Oekraïne (operator vermoedelijk Oekraïens)",
        country_en="Russia / Ukraine (operator presumed Ukrainian)",
        frequency="11545 kHz",
        frequency_en="11545 kHz",
        schedule="Historisch: dinsdag en donderdag 12:00 UTC",
        schedule_en="Historical: Tuesday and Thursday 12:00 UTC",
        active=0,
        description="Korte berichten (5-8 groepen) in Russische stijl, met testtonen 10 en 2 "
        "minuten voor uitzending. Ondanks de gelijkenis met Russische stations wordt de operator "
        "als Oekraïens beschouwd. Alle activiteit stopte in de nacht van 23 op 24 februari 2022, "
        "samenvallend met het begin van de Russische invasie van Oekraïne.",
        description_en="Short messages (5-8 groups) in Russian style, with test tones 10 and 2 "
        "minutes before transmission. Despite the resemblance to Russian stations, the operator "
        "is considered Ukrainian. All activity stopped on the night of 23-24 February 2022, "
        "coinciding with the start of the Russian invasion of Ukraine.",
        source="https://priyom.org/number-stations/slavic/s06s",
    ),
    dict(
        name="XSL",
        name_en="XSL",
        latitude=55.7558,
        longitude=37.6173,
        type="Militair",
        country="Rusland",
        country_en="Russia",
        frequency="4233, 4292, 6419, 6445, 6466, 8555, 8589, 8703.5 kHz (USB)",
        frequency_en="4233, 4292, 6419, 6445, 6466, 8555, 8589, 8703.5 kHz (USB)",
        schedule="Dagelijks, meerdere uitzendingen",
        schedule_en="Daily, multiple transmissions",
        active=1,
        description="Morsecode-station met de identifier 'XSL' gevolgd door cijfergroepen, nog "
        "steeds waargenomen in de VS en Oceanië. Vermoedelijk Russische militaire communicatie.",
        description_en="Morse code station with the identifier 'XSL' followed by number groups, "
        "still observed in the US and Oceania. Presumed Russian military communication.",
        source="https://priyom.org/number-stations/operators/russian-7",
    ),
    dict(
        name="M12",
        name_en="M12",
        latitude=55.8,
        longitude=37.5,
        type="Militair",
        country="Rusland",
        country_en="Russia",
        frequency="varieert per uitzending (~6800-10300 kHz), 1-2 MHz hoger/lager per herhaling",
        frequency_en="varies per transmission (~6800-10300 kHz), 1-2 MHz higher/lower per repetition",
        schedule="Doorgaans 2x per week, 3 identieke uitzendingen 20 minuten na elkaar",
        schedule_en="Usually twice a week, 3 identical transmissions 20 minutes apart",
        active=1,
        description="Morsecode-variant van de 'Russian 7'-operator (vergelijkbare familie als "
        "S06/S06s). Cijfer '0' wordt als lange streep ('T') verzonden. Niet te verwarren met "
        "Cubaanse morse-stations, waarmee dit station eerder abusievelijk geassocieerd werd.",
        description_en="Morse code variant of the 'Russian 7' operator (similar family to "
        "S06/S06s). The digit '0' is sent as a long dash ('T'). Not to be confused with Cuban "
        "morse stations, with which this station was previously mistakenly associated.",
        source="https://priyom.org/number-stations/morse/m12",
    ),
    dict(
        name="Russisch diplomatiek netwerk (\"Network\")",
        name_en="Russian diplomatic network (\"Network\")",
        latitude=55.75,
        longitude=37.61,
        type="Diplomatiek",
        country="Rusland",
        country_en="Russia",
        frequency="circa 4600-22917 kHz, gepaarde Moskou-/doelfrequenties per ambassade",
        frequency_en="approx. 4600-22917 kHz, paired Moscow/target frequencies per embassy",
        schedule="Geen vaste openbare planning; puntpuntverbindingen op afroep",
        schedule_en="No fixed public schedule; point-to-point links on demand",
        active=1,
        description="HF-netwerk van het Russische ministerie van Buitenlandse Zaken voor "
        "verbindingen tussen Moskou en meer dan 80 ambassades, consulaten-generaal en permanente "
        "missies wereldwijd. Gebruikt X06-selectief-oproepsystemen en genummerde adressen per post.",
        description_en="HF network of the Russian Ministry of Foreign Affairs for links between "
        "Moscow and more than 80 embassies, consulates-general and permanent missions worldwide. "
        "Uses X06 selective-calling systems and numbered addresses per post.",
        source="https://priyom.org/diplomatic-stations/russia/network",
    ),
    dict(
        name="The Lincolnshire Poacher (E03)",
        name_en="The Lincolnshire Poacher (E03)",
        latitude=34.5904,
        longitude=32.988,
        type="Inlichtingendienst",
        country="Verenigd Koninkrijk (uitgezonden vanaf Cyprus)",
        country_en="United Kingdom (transmitted from Cyprus)",
        frequency="5422, 5746, 6485, 6900, 6959, 7337, 7755, 8464, 9251, 10426, 11545, 12603, 13375, 14487, 15682, 16084 kHz",
        frequency_en="5422, 5746, 6485, 6900, 6959, 7337, 7755, 8464, 9251, 10426, 11545, 12603, 13375, 14487, 15682, 16084 kHz",
        schedule="Dagelijks 12:00-22:00 UTC (laatste bekende schema)",
        schedule_en="Daily 12:00-22:00 UTC (last known schedule)",
        active=0,
        description="Vrouwenstem leest groepen van 5 cijfers, voorafgegaan door de Engelse "
        "volksmelodie 'Lincolnshire Poacher'. Wordt algemeen toegeschreven aan de Britse "
        "geheime dienst, gezonden vanaf RAF Akrotiri. Laatste opgevangen uitzending: 2 juli 2008.",
        description_en="A woman's voice reads groups of 5 digits, preceded by the English folk "
        "tune 'Lincolnshire Poacher'. Widely attributed to British intelligence, transmitted from "
        "RAF Akrotiri. Last intercepted broadcast: 2 July 2008.",
        source="https://en.wikipedia.org/wiki/Lincolnshire_Poacher_(numbers_station)",
    ),
    dict(
        name="Cherry Ripe (E03a)",
        name_en="Cherry Ripe (E03a)",
        latitude=-25.2744,
        longitude=133.7751,
        type="Inlichtingendienst",
        country="Australië",
        country_en="Australia",
        frequency="o.a. 7484, 8320, 9263, 10452, 11570, 12056, 13866, 14469, 15616, 15624, 17499, 20474, 21866 kHz",
        frequency_en="incl. 7484, 8320, 9263, 10452, 11570, 12056, 13866, 14469, 15616, 15624, 17499, 20474, 21866 kHz",
        schedule="Meerdere vaste tijdsloten per dag; 3 parallelle frequenties per uitzending",
        schedule_en="Multiple fixed time slots per day; 3 parallel frequencies per transmission",
        active=0,
        description="Zelfde format als de Lincolnshire Poacher (mogelijk zelfde operator), met "
        "de melodie 'Cherry Ripe' als intro. Na verhuizing van het zendstation naar Australië in "
        "2009 volgden nog kleine frequentiewijzigingen; laatste uitzendingen december 2009.",
        description_en="Same format as the Lincolnshire Poacher (possibly the same operator), "
        "with the tune 'Cherry Ripe' as an intro. After the transmitter site moved to Australia "
        "in 2009, a few minor frequency changes followed; last transmissions December 2009.",
        source="https://en.wikipedia.org/wiki/Cherry_Ripe_(numbers_station)",
    ),
    dict(
        name="Swedish Rhapsody (G02)",
        name_en="Swedish Rhapsody (G02)",
        latitude=52.2297,
        longitude=21.0122,
        type="Inlichtingendienst",
        country="Polen (naam is misleidend)",
        country_en="Poland (name is misleading)",
        frequency="3825, 4195, 4572, 4779, 4832, 5340, 5748, 6200, 6507, 7250, 8188, 8488 kHz",
        frequency_en="3825, 4195, 4572, 4779, 4832, 5340, 5748, 6200, 6507, 7250, 8188, 8488 kHz",
        schedule="Historisch, meerdere uitzendingen per week",
        schedule_en="Historical, multiple transmissions per week",
        active=0,
        description="Muziekdoosmelodie gevolgd door een meisjesstem die cijfergroepen in het "
        "Duits leest. Ondanks de naam en het Zweeds klinkende deuntje werd dit station "
        "toegeschreven aan het Poolse Ministerie van Openbare Veiligheid. Laatst gehoord op "
        "9 april 1998, daarna opgevolgd door E23.",
        description_en="Music-box tune followed by a girl's voice reading number groups in "
        "German. Despite the name and the Swedish-sounding tune, this station was attributed to "
        "the Polish Ministry of Public Security. Last heard on 9 April 1998, later succeeded by "
        "E23.",
        source="https://en.wikipedia.org/wiki/Swedish_Rhapsody_(numbers_station)",
    ),
    dict(
        name="E10",
        name_en="E10",
        latitude=32.0853,
        longitude=34.7818,
        type="Inlichtingendienst",
        country="Onbekend (vermoedelijk Israël / Mossad)",
        country_en="Unknown (presumed Israel / Mossad)",
        frequency="7 parallelle sub-stations (ART, EZI, FTJ, JSR, PCD, ULX, YHF), elk eigen frequentieband",
        frequency_en="7 parallel sub-stations (ART, EZI, FTJ, JSR, PCD, ULX, YHF), each with its own frequency band",
        schedule="30-minuten-sloten (H+00 en H+30) per sub-station",
        schedule_en="30-minute slots (H+00 and H+30) per sub-station",
        active=0,
        description="Engelstalig cijferstation, vaak toegeschreven aan de Israëlische Mossad. "
        "Bestond uit zeven parallelle netwerken met elk een eigen 3-letter ID, vermoedelijk voor "
        "verschillende doelgebieden. Alle uitzendingen stopten in het voorjaar van 2010.",
        description_en="English-language number station, often attributed to the Israeli "
        "Mossad. Consisted of seven parallel networks each with its own 3-letter ID, presumably "
        "for different target areas. All transmissions stopped in spring 2010.",
        source="https://priyom.org/number-stations/english/e10",
    ),
    dict(
        name="4XZ",
        name_en="4XZ",
        latitude=32.794,
        longitude=34.9896,
        type="Militair",
        country="Israël",
        country_en="Israel",
        frequency="2680, 4331, 6607, 10231 kHz (continu); extra banden tijdens marineoefeningen",
        frequency_en="2680, 4331, 6607, 10231 kHz (continuous); additional bands during naval exercises",
        schedule="24/7 gelijktijdig op de vier hoofdfrequenties",
        schedule_en="24/7 simultaneously on the four main frequencies",
        active=1,
        description="Vanuit Haifa uitgezonden morsecode-station (CW) met circa 900 "
        "vijf-lettergroepberichten per maand (10-30 nieuwe berichten per dag). Cijferreeksen "
        "worden in omgekeerde volgorde verzonden, vermoedelijk vanwege het Hebreeuwse "
        "schrift van rechts naar links.",
        description_en="Morse code station (CW) transmitted from Haifa with about 900 "
        "five-letter-group messages per month (10-30 new messages per day). Digit sequences are "
        "transmitted in reverse order, presumably due to the right-to-left Hebrew script.",
        source="https://priyom.org/military-stations/israel/4xz",
    ),
    dict(
        name="Atención / HM01",
        name_en="Atención / HM01",
        latitude=23.1136,
        longitude=-82.3666,
        type="Inlichtingendienst",
        country="Cuba",
        country_en="Cuba",
        frequency="9065, 9155, 9240, 9330, 10345, 10715, 10860, 11435, 11462, 11530, 11635, 12180, 13435, 14375, 16180, 17480 kHz",
        frequency_en="9065, 9155, 9240, 9330, 10345, 10715, 10860, 11435, 11462, 11530, 11635, 12180, 13435, 14375, 16180, 17480 kHz",
        schedule="Voorheen meerdere uitzendingen per dag/nacht, jaarrond",
        schedule_en="Formerly multiple transmissions per day/night, year-round",
        active=0,
        description="Opvolger van het klassieke 'Atención'-station; toegeschreven aan de "
        "Cubaanse inlichtingendienst DGI en genoemd in de rechtszaak tegen de 'Cuban Five'. "
        "De gebruikte zender viel op 23 augustus 2024 definitief uit door een storing; sindsdien "
        "grotendeels stil, met slechts sporadische testfragmenten begin 2026.",
        description_en="Successor to the classic 'Atención' station; attributed to the Cuban "
        "intelligence service DGI and mentioned in the trial against the 'Cuban Five'. The "
        "transmitter used failed permanently on 23 August 2024 due to a fault; largely silent "
        "since then, with only sporadic test fragments in early 2026.",
        source="https://priyom.org/number-stations/digital/hm01",
    ),
    dict(
        name="Yosemite Sam",
        name_en="Yosemite Sam",
        latitude=35.0844,
        longitude=-106.6504,
        type="Onbekend",
        country="Verenigde Staten (vermoedelijke zenderlocatie: omgeving Albuquerque, New Mexico)",
        country_en="United States (presumed transmitter location: near Albuquerque, New Mexico)",
        frequency="3700, 4300, 6500, 10500 kHz (DSB)",
        frequency_en="3700, 4300, 6500, 10500 kHz (DSB)",
        schedule="Alleen waargenomen december 2004 - februari 2005; steeds 7 sec. na het hele uur",
        schedule_en="Only observed December 2004 - February 2005; always 7 sec. after the hour",
        active=0,
        description="Kort actief cijferstation met een databurst gevolgd door een sample van "
        "Yosemite Sam ('Varmint, I'm a-gonna blow yah t'smithereenies!'). Doel en operator nooit "
        "bevestigd; niet meer waargenomen na februari 2005.",
        description_en="Briefly active number station with a data burst followed by a sample of "
        "Yosemite Sam ('Varmint, I'm a-gonna blow yah t'smithereenies!'). Purpose and operator "
        "never confirmed; not observed again after February 2005.",
        source="https://en.wikipedia.org/wiki/Yosemite_Sam_(shortwave)",
    ),
    dict(
        name="State Dept. Emergency & Evacuation Network",
        name_en="State Dept. Emergency & Evacuation Network",
        latitude=38.9072,
        longitude=-77.0369,
        type="Diplomatiek",
        country="Verenigde Staten",
        country_en="United States",
        frequency="10 vaste USB-frequenties, 5748.6-24883.6 kHz (2G ALE)",
        frequency_en="10 fixed USB frequencies, 5748.6-24883.6 kHz (2G ALE)",
        schedule="Wekelijkse radiochecks per regionaal netwerk, doorgaans rond 10:00 of 15:00 lokale tijd",
        schedule_en="Weekly radio checks per regional network, usually around 10:00 or 15:00 local time",
        active=1,
        description="HF-noodnetwerk van het Amerikaanse ministerie van Buitenlandse Zaken voor "
        "ambassades, consulaten en thuisposten wanneer reguliere verbindingen uitvallen. "
        "Regionale netwerken (bv. Caribbean, Centraal-Europa) hebben elk een Network Control "
        "Station; roepnamen volgen het patroon KXX## of WNG###.",
        description_en="HF emergency network of the US Department of State for embassies, "
        "consulates and home stations when regular communications fail. Regional networks (e.g. "
        "Caribbean, Central Europe) each have a Network Control Station; callsigns follow the "
        "pattern KXX## or WNG###.",
        source="https://priyom.org/diplomatic-stations/united-states",
    ),
    dict(
        name="DPRK-ARQ",
        name_en="DPRK-ARQ",
        latitude=39.0392,
        longitude=125.7625,
        type="Diplomatiek",
        country="Noord-Korea",
        country_en="North Korea",
        frequency="7-25 MHz band (LSB, BFSK 600Bd/600Hz en MSK 1200Bd/600Hz)",
        frequency_en="7-25 MHz band (LSB, BFSK 600Bd/600Hz and MSK 1200Bd/600Hz)",
        schedule="Vaste dagelijkse contactmomenten per ambassade, doorgaans 2x per dag overdag",
        schedule_en="Fixed daily contact windows per embassy, usually twice a day during daytime",
        active=1,
        description="Noord-Koreaans diplomatiek HF-netwerk met een eigen ARQ-modem (in gebruik "
        "sinds eind 2003) voor verbindingen tussen Pyongyang en ambassades wereldwijd. Verkeer "
        "bestaat vooral uit versleutelde 5-cijfergroepen, met incidentele Koreaanstalige "
        "duidelijke tekst (persberichten).",
        description_en="North Korean diplomatic HF network with its own ARQ modem (in use since "
        "late 2003) for links between Pyongyang and embassies worldwide. Traffic mostly consists "
        "of encrypted 5-digit groups, with occasional plaintext Korean-language content (press "
        "releases).",
        source="https://priyom.org/diplomatic-stations/north-korea",
    ),
    dict(
        name="V24",
        name_en="V24",
        latitude=37.5665,
        longitude=126.978,
        type="Onbekend",
        country="Vermoedelijk Zuid-Korea (ondanks Koreaanstalige inhoud)",
        country_en="Presumed South Korea (despite Korean-language content)",
        frequency="4500, 4600, 4900, 5115, 5715, 6215, 6330, 6730 kHz (5115/5715/6215 meest gerapporteerd)",
        frequency_en="4500, 4600, 4900, 5115, 5715, 6215, 6330, 6730 kHz (5115/5715/6215 most reported)",
        schedule="Onregelmatig, historisch vooral 's avonds",
        schedule_en="Irregular, historically mostly in the evening",
        active=0,
        description="Koreaanstalig cijferstation. Peilingen door Zuid-Koreaanse "
        "radioamateurs plaatsten de zender in de buurt van Seoel, wat erop wijst dat dit station "
        "eerder door Zuid-Korea dan door Noord-Korea wordt geëxploiteerd. Van juni 2015 tot "
        "februari 2016 uit de lucht; laatst gehoord september 2020.",
        description_en="Korean-language number station. Direction-finding by South Korean radio "
        "amateurs placed the transmitter near Seoul, suggesting this station is operated by "
        "South Korea rather than North Korea. Off the air from June 2015 to February 2016; last "
        "heard September 2020.",
        source="https://priyom.org/number-stations/other/v24",
    ),
    dict(
        name="Egyptisch MFA-diplomatiek netwerk",
        name_en="Egyptian MFA diplomatic network",
        latitude=30.0444,
        longitude=31.2357,
        type="Diplomatiek",
        country="Egypte",
        country_en="Egypt",
        frequency="niet publiek gedocumenteerd (SITOR-A / Codan 3012)",
        frequency_en="not publicly documented (SITOR-A / Codan 3012)",
        schedule="Dagelijkse ambassaderapportage, exacte tijden niet gedocumenteerd",
        schedule_en="Daily embassy reporting, exact times not documented",
        active=1,
        description="HF-netwerk van het Egyptische ministerie van Buitenlandse Zaken, met "
        "hub-stations in Caïro (codes 99901-99924) en tientallen ambassades/consulaten "
        "wereldwijd (bv. Washington 66601, Moskou 22205, Parijs 11102). Verkeer bestaat uit "
        "administratieve Arabische berichten en 5-cijferige hexadecimale groepen.",
        description_en="HF network of the Egyptian Ministry of Foreign Affairs, with hub "
        "stations in Cairo (codes 99901-99924) and dozens of embassies/consulates worldwide "
        "(e.g. Washington 66601, Moscow 22205, Paris 11102). Traffic consists of administrative "
        "Arabic messages and 5-digit hexadecimal groups.",
        source="https://priyom.org/diplomatic-stations/egypt",
    ),
    dict(
        name="V13 (New Star Broadcasting)",
        name_en="V13 (New Star Broadcasting)",
        latitude=25.033,
        longitude=121.5654,
        type="Onbekend",
        country="Taiwan",
        country_en="Taiwan",
        frequency="7502, 7688, 8300, 9276, 11430, 13974, 15890, 18040 kHz (USB/AM)",
        frequency_en="7502, 7688, 8300, 9276, 11430, 13974, 15890, 18040 kHz (USB/AM)",
        schedule="Meerdere vaste tijdsloten",
        schedule_en="Multiple fixed time slots",
        active=1,
        description="Taiwanees cijferstation met een kenmerkende fluitmelodie als intro. Operator "
        "niet publiek bevestigd.",
        description_en="Taiwanese number station with a distinctive whistled tune as an intro. "
        "Operator not publicly confirmed.",
        source="https://www.numbers-stations.com/various/v13-new-star-broadcasting/",
    ),
    dict(
        name="XM \"Whales\" / The Backwards Music Station",
        name_en="XM \"Whales\" / The Backwards Music Station",
        latitude=None,
        longitude=None,
        type="Onbekend",
        country="Onbekend (waarnemingen wijzen op VS/VK)",
        country_en="Unknown (observations point to US/UK)",
        frequency="3634 kHz (LSB), 10512 kHz, 10363 kHz",
        frequency_en="3634 kHz (LSB), 10512 kHz, 10363 kHz",
        schedule="Onregelmatig, alleen waargenomen tot 2004",
        schedule_en="Irregular, only observed until 2004",
        active=0,
        description="Muziekfragmenten die achterstevoren worden afgespeeld (vergeleken met "
        "walvisgeluiden), zonder duidelijke cijfercodes. Niet te verwarren met V13 (New Star "
        "Broadcasting), een apart Taiwanees station. Oorsprong en doel nooit vastgesteld.",
        description_en="Music fragments played backwards (compared to whale sounds), without "
        "clear number codes. Not to be confused with V13 (New Star Broadcasting), a separate "
        "Taiwanese station. Origin and purpose never established.",
        source="https://www.synthtopia.com/content/2010/01/30/the-backward-music-station-enigma-xm/",
    ),
    dict(
        name="Firedrake",
        name_en="Firedrake",
        latitude=39.9042,
        longitude=116.4074,
        type="Militair",
        country="China",
        country_en="China",
        frequency="o.a. 7185, 9355, 9455, 9530, 9680, 9780, 9905, 9930, 10135, 11520, 11550, 11765, 11785, 11925, 13625, 13715, 13725, 13830, 15510, 17330, 17555, 17560, 17685, 21660 kHz",
        frequency_en="incl. 7185, 9355, 9455, 9530, 9680, 9780, 9905, 9930, 10135, 11520, 11550, 11765, 11785, 11925, 13625, 13715, 13725, 13830, 15510, 17330, 17555, 17560, 17685, 21660 kHz",
        schedule="Circa 10:20-20:20 UTC, gelijktijdig op tientallen frequenties",
        schedule_en="Approx. 10:20-20:20 UTC, simultaneously on dozens of frequencies",
        active=1,
        description="Geen klassiek cijferstation maar een Chinese stoorzender die een uur durend "
        "volksliedje uitzendt over doelfrequenties van o.a. Sound of Hope, VOA en BBC World "
        "Service. Signaal getraceerd naar de ChinaSat-satellietvoeding van China National Radio.",
        description_en="Not a classic number station but a Chinese jammer that broadcasts an "
        "hour-long folk tune over target frequencies including Sound of Hope, VOA and BBC World "
        "Service. Signal traced to the ChinaSat satellite feed of China National Radio.",
        source="https://www.sigidwiki.com/wiki/Chinese_Firedrake_Jammer",
    ),
    dict(
        name="V32 \"Tavajjoh\" (Farsi-station)",
        name_en="V32 \"Tavajjoh\" (Farsi station)",
        latitude=48.7758,
        longitude=9.1829,
        type="Inlichtingendienst",
        country="Doelgebied Iran; vermoedelijke oorsprong VS (zender bij Stuttgart, Duitsland)",
        country_en="Target area Iran; presumed origin US (transmitter near Stuttgart, Germany)",
        frequency="7842 kHz (voorheen 7910 kHz, verplaatst na Iraanse jamming)",
        frequency_en="7842 kHz (formerly 7910 kHz, moved after Iranian jamming)",
        schedule="Dagelijks 02:00 en 18:00 UTC, 6 berichten van 20 minuten (totaal ~2 uur)",
        schedule_en="Daily 02:00 and 18:00 UTC, 6 messages of 20 minutes (total ~2 hours)",
        active=1,
        description="Nieuw Perzischtalig cijferstation, voor het eerst gehoord op 28 februari "
        "2026, circa 12 uur na de eerste aanvallen die de Iran-oorlog van 2026 inluidden. Elke "
        "uitzending begint met drie keer 'Tavajjoh' ('Let op'), gevolgd door een 5-cijferige "
        "header en cijfergroepen. Wordt verondersteld een Amerikaanse inlichtingenoperatie "
        "tegen het Iraanse regime te zijn.",
        description_en="New Persian-language number station, first heard on 28 February 2026, "
        "about 12 hours after the initial strikes that opened the 2026 Iran war. Each "
        "transmission begins with 'Tavajjoh' ('Attention') said three times, followed by a "
        "5-digit header and number groups. Presumed to be a US intelligence operation against "
        "the Iranian regime.",
        source="https://priyom.org/number-stations/other/v32 ; https://en.wikipedia.org/wiki/V32_(numbers_station)",
    ),
    dict(
        name="E06",
        name_en="E06",
        latitude=55.7558,
        longitude=37.6173,
        type="Inlichtingendienst",
        country="Rusland",
        country_en="Russia",
        frequency="varieert; gezonden vanaf Moskou, Orenburg, Chita, Chabarovsk en Havana",
        frequency_en="varies; transmitted from Moscow, Orenburg, Chita, Khabarovsk and Havana",
        schedule="Doorgaans 2 uitzendingen per dag, 1 uur na elkaar",
        schedule_en="Usually 2 transmissions per day, 1 hour apart",
        active=1,
        description="Engelstalige mode van de 'Russian 6'-operator (vermoedelijk GRU-gelieerd). "
        "Mannenstem leest cijfergroepen. Vast onderdeel van dezelfde familie als S06 en het "
        "inmiddels gepensioneerde G06.",
        description_en="English-language mode of the 'Russian 6' operator (presumed "
        "GRU-affiliated). A man's voice reads number groups. A fixed part of the same family as "
        "S06 and the now-retired G06.",
        source="https://priyom.org/number-stations/english/e06 ; https://priyom.org/number-stations/operators/russian-6",
    ),
    dict(
        name="S06",
        name_en="S06",
        latitude=55.7,
        longitude=37.55,
        type="Inlichtingendienst",
        country="Rusland",
        country_en="Russia",
        frequency="varieert; zelfde zendlocaties als E06",
        frequency_en="varies; same transmitter sites as E06",
        schedule="Zelfde schema als E06, afwisselend per taal",
        schedule_en="Same schedule as E06, alternating by language",
        active=1,
        description="Russischtalige tegenhanger van E06 binnen de 'Russian 6'-operator, "
        "toegeschreven aan de Russische GRU.",
        description_en="Russian-language counterpart of E06 within the 'Russian 6' operator, "
        "attributed to the Russian GRU.",
        source="https://priyom.org/number-stations/slavic/s06",
    ),
    dict(
        name="G06",
        name_en="G06",
        latitude=55.8,
        longitude=37.65,
        type="Inlichtingendienst",
        country="Rusland",
        country_en="Russia",
        frequency="varieert; zelfde zendlocaties als E06/S06",
        frequency_en="varies; same transmitter sites as E06/S06",
        schedule="Historisch, zelfde schema als E06",
        schedule_en="Historical, same schedule as E06",
        active=0,
        description="Duitstalige mode van de 'Russian 6'-operator. Volledig uit gebruik genomen "
        "in maart 2021; de zendlocatie Smolensk werd in hetzelfde jaar stilgelegd.",
        description_en="German-language mode of the 'Russian 6' operator. Fully decommissioned "
        "in March 2021; the Smolensk transmitter site was shut down the same year.",
        source="https://priyom.org/number-stations/german/g06",
    ),
    dict(
        name="E11 \"Oblique\"",
        name_en="E11 \"Oblique\"",
        latitude=52.2297,
        longitude=21.0122,
        type="Inlichtingendienst",
        country="Polen",
        country_en="Poland",
        frequency="varieert per seizoen (3 vaste frequenties per jaardeel), o.a. 4181, 5082, 6923, 9052 kHz",
        frequency_en="varies per season (3 fixed frequencies per part of the year), incl. 4181, 5082, 6923, 9052 kHz",
        schedule="Frequent, meerdere vaste schema's per week sinds de jaren '80",
        schedule_en="Frequent, multiple fixed schedules per week since the 1980s",
        active=1,
        description="Engelstalige cijferstation van de 'Polish 11'-operator (vermoedelijk Poolse "
        "militaire inlichtingendienst SWW). Een van de actiefste nog bestaande cijferstations. "
        "Zendlocatie bij Warschau is door onderzoekers gelokaliseerd.",
        description_en="English-language number station of the 'Polish 11' operator (presumed "
        "Polish military intelligence SWW). One of the most active number stations still in "
        "existence. The transmitter site near Warsaw has been located by researchers.",
        source="https://priyom.org/number-stations/english/e11 ; https://badcyber.com/the-location-of-a-polish-numbers-station-near-warsaw-has-been-discovered/",
    ),
    dict(
        name="S11a",
        name_en="S11a",
        latitude=52.2,
        longitude=21.05,
        type="Inlichtingendienst",
        country="Polen",
        country_en="Poland",
        frequency="niet volledig gedocumenteerd",
        frequency_en="not fully documented",
        schedule="Vast weekschema",
        schedule_en="Fixed weekly schedule",
        active=1,
        description="Russischtalige mode van dezelfde 'Polish 11'-operator als E11, begonnen in "
        "1994 als vervanger van het Poolstalige S11. Ondanks de Russische taal dus een Pools "
        "station, niet Russisch.",
        description_en="Russian-language mode of the same 'Polish 11' operator as E11, started "
        "in 1994 as a replacement for the Polish-language S11. Despite the Russian language, "
        "this is therefore a Polish station, not Russian.",
        source="https://priyom.org/number-stations/slavic/s11a",
    ),
    dict(
        name="E17z",
        name_en="E17z",
        latitude=50.4501,
        longitude=30.5234,
        type="Inlichtingendienst",
        country="Onbekend (aanwijzingen richting Oekraïne)",
        country_en="Unknown (indications point to Ukraine)",
        frequency="niet volledig gedocumenteerd",
        frequency_en="not fully documented",
        schedule="Eén vast schema ('217'), vergelijkbaar met S06s",
        schedule_en="One fixed schedule ('217'), similar to S06s",
        active=0,
        description="Cijferstation dat qua gedrag sterk lijkt op S06s (mogelijk zelfde, "
        "Oekraïens vermoede operator). Aangezien S06s alle activiteit staakte bij het begin van "
        "de Russische invasie van Oekraïne (24 februari 2022), wordt aangenomen dat dit station "
        "sindsdien eveneens stil ligt.",
        description_en="Number station whose behavior closely resembles S06s (possibly the "
        "same, presumed Ukrainian operator). Since S06s ceased all activity at the start of the "
        "Russian invasion of Ukraine (24 February 2022), this station is assumed to have been "
        "silent since then as well.",
        source="https://priyom.org/number-stations/english/e17z ; https://warontherocks.com/2018/05/explaining-the-mystery-of-numbers-stations/",
    ),
    dict(
        name="V02a \"Atención\" (klassiek)",
        name_en="V02a \"Atención\" (classic)",
        latitude=23.1136,
        longitude=-82.3666,
        type="Inlichtingendienst",
        country="Cuba",
        country_en="Cuba",
        frequency="5800, 5883, 5898 kHz",
        frequency_en="5800, 5883, 5898 kHz",
        schedule="Historisch: 1-2x per maand, dinsdag/donderdag",
        schedule_en="Historical: 1-2x per month, Tuesday/Thursday",
        active=0,
        description="Voorloper van HM01, actief vanaf 1997 als vervanger van V02. Toegeschreven "
        "aan de Cubaanse inlichtingendienst DGI. Buiten gebruik geraakt na het wegvallen van de "
        "morse-tegenhanger M08a in februari 2019; sindsdien volledig vervangen door HM01.",
        description_en="Predecessor of HM01, active from 1997 as a replacement for V02. "
        "Attributed to the Cuban intelligence service DGI. Fell out of use after the "
        "discontinuation of its morse counterpart M08a in February 2019; fully replaced by HM01 "
        "since then.",
        source="https://priyom.org/number-stations/other/v02a",
    ),
    dict(
        name="V07 \"The Spanish Man/Lady\"",
        name_en="V07 \"The Spanish Man/Lady\"",
        latitude=48.4827,
        longitude=135.0838,
        type="Inlichtingendienst",
        country="Rusland (doelgebied vermoedelijk Latijns-Amerika)",
        country_en="Russia (target area presumed Latin America)",
        frequency="niet volledig gedocumenteerd; zendlocatie getraceerd naar Chabarovsk",
        frequency_en="not fully documented; transmitter site traced to Khabarovsk",
        schedule="Eén vast Pacifisch schema",
        schedule_en="One fixed Pacific schedule",
        active=1,
        description="Spaanstalig cijferstation van de 'Russian 7'-operator (vermoedelijk "
        "Russische SVR). Ontdekt in 1995 met een mannenstem, sinds 2001 een vrouwenstem. Niet te "
        "verwarren met een Russischtalige uitzending: de taal is Spaans.",
        description_en="Spanish-language number station of the 'Russian 7' operator (presumed "
        "Russian SVR). Discovered in 1995 with a man's voice, a woman's voice since 2001. Not to "
        "be confused with a Russian-language broadcast: the language is Spanish.",
        source="https://priyom.org/number-stations/other/v07 ; https://priyom.org/blog/priyom-pinpoints-v07-transmissions-to-khabarovsk",
    ),
    dict(
        name="VC01 \"Chinese Robot\"",
        name_en="VC01 \"Chinese Robot\"",
        latitude=39.9,
        longitude=116.4,
        type="Militair",
        country="China",
        country_en="China",
        frequency="o.a. 3623, 7083, 8107 kHz (USB)",
        frequency_en="incl. 3623, 7083, 8107 kHz (USB)",
        schedule="Vrijwel continu (24/7) op meerdere frequenties",
        schedule_en="Almost continuous (24/7) on multiple frequencies",
        active=1,
        description="Zeer snel uitgesproken Chinese cijfergroepen (circa 3 cijfers per seconde), "
        "vermoedelijk gelieerd aan de Chinese luchtverdediging. Zwak te ontvangen in Europa, "
        "beter via ontvangers in Hongkong.",
        description_en="Very rapidly spoken Chinese number groups (about 3 digits per second), "
        "presumably affiliated with Chinese air defense. Weakly receivable in Europe, better via "
        "receivers in Hong Kong.",
        source="https://priyom.org/number-stations/other/vc01",
    ),
    dict(
        name="V22 \"Chinese II\"",
        name_en="V22 \"Chinese II\"",
        latitude=39.95,
        longitude=116.45,
        type="Militair",
        country="China",
        country_en="China",
        frequency="8375 kHz AM (Europa); 8375, 10200, 10520, 16520 kHz (Japan)",
        frequency_en="8375 kHz AM (Europe); 8375, 10200, 10520, 16520 kHz (Japan)",
        schedule="Maandag-vrijdag 13:00, 13:30, 14:00, 14:30 UTC",
        schedule_en="Monday-Friday 13:00, 13:30, 14:00, 14:30 UTC",
        active=1,
        description="Chinees cijferstation met 4-cijferige groepen; in Japan voorafgegaan door de "
        "aankondiging 'All listening stations in the country, this is Beijing'. In Europa vrijwel "
        "uitsluitend het nulbericht (QRU) waargenomen.",
        description_en="Chinese number station with 4-digit groups; in Japan preceded by the "
        "announcement 'All listening stations in the country, this is Beijing'. In Europe, "
        "almost exclusively the null message (QRU) has been observed.",
        source="https://priyom.org/number-stations/other/v22",
    ),
    dict(
        name="Bulgaars MFA-diplomatiek netwerk",
        name_en="Bulgarian MFA diplomatic network",
        latitude=42.6977,
        longitude=23.3219,
        type="Diplomatiek",
        country="Bulgarije",
        country_en="Bulgaria",
        frequency="niet onafhankelijk geverifieerd (gemeld: 5145-18520 kHz, RFSM-8000/MIL-STD-188-110)",
        frequency_en="not independently verified (reported: 5145-18520 kHz, RFSM-8000/MIL-STD-188-110)",
        schedule="Dagelijkse geplande uitzendingen (gemeld, niet onafhankelijk geverifieerd)",
        schedule_en="Daily scheduled transmissions (reported, not independently verified)",
        active=1,
        description="HF-netwerk van het Bulgaarse ministerie van Buitenlandse Zaken, Sofia naar "
        "ambassades wereldwijd. Bestaan bevestigd via priyom.org; gedetailleerde frequentielijst "
        "hieronder is afkomstig uit een lokale SIGINT-projectdatabase en nog niet 1-op-1 "
        "geverifieerd tegen priyom.org zelf.",
        description_en="HF network of the Bulgarian Ministry of Foreign Affairs, Sofia to "
        "embassies worldwide. Existence confirmed via priyom.org; the detailed frequency list "
        "above originates from a local SIGINT project database and has not yet been verified "
        "one-to-one against priyom.org itself.",
        source="https://priyom.org/diplomatic-stations/bulgaria",
    ),
    dict(
        name="Tsjechisch MFA-diplomatiek netwerk",
        name_en="Czech MFA diplomatic network",
        latitude=50.0755,
        longitude=14.4378,
        type="Diplomatiek",
        country="Tsjechië",
        country_en="Czechia",
        frequency="niet volledig gedocumenteerd (PACTOR-III, USB)",
        frequency_en="not fully documented (PACTOR-III, USB)",
        schedule="Vaste verbindingen met niet-Europese ambassades",
        schedule_en="Fixed links with non-European embassies",
        active=1,
        description="HF-netwerk van het Tsjechische ministerie van Buitenlandse Zaken, gebruikt "
        "vooral voor connectiviteit met ambassades buiten Europa via PACTOR-III.",
        description_en="HF network of the Czech Ministry of Foreign Affairs, used mainly for "
        "connectivity with embassies outside Europe via PACTOR-III.",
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
            name_en TEXT,
            type TEXT NOT NULL,
            country TEXT NOT NULL,
            country_en TEXT,
            frequency TEXT,
            frequency_en TEXT,
            schedule TEXT,
            schedule_en TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            description TEXT,
            description_en TEXT,
            source TEXT,
            latitude REAL,
            longitude REAL
        )
        """
    )
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")

    # Migrate databases created before the bilingual columns existed.
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(stations)").fetchall()}
    for col in ("name_en", "country_en", "frequency_en", "schedule_en", "description_en"):
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE stations ADD COLUMN {col} TEXT")

    if fresh:
        conn.executemany(
            """
            INSERT INTO stations (
                name, name_en, type, country, country_en, frequency, frequency_en,
                schedule, schedule_en, active, description, description_en, source,
                latitude, longitude
            )
            VALUES (
                :name, :name_en, :type, :country, :country_en, :frequency, :frequency_en,
                :schedule, :schedule_en, :active, :description, :description_en, :source,
                :latitude, :longitude
            )
            """,
            SEED_STATIONS,
        )
    conn.commit()
    conn.close()


def get_lang():
    row = get_db().execute("SELECT value FROM settings WHERE key = 'lang'").fetchone()
    if row and row["value"] in ("nl", "en"):
        return row["value"]
    return "en"


def set_lang(code):
    db = get_db()
    db.execute(
        "INSERT INTO settings (key, value) VALUES ('lang', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (code,),
    )
    db.commit()


def loc(row, field, lang):
    """Return the display value for a translatable field, falling back to the
    Dutch (canonical) value when no English translation was filled in."""
    if lang == "en":
        return row[f"{field}_en"] or row[field]
    return row[field]


@app.context_processor
def inject_i18n():
    lang = get_lang()
    return dict(
        lang=lang,
        t=lambda key: TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, key),
        type_label=lambda value: TYPE_LABELS.get(lang, {}).get(value, value),
        app_version=APP_VERSION,
    )


@app.route("/lang/<code>")
def set_language(code):
    if code in ("nl", "en"):
        set_lang(code)
    return redirect(request.referrer or url_for("index"))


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

# Columns that have a parallel "<col>_en" translation to sort/filter by when
# the UI language is English.
TRANSLATABLE_COLUMNS = {"name", "country", "schedule", "frequency", "description"}


@app.route("/")
def index():
    db = get_db()
    lang = get_lang()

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
        where.append("(name LIKE ? OR name_en LIKE ? OR description LIKE ? OR description_en LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%", f"%{q}%"])
    if type_filter:
        where.append("type = ?")
        params.append(type_filter)
    if country_filter:
        where.append("(country = ? OR country_en = ?)")
        params.extend([country_filter, country_filter])
    if active_filter in ("0", "1"):
        where.append("active = ?")
        params.append(int(active_filter))

    where_clause = f"WHERE {' AND '.join(where)}" if where else ""

    if sort == "status":
        # Broadcast status is computed live, not stored in the DB, so it can't be
        # sorted via SQL: fetch, then sort in Python (name as stable tiebreaker).
        query = f"SELECT * FROM stations {where_clause}"
        rows = db.execute(query, params).fetchall()
        status_rank = {"online": 0, "nb": 1, "offline": 2}
        rows = sorted(rows, key=lambda s: s["name"].lower())
        rows = sorted(
            rows,
            key=lambda s: status_rank[broadcast_status(s["schedule"], s["active"])],
            reverse=(direction == "desc"),
        )
    else:
        order_col = SORTABLE_COLUMNS[sort]
        order_expr = f"COALESCE({order_col}_en, {order_col})" if lang == "en" and order_col in TRANSLATABLE_COLUMNS else order_col
        query = f"SELECT * FROM stations {where_clause} ORDER BY {order_expr} COLLATE NOCASE {direction.upper()}"
        rows = db.execute(query, params).fetchall()

    stations = []
    for r in rows:
        d = dict(r)
        d["name"] = loc(r, "name", lang)
        d["country"] = loc(r, "country", lang)
        d["frequency"] = loc(r, "frequency", lang)
        d["description"] = loc(r, "description", lang)
        d["schedule_display"] = loc(r, "schedule", lang)
        stations.append(d)

    type_rows = db.execute("SELECT DISTINCT type FROM stations ORDER BY type").fetchall()
    all_types = [r["type"] for r in type_rows]

    country_rows = db.execute("SELECT DISTINCT country, country_en FROM stations").fetchall()
    all_countries = sorted({loc(r, "country", lang) for r in country_rows})

    total = db.execute("SELECT COUNT(*) c FROM stations").fetchone()["c"]
    active_count = db.execute("SELECT COUNT(*) c FROM stations WHERE active = 1").fetchone()["c"]

    map_stations = [
        {
            "id": s["id"],
            "name": s["name"],
            "type": TYPE_LABELS.get(lang, {}).get(s["type"], s["type"]),
            "country": s["country"],
            "active": s["active"],
            "live": broadcast_status(s["schedule"], s["active"]),
            "frequency": s["frequency"],
            "schedule": s["schedule_display"],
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
        name_en=request.form.get("name_en", "").strip(),
        type=request.form.get("type", "Onbekend"),
        country=request.form.get("country", "").strip(),
        country_en=request.form.get("country_en", "").strip(),
        frequency=request.form.get("frequency", "").strip(),
        frequency_en=request.form.get("frequency_en", "").strip(),
        schedule=request.form.get("schedule", "").strip(),
        schedule_en=request.form.get("schedule_en", "").strip(),
        active=1 if request.form.get("active") == "on" else 0,
        description=request.form.get("description", "").strip(),
        description_en=request.form.get("description_en", "").strip(),
        source=request.form.get("source", "").strip(),
        latitude=_parse_coord(request.form.get("latitude")),
        longitude=_parse_coord(request.form.get("longitude")),
    )
    if station_id is None:
        db.execute(
            """
            INSERT INTO stations (
                name, name_en, type, country, country_en, frequency, frequency_en,
                schedule, schedule_en, active, description, description_en, source,
                latitude, longitude
            )
            VALUES (
                :name, :name_en, :type, :country, :country_en, :frequency, :frequency_en,
                :schedule, :schedule_en, :active, :description, :description_en, :source,
                :latitude, :longitude
            )
            """,
            data,
        )
    else:
        data["id"] = station_id
        db.execute(
            """
            UPDATE stations SET name=:name, name_en=:name_en, type=:type, country=:country,
                country_en=:country_en, frequency=:frequency, frequency_en=:frequency_en,
                schedule=:schedule, schedule_en=:schedule_en, active=:active,
                description=:description, description_en=:description_en, source=:source,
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
