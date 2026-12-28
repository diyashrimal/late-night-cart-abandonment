"""Generate 13 weeks of synthetic product data for QuickBasket.

Outputs (data/*.parquet), shaped like a real product analytics warehouse:
  users     one row per user (signup date, city, platform, channel)
  sessions  one row per app session
  events    clickstream: app_open -> search -> add_to_cart -> view_cart
            -> checkout_start -> payment_attempt -> order_placed
  carts     cart snapshot at checkout time (items, value, fees, OOS, ETA)
  orders    one row per placed order

Run:  python src/generate_data.py
"""
from datetime import datetime, timedelta

import duckdb
import numpy as np
import pandas as pd

from config import (CHANNEL_WEIGHTS, CHANNELS, CITIES, CITY_WEIGHTS, DATA_DIR,
                    END_DATE, N_USERS, NIGHT_OWL_SHARE, PLATFORM_WEIGHTS,
                    PLATFORMS, SEED, SIGNUP_WINDOW_DAYS, START_DATE)
from simulate import sample_hours, simulate_sessions

# Return-visit model: probability the user comes back after a session
P_RETURN_BASE = 0.86
P_RETURN_AFTER_ORDER = +0.04
P_RETURN_AFTER_BAD_LATE_NIGHT = -0.15  # abandoned a late-night cart with OOS items


def build_users(rng):
    signup_offset = rng.integers(0, SIGNUP_WINDOW_DAYS, N_USERS)
    users = pd.DataFrame({
        "user_id": np.arange(1, N_USERS + 1),
        "signup_date": [START_DATE + timedelta(days=int(d)) for d in signup_offset],
        "city": rng.choice(CITIES, N_USERS, p=CITY_WEIGHTS),
        "platform": rng.choice(PLATFORMS, N_USERS, p=PLATFORM_WEIGHTS),
        "acquisition_channel": rng.choice(CHANNELS, N_USERS, p=CHANNEL_WEIGHTS),
    })
    # Latent traits: never exported, the analysis has to infer them
    night_owl = rng.random(N_USERS) < NIGHT_OWL_SHARE
    mean_gap_days = rng.lognormal(mean=np.log(4.0), sigma=0.6, size=N_USERS)
    return users, night_owl, mean_gap_days


def build_sessions(rng, users, night_owl, mean_gap_days):
    """Simulate sessions in 'rounds': every active user has their k-th session."""
    end_ts = datetime.combine(END_DATE, datetime.min.time())
    n = len(users)
    cur_day = np.array([(d - START_DATE).days for d in users["signup_date"]], dtype=float)
    active = np.ones(n, dtype=bool)
    batches = []

    while active.any():
        idx = np.flatnonzero(active)
        hours = sample_hours(rng, night_owl[idx])
        sim = simulate_sessions(
            rng, hours,
            users["city"].to_numpy()[idx],
            users["platform"].to_numpy()[idx],
        )
        day = np.floor(cur_day[idx]).astype(int)
        minute = rng.integers(0, 60, len(idx))
        second = rng.integers(0, 60, len(idx))
        start = (pd.Timestamp(START_DATE)
                 + pd.to_timedelta(day, unit="D")
                 + pd.to_timedelta(hours, unit="h")
                 + pd.to_timedelta(minute, unit="m")
                 + pd.to_timedelta(second, unit="s"))
        batch = pd.DataFrame({"user_id": users["user_id"].to_numpy()[idx],
                              "session_start": start, **sim})
        batches.append(batch[batch["session_start"] < end_ts])

        # Who comes back?
        bad_late = (sim["late_night"] & sim["added_to_cart"]
                    & ~sim["ordered"] & (sim["oos_items"] > 0))
        p_return = (P_RETURN_BASE
                    + P_RETURN_AFTER_ORDER * sim["ordered"]
                    + P_RETURN_AFTER_BAD_LATE_NIGHT * bad_late)
        returns = rng.random(len(idx)) < p_return
        cur_day[idx] += rng.exponential(mean_gap_days[idx]) + 0.1
        still_in_window = cur_day[idx] < (END_DATE - START_DATE).days
        active[idx] = returns & still_in_window

    sessions = pd.concat(batches, ignore_index=True)
    sessions = sessions.sort_values("session_start").reset_index(drop=True)
    sessions.insert(0, "session_id", np.arange(1, len(sessions) + 1))
    return sessions


STAGES = [
    # (event_name, flag column, seconds after previous stage (low, high))
    ("app_open", None, (0, 0)),
    ("search", "browsed", (10, 60)),
    ("add_to_cart", "added_to_cart", (40, 240)),
    ("view_cart", "viewed_cart", (10, 90)),
    ("checkout_start", "checkout_started", (10, 60)),
    ("payment_attempt", "payment_attempted", (15, 90)),
    ("order_placed", "ordered", (5, 40)),
]


def build_events(rng, sessions):
    frames = []
    ts = sessions["session_start"].copy()
    for name, flag, (lo, hi) in STAGES:
        ts = ts + pd.to_timedelta(rng.integers(lo, hi + 1, len(sessions)), unit="s")
        keep = np.ones(len(sessions), bool) if flag is None else sessions[flag].to_numpy()
        frames.append(pd.DataFrame({
            "session_id": sessions["session_id"][keep],
            "user_id": sessions["user_id"][keep],
            "event_name": name,
            "event_ts": ts[keep],
        }))
    events = pd.concat(frames).sort_values(["event_ts", "session_id"]).reset_index(drop=True)
    events.insert(0, "event_id", np.arange(1, len(events) + 1))
    return events


def main():
    rng = np.random.default_rng(SEED)
    users, night_owl, mean_gap_days = build_users(rng)
    sim = build_sessions(rng, users, night_owl, mean_gap_days)
    sim = sim.merge(users[["user_id", "city", "platform"]], on="user_id")

    sessions = sim[["session_id", "user_id", "session_start", "city", "platform"]]
    carts = sim.loc[sim["added_to_cart"], [
        "session_id", "user_id", "items", "cart_value", "oos_items",
        "small_cart_fee", "late_night_fee", "eta_minutes"]].rename(
        columns={"items": "item_count", "eta_minutes": "eta_minutes_shown"})
    orders = sim.loc[sim["ordered"], ["session_id", "user_id", "session_start", "gmv",
                                      "small_cart_fee", "late_night_fee"]].copy()
    orders["delivery_fee"] = orders.pop("small_cart_fee") + orders.pop("late_night_fee")
    orders = orders.rename(columns={"session_start": "order_ts"})
    orders.insert(0, "order_id", np.arange(1, len(orders) + 1))
    events = build_events(rng, sim)
    # order_ts = timestamp of the order_placed event
    placed = events[events["event_name"] == "order_placed"][["session_id", "event_ts"]]
    orders = orders.drop(columns="order_ts").merge(placed, on="session_id").rename(
        columns={"event_ts": "order_ts"})

    DATA_DIR.mkdir(exist_ok=True)
    con = duckdb.connect()
    for name, df in [("users", users), ("sessions", sessions), ("events", events),
                     ("carts", carts), ("orders", orders)]:
        con.register("df", df)
        con.execute(f"COPY df TO '{DATA_DIR / (name + '.parquet')}' (FORMAT PARQUET)")
        con.unregister("df")
        print(f"{name:>9}: {len(df):>9,} rows")


if __name__ == "__main__":
    main()
