import datetime
import os
import pytz
import swisseph as swe
from skyfield import almanac
from skyfield.api import wgs84, load

# Set ephemeris path (default built-in)
swe.set_ephe_path('')

# Configuration & Location
LATITUDE = float(os.getenv("LOCATION_LAT", "52.2297"))
LONGITUDE = float(os.getenv("LOCATION_LON", "21.0122"))
TIMEZONE_STR = os.getenv("LOCATION_TZ", "Europe/Warsaw")
LOCAL_TZ = pytz.timezone(TIMEZONE_STR)

# Rule Sets
FAVORABLE_TITHIS = {2, 3, 5, 7, 10, 13, 17, 18, 20, 22, 25, 28}
UNFAVORABLE_TITHIS = {1, 4, 6, 8, 9, 14, 15, 16, 19, 21, 23, 24, 29, 30}

WEEKDAY_RATINGS = {
    0: {"name": "Monday", "status": "NEUTRAL", "notes": "Acceptable for adults, avoid for children hair cuts"},
    1: {"name": "Tuesday", "status": "AVOID", "notes": "Mars energy, requires strong Tithi to compensate"},
    2: {"name": "Wednesday", "status": "IDEAL", "notes": "Mercury energy, intelligence, wealth"},
    3: {"name": "Thursday", "status": "FORBIDDEN", "notes": "Jupiter energy, loss of luck/finances"},
    4: {"name": "Friday", "status": "IDEAL", "notes": "Venus energy, beauty and prosperity"},
    5: {"name": "Saturday", "status": "NEUTRAL", "notes": "Saturn energy, requires good Tithi"},
    6: {"name": "Sunday", "status": "AVOID", "notes": "Sun energy, reduces Ojas/vitality"}
}

def get_sunrise_time(date_obj: datetime.date) -> datetime.datetime:
    """Calculate exact sunrise time for given location and date."""
    ts = load.timescale()
    eph = load('de421.bsp')
    location = wgs84.latlon(LATITUDE, LONGITUDE)

    t0 = ts.utc(date_obj.year, date_obj.month, date_obj.day, 0, 0)
    t1 = ts.utc(date_obj.year, date_obj.month, date_obj.day, 23, 59)

    t, y = almanac.find_discrete(t0, t1, almanac.sunrise_sunset(eph, location))
    
    for time_point, is_sunrise in zip(t, y):
        if is_sunrise:  # 1 indicates sunrise
            utc_dt = time_point.astimezone(pytz.utc)
            return utc_dt.astimezone(LOCAL_TZ)
            
    raise ValueError(f"Sunrise not found for date: {date_obj}")

def calculate_tithi(dt: datetime.datetime) -> dict:
    """Calculate Tithi number (1-30) at specific datetime."""
    utc_dt = dt.astimezone(pytz.utc)
    
    # Convert UTC datetime to Julian Day
    julian_day = swe.julday(
        utc_dt.year, utc_dt.month, utc_dt.day,
        utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    )

    # Calculate Tropical/Sidereal longitudes using Lahiri Ayanamsa
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    
    sun_res, _ = swe.calc_ut(julian_day, swe.SUN, swe.FLG_SIDEREAL)
    moon_res, _ = swe.calc_ut(julian_day, swe.MOON, swe.FLG_SIDEREAL)

    sun_lon = sun_res[0]
    moon_lon = moon_res[0]

    # Calculate elongation
    diff = (moon_lon - sun_lon) % 360.0
    tithi_num = int(diff // 12) + 1  # 1 to 30

    return {
        "tithi_number": tithi_num,
        "is_favorable": tithi_num in FAVORABLE_TITHIS,
        "phase": "Shukla" if tithi_num <= 15 else "Krishna"
    }

def evaluate_day(target_date: datetime.date) -> dict:
    """Evaluate suitability for hygiene procedures based on Udaya Tithi and Weekday."""
    sunrise_dt = get_sunrise_time(target_date)
    tithi_info = calculate_tithi(sunrise_dt)
    weekday_idx = target_date.weekday()
    weekday_info = WEEKDAY_RATINGS[weekday_idx]

    # Overall recommendation logic
    if weekday_info["status"] == "FORBIDDEN":
        overall = "NOT_RECOMMENDED"
    elif weekday_info["status"] == "IDEAL" and tithi_info["is_favorable"]:
        overall = "PERFECT"
    elif tithi_info["is_favorable"]:
        overall = "GOOD"
    else:
        overall = "NEUTRAL_OR_AVOID"

    return {
        "date": target_date.strftime("%Y-%m-%d"),
        "sunrise": sunrise_dt.strftime("%H:%M"),
        "weekday": weekday_info["name"],
        "weekday_status": weekday_info["status"],
        "udaya_tithi": tithi_info["tithi_number"],
        "tithi_phase": tithi_info["phase"],
        "tithi_favorable": tithi_info["is_favorable"],
        "overall_rating": overall
    }

if __name__ == "__main__":
    today = datetime.date.today()
    print(f"=== Hygiene Panchang Evaluation for Warsaw ===")
    for i in range(7):
        eval_date = today + datetime.timedelta(days=i)
        result = evaluate_day(eval_date)
        print(result)

