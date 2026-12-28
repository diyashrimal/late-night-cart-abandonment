"""Shared constants for the QuickBasket late-night cart study.

QuickBasket is a fictional 10-minute grocery delivery app. Every number here is
a simulation assumption, documented so the analysis is reproducible.
"""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
SQL_DIR = ROOT / "sql"
ASSETS_DIR = ROOT / "assets"
RESULTS_DIR = ROOT / "results"

SEED = 42

# Observation window: 13 weeks of product data
START_DATE = date(2026, 7, 1)
END_DATE = date(2026, 9, 29)  # exclusive
SIGNUP_WINDOW_DAYS = 60       # users sign up in the first 60 days

N_USERS = 25_000

# "Late night" daypart used throughout the project (23:00 - 02:59)
LATE_NIGHT_HOURS = (23, 0, 1, 2)

CITIES = ["Bengaluru", "Mumbai", "Delhi NCR", "Hyderabad", "Pune", "Chennai"]
CITY_WEIGHTS = [0.27, 0.22, 0.21, 0.12, 0.10, 0.08]
# Dark stores in some cities restock worse overnight
CITY_OOS_MULTIPLIER = {"Bengaluru": 1.0, "Mumbai": 0.9, "Delhi NCR": 1.2,
                       "Hyderabad": 1.1, "Pune": 1.3, "Chennai": 1.15}

PLATFORMS = ["android", "ios", "web"]
PLATFORM_WEIGHTS = [0.70, 0.22, 0.08]

CHANNELS = ["organic", "paid_social", "referral", "search_ads"]
CHANNEL_WEIGHTS = [0.40, 0.30, 0.15, 0.15]

# Share of users who are "night owls" (students, shift workers, late-night cravers)
NIGHT_OWL_SHARE = 0.22

# Pricing rules (status quo)
SMALL_CART_THRESHOLD = 199   # INR
SMALL_CART_FEE = 30          # INR, charged below the threshold
LATE_NIGHT_SURCHARGE = 25    # INR, charged 23:00-02:59

# Unit economics assumption used for revenue sizing
TAKE_RATE = 0.18             # platform margin on GMV
