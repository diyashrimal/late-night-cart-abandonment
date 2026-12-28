# Decision memo: ship Late-Night Mode with a ₹29 flat fee

**To:** Head of Product, Growth · Finance · Dark-store Ops
**Decision needed:** Approve rollout of Late-Night Mode at ₹29

## TL;DR

- Late-Night Mode at **₹29** lifts late-night cart → order from **39.5% to 51.2% (+29.7%)**
  and **raises** net revenue per cart by **+3.2%**. **Recommend ship.**
- The **₹19** version converts even more (+38.6%) but cuts net revenue per cart by **11.3%**,
  which breaks the guardrail. **Do not ship.**
- Baskets get about 5% smaller (smaller catalogue), as expected; the higher order volume more than
  pays for it at ₹29.

## Results (42 days, ~8,000 users and ~15,000 carts per arm)

Sample ratio check: p = 0.72, so the split is healthy.

| Metric | Control | ₹19 arm | ₹29 arm |
|---|---|---|---|
| **Cart → order** (primary) | 39.5% | 54.7% · **+38.6%** [+34.6, +42.6] | 51.2% · **+29.7%** [+25.8, +33.7] |
| Cart → checkout | 48.2% | 67.2% · +39.4% | 62.6% · +29.9% |
| **Net revenue / cart** (guardrail ≥ −5%) | ₹28.9 | ₹25.6 · **−11.3%** [−14.1, −8.6] ❌ | ₹29.8 · **+3.2%** [+0.0, +6.6] ✅ |
| AOV (monitor) | ₹171 | ₹155 · −9.3% | ₹162 · −4.8% |
| Items per cart (monitor) | 1.89 | 1.80 · −5.0% | 1.81 · −4.4% |

Relative lift vs control, 97.5% CI (user-level bootstrap, Bonferroni).

![Experiment results](../assets/06_experiment_results.png)

## Why ₹29 and not ₹19

The ₹19 arm wins on conversion, but each order earns about ₹10 less in fees. That loss is bigger
than what the extra orders bring in. At ₹29 a night cart still pays ₹17 less than today's
average of ₹46, and it is one predictable fee instead of two stacked ones. That removes most of
the sticker shock while keeping per-order economics intact.

## What this is worth

Using the ₹29 results on today's late-night volume:
- **+30% late-night orders** (about +4% of all orders)
- **+3% late-night net revenue per cart**, before any retention benefit
- **Retention upside not yet counted:** halving stock-outs should protect part of the
  20-point drop in 30-day return rate we see after a stock-out on a user's first late-night cart.

Try other assumptions in the dashboard's **Opportunity calculator** tab.

## Caveats

- **Novelty:** check whether the lift in weeks 5–6 holds up compared with weeks 1–2 before full
  rollout.
- **Retention is not in this read-out.** Six weeks is too short to measure the 30-day return of
  new users well; we will read it from a 5% holdback.
- **Stock accuracy:** the in-stock filter depends on live inventory data. A stale feed would
  bring stock-outs back. Ops to monitor `oos_item_removed` events daily.

## Next steps

1. Ramp ₹29 Late-Night Mode: Delhi NCR and Pune first (highest stock-out rates), then all cities
   over 2 weeks, keeping a 5% holdback.
2. Finance: confirm night rider cost per order is covered at ₹29.
3. Follow-up test: ₹24 vs ₹29 to find the revenue-maximising fee more precisely.
4. Ops: overnight restock pilot for the top 50 night SKUs in Delhi NCR.
