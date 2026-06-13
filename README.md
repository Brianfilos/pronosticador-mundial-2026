# ⚽ Pronosticador Mundial 2026

Herramienta para estimar las **probabilidades reales** de los partidos del
Mundial 2026 (USA · Canadá · México): quién tiene más chance de ser **campeón**
y quiénes son los favoritos a **goleador** (Bota de Oro).

No adivina el futuro: calcula probabilidades combinando **varias fuentes** y, si
quieres, las ancla a las **cuotas del mercado** (lo más preciso que existe).

## Qué hace

| Pestaña | Qué calcula |
|---|---|
| ⚔️ **Partido** | Probabilidad de victoria / empate / derrota y los marcadores más probables entre dos selecciones (modelo Poisson). |
| 🏆 **Campeón** | Simula el torneo completo miles de veces (Monte Carlo) y combina el resultado con las cuotas del mercado. Muestra probabilidad de octavos, cuartos, semis, final y título. |
| 🥅 **Goleadores** | Estima al máximo goleador repartiendo los goles de cada equipo entre sus referentes. |

## Las fuentes (precisión)

La **fuerza de cada selección** es una mezcla ponderada (ajustable en la barra
lateral) de cuatro señales independientes:

| Fuente | De dónde sale | Estado |
|---|---|---|
| **Elo** | eloratings.net | en vivo |
| **Ranking FIFA** | puntos oficiales (snapshot abr-2026) | snapshot |
| **Valor de mercado** del plantel | snapshot (€M) | snapshot |
| **Forma reciente** | momentum de Elo del último año | en vivo |

Además, las **cuotas de apuestas** (the-odds-api, snapshot o pegadas a mano) se
usan para **anclar** la probabilidad de campeón al mercado. Un control deslizante
decide cuánto pesa el mercado frente al modelo.

> Las fuentes sin dato para un equipo aportan de forma **neutra** (no se inventan
> cifras). Todo es editable en `sources.py` y `odds.py`.

## Instalación

```bash
pip install -r requirements.txt
```

## Uso

```bash
streamlit run app.py
```

En la barra lateral puedes:
- ver qué fuentes están **en vivo** o en **snapshot**,
- ajustar el **peso de cada fuente**,
- pegar una **API key** de cuotas (o cuotas a mano) y el **anclaje al mercado**,
- elegir cuántos torneos simular y la semilla.

### Cuotas en vivo (opcional)

1. Crea una cuenta gratis en **[the-odds-api.com](https://the-odds-api.com/)**
   (500 peticiones/mes gratis).
2. Guarda tu key en `.streamlit/secrets.toml` (la app la carga sola) o pégala en
   la barra lateral:
   ```toml
   ODDS_API_KEY = "tu_key_aquí"
   ```
3. La app autodescubre el torneo (`soccer_fifa_world_cup_winner`) y promedia las
   casas. Con la caché de 1 hora, el consumo es mínimo (≈24 peticiones/día).

Si no pones key, se usa un **snapshot** de cuotas; también puedes **pegar cuotas
a mano** (formato `España 5.99` o `Brasil +750`).

> ⚠️ `secrets.toml` está en `.gitignore`: no subas tu key a ningún repositorio.

## Cómo funciona el modelo

1. **Fuerza compuesta:** cada fuente se estandariza (z-score) sobre las 48
   selecciones y se combina; el resultado se mapea a la escala Elo.
2. **Goles esperados:** la diferencia de fuerza se traduce en una "supremacía" de
   goles → goles esperados (λ) de cada equipo.
3. **Partido:** dos Poisson generan la matriz de marcadores con la **corrección
   Dixon-Coles** (ajusta los marcadores bajos 0-0/1-0/0-1/1-1, que el Poisson
   puro infravalora, para acertar mejor la tasa de empates). De ahí salen las
   probabilidades 1-X-2 y los resultados.
4. **Torneo:** se juega la fase de grupos real (12 grupos), clasifican 1º, 2º y
   los 8 mejores terceros, y se resuelve la llave oficial 32avos → final, miles
   de veces. Los empates en eliminatoria se deciden en una **prórroga + penales**
   más azarosa (el favorito gana ~57% con 100 Elo de ventaja, no ~64%).
5. **Mercado:** la probabilidad de campeón del modelo se mezcla con la implícita
   en las cuotas (sin el margen de la casa). Por defecto pesa al 50%, porque el
   mercado es el predictor más preciso del campeón.
6. **Goleadores:** en cada simulación, los goles de un equipo se reparten entre
   sus delanteros según un peso (`share`); al acumular sale la Bota de Oro.

### Precisión

El modelo aplica las técnicas estándar para maximizar precisión: fuerza
multi-fuente, Dixon-Coles para los marcadores, definición por penales realista,
anclaje al mercado y 3000 simulaciones por defecto (ajustable). Aun así son
**estimaciones**: el fútbol tiene un techo de previsibilidad y el azar manda en
partidos sueltos.

## Archivos

- `data.py` — los 48 equipos, grupos y fetch de Elo en vivo (con respaldo).
- `sources.py` — **fuerza compuesta** multi-fuente. Snapshots de FIFA y valor de
  mercado **editables**.
- `odds.py` — cuotas del mercado (API / manual / snapshot) y mezcla con el modelo.
- `model.py` — modelo Poisson de un partido. **Constantes calibrables** arriba.
- `simulate.py` — simulación Monte Carlo del torneo y la llave oficial.
- `scorers.py` — referentes ofensivos por selección y su peso. **Editable.**
- `app.py` — interfaz web Streamlit.

## Personalizar

- **Pesos de fuentes y anclaje al mercado:** desde la barra lateral, en caliente.
- **Snapshots FIFA / valor de mercado:** `FIFA_POINTS` y `MARKET_VALUE` en `sources.py`.
- **Cuotas de respaldo:** `CHAMPION_ODDS_SNAPSHOT` en `odds.py`.
- **Goleadores:** `SHARES` en `scorers.py`.
- **Calibración Poisson:** `BASE_TOTAL`, `ELO_PER_GOAL`, `HOME_ADV` en `model.py`.

## Aviso

Son **estimaciones estadísticas**, no certezas. El fútbol tiene azar: hasta el
favorito más claro pierde partidos. Úsalo para comparar probabilidades, no como
predicción garantizada.

---

*Fuentes: eloratings.net · Ranking FIFA · the-odds-api · sorteo oficial FIFA (5-dic-2025).*
