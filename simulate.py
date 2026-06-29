"""
Simulación Monte Carlo del Mundial 2026 completo.

Se juega el torneo miles de veces:
  1. Fase de grupos (12 grupos, todos contra todos).
  2. Clasifican 1º y 2º de cada grupo + los 8 mejores terceros.
  3. Llave eliminatoria oficial: 32avos -> 16avos -> 8vos -> 4tos -> semis -> final.

De cada simulación se registra hasta dónde llega cada equipo y cuántos goles
marca cada jugador, para estimar:
  - probabilidad de ser campeón (y de llegar a cada ronda),
  - goleador esperado y probabilidad de Bota de Oro.

Nota sobre los terceros: FIFA asigna los 8 mejores terceros a sus llaves con una
tabla fija de combinaciones. Aquí se hace una asignación válida que respeta los
grupos permitidos en cada llave (suficiente a efectos probabilísticos).
"""

from __future__ import annotations

import numpy as np

from data import GROUPS, HOSTS, TEAMS
from model import expected_goals
import scorers

GROUPS_FLAT = [t for teams in GROUPS.values() for t in teams]

# Pares de la fase de grupos (todos contra todos, 4 equipos).
_RR_PAIRS = [(0, 1), (2, 3), (0, 2), (1, 3), (0, 3), (1, 2)]

# Llaves de 32avos que reciben a un tercero: nº de partido -> grupos permitidos.
_THIRD_SLOTS = {
    74: set("ABCDF"), 77: set("CDFGH"), 79: set("CEFHI"), 80: set("EHIJK"),
    81: set("BEFIJ"), 82: set("AEHIJ"), 85: set("EFGIJ"), 87: set("DEIJL"),
}

# Estructura de la llave. Lados: ("W",grupo)=1º, ("R",grupo)=2º, ("3",slot)=3º.
_R32 = [
    (73, ("R", "A"), ("R", "B")),
    (74, ("W", "E"), ("3", 74)),
    (75, ("W", "F"), ("R", "C")),
    (76, ("W", "C"), ("R", "F")),
    (77, ("W", "I"), ("3", 77)),
    (78, ("R", "E"), ("R", "I")),
    (79, ("W", "A"), ("3", 79)),
    (80, ("W", "L"), ("3", 80)),
    (81, ("W", "D"), ("3", 81)),
    (82, ("W", "G"), ("3", 82)),
    (83, ("R", "K"), ("R", "L")),
    (84, ("W", "H"), ("R", "J")),
    (85, ("W", "B"), ("3", 85)),
    (86, ("W", "J"), ("R", "H")),
    (87, ("W", "K"), ("3", 87)),
    (88, ("R", "D"), ("R", "G")),
]
_R16 = [(89, 74, 77), (90, 73, 75), (91, 76, 78), (92, 79, 80),
        (93, 83, 84), (94, 81, 82), (95, 86, 88), (96, 85, 87)]
_QF = [(97, 89, 90), (98, 93, 94), (99, 91, 92), (100, 95, 96)]
_SF = [(101, 97, 98), (102, 99, 100)]
_FINAL = (104, 101, 102)


def _scorer_tables():
    """Por equipo: (jugadores, vector de probabilidades con 'Otros' al final)."""
    tables = {}
    for team in GROUPS_FLAT:
        plist = scorers.players_for(team)
        names = [p for p, _ in plist]
        probs = [s for _, s in plist]
        rest = max(0.0, 1.0 - sum(probs))
        tables[team] = (names, np.array(probs + [rest]))
    return tables


def _assign_thirds(third_groups):
    """Asigna terceros (por grupo) a llaves respetando los grupos permitidos.

    Devuelve dict nº de llave -> letra de grupo (backtracking, más restringido
    primero). Si no hubiera emparejamiento perfecto, asigna de forma directa.
    """
    slots = list(_THIRD_SLOTS)
    result: dict[int, str] = {}

    def backtrack(remaining):
        if not remaining:
            return True
        best_g, best_opts = None, None
        for g in remaining:
            opts = [s for s in slots if s not in result and g in _THIRD_SLOTS[s]]
            if best_opts is None or len(opts) < len(best_opts):
                best_g, best_opts = g, opts
        for s in best_opts:
            result[s] = best_g
            if backtrack([g for g in remaining if g != best_g]):
                return True
            del result[s]
        return False

    if backtrack(list(third_groups)):
        return result
    free = list(slots)
    return {free.pop(): g for g in third_groups}


class _Sim:
    """Estado y lógica de una corrida de N torneos."""

    def __init__(self, elos, n_sims, seed, actual_standings=None):
        self.elos = elos
        self.n = n_sims
        self.rng = np.random.default_rng(seed)
        self.tables = _scorer_tables()
        # actual_standings: {equipo: {pts, gd, gf, played}} — partidos ya jugados
        self._actual = actual_standings or {}
        self.rounds = {k: {t: 0 for t in GROUPS_FLAT}
                       for k in ("r32", "r16", "qf", "sf", "final", "champion")}
        self.group_pos = {t: [0, 0, 0] for t in GROUPS_FLAT}
        self.goal_total: dict[str, int] = {}
        self.golden_boot: dict[str, float] = {}

    # --- partido ------------------------------------------------------------
    def _home(self, a, b):
        ha, hb = a in HOSTS, b in HOSTS
        if ha and hb:
            return False, False
        return ha, hb

    def _credit(self, team, goals, tally):
        if goals <= 0:
            return
        names, probs = self.tables[team]
        if not names:
            return
        counts = self.rng.multinomial(goals, probs)
        for name, c in zip(names, counts[:-1]):
            if c:
                tally[name] = tally.get(name, 0) + int(c)

    def _goals(self, a, b, tally):
        ha, hb = self._home(a, b)
        lam_a, lam_b = expected_goals(self.elos[a], self.elos[b], ha, hb)
        ga = int(self.rng.poisson(lam_a))
        gb = int(self.rng.poisson(lam_b))
        self._credit(a, ga, tally)
        self._credit(b, gb, tally)
        return ga, gb

    def _knockout(self, a, b, tally):
        ga, gb = self._goals(a, b, tally)
        if ga > gb:
            return a
        if gb > ga:
            return b
        # Empate tras los 90' -> prórroga + penales. Esa fase es mucho más
        # azarosa que un partido: el favorito gana ~57% con 100 Elo de ventaja,
        # no ~64%. Por eso se amortigua la influencia del Elo (divisor 800).
        ea, eb = self.elos[a], self.elos[b]
        p = 1.0 / (1.0 + 10 ** (-(ea - eb) / 800.0))
        return a if self.rng.random() < p else b

    # --- un torneo ----------------------------------------------------------
    def _play(self):
        tally: dict[str, int] = {}
        winners, runners, thirds = {}, {}, []
        for letter, teams in GROUPS.items():
            # Inicializa la tabla con los puntos/GD/GF reales ya acumulados.
            # Si no hay datos reales, empieza en cero (comportamiento original).
            table = {}
            for t in teams:
                act = self._actual.get(t, {})
                table[t] = [act.get("pts", 0),
                            act.get("gd", 0),
                            act.get("gf", 0)]

            # Jornadas ya jugadas en este grupo (0 = nada, 1 = jornada 1, …, 3 = todo)
            played = max(
                (self._actual.get(t, {}).get("played", 0) for t in teams),
                default=0
            )

            # _RR_PAIRS: pares 0-1 = jornada 0, pares 2-3 = jornada 1, pares 4-5 = jornada 2
            for pair_idx, (i, j) in enumerate(_RR_PAIRS):
                matchday = pair_idx // 2
                if matchday < played:
                    continue  # partido ya jugado: usar datos reales, no simular
                a, b = teams[i], teams[j]
                ga, gb = self._goals(a, b, tally)
                table[a][1] += ga - gb; table[a][2] += ga
                table[b][1] += gb - ga; table[b][2] += gb
                if ga > gb:
                    table[a][0] += 3
                elif gb > ga:
                    table[b][0] += 3
                else:
                    table[a][0] += 1; table[b][0] += 1

            ranked = sorted(teams, key=lambda t: (table[t][0], table[t][1],
                                                  table[t][2], self.elos[t]),
                            reverse=True)
            winners[letter] = ranked[0]
            runners[letter] = ranked[1]
            self.group_pos[ranked[0]][0] += 1
            self.group_pos[ranked[1]][1] += 1
            third = ranked[2]
            thirds.append((third, table[third][0], table[third][1], table[third][2]))

        thirds.sort(key=lambda x: (x[1], x[2], x[3], self.elos[x[0]]), reverse=True)
        third_by_group = {TEAMS[t]["group"]: t for t, *_ in thirds[:8]}
        for t in third_by_group.values():
            self.group_pos[t][2] += 1
        slot_assign = _assign_thirds(list(third_by_group))
        slot_team = {slot: third_by_group[g] for slot, g in slot_assign.items()}

        wins = {}

        def resolve(side):
            kind, ref = side
            if kind == "W":
                return winners[ref]
            if kind == "R":
                return runners[ref]
            return slot_team[ref]  # "3"

        in_r32 = set()
        for no, sa, sb in _R32:
            a, b = resolve(sa), resolve(sb)
            in_r32.update((a, b))
            wins[no] = self._knockout(a, b, tally)
        for t in in_r32:
            self.rounds["r32"][t] += 1
        for no, m1, m2 in _R16:
            wins[no] = self._knockout(wins[m1], wins[m2], tally)
            self.rounds["r16"][wins[no]] += 1
        for no, m1, m2 in _QF:
            wins[no] = self._knockout(wins[m1], wins[m2], tally)
            self.rounds["qf"][wins[no]] += 1
        for no, m1, m2 in _SF:
            wins[no] = self._knockout(wins[m1], wins[m2], tally)
            self.rounds["sf"][wins[no]] += 1
        no, m1, m2 = _FINAL
        self.rounds["final"][wins[m1]] += 1
        self.rounds["final"][wins[m2]] += 1
        champ = self._knockout(wins[m1], wins[m2], tally)
        self.rounds["champion"][champ] += 1
        return tally

    def run(self):
        for _ in range(self.n):
            tally = self._play()
            if not tally:
                continue
            top_goals = max(tally.values())
            for p, g in tally.items():
                self.goal_total[p] = self.goal_total.get(p, 0) + g
            if top_goals > 0:
                leaders = [p for p, g in tally.items() if g == top_goals]
                for p in leaders:
                    self.golden_boot[p] = self.golden_boot.get(p, 0) + 1.0 / len(leaders)
        return self._results()

    def _results(self):
        n = self.n
        reach = {k: {t: c / n for t, c in self.rounds[k].items()}
                 for k in self.rounds}
        scorers_exp = {p: g / n for p, g in self.goal_total.items()}
        gb_prob = {p: c / n for p, c in self.golden_boot.items()}
        group_pos = {t: {"first": c[0] / n, "second": c[1] / n, "third": c[2] / n}
                     for t, c in self.group_pos.items()}
        return {"reach": reach, "scorers_exp": scorers_exp,
                "golden_boot": gb_prob, "group_pos": group_pos}


def run_simulation(elos: dict, n_sims: int = 2000, seed: int = 42,
                   actual_standings: dict | None = None) -> dict:
    """Corre la simulación y devuelve probabilidades de ronda y de goleadores."""
    return _Sim(elos, n_sims, seed, actual_standings).run()


# ===========================================================================
# Pronóstico explícito de los 104 partidos
# ===========================================================================
from model import predict_match  # noqa: E402  (al final para evitar ciclos)


def group_fixtures() -> list[dict]:
    """Los 72 partidos de la fase de grupos (orden round-robin por grupo).

    Devuelve [{'no', 'group', 'team_a', 'team_b'}, ...]. El nº es 1..72 en el
    orden grupo A→L y, dentro de cada grupo, según _RR_PAIRS.
    """
    fixtures = []
    no = 1
    for letter, teams in GROUPS.items():
        for i, j in _RR_PAIRS:
            fixtures.append({"no": no, "group": letter,
                             "team_a": teams[i], "team_b": teams[j]})
            no += 1
    return fixtures


def _predict(elos: dict, a: str, b: str) -> dict:
    """Pronóstico 1-X-2 de un partido con ventaja de localía si aplica."""
    ha, hb = a in HOSTS, b in HOSTS
    if ha and hb:
        ha = hb = False
    pred = predict_match(elos[a], elos[b], ha, hb)
    ga, gb, _ = pred["scorelines"][0]
    if pred["win_a"] >= pred["win_b"]:
        favorite, fav_p = a, pred["win_a"]
    else:
        favorite, fav_p = b, pred["win_b"]
    return {
        "team_a": a, "team_b": b,
        "win_a": pred["win_a"], "draw": pred["draw"], "win_b": pred["win_b"],
        "lambda_a": pred["lambda_a"], "lambda_b": pred["lambda_b"],
        "score": f"{ga}-{gb}",
        "favorite": favorite, "favorite_prob": fav_p,
    }


def _advance(elos: dict, a: str, b: str) -> str:
    """Quién pasa en eliminatoria: el de mayor prob. de ganar (incluye localía)."""
    p = _predict(elos, a, b)
    return p["favorite"]


def predict_group_stage(elos: dict) -> list[dict]:
    """Los 72 partidos de grupos con su pronóstico completo."""
    out = []
    for fx in group_fixtures():
        pred = _predict(elos, fx["team_a"], fx["team_b"])
        pred.update(no=fx["no"], group=fx["group"], stage="Fase de grupos")
        out.append(pred)
    return out


def _modal_qualifiers(group_pos: dict) -> tuple[dict, dict, dict]:
    """Del Monte Carlo saca el cuadro MÁS PROBABLE: 1º y 2º de cada grupo y los
    8 terceros más probables (con su grupo)."""
    winners, runners = {}, {}
    third_score: dict[str, tuple[float, str]] = {}
    for letter, teams in GROUPS.items():
        ranked_first = max(teams, key=lambda t: group_pos[t]["first"])
        ranked_second = max([t for t in teams if t != ranked_first],
                            key=lambda t: group_pos[t]["second"])
        winners[letter] = ranked_first
        runners[letter] = ranked_second
        third = max([t for t in teams if t not in (ranked_first, ranked_second)],
                    key=lambda t: group_pos[t]["third"])
        third_score[letter] = (group_pos[third]["third"], third)
    # Los 8 grupos cuyo tercero es más probable que clasifique.
    best8 = sorted(third_score.items(), key=lambda kv: kv[1][0], reverse=True)[:8]
    third_by_group = {letter: team for letter, (_, team) in best8}
    return winners, runners, third_by_group


_ROUND_LABEL = {"r32": "Ronda de 32", "r16": "Octavos", "qf": "Cuartos",
                "sf": "Semifinal", "third": "Tercer puesto", "final": "Final"}


# Orden canónico de los nº de partido de la ronda de 32 (73..88).
R32_MATCH_NOS = [no for no, _, _ in _R32]


def _r32_from_modal(group_pos: dict) -> dict[int, tuple[str, str]]:
    """Cruces de la ronda de 32 a partir del cuadro MÁS PROBABLE (simulación)."""
    winners, runners, third_by_group = _modal_qualifiers(group_pos)
    slot_assign = _assign_thirds(list(third_by_group))
    slot_team = {slot: third_by_group[g] for slot, g in slot_assign.items()}

    def resolve(side):
        kind, ref = side
        if kind == "W":
            return winners[ref]
        if kind == "R":
            return runners[ref]
        return slot_team[ref]

    return {no: (resolve(sa), resolve(sb)) for no, sa, sb in _R32}


def predict_knockout(elos: dict, group_pos: dict | None = None,
                     real_r32: dict[int, tuple[str, str]] | None = None) -> list[dict]:
    """Los 32 partidos de eliminatorias, ya pronosticados.

    - Si se pasa ``real_r32`` (los cruces REALES de la ronda de 32, mapeados por
      nº de partido 73..88), la llave parte de esos cruces reales.
    - Si no, rellena la ronda de 32 con el cuadro más probable de la simulación
      (necesita ``group_pos``).

    A partir de ahí avanza el favorito de cada cruce hasta la final.
    """
    if real_r32:
        r32_pairs = real_r32
    elif group_pos is not None:
        r32_pairs = _r32_from_modal(group_pos)
    else:
        raise ValueError("Hace falta group_pos (simulado) o real_r32 (real).")

    out, wins = [], {}
    for no in R32_MATCH_NOS:
        a, b = r32_pairs[no]
        pred = _predict(elos, a, b)
        pred.update(no=no, stage=_ROUND_LABEL["r32"])
        out.append(pred)
        wins[no] = pred["favorite"]
    for stage, bracket in (("r16", _R16), ("qf", _QF), ("sf", _SF)):
        for no, m1, m2 in bracket:
            a, b = wins[m1], wins[m2]
            pred = _predict(elos, a, b)
            pred.update(no=no, stage=_ROUND_LABEL[stage])
            out.append(pred)
            wins[no] = pred["favorite"]
    # Tercer puesto (partido 103): perdedores de las semifinales.
    (sf1, s1a, s1b), (sf2, s2a, s2b) = _SF
    loser1 = wins[s1a] if wins[sf1] != wins[s1a] else wins[s1b]
    loser2 = wins[s2a] if wins[sf2] != wins[s2a] else wins[s2b]
    pred = _predict(elos, loser1, loser2)
    pred.update(no=103, stage=_ROUND_LABEL["third"])
    out.append(pred)
    # Final (partido 104).
    no, m1, m2 = _FINAL
    pred = _predict(elos, wins[m1], wins[m2])
    pred.update(no=no, stage=_ROUND_LABEL["final"])
    out.append(pred)
    wins[no] = pred["favorite"]
    return out


def predict_real_bracket(elos: dict, pairs: list[tuple[str, str]],
                         results: dict[frozenset, str] | None = None) -> list[dict]:
    """Pronostica TODO el cuadro real a partir de los 16 cruces de la ronda de 32.

    'pairs' es la lista ORDENADA de 16 cruces (equipo_a, equipo_b) de arriba a
    abajo: primero la mitad izquierda del cuadro (8) y luego la derecha (8). Se
    emparejan adyacentes (1-2, 3-4, …) para reproducir el árbol tal cual se dibuja.

    'results' permite FIJAR ganadores ya conocidos: {frozenset({a, b}): ganador}.
    Para esos cruces se respeta el resultado real en vez del favorito del modelo.

    Devuelve la lista de partidos (R32→Final + 3º puesto) con su pronóstico.
    """
    if len(pairs) != 16:
        raise ValueError(f"Se necesitan 16 cruces, llegaron {len(pairs)}.")
    results = results or {}
    rounds = [("Ronda de 32", 73), ("Octavos", 89), ("Cuartos", 97),
              ("Semifinal", 101), ("Final", 104)]
    out: list[dict] = []
    current = list(pairs)
    sf_losers: list[str] = []
    for label, base in rounds:
        winners, preds_this = [], []
        for k, (a, b) in enumerate(current):
            pred = _predict(elos, a, b)
            forced = results.get(frozenset((a, b)))
            if forced in (a, b):
                pred["favorite"] = forced
                pred["real"] = True
            pred.update(no=base + k, stage=label)
            out.append(pred)
            preds_this.append(pred)
            winners.append(pred["favorite"])
        if label == "Semifinal":
            for pred in preds_this:
                sf_losers.append(pred["team_b"] if pred["favorite"] == pred["team_a"]
                                 else pred["team_a"])
        if len(current) > 1:
            current = [(winners[i], winners[i + 1]) for i in range(0, len(winners), 2)]
    if len(sf_losers) == 2:
        pred = _predict(elos, sf_losers[0], sf_losers[1])
        pred.update(no=103, stage="Tercer puesto")
        out.append(pred)
    return out


def parse_real_r32(text: str) -> dict[int, tuple[str, str]]:
    """Lee los 16 cruces REALES de la ronda de 32 pegados como texto.

    Acepta 16 líneas, una por partido, en el orden de los nº 73..88. Cada línea
    enfrenta dos equipos con '-', 'vs' o 'v':
        España - Uruguay
        73 Brasil vs Senegal      (el nº inicial es opcional y se ignora)

    Los nombres se resuelven en inglés o español (mismos alias que las cuotas).
    Devuelve {nº_partido: (equipo_a, equipo_b)}. Lanza ValueError si una línea no
    se entiende o un equipo no se reconoce.
    """
    from odds import match_team  # alias inglés/español -> nombre interno

    pairs: dict[int, tuple[str, str]] = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) != len(R32_MATCH_NOS):
        raise ValueError(
            f"Se esperaban {len(R32_MATCH_NOS)} líneas (una por cruce), "
            f"llegaron {len(lines)}.")
    for no, line in zip(R32_MATCH_NOS, lines):
        body = line
        parts0 = body.split(None, 1)  # quita un nº de partido inicial si lo hay
        if parts0 and parts0[0].rstrip(".:)").isdigit() and len(parts0) == 2:
            body = parts0[1]
        sep = None
        for cand in (" vs ", " v ", " - ", " – ", "-", "–", " vs.", " x "):
            if cand in body:
                sep = cand
                break
        if sep is None:
            raise ValueError(f"No entiendo el cruce: «{line}» (usa 'Equipo A - Equipo B').")
        left, right = body.split(sep, 1)
        ta, tb = match_team(left.strip()), match_team(right.strip())
        if not ta:
            raise ValueError(f"Equipo no reconocido: «{left.strip()}».")
        if not tb:
            raise ValueError(f"Equipo no reconocido: «{right.strip()}».")
        pairs[no] = (ta, tb)
    return pairs
