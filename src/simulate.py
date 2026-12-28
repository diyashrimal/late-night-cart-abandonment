"""Behavioural model of one shopping session, shared by the data generator
and the A/B test simulator.

The hidden "truth" the analysis has to rediscover:
  * Late-night users have HIGHER intent (add-to-cart rate is higher) ...
  * ... but their carts are small, so they pay a small-cart fee plus a
    late-night surcharge, and dark stores are poorly restocked overnight,
    so items go out of stock.
  * Fees relative to cart value and out-of-stock items drive users to
    abandon at the cart; long ETAs cause drop-off at payment.
  * A bad late-night experience (cart abandoned with an out-of-stock item)
    makes the user less likely to come back.
"""
from dataclasses import dataclass, replace

import numpy as np

from config import (CITIES, CITY_OOS_MULTIPLIER, LATE_NIGHT_HOURS,
                    LATE_NIGHT_SURCHARGE, SMALL_CART_FEE, SMALL_CART_THRESHOLD)


@dataclass(frozen=True)
class FunnelParams:
    p_browse: float = 0.85
    p_atc_day: float = 0.50
    p_atc_late: float = 0.62
    items_lambda_day: float = 2.8
    items_lambda_late: float = 0.9
    p_oos_day: float = 0.04
    p_oos_late: float = 0.18
    p_view_cart: float = 0.92
    checkout_base_logit: float = 1.9
    checkout_oos_coef: float = -1.4
    checkout_extra_oos_coef: float = -0.35
    checkout_fee_ratio_coef: float = -3.0
    p_payment_attempt: float = 0.96
    order_base_logit: float = 2.6
    order_eta_coef: float = -0.08
    # Pricing levers (None = status quo pricing rules from config)
    late_night_flat_fee: object = None


STATUS_QUO = FunnelParams()

# Treatment for the experiment: "Late-Night Mode"
#   - catalogue limited to items with live stock (OOS risk halves; stock sync lags)
#   - small-cart fee + surcharge replaced by one flat ₹19 fee
#   - smaller catalogue means slightly fewer items per cart (guardrail!)
LATE_NIGHT_MODE = replace(
    STATUS_QUO,
    p_oos_late=STATUS_QUO.p_oos_late * 0.5,
    items_lambda_late=STATUS_QUO.items_lambda_late * 0.9,
    late_night_flat_fee=19,
)
# Same experience, but a ₹29 flat fee: tests the conversion vs. fee-revenue trade-off
LATE_NIGHT_MODE_29 = replace(LATE_NIGHT_MODE, late_night_flat_fee=29)


def is_late_night(hours):
    return np.isin(hours, LATE_NIGHT_HOURS)


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def simulate_sessions(rng, hours, cities, platforms, params=STATUS_QUO):
    """Simulate the funnel for a batch of sessions.

    hours: int array (0-23); cities/platforms: string arrays.
    Returns a dict of numpy arrays, one entry per session.
    """
    n = len(hours)
    late = is_late_night(hours)
    peak = np.isin(hours, (12, 13, 19, 20, 21))

    browsed = rng.random(n) < params.p_browse

    p_atc = np.where(late, params.p_atc_late, params.p_atc_day)
    p_atc = p_atc + np.where(platforms == "ios", 0.03, 0.0)
    added = browsed & (rng.random(n) < p_atc)

    lam = np.where(late, params.items_lambda_late, params.items_lambda_day)
    items = np.where(added, 1 + rng.poisson(lam), 0)

    # Cart value: sum of lognormal item prices (median ~₹74)
    max_items = int(items.max()) if n else 0
    prices = rng.lognormal(mean=4.3, sigma=0.6, size=(n, max(max_items, 1)))
    mask = np.arange(max(max_items, 1))[None, :] < items[:, None]
    cart_value = np.round((prices * mask).sum(axis=1), 0)

    city_mult = np.vectorize(CITY_OOS_MULTIPLIER.get)(cities) if n else np.array([])
    p_oos = np.where(late, params.p_oos_late, params.p_oos_day) * city_mult
    oos_items = rng.binomial(items, np.clip(p_oos, 0, 1))

    if params.late_night_flat_fee is None:
        small_cart_fee = np.where(cart_value < SMALL_CART_THRESHOLD, SMALL_CART_FEE, 0)
        surcharge = np.where(late, LATE_NIGHT_SURCHARGE, 0)
    else:
        small_cart_fee = np.where(late, 0,
                                  np.where(cart_value < SMALL_CART_THRESHOLD, SMALL_CART_FEE, 0))
        surcharge = np.where(late, params.late_night_flat_fee, 0)
    small_cart_fee = np.where(added, small_cart_fee, 0)
    surcharge = np.where(added, surcharge, 0)
    fees = small_cart_fee + surcharge

    eta = np.where(late, rng.normal(22, 5, n),
                   np.where(peak, rng.normal(15, 3, n), rng.normal(12, 3, n)))
    eta = np.where(added, np.clip(np.round(eta), 8, 45), 0).astype(int)

    viewed_cart = added & (rng.random(n) < params.p_view_cart)

    fee_ratio = np.minimum(fees / np.maximum(cart_value, 1), 1.0)
    logit = (params.checkout_base_logit
             + params.checkout_oos_coef * (oos_items > 0)
             + params.checkout_extra_oos_coef * np.maximum(oos_items - 1, 0)
             + params.checkout_fee_ratio_coef * fee_ratio)
    checkout = viewed_cart & (rng.random(n) < _sigmoid(logit))

    payment = checkout & (rng.random(n) < params.p_payment_attempt)

    order_logit = params.order_base_logit + params.order_eta_coef * (eta - 12)
    ordered = payment & (rng.random(n) < _sigmoid(order_logit))

    # Out-of-stock items are dropped from the final order
    avg_price = cart_value / np.maximum(items, 1)
    gmv = np.where(ordered, np.round(cart_value - oos_items * avg_price, 0), 0)

    return {
        "late_night": late,
        "browsed": browsed,
        "added_to_cart": added,
        "viewed_cart": viewed_cart,
        "checkout_started": checkout,
        "payment_attempted": payment,
        "ordered": ordered,
        "items": items,
        "cart_value": cart_value,
        "oos_items": oos_items,
        "small_cart_fee": small_cart_fee,
        "late_night_fee": surcharge,
        "eta_minutes": eta,
        "gmv": gmv,
    }


def sample_hours(rng, night_owl):
    """Hour of day for each session, depending on whether the user is a night owl."""
    day_profile = np.array([
        2.0, 1.2, 0.7, 0.3, 0.2, 0.3, 1.0, 2.5, 4.0, 4.5, 4.5, 5.0,   # 00-11
        7.0, 7.0, 5.0, 4.0, 4.5, 5.5, 7.0, 9.0, 9.5, 8.5, 6.0, 3.5,   # 12-23
    ])
    late_mask = is_late_night(np.arange(24))
    day_p = day_profile / day_profile.sum()
    owl_profile = day_profile.copy()
    # Night owls: ~50% of sessions fall in the late-night window
    owl_profile[late_mask] *= (0.5 / (1 - 0.5)) * (day_profile[~late_mask].sum()
                                                    / day_profile[late_mask].sum())
    owl_p = owl_profile / owl_profile.sum()

    hours = np.where(
        night_owl,
        rng.choice(24, size=len(night_owl), p=owl_p),
        rng.choice(24, size=len(night_owl), p=day_p),
    )
    return hours


__all__ = ["FunnelParams", "STATUS_QUO", "LATE_NIGHT_MODE", "LATE_NIGHT_MODE_29", "simulate_sessions",
           "sample_hours", "is_late_night", "CITIES"]
