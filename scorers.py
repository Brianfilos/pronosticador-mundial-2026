"""
Modelo de goleadores (Bota de Oro).

No existe data fiable de planteles 2026 por adelantado, así que usamos un
reparto: cada gol que marca una selección se asigna a uno de sus referentes
ofensivos según un "share" (proporción histórica de goles del equipo). El
resto de goles va a "Otros".

Durante la simulación Monte Carlo, cada gol de un equipo se reparte con estas
probabilidades; al acumular sobre miles de torneos sale el goleador esperado y
la probabilidad de cada jugador de ganar la Bota de Oro.

  SHARES[equipo] = [(jugador, proporción_de_goles), ...]   (la suma debe ser < 1)

Son estimaciones EDITABLES: ajusta nombres y porcentajes a tu gusto.
"""

from __future__ import annotations

SHARES: dict[str, list[tuple[str, float]]] = {
    "Francia":        [("Mbappé", 0.42), ("Kolo Muani", 0.13), ("Olise", 0.12), ("Dembélé", 0.10)],
    "Inglaterra":     [("H. Kane", 0.38), ("Bellingham", 0.14), ("Saka", 0.12), ("Foden", 0.10)],
    "España":         [("Lamine Yamal", 0.18), ("Oyarzabal", 0.16), ("Ferran Torres", 0.14), ("Nico Williams", 0.11), ("Olmo", 0.10)],
    "Argentina":      [("L. Martínez", 0.26), ("J. Álvarez", 0.22), ("Messi", 0.15), ("Thuram N.", 0.08)],
    "Brasil":         [("Vinícius Jr", 0.22), ("Raphinha", 0.17), ("Rodrygo", 0.15), ("Estêvão", 0.10)],
    "Portugal":       [("C. Ronaldo", 0.25), ("G. Ramos", 0.18), ("R. Leão", 0.14), ("B. Fernandes", 0.12)],
    "Noruega":        [("Haaland", 0.50), ("Sørloth", 0.16), ("Ødegaard", 0.09), ("Nusa", 0.07)],
    "Países Bajos":   [("Gakpo", 0.21), ("Depay", 0.19), ("Reijnders", 0.11), ("Simons", 0.10)],
    "Alemania":       [("Havertz", 0.18), ("Füllkrug", 0.16), ("Musiala", 0.14), ("Wirtz", 0.12), ("Kleindienst", 0.09)],
    "Bélgica":        [("Lukaku", 0.30), ("Openda", 0.13), ("De Bruyne", 0.12), ("Doku", 0.11)],
    "Uruguay":        [("Darwin Núñez", 0.30), ("Valverde", 0.13), ("Pellistri", 0.09), ("De Arrascaeta", 0.09)],
    "Colombia":       [("Luis Díaz", 0.26), ("James", 0.16), ("J. Córdoba", 0.14), ("Durán", 0.12)],
    "Suecia":         [("Gyökeres", 0.34), ("Isak", 0.30), ("Elanga", 0.10)],
    "Egipto":         [("Salah", 0.40), ("Marmoush", 0.18), ("Trezeguet", 0.10)],
    "Marruecos":      [("En-Nesyri", 0.24), ("Hakimi", 0.14), ("Brahim Díaz", 0.13), ("Ziyech", 0.11)],
    "Senegal":        [("N. Jackson", 0.23), ("S. Mané", 0.21), ("I. Ndiaye", 0.13), ("Sarr", 0.10)],
    "Japón":          [("Ueda", 0.18), ("Mitoma", 0.16), ("Kubo", 0.14), ("Minamino", 0.10)],
    "México":         [("R. Jiménez", 0.22), ("S. Giménez", 0.22), ("H. Lozano", 0.12), ("Pineda", 0.08)],
    "Estados Unidos": [("Pulisic", 0.26), ("Balogun", 0.18), ("Weah", 0.10), ("Reyna", 0.10)],
    "Suiza":          [("Embolo", 0.24), ("Amdouni", 0.14), ("Vargas", 0.12), ("Ndoye", 0.10)],
    "Austria":        [("Arnautović", 0.18), ("Baumgartner", 0.16), ("Gregoritsch", 0.13), ("Sabitzer", 0.12)],
    "Turquía":        [("Yıldız", 0.16), ("Aktürkoğlu", 0.15), ("Arda Güler", 0.14), ("Ünder", 0.10)],
    "Ecuador":        [("E. Valencia", 0.28), ("K. Páez", 0.12), ("Caicedo", 0.10), ("Plata", 0.10)],
    "Croacia":        [("Kramarić", 0.20), ("Budimir", 0.16), ("Baturina", 0.11), ("Perišić", 0.10)],
    "Corea del Sur":  [("Son Heung-min", 0.30), ("Hwang Hee-chan", 0.14), ("Oh Hyeon-gyu", 0.11)],
    "Australia":      [("Duke", 0.18), ("Irvine", 0.13), ("Boyle", 0.12), ("Goodwin", 0.10)],
    "Irán":           [("Taremi", 0.30), ("Azmoun", 0.20), ("Gholizadeh", 0.10)],
    "Paraguay":       [("A. Sanabria", 0.22), ("J. Enciso", 0.15), ("Almirón", 0.12), ("Bareiro", 0.11)],
}


def players_for(team: str):
    """Lista de (jugador, share) del equipo; vacío si no hay plantilla cargada."""
    return SHARES.get(team, [])


def all_named_players() -> list[tuple[str, str]]:
    """Todos los (jugador, equipo) con plantilla cargada."""
    return [(p, team) for team, plist in SHARES.items() for p, _ in plist]
