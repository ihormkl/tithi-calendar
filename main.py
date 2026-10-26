import datetime
import os
import pytz
import pandas as pd
import swisseph as swe
from skyfield import almanac
from skyfield.api import wgs84, load

# Set ephemeris path
swe.set_ephe_path('')

# Configuration & Location
LATITUDE = float(os.getenv("LOCATION_LAT", "52.2297"))
LONGITUDE = float(os.getenv("LOCATION_LON", "21.0122"))
TIMEZONE_STR = os.getenv("LOCATION_TZ", "Europe/Warsaw")
LOCAL_TZ = pytz.timezone(TIMEZONE_STR)

# Rule Sets
FAVORABLE_TITHIS = {2, 3, 5, 7, 10, 13, 17, 18, 20, 22, 25, 28}

WEEKDAY_RATINGS = {
    0: {"name": "Monday", "status": "NEUTRAL"},
    1: {"name": "Tuesday", "status": "AVOID"},
    2: {"name": "Wednesday", "status": "IDEAL"},
    3: {"name": "Thursday", "status": "FORBIDDEN"},
    4: {"name": "Friday", "status": "IDEAL"},
    5: {"name": "Saturday", "status": "NEUTRAL"},
    6: {"name": "Sunday", "status": "AVOID"}
}

def get_elongation(jd: float) -> float:
    """Calculate Moon-Sun sidereal elongation in degrees (0-360) using Amanta scheme."""
    swe.set_sid_mode(swe.SIDM_LAHIRI)
    sun_res, _ = swe.calc_ut(jd, swe.SUN, swe.FLG_SIDEREAL)
    moon_res, _ = swe.calc_ut(jd, swe.MOON, swe.FLG_SIDEREAL)
    return (moon_res[0] - sun_res[0]) % 360.0

def dt_to_jd(dt: datetime.datetime) -> float:
    """Convert timezone-aware datetime to Julian Day (UTC)."""
    utc_dt = dt.astimezone(pytz.utc)
    return swe.julday(
        utc_dt.year, utc_dt.month, utc_dt.day,
        utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0
    )

def jd_to_dt(jd: float) -> datetime.datetime:
    """Convert Julian Day to timezone-aware local datetime."""
    year, month, day, hour_float = swe.revjul(jd)
    hours = int(hour_float)
    minutes = int((hour_float - hours) * 60)
    seconds = int((((hour_float - hours) * 60) - minutes) * 60)
    
    utc_dt = datetime.datetime(year, month, day, hours, minutes, seconds, tzinfo=pytz.utc)
    return utc_dt.astimezone(LOCAL_TZ)

def find_tithi_boundary(target_angle: float, start_jd: float, search_forward: bool = True) -> float:
    """Find exact JD when elongation crosses target_angle using binary search."""
    step = (1.0 / 24.0) if search_forward else -(1.0 / 24.0)
    jd = start_jd
    
    while True:
        current_angle = get_elongation(jd)
        diff = (current_angle - target_angle) % 360.0
        if search_forward and diff < 180.0 and diff > 0.1:
            break
        elif not search_forward and (diff > 180.0 or diff < 0.0):
            break
        jd += step

    low_jd, high_jd = (start_jd, jd) if search_forward else (jd, start_jd)
    for _ in range(15):
        mid_jd = (low_jd + high_jd) / 2.0
        mid_angle = get_elongation(mid_jd)
        diff = (mid_angle - target_angle) % 360.0
        if diff < 180.0:
            high_jd = mid_jd
        else:
            low_jd = mid_jd

    return high_jd

def get_sun_events_for_date(date_obj: datetime.date) -> dict:
    """Calculate sunrise and sunset for a given calendar date."""
    ts = load.timescale()
    eph = load('de421.bsp')
    location = wgs84.latlon(LATITUDE, LONGITUDE)

    t0 = ts.utc(date_obj.year, date_obj.month, date_obj.day, 0, 0)
    t1 = ts.utc(date_obj.year, date_obj.month, date_obj.day, 23, 59)

    t, y = almanac.find_discrete(t0, t1, almanac.sunrise_sunset(eph, location))
    
    sunrise_dt = None
    sunset_dt = None

    for time_point, is_sunrise in zip(t, y):
        utc_dt = time_point.astimezone(pytz.utc)
        if is_sunrise == 1:
            sunrise_dt = utc_dt.astimezone(LOCAL_TZ)
        elif is_sunrise == 0:
            sunset_dt = utc_dt.astimezone(LOCAL_TZ)

    return {"sunrise": sunrise_dt, "sunset": sunset_dt}

def generate_tithi_calendar(count_tithis: int = 30, output_filename: str = "hygiene_calendar.csv"):
    """
    Generate Tithi-centric hygiene calendar.
    Numbering follows Amanta scheme (1-30).
    """
    now = datetime.datetime.now(LOCAL_TZ)
    current_jd = dt_to_jd(now)
    
    current_elongation = get_elongation(current_jd)
    start_tithi_num = int(current_elongation // 12) + 1

    start_angle = ((start_tithi_num - 1) * 12.0) % 360.0
    tithi_start_jd = find_tithi_boundary(start_angle, current_jd, search_forward=False)

    records = []
    cursor_jd = tithi_start_jd

    for i in range(count_tithis):
        elong = get_elongation(cursor_jd + 0.001)
        tithi_num = int(elong // 12) + 1
        
        end_angle = (tithi_num * 12.0) % 360.0
        tithi_end_jd = find_tithi_boundary(end_angle, cursor_jd + 0.01, search_forward=True)

        tithi_start_dt = jd_to_dt(cursor_jd)
        tithi_end_dt = jd_to_dt(tithi_end_jd)

        start_date = tithi_start_dt.date()
        end_date = tithi_end_dt.date() + datetime.timedelta(days=1)
        
        matching_sunrise = None
        matching_sunset = None

        check_date = start_date
        while check_date <= end_date:
            sun_events = get_sun_events_for_date(check_date)
            sr = sun_events["sunrise"]
            if sr and (tithi_start_dt <= sr <= tithi_end_dt):
                matching_sunrise = sr
                matching_sunset = sun_events["sunset"]
                break
            check_date += datetime.timedelta(days=1)

        tithi_phase_val = "Shukla" if tithi_num <= 15 else "Krishna"

        row = {
            "tithi_number": tithi_num,
            "tithi_phase": tithi_phase_val,
            "tithi_start": tithi_start_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "tithi_end": tithi_end_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "udaya_sunrise": matching_sunrise.strftime("%Y-%m-%d %H:%M:%S") if matching_sunrise else None,
            "following_sunset": matching_sunset.strftime("%Y-%m-%d %H:%M:%S") if matching_sunset else None,
            "tithi_favorable": (tithi_num in FAVORABLE_TITHIS) if matching_sunrise else None,
            "weekday": WEEKDAY_RATINGS[matching_sunrise.weekday()]["name"] if matching_sunrise else None,
            "weekday_status": WEEKDAY_RATINGS[matching_sunrise.weekday()]["status"] if matching_sunrise else None,
            "overall_rating": None,
            "auspicious_time": None
        }

        if matching_sunrise:
            w_status = row["weekday_status"]
            is_fav = row["tithi_favorable"]
            is_shukla = (tithi_phase_val == "Shukla")

            if w_status == "FORBIDDEN":
                row["overall_rating"] = "FORBIDDEN"
            elif w_status == "AVOID":
                row["overall_rating"] = "AVOID"

            elif w_status == "IDEAL" and is_fav and is_shukla:
                row["overall_rating"] = "PERFECT"
            elif w_status == "IDEAL" and is_fav and not is_shukla:
                row["overall_rating"] = "GOOD"
            elif w_status == "IDEAL" and not is_fav:
                row["overall_rating"] = "ACCEPTABLE"

            elif w_status == "NEUTRAL" and is_fav and is_shukla:
                row["overall_rating"] = "OPTIMAL"
            elif w_status == "NEUTRAL" and is_fav and not is_shukla:
                row["overall_rating"] = "NEUTRAL"
            else:
                row["overall_rating"] = "UNFAVORABLE"

            if row["overall_rating"] in {"PERFECT", "GOOD", "OPTIMAL", "ACCEPTABLE", "NEUTRAL"} and matching_sunset:
                auspicious_start = max(matching_sunrise, tithi_start_dt)
                auspicious_end = min(matching_sunset, tithi_end_dt)
                
                if auspicious_start < auspicious_end:
                    row["auspicious_time"] = f"{auspicious_start.strftime('%H:%M:%S')} - {auspicious_end.strftime('%H:%M:%S')}"

        records.append(row)
        cursor_jd = tithi_end_jd

    df = pd.DataFrame(records)
    df.to_csv(output_filename, index=False, encoding="utf-8")
    print(f"Tithi-centric calendar generated: {output_filename}")

if __name__ == "__main__":
    generate_tithi_calendar(count_tithis=30, output_filename="hygiene_calendar.csv")
