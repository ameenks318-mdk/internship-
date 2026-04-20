"""
Malayalam panchangam generator for a date range.

Google Colab usage:
    !pip -q install pyswisseph
    !python malayalam_panchangam.py --start 2026-04-20 --days 7
"""

from __future__ import annotations

import argparse
import importlib
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
swe = None

# Malayalam months are aligned with sidereal solar signs used in Kerala.
MALAYALAM_MONTHS_BY_SIGN = {
    0: "Medam",
    1: "Edavam",
    2: "Mithunam",
    3: "Karkidakam",
    4: "Chingam",
    5: "Kanni",
    6: "Thulam",
    7: "Vrischikam",
    8: "Dhanu",
    9: "Makaram",
    10: "Kumbham",
    11: "Meenam",
}

VARA_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

TITHI_NAMES = [
    "Prathama",
    "Dwitiya",
    "Tritiya",
    "Chaturthi",
    "Panchami",
    "Shashti",
    "Saptami",
    "Ashtami",
    "Navami",
    "Dashami",
    "Ekadashi",
    "Dwadashi",
    "Trayodashi",
    "Chaturdashi",
    "Pournami/Amavasya",
]

NAKSHATRA_NAMES = [
    "Ashwini",
    "Bharani",
    "Krittika",
    "Rohini",
    "Mrigashirsha",
    "Ardra",
    "Punarvasu",
    "Pushya",
    "Ashlesha",
    "Magha",
    "Purva Phalguni",
    "Uttara Phalguni",
    "Hasta",
    "Chitra",
    "Swati",
    "Vishakha",
    "Anuradha",
    "Jyeshtha",
    "Mula",
    "Purva Ashadha",
    "Uttara Ashadha",
    "Shravana",
    "Dhanishta",
    "Shatabhisha",
    "Purva Bhadrapada",
    "Uttara Bhadrapada",
    "Revati",
]


@dataclass
class PanchangamRow:
    day: date
    masam: str
    masam_day: int
    tithi: str
    vara: str
    nakshatra: str


def setup_swisseph() -> None:
    """Load Swiss Ephemeris and use Lahiri ayanamsha sidereal mode."""
    global swe
    swe = importlib.import_module("swisseph")
    swe.set_sid_mode(swe.SIDM_LAHIRI)


def datetime_to_julian_day(dt_utc: datetime) -> float:
    year, month, day = dt_utc.year, dt_utc.month, dt_utc.day
    hour = dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0
    return swe.julday(year, month, day, hour)


def sun_sidereal_longitude(jd_ut: float) -> float:
    return swe.calc_ut(jd_ut, swe.SUN, swe.FLG_SIDEREAL)[0][0] % 360.0


def moon_sidereal_longitude(jd_ut: float) -> float:
    return swe.calc_ut(jd_ut, swe.MOON, swe.FLG_SIDEREAL)[0][0] % 360.0


def moon_tropical_longitude(jd_ut: float) -> float:
    return swe.calc_ut(jd_ut, swe.MOON, swe.FLG_SWIEPH)[0][0] % 360.0


def solar_sign_index(jd_ut: float) -> int:
    return int(sun_sidereal_longitude(jd_ut) // 30.0)


def _binary_search_ingress(jd_left: float, jd_right: float, target_deg: float) -> float:
    """Find when sun sidereal longitude crosses target_deg within [jd_left, jd_right]."""

    def diff(jd: float) -> float:
        return (sun_sidereal_longitude(jd) - target_deg + 540.0) % 360.0 - 180.0

    for _ in range(60):
        mid = (jd_left + jd_right) / 2.0
        if diff(mid) < 0:
            jd_left = mid
        else:
            jd_right = mid
    return (jd_left + jd_right) / 2.0


def find_last_sankranti(jd_ut: float, sign_idx: int) -> float:
    """Find latest ingress into the current sign before jd_ut."""
    jd_curr = jd_ut
    if solar_sign_index(jd_curr) != sign_idx:
        raise ValueError("Provided sign_idx does not match sun sign at jd_ut")

    jd_prev = jd_curr - 1.0
    while solar_sign_index(jd_prev) == sign_idx:
        jd_prev -= 1.0

    target_deg = sign_idx * 30.0
    return _binary_search_ingress(jd_prev, jd_curr, target_deg)


def tithi_name(jd_ut: float) -> str:
    moon = moon_tropical_longitude(jd_ut)
    sun = swe.calc_ut(jd_ut, swe.SUN, swe.FLG_SWIEPH)[0][0] % 360.0
    angle = (moon - sun) % 360.0
    tithi_num = int(angle // 12.0) + 1
    paksha = "Shukla" if tithi_num <= 15 else "Krishna"
    index = (tithi_num - 1) % 15
    return f"{paksha} {TITHI_NAMES[index]} ({tithi_num})"


def nakshatra_name(jd_ut: float) -> str:
    moon_sid = moon_sidereal_longitude(jd_ut)
    nak_index = int(moon_sid // (360.0 / 27.0))
    return f"{NAKSHATRA_NAMES[nak_index]} ({nak_index + 1})"


def malayalam_month_and_day(day_ist: date) -> tuple[str, int]:
    local_noon = datetime.combine(day_ist, time(12, 0), tzinfo=IST)
    jd_noon = datetime_to_julian_day(local_noon.astimezone(timezone.utc))

    sign_idx = solar_sign_index(jd_noon)
    month_name = MALAYALAM_MONTHS_BY_SIGN[sign_idx]
    last_sankranti_jd = find_last_sankranti(jd_noon, sign_idx)

    # Compute Malayalam day based on local date difference from sankranti date.
    y, m, d, h = swe.revjul(last_sankranti_jd)
    sankranti_dt_utc = datetime(int(y), int(m), int(d), tzinfo=timezone.utc) + timedelta(hours=h)
    sankranti_date_ist = sankranti_dt_utc.astimezone(IST).date()
    masam_day = (day_ist - sankranti_date_ist).days + 1

    return month_name, masam_day


def build_panchangam(start_day: date, num_days: int) -> Iterable[PanchangamRow]:
    for offset in range(num_days):
        day_ist = start_day + timedelta(days=offset)
        local_noon = datetime.combine(day_ist, time(12, 0), tzinfo=IST)
        jd_noon = datetime_to_julian_day(local_noon.astimezone(timezone.utc))

        month_name, masam_day = malayalam_month_and_day(day_ist)
        yield PanchangamRow(
            day=day_ist,
            masam=month_name,
            masam_day=masam_day,
            tithi=tithi_name(jd_noon),
            vara=VARA_NAMES[day_ist.weekday()],
            nakshatra=nakshatra_name(jd_noon),
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Print Malayalam masam/day, tithi, vara, and nakshatra for a date range"
    )
    parser.add_argument("--start", required=True, help="Start date in YYYY-MM-DD (IST)")
    parser.add_argument("--days", type=int, required=True, help="Number of days to print")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    start = date.fromisoformat(args.start)
    if args.days <= 0:
        raise ValueError("--days must be a positive integer")

    setup_swisseph()

    print("Date       | Masam      | Masam Day | Tithi                     | Vara      | Nakshatra")
    print("-" * 95)
    for row in build_panchangam(start, args.days):
        print(
            f"{row.day.isoformat()} | {row.masam:<10} | {row.masam_day:>9} | "
            f"{row.tithi:<25} | {row.vara:<9} | {row.nakshatra}"
        )


if __name__ == "__main__":
    main()
