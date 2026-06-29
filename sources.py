"""
Fuerza COMPUESTA multi-fuente.

Combina varias señales independientes de la fuerza de cada selección en un único
"Elo efectivo" que alimenta el modelo Poisson y la simulación:

  - Elo          (eloratings.net, en vivo)            -> nivel general
  - Ranking FIFA (snapshot oficial, abr-2026)         -> otra medida de nivel
  - Valor de mercado del plantel (snapshot, €M)       -> calidad individual
  - Forma reciente (momentum de Elo del último año)   -> ajuste fino

Cada fuente se estandariza (z-score) sobre las 48 selecciones; los equipos sin
dato en una fuente quedan en la mediana (aporte neutro, no inventamos cifras).
El z-score compuesto se vuelve a mapear a la escala Elo para que las constantes
del modelo sigan teniendo sentido.

Los snapshots son EDITABLES y sirven de respaldo cuando una fuente no está viva.
"""

from __future__ import annotations

import json
import urllib.request

import numpy as np

from data import TEAMS, FALLBACK_ELO

ALL_TEAMS = list(TEAMS)

# Pesos por defecto de cada fuente (la app los deja ajustar).
# Elo domina por ser la fuente en vivo, completa (48/48) y mejor calibrada para
# predecir partidos; el valor de mercado aporta talento individual; FIFA es casi
# redundante con Elo; la forma es un ajuste fino ruidoso.
DEFAULT_WEIGHTS = {"elo": 0.65, "fifa": 0.05, "value": 0.20, "form": 0.10}

# ---------------------------------------------------------------------------
# Snapshot: Ranking FIFA (puntos). Los 18 primeros son puntos oficiales conocidos
# (1-abr-2026); el resto son estimaciones cercanas al ranking real, editables.
# Cobertura COMPLETA: los 48 equipos => ninguna selección queda "neutra".
# ---------------------------------------------------------------------------
FIFA_POINTS = {
    # Oficiales conocidos
    "Francia": 1877.32, "España": 1876.40, "Argentina": 1874.81,
    "Inglaterra": 1825.97, "Portugal": 1763.83, "Brasil": 1761.16,
    "Países Bajos": 1757.87, "Marruecos": 1755.87, "Bélgica": 1734.71,
    "Alemania": 1730.37, "Croacia": 1717.07, "Colombia": 1693.09,
    "Senegal": 1688.99, "México": 1681.03, "Estados Unidos": 1673.13,
    "Uruguay": 1673.07, "Japón": 1660.43, "Suiza": 1649.40,
    # Estimaciones (cercanas al ranking FIFA real, editables)
    "Irán": 1606.0, "Austria": 1580.0, "Corea del Sur": 1575.0,
    "Ecuador": 1571.0, "Turquía": 1552.0, "Noruega": 1542.0,
    "Canadá": 1541.0, "Australia": 1525.0, "Panamá": 1517.0,
    "Egipto": 1518.0, "Argelia": 1507.0, "Escocia": 1504.0,
    "RD del Congo": 1502.0, "Costa de Marfil": 1493.0, "Paraguay": 1492.0,
    "República Checa": 1491.0, "Túnez": 1487.0, "Suecia": 1480.0,
    "Nueva Zelanda": 1463.0, "Catar": 1456.0, "Arabia Saudita": 1450.0,
    "Sudáfrica": 1445.0, "Uzbekistán": 1437.0, "Ghana": 1434.0,
    "Bosnia y Herzegovina": 1417.0, "Irak": 1413.0, "Cabo Verde": 1391.0,
    "Jordania": 1389.0, "Curazao": 1374.0, "Haití": 1320.0,
}

# ---------------------------------------------------------------------------
# Snapshot: valor de mercado total del plantel (€M aprox., estilo Transfermarkt).
# Cobertura COMPLETA: los 48 equipos. Editable; el valor de plantel se mueve poco
# durante un torneo, así que un snapshot es suficiente.
# ---------------------------------------------------------------------------
MARKET_VALUE = {
    "Inglaterra": 1350, "España": 1180, "Francia": 1150, "Brasil": 950,
    "Portugal": 920, "Alemania": 900, "Países Bajos": 760, "Argentina": 640,
    "Bélgica": 520, "Uruguay": 470, "Noruega": 460, "Marruecos": 410,
    "Turquía": 410, "Senegal": 390, "Croacia": 360, "Colombia": 360,
    "Suecia": 360, "Estados Unidos": 360, "Austria": 350, "Japón": 330,
    "Suiza": 310, "Ecuador": 300, "Escocia": 250, "Argelia": 240,
    "México": 230, "Costa de Marfil": 230, "Corea del Sur": 210,
    "República Checa": 200, "RD del Congo": 200, "Ghana": 190,
    "Egipto": 180, "Canadá": 180, "Bosnia y Herzegovina": 170,
    "Paraguay": 100, "Australia": 90, "Túnez": 90, "Irán": 75,
    "Arabia Saudita": 70, "Sudáfrica": 65, "Cabo Verde": 55,
    "Haití": 45, "Uzbekistán": 45, "Nueva Zelanda": 40, "Catar": 35,
    "Panamá": 35, "Curazao": 35, "Irak": 30, "Jordania": 25,
}


# ---------------------------------------------------------------------------
# Ranking FIFA EN VIVO (JSON no oficial de inside.fifa.com).
# FIFA no publica una API oficial, pero su web lee el ranking de este endpoint.
# Es frágil (puede cambiar de formato o de 'dateId'); ante cualquier fallo se
# cae al snapshot FIFA_POINTS completo. 'genderId=1' = masculino.
# ---------------------------------------------------------------------------
FIFA_RANKING_URLS = [
    "https://inside.fifa.com/api/ranking-overview?locale=en&dateId=ranking_20260619",
    "https://inside.fifa.com/api/ranking-overview?locale=en",
]

# Nombres FIFA (inglés) que el alias de cuotas no resuelve por sí solo.
_FIFA_EXTRA_ALIASES = {
    "ir iran": "Irán", "korea republic": "Corea del Sur",
    "korea dpr": None, "usa": "Estados Unidos", "china pr": None,
    "côte d'ivoire": "Costa de Marfil", "cote d'ivoire": "Costa de Marfil",
    "congo dr": "RD del Congo", "dr congo": "RD del Congo",
    "czechia": "República Checa", "türkiye": "Turquía", "turkiye": "Turquía",
    "cabo verde": "Cabo Verde", "curaçao": "Curazao",
    "bosnia and herzegovina": "Bosnia y Herzegovina",
}


def _resolve_fifa_name(name: str) -> str | None:
    """Nombre del ranking FIFA (inglés) -> clave interna en español."""
    from odds import match_team  # reutiliza el mapa de alias de las cuotas
    t = match_team(name)
    if t:
        return t
    return _FIFA_EXTRA_ALIASES.get(name.strip().lower())


def _find_ranking_items(obj) -> list[tuple[str, float]]:
    """Recorre el JSON y saca pares (nombre, puntos) de forma tolerante al formato."""
    found: list[tuple[str, float]] = []

    def walk(o):
        if isinstance(o, dict):
            ri = o.get("rankingItem") if isinstance(o.get("rankingItem"), dict) else o
            name = ri.get("name") or ri.get("teamName") or ri.get("countryName")
            pts = (ri.get("totalPoints") or ri.get("points")
                   or ri.get("rankingPoints") or o.get("totalPoints"))
            if isinstance(name, str):
                try:
                    found.append((name, float(pts)))
                except (TypeError, ValueError):
                    pass
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return found


def fetch_fifa_points(timeout: int = 15):
    """Trae el ranking FIFA en vivo. Devuelve (puntos_por_equipo, fuente).

    Intenta el JSON de inside.fifa.com y mapea los nombres a las claves internas.
    Si no logra al menos 30 de los 48 equipos (o falla la red), cae al snapshot.
    """
    for url in FIFA_RANKING_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            raw = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
            out: dict[str, float] = {}
            for name, pts in _find_ranking_items(raw):
                team = _resolve_fifa_name(name)
                if team and team in TEAMS and team not in out and pts > 0:
                    out[team] = pts
            if len(out) >= 30:
                # Completa los que falten con el snapshot (aporte no neutro).
                for t, v in FIFA_POINTS.items():
                    out.setdefault(t, v)
                return out, "en vivo"
        except Exception:
            continue
    return dict(FIFA_POINTS), "snapshot"


def _zscores(values: dict[str, float]) -> dict[str, float]:
    """z-score de cada equipo sobre las 48 selecciones.

    Los equipos sin dato se rellenan con la mediana de los presentes => z ~ 0
    (aporte neutro, no penaliza ni premia).
    """
    present = [values[t] for t in ALL_TEAMS if t in values]
    if not present:
        return {t: 0.0 for t in ALL_TEAMS}
    med = float(np.median(present))
    filled = np.array([values.get(t, med) for t in ALL_TEAMS], dtype=float)
    mean, std = filled.mean(), filled.std()
    if std == 0:
        return {t: 0.0 for t in ALL_TEAMS}
    return {t: (values.get(t, med) - mean) / std for t in ALL_TEAMS}


def form_from_rows(rows: list[list[str]]) -> dict[str, float]:
    """Extrae la 'forma' (momentum de Elo del último año) del TSV de eloratings.

    Autodetección robusta: busca entre las columnas numéricas una que se comporte
    como un cambio interanual (valores con ambos signos, magnitud moderada). Si no
    encuentra una columna fiable, devuelve {} (la forma queda neutra).
    """
    if not rows:
        return {}
    code_to_team = {info["elo"]: name for name, info in TEAMS.items()}
    n_cols = min(len(r) for r in rows)
    best_col, best_spread = None, 0.0
    for c in range(4, n_cols):  # col 0..3 = símbolo, rank, código, rating actual
        vals = []
        for r in rows:
            tok = r[c].replace("−", "-").replace("+", "").strip()
            try:
                vals.append(float(tok))
            except ValueError:
                vals.append(None)
        clean = [v for v in vals if v is not None]
        if len(clean) < len(rows) * 0.8:
            continue
        arr = np.array(clean)
        # Una columna de "cambio" tiene signo mixto y magnitud acotada.
        if (arr < 0).any() and (arr > 0).any() and np.abs(arr).max() <= 400:
            spread = arr.std()
            if spread > best_spread:
                best_spread, best_col = spread, c
    if best_col is None:
        return {}
    out = {}
    for r in rows:
        team = code_to_team.get(r[2])
        if not team:
            continue
        tok = r[best_col].replace("−", "-").replace("+", "").strip()
        try:
            out[team] = float(tok)
        except ValueError:
            continue
    return out


def build_strength(elos: dict[str, int],
                   rows: list[list[str]] | None = None,
                   weights: dict[str, float] | None = None,
                   fifa_points: dict[str, float] | None = None):
    """Combina todas las fuentes en un Elo efectivo por equipo.

    'fifa_points' permite inyectar el ranking FIFA en vivo; si es None se usa el
    snapshot FIFA_POINTS. Devuelve (effective_elo, diagnostico) donde 'diagnostico'
    indica qué fuentes aportaron datos y a cuántos equipos.
    """
    weights = weights or DEFAULT_WEIGHTS
    form = form_from_rows(rows or [])
    fifa = fifa_points or FIFA_POINTS

    raw_sources = {
        "elo": elos,
        "fifa": fifa,
        "value": MARKET_VALUE,
        "form": form,
    }
    z = {name: _zscores(vals) for name, vals in raw_sources.items()}

    elo_arr = np.array([elos.get(t, FALLBACK_ELO[t]) for t in ALL_TEAMS], dtype=float)
    elo_mean, elo_std = elo_arr.mean(), elo_arr.std()

    effective = {}
    for t in ALL_TEAMS:
        num = wsum = 0.0
        for s, w in weights.items():
            if w <= 0:
                continue
            zt = z[s].get(t)
            if zt is None:
                continue
            num += w * zt
            wsum += w
        comp_z = (num / wsum) if wsum else 0.0
        effective[t] = float(elo_mean + elo_std * comp_z)

    diag = {
        "elo": len([t for t in ALL_TEAMS if t in elos]),
        "fifa": len([t for t in ALL_TEAMS if t in fifa]),
        "value": len([t for t in ALL_TEAMS if t in MARKET_VALUE]),
        "form": len(form),
    }
    return effective, diag
