"""
Cuotas del mercado (casas de apuestas) para anclar la probabilidad de campeón.

El mercado es la fuente más precisa para "quién gana el Mundial": agrega lesiones,
forma, sorteo, etc. Aquí lo usamos para MEZCLAR con la probabilidad del modelo,
no para convertirlo a Elo (eso sería estadísticamente incorrecto).

Tres formas de obtener cuotas (en orden de preferencia):
  1. the-odds-api.com con tu API key (autodescubre el torneo, promedia casas).
  2. Pegadas a mano por el usuario.
  3. Snapshot de respaldo (cuotas de mercado de jun-2026).

Las cuotas se convierten a probabilidades implícitas, se les quita el margen de la
casa (de-vig por normalización) y se rellenan los equipos sin cuota con un mínimo.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from data import TEAMS

ALL_TEAMS = list(TEAMS)

# Nombres en inglés (API/usuario) -> nombre interno en español.
ALIASES = {
    "south korea": "Corea del Sur", "korea republic": "Corea del Sur",
    "south africa": "Sudáfrica", "czechia": "República Checa",
    "czech republic": "República Checa", "canada": "Canadá",
    "bosnia and herzegovina": "Bosnia y Herzegovina", "bosnia": "Bosnia y Herzegovina",
    "qatar": "Catar", "switzerland": "Suiza", "brazil": "Brasil",
    "morocco": "Marruecos", "haiti": "Haití", "scotland": "Escocia",
    "united states": "Estados Unidos", "usa": "Estados Unidos", "us": "Estados Unidos",
    "paraguay": "Paraguay", "australia": "Australia", "turkey": "Turquía",
    "türkiye": "Turquía", "germany": "Alemania", "curacao": "Curazao",
    "curaçao": "Curazao", "ivory coast": "Costa de Marfil",
    "cote d'ivoire": "Costa de Marfil", "côte d'ivoire": "Costa de Marfil",
    "ecuador": "Ecuador", "netherlands": "Países Bajos", "holland": "Países Bajos",
    "japan": "Japón", "sweden": "Suecia", "tunisia": "Túnez", "belgium": "Bélgica",
    "egypt": "Egipto", "iran": "Irán", "new zealand": "Nueva Zelanda",
    "spain": "España", "cape verde": "Cabo Verde", "cabo verde": "Cabo Verde",
    "saudi arabia": "Arabia Saudita", "uruguay": "Uruguay", "france": "Francia",
    "senegal": "Senegal", "iraq": "Irak", "norway": "Noruega",
    "argentina": "Argentina", "algeria": "Argelia", "austria": "Austria",
    "jordan": "Jordania", "portugal": "Portugal", "dr congo": "RD del Congo",
    "congo dr": "RD del Congo", "uzbekistan": "Uzbekistán", "colombia": "Colombia",
    "england": "Inglaterra", "croatia": "Croacia", "ghana": "Ghana",
    "panama": "Panamá", "mexico": "México",
}

# Snapshot de cuotas DECIMALES de campeón (mercado, jun-2026; fuente: covers.com).
CHAMPION_ODDS_SNAPSHOT = {
    "Francia": 5.85, "España": 5.99, "Inglaterra": 8.93, "Portugal": 10.64,
    "Argentina": 11.24, "Brasil": 11.76, "Alemania": 17.24, "Países Bajos": 24.39,
    "Noruega": 40.0, "Colombia": 52.63, "Bélgica": 52.63, "Estados Unidos": 66.67,
    "Japón": 71.43, "Marruecos": 71.43, "México": 76.92, "Uruguay": 83.23,
    "Suiza": 89.91,
}

_SPANISH_LOOKUP = {t.lower(): t for t in ALL_TEAMS}


def match_team(name: str) -> str | None:
    """Resuelve un nombre (inglés o español) a la clave interna."""
    key = name.strip().lower()
    if key in _SPANISH_LOOKUP:
        return _SPANISH_LOOKUP[key]
    return ALIASES.get(key)


def american_to_decimal(american: float) -> float:
    """Convierte cuota americana (+450 / -120) a decimal."""
    return american / 100 + 1 if american > 0 else 100 / abs(american) + 1


def parse_manual_odds(text: str) -> dict[str, float]:
    """Lee cuotas pegadas a mano. Acepta líneas tipo 'Spain 5.99' o 'Brasil +750'."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.replace(",", ".").rsplit(None, 1)
        if len(parts) != 2:
            continue
        name, num = parts
        team = match_team(name)
        if not team:
            continue
        try:
            val = float(num.replace("+", "").replace("−", "-"))
        except ValueError:
            continue
        dec = american_to_decimal(val) if abs(val) >= 100 else val
        if dec > 1:
            out[team] = dec
    return out


def fetch_champion_odds(api_key: str, timeout: int = 15):
    """Trae cuotas de campeón de the-odds-api. Devuelve (odds_decimales, fuente).

    Autodescubre el deporte del Mundial en /v4/sports y promedia las casas. Ante
    cualquier fallo (sin key, sin cuota, cuota agotada) cae al snapshot.
    """
    if not api_key:
        return dict(CHAMPION_ODDS_SNAPSHOT), "snapshot"
    base = "https://api.the-odds-api.com/v4"
    try:
        url = f"{base}/sports/?apiKey={urllib.parse.quote(api_key)}"
        sports = json.loads(urllib.request.urlopen(url, timeout=timeout).read())
        keys = [s["key"] for s in sports
                if s.get("group") == "Soccer" and "world_cup" in s["key"].lower()]
        # Prioriza claves de 'winner'/outright.
        keys.sort(key=lambda k: ("winner" not in k, k))
        for sport in keys:
            q = urllib.parse.urlencode({
                "apiKey": api_key, "regions": "us,uk,eu",
                "markets": "outrights", "oddsFormat": "decimal",
            })
            data = json.loads(urllib.request.urlopen(
                f"{base}/sports/{sport}/odds/?{q}", timeout=timeout).read())
            acc: dict[str, list[float]] = {}
            for event in data:
                for bk in event.get("bookmakers", []):
                    for mk in bk.get("markets", []):
                        for oc in mk.get("outcomes", []):
                            team = match_team(oc.get("name", ""))
                            price = oc.get("price")
                            if team and price and price > 1:
                                acc.setdefault(team, []).append(float(price))
            if acc:
                odds = {t: sum(v) / len(v) for t, v in acc.items()}
                return odds, "en vivo"
    except Exception:
        pass
    return dict(CHAMPION_ODDS_SNAPSHOT), "snapshot"


def _devig_3way(dec_home: float | None, dec_draw: float | None,
                dec_away: float | None):
    """Cuotas decimales 1-X-2 -> probabilidades sin margen (suman 1)."""
    raw = {"home": 1.0 / dec_home if dec_home and dec_home > 1 else None,
           "draw": 1.0 / dec_draw if dec_draw and dec_draw > 1 else None,
           "away": 1.0 / dec_away if dec_away and dec_away > 1 else None}
    present = {k: v for k, v in raw.items() if v is not None}
    if len(present) < 2:
        return None
    total = sum(present.values())
    return {k: present.get(k, 0.0) / total for k in ("home", "draw", "away")}


def fetch_match_odds(api_key: str, timeout: int = 15):
    """Trae los PRÓXIMOS partidos del Mundial con cuotas 1-X-2 (mercado h2h).

    Durante el torneo, the-odds-api expone cada partido como un evento con sus
    dos equipos y las cuotas de las casas; así obtenemos los cruces REALES (p. ej.
    la ronda de 32 una vez terminados los grupos) sin tener que cargarlos a mano.

    Devuelve (lista_de_partidos, fuente). Cada partido es un dict:
        {'home', 'away', 'commence_time',
         'p_home', 'p_draw', 'p_away'}   (probabilidades de mercado, sin margen)
    Equipos no reconocidos o sin cuota h2h se omiten. Sin key o ante fallo,
    devuelve ([], fuente) y la app cae al cuadro simulado.
    """
    if not api_key:
        return [], "sin key"
    base = "https://api.the-odds-api.com/v4"
    try:
        url = f"{base}/sports/?apiKey={urllib.parse.quote(api_key)}"
        sports = json.loads(urllib.request.urlopen(url, timeout=timeout).read())
        keys = [s["key"] for s in sports
                if s.get("group") == "Soccer" and "world_cup" in s["key"].lower()]
        # Para partidos queremos las claves de torneo (no las 'winner'/outright).
        keys.sort(key=lambda k: ("winner" in k, k))
        for sport in keys:
            q = urllib.parse.urlencode({
                "apiKey": api_key, "regions": "us,uk,eu",
                "markets": "h2h", "oddsFormat": "decimal",
            })
            data = json.loads(urllib.request.urlopen(
                f"{base}/sports/{sport}/odds/?{q}", timeout=timeout).read())
            matches = []
            for event in data:
                home = match_team(event.get("home_team", ""))
                away = match_team(event.get("away_team", ""))
                if not home or not away or home == away:
                    continue
                acc = {"home": [], "draw": [], "away": []}
                for bk in event.get("bookmakers", []):
                    for mk in bk.get("markets", []):
                        if mk.get("key") != "h2h":
                            continue
                        for oc in mk.get("outcomes", []):
                            name, price = oc.get("name", ""), oc.get("price")
                            if not price or price <= 1:
                                continue
                            if name == event.get("home_team"):
                                acc["home"].append(float(price))
                            elif name == event.get("away_team"):
                                acc["away"].append(float(price))
                            elif name.strip().lower() in ("draw", "tie", "empate"):
                                acc["draw"].append(float(price))
                avg = {k: (sum(v) / len(v) if v else None) for k, v in acc.items()}
                probs = _devig_3way(avg["home"], avg["draw"], avg["away"])
                if not probs:
                    continue
                matches.append({
                    "home": home, "away": away,
                    "commence_time": event.get("commence_time", ""),
                    "p_home": probs["home"], "p_draw": probs["draw"],
                    "p_away": probs["away"],
                })
            if matches:
                matches.sort(key=lambda m: m["commence_time"])
                return matches, "en vivo"
    except Exception:
        pass
    return [], "n/d"


def implied_probs(odds: dict[str, float]) -> dict[str, float]:
    """Cuotas decimales -> probabilidades implícitas (sin margen), suma 1.

    Equipos sin cuota reciben un mínimo (cuota larga ~400) para no quedar en 0.
    """
    raw = {}
    for t in ALL_TEAMS:
        dec = odds.get(t)
        raw[t] = (1.0 / dec) if dec and dec > 1 else (1.0 / 400.0)
    total = sum(raw.values())
    return {t: v / total for t, v in raw.items()}


def blend_champion(model_probs: dict[str, float],
                   market_probs: dict[str, float],
                   w_market: float) -> dict[str, float]:
    """Mezcla probabilidades de campeón del modelo y del mercado. Renormaliza."""
    w = max(0.0, min(1.0, w_market))
    blended = {t: (1 - w) * model_probs.get(t, 0.0) + w * market_probs.get(t, 0.0)
               for t in ALL_TEAMS}
    total = sum(blended.values()) or 1.0
    return {t: v / total for t, v in blended.items()}
