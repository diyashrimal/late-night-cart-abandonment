"""Run every SQL question, save the results and the README charts.

Outputs:
  results/*.csv          one file per SQL question
  results/metrics.json   headline numbers quoted in the docs
  assets/*.png           charts used in README and the case study

Run:  python src/analysis.py
"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from config import ASSETS_DIR, RESULTS_DIR  # noqa: E402
from db import connect, run_sql_file  # noqa: E402

# Palette (validated reference palette): blue = rest of day, orange = late night
DAY = "#257de0"
LATE = "#f47230"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 10,
    "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED,
    "axes.titlecolor": TEXT,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.8,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
    "savefig.facecolor": "white",
})


def pct(x, digits=0):
    return f"{x * 100:.{digits}f}%"


def chart_funnel(df):
    stages = ["search", "add_to_cart", "view_cart", "checkout_start",
              "payment_attempt", "order_placed"]
    labels = ["Search", "Add to\ncart", "View\ncart", "Start\ncheckout", "Attempt\npayment",
              "Order\nplaced"]
    day = df[df.daypart == "Rest of day"].set_index("stage").loc[stages, "step_conversion"]
    late = df[df.daypart != "Rest of day"].set_index("stage").loc[stages, "step_conversion"]
    x = np.arange(len(stages))
    w = 0.38
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(x - w / 2 - 0.01, day, w, color=DAY, label="Rest of day")
    ax.bar(x + w / 2 + 0.01, late, w, color=LATE, label="Late night (11PM-3AM)")
    i = stages.index("checkout_start")
    ax.annotate(f"{pct(late.iloc[i])} vs {pct(day.iloc[i])}\nbiggest leak",
                xy=(x[i] + w / 2, late.iloc[i]), xytext=(x[i] + 0.9, 0.38),
                color=TEXT, fontsize=9, arrowprops=dict(arrowstyle="-", color=MUTED))
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(lambda v, _: pct(v))
    ax.set_ylabel("Step conversion (from previous stage)")
    ax.set_title("Late-night shoppers drop off between cart and checkout")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, loc="upper left", ncol=2, bbox_to_anchor=(0, 1.0))
    fig.savefig(ASSETS_DIR / "01_funnel_by_daypart.png")
    plt.close(fig)


def chart_hourly(df):
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 5.2), sharex=True)
    # Re-order hours so the night is contiguous: 6AM ... 5AM
    order = list(range(6, 24)) + list(range(0, 6))
    d = df.set_index("hour").loc[order].reset_index()
    x = np.arange(24)
    late_idx = [order.index(h) for h in (23, 0, 1, 2)]
    for ax, col, title in [
        (ax1, "add_to_cart_rate", "Intent: add-to-cart rate is HIGHEST late at night"),
        (ax2, "cart_to_order_rate", "...but cart-to-order conversion collapses"),
    ]:
        ax.axvspan(min(late_idx) - 0.5, max(late_idx) + 0.5, color=LATE, alpha=0.08, lw=0)
        ax.plot(x, d[col], color=DAY, lw=2, marker="o", ms=4)
        ax.plot(late_idx, d.loc[late_idx, col], color=LATE, lw=0, marker="o", ms=6)
        ax.yaxis.set_major_formatter(lambda v, _: pct(v))
        ax.set_title(title, fontsize=11)
    ax2.text(np.mean(late_idx), 0.55, "11PM-3AM", ha="center",
             va="center", color=LATE, fontsize=9, fontweight="bold")
    ax1.yaxis.set_major_locator(plt.MultipleLocator(0.04))
    ax2.yaxis.set_major_locator(plt.MultipleLocator(0.10))
    ax2.set_xticks(x, [f"{h}" for h in order])
    ax2.set_xlabel("Hour of day (session start)")
    fig.tight_layout()
    fig.savefig(ASSETS_DIR / "02_hourly_intent_vs_conversion.png")
    plt.close(fig)


def chart_drivers(df):
    pivot = df.pivot(index="stock_status", columns="fee_bucket", values="cart_to_order")
    pivot = pivot.loc[["All items in stock", "Has out-of-stock item"]]
    carts = df.pivot(index="stock_status", columns="fee_bucket", values="carts").loc[pivot.index]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    ax.imshow(pivot.values, cmap="Blues", vmin=0, vmax=0.8, aspect="auto")
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            v = pivot.values[i, j]
            ax.text(j, i, f"{pct(v)}\n{int(carts.values[i, j]):,} carts", ha="center",
                    va="center", fontsize=9, color="white" if v > 0.45 else TEXT)
    ax.set_xticks(range(pivot.shape[1]), [c[3:] for c in pivot.columns])
    ax.set_yticks(range(pivot.shape[0]), pivot.index)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("Late-night cart-to-order rate: fees AND stock-outs both hurt")
    fig.savefig(ASSETS_DIR / "03_abandonment_drivers.png")
    plt.close(fig)


def chart_retention(df):
    fig, ax = plt.subplots(figsize=(7.5, 2.8))
    labels = [o[3:] for o in df.outcome]
    colors = [DAY, DAY, LATE]
    y = np.arange(len(df))[::-1]
    ax.barh(y, df.returned_within_30d, color=colors, height=0.55)
    for yi, v, n in zip(y, df.returned_within_30d, df.users):
        ax.text(v + 0.01, yi, f"{pct(v)}  (n={n:,})", va="center", fontsize=9, color=TEXT)
    ax.set_yticks(y, labels)
    ax.set_xlim(0, 1.1)
    ax.xaxis.set_major_formatter(lambda v, _: pct(v))
    ax.grid(axis="y", visible=False)
    ax.set_title("Users who return within 30 days, by first late-night cart outcome")
    fig.savefig(ASSETS_DIR / "04_retention_by_first_experience.png")
    plt.close(fig)


def chart_cities(df):
    d = df.sort_values("carts_with_oos_share")
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    y = np.arange(len(d))
    ax.barh(y, d.carts_with_oos_share, color=LATE, height=0.55)
    for yi, v, c in zip(y, d.carts_with_oos_share, d.cart_to_order):
        ax.text(v + 0.005, yi, f"{pct(v)} of carts  ·  converts {pct(c)}", va="center",
                fontsize=9, color=TEXT)
    ax.set_yticks(y, d.city)
    ax.set_xlim(0, 0.6)
    ax.xaxis.set_major_formatter(lambda v, _: pct(v))
    ax.grid(axis="y", visible=False)
    ax.set_title("Late-night carts with an out-of-stock item, by city")
    fig.savefig(ASSETS_DIR / "05_city_oos.png")
    plt.close(fig)


def main():
    ASSETS_DIR.mkdir(exist_ok=True)
    RESULTS_DIR.mkdir(exist_ok=True)
    con = connect()

    files = ["00_data_quality.sql", "01_funnel_by_daypart.sql", "02_hourly_conversion.sql",
             "03_abandonment_drivers.sql", "04_retention_after_first_late_night_cart.sql",
             "05_opportunity_sizing.sql", "06_city_breakdown.sql"]
    res = {}
    for f in files:
        res[f] = run_sql_file(con, f)
        res[f].to_csv(RESULTS_DIR / f.replace(".sql", ".csv"), index=False)

    dq = res["00_data_quality.sql"]
    assert dq.problem_rows.sum() == 0, f"Data quality checks failed:\n{dq}"

    chart_funnel(res["01_funnel_by_daypart.sql"])
    chart_hourly(res["02_hourly_conversion.sql"])
    chart_drivers(res["03_abandonment_drivers.sql"])
    chart_retention(res["04_retention_after_first_late_night_cart.sql"])
    chart_cities(res["06_city_breakdown.sql"])

    # Headline metrics used in the docs
    totals = con.execute("""
        SELECT HOUR(s.session_start) IN (23,0,1,2) AS late,
               COUNT(*) AS sessions, COUNT(c.session_id) AS carts, COUNT(o.session_id) AS orders,
               AVG(c.cart_value) AS avg_cart_value,
               AVG(CASE WHEN c.oos_items > 0 THEN 1.0 WHEN c.session_id IS NOT NULL THEN 0 END)
                   AS oos_share,
               AVG(c.small_cart_fee + c.late_night_fee) AS avg_fees,
               AVG((c.small_cart_fee + c.late_night_fee) / c.cart_value) AS avg_fee_share,
               AVG(c.eta_minutes_shown) AS avg_eta,
               COUNT(DISTINCT CAST(s.session_start AS DATE)) AS days
        FROM sessions s LEFT JOIN carts c USING (session_id) LEFT JOIN orders o USING (session_id)
        GROUP BY 1
    """).df().set_index("late")
    late, day = totals.loc[True], totals.loc[False]
    opp = res["05_opportunity_sizing.sql"].iloc[0]
    ret = res["04_retention_after_first_late_night_cart.sql"].set_index("outcome")
    funnel = res["01_funnel_by_daypart.sql"]
    step = funnel.set_index(["daypart", "stage"])["step_conversion"]
    total_orders_per_month = (late.orders + day.orders) / day.days * 30
    late_orders_per_month = late.orders / late.days * 30

    metrics = {
        "users": int(con.execute("SELECT COUNT(*) FROM users").fetchone()[0]),
        "sessions": int(late.sessions + day.sessions),
        "events": int(con.execute("SELECT COUNT(*) FROM events").fetchone()[0]),
        "orders": int(late.orders + day.orders),
        "late_share_of_sessions": late.sessions / (late.sessions + day.sessions),
        "late_add_to_cart_rate": late.carts / late.sessions,
        "day_add_to_cart_rate": day.carts / day.sessions,
        "late_cart_to_order": late.orders / late.carts,
        "day_cart_to_order": day.orders / day.carts,
        "late_cart_to_checkout": step[("Late night (11PM-3AM)", "checkout_start")],
        "day_cart_to_checkout": step[("Rest of day", "checkout_start")],
        "late_avg_cart_value": late.avg_cart_value,
        "day_avg_cart_value": day.avg_cart_value,
        "late_oos_share": late.oos_share,
        "day_oos_share": day.oos_share,
        "late_avg_fees": late.avg_fees,
        "day_avg_fees": day.avg_fees,
        "late_avg_fee_share": late.avg_fee_share,
        "late_avg_eta": late.avg_eta,
        "day_avg_eta": day.avg_eta,
        "retention_ordered": ret.loc["1. Ordered", "returned_within_30d"],
        "retention_abandoned_in_stock": ret.loc["2. Abandoned - all items in stock",
                                                "returned_within_30d"],
        "retention_abandoned_oos": ret.loc["3. Abandoned - item out of stock",
                                           "returned_within_30d"],
        "opp_extra_orders_per_month": opp.extra_orders_per_month,
        "opp_extra_gmv_per_month": opp.extra_gmv_per_month,
        "opp_extra_net_revenue_per_month": opp.extra_net_revenue_per_month,
        "opp_lift_in_late_orders": opp.extra_orders_per_month / late_orders_per_month,
        "opp_lift_in_total_orders": opp.extra_orders_per_month / total_orders_per_month,
    }
    metrics = {k: (round(float(v), 4) if not isinstance(v, int) else v)
               for k, v in metrics.items()}
    (RESULTS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))

    print("Data quality: all checks passed")
    for k, v in metrics.items():
        print(f"  {k:<34} {v}")


if __name__ == "__main__":
    main()
