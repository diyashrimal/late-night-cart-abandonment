# Why do late-night carts get abandoned?

**[▶ Open the live dashboard](https://late-night-carts.streamlit.app)**

**An end-to-end product case study:** problem discovery with SQL → root-cause analysis → PRD →
3-arm A/B test → ship decision → interactive dashboard.

> **QuickBasket** is a fictional 10-minute grocery delivery app. All data is **simulated** with a
> documented behaviour model ([how it works](docs/data_dictionary.md#how-the-simulation-works)),
> so the full pipeline is reproducible with one command.

---

## The result in 30 seconds

| | |
|---|---|
| **Problem** | Late-night shoppers (11 PM–3 AM) add to cart **more** often than daytime users (53% vs 43%) but convert cart → order far **less** (39% vs 65%). |
| **Root cause** | Small night baskets pay **stacked fees** (₹30 small-cart + ₹25 surcharge), and **1 in 3** night carts hits an out-of-stock item. |
| **Why it matters** | A stock-out on a user's first late-night cart cuts 30-day return from 85–89% to **69%**. |
| **Solution** | *Late-Night Mode*: in-stock-only catalogue + one flat fee ([PRD](docs/01_PRD_late_night_mode.md)). |
| **Test** | 3 arms, 6 weeks, ~45k carts, powered for the revenue guardrail ([plan](docs/02_experiment_plan.md)). |
| **Decision** | **Ship at ₹29:** cart → order **+29.7%** and net revenue per cart **+3.2%**. ₹19 converts more but loses 11% revenue per cart ([memo](docs/03_decision_memo.md)). |

---

## 1. Discovery: the leak is between cart and checkout

![Funnel by daypart](assets/01_funnel_by_daypart.png)

Intent rises late at night while conversion collapses:

![Hourly intent vs conversion](assets/02_hourly_intent_vs_conversion.png)

## 2. Root cause: fees and stock-outs stack

![Drivers](assets/03_abandonment_drivers.png)

A late-night cart with every item in stock and low fees converts at 63%. With a stock-out and fees
over 30% of the cart, it converts at **18%**.

## 3. It costs us users, not just orders

![Retention](assets/04_retention_by_first_experience.png)

The problem is worst in Delhi NCR and Pune, which become the rollout priority:

![Cities](assets/05_city_oos.png)

**Size of the prize:** closing half the gap with daytime conversion = **+32% late-night orders
(+4% of all orders)**.

## 4. Experiment: two fee levels, one decision rule

![Experiment](assets/06_experiment_results.png)

Highlights of the [experiment design](docs/02_experiment_plan.md):
- **Explicit decision rule** (primary + revenue guardrail), with a log of [how the design evolved](docs/02_experiment_plan.md#how-the-design-evolved).
- **Bonferroni** correction for two treatment arms.
- **User-level cluster bootstrap**, because one user can have many carts.
- **Sample ratio mismatch** check.
- Sized for the **guardrail**, not just the primary metric (4.5× more data needed).

---

## Interactive dashboard

```bash
make dashboard
```

Six tabs: funnel, hourly patterns, abandonment drivers, retention, experiment read-out, and an
**opportunity calculator** (try different fee levels and lifts). Filters by city and platform.

## Run everything

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make all          # generate data → SQL analysis + charts → experiment
make dashboard    # open the Streamlit app
```

## Repository map

```
├── src/
│   ├── config.py            # all simulation assumptions in one place
│   ├── simulate.py          # behavioural model of a shopping session
│   ├── generate_data.py     # users, sessions, events, carts, orders → Parquet
│   ├── analysis.py          # runs the SQL, data-quality checks, charts, metrics.json
│   └── experiment.py        # power analysis, 3-arm test, bootstrap CIs, decision
├── sql/                     # one file per business question (DuckDB SQL)
│   ├── 00_data_quality.sql
│   ├── 01_funnel_by_daypart.sql
│   ├── 02_hourly_conversion.sql
│   ├── 03_abandonment_drivers.sql
│   ├── 04_retention_after_first_late_night_cart.sql
│   ├── 05_opportunity_sizing.sql
│   └── 06_city_breakdown.sql
├── docs/
│   ├── 01_PRD_late_night_mode.md
│   ├── 02_experiment_plan.md
│   ├── 03_decision_memo.md
│   └── data_dictionary.md
├── app/streamlit_app.py     # interactive dashboard
├── assets/                  # charts
└── results/                 # query outputs + experiment results
```

## Skills shown

| Product management | Analytics |
|---|---|
| Problem framing and opportunity sizing | SQL: window functions, CTEs, cohort and funnel analysis |
| Personas, user stories, requirements | Python: pandas, NumPy, DuckDB |
| RICE prioritisation and trade-off judgment | Experiment design: power, guardrails, multiple testing |
| Metric tree, success metrics and guardrails | Statistics: cluster bootstrap, SRM check |
| Decision memo and rollout plan | Data viz and dashboarding (Matplotlib, Plotly, Streamlit) |

**Tech:** Python · DuckDB SQL · pandas · statsmodels · SciPy · Matplotlib · Plotly · Streamlit
