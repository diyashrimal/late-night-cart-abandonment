"""QuickBasket late-night cart dashboard.

Run locally:  streamlit run app/streamlit_app.py
Generates the synthetic data and experiment results on first launch if missing,
so it also works on Streamlit Community Cloud.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from config import (CITIES, DATA_DIR, LATE_NIGHT_SURCHARGE, PLATFORMS,  # noqa: E402
                    RESULTS_DIR, SMALL_CART_FEE, TAKE_RATE)

DAY, LATE, AQUA = "#257de0", "#f47230", "#00b894"
LATE_SQL = "HOUR(s.session_start) IN (23, 0, 1, 2)"

st.set_page_config(page_title="Late-night carts | QuickBasket", layout="wide")


# ---------- data ----------
@st.cache_resource(show_spinner="Generating synthetic data (first run only)...")
def get_connection():
    if not (DATA_DIR / "events.parquet").exists():
        import generate_data
        generate_data.main()
    if not (RESULTS_DIR / "04_retention_after_first_late_night_cart.csv").exists():
        import analysis
        analysis.main()
    if not (RESULTS_DIR / "experiment_results.json").exists():
        import experiment
        experiment.main()
    from db import connect
    return connect()


con = get_connection()


@st.cache_data
def q(sql):
    # A cursor per query: Streamlit runs each visitor and rerun in its own thread
    return con.cursor().execute(sql).df()


def where_clause(cities, platforms):
    c = ", ".join(f"'{x}'" for x in cities)
    p = ", ".join(f"'{x}'" for x in platforms)
    return f"s.city IN ({c}) AND s.platform IN ({p})"


def inr_delta(v):
    return f"{'+' if v >= 0 else '-'}₹{abs(v):,.0f}"


def pct(v, d=1):
    return f"{v * 100:.{d}f}%"


def style(fig, height=340):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=70, b=10),
                      plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color="#191919"),
                      legend=dict(orientation="h", x=0, y=1.0, xanchor="left", yanchor="bottom"),
                      hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(showgrid=False, linecolor="#e6e6e6")
    fig.update_yaxes(gridcolor="#e6e6e6", zeroline=False)
    return fig


# ---------- header + filters ----------
st.title("Why do late-night carts get abandoned?")
st.caption("QuickBasket (a fictional 10-minute grocery app) · 13 weeks of simulated product data · "
           "late night = sessions starting 11 PM-3 AM")

f1, f2 = st.columns(2)
cities = f1.multiselect("City", CITIES, default=CITIES)
platforms = f2.multiselect("Platform", PLATFORMS, default=PLATFORMS)
if not cities or not platforms:
    st.warning("Pick at least one city and one platform.")
    st.stop()
W = where_clause(cities, platforms)

kpi = q(f"""
    SELECT {LATE_SQL} AS late, COUNT(*) sessions, COUNT(c.session_id) carts,
           COUNT(o.session_id) orders, AVG(c.cart_value) cart_value,
           AVG(CASE WHEN c.oos_items > 0 THEN 1.0 WHEN c.session_id IS NOT NULL THEN 0 END) oos,
           AVG(c.small_cart_fee + c.late_night_fee) fees
    FROM sessions s LEFT JOIN carts c USING (session_id) LEFT JOIN orders o USING (session_id)
    WHERE {W} GROUP BY 1
""").set_index("late")
late, day = kpi.loc[True], kpi.loc[False]

k = st.columns(5)
k[0].metric("Late-night share of sessions", pct(late.sessions / kpi.sessions.sum()))
k[1].metric("Add-to-cart rate (late)", pct(late.carts / late.sessions),
            f"{(late.carts / late.sessions - day.carts / day.sessions) * 100:+.1f} pp vs day")
k[2].metric("Cart-to-order (late)", pct(late.orders / late.carts),
            f"{(late.orders / late.carts - day.orders / day.carts) * 100:+.1f} pp vs day")
k[3].metric("Carts with out-of-stock item (late)", pct(late.oos),
            f"{(late.oos - day.oos) * 100:+.1f} pp vs day", delta_color="inverse")
k[4].metric("Avg fees per cart (late)", f"₹{late.fees:.0f}", inr_delta(late.fees - day.fees) + " vs day",
            delta_color="inverse")

tabs = st.tabs(["Funnel", "By hour", "Why carts die", "Retention", "Experiment",
                "Opportunity calculator"])

# ---------- funnel ----------
with tabs[0]:
    stages = ["app_open", "search", "add_to_cart", "view_cart", "checkout_start",
              "payment_attempt", "order_placed"]
    fun = q(f"""
        SELECT CASE WHEN {LATE_SQL} THEN 'Late night' ELSE 'Rest of day' END daypart,
               e.event_name stage, COUNT(DISTINCT e.session_id) n
        FROM events e JOIN sessions s USING (session_id) WHERE {W} GROUP BY 1, 2
    """)
    fun["stage"] = pd.Categorical(fun.stage, stages, ordered=True)
    fun = fun.sort_values(["daypart", "stage"])
    fun["pct"] = fun.n / fun.groupby("daypart").n.transform("first")
    fun["step"] = fun.n / fun.groupby("daypart").n.shift(1)
    fig = go.Figure()
    for dp, col in [("Rest of day", DAY), ("Late night", LATE)]:
        d = fun[fun.daypart == dp]
        fig.add_bar(x=d.stage.astype(str), y=d.pct, name=dp, marker_color=col,
                    customdata=d[["n", "step"]].fillna(1),
                    hovertemplate="%{x}<br>%{y:.1%} of sessions<br>%{customdata[0]:,} sessions"
                                  "<br>step conversion %{customdata[1]:.1%}<extra>" + dp + "</extra>")
    fig.update_yaxes(tickformat=".0%", title="Share of sessions reaching stage")
    fig.update_layout(barmode="group", bargap=0.25, title="Funnel by daypart")
    st.plotly_chart(style(fig, 380), use_container_width=True)
    st.markdown(f"**Read:** late-night users reach the cart *more* often, but only "
                f"{pct(fun[(fun.daypart == 'Late night') & (fun.stage == 'checkout_start')].step.iloc[0], 0)} "
                f"of late-night cart viewers start checkout vs "
                f"{pct(fun[(fun.daypart == 'Rest of day') & (fun.stage == 'checkout_start')].step.iloc[0], 0)} "
                f"during the day.")

# ---------- hourly ----------
with tabs[1]:
    hr = q(f"""
        SELECT HOUR(s.session_start) AS hour_of_day, COUNT(*) sessions,
               COUNT(c.session_id) / COUNT(*) atc,
               COUNT(o.session_id) / NULLIF(COUNT(c.session_id), 0) c2o
        FROM sessions s LEFT JOIN carts c USING (session_id) LEFT JOIN orders o USING (session_id)
        WHERE {W} GROUP BY 1 ORDER BY 1
    """)
    order = list(range(6, 24)) + list(range(0, 6))
    hr = hr.rename(columns={"hour_of_day": "hour"}).set_index("hour").loc[order].reset_index()
    hr["label"] = hr.hour.map(lambda h: f"{h:02d}:00")
    c1, c2 = st.columns(2)
    for col, metric, title in [(c1, "atc", "Add-to-cart rate (intent)"),
                               (c2, "c2o", "Cart-to-order rate")]:
        colors = [LATE if h in (23, 0, 1, 2) else DAY for h in hr.hour]
        fig = go.Figure(go.Scatter(x=hr.label, y=hr[metric], mode="lines+markers",
                                   line=dict(color=DAY, width=2),
                                   marker=dict(color=colors, size=8),
                                   customdata=hr.sessions,
                                   hovertemplate="%{x}<br>%{y:.1%}<br>%{customdata:,} sessions"
                                                 "<extra></extra>"))
        fig.add_vrect(x0="23:00", x1="02:00", fillcolor=LATE, opacity=0.08, line_width=0)
        fig.update_yaxes(tickformat=".0%")
        fig.update_layout(title=title)
        col.plotly_chart(style(fig), use_container_width=True)

# ---------- drivers ----------
with tabs[2]:
    drv = q(f"""
        SELECT CASE WHEN c.oos_items > 0 THEN 'Has out-of-stock item' ELSE 'All in stock' END stock,
               CASE WHEN (c.small_cart_fee + c.late_night_fee) / c.cart_value < 0.15 THEN 'Fees < 15%'
                    WHEN (c.small_cart_fee + c.late_night_fee) / c.cart_value < 0.30 THEN 'Fees 15-30%'
                    ELSE 'Fees > 30%' END fee_bucket,
               COUNT(*) carts, AVG((o.session_id IS NOT NULL)::INT) c2o
        FROM carts c JOIN sessions s USING (session_id) LEFT JOIN orders o USING (session_id)
        WHERE {LATE_SQL} AND {W} GROUP BY 1, 2
    """)
    pv = drv.pivot(index="stock", columns="fee_bucket", values="c2o")
    cols = ["Fees < 15%", "Fees 15-30%", "Fees > 30%"]
    pv = pv.reindex(columns=cols)
    n = drv.pivot(index="stock", columns="fee_bucket", values="carts").reindex(columns=cols).fillna(0)
    fig = go.Figure(go.Heatmap(
        z=pv.values, x=pv.columns, y=pv.index, colorscale="Blues", zmin=0, zmax=0.8,
        text=[[f"{v:.0%}<br>{int(c):,} carts" for v, c in zip(r1, r2)]
              for r1, r2 in zip(pv.values, n.values)],
        texttemplate="%{text}", hovertemplate="%{y} · %{x}<br>cart-to-order %{z:.1%}<extra></extra>",
        showscale=False))
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(title="Late-night cart-to-order rate by stock status and fee share of cart")
    st.plotly_chart(style(fig, 320), use_container_width=True)
    st.markdown(f"Today's rules: **₹{SMALL_CART_FEE} small-cart fee** below ₹199 plus a "
                f"**₹{LATE_NIGHT_SURCHARGE} late-night surcharge**. A typical late-night cart is "
                f"~₹{late.cart_value:.0f}, so fees are often a third of the basket or more.")

# ---------- retention ----------
with tabs[3]:
    ret = pd.read_csv(RESULTS_DIR / "04_retention_after_first_late_night_cart.csv")
    ret["outcome"] = ret.outcome.str[3:]
    fig = go.Figure(go.Bar(
        x=ret.returned_within_30d, y=ret.outcome, orientation="h",
        marker_color=[DAY, DAY, LATE], text=[pct(v, 0) for v in ret.returned_within_30d],
        textposition="outside", customdata=ret.users,
        hovertemplate="%{y}<br>%{x:.1%} returned<br>n=%{customdata:,}<extra></extra>"))
    fig.update_xaxes(tickformat=".0%", range=[0, 1.05])
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(title="Return within 30 days, by outcome of the user's first late-night cart "
                            "(all cities/platforms)")
    st.plotly_chart(style(fig, 300), use_container_width=True)
    st.markdown("A stock-out on the first late-night cart costs ~20 pp of 30-day return rate, "
                "so the problem is bigger than one lost order.")

# ---------- experiment ----------
with tabs[4]:
    exp = json.loads((RESULTS_DIR / "experiment_results.json").read_text())
    d, s = exp["design"], exp["summary"]
    m = pd.DataFrame(exp["metrics"])
    names = {"mode_fee_19": "Late-Night Mode, ₹19 fee", "mode_fee_29": "Late-Night Mode, ₹29 fee"}
    verdict = s["decision"].split()
    st.subheader("Decision: ship " + names[verdict[1]] if verdict[0] == "SHIP"
                 else "Decision: iterate, no arm passed every check")
    st.caption(f"3-arm test, {d['planned_days']} days, users randomised by salted hash. "
               f"Sample ratio check p = {s['srm_p_value']:.2f} (no mismatch). "
               f"Sized for the revenue guardrail: {d['carts_per_arm_required']:,} carts per arm.")
    fig = go.Figure()
    for arm, col in [("mode_fee_19", LATE), ("mode_fee_29", AQUA)]:
        a = m[m.arm == arm]
        fig.add_scatter(
            x=a.rel_lift, y=a.metric + " (" + a.type + ")", mode="markers", name=names[arm],
            marker=dict(color=col, size=11, line=dict(color="white", width=2)),
            error_x=dict(type="data", symmetric=False, array=a.rel_ci_high - a.rel_lift,
                         arrayminus=a.rel_lift - a.rel_ci_low, color=col, thickness=2, width=0),
            customdata=a[["control", "treatment", "rel_ci_low", "rel_ci_high"]],
            hovertemplate="%{y}<br>lift %{x:+.1%} [%{customdata[2]:+.1%}, %{customdata[3]:+.1%}]"
                          "<br>control %{customdata[0]:.3f} → treatment %{customdata[1]:.3f}"
                          "<extra>" + names[arm] + "</extra>")
    fig.add_vline(x=0, line_color="#191919", line_width=1)
    fig.add_vline(x=-0.05, line_dash="dot", line_color="#666666",
                  annotation_text="revenue guardrail -5%", annotation_position="bottom left",
                  annotation_font=dict(size=11, color="#666666"))
    fig.update_xaxes(tickformat="+.0%", showgrid=True, gridcolor="#e6e6e6")
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(title="Relative lift vs control, 97.5% CI (Bonferroni)")
    st.plotly_chart(style(fig, 420), use_container_width=True)
    show = m[["arm", "metric", "type", "control", "treatment", "rel_lift", "rel_ci_low",
              "rel_ci_high", "significant"]].copy()
    show["arm"] = show.arm.map(names)
    st.dataframe(show.style.format({"control": "{:.3f}", "treatment": "{:.3f}",
                                    "rel_lift": "{:+.1%}", "rel_ci_low": "{:+.1%}",
                                    "rel_ci_high": "{:+.1%}"}),
                 hide_index=True, use_container_width=True)

# ---------- calculator ----------
with tabs[5]:
    st.markdown("Project the monthly impact of rolling out a late-night fix to the selected "
                "cities/platforms. Defaults come from the experiment.")
    days = q("SELECT COUNT(DISTINCT CAST(session_start AS DATE)) d FROM sessions").d.iloc[0]
    aov = q(f"""SELECT AVG(o.gmv) aov, AVG(o.delivery_fee) fee FROM orders o
               JOIN sessions s USING (session_id) WHERE {LATE_SQL} AND {W}""").iloc[0]
    exp29 = m[(m.arm == "mode_fee_29")].set_index("metric")
    c1, c2, c3 = st.columns(3)
    lift = c1.slider("Cart-to-order lift (relative)", 0.0, 0.6,
                     float(round(exp29.loc["Cart-to-order rate", "rel_lift"], 2)), 0.01)
    aov_change = c2.slider("AOV change", -0.15, 0.05,
                           float(round(exp29.loc["Average order value (INR)", "rel_lift"], 2)), 0.01)
    new_fee = c3.slider("Late-night flat fee (₹)", 0, 60, 29, 1)

    carts_m = late.carts / days * 30
    base_orders = carts_m * late.orders / late.carts
    new_orders = base_orders * (1 + lift)
    base_rev = base_orders * (TAKE_RATE * aov.aov + aov.fee)
    new_rev = new_orders * (TAKE_RATE * aov.aov * (1 + aov_change) + new_fee)
    r = st.columns(3)
    r[0].metric("Late-night orders / month", f"{new_orders:,.0f}",
                f"{new_orders - base_orders:+,.0f}")
    r[1].metric("Late-night GMV / month", f"₹{new_orders * aov.aov * (1 + aov_change):,.0f}",
                inr_delta(new_orders * aov.aov * (1 + aov_change) - base_orders * aov.aov))
    r[2].metric("Late-night net revenue / month", f"₹{new_rev:,.0f}", inr_delta(new_rev - base_rev))
    st.caption(f"Net revenue = {TAKE_RATE:.0%} take rate × GMV + delivery fees. Volumes reflect "
               "the simulated user base (25k users); the relative changes are what transfer.")
