# PRD: Late-Night Mode

| | |
|---|---|
| **Product** | QuickBasket (fictional 10-minute grocery delivery app) |
| **Area** | Cart & checkout, late night (11 PM – 3 AM) |
| **Status** | Tested (see [experiment plan](02_experiment_plan.md) and [decision memo](03_decision_memo.md)) |
| **Data** | 13 weeks of product data, 25k users, 158k sessions, 565k events (simulated) |

---

## 1. Problem

Late-night shoppers are our **most motivated** users and our **worst-converting** ones.

| Metric | Late night (11 PM–3 AM) | Rest of day |
|---|---|---|
| Share of sessions | 16.3% | 83.7% |
| Add-to-cart rate | **52.8%** | 43.2% |
| Cart → order | **39.4%** | 64.8% |
| Cart → checkout start | 52.5% | 79.6% |
| Avg cart value | ₹167 | ₹336 |
| Carts with an out-of-stock item | 31.8% | 15.1% |
| Avg fees per cart | ₹46 | ₹8 |
| Avg ETA shown | 22 min | 13 min |

Users at night want one or two things (instant noodles, a cold drink, medicine, baby supplies).
Their carts are small, so they hit **both** the ₹30 small-cart fee (below ₹199) **and** the ₹25
late-night surcharge. Dark stores restock in the morning, so a third of night carts contain
something that turns out to be unavailable. The biggest leak is the step from **cart to checkout**.

### Evidence

1. **Fees and stock-outs both hurt, and they stack.** Late-night cart-to-order is 63% when every
   item is in stock and fees are under 15% of the cart, but only **18%** with a stock-out and fees
   above 30% of the cart. ([`sql/03`](../sql/03_abandonment_drivers.sql))
2. **A bad first night costs us the user, not just the order.** Users whose first late-night cart
   hit a stock-out come back within 30 days **69%** of the time, vs 85% for users who abandoned an
   in-stock cart and 89% for users who ordered. ([`sql/04`](../sql/04_retention_after_first_late_night_cart.sql))
3. **It is worst in Delhi NCR and Pune** (37% and 36% of night carts hit a stock-out) and mildest
   in Mumbai (25%). ([`sql/06`](../sql/06_city_breakdown.sql))

### Size of the prize

Closing **half** the cart-to-order gap with the daytime rate (39% → 52%) adds about **+32%
late-night orders**, or **+4% total orders**, at today's prices.
([`sql/05`](../sql/05_opportunity_sizing.sql))

---

## 2. Users

| Persona | Situation | Job to be done |
|---|---|---|
| **Night-shift Neha**, 27, works a BPO shift | Orders around 1 AM after her shift | "Get dinner essentials without stepping out." |
| **Hostel Rohan**, 20, student | Late-night cravings during exams | "A ₹60 snack shouldn't cost ₹55 to deliver." |
| **New-parent Arjun**, 33 | Runs out of diapers or medicine at midnight | "Tell me upfront if it's in stock. I can't wait 40 minutes to find out." |

---

## 3. Goals and non-goals

**Goals**
- Lift late-night **cart → order rate** (primary).
- Do it **without lowering net revenue per late-night cart** (guardrail).
- Reduce first-night stock-out experiences, which protects 30-day retention.

**Non-goals**
- Changing daytime pricing or the daytime catalogue.
- Rider supply and ETA improvements (owned by the logistics team, tracked separately).
- Overnight restocking operations (a longer-term fix, see "Future").

---

## 4. Solution: Late-Night Mode

Between 11 PM and 3 AM, the app switches to a night experience:

1. **In-stock-only catalogue.** Only show SKUs with live stock at the user's dark store
   (minimum 2 units). Unavailable items are hidden, not shown greyed out.
2. **One simple fee.** Replace "₹30 small-cart fee + ₹25 surcharge" with **one flat
   late-night fee**. The level is set by the experiment (₹19 vs ₹29).
3. **Honest ETA upfront.** Show the night ETA on the home screen, not only at checkout.
4. **Night shelf.** A curated top-of-home rail for the categories people actually buy at night
   (snacks, beverages, OTC medicine, baby care, instant meals).

### User stories

- As a late-night shopper, I only see items I can actually get, so I don't build a cart that
  falls apart at checkout.
- As a small-basket shopper, I see one clear fee before I add items, so I'm not surprised at
  checkout.
- As a parent at midnight, I see the ETA before I start shopping, so I can decide quickly.

### Requirements

| # | Requirement | Priority |
|---|---|---|
| R1 | Mode activates 23:00–02:59 local time, based on the dark store's timezone | P0 |
| R2 | Catalogue filter: hide SKUs with live stock under 2 units; refresh stock every 5 min | P0 |
| R3 | Pricing engine supports a time-boxed flat fee that replaces the small-cart fee and surcharge | P0 |
| R4 | Fee shown on home banner and in cart; identical everywhere (no surprise at checkout) | P0 |
| R5 | Night-shelf rail with 4–6 categories, ranked by night demand per city | P1 |
| R6 | Feature flag with per-city and per-arm control; kill switch | P0 |
| R7 | Events: `late_night_mode_shown`, `fee_banner_viewed`, `oos_item_removed` | P0 |

### RICE prioritisation of the options considered

| Option | Reach (carts/mo) | Impact | Confidence | Effort (wks) | RICE |
|---|---|---|---|---|---|
| **Late-Night Mode (in-stock catalogue + flat fee)** | 4,500 | 2 | 80% | 4 | **1,800** |
| Remove late-night surcharge only | 4,500 | 1 | 70% | 1 | 3,150* |
| Substitute suggestions for OOS items | 1,450 | 1 | 50% | 6 | 121 |
| Overnight dark-store restocking | 4,500 | 3 | 60% | 16 | 506 |

\*Cheapest to build, but the data shows stock-outs cut conversion by over a third even when fees are low
(40% vs 63%). Fixing fees alone leaves the bigger retention problem in place. Late-Night Mode
tackles both drivers at once.

---

## 5. Success metrics

**Metric tree**

```
Late-night net revenue
├── Late-night carts        = sessions × add-to-cart rate
├── Cart → order rate       ← PRIMARY METRIC
│   ├── cart → checkout     ← driven by fee share of cart, stock-outs
│   ├── checkout → payment
│   └── payment → order     ← driven by ETA
└── Net revenue per order   = 18% take rate × AOV + delivery fee
```

| Type | Metric | Target |
|---|---|---|
| Primary | Late-night cart → order rate | +4 pp minimum detectable (39% → 43%) |
| Guardrail | Net revenue per late-night cart | Not worse than −5% (non-inferiority) |
| Secondary | Cart → checkout rate | Up |
| Monitor | AOV, items per cart | Expected to dip slightly (smaller catalogue) |
| Long-term | 30-day return rate of new late-night users | Up (measured after launch) |

---

## 6. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Smaller catalogue → smaller baskets → lower revenue | Revenue guardrail; test two fee levels |
| Lower fee doesn't cover night rider cost | ₹29 arm; finance sign-off on unit economics |
| Stock data is stale (item shown but gone) | Show only items with 2+ units; 5-min refresh |
| Novelty effect inflates early results | 6-week test; compare week 1 vs week 6 lift |
| Users time orders around the 11 PM switch | Monitor 22:00–23:00 volume for shifts |

## 7. Rollout plan

1. **Test:** 3-arm A/B test, all cities, 6 weeks.
2. **Ramp:** Delhi NCR and Pune first (highest stock-out rates), then the remaining cities.
3. **Post-launch:** 30/60-day retention read-out on new late-night users; holdback group of 5%.

## 8. Future

- Overnight restocking for the top 50 night SKUs in Delhi NCR and Pune.
- Personalised night shelf ("your usual midnight order").
- Substitutes: "Maggi is out, try Yippee?"
