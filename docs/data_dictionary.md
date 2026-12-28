# Data dictionary

All tables are **simulated** by [`src/generate_data.py`](../src/generate_data.py) and stored as
Parquet in `data/`. QuickBasket is a fictional company. Window: 1 Jul – 28 Sep 2026.

## `users` (25,000 rows)
| Column | Type | Description |
|---|---|---|
| user_id | int | Primary key |
| signup_date | date | First day in the app (spread over the first 60 days) |
| city | text | Bengaluru, Mumbai, Delhi NCR, Hyderabad, Pune, Chennai |
| platform | text | android, ios, web |
| acquisition_channel | text | organic, paid_social, referral, search_ads |

## `sessions` (~158k rows)
| Column | Type | Description |
|---|---|---|
| session_id | int | Primary key |
| user_id | int | FK → users |
| session_start | timestamp | Session start (local time) |
| city, platform | text | Copied from the user |

## `events` (~565k rows): clickstream
| Column | Type | Description |
|---|---|---|
| event_id | int | Primary key |
| session_id, user_id | int | FKs |
| event_name | text | `app_open` → `search` → `add_to_cart` → `view_cart` → `checkout_start` → `payment_attempt` → `order_placed` |
| event_ts | timestamp | When the event fired |

## `carts` (~71k rows): cart snapshot for sessions with add-to-cart
| Column | Type | Description |
|---|---|---|
| session_id, user_id | int | FKs |
| item_count | int | Items added |
| cart_value | float | ₹ value of items added |
| oos_items | int | Items found out of stock at checkout |
| small_cart_fee | int | ₹30 if cart < ₹199, else 0 |
| late_night_fee | int | ₹25 surcharge for 23:00–02:59 |
| eta_minutes_shown | int | Delivery ETA shown to the user |

## `orders` (~42k rows)
| Column | Type | Description |
|---|---|---|
| order_id | int | Primary key |
| session_id, user_id | int | FKs |
| gmv | float | ₹ value of delivered items (out-of-stock items removed) |
| delivery_fee | int | small_cart_fee + late_night_fee |
| order_ts | timestamp | Time of `order_placed` |

## How the simulation works

The behaviour model lives in [`src/simulate.py`](../src/simulate.py). Each step of the funnel is a
probability. Cart → checkout is a logistic function of stock-outs and the fee as a share of cart
value; payment → order depends on ETA. About 22% of users are "night owls" who shop late more
often. Abandoning a late-night cart with a stock-out lowers the chance the user returns. The
analysis rediscovers these effects from the raw tables only, using SQL; it never reads the
simulation's hidden parameters.
