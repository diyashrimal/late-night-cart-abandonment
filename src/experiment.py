"""Design, run (simulate) and analyse the "Late-Night Mode" A/B/C test.

Arms (users randomised 1/3 each, sticky by salted hash of user_id):
  control        today's experience: full catalogue, ₹30 small-cart fee + ₹25 surcharge
  mode_fee_19    Late-Night Mode: in-stock-only catalogue + one flat ₹19 fee
  mode_fee_29    Late-Night Mode: in-stock-only catalogue + one flat ₹29 fee

Steps:
  1. Design   - power analysis for the primary metric AND the revenue guardrail
                (Bonferroni-corrected for 2 comparisons)
  2. Run      - simulate 6 weeks of late-night sessions
  3. Analyse  - SRM check, primary metric + guardrails with user-level
                cluster-bootstrap CIs, explicit decision rule

Outputs: results/experiment_metrics.csv, results/experiment_results.json,
         assets/06_experiment_results.png

Run:  python src/experiment.py
"""
import hashlib
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402
from statsmodels.stats.power import NormalIndPower  # noqa: E402
from statsmodels.stats.proportion import proportion_effectsize  # noqa: E402

from config import (ASSETS_DIR, CITIES, CITY_WEIGHTS, LATE_NIGHT_HOURS,  # noqa: E402
                    PLATFORM_WEIGHTS, PLATFORMS, RESULTS_DIR, SEED, TAKE_RATE)
from simulate import LATE_NIGHT_MODE, LATE_NIGHT_MODE_29, STATUS_QUO, simulate_sessions  # noqa: E402,E501

ARMS = {"control": STATUS_QUO, "mode_fee_19": LATE_NIGHT_MODE, "mode_fee_29": LATE_NIGHT_MODE_29}
ARM_LABELS = {"mode_fee_19": "Late-Night Mode, ₹19 fee", "mode_fee_29": "Late-Night Mode, ₹29 fee"}
SALT = "late_night_mode_2026q4"

N_COMPARISONS = 2
ALPHA = 0.05 / N_COMPARISONS   # Bonferroni: each arm vs control at 2.5%
POWER = 0.80
MDE_ABS = 0.04                 # smallest lift worth shipping: +4 pp cart-to-order
ICC = 0.05                     # conservative within-user correlation of carts
TEST_DAYS = 42                 # sized by the revenue guardrail (see power_analysis): 6 full weeks
ELIGIBLE_USERS = 24_000        # users with >= 1 late-night session in 42 days
LATE_SESSIONS_PER_USER = 3.5   # mean late-night sessions per eligible user in 42 days
N_BOOT = 2_000

# Decision rule (refined over trial runs, see docs/02_experiment_plan.md)
# Guardrail = non-inferiority: the CI lower bound must stay above this relative change.
# AOV is only monitored: a smaller catalogue is EXPECTED to shrink baskets, and
# net revenue per cart already prices that in.
# -5% margin: smaller drops are expected to be repaid by better retention
# (users whose late-night cart hit a stock-out return ~20 pp less often).
GUARDRAILS = {
    "Net revenue per cart (INR)": -0.05,
}


def assign(user_ids):
    """Sticky assignment: md5(salt:user_id) mod 3."""
    arms = list(ARMS)
    return np.array([arms[int(hashlib.md5(f"{SALT}:{u}".encode()).hexdigest(), 16) % 3]
                     for u in user_ids])


def simulate_period(rng, variant_override=None):
    users = pd.DataFrame({
        "user_id": np.arange(1, ELIGIBLE_USERS + 1),
        "city": rng.choice(CITIES, ELIGIBLE_USERS, p=CITY_WEIGHTS),
        "platform": rng.choice(PLATFORMS, ELIGIBLE_USERS, p=PLATFORM_WEIGHTS),
    })
    users["variant"] = variant_override or assign(users.user_id)
    n_sessions = 1 + rng.poisson(LATE_SESSIONS_PER_USER - 1, ELIGIBLE_USERS)
    sess = users.loc[users.index.repeat(n_sessions)].reset_index(drop=True)
    sess["hour"] = rng.choice(LATE_NIGHT_HOURS, len(sess), p=[0.45, 0.28, 0.17, 0.10])

    out = []
    for variant, params in ARMS.items():
        part = sess[sess.variant == variant].reset_index(drop=True)
        if part.empty:
            continue
        sim = simulate_sessions(rng, part.hour.to_numpy(), part.city.to_numpy(),
                                part.platform.to_numpy(), params)
        out.append(pd.concat([part, pd.DataFrame(sim)], axis=1))
    sessions = pd.concat(out, ignore_index=True)
    sessions["fees"] = sessions.small_cart_fee + sessions.late_night_fee
    sessions["net_revenue"] = np.where(sessions.ordered,
                                       TAKE_RATE * sessions.gmv + sessions.fees, 0.0)
    return users, sessions


def power_analysis(pre_carts):
    """Size the test for BOTH the primary metric and the revenue guardrail."""
    z = stats.norm.ppf
    per_user = pre_carts.groupby("user_id").size()
    carts_per_user = per_user.mean()
    design_effect = 1 + (carts_per_user - 1) * ICC
    carts_per_day = len(pre_carts) / TEST_DAYS

    # (a) Primary: detect +MDE_ABS on cart-to-order
    baseline = pre_carts.ordered.mean()
    effect = proportion_effectsize(baseline + MDE_ABS, baseline)
    n_primary = NormalIndPower().solve_power(effect_size=effect, alpha=ALPHA, power=POWER,
                                             ratio=1.0, alternative="two-sided")
    n_primary *= design_effect

    # (b) Guardrail: show net revenue per cart is not worse than the margin
    #     (non-inferiority, assuming the true difference is 0)
    margin = list(GUARDRAILS.values())[0]
    mu, sd = pre_carts.net_revenue.mean(), pre_carts.net_revenue.std()
    n_guardrail = 2 * ((z(1 - ALPHA / 2) + z(POWER)) * sd / (abs(margin) * mu)) ** 2
    n_guardrail *= design_effect

    n_arm = max(n_primary, n_guardrail)
    days = len(ARMS) * n_arm / carts_per_day
    return {
        "baseline_cart_to_order": round(float(baseline), 4),
        "baseline_net_revenue_per_cart": round(float(mu), 2),
        "net_revenue_per_cart_sd": round(float(sd), 2),
        "mde_absolute": MDE_ABS,
        "guardrail_margin": margin,
        "alpha_per_comparison": ALPHA,
        "power": POWER,
        "design_effect": round(float(design_effect), 3),
        "carts_per_arm_for_primary": int(np.ceil(n_primary)),
        "carts_per_arm_for_guardrail": int(np.ceil(n_guardrail)),
        "carts_per_arm_required": int(np.ceil(n_arm)),
        "late_night_carts_per_day": int(round(carts_per_day)),
        "days_required": int(np.ceil(days)),
        "planned_days": TEST_DAYS,
    }


def bootstrap_ratio(rng, num, den):
    idx = rng.integers(0, len(num), size=(N_BOOT, len(num)))
    return num[idx].sum(axis=1) / den[idx].sum(axis=1)


def analyse(rng, users, sessions):
    carts = sessions[sessions.added_to_cart]
    per_user = carts.groupby(["user_id", "variant"]).agg(
        carts=("ordered", "size"), orders=("ordered", "sum"),
        checkouts=("checkout_started", "sum"), net_revenue=("net_revenue", "sum"),
        gmv=("gmv", "sum"), items=("items", "sum")).reset_index()

    counts = users.variant.value_counts().reindex(list(ARMS))
    srm_p = stats.chisquare(counts.to_numpy()).pvalue

    metric_defs = [  # name, numerator, denominator, type
        ("Cart-to-order rate", "orders", "carts", "primary"),
        ("Cart-to-checkout rate", "checkouts", "carts", "secondary"),
        ("Net revenue per cart (INR)", "net_revenue", "carts", "guardrail"),
        ("Average order value (INR)", "gmv", "orders", "monitor"),
        ("Items per cart", "items", "carts", "monitor"),
    ]
    lo_q, hi_q = 100 * ALPHA / 2, 100 * (1 - ALPHA / 2)
    rows = []
    ctrl = per_user[per_user.variant == "control"]
    for name, num, den, kind in metric_defs:
        boot_c = bootstrap_ratio(rng, ctrl[num].to_numpy(float), ctrl[den].to_numpy(float))
        rc = ctrl[num].sum() / ctrl[den].sum()
        for arm in ARM_LABELS:
            t = per_user[per_user.variant == arm]
            rt = t[num].sum() / t[den].sum()
            boot_t = bootstrap_ratio(rng, t[num].to_numpy(float), t[den].to_numpy(float))
            rel = boot_t / boot_c - 1
            lo, hi = np.percentile(rel, [lo_q, hi_q])
            rows.append({"arm": arm, "metric": name, "type": kind, "control": rc,
                         "treatment": rt, "rel_lift": rt / rc - 1,
                         "rel_ci_low": lo, "rel_ci_high": hi,
                         "significant": not (lo <= 0 <= hi)})
    res = pd.DataFrame(rows)

    verdicts = {}
    for arm in ARM_LABELS:
        r = res[res.arm == arm].set_index("metric")
        prim = r.loc["Cart-to-order rate"]
        checks = {"srm_ok": bool(srm_p > 0.01),
                  "primary_significant_positive": bool(prim.significant and prim.rel_lift > 0)}
        for g, floor in GUARDRAILS.items():
            checks[f"guardrail_ok: {g}"] = bool(r.loc[g, "rel_ci_low"] > floor)
        verdicts[arm] = {"checks": checks, "passes_all": all(checks.values()),
                         "primary_lift": float(prim.rel_lift)}
    passing = [a for a, v in verdicts.items() if v["passes_all"]]
    winner = max(passing, key=lambda a: verdicts[a]["primary_lift"]) if passing else None

    summary = {
        "users_per_arm": {k: int(v) for k, v in counts.items()},
        "carts_per_arm": {k: int(v) for k, v in per_user.groupby("variant").carts.sum().items()},
        "srm_p_value": float(srm_p),
        "verdicts": verdicts,
        "decision": f"SHIP {winner}" if winner else "ITERATE",
    }
    return res, summary


def chart(res):
    # Matplotlib defaults, so the chart is identical however the script is launched
    with plt.style.context("default"):
        _chart(res)


def _chart(res):
    colors = {"mode_fee_19": "#f47230", "mode_fee_29": "#00b894"}
    metrics = list(dict.fromkeys(res.metric))[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    for i, m in enumerate(metrics):
        for k, arm in enumerate(ARM_LABELS):
            r = res[(res.metric == m) & (res.arm == arm)].iloc[0]
            y = i + (0.17 if k == 0 else -0.17)
            ax.plot([r.rel_ci_low, r.rel_ci_high], [y, y], color=colors[arm], lw=2,
                    solid_capstyle="round")
            ax.plot(r.rel_lift, y, "o", color=colors[arm], ms=8, mec="white", mew=2,
                    label=ARM_LABELS[arm] if i == 0 else None)
            if r.rel_ci_high < 0:   # label negative lifts on the left of their CI
                ax.text(r.rel_ci_low - 0.012, y, f"{r.rel_lift:+.1%}", va="center",
                        ha="right", fontsize=8.5, color="#191919")
            else:
                ax.text(r.rel_ci_high + 0.012, y, f"{r.rel_lift:+.1%}", va="center",
                        fontsize=8.5, color="#191919")
    for g, floor in GUARDRAILS.items():
        i = metrics.index(g)
        ax.plot([floor, floor], [i - 0.4, i + 0.4], color="#191919", lw=1, ls=(0, (2, 2)))
        ax.text(floor + 0.005, i + 0.42, f"guardrail {floor:.0%}", ha="left", fontsize=7.5,
                color="#666666")
    ax.axvline(0, color="#191919", lw=1)
    types = dict(zip(res.metric, res.type))
    ax.set_yticks(range(len(metrics)), [f"{m}\n{types[m]}" for m in metrics])
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:+.0%}")
    ax.set_xlim(min(-0.25, res.rel_ci_low.min() - 0.09), res.rel_ci_high.max() + 0.1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#e6e6e6")
    ax.spines["bottom"].set_color("#e6e6e6")
    ax.grid(axis="x", color="#e6e6e6")
    ax.tick_params(colors="#666666")
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    ax.set_title("Lift vs control, 97.5% CI (user-level bootstrap, Bonferroni)",
                 loc="left", fontsize=11, fontweight="bold", color="#191919")
    fig.savefig(ASSETS_DIR / "06_experiment_results.png", dpi=150, bbox_inches="tight",
                facecolor="white")
    plt.close(fig)


def main():
    RESULTS_DIR.mkdir(exist_ok=True)
    ASSETS_DIR.mkdir(exist_ok=True)

    # 1. Design: baseline from a pre-period where everyone sees the status quo
    _, pre = simulate_period(np.random.default_rng(SEED + 2), variant_override="control")
    pre_carts = pre[pre.added_to_cart]
    design = power_analysis(pre_carts)
    assert design["planned_days"] >= design["days_required"], "Test is under-powered"

    # 2. Run the test
    rng = np.random.default_rng(SEED + 1)
    users, sessions = simulate_period(rng)

    # 3. Analyse
    res, summary = analyse(rng, users, sessions)
    chart(res)
    res.to_csv(RESULTS_DIR / "experiment_metrics.csv", index=False)
    out = {"design": design, "summary": summary,
           "metrics": json.loads(res.to_json(orient="records"))}
    (RESULTS_DIR / "experiment_results.json").write_text(json.dumps(out, indent=2))

    print("DESIGN")
    for k, v in design.items():
        print(f"  {k:<26} {v}")
    print("RESULTS")
    print(res[["arm", "metric", "control", "treatment", "rel_lift", "rel_ci_low",
               "rel_ci_high", "significant"]].round(4).to_string(index=False))
    print("SUMMARY")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
