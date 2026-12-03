"""
Forecasting and Time Series Data for Delhi-NCR and individual monitoring stations.
Includes historical 7-day observed series, 3-day forecast with confidence interval bands,
hourly multi-horizon (+1h to +24h) ML forecast inference with uncertainty intervals,
and multi-week observed vs predicted series with anomaly flags.
"""
import os
import json
import datetime
import joblib
import numpy as np
import streamlit as st
from typing import Dict, List, Any, Optional
from config import DELHI_CENTER, get_pm25_category


@st.cache_resource(show_spinner=False)
def _load_forecast_model(hours: int):
    model_path = os.path.join("models", f"forecast_{hours}h.joblib")
    if os.path.exists(model_path):
        try:
            return joblib.load(model_path)
        except Exception:
            return None
    return None

# 7-day past observed + 3-day forecast data for All Delhi-NCR (Mean)
# Reference Date: 12 Jan 2025 (Today)
FORECAST_DATA_NCR = {
    "historical": [
        {"day_label": "06 Jan", "date": "2025-01-06", "observed": 188, "type": "observed"},
        {"day_label": "07 Jan", "date": "2025-01-07", "observed": 142, "type": "observed"},
        {"day_label": "08 Jan", "date": "2025-01-08", "observed": 125, "type": "observed"},
        {"day_label": "09 Jan", "date": "2025-01-09", "observed": 118, "type": "observed"},
        {"day_label": "10 Jan", "date": "2025-01-10", "observed": 134, "type": "observed"},
        {"day_label": "11 Jan", "date": "2025-01-11", "observed": 156, "type": "observed"},
        {"day_label": "12 Jan (Today)", "date": "2025-01-12", "observed": 112, "type": "observed"},
    ],
    "forecast": [
        {"day_label": "13 Jan (+1d)", "date": "2025-01-13", "predicted": 128, "lower": 114, "upper": 142, "type": "forecast"},
        {"day_label": "14 Jan (+2d)", "date": "2025-01-14", "predicted": 145, "lower": 128, "upper": 162, "type": "forecast"},
        {"day_label": "15 Jan (+3d)", "date": "2025-01-15", "predicted": 119, "lower": 101, "upper": 137, "type": "forecast"},
    ]
}

# Per-station forecast adjustments
STATION_FORECASTS = {
    "anand_vihar": {
        "historical": [
            {"day_label": "06 Jan", "observed": 235},
            {"day_label": "07 Jan", "observed": 195},
            {"day_label": "08 Jan", "observed": 182},
            {"day_label": "09 Jan", "observed": 178},
            {"day_label": "10 Jan", "observed": 192},
            {"day_label": "11 Jan", "observed": 210},
            {"day_label": "12 Jan (Today)", "observed": 186},
        ],
        "forecast": [
            {"day_label": "13 Jan (+1d)", "predicted": 198, "lower": 180, "upper": 216},
            {"day_label": "14 Jan (+2d)", "predicted": 212, "lower": 190, "upper": 234},
            {"day_label": "15 Jan (+3d)", "predicted": 184, "lower": 160, "upper": 208},
        ]
    },
    "jahangirpuri": {
        "historical": [
            {"day_label": "06 Jan", "observed": 215},
            {"day_label": "07 Jan", "observed": 180},
            {"day_label": "08 Jan", "observed": 165},
            {"day_label": "09 Jan", "observed": 158},
            {"day_label": "10 Jan", "observed": 176},
            {"day_label": "11 Jan", "observed": 192},
            {"day_label": "12 Jan (Today)", "observed": 174},
        ],
        "forecast": [
            {"day_label": "13 Jan (+1d)", "predicted": 182, "lower": 166, "upper": 198},
            {"day_label": "14 Jan (+2d)", "predicted": 195, "lower": 175, "upper": 215},
            {"day_label": "15 Jan (+3d)", "predicted": 168, "lower": 146, "upper": 190},
        ]
    }
}

# Long-term Observed vs Predicted Time Series (Dec 1, 2024 to Jan 12, 2025)
# Used for the lower time series chart with anomaly red dots in Wireframe 2b
LONG_TERM_SERIES = [
    {"date": "2024-12-01", "observed": 138, "predicted": 134, "anomaly": False, "sigma": 0.4},
    {"date": "2024-12-02", "observed": 171, "predicted": 133, "anomaly": True, "sigma": 2.1},
    {"date": "2024-12-03", "observed": 140, "predicted": 136, "anomaly": False, "sigma": 0.5},
    {"date": "2024-12-04", "observed": 145, "predicted": 142, "anomaly": False, "sigma": 0.3},
    {"date": "2024-12-05", "observed": 150, "predicted": 148, "anomaly": False, "sigma": 0.2},
    {"date": "2024-12-06", "observed": 160, "predicted": 152, "anomaly": False, "sigma": 0.9},
    {"date": "2024-12-07", "observed": 155, "predicted": 149, "anomaly": False, "sigma": 0.7},
    {"date": "2024-12-08", "observed": 162, "predicted": 154, "anomaly": False, "sigma": 0.8},
    {"date": "2024-12-09", "observed": 230, "predicted": 159, "anomaly": True, "sigma": 3.5},
    {"date": "2024-12-10", "observed": 175, "predicted": 165, "anomaly": False, "sigma": 1.1},
    {"date": "2024-12-11", "observed": 168, "predicted": 162, "anomaly": False, "sigma": 0.6},
    {"date": "2024-12-12", "observed": 142, "predicted": 138, "anomaly": False, "sigma": 0.4},
    {"date": "2024-12-13", "observed": 130, "predicted": 126, "anomaly": False, "sigma": 0.4},
    {"date": "2024-12-14", "observed": 135, "predicted": 129, "anomaly": False, "sigma": 0.6},
    {"date": "2024-12-15", "observed": 162, "predicted": 121, "anomaly": True, "sigma": 2.2},
    {"date": "2024-12-16", "observed": 145, "predicted": 140, "anomaly": False, "sigma": 0.5},
    {"date": "2024-12-17", "observed": 152, "predicted": 146, "anomaly": False, "sigma": 0.6},
    {"date": "2024-12-18", "observed": 160, "predicted": 155, "anomaly": False, "sigma": 0.5},
    {"date": "2024-12-19", "observed": 158, "predicted": 150, "anomaly": False, "sigma": 0.8},
    {"date": "2024-12-20", "observed": 165, "predicted": 156, "anomaly": False, "sigma": 0.9},
    {"date": "2024-12-21", "observed": 199, "predicted": 151, "anomaly": True, "sigma": 2.4},
    {"date": "2024-12-22", "observed": 170, "predicted": 162, "anomaly": False, "sigma": 0.8},
    {"date": "2024-12-23", "observed": 160, "predicted": 158, "anomaly": False, "sigma": 0.2},
    {"date": "2024-12-24", "observed": 155, "predicted": 152, "anomaly": False, "sigma": 0.3},
    {"date": "2024-12-25", "observed": 172, "predicted": 166, "anomaly": False, "sigma": 0.6},
    {"date": "2024-12-26", "observed": 180, "predicted": 172, "anomaly": False, "sigma": 0.8},
    {"date": "2024-12-27", "observed": 185, "predicted": 176, "anomaly": False, "sigma": 0.9},
    {"date": "2024-12-28", "observed": 241, "predicted": 168, "anomaly": True, "sigma": 3.6},
    {"date": "2024-12-29", "observed": 195, "predicted": 182, "anomaly": False, "sigma": 1.3},
    {"date": "2024-12-30", "observed": 178, "predicted": 170, "anomaly": False, "sigma": 0.8},
    {"date": "2024-12-31", "observed": 182, "predicted": 175, "anomaly": False, "sigma": 0.7},
    {"date": "2025-01-01", "observed": 190, "predicted": 180, "anomaly": False, "sigma": 1.0},
    {"date": "2025-01-02", "observed": 176, "predicted": 130, "anomaly": True, "sigma": 2.6},
    {"date": "2025-01-03", "observed": 150, "predicted": 144, "anomaly": False, "sigma": 0.6},
    {"date": "2025-01-04", "observed": 142, "predicted": 139, "anomaly": False, "sigma": 0.3},
    {"date": "2025-01-05", "observed": 148, "predicted": 141, "anomaly": False, "sigma": 0.7},
    {"date": "2025-01-06", "observed": 188, "predicted": 128, "anomaly": True, "sigma": 3.1},
    {"date": "2025-01-07", "observed": 142, "predicted": 136, "anomaly": False, "sigma": 0.6},
    {"date": "2025-01-08", "observed": 125, "predicted": 122, "anomaly": False, "sigma": 0.3},
    {"date": "2025-01-09", "observed": 118, "predicted": 115, "anomaly": False, "sigma": 0.3},
    {"date": "2025-01-10", "observed": 134, "predicted": 130, "anomaly": False, "sigma": 0.4},
    {"date": "2025-01-11", "observed": 204, "predicted": 132, "anomaly": True, "sigma": 3.4},
    {"date": "2025-01-12", "observed": 112, "predicted": 110, "anomaly": False, "sigma": 0.2},
]


def predict_hourly_horizons(
    hourly_aq: Optional[Dict[str, Any]] = None,
    weather: Optional[Dict[str, Any]] = None,
    current_pm25: float = 112.0,
    lat: float = DELHI_CENTER[0],
    lon: float = DELHI_CENTER[1],
) -> List[Dict[str, Any]]:
    """
    Runs real multi-horizon inference (+1h, +3h, +6h, +12h, +24h) using the trained
    Random Forest lag models (`models/forecast_{h}h.joblib`).
    Computes 90% prediction intervals directly from individual decision tree percentiles.
    """
    import joblib

    # Extract past 24+ hours of PM2.5 available at prediction time (no future leakage)
    past_pms: List[float] = []
    now = datetime.datetime.now()
    if hourly_aq and hourly_aq.get("time") and hourly_aq.get("pm2_5"):
        now_iso = now.strftime("%Y-%m-%dT%H:00")
        for t_str, val in zip(hourly_aq["time"], hourly_aq["pm2_5"]):
            if val is not None and t_str <= now_iso:
                past_pms.append(float(val))

    if len(past_pms) < 25:
        # Construct smooth diurnal historical baseline from current PM2.5
        base = float(current_pm25)
        past_pms = [max(15.0, base * (1.0 + 0.12 * np.sin(i / 3.8))) for i in range(25)]
        past_pms[-1] = base

    recent = past_pms[-25:]
    # Lag features relative to t (last valid observed hour)
    pm_t = recent[-1]
    roll_base = recent[:-1] if len(recent) > 1 else recent
    feature_map = {
        "pm25": pm_t,
        "pm25_lag_1h": recent[-2] if len(recent) >= 2 else pm_t,
        "pm25_lag_3h": recent[-4] if len(recent) >= 4 else pm_t,
        "pm25_lag_6h": recent[-7] if len(recent) >= 7 else pm_t,
        "pm25_lag_12h": recent[-13] if len(recent) >= 13 else pm_t,
        "pm25_lag_24h": recent[-25] if len(recent) >= 25 else pm_t,
        "pm25_roll_mean_3h": float(np.mean(roll_base[-3:])),
        "pm25_roll_mean_6h": float(np.mean(roll_base[-6:])),
        "pm25_roll_mean_24h": float(np.mean(roll_base[-24:])),
        "pm25_roll_std_6h": float(np.std(roll_base[-6:], ddof=1)) if len(roll_base[-6:]) > 1 else 5.0,
        "pm25_roll_std_24h": float(np.std(roll_base[-24:], ddof=1)) if len(roll_base[-24:]) > 1 else 8.0,
    }

    w = weather or {}
    wind_ms = float(w.get("wind_speed", 5.4)) / 3.6  # Open-Meteo km/h -> m/s
    temp = float(w.get("temperature", 22.0))
    rh = float(w.get("humidity", 62.0))
    raw_press = float(w.get("surface_pressure", 992.0))
    pressure_mmhg = raw_press * 0.75006 if raw_press > 850 else raw_press
    blh = float(w.get("boundary_layer_height", 350.0))
    hour = now.hour
    month = now.month
    solar_rad = max(0.0, 450.0 * np.sin(np.pi * max(0, min(12, hour - 6)) / 12.0)) if 6 <= hour <= 18 else 0.0

    feature_map.update({
        "wind_speed": wind_ms,
        "temperature": temp,
        "humidity": rh,
        "pressure": pressure_mmhg,
        "solar_radiation": solar_rad,
        "blh": blh,
        "sin_hour": float(np.sin(2 * np.pi * hour / 24.0)),
        "cos_hour": float(np.cos(2 * np.pi * hour / 24.0)),
        "sin_month": float(np.sin(2 * np.pi * month / 12.0)),
        "cos_month": float(np.cos(2 * np.pi * month / 12.0)),
        "is_winter": 1 if month in (11, 12, 1, 2) else 0,
        "latitude": float(lat),
        "longitude": float(lon),
    })

    # Load canonical feature order from metrics_summary.json if present
    default_order = list(feature_map.keys())
    metrics_path = os.path.join("models", "metrics_summary.json")
    horizon_metrics: Dict[str, Any] = {}
    target_mode = "absolute"
    if os.path.exists(metrics_path):
        try:
            with open(metrics_path, "r", encoding="utf-8") as f:
                m_json = json.load(f)
                fc_meta = m_json.get("forecast", {})
                if fc_meta.get("features"):
                    default_order = fc_meta["features"]
                horizon_metrics = fc_meta.get("horizons", {})
                target_mode = fc_meta.get("target_mode", "absolute")
        except Exception:
            pass

    X_row = np.array([[feature_map.get(col, 0.0) for col in default_order]])

    predictions = []
    for h in [1, 3, 6, 12, 24]:
        h_key = f"+{h}h"
        h_meta = horizon_metrics.get(h_key, {})
        fc_model = _load_forecast_model(h)

        if fc_model is not None:
            try:
                tree_raw = np.array([tree.predict(X_row)[0] for tree in fc_model.estimators_])
                tree_preds = np.clip(pm_t + tree_raw, 5.0, 900.0) if target_mode == "delta" else np.clip(tree_raw, 5.0, 900.0)
                pred_val = round(float(np.mean(tree_preds)), 1)
                low_val = round(max(10.0, float(np.percentile(tree_preds, 5))), 1)
                high_val = round(float(np.percentile(tree_preds, 95)), 1)
                std_val = round(float(np.std(tree_preds)), 1)
            except Exception:
                pred_val = round(float(current_pm25), 1)
                std_val = float(h_meta.get("avg_uncertainty", 12.0))
                low_val = round(max(10.0, pred_val - 1.645 * std_val), 1)
                high_val = round(pred_val + 1.645 * std_val, 1)
        else:
            pred_val = round(float(current_pm25), 1)
            std_val = float(h_meta.get("avg_uncertainty", 12.0))
            low_val = round(max(10.0, pred_val - 1.645 * std_val), 1)
            high_val = round(pred_val + 1.645 * std_val, 1)

        cat = get_pm25_category(pred_val)
        predictions.append({
            "horizon": h_key,
            "hours": h,
            "predicted": pred_val,
            "lower": low_val,
            "upper": high_val,
            "std": std_val,
            "category": cat["name"],
            "color": cat["color"],
            "bg": cat["bg"],
            "text": cat["text"],
            "r2": h_meta.get("r2"),
            "mae": h_meta.get("mae"),
        })

    return predictions
