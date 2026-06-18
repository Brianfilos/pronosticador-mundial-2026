"""
Clasificaciones reales de la fase de grupos del Mundial 2026.

Reconstruye las tablas de cada grupo a partir de los resultados completos
obtenidos del marcador público de ESPN (sin key). Si falla, devuelve tablas
vacías → la simulación juega el torneo desde cero.
"""

from __future__ import annotations

import datetime
import json
import re
import urllib.request

from data import TEAMS

ALL_TEAMS = list(TEAMS)

_ESPN_MAP = {
    "Mexico": "México", "South Africa": "Sudáfrica",
    "Korea Republic": "Corea del Sur", "South Korea": "Corea del Sur",
    "Czech Republic": "República Checa", "Czechia": "República Checa",
    "Canada": "Canadá", "Bosnia-Herzegovina": "Bosnia y Herzegovina",
    "Bosnia and Herzegovina": "Bosnia y Herzegovina",
    "Qatar": "Catar", "Switzerland": "Suiza", "Brazil": "Brasil",
    "Morocco": "Marruecos", "Haiti": "Haití", "Scotland": "Escocia",
    "United States": "Estados Unidos", "USA": "Estados Unidos",
    "Paraguay": "Paraguay", "Australia": "Australia",
    "Turkey": "Turquía", "Türkiye": "Turquía", "Germany": "Alemania",
    "Curacao": "Curazao", "Curaçao": "Curazao",
    "Ivory Coast": "Costa de Marfil", "Cote d'Ivoire": "Costa de Marfil",
    "Côte d'Ivoire": "Costa de Marfil",
    "Ecuador": "Ecuador", "Netherlands": "Países Bajos",
    "Japan": "Japón", "Sweden": "Suecia", "Tunisia": "Túnez",
    "Belgium": "Bélgica", "Egypt": "Egipto", "Iran": "Irán",
    "New Zealand": "Nueva Zelanda", "Spain": "España",
    "Cape Verde": "Cabo Verde", "Saudi Arabia": "Arabia Saudita",
    "Uruguay": "Uruguay", "France": "Francia", "Senegal": "Senegal",
    "Iraq": "Irak", "Norway": "Noruega", "Argentina": "Argentina",
    "Algeria": "Argelia", "Austria": "Austria", "Jordan": "Jordania",
    "Portugal": "Portugal", "DR Congo": "RD del Congo",
    "Congo DR": "RD del Congo",
    "Democratic Republic of Congo": "RD del Congo",
    "Uzbekistan": "Uzbekistán", "Colombia": "Colombia",
    "England": "Inglaterra", "Croatia": "Croacia",
    "Ghana": "Ghana", "Panama": "Panamá",
}
_MAP_LOWER = {k.lower(): v for k, v in _ESPN_MAP.items()}

_EMPTY = {"pts": 0, "gf": 0, "ga": 0, "gd": 0, "played": 0,
          "w": 0, "d": 0, "l": 0}

_FINISHED = {"STATUS_FULL_TIME", "STATUS_FINAL", "STATUS_FT",
             "STATUS_FULL_PEN", "STATUS_END_PERIOD"}

_TOURNAMENT_START = "20260611"
_SCOREBOARD_URL = ("https://site.api.espn.com/apis/site/v2/sports/soccer"
                   "/fifa.world/scoreboard")


def _resolve(name: str) -> str | None:
    return _ESPN_MAP.get(name) or _MAP_LOWER.get(name.lower())


def fetch_wc_standings(timeout: int = 15) -> tuple[dict[str, dict], str]:
    """Clasificaciones reales reconstruidas desde resultados del marcador ESPN.

    Devuelve (standings, source).
    standings = {equipo: {pts, gf, ga, gd, played, w, d, l}}
    source    = "en vivo" | "vacío"
    """
    standings: dict[str, dict] = {t: dict(_EMPTY) for t in ALL_TEAMS}
    today = datetime.date.today().strftime("%Y%m%d")
    url = f"{_SCOREBOARD_URL}?dates={_TOURNAMENT_START}-{today}&limit=150"

    matches_found = 0
    try:
        headers = {
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                           "Chrome/125.0.0.0 Safari/537.36"),
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
            "Origin": "https://www.espn.com",
            "Referer": "https://www.espn.com/",
        }
        req = urllib.request.Request(url, headers=headers)
        raw = urllib.request.urlopen(req, timeout=timeout).read()
        data = json.loads(raw)

        for event in data.get("events", []):
            for comp in event.get("competitions", []):
                status = (comp.get("status", {})
                              .get("type", {})
                              .get("name", ""))
                if status not in _FINISHED:
                    continue

                competitors = comp.get("competitors", [])
                if len(competitors) < 2:
                    continue

                name_a = competitors[0].get("team", {}).get("displayName", "")
                name_b = competitors[1].get("team", {}).get("displayName", "")
                team_a = _resolve(name_a)
                team_b = _resolve(name_b)
                if not team_a or not team_b:
                    continue

                try:
                    ga = int(competitors[0].get("score", 0))
                    gb = int(competitors[1].get("score", 0))
                except (ValueError, TypeError):
                    continue

                for team, gf, ga_opp in ((team_a, ga, gb), (team_b, gb, ga)):
                    s = standings[team]
                    s["played"] += 1
                    s["gf"] += gf
                    s["ga"] += ga_opp
                    s["gd"] += gf - ga_opp

                if ga > gb:
                    standings[team_a]["pts"] += 3
                    standings[team_a]["w"] += 1
                    standings[team_b]["l"] += 1
                elif gb > ga:
                    standings[team_b]["pts"] += 3
                    standings[team_b]["w"] += 1
                    standings[team_a]["l"] += 1
                else:
                    standings[team_a]["pts"] += 1
                    standings[team_b]["pts"] += 1
                    standings[team_a]["d"] += 1
                    standings[team_b]["d"] += 1

                matches_found += 1

        if matches_found > 0:
            return standings, "en vivo"
        return standings, f"sin partidos ({len(data.get('events',[]))} eventos)"
    except Exception as e:
        return {t: dict(_EMPTY) for t in ALL_TEAMS}, f"error: {e}"


def standings_cache_key(standings: dict[str, dict]) -> tuple:
    """Clave hashable para st.cache_data."""
    return tuple(sorted(
        (t, v["pts"], v["gf"], v["ga"], v["played"])
        for t, v in standings.items()
    ))
