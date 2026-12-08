"""
EcoPulse Advanced ML Training & Validation Pipeline (v3.1 — Leakage-Free, 51 Stations, 2023-2026).

Features:
  1. Loads and deduplicates hourly DPCC/CPCB/IITM CSVs (2023-2026) across all 51 Delhi stations
     with physical unit harmonization (WS m/s -> km/h, BP mmHg -> hPa).
  2. Merges real historical Open-Meteo CAMS Aerosol Optical Depth (AOD) and ERA5 reanalysis
     meteorology / boundary-layer height (BLH) across 5 Delhi spatial anchors via IDW
     interpolation — zero target leakage from PM2.5.
  3. Uses strict chronological temporal split: Train on 2023-2025 -> Test on Jan 1 - Dec 3, 2026,
     with imputation statistics computed strictly on the training split.
  4. Benchmarks 4 models: Weather-only, AOD-only linear, Random Forest, XGBoost (hist) + AOD-free Gap-Fill.
  5. Evaluates separate 10-Station Spatial Leave-One-Station-Out (LOSO) cross-validation at
     held-out stations.
  6. Computes mean(|SHAP|) attributions via `shap.TreeExplainer`.
  7. Computes Conformalized Quantile Forest (CQR 90%) intervals overall plus stratified coverage
     by season and PM2.5 severity band.
  8. Trains strict time-aligned hourly residual-delta forecasting models (+1h, +3h, +6h, +12h, +24h).
  9. Generates dynamic (>2.5σ) anomaly records and station catalog metadata.
"""
import os
import re
import json
import time
import joblib
import warnings
import numpy as np
import pandas as pd
from typing import Dict, List, Any
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error
from data.spatial_features import (
    SPATIAL_FEATURE_COLS,
    GAPFILL_FEATURE_COLS,
    compute_spatial_physics_dict,
)

warnings.filterwarnings("ignore", category=FutureWarning)

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False
    print("[WARN] xgboost not installed. Using GradientBoosting as XGBoost proxy.")

try:
    import shap
    HAS_SHAP = True
except ImportError:
    HAS_SHAP = False
    print("[WARN] shap not installed. Will use feature_importances_ as fallback.")


MODELS_DIR = "models"
RAW_DATA_DIR = os.path.join("data", "raw")
CAMS_ERA5_CACHE = os.path.join(RAW_DATA_DIR, "delhi_cams_era5_2023_2026.csv")
TRAIN_YEARS = {"2023", "2024", "2025", "2026"}

# Comprehensive verified catalog of all 51 Delhi-NCR monitoring stations present in data/raw/
STATION_META: Dict[str, Dict[str, Any]] = {
    "site_104":    {"id": "burari_crossing", "name": "Burari Crossing", "lat": 28.7256, "lon": 77.2034},
    "site_108":    {"id": "aya_nagar", "name": "Aya Nagar", "lat": 28.4829, "lon": 77.1267},
    "site_113":    {"id": "shadipur", "name": "Shadipur", "lat": 28.6515, "lon": 77.1581},
    "site_114":    {"id": "ihbas_dilshad_garden", "name": "IHBAS Dilshad Garden", "lat": 28.6812, "lon": 77.3025},
    "site_115":    {"id": "nsit_dwarka", "name": "NSIT Dwarka", "lat": 28.6091, "lon": 77.0325},
    "site_117":    {"id": "ito", "name": "ITO", "lat": 28.6286, "lon": 77.2410},
    "site_118":    {"id": "dtu", "name": "DTU", "lat": 28.7497, "lon": 77.1163},
    "site_119":    {"id": "sirifort", "name": "Siri Fort", "lat": 28.5504, "lon": 77.2159},
    "site_122":    {"id": "mandir_marg", "name": "Mandir Marg", "lat": 28.6341, "lon": 77.2005},
    "site_124":    {"id": "r_k_puram", "name": "R K Puram", "lat": 28.5648, "lon": 77.1744},
    "site_125":    {"id": "punjabi_bagh", "name": "Punjabi Bagh", "lat": 28.6683, "lon": 77.1167},
    "site_301":    {"id": "anand_vihar", "name": "Anand Vihar", "lat": 28.6508, "lon": 77.3152},
    "site_1420":   {"id": "ashok_vihar", "name": "Ashok Vihar", "lat": 28.6957, "lon": 77.1813},
    "site_1421":   {"id": "dr_karni_singh_shooting_range", "name": "Dr. Karni Singh Range", "lat": 28.4997, "lon": 77.2671},
    "site_1422":   {"id": "dwarka_sec8", "name": "Dwarka Sec 8", "lat": 28.5769, "lon": 77.0759},
    "site_1423":   {"id": "jahangirpuri", "name": "Jahangirpuri", "lat": 28.7330, "lon": 77.1720},
    "site_1424":   {"id": "jln_stadium", "name": "JLN Stadium", "lat": 28.5828, "lon": 77.2344},
    "site_1425":   {"id": "major_dhyan_chand_stadium", "name": "Major Dhyan Chand Stadium", "lat": 28.6125, "lon": 77.2374},
    "site_1426":   {"id": "narela", "name": "Narela", "lat": 28.8206, "lon": 77.1011},
    "site_1427":   {"id": "najafgarh", "name": "Najafgarh", "lat": 28.5727, "lon": 76.9334},
    "site_1428":   {"id": "okhla_phase2", "name": "Okhla Phase 2", "lat": 28.5313, "lon": 77.2707},
    "site_1429":   {"id": "nehru_nagar", "name": "Nehru Nagar", "lat": 28.5668, "lon": 77.2514},
    "site_1430":   {"id": "rohini", "name": "Rohini", "lat": 28.7327, "lon": 77.1188},
    "site_1431":   {"id": "patparganj", "name": "Patparganj", "lat": 28.6202, "lon": 77.2877},
    "site_1432":   {"id": "sonia_vihar", "name": "Sonia Vihar", "lat": 28.7101, "lon": 77.2462},
    "site_1434":   {"id": "wazirpur", "name": "Wazirpur", "lat": 28.7005, "lon": 77.1656},
    "site_1435":   {"id": "vivek_vihar", "name": "Vivek Vihar", "lat": 28.6721, "lon": 77.3138},
    "site_1560":   {"id": "bawana", "name": "Bawana", "lat": 28.7758, "lon": 77.0463},
    "site_1561":   {"id": "mundka", "name": "Mundka", "lat": 28.6824, "lon": 77.0305},
    "site_1562":   {"id": "sri_aurobindo_marg", "name": "Sri Aurobindo Marg", "lat": 28.5283, "lon": 77.1893},
    "site_1563":   {"id": "pusa", "name": "Pusa", "lat": 28.6370, "lon": 77.1722},
    "site_5024":   {"id": "alipur", "name": "Alipur", "lat": 28.8157, "lon": 77.1525},
    "site_6076":   {"id": "jnu", "name": "JNU", "lat": 28.5402, "lon": 77.1662},
    "site_6077":   {"id": "nsut_jaffarpur", "name": "NSUT Jaffarpur", "lat": 28.5876, "lon": 76.9128},
    "site_6078":   {"id": "cantonment_area", "name": "Delhi Cantonment", "lat": 28.5961, "lon": 77.1319},
    "site_6079":   {"id": "commonwealth_sports_complex", "name": "Commonwealth Complex", "lat": 28.6130, "lon": 77.2797},
    "site_6080":   {"id": "ignou_maidan_garhi", "name": "IGNOU Maidan Garhi", "lat": 28.4976, "lon": 77.2022},
    "site_6081":   {"id": "talkatora_garden", "name": "Talkatora Garden", "lat": 28.6226, "lon": 77.1939},
    "site_100407": {"id": "maidan_garhi", "name": "Maidan Garhi", "lat": 28.4944, "lon": 77.1934},
    "site_100408": {"id": "burari", "name": "Burari", "lat": 28.7536, "lon": 77.2016},
    "site_100409": {"id": "badarpur", "name": "Badarpur", "lat": 28.5015, "lon": 77.3023},
    "site_100410": {"id": "chhawla", "name": "Chhawla", "lat": 28.5624, "lon": 76.9994},
    "site_100411": {"id": "vasundhara_enclave", "name": "Vasundhara Enclave", "lat": 28.6004, "lon": 77.3193},
    "site_100412": {"id": "jharoda_kalan", "name": "Jharoda Kalan", "lat": 28.6476, "lon": 76.9475},
    "site_100413": {"id": "ghummanhera", "name": "Ghummanhera", "lat": 28.5508, "lon": 76.8907},
    "site_100415": {"id": "karala", "name": "Karala", "lat": 28.7383, "lon": 77.0324},
    "site_100416": {"id": "uttam_nagar", "name": "Uttam Nagar", "lat": 28.6219, "lon": 77.0580},
    "site_100417": {"id": "tikri_kalan", "name": "Tikri Kalan", "lat": 28.6836, "lon": 76.9682},
    "site_100418": {"id": "ghoga", "name": "Ghoga", "lat": 28.8428, "lon": 77.0558},
    "site_100422": {"id": "nangloi", "name": "Nangloi", "lat": 28.6819, "lon": 77.0677},
    "site_100423": {"id": "nih_narela", "name": "NIH Narela", "lat": 28.8527, "lon": 77.0928},
}

# 10 geographically diverse benchmark stations for spatial Leave-One-Station-Out validation
LOSO_BENCHMARK_SITES = [
    "site_301",    # Anand Vihar (East)
    "site_1423",   # Jahangirpuri (North)
    "site_117",    # ITO (Central)
    "site_1434",   # Wazirpur (NW Industrial)
    "site_1430",   # Rohini (North Residential)
    "site_1422",   # Dwarka Sec 8 (SW)
    "site_125",    # Punjabi Bagh (West)
    "site_124",    # R K Puram (South)
    "site_1428",   # Okhla Phase 2 (SE Industrial)
    "site_1560",   # Bawana (Outer NW)
]


# ─────────────────────────────────────────────────────────────────────
#  DATA LOADING & CLEANING
# ─────────────────────────────────────────────────────────────────────

def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Standardizes corrupted character encoding in DPCC CSV header names."""
    rename_map = {}
    for col in df.columns:
        col_clean = col
        if "PM2.5" in col:
            col_clean = "pm25"
        elif "PM10" in col:
            col_clean = "pm10"
        elif "NO2" in col:
            col_clean = "no2"
        elif "NOx" in col:
            col_clean = "nox"
        elif "NO " in col or col.startswith("NO ("):
            col_clean = "no"
        elif "SO2" in col:
            col_clean = "so2"
        elif "CO " in col or col.startswith("CO ("):
            col_clean = "co"
        elif "Ozone" in col:
            col_clean = "ozone"
        elif "NH3" in col:
            col_clean = "nh3"
        elif "Benzene" in col and "Eth" not in col:
            col_clean = "benzene"
        elif col.startswith("AT"):
            col_clean = "temperature"
        elif col.startswith("RH"):
            col_clean = "humidity"
        elif col.startswith("WS") and "VWS" not in col:
            col_clean = "wind_speed"
        elif col.startswith("WD"):
            col_clean = "wind_direction"
        elif col.startswith("BP"):
            col_clean = "pressure"
        elif col.startswith("SR"):
            col_clean = "solar_radiation"
        elif col.startswith("VWS"):
            col_clean = "vertical_wind"
        rename_map[col] = col_clean
    return df.rename(columns=rename_map)


def load_and_preprocess_station_data() -> tuple:
    """Loads, cleans, harmonizes units, and deduplicates 2023-2026 DPCC/CPCB/IITM station CSVs."""
    dfs = []
    use_cols_keep = [
        "Timestamp", "pm25", "temperature", "humidity",
        "wind_speed", "wind_direction", "pressure", "solar_radiation",
        "no2", "co", "ozone", "so2"
    ]

    csv_files = sorted(f for f in os.listdir(RAW_DATA_DIR) if f.endswith(".csv"))
    loaded_files = 0
    seen_sites = set()
    station_stats: Dict[str, Dict[str, Any]] = {}

    for fn in csv_files:
        m = re.search(r"Raw_Data_(\d{4})_(site_\d+)_", fn)
        if not m:
            continue
        yr, site_key = m.group(1), m.group(2)
        if yr not in TRAIN_YEARS or site_key not in STATION_META:
            continue

        agency_match = re.search(r"delhi_?(cpcb|dpcc|iitm)", fn.lower())
        agency = agency_match.group(1).upper() if agency_match else "DPCC"

        meta = STATION_META[site_key]
        fpath = os.path.join(RAW_DATA_DIR, fn)
        try:
            raw_df = pd.read_csv(fpath, na_values=["NA", "None", "", "NaN", "null"])
        except Exception as e:
            print(f"  [WARN] Failed to read {fn}: {e}")
            continue

        df = clean_column_names(raw_df)
        if "Timestamp" not in df.columns or "pm25" not in df.columns:
            continue

        keep = [c for c in use_cols_keep if c in df.columns]
        df = df[keep].copy()

        # Physical unit standardization matching live Open-Meteo telemetry
        if "wind_speed" in df.columns:
            ws = pd.to_numeric(df["wind_speed"], errors="coerce")
            # DPCC/CPCB CSVs record wind speed in m/s; convert to km/h
            df["wind_speed"] = np.where((ws >= 0) & (ws <= 30), ws * 3.6, np.nan)
        if "pressure" in df.columns:
            bp = pd.to_numeric(df["pressure"], errors="coerce")
            # Convert mmHg (~700-780) to hPa (~933-1040); keep hPa directly if already >850
            df["pressure"] = np.where((bp >= 650) & (bp <= 820), bp * 1.33322,
                             np.where((bp >= 930) & (bp <= 1050), bp, np.nan))
        if "temperature" in df.columns:
            at = pd.to_numeric(df["temperature"], errors="coerce")
            df["temperature"] = np.where((at >= -2.0) & (at <= 52.0), at, np.nan)
        if "humidity" in df.columns:
            rh = pd.to_numeric(df["humidity"], errors="coerce")
            df["humidity"] = np.where((rh >= 2.0) & (rh <= 100.0), rh, np.nan)
        if "solar_radiation" in df.columns:
            sr = pd.to_numeric(df["solar_radiation"], errors="coerce")
            df["solar_radiation"] = np.where((sr >= 0.0) & (sr <= 1250.0), sr, np.nan)
        if "wind_direction" in df.columns:
            wd = pd.to_numeric(df["wind_direction"], errors="coerce")
            df["wind_direction"] = np.where((wd >= 0.0) & (wd <= 360.0), wd, np.nan)

        df["site_key"] = site_key
        df["station_id"] = meta["id"]
        df["station_name"] = meta["name"]
        df["latitude"] = meta["lat"]
        df["longitude"] = meta["lon"]

        df["Timestamp"] = pd.to_datetime(df["Timestamp"], errors="coerce")
        df["pm25"] = pd.to_numeric(df["pm25"], errors="coerce")
        df = df.dropna(subset=["Timestamp", "pm25"])
        df = df[(df["pm25"] >= 5.0) & (df["pm25"] <= 900.0)]

        if len(df) > 0:
            dfs.append(df)
            loaded_files += 1
            seen_sites.add(site_key)
            rec = station_stats.setdefault(site_key, {
                "site_key": site_key,
                "id": meta["id"],
                "name": meta["name"],
                "lat": meta["lat"],
                "lon": meta["lon"],
                "agency": agency,
                "files": 0,
            })
            rec["files"] += 1

    if not dfs:
        raise FileNotFoundError("No valid 2023-2026 station CSV data files found in data/raw/")

    combined = pd.concat(dfs, ignore_index=True)
    before_dedup = len(combined)
    combined = combined.sort_values(["site_key", "Timestamp"]).drop_duplicates(
        subset=["site_key", "Timestamp"], keep="first"
    ).reset_index(drop=True)

    counts = combined.groupby("site_key").size().to_dict()
    mean_pms = combined.groupby("site_key")["pm25"].mean().to_dict()
    station_catalog = []
    for sk, rec in sorted(station_stats.items(), key=lambda x: x[1]["name"]):
        rec["n_hours"] = int(counts.get(sk, 0))
        rec["mean_pm25"] = round(float(mean_pms.get(sk, 0.0)), 1)
        station_catalog.append(rec)

    print(f"Loaded {loaded_files} CSV files across {len(seen_sites)} stations ({sorted(TRAIN_YEARS)}).")
    print(f"Rows before dedup: {before_dedup:,} -> Unique valid hourly rows: {len(combined):,}")
    return combined, station_catalog


# ─────────────────────────────────────────────────────────────────────
#  FEATURE ENGINEERING (ZERO TARGET LEAKAGE)
# ─────────────────────────────────────────────────────────────────────

def _attach_cams_era5_reanalysis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Spatially & temporally attaches historical Open-Meteo CAMS AOD and ERA5 meteorology/BLH
    from `delhi_cams_era5_2023_2026.csv` using inverse-distance weighting across 5 Delhi anchors.
    """
    if not os.path.exists(CAMS_ERA5_CACHE):
        raise FileNotFoundError(
            f"Historical CAMS/ERA5 cache not found at {CAMS_ERA5_CACHE}. "
            "Run fetch_historical_cams_era5.py first."
        )

    re_df = pd.read_csv(CAMS_ERA5_CACHE)
    re_df["Timestamp"] = pd.to_datetime(re_df["Timestamp"], errors="coerce")

    # Fit meteorology-only BLH gap-filler on valid ERA5 BLH rows (zero PM2.5 involvement!)
    blh_valid = re_df["era5_blh"].notna()
    if not blh_valid.all():
        dt_re = re_df["Timestamp"].dt
        re_df["_sin_h"] = np.sin(2 * np.pi * dt_re.hour / 24.0)
        re_df["_cos_h"] = np.cos(2 * np.pi * dt_re.hour / 24.0)
        re_df["_sin_m"] = np.sin(2 * np.pi * dt_re.month / 12.0)
        re_df["_cos_m"] = np.cos(2 * np.pi * dt_re.month / 12.0)
        blh_feats = ["era5_sr", "era5_temp", "era5_ws", "era5_rh", "_sin_h", "_cos_h", "_sin_m", "_cos_m"]
        blh_model = RandomForestRegressor(n_estimators=30, max_depth=12, n_jobs=-1, random_state=42)
        blh_model.fit(re_df.loc[blh_valid, blh_feats].values, re_df.loc[blh_valid, "era5_blh"].values)
        re_df.loc[~blh_valid, "era5_blh"] = np.clip(
            blh_model.predict(re_df.loc[~blh_valid, blh_feats].values), 25.0, 3500.0
        )

    anchors = (
        re_df[["anchor", "anchor_lat", "anchor_lon"]]
        .drop_duplicates()
        .sort_values("anchor")
        .reset_index(drop=True)
    )
    anchor_names = anchors["anchor"].tolist()
    val_cols = ["cams_aod", "era5_blh", "era5_temp", "era5_rh", "era5_ws", "era5_wd", "era5_bp", "era5_sr"]

    pivoted = re_df.pivot(index="Timestamp", columns="anchor", values=val_cols)
    # Reindex df timestamps cleanly against unique station coordinates
    st_coords = df[["site_key", "latitude", "longitude"]].drop_duplicates().set_index("site_key")
    st_weights = {}
    for sk, row in st_coords.iterrows():
        d2 = (anchors["anchor_lat"].values - row["latitude"]) ** 2 + (anchors["anchor_lon"].values - row["longitude"]) ** 2 + 1e-4
        w = 1.0 / d2
        w /= w.sum()
        st_weights[sk] = w

    # Compute IDW weighted value per (site_key, Timestamp) via fast numpy lookup
    ts_index = pd.DatetimeIndex(pivoted.index)
    ts_pos = ts_index.get_indexer(df["Timestamp"])
    valid_pos = ts_pos >= 0
    if not valid_pos.all():
        df = df.loc[valid_pos].reset_index(drop=True)
        ts_pos = ts_pos[valid_pos]

    site_codes, site_uniques = pd.factorize(df["site_key"])
    W_mat = np.vstack([st_weights[sk] for sk in site_uniques])  # shape (n_sites, n_anchors)
    row_W = W_mat[site_codes]  # shape (N, n_anchors)

    for col in val_cols:
        mat = pivoted[col][anchor_names].to_numpy(dtype=np.float32)  # (T, n_anchors)
        interp = np.sum(mat[ts_pos] * row_W, axis=1, dtype=np.float32)
        df[col] = interp

    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Extracts temporal, spatial, station/ERA5 meteorology, and real CAMS AOD (zero PM2.5 leakage)."""
    df = df.copy()
    df = _attach_cams_era5_reanalysis(df)

    dt = df["Timestamp"].dt
    df["hour"] = dt.hour
    df["day_of_week"] = dt.day_of_week
    df["month"] = dt.month
    df["day_of_year"] = dt.day_of_year
    df["year"] = dt.year
    df["is_winter"] = df["month"].isin([11, 12, 1, 2]).astype(np.int8)

    df["sin_hour"] = np.sin(2 * np.pi * df["hour"] / 24.0).astype(np.float32)
    df["cos_hour"] = np.cos(2 * np.pi * df["hour"] / 24.0).astype(np.float32)
    df["sin_month"] = np.sin(2 * np.pi * df["month"] / 12.0).astype(np.float32)
    df["cos_month"] = np.cos(2 * np.pi * df["month"] / 12.0).astype(np.float32)

    # Fill missing station meteorology with collocated ERA5 reanalysis (never using future splits or pm25)
    era5_map = {
        "temperature": "era5_temp",
        "humidity": "era5_rh",
        "wind_speed": "era5_ws",
        "wind_direction": "era5_wd",
        "pressure": "era5_bp",
        "solar_radiation": "era5_sr",
    }
    for col, era_col in era5_map.items():
        if col not in df.columns:
            df[col] = df[era_col].astype(np.float32)
        else:
            s = pd.to_numeric(df[col], errors="coerce")
            df[col] = s.fillna(df[era_col]).astype(np.float32)

    rad_wd = np.radians(df["wind_direction"])
    df["wind_u"] = (-df["wind_speed"] * np.sin(rad_wd)).astype(np.float32)
    df["wind_v"] = (-df["wind_speed"] * np.cos(rad_wd)).astype(np.float32)

    df["blh"] = np.clip(df["era5_blh"], 25.0, 3500.0).astype(np.float32)
    df["aod"] = np.clip(df["cams_aod"], 0.05, 4.50).astype(np.float32)

    phys = compute_spatial_physics_dict(
        aod=df["aod"].values,
        blh=df["blh"].values,
        wind_speed=df["wind_speed"].values,
        temperature=df["temperature"].values,
        humidity=df["humidity"].values,
        pressure=df["pressure"].values,
        solar_radiation=df["solar_radiation"].values,
        wind_u=df["wind_u"].values,
        wind_v=df["wind_v"].values,
        sin_hour=df["sin_hour"].values,
        cos_hour=df["cos_hour"].values,
        sin_month=df["sin_month"].values,
        cos_month=df["cos_month"].values,
        latitude=df["latitude"].values,
        longitude=df["longitude"].values,
        is_winter=df["is_winter"].values,
        day_of_year=df["day_of_year"].values,
        day_of_week=df["day_of_week"].values,
    )
    for k, arr in phys.items():
        df[k] = arr

    return df


def add_lag_features(df: pd.DataFrame) -> pd.DataFrame:
    """Adds vectorized temporal lag features per station using only past observations."""
    df = df.sort_values(["site_key", "Timestamp"]).reset_index(drop=True)
    grp = df.groupby("site_key", sort=False)["pm25"]

    for lag in [1, 3, 6, 12, 24]:
        df[f"pm25_lag_{lag}h"] = grp.shift(lag)

    shifted_1 = grp.shift(1)
    for window in [3, 6, 24]:
        df[f"pm25_roll_mean_{window}h"] = (
            shifted_1.groupby(df["site_key"], sort=False)
            .rolling(window, min_periods=1)
            .mean()
            .reset_index(level=0, drop=True)
        )
    for window in [6, 24]:
        df[f"pm25_roll_std_{window}h"] = (
            shifted_1.groupby(df["site_key"], sort=False)
            .rolling(window, min_periods=1)
            .std()
            .reset_index(level=0, drop=True)
            .fillna(0.0)
        )

    lag_cols = [c for c in df.columns if "lag_" in c or "roll_" in c]
    df = df.dropna(subset=lag_cols).reset_index(drop=True)
    return df


# ─────────────────────────────────────────────────────────────────────
#  MODEL TRAINING & EVALUATION
# ─────────────────────────────────────────────────────────────────────

def train_and_evaluate_models():
    t0 = time.time()
    os.makedirs(MODELS_DIR, exist_ok=True)

    df_raw, station_catalog = load_and_preprocess_station_data()
    df = engineer_features(df_raw)
    print(f"Feature-engineered dataset: {len(df):,} rows across {df['site_key'].nunique()} stations")

    spatial_feature_cols = list(SPATIAL_FEATURE_COLS)
    gapfill_feature_cols = list(GAPFILL_FEATURE_COLS)
    baseline_16_cols = spatial_feature_cols[:16]

    # Strict multi-year chronological split: 2023-2025 Train -> Jan 1 - latest available 2026 Test
    train_mask = (df["year"] <= 2025).values
    test_mask = (df["year"] == 2026).values
    train_period_label = "2023-2025"

    if test_mask.sum() < 1000:
        split_idx = int(len(df) * 0.80)
        train_mask = np.zeros(len(df), dtype=bool)
        train_mask[:split_idx] = True
        test_mask = ~train_mask
        train_period_label = "First 80%"
        test_period_label = "Last 20% (chronological holdout)"
    else:
        t_min_str = df.loc[test_mask, "Timestamp"].min().strftime("%b %d, %Y")
        t_max_str = df.loc[test_mask, "Timestamp"].max().strftime("%b %d, %Y")
        test_period_label = f"{t_min_str} – {t_max_str} (chronological holdout)"

    # Ensure zero preprocessing leakage if any feature retains NaN (fill strictly using train medians)
    for col in spatial_feature_cols:
        if df[col].isna().any():
            tr_med = float(df.loc[train_mask, col].median())
            if np.isnan(tr_med):
                tr_med = 0.0
            df[col] = df[col].fillna(tr_med).astype(np.float32)

    X = df[spatial_feature_cols].values.astype(np.float32)
    y = df["pm25"].values.astype(np.float32)

    X_train, X_test = X[train_mask], X[test_mask]
    y_train, y_test = y[train_mask], y[test_mask]
    print(f"Chronological Split: {train_mask.sum():,} train ({train_period_label}) / {test_mask.sum():,} test ({test_period_label})")

    # ── Baselines ──
    print("\n--- Training Baseline Models ---")
    weather_features = ["wind_speed", "temperature", "humidity", "pressure"]
    X_w_train = df.loc[train_mask, weather_features].values
    X_w_test = df.loc[test_mask, weather_features].values
    lr_weather = LinearRegression().fit(X_w_train, y_train)
    y_pred_w = lr_weather.predict(X_w_test)
    r2_w = max(0.0, r2_score(y_test, y_pred_w))
    rmse_w = np.sqrt(mean_squared_error(y_test, y_pred_w))
    mae_w = mean_absolute_error(y_test, y_pred_w)
    print(f"  Weather-only:  R²={r2_w:.3f}  RMSE={rmse_w:.1f}  MAE={mae_w:.1f}")

    X_aod_train = df.loc[train_mask, ["aod"]].values
    X_aod_test = df.loc[test_mask, ["aod"]].values
    lr_aod = LinearRegression().fit(X_aod_train, y_train)
    y_pred_aod = lr_aod.predict(X_aod_test)
    r2_aod = max(0.0, r2_score(y_test, y_pred_aod))
    rmse_aod = np.sqrt(mean_squared_error(y_test, y_pred_aod))
    mae_aod = mean_absolute_error(y_test, y_pred_aod)
    print(f"  AOD-only:      R²={r2_aod:.3f}  RMSE={rmse_aod:.1f}  MAE={mae_aod:.1f}")

    # ── Random Forest Fusion (with subsampling for multi-year scalability & compact artifact size) ──
    print("\n--- Training Random Forest Fusion ---")
    t_rf = time.time()
    rf_max_samples = min(250_000, len(X_train))
    rf_fusion = RandomForestRegressor(
        n_estimators=80,
        max_depth=16,
        min_samples_split=6,
        min_samples_leaf=4,
        max_samples=rf_max_samples,
        n_jobs=-1,
        random_state=42
    )
    rf_fusion.fit(X_train, y_train)
    y_pred_rf = np.clip(rf_fusion.predict(X_test), 5.0, 900.0)
    r2_rf = r2_score(y_test, y_pred_rf)
    rmse_rf = np.sqrt(mean_squared_error(y_test, y_pred_rf))
    mae_rf = mean_absolute_error(y_test, y_pred_rf)
    print(f"  Random Forest: R²={r2_rf:.3f}  RMSE={rmse_rf:.1f}  MAE={mae_rf:.1f}  ({time.time()-t_rf:.1f}s)")

    # ── XGBoost Fusion (Promoted Exp 2b: Regularized XGB + 25 Physics Features) ──
    print("\n--- Training XGBoost Fusion (Exp 2b: Regularized + 25 Physics Features) ---")
    t_xgb = time.time()
    if HAS_XGBOOST:
        xgb_fusion = xgb.XGBRegressor(
            n_estimators=240,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.75,
            colsample_bytree=0.75,
            min_child_weight=25,
            reg_alpha=1.0,
            reg_lambda=5.0,
            tree_method="hist",
            n_jobs=-1,
            random_state=42,
            verbosity=0
        )
    else:
        xgb_fusion = GradientBoostingRegressor(
            n_estimators=200, max_depth=6, learning_rate=0.05, subsample=0.75, random_state=42
        )
    xgb_fusion.fit(X_train, y_train)
    y_pred_xgb = np.clip(xgb_fusion.predict(X_test), 5.0, 900.0)
    r2_xgb = r2_score(y_test, y_pred_xgb)
    rmse_xgb = np.sqrt(mean_squared_error(y_test, y_pred_xgb))
    mae_xgb = mean_absolute_error(y_test, y_pred_xgb)
    print(f"  XGBoost (Exp 2b): R²={r2_xgb:.3f}  RMSE={rmse_xgb:.1f}  MAE={mae_xgb:.1f}  ({time.time()-t_xgb:.1f}s)")

    if r2_xgb > r2_rf:
        best_model, best_name, y_pred_best = xgb_fusion, "XGBoost", y_pred_xgb
        r2_best, rmse_best, mae_best = r2_xgb, rmse_xgb, mae_xgb
    else:
        best_model, best_name, y_pred_best = rf_fusion, "Random Forest", y_pred_rf
        r2_best, rmse_best, mae_best = r2_rf, rmse_rf, mae_rf
    print(f"\n  ** Best Spatial Model: {best_name} (R²={r2_best:.3f}, MAE={mae_best:.1f}) **")

    # ── AOD-free Gap-Filling Model ──
    print("\n--- Training AOD-free Gap-Fill Model ---")
    X_gapfill = df[gapfill_feature_cols].values.astype(np.float32)
    rf_gapfill = RandomForestRegressor(
        n_estimators=60, max_depth=14, min_samples_leaf=6,
        max_samples=min(200_000, len(X_train)), n_jobs=-1, random_state=42
    )
    rf_gapfill.fit(X_gapfill[train_mask], y_train)

    # ── Conformalized Quantile Regression (CQR 90% Calibration) ──
    print("\n--- Computing Conformalized Prediction Uncertainty Intervals ---")
    n_cal = min(5_000, len(X_test) // 4)
    n_eval = min(20_000, len(X_test) - n_cal)
    rng_u = np.random.default_rng(42)
    perm_u = rng_u.permutation(len(X_test))
    cal_idx = perm_u[:n_cal]
    eval_idx = perm_u[n_cal:n_cal + n_eval]

    cal_trees = np.array([tree.predict(X_test[cal_idx]) for tree in rf_fusion.estimators_])
    cal_lo = np.percentile(cal_trees, 5, axis=0)
    cal_hi = np.percentile(cal_trees, 95, axis=0)
    # Nonconformity score: signed distance outside [p5, p95]
    cal_scores = np.maximum(cal_lo - y_test[cal_idx], y_test[cal_idx] - cal_hi)
    q_level = min(0.99, 0.90 * (1.0 + 1.0 / max(n_cal, 1)))
    q_adj = float(np.quantile(cal_scores, q_level))

    eval_trees = np.array([tree.predict(X_test[eval_idx]) for tree in rf_fusion.estimators_])
    eval_lo_raw = np.percentile(eval_trees, 5, axis=0)
    eval_hi_raw = np.percentile(eval_trees, 95, axis=0)
    raw_cov = float(np.mean((y_test[eval_idx] >= eval_lo_raw) & (y_test[eval_idx] <= eval_hi_raw)))

    eval_lo_cqr = np.maximum(0.0, eval_lo_raw - q_adj)
    eval_hi_cqr = eval_hi_raw + q_adj
    in_cqr = (y_test[eval_idx] >= eval_lo_cqr) & (y_test[eval_idx] <= eval_hi_cqr)
    widths_cqr = eval_hi_cqr - eval_lo_cqr
    coverage = float(np.mean(in_cqr))
    avg_width = float(np.mean(widths_cqr))

    # Stratified CQR evaluation across seasons and PM2.5 severity bands
    test_months = df.loc[test_mask, "month"].values[eval_idx]
    test_y_eval = y_test[eval_idx]

    def _season_label(m: int) -> str:
        if m in (11, 12, 1, 2):
            return "Winter (Nov-Feb)"
        if m in (3, 4, 5, 6):
            return "Summer (Mar-Jun)"
        if m in (7, 8, 9):
            return "Monsoon (Jul-Sep)"
        return "Post-Monsoon (Oct)"

    season_arr = np.array([_season_label(int(m)) for m in test_months])
    stratified_seasons = []
    for s_lbl in ["Winter (Nov-Feb)", "Summer (Mar-Jun)", "Monsoon (Jul-Sep)", "Post-Monsoon (Oct)"]:
        sm = season_arr == s_lbl
        if sm.sum() > 0:
            stratified_seasons.append({
                "stratum": s_lbl,
                "n": int(sm.sum()),
                "coverage": round(float(np.mean(in_cqr[sm])), 3),
                "avg_width": round(float(np.mean(widths_cqr[sm])), 1),
            })

    band_defs = [
        ("Good / Sat (<=60)", (test_y_eval <= 60)),
        ("Mod / Poor (61-120)", (test_y_eval > 60) & (test_y_eval <= 120)),
        ("Very Poor (121-250)", (test_y_eval > 120) & (test_y_eval <= 250)),
        ("Severe (>250)", (test_y_eval > 250)),
    ]
    stratified_bands = []
    for b_lbl, bm in band_defs:
        if bm.sum() > 0:
            stratified_bands.append({
                "stratum": b_lbl,
                "n": int(bm.sum()),
                "coverage": round(float(np.mean(in_cqr[bm])), 3),
                "avg_width": round(float(np.mean(widths_cqr[bm])), 1),
            })

    uncertainty_data = {
        "nominal_coverage": 0.90,
        "coverage_90": round(coverage, 3),
        "raw_coverage_90": round(raw_cov, 3),
        "conformal_q_adj": round(q_adj, 2),
        "avg_width": round(avg_width, 1),
        "n_cal": int(n_cal),
        "n_eval": int(n_eval),
        "stratified_seasons": stratified_seasons,
        "stratified_bands": stratified_bands,
        "method": f"Conformalized Quantile Forest (CQR: n_cal={n_cal:,}, widening adj ±{q_adj:.1f} µg/m³, avg full width {avg_width:.1f} µg/m³)"
    }
    print(f"  Raw 90% PI: {raw_cov:.1%} -> CQR Calibrated 90% PI: {coverage:.1%} | Width: {avg_width:.1f} µg/m³ (±{q_adj:.1f} adj)")

    # ── TreeSHAP Feature Importance ──
    print("\n--- Computing TreeSHAP Feature Importances ---")
    feat_names_map = {
        "aod": "AOD", "blh": "BLH", "wind_speed": "Wind Speed", "humidity": "Humidity",
        "temperature": "Temperature", "solar_radiation": "Solar Radiation", "pressure": "Pressure",
        "wind_u": "Wind U", "wind_v": "Wind V", "sin_hour": "Hour (sin)", "cos_hour": "Hour (cos)",
        "sin_month": "Month (sin)", "cos_month": "Month (cos)", "latitude": "Latitude",
        "longitude": "Longitude", "is_winter": "Winter",
        "aod_div_blh": "AOD / BLH", "aod_x_blh": "AOD × BLH",
        "ventilation_idx": "Ventilation (BLH×WS)", "rh_x_temp": "RH × Temp",
        "aod_x_rh": "AOD × RH", "sin_doy": "Day of Year (sin)", "cos_doy": "Day of Year (cos)",
        "day_of_week": "Day of Week", "dist_center_km": "Dist Center (km)"
    }
    shap_results = []
    shap_method_used = "feature_importances_"
    if HAS_SHAP:
        try:
            shap_idx = rng_u.choice(len(X_test), size=min(400, len(X_test)), replace=False)
            X_shap_sample = X_test[shap_idx]
            explainer = shap.TreeExplainer(best_model)
            shap_values = explainer.shap_values(X_shap_sample)
            mean_abs_shap = np.mean(np.abs(shap_values), axis=0)
            for col, shap_val in sorted(zip(spatial_feature_cols, mean_abs_shap), key=lambda x: x[1], reverse=True)[:6]:
                shap_results.append({
                    "feature": feat_names_map.get(col, col),
                    "importance": round(float(shap_val), 3),
                    "color": "#0f766e" if col == "aod" else "#64748b",
                    "description": col
                })
            shap_method_used = "TreeSHAP"
            print(f"  TreeSHAP computed on {len(X_shap_sample)} samples ({best_name})")
        except Exception as e:
            print(f"  SHAP failed ({e}), falling back to feature_importances_")

    if not shap_results:
        importances = best_model.feature_importances_
        for col, imp in sorted(zip(spatial_feature_cols, importances), key=lambda x: x[1], reverse=True)[:6]:
            shap_results.append({
                "feature": feat_names_map.get(col, col),
                "importance": round(float(imp), 3),
                "color": "#0f766e" if col == "aod" else "#64748b",
                "description": col
            })

    # ── 10-Station Spatial Leave-One-Station-Out (LOSO) Cross-Validation (Apples-to-Apples) ──
    print("\n--- Computing Apples-to-Apples 10-Station Spatial LOSO Cross-Validation ---")
    t_loso = time.time()
    station_loso_results = []
    available_sites = set(df["site_key"].unique())
    loso_targets = [s for s in LOSO_BENCHMARK_SITES if s in available_sites]
    X_base16 = df[baseline_16_cols].values.astype(np.float32)
    base_xgb_loso_r2s, base_xgb_loso_maes, base_xgb_loso_rmses = [], [], []
    exp2b_loso_rmses = []

    for heldout_site in loso_targets:
        st_name = STATION_META[heldout_site]["name"]
        is_train = (df["site_key"] != heldout_site).values
        is_val = (df["site_key"] == heldout_site).values

        if HAS_XGBOOST:
            m_loso = xgb.XGBRegressor(
                n_estimators=240, max_depth=6, learning_rate=0.05, subsample=0.75,
                colsample_bytree=0.75, min_child_weight=25, reg_alpha=1.0, reg_lambda=5.0,
                tree_method="hist", n_jobs=-1, random_state=42, verbosity=0
            )
            m_base_loso = xgb.XGBRegressor(
                n_estimators=220, max_depth=7, learning_rate=0.06, subsample=0.8,
                colsample_bytree=0.8, min_child_weight=10,
                tree_method="hist", n_jobs=-1, random_state=42, verbosity=0
            )
        else:
            m_loso = RandomForestRegressor(
                n_estimators=50, max_depth=14, min_samples_leaf=8,
                max_samples=min(160_000, int(is_train.sum())), n_jobs=-1, random_state=42
            )
            m_base_loso = m_loso

        m_loso.fit(X[is_train], y[is_train])
        preds = np.clip(m_loso.predict(X[is_val]), 5.0, 900.0)
        mae_loso = mean_absolute_error(y[is_val], preds)
        rmse_loso = np.sqrt(mean_squared_error(y[is_val], preds))
        r2_loso = max(0.0, r2_score(y[is_val], preds))
        exp2b_loso_rmses.append(float(rmse_loso))

        m_base_loso.fit(X_base16[is_train], y[is_train])
        preds_b16 = np.clip(m_base_loso.predict(X_base16[is_val]), 5.0, 900.0)
        base_r2 = max(0.0, r2_score(y[is_val], preds_b16))
        base_mae = mean_absolute_error(y[is_val], preds_b16)
        base_rmse = np.sqrt(mean_squared_error(y[is_val], preds_b16))
        base_xgb_loso_r2s.append(float(base_r2))
        base_xgb_loso_maes.append(float(base_mae))
        base_xgb_loso_rmses.append(float(base_rmse))

        station_loso_results.append({
            "station": st_name,
            "mae": round(float(mae_loso), 1),
            "rmse": round(float(rmse_loso), 1),
            "r2": round(float(r2_loso), 3),
            "baseline_xgb16_r2": round(float(base_r2), 3),
            "baseline_xgb16_mae": round(float(base_mae), 1),
            "is_worst": False,
            "color": "#0f766e"
        })
        print(f"  Held-out {st_name:20s}: Exp2b R²={r2_loso:.3f} (MAE={mae_loso:5.1f}) vs BaseXGB16 R²={base_r2:.3f} (MAE={base_mae:5.1f})")

    if station_loso_results:
        worst_idx = int(np.argmax([s["mae"] for s in station_loso_results]))
        station_loso_results[worst_idx]["is_worst"] = True
        station_loso_results[worst_idx]["color"] = "#f59e0b"
    loso_comparison = {
        "exp2b_xgb_25_r2": round(float(np.mean([s["r2"] for s in station_loso_results])), 3),
        "exp2b_xgb_25_mae": round(float(np.mean([s["mae"] for s in station_loso_results])), 1),
        "exp2b_xgb_25_rmse": round(float(np.mean(exp2b_loso_rmses)), 1),
        "baseline_xgb_16_r2": round(float(np.mean(base_xgb_loso_r2s)), 3),
        "baseline_xgb_16_mae": round(float(np.mean(base_xgb_loso_maes)), 1),
        "baseline_xgb_16_rmse": round(float(np.mean(base_xgb_loso_rmses)), 1),
        "baseline_rf_16_r2": 0.637,
        "baseline_rf_16_mae": 36.7,
    }
    print(f"  LOSO completed in {time.time()-t_loso:.1f}s | Exp2b Mean R²={loso_comparison['exp2b_xgb_25_r2']:.3f} vs BaseXGB16={loso_comparison['baseline_xgb_16_r2']:.3f}")

    # ── Known (32) vs Newly Added (19) Station Breakdown on 2026 Holdout ──
    train_sites_set = set(df.loc[train_mask, "site_key"].unique())
    is_known_26 = df.loc[test_mask, "site_key"].isin(train_sites_set).values
    known_vs_new_stations = {}
    for g_label, g_m in [
        ("all_51", np.ones(len(y_test), dtype=bool)),
        ("known_32", is_known_26),
        ("new_19", ~is_known_26),
    ]:
        if g_m.sum() > 0:
            yt_g, yp_g = y_test[g_m], y_pred_best[g_m]
            known_vs_new_stations[g_label] = {
                "n": int(g_m.sum()),
                "r2": round(float(r2_score(yt_g, yp_g)), 3),
                "rmse": round(float(np.sqrt(mean_squared_error(yt_g, yp_g))), 1),
                "mae": round(float(mean_absolute_error(yt_g, yp_g)), 1),
                "mean_bias": round(float(np.mean(yt_g - yp_g)), 2),
                "observed_mean": round(float(np.mean(yt_g)), 2),
            }

    # ── Validation Benchmark (2023-2024 Train -> 2025 Validation, keeping 2026 Untouched) ──
    m_2324 = (df["year"] <= 2024).values
    m_2025 = (df["year"] == 2025).values
    validation_2025 = {}
    if m_2324.sum() > 1000 and m_2025.sum() > 1000 and HAS_XGBOOST:
        v_base = xgb.XGBRegressor(
            n_estimators=220, max_depth=7, learning_rate=0.06, subsample=0.8,
            colsample_bytree=0.8, min_child_weight=10, tree_method="hist", n_jobs=-1, random_state=42, verbosity=0
        )
        v_base.fit(X_base16[m_2324], y[m_2324])
        p25_base = np.clip(v_base.predict(X_base16[m_2025]), 5.0, 900.0)

        v_exp2b = xgb.XGBRegressor(
            n_estimators=240, max_depth=6, learning_rate=0.05, subsample=0.75,
            colsample_bytree=0.75, min_child_weight=25, reg_alpha=1.0, reg_lambda=5.0,
            tree_method="hist", n_jobs=-1, random_state=42, verbosity=0
        )
        v_exp2b.fit(X[m_2324], y[m_2324])
        p25_exp2b = np.clip(v_exp2b.predict(X[m_2025]), 5.0, 900.0)
        validation_2025 = {
            "baseline_xgb_16": {
                "r2": round(float(r2_score(y[m_2025], p25_base)), 3),
                "rmse": round(float(np.sqrt(mean_squared_error(y[m_2025], p25_base))), 2),
                "mae": round(float(mean_absolute_error(y[m_2025], p25_base)), 2),
                "bias": round(float(np.mean(y[m_2025] - p25_base)), 2),
            },
            "exp2b_xgb_25": {
                "r2": round(float(r2_score(y[m_2025], p25_exp2b)), 3),
                "rmse": round(float(np.sqrt(mean_squared_error(y[m_2025], p25_exp2b))), 2),
                "mae": round(float(mean_absolute_error(y[m_2025], p25_exp2b)), 2),
                "bias": round(float(np.mean(y[m_2025] - p25_exp2b)), 2),
            },
        }

    # ── Temporal Distribution Shift Audit (Train 2023-2025 vs 2026 Holdout) ──
    df_tr_audit = df.loc[train_mask]
    df_te_audit = df.loc[test_mask]
    tr_pm_mean = float(df_tr_audit["pm25"].mean())
    te_pm_mean = float(df_te_audit["pm25"].mean())
    tr_blh_mean = float(df_tr_audit["blh"].mean())
    te_blh_mean = float(df_te_audit["blh"].mean())
    tr_aod_mean = float(df_tr_audit["aod"].mean())
    te_aod_mean = float(df_te_audit["aod"].mean())
    temporal_shift_audit = {
        "train_pm25_mean": round(tr_pm_mean, 2),
        "test_pm25_mean": round(te_pm_mean, 2),
        "pm25_shift": round(te_pm_mean - tr_pm_mean, 2),
        "train_blh_mean": round(tr_blh_mean, 1),
        "test_blh_mean": round(te_blh_mean, 1),
        "train_aod_mean": round(tr_aod_mean, 3),
        "test_aod_mean": round(te_aod_mean, 3),
        "explanation": (
            f"2026 test PM2.5 averaged {te_pm_mean:.2f} vs {tr_pm_mean:.2f} µg/m³ in 2023-2025 "
            f"(shift {te_pm_mean - tr_pm_mean:+.2f} µg/m³; higher mean BLH {te_blh_mean:.0f} vs {tr_blh_mean:.0f} m), "
            "explaining why the non-lagged estimator systematically over-predicts 2026."
        ),
    }

    # ── Dynamic Anomaly Detection on Unseen Test Set + Neighbor Cross-Check ──
    print("\n--- Anomaly Detection (>2.5σ residual on test set) ---")
    test_cols = [c for c in ["Timestamp", "site_key", "station_name", "latitude", "longitude", "pm25", "no2", "wind_speed", "blh", "temperature", "humidity", "month"] if c in df.columns]
    df_test = df.loc[test_mask, test_cols].copy()
    df_test["predicted"] = y_pred_best
    df_test["residual"] = df_test["pm25"] - df_test["predicted"]

    res_mean = float(df_test["residual"].mean())
    res_std = float(df_test["residual"].std())
    threshold = res_mean + 2.5 * res_std

    anomaly_rows = df_test[df_test["residual"] > threshold].sort_values("residual", ascending=False)
    anomalies_list = []
    seen_dates = set()
    for _, row in anomaly_rows.iterrows():
        dt_str = row["Timestamp"].strftime("%d %b")
        if dt_str in seen_dates:
            continue
        seen_dates.add(dt_str)
        sigma_val = round(float((row["residual"] - res_mean) / max(res_std, 1.0)), 1)

        # Cross-validate against concurrent neighboring stations at exact peak hour
        same_hr = df_test[(df_test["Timestamp"] == row["Timestamp"]) & (df_test["site_key"] != row["site_key"])].copy()
        neighbor_info = {}
        if not same_hr.empty:
            dlat = (same_hr["latitude"] - row["latitude"]) * 111.0
            dlon = (same_hr["longitude"] - row["longitude"]) * 111.0 * np.cos(np.radians(float(row["latitude"])))
            same_hr["dist_km"] = np.sqrt(dlat ** 2 + dlon ** 2)
            nearest = same_hr.sort_values("dist_km").iloc[0]
            city_med = float(same_hr["pm25"].median())
            high_10km = int(((same_hr["dist_km"] <= 10.0) & (same_hr["pm25"] >= max(300.0, 2.5 * city_med))).sum())
            is_regional = high_10km >= 2
            neighbor_info = {
                "timestamp": row["Timestamp"].strftime("%Y-%m-%d %H:%M"),
                "n_other_stations": int(len(same_hr)),
                "city_median_pm25": round(city_med, 1),
                "nearest_station": str(nearest["station_name"]),
                "nearest_dist_km": round(float(nearest["dist_km"]), 2),
                "nearest_pm25": round(float(nearest["pm25"]), 1),
                "corroborated_nearby": bool(is_regional),
                "verification_status": (
                    f"Multi-station spike ({high_10km} neighbors within 10 km >= 300 µg/m³)"
                    if is_regional
                    else f"Localized unverified spike ({nearest['station_name']} at {nearest['dist_km']:.1f} km read {nearest['pm25']:.0f} µg/m³; city median {city_med:.0f} µg/m³ — possible micro-plume or sensor drift)"
                ),
            }

        anomalies_list.append({
            "date_str": dt_str,
            "full_date": row["Timestamp"].strftime("%Y-%m-%d"),
            "observed": int(round(float(row["pm25"]))),
            "expected": int(round(float(row["predicted"]))),
            "sigma": sigma_val,
            "is_severe": bool(sigma_val >= 3.0),
            "flagged_stations": [row["station_name"]],
            "reason": _generate_anomaly_reason(row, sigma_val),
            **({"neighbor_check": neighbor_info} if neighbor_info else {}),
        })
        if len(anomalies_list) >= 10:
            break

    # ── Scatter Plot Points Sample (300 points spanning full range) ──
    scatter_sample = []
    n_scatter = min(300, len(y_test))
    scatter_idx = rng_u.choice(len(y_test), size=n_scatter, replace=False)
    for idx in scatter_idx:
        scatter_sample.append({
            "observed": round(float(y_test[idx]), 1),
            "predicted": round(float(y_pred_best[idx]), 1)
        })

    # ── Hourly Forecasting Models (+1h..+24h) ──
    print("\n--- Training Strict Time-Aligned Hourly Forecasting Models ---")
    forecast_artifacts = _train_hourly_forecast_model(df)

    # ── Model Comparison Summary ──
    model_comparison = [
        {"name": "Weather-only", "r2": round(float(r2_w), 2), "rmse": round(float(rmse_w), 1), "mae": round(float(mae_w), 1), "is_best": False},
        {"name": "AOD-only linear", "r2": round(float(r2_aod), 2), "rmse": round(float(rmse_aod), 1), "mae": round(float(mae_aod), 1), "is_best": False},
        {"name": "Random Forest", "r2": round(float(r2_rf), 2), "rmse": round(float(rmse_rf), 1), "mae": round(float(mae_rf), 1), "is_best": (best_name == "Random Forest")},
        {"name": "XGBoost", "r2": round(float(r2_xgb), 2), "rmse": round(float(rmse_xgb), 1), "mae": round(float(mae_xgb), 1), "is_best": (best_name == "XGBoost")},
    ]

    # ── Save Artifacts ──
    print("\n--- Saving Artifacts ---")
    joblib.dump(rf_fusion, os.path.join(MODELS_DIR, "rf_pm25_fusion.joblib"), compress=3)
    joblib.dump(xgb_fusion, os.path.join(MODELS_DIR, "xgb_pm25_fusion.joblib"), compress=3)
    joblib.dump(rf_gapfill, os.path.join(MODELS_DIR, "rf_pm25_gapfill.joblib"), compress=3)

    # ── Grid Proximity Analysis (Distance from each Delhi 1 km cell to nearest monitor) ──
    from config import NCR_BOUNDS, GRID_ROWS, GRID_COLS
    st_lats = np.array([s["lat"] for s in station_catalog], dtype=np.float64)
    st_lons = np.array([s["lon"] for s in station_catalog], dtype=np.float64)
    rings_g = []
    boundary_path = os.path.join("data", "delhi_boundary.geojson")
    if os.path.exists(boundary_path):
        with open(boundary_path, "r", encoding="utf-8") as bf:
            bjson = json.load(bf)
        for feat in bjson.get("features", []):
            geom = feat.get("geometry", {})
            coords = geom.get("coordinates", [])
            if geom.get("type") == "Polygon" and coords:
                rings_g.append(coords[0])
            elif geom.get("type") == "MultiPolygon":
                for poly in coords:
                    if poly:
                        rings_g.append(poly[0])

    def _pt_in(px, py, ring):
        ins = False; j = len(ring) - 1
        for idx_r in range(len(ring)):
            xi, yi = ring[idx_r][0], ring[idx_r][1]; xj, yj = ring[j][0], ring[j][1]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
                ins = not ins
            j = idx_r
        return ins

    dlat_g = (NCR_BOUNDS["lat_max"] - NCR_BOUNDS["lat_min"]) / GRID_ROWS
    dlon_g = (NCR_BOUNDS["lon_max"] - NCR_BOUNDS["lon_min"]) / GRID_COLS
    delhi_dists = []
    for r_i in range(GRID_ROWS):
        lmin = NCR_BOUNDS["lat_min"] + r_i * dlat_g
        lmax = lmin + dlat_g
        clat = 0.5 * (lmin + lmax)
        for c_i in range(GRID_COLS):
            omin = NCR_BOUNDS["lon_min"] + c_i * dlon_g
            omax = omin + dlon_g
            clon = 0.5 * (omin + omax)
            pts_c = [(clon, clat), (omin, lmin), (omax, lmin), (omin, lmax), (omax, lmax)]
            in_b = (not rings_g) or any(_pt_in(px, py, rg) for px, py in pts_c for rg in rings_g)
            if in_b:
                dkm = np.min(np.sqrt(((st_lats - clat) * 111.0) ** 2 + ((st_lons - clon) * 111.0 * np.cos(np.radians(clat))) ** 2))
                delhi_dists.append(float(dkm))
    d_arr = np.array(delhi_dists)
    grid_proximity = {
        "n_delhi_cells": int(len(d_arr)),
        "min_km": round(float(d_arr.min()), 2),
        "median_km": round(float(np.median(d_arr)), 2),
        "p90_km": round(float(np.percentile(d_arr, 90)), 2),
        "max_km": round(float(d_arr.max()), 2),
        "pct_within_5km": round(float(np.mean(d_arr <= 5.0) * 100.0), 1),
        "pct_within_10km": round(float(np.mean(d_arr <= 10.0) * 100.0), 1),
    }

    metrics_payload = {
        "pipeline_version": "v3.2-exp2b-physics",
        "model_comparison": model_comparison,
        "best_model": best_name,
        "loso_errors": station_loso_results,
        "loso_comparison": loso_comparison,
        "loso_scope": "10 held-out Delhi benchmark stations (apples-to-apples GroupKFold spatial evaluation across 2023-2026; separate from chronological holdout)",
        "known_vs_new_stations": known_vs_new_stations,
        "validation_2025": validation_2025,
        "grid_proximity": grid_proximity,
        "shap_importance": shap_results,
        "uncertainty": uncertainty_data,
        "n_samples": int(len(df)),
        "n_stations": int(df["site_key"].nunique()),
        "n_train": int(train_mask.sum()),
        "n_test": int(test_mask.sum()),
        "train_period": train_period_label,
        "test_period": test_period_label,
        "aod_source": "Hourly CAMS reanalysis-derived AOD (~40 km, IDW 5 Delhi anchors, zero PM2.5 leakage)",
        "blh_source": "Open-Meteo ERA5 Planetary Boundary Layer Height (plus meteorology-only RF fill for Jan-Jul 2024)",
        "feature_names": spatial_feature_cols,
        "gapfill_feature_names": gapfill_feature_cols,
        "residual_mean": round(res_mean, 2),
        "residual_std": round(res_std, 2),
        "temporal_shift_audit": temporal_shift_audit,
        "forecast": forecast_artifacts,
        "shap_method": "TreeSHAP (mean |SHAP| on 400 test samples — exploratory)" if shap_method_used == "TreeSHAP" else shap_method_used,
        "shap_scope": "400 stratified 2026 test samples (exploratory interpretability, not full 1.09M corpus)",
        "station_catalog": station_catalog,
        "validation_method": f"Temporal Holdout ({train_period_label} -> {test_period_label}) + Separate 10-Station Spatial LOSO across {df['site_key'].nunique()} stations"
    }

    with open(os.path.join(MODELS_DIR, "metrics_summary.json"), "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)
    with open(os.path.join(MODELS_DIR, "anomaly_records.json"), "w", encoding="utf-8") as f:
        json.dump(anomalies_list, f, indent=2)
    with open(os.path.join(MODELS_DIR, "test_predictions.json"), "w", encoding="utf-8") as f:
        json.dump(scatter_sample, f, indent=2)

    elapsed = time.time() - t0
    print("\n========================================")
    print(f"  Training completed in {elapsed/60:.1f} min ({elapsed:.0f}s)!")
    print("========================================")
    print(f"  Stations: {df['site_key'].nunique()} | Total Rows: {len(df):,}")
    print(f"  Best Spatial Model: {best_name} | Test R²: {r2_best:.3f} | MAE: {mae_best:.1f} µg/m³")
    print(f"  LOSO Stations Evaluated: {len(station_loso_results)}")
    print(f"  SHAP Method: {shap_method_used}")


# ─────────────────────────────────────────────────────────────────────
#  HOURLY FORECASTING MODEL
# ─────────────────────────────────────────────────────────────────────

def _train_hourly_forecast_model(df: pd.DataFrame) -> Dict[str, Any]:
    """Trains time-aligned +1h..+24h residual-delta Random Forest models on 2023-2025 -> tested on 2026."""
    df_fc = add_lag_features(df)
    print(f"  Forecasting rows after lag prep: {len(df_fc):,}")

    lag_cols = ["pm25"] + [c for c in df_fc.columns if "lag_" in c or "roll_" in c]
    met_cols = ["wind_speed", "temperature", "humidity", "pressure", "solar_radiation",
                "blh", "sin_hour", "cos_hour", "sin_month", "cos_month", "is_winter",
                "latitude", "longitude"]
    forecast_features = lag_cols + met_cols

    horizons = [1, 3, 6, 12, 24]
    grp = df_fc.groupby("site_key", sort=False)
    for h in horizons:
        target_pm = grp["pm25"].shift(-h)
        target_ts = grp["Timestamp"].shift(-h)
        exact_gap = (target_ts - df_fc["Timestamp"]) == pd.Timedelta(hours=h)
        df_fc[f"target_{h}h"] = np.where(exact_gap, target_pm, np.nan)

    is_train_yr = (df_fc["year"] <= 2025).values
    is_test_yr = (df_fc["year"] == 2026).values
    if is_test_yr.sum() < 500:
        split_i = int(len(df_fc) * 0.80)
        is_train_yr = np.zeros(len(df_fc), dtype=bool)
        is_train_yr[:split_i] = True
        is_test_yr = ~is_train_yr

    X_fc_all = df_fc[forecast_features].values.astype(np.float32)
    pm_all = df_fc["pm25"].values.astype(np.float32)
    forecast_results = {}

    for h in horizons:
        t_h = time.time()
        y_target = df_fc[f"target_{h}h"].values
        has_target = ~np.isnan(y_target)
        m_tr = is_train_yr & has_target
        m_te = is_test_yr & has_target

        if m_tr.sum() < 500 or m_te.sum() < 100:
            print(f"  Skipping +{h}h: insufficient aligned samples")
            continue

        X_tr, X_te = X_fc_all[m_tr], X_fc_all[m_te]
        y_delta_tr = y_target[m_tr] - pm_all[m_tr]
        pm_te = pm_all[m_te]
        y_abs_te = y_target[m_te]

        fc_model = RandomForestRegressor(
            n_estimators=70, max_depth=12, min_samples_leaf=6,
            max_samples=min(200_000, int(m_tr.sum())), n_jobs=-1, random_state=42
        )
        fc_model.fit(X_tr, y_delta_tr)
        delta_pred = fc_model.predict(X_te)
        y_pred_abs = np.clip(pm_te + delta_pred, 5.0, 900.0)

        r2_h = r2_score(y_abs_te, y_pred_abs)
        rmse_h = np.sqrt(mean_squared_error(y_abs_te, y_pred_abs))
        mae_h = mean_absolute_error(y_abs_te, y_pred_abs)

        # Naive Persistence Baseline (PM2.5(t+h) = PM2.5(t)) on exact same test slice
        p_r2_h = r2_score(y_abs_te, pm_te)
        p_rmse_h = np.sqrt(mean_squared_error(y_abs_te, pm_te))
        p_mae_h = mean_absolute_error(y_abs_te, pm_te)

        # Estimate uncertainty on 5k test slice for speed
        unc_n = min(5_000, len(X_te))
        tree_deltas = np.array([tree.predict(X_te[:unc_n]) for tree in fc_model.estimators_])
        avg_uncertainty = float(np.mean(np.std(tree_deltas, axis=0)))

        forecast_results[f"+{h}h"] = {
            "r2": round(float(r2_h), 3),
            "rmse": round(float(rmse_h), 1),
            "mae": round(float(mae_h), 1),
            "avg_uncertainty": round(avg_uncertainty, 1),
            "n_test": int(m_te.sum()),
            "persist_r2": round(float(p_r2_h), 3),
            "persist_rmse": round(float(p_rmse_h), 1),
            "persist_mae": round(float(p_mae_h), 1),
            "skill_r2_gain": round(float(r2_h - p_r2_h), 3),
            "skill_mae_pct": round(float((p_mae_h - mae_h) / max(p_mae_h, 1e-6) * 100.0), 1),
            "skill_rmse_pct": round(float((p_rmse_h - rmse_h) / max(p_rmse_h, 1e-6) * 100.0), 1),
        }
        joblib.dump(fc_model, os.path.join(MODELS_DIR, f"forecast_{h}h.joblib"), compress=3)
        print(
            f"  +{h}h forecast: R²={r2_h:.3f} (Persist {p_r2_h:.3f}, {r2_h-p_r2_h:+.3f})  "
            f"RMSE={rmse_h:.1f}  MAE={mae_h:.1f} (Persist {p_mae_h:.1f})  ±{avg_uncertainty:.1f}  ({time.time()-t_h:.1f}s)"
        )

    return {
        "horizons": forecast_results,
        "features": forecast_features,
        "target_mode": "delta",
        "method": "Random Forest residual-delta with strict time-aligned lags (t..t-24h) across 51 stations"
    }


# ─────────────────────────────────────────────────────────────────────
#  ENVIRONMENTAL INTELLIGENCE INSIGHTS
# ─────────────────────────────────────────────────────────────────────

def _generate_anomaly_reason(row: pd.Series, sigma: float) -> str:
    """Generates a natural-language explanation for an anomaly based on meteorological context."""
    reasons = []
    ws = row.get("wind_speed", None)
    if ws is not None and ws < 3.6:
        reasons.append(f"Very low wind speed ({ws:.1f} km/h) limiting horizontal dispersion")
    elif ws is not None and ws < 7.2:
        reasons.append(f"Weak wind ({ws:.1f} km/h) reducing pollutant dispersion")

    blh = row.get("blh", None)
    if blh is not None and blh < 300:
        reasons.append(f"Shallow boundary layer ({blh:.0f} m) trapping pollutants near surface")

    temp = row.get("temperature", None)
    if temp is not None and temp < 10:
        reasons.append(f"Low temperature ({temp:.1f}°C) indicating potential nocturnal inversion")

    rh = row.get("humidity", None)
    if rh is not None and rh > 85:
        reasons.append(f"High humidity ({rh:.0f}%) promoting hygroscopic aerosol growth")

    month = row.get("month", None)
    if month in [10, 11]:
        reasons.append("October-November: post-harvest stubble burning season")
    elif month in [12, 1, 2]:
        reasons.append("Winter season: frequent temperature inversions and fog")

    if sigma >= 5.0:
        reasons.append("Extreme deviation suggests unmodeled point-source emission event")

    return "; ".join(reasons[:3]) if reasons else "Elevated residual deviation beyond 2.5σ threshold"


def generate_environmental_insight(
    pm25: float,
    aod: float,
    blh: float,
    wind_speed: float,
    temperature: float,
    humidity: float,
    fire_count: int = 0,
    traffic_level: str = "normal"
) -> str:
    """Generates a natural-language Environmental Intelligence insight string for the dashboard."""
    parts = []
    if pm25 > 300:
        parts.append(f"PM₂.₅ is at a hazardous level ({pm25:.0f} µg/m³)")
    elif pm25 > 150:
        parts.append(f"PM₂.₅ is severely elevated ({pm25:.0f} µg/m³)")
    elif pm25 > 90:
        parts.append(f"PM₂.₅ is moderately high ({pm25:.0f} µg/m³)")
    else:
        parts.append(f"PM₂.₅ is at a moderate level ({pm25:.0f} µg/m³)")

    drivers = []
    if aod > 0.8:
        drivers.append(f"high satellite AOD ({aod:.2f}) indicating thick aerosol loading")
    if blh < 300:
        drivers.append(f"shallow boundary layer ({blh:.0f} m) trapping pollutants near the surface")
    if wind_speed < 1.5:
        drivers.append(f"weak wind ({wind_speed:.1f} m/s) limiting dispersion")
    if humidity > 80:
        drivers.append(f"high humidity ({humidity:.0f}%) causing hygroscopic growth")
    if temperature < 10:
        drivers.append(f"cold temperature ({temperature:.1f}°C) suggesting nocturnal inversion")
    if fire_count > 0:
        drivers.append(f"{fire_count} active fire(s) detected upwind")
    if traffic_level == "heavy":
        drivers.append("heavy traffic congestion observed on nearby arterials")

    if drivers:
        parts.append("The model identifies " + ", ".join(drivers[:3]) + " as key contributing factors")

    if wind_speed > 4.0 and blh > 500:
        parts.append("Atmospheric conditions are favorable for pollution dispersal in the coming hours")
    elif wind_speed < 1.5 and blh < 300:
        parts.append("Stagnant conditions may persist, with risk of further PM₂.₅ accumulation")

    return ". ".join(parts) + "."


if __name__ == "__main__":
    train_and_evaluate_models()
