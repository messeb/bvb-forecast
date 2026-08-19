"""Canonical team names.

OpenLigaDB uses German names (and is inconsistent across feeds: two ids for
Atlético, three spellings for Shakhtar), football-data.co.uk uses short English
names. Every source name is mapped to one canonical name here. German clubs keep
their OpenLigaDB name; foreign clubs get a readable English name.
"""

from __future__ import annotations

# football-data.co.uk (D1/D2) -> canonical German club names
_GERMAN = {
    "Augsburg": "FC Augsburg",
    "Bayern Munich": "FC Bayern München",
    "Bochum": "VfL Bochum",
    "Darmstadt": "SV Darmstadt 98",
    "Dortmund": "Borussia Dortmund",
    "Ein Frankfurt": "Eintracht Frankfurt",
    "Elversberg": "SV 07 Elversberg",
    "FC Koln": "1. FC Köln",
    "Freiburg": "SC Freiburg",
    "Hamburg": "Hamburger SV",
    "Heidenheim": "1. FC Heidenheim 1846",
    "Hoffenheim": "TSG Hoffenheim",
    "Holstein Kiel": "Holstein Kiel",
    "Leverkusen": "Bayer 04 Leverkusen",
    "M'gladbach": "Borussia Mönchengladbach",
    "Mainz": "1. FSV Mainz 05",
    "Paderborn": "SC Paderborn 07",
    "RB Leipzig": "RB Leipzig",
    "Schalke 04": "FC Schalke 04",
    "St Pauli": "FC St. Pauli",
    "Stuttgart": "VfB Stuttgart",
    "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen",
    "Wolfsburg": "VfL Wolfsburg",
    "Bielefeld": "DSC Arminia Bielefeld",
    "Braunschweig": "Eintracht Braunschweig",
    "Cottbus": "Energie Cottbus",
    "Dresden": "Dynamo Dresden",
    "Fortuna Dusseldorf": "Fortuna Düsseldorf",
    "Greuther Furth": "SpVgg Greuther Fürth",
    "Hannover": "Hannover 96",
    "Hansa Rostock": "Hansa Rostock",
    "Hertha": "Hertha BSC",
    "Kaiserslautern": "1. FC Kaiserslautern",
    "Karlsruhe": "Karlsruher SC",
    "Magdeburg": "1. FC Magdeburg",
    "Nurnberg": "1. FC Nürnberg",
    "Osnabruck": "VfL Osnabrück",
    "Preußen Münster": "Preußen Münster",
    "Regensburg": "Jahn Regensburg",
    "Ulm": "SSV Ulm 1846",
    "Wehen": "SV Wehen Wiesbaden",
}

# Foreign clubs: every spelling seen in either source -> canonical English name
_FOREIGN = {
    # England
    "Arsenal": "Arsenal", "FC Arsenal": "Arsenal",
    "Aston Villa": "Aston Villa",
    "Chelsea": "Chelsea", "Chelsea FC": "Chelsea",
    "Liverpool": "Liverpool", "FC Liverpool": "Liverpool",
    "Man City": "Manchester City", "Manchester City": "Manchester City",
    "Man United": "Manchester United", "Manchester United FC": "Manchester United",
    "Newcastle": "Newcastle United", "Newcastle United FC": "Newcastle United",
    "Tottenham": "Tottenham Hotspur", "Tottenham Hotspur": "Tottenham Hotspur",
    # Spain
    "Ath Madrid": "Atlético Madrid", "Atletico Madrid": "Atlético Madrid",
    "Barcelona": "FC Barcelona", "FC Barcelona": "FC Barcelona",
    "Betis": "Real Betis", "Real Betis": "Real Betis",
    "Girona": "Girona", "FC Girona": "Girona",
    "Real Madrid": "Real Madrid",
    "Sociedad": "Real Sociedad", "Real Sociedad": "Real Sociedad",
    "Sevilla": "Sevilla", "Sevilla FC": "Sevilla",
    "Villarreal": "Villarreal", "Villarreal CF": "Villarreal", "FC Villareal": "Villarreal",
    "Ath Bilbao": "Athletic Bilbao",
    # Italy
    "Atalanta": "Atalanta", "Atalanta Bergamo": "Atalanta",
    "Bologna": "Bologna", "FC Bologna": "Bologna",
    "Como": "Como", "Como 1907": "Como",
    "Inter": "Inter", "Inter Mailand": "Inter",
    "Juventus": "Juventus", "Juventus Turin": "Juventus",
    "Lazio": "Lazio", "Lazio Rom": "Lazio",
    "Milan": "AC Milan", "AC Mailand": "AC Milan", "AC Milan": "AC Milan",
    "Napoli": "Napoli", "SSC Napoli": "Napoli", "SSC Napoli ": "Napoli", "SSC Neapel": "Napoli",
    "Roma": "AS Roma", "AS Rom": "AS Roma",
    # France
    "Brest": "Stade Brest", "Stade Brest": "Stade Brest",
    "Lens": "RC Lens", "RC Lens": "RC Lens",
    "Lille": "Lille", "Lille OSC": "Lille", "OSC Lille": "Lille",
    "Marseille": "Marseille", "Olympique Marseille": "Marseille",
    "Monaco": "AS Monaco", "AS Monaco": "AS Monaco",
    "Paris SG": "Paris Saint-Germain", "Paris Saint-Germain": "Paris Saint-Germain",
    "Paris St. Germain": "Paris Saint-Germain",
    # Netherlands
    "Ajax": "Ajax", "AFC Ajax": "Ajax", "Ajax Amsterdam": "Ajax",
    "AZ Alkmaar": "AZ Alkmaar",
    "Feyenoord": "Feyenoord", "Feyenoord Rotterdam": "Feyenoord",
    "PSV Eindhoven": "PSV Eindhoven",
    # Portugal
    "Benfica": "Benfica", "SL Benfica": "Benfica", "Benfica Lissabon": "Benfica",
    "Porto": "FC Porto", "FC Porto": "FC Porto",
    "Sp Braga": "Sporting Braga", "Sporting Braga": "Sporting Braga",
    "Sp Lisbon": "Sporting CP", "Sporting CP": "Sporting CP",
    # Belgium
    "Club Brugge": "Club Brugge", "FC Brügge": "Club Brugge",
    "Antwerp": "Royal Antwerp", "Royal Antwerpen FC": "Royal Antwerp",
    "St. Gilloise": "Union Saint-Gilloise", "Union Saint-Gilloise": "Union Saint-Gilloise",
    # Turkey
    "Fenerbahce": "Fenerbahçe", "Fenerbahçe SK": "Fenerbahçe",
    "Galatasaray": "Galatasaray", "Galatasaray Istanbul": "Galatasaray",
    # Greece
    "AEK": "AEK Athens", "AEK Athen": "AEK Athens",
    "Olympiakos": "Olympiacos", "Olympiakos Piräus": "Olympiacos",
    # Scotland
    "Celtic": "Celtic", "Celtic Glasgow": "Celtic",
    # Clubs without a domestic feed (UCL results only)
    "BSC Young Boys": "Young Boys",
    "Dinamo Zagreb": "Dinamo Zagreb",
    "FC Kopenhagen": "FC Copenhagen",
    "FC Red Bull Salzburg": "RB Salzburg",
    "FK Bodö/Glimt": "Bodø/Glimt",
    "FK Kairat": "Kairat Almaty",
    "LASK": "LASK",
    "Paphos FC": "Pafos",
    "Qarabag FK": "Qarabağ",
    "Roter Stern Belgrad": "Red Star Belgrade",
    "SK Puntigamer Sturm Graz": "Sturm Graz",
    "Sabah": "Sabah",
    "Schachtar Donezk": "Shakhtar Donetsk",
    "Schachtjor Donezk": "Shakhtar Donetsk",
    "Shakhtar Donetsk": "Shakhtar Donetsk",
    "Slavia Prag": "Slavia Prague",
    "Slovan Bratislava": "Slovan Bratislava",
    "Sparta Prag": "Sparta Prague",
    "Viking": "Viking",
}

# API-Football (injury feed) spellings that differ from both sources above. Anything
# else is resolved by sources.apifootball.match_team (exact, then close match).
_APIFOOTBALL = {
    "SV Elversberg": "SV 07 Elversberg",
    "Bayer Leverkusen": "Bayer 04 Leverkusen",
    "Bayern München": "FC Bayern München",
    "1899 Hoffenheim": "TSG Hoffenheim",
    "FSV Mainz 05": "1. FSV Mainz 05",
    "1.FC Köln": "1. FC Köln",
    "Borussia Monchengladbach": "Borussia Mönchengladbach",
    "Union Berlin": "1. FC Union Berlin",
    "Werder Bremen": "SV Werder Bremen",
    "FC Heidenheim": "1. FC Heidenheim 1846",
    "Athletic Club": "Athletic Bilbao",
    "Stade Brestois 29": "Stade Brest",
    "Estac Troyes": "Troyes",
    "GO Ahead Eagles": "Go Ahead Eagles",
    "Beşiktaş": "Besiktas",
    "Inter": "Inter",
    "Bodo/Glimt": "Bodø/Glimt",
    "Sabah FA": "Sabah",
}

ALIASES: dict[str, str] = {**_GERMAN, **_FOREIGN, **_APIFOOTBALL}

# Short labels for charts and tables.
SHORT_NAMES = {
    "Borussia Dortmund": "BVB",
    "FC Bayern München": "Bayern",
    "Bayer 04 Leverkusen": "Leverkusen",
    "Borussia Mönchengladbach": "Gladbach",
    "Eintracht Frankfurt": "Frankfurt",
    "1. FC Union Berlin": "Union Berlin",
    "1. FSV Mainz 05": "Mainz",
    "1. FC Köln": "Köln",
    "SV Werder Bremen": "Bremen",
    "TSG Hoffenheim": "Hoffenheim",
    "SC Paderborn 07": "Paderborn",
    "SV 07 Elversberg": "Elversberg",
    "FC Schalke 04": "Schalke",
    "Hamburger SV": "HSV",
    "VfB Stuttgart": "Stuttgart",
    "SC Freiburg": "Freiburg",
    "FC Augsburg": "Augsburg",
    "VfL Wolfsburg": "Wolfsburg",
    "FC St. Pauli": "St. Pauli",
    "1. FC Heidenheim 1846": "Heidenheim",
}


def canonical(name: str) -> str:
    """Return the canonical team name for any source spelling."""
    if name is None:
        return name
    cleaned = " ".join(str(name).split())
    return ALIASES.get(name, ALIASES.get(cleaned, cleaned))


def short(name: str) -> str:
    return SHORT_NAMES.get(name, name)
