"""
Modelo de probabilidad por partido (Poisson).

Idea: la diferencia de Elo entre dos selecciones se traduce en una "supremacía"
de goles esperados. Con los goles esperados de cada equipo (lambda) se construye
una matriz de marcadores asumiendo dos Poisson independientes, y de ahí salen:

  - probabilidad de victoria / empate / derrota (1-X-2)
  - los marcadores más probables

Las constantes son editables y están calibradas con valores típicos de Mundial.
"""

from __future__ import annotations

import math

# --- Parámetros del modelo (editables) -------------------------------------
BASE_TOTAL = 2.65    # goles totales promedio esperados en un partido parejo
ELO_PER_GOAL = 220   # cuántos puntos Elo equivalen a 1 gol de ventaja
HOME_ADV = 60        # bonus de Elo para el anfitrión cuando juega en casa
MIN_LAMBDA = 0.18    # piso de goles esperados (ningún equipo baja de aquí)
MAX_GOALS = 10       # tamaño de la matriz de marcadores (0..10)

# Corrección Dixon-Coles: el Poisson independiente subestima los marcadores
# bajos (0-0, 1-0, 0-1, 1-1) y, con ellos, la tasa de empates. El parámetro rho
# (negativo) reajusta esas cuatro celdas hacia frecuencias realistas de fútbol.
# Valor típico calibrado con datos de selecciones: ~ -0.06 .. -0.10.
DC_RHO = -0.08


def expected_goals(elo_a: float, elo_b: float,
                   home_a: bool = False, home_b: bool = False) -> tuple[float, float]:
    """Goles esperados (lambda) de cada equipo según su Elo."""
    ea = elo_a + (HOME_ADV if home_a else 0)
    eb = elo_b + (HOME_ADV if home_b else 0)
    supremacy = (ea - eb) / ELO_PER_GOAL          # ventaja de goles del equipo A
    lam_a = max(MIN_LAMBDA, (BASE_TOTAL + supremacy) / 2)
    lam_b = max(MIN_LAMBDA, (BASE_TOTAL - supremacy) / 2)
    return lam_a, lam_b


def _poisson_pmf(k: int, lam: float) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def _dc_tau(i: int, j: int, lam_a: float, lam_b: float, rho: float) -> float:
    """Factor de corrección Dixon-Coles para las celdas de marcador bajo."""
    if i == 0 and j == 0:
        return 1.0 - lam_a * lam_b * rho
    if i == 0 and j == 1:
        return 1.0 + lam_a * rho
    if i == 1 and j == 0:
        return 1.0 + lam_b * rho
    if i == 1 and j == 1:
        return 1.0 - rho
    return 1.0


def score_matrix(lam_a: float, lam_b: float, max_goals: int = MAX_GOALS,
                 rho: float = DC_RHO):
    """Matriz P[i][j] = probabilidad de que A marque i y B marque j.

    Aplica la corrección Dixon-Coles a los marcadores bajos y renormaliza para
    que la matriz siga sumando 1.
    """
    pa = [_poisson_pmf(i, lam_a) for i in range(max_goals + 1)]
    pb = [_poisson_pmf(j, lam_b) for j in range(max_goals + 1)]
    matrix = [[pa[i] * pb[j] * _dc_tau(i, j, lam_a, lam_b, rho)
               for j in range(max_goals + 1)] for i in range(max_goals + 1)]
    total = sum(p for row in matrix for p in row) or 1.0
    return [[p / total for p in row] for row in matrix]


def outcome_probs(matrix) -> tuple[float, float, float]:
    """Devuelve (prob A gana, prob empate, prob B gana)."""
    win_a = draw = win_b = 0.0
    for i, row in enumerate(matrix):
        for j, p in enumerate(row):
            if i > j:
                win_a += p
            elif i == j:
                draw += p
            else:
                win_b += p
    return win_a, draw, win_b


def top_scorelines(matrix, n: int = 5) -> list[tuple[int, int, float]]:
    """Los n marcadores más probables como [(goles_a, goles_b, prob), ...]."""
    cells = [(i, j, p) for i, row in enumerate(matrix) for j, p in enumerate(row)]
    cells.sort(key=lambda c: c[2], reverse=True)
    return cells[:n]


def predict_match(elo_a: float, elo_b: float,
                  home_a: bool = False, home_b: bool = False) -> dict:
    """Predicción completa de un partido lista para mostrar."""
    lam_a, lam_b = expected_goals(elo_a, elo_b, home_a, home_b)
    matrix = score_matrix(lam_a, lam_b)
    win_a, draw, win_b = outcome_probs(matrix)
    return {
        "lambda_a": lam_a,
        "lambda_b": lam_b,
        "win_a": win_a,
        "draw": draw,
        "win_b": win_b,
        "scorelines": top_scorelines(matrix),
    }
