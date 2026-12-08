"""
Shared spatial & meteorological physics feature builder for EcoPulse (Exp 2b, 25 features).
Used identically by `train_model.py` and `data/grid.py` to guarantee zero train-inference skew.
"""
import logging
import numpy as np
from typing import Dict, Any

logger = logging.getLogger("ecopulse.spatial_features")

DELHI_URBAN_CENTER_LAT = 28.628
DELHI_URBAN_CENTER_LON = 77.220

SPATIAL_FEATURE_COLS = [
    "aod", "blh", "wind_speed", "temperature", "humidity",
    "pressure", "solar_radiation", "wind_u", "wind_v",
    "sin_hour", "cos_hour", "sin_month", "cos_month",
    "latitude", "longitude", "is_winter",
    "aod_div_blh", "aod_x_blh", "ventilation_idx",
    "rh_x_temp", "aod_x_rh", "sin_doy", "cos_doy",
    "day_of_week", "dist_center_km",
]

AOD_DEPENDENT_COLS = {"aod", "aod_div_blh", "aod_x_blh", "aod_x_rh"}
GAPFILL_FEATURE_COLS = [c for c in SPATIAL_FEATURE_COLS if c not in AOD_DEPENDENT_COLS]


def audit_operational_inputs(aod: Any = None, blh: Any = None, check_aod: bool = True, check_blh: bool = True) -> Dict[str, Any]:
    """
    Validates live/gridded NWP AOD and BLH inputs and flags clipping or missingness
    as explicit operational data-quality events instead of silently altering values.
    """
    events = []
    aod_missing = bool(check_aod and (aod is None or (isinstance(aod, (float, np.floating)) and np.isnan(aod))))
    blh_missing = bool(check_blh and (blh is None or (isinstance(blh, (float, np.floating)) and np.isnan(blh))))

    if not check_aod:
        aod_used = 0.45 if aod is None else float(np.clip(float(aod), 0.05, 4.50))
    elif aod_missing:
        aod_used = 0.45
        events.append("aod_missing_gapfill_or_default")
        logger.warning("Operational DQ event: missing AOD input; gap-fill / default fallback required.")
    else:
        raw_aod = float(aod)
        aod_used = float(np.clip(raw_aod, 0.05, 4.50))
        if raw_aod < 0.05 or raw_aod > 4.50:
            events.append(f"aod_clipped:{raw_aod:.3f}->{aod_used:.3f}")
            logger.warning("Operational DQ event: live AOD %.3f clipped to [0.05, 4.50] -> %.3f", raw_aod, aod_used)

    if not check_blh:
        blh_used = 185.0 if blh is None else float(np.clip(float(blh), 25.0, 3500.0))
    elif blh_missing:
        blh_used = 185.0
        events.append("blh_missing_fallback_185m")
        logger.warning("Operational DQ event: missing BLH input; falling back to 185.0 m.")
    else:
        raw_blh = float(blh)
        blh_used = float(np.clip(raw_blh, 25.0, 3500.0))
        if raw_blh < 25.0 or raw_blh > 3500.0:
            events.append(f"blh_clipped:{raw_blh:.1f}m->{blh_used:.1f}m")
            logger.warning("Operational DQ event: live BLH %.1f m clipped to [25, 3500] -> %.1f m", raw_blh, blh_used)

    return {
        "aod_used": aod_used,
        "blh_used": blh_used,
        "aod_missing": aod_missing,
        "blh_missing": blh_missing,
        "blh_clipped": any(e.startswith("blh_clipped:") for e in events),
        "aod_clipped": any(e.startswith("aod_clipped:") for e in events),
        "dq_events": events,
    }


def compute_spatial_physics_dict(
    aod: Any,
    blh: Any,
    wind_speed: Any,
    temperature: Any,
    humidity: Any,
    pressure: Any,
    solar_radiation: Any,
    wind_u: Any,
    wind_v: Any,
    sin_hour: Any,
    cos_hour: Any,
    sin_month: Any,
    cos_month: Any,
    latitude: Any,
    longitude: Any,
    is_winter: Any,
    day_of_year: Any,
    day_of_week: Any,
) -> Dict[str, np.ndarray]:
    """Computes harmonized + physically engineered arrays matching `train_model.py` exactly."""
    aod_c = np.clip(np.asarray(aod, dtype=np.float32), 0.05, 4.50)
    blh_c = np.clip(np.asarray(blh, dtype=np.float32), 25.0, 3500.0)
    ws = np.asarray(wind_speed, dtype=np.float32)
    temp = np.asarray(temperature, dtype=np.float32)
    rh = np.asarray(humidity, dtype=np.float32)
    lat = np.asarray(latitude, dtype=np.float32)
    lon = np.asarray(longitude, dtype=np.float32)
    doy = np.asarray(day_of_year, dtype=np.float32)
    dow = np.asarray(day_of_week, dtype=np.float32)

    blh_km = np.maximum(blh_c, 25.0) / 1000.0
    dlat_c = (lat - DELHI_URBAN_CENTER_LAT) * 111.0
    dlon_c = (lon - DELHI_URBAN_CENTER_LON) * 111.0 * np.cos(np.radians(DELHI_URBAN_CENTER_LAT))

    return {
        "aod": aod_c,
        "blh": blh_c,
        "wind_speed": ws,
        "temperature": temp,
        "humidity": rh,
        "pressure": np.asarray(pressure, dtype=np.float32),
        "solar_radiation": np.asarray(solar_radiation, dtype=np.float32),
        "wind_u": np.asarray(wind_u, dtype=np.float32),
        "wind_v": np.asarray(wind_v, dtype=np.float32),
        "sin_hour": np.asarray(sin_hour, dtype=np.float32),
        "cos_hour": np.asarray(cos_hour, dtype=np.float32),
        "sin_month": np.asarray(sin_month, dtype=np.float32),
        "cos_month": np.asarray(cos_month, dtype=np.float32),
        "latitude": lat,
        "longitude": lon,
        "is_winter": np.asarray(is_winter, dtype=np.float32),
        "aod_div_blh": (aod_c / blh_km).astype(np.float32),
        "aod_x_blh": (aod_c * blh_km).astype(np.float32),
        "ventilation_idx": (blh_c * ws).astype(np.float32),
        "rh_x_temp": (rh * temp).astype(np.float32),
        "aod_x_rh": (aod_c * rh / 100.0).astype(np.float32),
        "sin_doy": np.sin(2.0 * np.pi * doy / 365.25).astype(np.float32),
        "cos_doy": np.cos(2.0 * np.pi * doy / 365.25).astype(np.float32),
        "day_of_week": dow,
        "dist_center_km": np.sqrt(dlat_c ** 2 + dlon_c ** 2).astype(np.float32),
    }


def build_single_feature_row(**kwargs) -> tuple:
    """Returns (fusion_row_25, gapfill_row_21) matching trained feature ordering cleanly with DQ check."""
    dq = audit_operational_inputs(aod=kwargs.get("aod"), blh=kwargs.get("blh"))
    clean_kw = dict(kwargs)
    clean_kw["aod"] = dq["aod_used"]
    clean_kw["blh"] = dq["blh_used"]
    d = compute_spatial_physics_dict(**clean_kw)
    return (
        [float(d[c]) for c in SPATIAL_FEATURE_COLS],
        [float(d[c]) for c in GAPFILL_FEATURE_COLS],
    )
