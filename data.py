"""
Datos del Mundial 2026 (USA / Canadá / México).

- Los 48 equipos clasificados, repartidos en 12 grupos (sorteo del 5-dic-2025).
- Códigos de eloratings.net para traer la fuerza de cada selección EN VIVO.
- Si la red falla, se usa un snapshot de respaldo (FALLBACK_ELO) para que la
  herramienta nunca se quede sin datos.

Fuente de ratings en vivo: https://www.eloratings.net/2026.tsv
"""

from __future__ import annotations

import urllib.request

# ---------------------------------------------------------------------------
# Equipos: nombre -> (código eloratings, código ISO-2 para la bandera, grupo)
# ---------------------------------------------------------------------------
TEAMS: dict[str, dict] = {
    # Grupo A
    "México":              {"elo": "MX", "iso": "mx",     "group": "A"},
    "Sudáfrica":           {"elo": "ZA", "iso": "za",     "group": "A"},
    "Corea del Sur":       {"elo": "KR", "iso": "kr",     "group": "A"},
    "República Checa":     {"elo": "CZ", "iso": "cz",     "group": "A"},
    # Grupo B
    "Canadá":              {"elo": "CA", "iso": "ca",     "group": "B"},
    "Bosnia y Herzegovina":{"elo": "BA", "iso": "ba",     "group": "B"},
    "Catar":               {"elo": "QA", "iso": "qa",     "group": "B"},
    "Suiza":               {"elo": "CH", "iso": "ch",     "group": "B"},
    # Grupo C
    "Brasil":              {"elo": "BR", "iso": "br",     "group": "C"},
    "Marruecos":           {"elo": "MA", "iso": "ma",     "group": "C"},
    "Haití":               {"elo": "HT", "iso": "ht",     "group": "C"},
    "Escocia":             {"elo": "SQ", "iso": "gb-sct", "group": "C"},
    # Grupo D
    "Estados Unidos":      {"elo": "US", "iso": "us",     "group": "D"},
    "Paraguay":            {"elo": "PY", "iso": "py",     "group": "D"},
    "Australia":           {"elo": "AU", "iso": "au",     "group": "D"},
    "Turquía":             {"elo": "TR", "iso": "tr",     "group": "D"},
    # Grupo E
    "Alemania":            {"elo": "DE", "iso": "de",     "group": "E"},
    "Curazao":             {"elo": "CW", "iso": "cw",     "group": "E"},
    "Costa de Marfil":     {"elo": "CI", "iso": "ci",     "group": "E"},
    "Ecuador":             {"elo": "EC", "iso": "ec",     "group": "E"},
    # Grupo F
    "Países Bajos":        {"elo": "NL", "iso": "nl",     "group": "F"},
    "Japón":               {"elo": "JP", "iso": "jp",     "group": "F"},
    "Suecia":              {"elo": "SE", "iso": "se",     "group": "F"},
    "Túnez":               {"elo": "TN", "iso": "tn",     "group": "F"},
    # Grupo G
    "Bélgica":             {"elo": "BE", "iso": "be",     "group": "G"},
    "Egipto":              {"elo": "EG", "iso": "eg",     "group": "G"},
    "Irán":                {"elo": "IR", "iso": "ir",     "group": "G"},
    "Nueva Zelanda":       {"elo": "NZ", "iso": "nz",     "group": "G"},
    # Grupo H
    "España":              {"elo": "ES", "iso": "es",     "group": "H"},
    "Cabo Verde":          {"elo": "CV", "iso": "cv",     "group": "H"},
    "Arabia Saudita":      {"elo": "SA", "iso": "sa",     "group": "H"},
    "Uruguay":             {"elo": "UY", "iso": "uy",     "group": "H"},
    # Grupo I
    "Francia":             {"elo": "FR", "iso": "fr",     "group": "I"},
    "Senegal":             {"elo": "SN", "iso": "sn",     "group": "I"},
    "Irak":                {"elo": "IQ", "iso": "iq",     "group": "I"},
    "Noruega":             {"elo": "NO", "iso": "no",     "group": "I"},
    # Grupo J
    "Argentina":           {"elo": "AR", "iso": "ar",     "group": "J"},
    "Argelia":             {"elo": "DZ", "iso": "dz",     "group": "J"},
    "Austria":             {"elo": "AT", "iso": "at",     "group": "J"},
    "Jordania":            {"elo": "JO", "iso": "jo",     "group": "J"},
    # Grupo K
    "Portugal":            {"elo": "PT", "iso": "pt",     "group": "K"},
    "RD del Congo":        {"elo": "CD", "iso": "cd",     "group": "K"},
    "Uzbekistán":          {"elo": "UZ", "iso": "uz",     "group": "K"},
    "Colombia":            {"elo": "CO", "iso": "co",     "group": "K"},
    # Grupo L
    "Inglaterra":          {"elo": "EN", "iso": "gb-eng", "group": "L"},
    "Croacia":             {"elo": "HR", "iso": "hr",     "group": "L"},
    "Ghana":               {"elo": "GH", "iso": "gh",     "group": "L"},
    "Panamá":              {"elo": "PA", "iso": "pa",     "group": "L"},
}

# Países anfitriones: juegan "en casa" => pequeña ventaja de localía.
HOSTS = {"México", "Estados Unidos", "Canadá"}

# ---------------------------------------------------------------------------
# Ronda de 32 REAL (16 cruces que salen de la fase de grupos).
# Déjala vacía para que la app use el cuadro más probable de la simulación.
# Pon los 16 cruces ORDENADOS de arriba a abajo del cuadro: primero la MITAD
# IZQUIERDA (8) y luego la DERECHA (8). Se emparejan adyacentes (1-2, 3-4, …)
# para reproducir el árbol tal cual se dibuja. Nombres EXACTOS de TEAMS.
#     REAL_R32 = [
#         ("Alemania", "Paraguay"),   # arriba-izquierda
#         ("Francia", "Suecia"),
#         ...                          # 16 en total (8 izquierda + 8 derecha)
#     ]
REAL_R32: list[tuple[str, str]] = [
    # --- Mitad izquierda (arriba -> abajo) ---
    ("Alemania", "Paraguay"),
    ("Francia", "Suecia"),
    ("Sudáfrica", "Canadá"),
    ("Países Bajos", "Marruecos"),
    ("Portugal", "Croacia"),
    ("España", "Austria"),
    ("Estados Unidos", "Bosnia y Herzegovina"),
    ("Bélgica", "Senegal"),
    # --- Mitad derecha (arriba -> abajo) ---
    ("Brasil", "Japón"),
    ("Costa de Marfil", "Noruega"),
    ("México", "Ecuador"),
    ("Inglaterra", "RD del Congo"),
    ("Argentina", "Cabo Verde"),
    ("Australia", "Egipto"),
    ("Suiza", "Argelia"),
    ("Colombia", "Ghana"),
]

# Resultados YA jugados de la eliminatoria: fija el ganador real de un cruce
# (gane quien gane en el modelo). Clave = par de equipos, valor = ganador.
REAL_RESULTS: dict[frozenset, str] = {
    frozenset(("Sudáfrica", "Canadá")): "Canadá",  # 1-0
}

# Grupos: letra -> lista de equipos
GROUPS: dict[str, list[str]] = {}
for _name, _info in TEAMS.items():
    GROUPS.setdefault(_info["group"], []).append(_name)

# ---------------------------------------------------------------------------
# Snapshot de respaldo de ratings Elo (eloratings.net, jun-2026).
# Solo se usa si el fetch en vivo falla.
# ---------------------------------------------------------------------------
FALLBACK_ELO: dict[str, int] = {
    "España": 2165, "Argentina": 2113, "Francia": 2081, "Inglaterra": 2020,
    "Brasil": 1988, "Portugal": 1984, "Colombia": 1977, "Países Bajos": 1944,
    "Ecuador": 1935, "Alemania": 1925, "Noruega": 1917, "Croacia": 1908,
    "Turquía": 1906, "Japón": 1906, "Suiza": 1894, "Uruguay": 1892,
    "Bélgica": 1888, "México": 1867, "Senegal": 1867, "Paraguay": 1832,
    "Austria": 1830, "Marruecos": 1824, "Canadá": 1793, "Australia": 1774,
    "Escocia": 1770, "Irán": 1764, "Argelia": 1760, "Corea del Sur": 1758,
    "Panamá": 1734, "República Checa": 1733, "Estados Unidos": 1733,
    "Uzbekistán": 1718, "Suecia": 1714, "Egipto": 1699, "Jordania": 1685,
    "Costa de Marfil": 1676, "RD del Congo": 1661, "Túnez": 1633, "Irak": 1608,
    "Bosnia y Herzegovina": 1591, "Cabo Verde": 1576, "Arabia Saudita": 1566,
    "Nueva Zelanda": 1563, "Haití": 1554, "Sudáfrica": 1518, "Ghana": 1510,
    "Curazao": 1433, "Catar": 1423,
}

ELO_URL = "https://www.eloratings.net/2026.tsv"


def fetch_elo_raw(timeout: int = 15) -> tuple[dict[str, int], list[list[str]], str]:
    """Descarga el TSV de Elo. Devuelve (ratings, filas_crudas, fuente).

    'filas_crudas' son las filas del TSV ya partidas por tabulador (sirven para
    extraer la 'forma'/momentum en sources.py). 'fuente' es "en vivo" o "respaldo".
    """
    code_to_team = {info["elo"]: name for name, info in TEAMS.items()}
    try:
        req = urllib.request.Request(ELO_URL, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8")
        ratings: dict[str, int] = {}
        rows: list[list[str]] = []
        for line in raw.splitlines():
            cols = line.split("\t")
            if len(cols) < 4:
                continue
            rows.append(cols)
            code, rating = cols[2], cols[3]
            if code in code_to_team:
                try:
                    ratings[code_to_team[code]] = int(rating)
                except ValueError:
                    continue
        for name in TEAMS:  # completa faltantes con el respaldo
            ratings.setdefault(name, FALLBACK_ELO[name])
        if len(ratings) == len(TEAMS):
            return ratings, rows, "en vivo"
    except Exception:
        pass
    return dict(FALLBACK_ELO), [], "respaldo"


def fetch_elo(timeout: int = 15) -> tuple[dict[str, int], str]:
    """Trae los ratings Elo en vivo. Devuelve (ratings, fuente)."""
    ratings, _rows, source = fetch_elo_raw(timeout)
    return ratings, source


def flag(name: str) -> str:
    """Emoji de bandera a partir del código ISO-2 del equipo."""
    iso = TEAMS[name]["iso"]
    if iso == "gb-eng":
        return "🏴\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F"
    if iso == "gb-sct":
        return "🏴\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F"
    return "".join(chr(0x1F1E6 + ord(c) - ord("a")) for c in iso[:2])
