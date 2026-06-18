"""
Clasificaciones reales de la fase de grupos del Mundial 2026.

Fuente: API pública de ESPN (sin key, no requiere registro).
Si la petición falla, devuelve tablas vacías → la simulación juega el
torneo completo desde cero (comportamiento anterior).
"""

from __future__ import annotations

import json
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
    "Congo DR": "RD del Congo", "Democratic Republic of Congo": "RD del Congo",
    "Uzbekistan": "Uzbekistán", "Colombia": "Colombia",
    "England": "Inglaterra", "Croatia": "Croacia",
    "Ghana": "Ghana", "Panama": "Panamá",
}
_MAP_LOWER = {k.lower(): v for k, v in _ESPN_MAP.items()}

_EMPTY = {"pts": 0, "gf": 0, "ga": 0, "gd": 0, "played": 0,
          "w": 0, "d": 0, "l": 0}

_ESPN_URL = ("https://site.api.espn.com/apis/site/v2/sports/soccer"
             "/fifa.world/standings")


def _resolve(raw: str) -> str | None:
    return _ESPN_MAP.get(raw) or _MAP_LOWER.get(raw.lower())


def fetch_wc_standings(timeout: int = 15) -> tuple[dict[str, dict], str]:
    """Tablas reales de la fase de grupos. Devuelve (standings, source).

    standings: {equipo: {pts, gf, ga, gd, played, w, d, l}}
    source:    "en vivo" | "vacío"
    """
    empty = {t: dict(_EMPTY) for t in ALL_TEAMS}
    try:
        req = urllib.request.Request(_ESPN_URL,
                                     headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=timeout).read()
        data = json.loads(raw)

        standings: dict[str, dict] = {t: dict(_EMPTY) for t in ALL_TEAMS}
        found = 0
        for group in data.get("standings", []):
            for entry in group.get("entries", []):
                team_raw = entry.get("team", {}).get("displayName", "")
                team = _resolve(team_raw)
                if not team or team not in standings:
                    continue
                st = {s["name"]: s.get("value", 0)
                      for s in entry.get("stats", [])}
                standings[team] = {
                    "pts":    int(st.get("points", 0)),
                    "gf":     int(st.get("pointsFor",
                                         st.get("gf", 0))),
                    "ga":     int(st.get("pointsAgainst",
                                         st.get("ga", 0))),
                    "gd":     int(st.get("pointDifferential",
                                         st.get("goalDifference", 0))),
                    "played": int(st.get("gamesPlayed", 0)),
                    "w":      int(st.get("wins", 0)),
                    "d":      int(st.get("ties", st.get("draws", 0))),
                    "l":      int(st.get("losses", 0)),
                }
                found += 1

        if found >= 24:
            return standings, "en vivo"
    except Exception:
        pass
    return empty, "vacío"


def standings_cache_key(standings: dict[str, dict]) -> tuple:
    """Clave hashable para st.cache_data."""
    return tuple(sorted(
        (t, v["pts"], v["gf"], v["ga"], v["played"])
        for t, v in standings.items()
    ))
