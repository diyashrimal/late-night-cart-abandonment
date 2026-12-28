# Experiment plan: Late-Night Mode

This is the final design. The test is simulated, and the design was refined over several trial
runs, so it is **not** a true pre-registration ([what changed](#how-the-design-evolved)). Code: [`src/experiment.py`](../src/experiment.py).

## Hypothesis

If late-night shoppers only see in-stock items and pay one simple flat fee, more of them will
complete their order, because stock-outs and fees that are large relative to small carts are the
two main reasons they abandon. We expect this to happen **without** lowering net revenue per cart.

## Design

| | |
|---|---|
| **Type** | A/B/C test, 3 arms, equal split |
| **Unit of randomisation** | User (sticky: `md5("late_night_mode_2026q4:" + user_id) mod 3`) |
| **Eligibility** | Any session that starts 23:00–02:59 |
| **Unit of analysis** | Cart (session with add-to-cart), CIs bootstrapped **by user** |
| **Duration** | 42 days (6 full weeks) |

| Arm | Experience |
|---|---|
| `control` | Today: full catalogue, ₹30 small-cart fee (< ₹199) + ₹25 surcharge |
| `mode_fee_19` | Late-Night Mode + flat ₹19 fee |
| `mode_fee_29` | Late-Night Mode + flat ₹29 fee |

**Why two fee arms?** The fee is a direct trade-off: a lower fee should convert more carts but
earns less per order. Testing two price points shows where that curve sits instead of guessing.

## Metrics

| Type | Metric | Definition |
|---|---|---|
| **Primary** | Cart → order rate | orders ÷ carts |
| **Guardrail** | Net revenue per cart | (18% × GMV + delivery fee) ÷ carts |
| Secondary | Cart → checkout rate | checkout starts ÷ carts |
| Monitor | AOV | GMV ÷ orders |
| Monitor | Items per cart | items ÷ carts |

## Statistics

- **Multiple comparisons:** two treatment arms vs control, so Bonferroni α = 0.05 / 2 = **0.025**
  per comparison (97.5% confidence intervals).
- **Clustering:** a user can have several carts. Confidence intervals use a **user-level cluster
  bootstrap** (2,000 resamples). Sample size is inflated by a design effect of
  1 + (m − 1) × ICC with a conservative ICC of 0.05.
- **Sample ratio mismatch (SRM):** chi-square test on users per arm; p < 0.01 invalidates the test.

## Power analysis

| Input | Value |
|---|---|
| Baseline cart → order (pre-period) | 38.8% |
| Minimum detectable effect | +4 pp (absolute) |
| Power | 80% |
| Baseline net revenue per cart | ₹28.4 (SD ₹36.9) |
| Guardrail non-inferiority margin | −5% |

| Requirement | Carts per arm |
|---|---|
| Detect +4 pp on primary | 3,029 |
| Prove revenue is not worse than −5% | **13,556** |

The **guardrail drives the sample size**, not the primary metric. Revenue per cart is a noisy
metric (most carts contribute ₹0, orders contribute ₹50–150), so proving "not worse than −5%"
needs about 4.5× more data than detecting the conversion lift. At about 1,060 late-night carts a
day, that takes 39 days, so we run **6 full weeks** to also cover weekly seasonality.

## How the design evolved

These choices were made after looking at trial-run results. In a live test they would have to be
fixed before launch.

| Change | Why |
|---|---|
| Added the ₹29 arm | ₹19 alone raised conversion but lowered net revenue per cart |
| AOV moved from guardrail to monitored metric | A smaller catalogue is expected to shrink baskets; net revenue per cart already includes that |
| Stock-out reduction assumption cut from 70% to 50% | The first assumption was too optimistic |
| Revenue margin widened from −2% to −5% | Proving −2% would need far more carts than the test could collect |
| Test extended from 2 to 6 weeks | The first version was sized for conversion only, so the revenue result was inconclusive |

**Does the decision depend on these changes?** ₹29 also passes the original −2% revenue margin
(its lower bound is about 0%). It would **not** pass the original −5% AOV guardrail (AOV lower
bound −7.1%), so shipping relies on judging net revenue per cart to be the better safety metric.

## Decision rule

A treatment arm **ships** if all of these hold:

1. No sample ratio mismatch (SRM p ≥ 0.01)
2. Primary metric is significantly positive (97.5% CI above 0)
3. Net revenue per cart guardrail: 97.5% CI lower bound above −5%

If several arms qualify, ship the one with the largest primary lift. If none qualify: iterate.
