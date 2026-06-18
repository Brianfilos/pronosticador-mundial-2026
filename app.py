"""
Pronosticador Mundial 2026 — interfaz web (Streamlit).

Ejecuta con:
    streamlit run app.py

Tres pestañas:
  1. Partido   -> probabilidad 1-X-2 y marcadores más probables (modelo Poisson).
  2. Campeón   -> simulación Monte Carlo, anclada a las cuotas del mercado.
  3. Goleadores-> Bota de Oro estimada a partir de la misma simulación.

Fuerza COMPUESTA de varias fuentes (Elo en vivo + Ranking FIFA + valor de mercado
+ forma) y cuotas de apuestas para anclar la probabilidad de campeón.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import data
import odds as odds_mod
import results as results_mod
import scorers
import sources
from model import predict_match
from simulate import predict_group_stage, predict_knockout, run_simulation

st.set_page_config(page_title="Pronosticador Mundial 2026", page_icon="⚽", layout="wide")


# ---------------------------------------------------------------------------
# Carga de datos (cacheada)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner="Trayendo ratings en vivo…")
def load_elo_raw():
    return data.fetch_elo_raw()


@st.cache_data(ttl=3600, show_spinner="Consultando cuotas del mercado…")
def load_market(api_key: str):
    return odds_mod.fetch_champion_odds(api_key)


@st.cache_data(ttl=3600, show_spinner="Trayendo clasificaciones reales…")
def load_standings():
    return results_mod.fetch_wc_standings()


@st.cache_data(show_spinner="Simulando el torneo…")
def cached_simulation(elo_items: tuple, n_sims: int, seed: int,
                      standings_key: tuple):
    actual = {t: {"pts": pts, "gf": gf, "ga": ga, "played": played}
              for t, pts, gf, ga, played in standings_key}
    return run_simulation(dict(elo_items), n_sims=n_sims, seed=seed,
                          actual_standings=actual)


def team_label(name: str) -> str:
    return f"{data.flag(name)} {name}"


TEAM_NAMES = sorted(data.TEAMS)

elos, rows, elo_source = load_elo_raw()

# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------
st.sidebar.title("⚽ Mundial 2026")
st.sidebar.caption("USA · Canadá · México")

if elo_source == "en vivo":
    st.sidebar.success("Elo: **en vivo** (eloratings.net)")
else:
    st.sidebar.warning("Elo: **respaldo offline**")

# Pesos óptimos fijos — calibrados para máxima precisión.
weights = dict(sources.DEFAULT_WEIGHTS)
effective, diag = sources.build_strength(elos, rows, weights)
elo_items = tuple(sorted(effective.items()))

# Parámetros fijos de máxima precisión.
w_market = 0.50   # mezcla modelo + mercado al 50 %
n_sims   = 5000   # más simulaciones = menos ruido Monte Carlo
seed     = 42

# Cuotas del mercado (API key en secrets.toml, o snapshot de respaldo).
try:
    api_key = st.secrets.get("ODDS_API_KEY", "")
except Exception:
    api_key = ""

if api_key:
    st.sidebar.caption("🔑 Cuotas en vivo (key en secrets.toml)")

champ_odds, odds_source = load_market(api_key)
market_probs = odds_mod.implied_probs(champ_odds)

# Clasificaciones reales de la fase de grupos
actual_standings, standings_source = load_standings()
standings_key = results_mod.standings_cache_key(actual_standings)

games_played = max(v["played"] for v in actual_standings.values())
if standings_source == "en vivo" and games_played > 0:
    st.sidebar.success(f"Clasificaciones reales: **{games_played} jornadas** jugadas")
else:
    st.sidebar.caption("Clasificaciones: sin datos reales aún")

st.sidebar.divider()
if st.sidebar.button("🔄 Actualizar datos en vivo"):
    load_elo_raw.clear()
    load_market.clear()
    load_standings.clear()
    st.rerun()

# ---------------------------------------------------------------------------
# Cabecera
# ---------------------------------------------------------------------------
st.title("Pronosticador del Mundial 2026")
st.caption(
    "Probabilidades de resultados, candidatos al título y goleadores, con una "
    "fuerza compuesta de varias fuentes y anclaje a las cuotas del mercado."
)

with st.expander("📊 Estado de las fuentes de datos"):
    cc = st.columns(6)
    cc[0].metric("Elo", elo_source, f"{diag['elo']}/48 equipos")
    cc[1].metric("Ranking FIFA", "snapshot", f"{diag['fifa']}/48")
    cc[2].metric("Valor mercado", "snapshot", f"{diag['value']}/48")
    cc[3].metric("Forma", "en vivo" if diag["form"] else "n/d", f"{diag['form']}/48")
    cc[4].metric("Cuotas", odds_source, f"{len(champ_odds)} equipos")
    cc[5].metric("Clasificaciones", standings_source,
                 f"{games_played}/3 jornadas")
    st.caption(
        "Las fuentes sin dato para un equipo aportan de forma neutra (no inventan "
        "cifras). Ranking FIFA y valor de mercado usan snapshots editables en "
        "sources.py; las cuotas, odds.py."
    )

tab_match, tab_fixtures, tab_champ, tab_scorers = st.tabs(
    ["⚔️ Partido", "📅 104 Partidos", "🏆 Campeón", "🥅 Goleadores"]
)

# ===========================================================================
# TAB 1 — PARTIDO
# ===========================================================================
with tab_match:
    st.subheader("Probabilidad de un partido")
    c1, c2 = st.columns(2)
    with c1:
        team_a = st.selectbox("Equipo A", TEAM_NAMES,
                              index=TEAM_NAMES.index("España"), format_func=team_label)
    with c2:
        team_b = st.selectbox("Equipo B", TEAM_NAMES,
                              index=TEAM_NAMES.index("Argentina"), format_func=team_label)

    if team_a == team_b:
        st.info("Elige dos selecciones distintas.")
    else:
        ha, hb = team_a in data.HOSTS, team_b in data.HOSTS
        host_note = ""
        if ha and not hb:
            host_note = f" · {data.flag(team_a)} juega como anfitrión"
        elif hb and not ha:
            host_note = f" · {data.flag(team_b)} juega como anfitrión"

        pred = predict_match(effective[team_a], effective[team_b], ha, hb)
        st.caption(f"Fuerza compuesta: {team_a} {effective[team_a]:.0f} — "
                   f"{team_b} {effective[team_b]:.0f}{host_note}")

        m1, m2, m3 = st.columns(3)
        m1.metric(f"Gana {team_a}", f"{pred['win_a']*100:.1f}%")
        m2.metric("Empate", f"{pred['draw']*100:.1f}%")
        m3.metric(f"Gana {team_b}", f"{pred['win_b']*100:.1f}%")

        st.progress(pred["win_a"], text=f"{team_label(team_a)} — victoria")
        st.progress(pred["draw"], text="Empate")
        st.progress(pred["win_b"], text=f"{team_label(team_b)} — victoria")

        st.markdown("**Goles esperados:** "
                    f"{team_a} {pred['lambda_a']:.2f} — {pred['lambda_b']:.2f} {team_b}")

        st.markdown("**Marcadores más probables**")
        rws = [{"Marcador": f"{ga} - {gb}",
                "Resultado": (team_a if ga > gb else team_b if gb > ga else "Empate"),
                "Probabilidad": f"{p*100:.1f}%"}
               for ga, gb, p in pred["scorelines"]]
        st.table(pd.DataFrame(rws))

# ===========================================================================
# TAB 2 — LOS 104 PARTIDOS
# ===========================================================================
def _fav_label(p: dict) -> str:
    """Texto del favorito de un partido ('Empate' si es el más probable)."""
    if p["draw"] >= max(p["win_a"], p["win_b"]):
        return "🟰 Empate"
    return f"{team_label(p['favorite'])} ({p['favorite_prob']*100:.0f}%)"


def _match_table(preds: list[dict]) -> pd.DataFrame:
    rows = []
    for p in preds:
        rows.append({
            "#": p["no"],
            "Local": team_label(p["team_a"]),
            "Visitante": team_label(p["team_b"]),
            "1": f"{p['win_a']*100:.0f}%",
            "X": f"{p['draw']*100:.0f}%",
            "2": f"{p['win_b']*100:.0f}%",
            "Marcador": p["score"],
            "Pronóstico": _fav_label(p),
        })
    return pd.DataFrame(rows).set_index("#")


with tab_fixtures:
    st.subheader("Pronóstico de los 104 partidos")
    st.caption("Favorito y probabilidad 1-X-2 de cada partido. Las eliminatorias "
               "usan el cuadro más probable según la simulación.")

    sim = cached_simulation(elo_items, n_sims, int(seed), standings_key)
    group_pos = sim["group_pos"]
    group_preds = predict_group_stage(effective)

    st.markdown("### ⚽ Fase de grupos — 72 partidos")
    by_group: dict[str, list[dict]] = {}
    for p in group_preds:
        by_group.setdefault(p["group"], []).append(p)

    for letter in sorted(by_group):
        teams = data.GROUPS[letter]
        games_in_group = max(actual_standings[t]["played"] for t in teams)
        label_extra = f" · Jornada {games_in_group}/3" if games_in_group > 0 else ""
        with st.expander(f"Grupo {letter}{label_extra}  —  " +
                         " · ".join(team_label(t) for t in teams), expanded=(letter == "A")):

            # Tabla real (cuando hay datos)
            if games_in_group > 0:
                real_sorted = sorted(
                    teams,
                    key=lambda t: (actual_standings[t]["pts"],
                                   actual_standings[t]["gd"],
                                   actual_standings[t]["gf"]),
                    reverse=True,
                )
                real_rows = [{
                    "Selección": team_label(t),
                    "PJ": actual_standings[t]["played"],
                    "G": actual_standings[t]["w"],
                    "E": actual_standings[t]["d"],
                    "P": actual_standings[t]["l"],
                    "GF": actual_standings[t]["gf"],
                    "GA": actual_standings[t]["ga"],
                    "DG": actual_standings[t]["gd"],
                    "Pts": actual_standings[t]["pts"],
                } for t in real_sorted]
                st.markdown("**📊 Clasificación real**")
                rdf = pd.DataFrame(real_rows)
                rdf.index = range(1, len(rdf) + 1)
                st.table(rdf)

            # Clasificación probable (simulación)
            sim_sorted = sorted(
                teams,
                key=lambda t: (group_pos[t]["first"] + group_pos[t]["second"]),
                reverse=True,
            )
            srows = [{
                "Selección": team_label(t),
                "1º": f"{group_pos[t]['first']*100:.0f}%",
                "2º": f"{group_pos[t]['second']*100:.0f}%",
                "Clasifica": f"{(group_pos[t]['first']+group_pos[t]['second']+group_pos[t]['third'])*100:.0f}%",
            } for t in sim_sorted]
            sd = pd.DataFrame(srows)
            sd.index = range(1, len(sd) + 1)
            st.markdown("**🔮 Pronóstico (simulación)**  ·  "
                        f"🥇 {team_label(sim_sorted[0])}  🥈 {team_label(sim_sorted[1])}")
            st.table(sd)
            st.markdown("**Partidos**")
            st.table(_match_table(by_group[letter]))

    st.divider()
    st.markdown("### 🏟️ Eliminatorias — 32 partidos (cuadro más probable)")
    st.caption("Cada llave se rellena con el equipo más probable de la simulación; "
               "avanza el favorito de cada cruce.")
    ko_preds = predict_knockout(effective, group_pos)
    ko_by_stage: dict[str, list[dict]] = {}
    for p in ko_preds:
        ko_by_stage.setdefault(p["stage"], []).append(p)
    for stage in ["Ronda de 32", "Octavos", "Cuartos", "Semifinal",
                  "Tercer puesto", "Final"]:
        if stage in ko_by_stage:
            st.markdown(f"**{stage}**")
            st.table(_match_table(ko_by_stage[stage]))


# ===========================================================================
# TAB 3 — CAMPEÓN
# ===========================================================================
with tab_champ:
    st.subheader("¿Quién será campeón?")
    st.caption(f"{n_sims:,} simulaciones · anclaje al mercado: {w_market:.0%}")

    sim = cached_simulation(elo_items, n_sims, int(seed), standings_key)
    reach = sim["reach"]
    model_champ = reach["champion"]
    blended = odds_mod.blend_champion(model_champ, market_probs, w_market)

    rows_df = []
    for team in data.TEAMS:
        rows_df.append({
            "Selección": team_label(team),
            "Grupo": data.TEAMS[team]["group"],
            "Campeón (final)": blended[team],
            "Modelo": model_champ[team],
            "Mercado": market_probs[team],
            "Final": reach["final"][team],
            "Semis": reach["sf"][team],
            "Cuartos": reach["qf"][team],
            "Octavos": reach["r16"][team],
        })
    df = pd.DataFrame(rows_df).sort_values("Campeón (final)", ascending=False)
    df = df.reset_index(drop=True)
    df.index = df.index + 1

    st.markdown("**Top 12 candidatos al título** (probabilidad combinada)")
    st.bar_chart(df.head(12).set_index("Selección")["Campeón (final)"])

    pct = df.copy()
    for col in ["Campeón (final)", "Modelo", "Mercado", "Final", "Semis", "Cuartos", "Octavos"]:
        pct[col] = (pct[col] * 100).map(lambda v: f"{v:.1f}%")
    st.dataframe(pct, use_container_width=True, height=560)
    st.caption("‘Campeón (final)’ mezcla modelo y mercado. Las rondas (Octavos→Final) "
               "vienen de la simulación.")

# ===========================================================================
# TAB 4 — GOLEADORES
# ===========================================================================
with tab_scorers:
    st.subheader("Bota de Oro — goleadores")
    st.caption("Goles repartidos entre los referentes de cada selección (editable "
               "en scorers.py).")

    sim = cached_simulation(elo_items, n_sims, int(seed), standings_key)
    gb = sim["golden_boot"]
    exp = sim["scorers_exp"]

    player_team = {p: t for p, t in scorers.all_named_players()}
    rows_df = [{
        "Jugador": player,
        "Selección": team_label(player_team.get(player, "")) if player_team.get(player) else "",
        "Prob. Bota de Oro": prob,
        "Goles esperados": exp.get(player, 0.0),
    } for player, prob in gb.items()]

    if rows_df:
        df = pd.DataFrame(rows_df).sort_values("Prob. Bota de Oro", ascending=False)
        df = df.reset_index(drop=True)
        df.index = df.index + 1
        st.markdown("**Top 15 candidatos al máximo goleador**")
        st.bar_chart(df.head(15).set_index("Jugador")["Prob. Bota de Oro"])
        show = df.head(40).copy()
        show["Prob. Bota de Oro"] = (show["Prob. Bota de Oro"] * 100).map(lambda v: f"{v:.1f}%")
        show["Goles esperados"] = show["Goles esperados"].map(lambda v: f"{v:.2f}")
        st.dataframe(show, use_container_width=True, height=560)
    else:
        st.info("No hay datos de goleadores todavía.")
