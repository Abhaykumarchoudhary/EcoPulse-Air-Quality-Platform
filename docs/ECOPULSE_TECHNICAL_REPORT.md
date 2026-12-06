# EcoPulse: Satellite-Fused Air Quality and Carbon Intelligence Platform
## Technical Architecture, Scientific Audit & Engineering Evaluation Report

**Document Reference:** ECOPULSE-TECH-2026-V3.0  
**Project:** Final Year Project (FYP) / Capstone Engineering  
**Lead Author & Engineer:** Abhay Kumar Choudhary & Research Team  
**Study Domain (Spatial Grid):** Urban Delhi Core (28.4270°N – 28.8330°N, 76.9350°E – 77.3956°E; 45 km × 45 km = 2,025 km², discretized into 45 × 45 = 2,025 prediction cells at 1.0 km × 1.0 km spacing; 1,404 cells intersecting NCT Delhi boundary: 1,234 interior + 170 boundary)  
**Carbon Inventory Scope:** NCT of Delhi (GADM `IND.25_1`), Jan 2021 – Jul 2026  
**System Repository:** https://github.com/Abhaykumarchoudhary/EcoPulse-Air-Quality-Platform

---

## 1. Executive Summary & Scientific Scope

Urban air quality monitoring in Delhi faces four core engineering challenges:
1. **Station Sparsity & Spatial Gaps:** Continuous Ambient Air Quality Monitoring Stations (DPCC / CPCB / IITM) give accurate point measurements, yet leave neighborhood micro-environments between monitors unmeasured.
2. **Columnar vs. Breathable Air Disconnect:** Satellite and reanalysis Aerosol Optical Depth (`AOD`) measures column-integrated light extinction rather than surface-level $\text{PM}_{2.5}$. Translating `AOD` into ground $\text{PM}_{2.5}$ requires boundary-layer depth (`BLH`), relative humidity (`RH`), wind advection, and temporal context.
3. **Optical Cloud/Haze Missingness:** Satellite optical retrievals (`MODIS MCD19A2`) frequently drop out during winter fog, cloud cover, and intense haze—requiring an AOD-free fallback model (`rf_pm25_gapfill.joblib`).
4. **Siloed Air Quality & Carbon Inventories:** Greenhouse gas inventories (`Climate TRACE`) are typically analyzed independently from ambient $\text{PM}_{2.5}$ trends.

### Key Scope & Methodological Clarifications (V3.0 Leakage-Free Standard)
- **Multi-Year Monitoring Archive:** **`1,094,930` deduplicated station-hour observations across `51` Delhi monitoring stations** (`2023-2025` train: `797,975` obs; Chronological Holdout Test: **`Jan 01, 2026 – Dec 03, 2026 (chronological holdout)`**, `296,955` obs—up to the latest available 2026 record rather than an incomplete full year).
- **Zero Target Leakage:** Historical AOD and BLH are derived exclusively from independent **hourly CAMS reanalysis-derived AOD** (`~40 km` resolution, IDW-interpolated across 5 Delhi anchors — reanalysis model data, not direct satellite or ground-station measurements) and **ERA5 Planetary Boundary Layer Height** (with meteorology-only gap-fill for the Jan–Jul 2024 ERA5 BLH gap), plus unit-harmonized station meteorology (`WS m/s -> km/h`, `BP mmHg -> hPa`). No `PM2.5` values are ever used to construct spatial fusion inputs.
- **Prediction Grid (`1 km` Output Spacing vs. Input Resolution) & Boundary-Cell Treatment:** The interactive map renders a **45 × 45 (`2,025`-cell) output prediction grid at `1.0 km × 1.0 km` spacing** (`45 km × 45 km = 2,025 km²`). Crucially, `1.0 × 1.0 km` is the **output prediction-grid spacing**, not the native spatial resolution of every input dataset (hourly CAMS reanalysis-derived AOD has `~40 km` resolution and ERA5 meteorology is regional reanalysis). Because NCT Delhi's administrative area is irregular (`~1,483 km²`), enabling **Mask with Delhi Boundary** classifies cells against `data/delhi_boundary.geojson` (center + 4 corners): **`1,234` interior cells** (`w = 1.0`), **`170` partially intersecting boundary cells** (`w = hits/5 ∈ [0.2, 0.8]`, outlined in dashed teal), and **`621` outside-Delhi cells** (`w = 0.0`, hidden). All **`1,404` Delhi-intersecting cells** are handled consistently across map rendering, CSV exports (`delhi_mask_status`, `delhi_overlap_weight`), and area-weighted spatial means (`Σ PM₂.₅·w / Σ w`).
- **Evaluated ML vs. Experimental Extended Forecasting:** Evaluated ML residual-delta models (`forecast_{1,3,6,12,24}h.joblib`) cover **`+1h` to `+24h`** with holdout metrics. Longer map cursor horizons (**`+36h` to `+72h`**) are **Experimental Extended NWP** forecasts (un-evaluated against holdout observations) blending `80%` Open-Meteo CAMS + ERA5 NWP with `20%` `+24h` RF anchor.

---

## 2. Historical Feature Availability vs. Live Architecture & Wind Layer

| Data Stream | Historical Feature Availability (`2023–2026`) | Live Dashboard Inference | Physical Role |
| :--- | :--- | :--- | :--- |
| **Aerosol Optical Depth (`aod`)** | Hourly CAMS reanalysis-derived AOD (`~40 km`, IDW 5 Delhi anchors) | Live Open-Meteo CAMS hourly reanalysis/forecast `aerosol_optical_depth` | Regional column aerosol loading proxy (vs direct 1 km MODIS `MCD19A2` target) |
| **Boundary-Layer Height (`blh`)** | Open-Meteo ERA5 BLH (met-only RF fill for Jan–Jul 2024) | Live Open-Meteo ERA5 `boundary_layer_height` | Vertical mixing volume; low winter BLH traps emissions near surface |
| **Ground PM₂.₅ & Meteorology** | 51 DPCC/CPCB/IITM CSVs deduplicated on `(site_key, Timestamp)` | WAQI CPCB + OpenAQ v3 deduplicated (>0.85 km separation) | Ground truth calibration & live neighborhood observations |
| **Active Fires & Traffic** | Seasonal context flags (`is_winter`, month cycles) | NASA FIRMS VIIRS NRT fires; Empirical corridor model (TomTom fallback) | Upwind biomass plumes & arterial rush-hour congestion context |

---

## 3. Benchmarking, Spatial Generalization & Explainability (Zero Leakage)

We keep **temporal generalization** (predicting an unseen future year at known stations) strictly separate from **spatial generalization** (predicting at unseen stations via GroupKFold LOSO):

### 3.1 Temporal Chronological Holdout (`2023–2025` Train → `Jan 01 – Dec 03, 2026` Test)

| Model Architecture | $R^2$ | RMSE ($\mu\text{g/m}^3$) | MAE ($\mu\text{g/m}^3$) | Scientific Observation |
| :--- | :---: | :---: | :---: | :--- |
| **Weather-only** | 0.14 | 67.7 | 50.8 | Evaluated |
| **AOD-only linear** | 0.00 | 75.9 | 60.3 | Evaluated |
| **Random Forest** | 0.26 | 62.9 | 42.2 | Evaluated |
| **XGBoost** | 0.26 | 62.8 | 41.8 | 🏆 Best |

*Why temporal $R^2 = 0.26$ without ground lags:* Coarse `~40 km` CAMS reanalysis AOD alone linear-correlates poorly (`R² = 0.00`) with hyper-local street/industrial spikes, and `2026` experienced an inter-annual shift (`residual mean = -21.88 µg/m³`, higher `mean BLH = 592.8 m`, and cleaner mean PM₂.₅ at core stations such as ITO `102.8 -> 83.4 µg/m³`). Adding non-linear tree interactions across BLH, meteorology, and location doubles explanatory skill (`0.14 -> 0.26`).

### 3.2 Spatial Generalization: 10-Station Leave-One-Station-Out (`LOSO` GroupKFold CV)
Each model is trained on the remaining `50` stations (`2023–2026`) and evaluated exclusively on all historical hours of the held-out station across **`10` Delhi benchmark stations** (mean LOSO **$R^2 = 0.637$**, mean **MAE = `36.7 µg/m³`**). *Note: evaluates spatial transfer to these 10 Delhi stations, kept strictly separate from the temporal holdout.*

| # | Held-out Benchmark Station | Observations ($n$) | Spatial LOSO MAE ($\mu\text{g/m}^3$) | Spatial LOSO $R^2$ | Profile |
| :---: | :--- | :---: | :---: | :---: | :--- |
| 1 | **Anand Vihar** | 30,986 | 44.9 | 0.551 | Worst hotspot (heavy freight/ISBT local spikes) |
| 2 | **Jahangirpuri** | 32,458 | 39.9 | 0.648 | Delhi benchmark station |
| 3 | **ITO** | 32,175 | 31.1 | 0.642 | Delhi benchmark station |
| 4 | **Wazirpur** | 33,272 | 36.6 | 0.684 | Delhi benchmark station |
| 5 | **Rohini** | 33,503 | 36.6 | 0.666 | Delhi benchmark station |
| 6 | **Dwarka Sec 8** | 33,539 | 33.5 | 0.630 | Delhi benchmark station |
| 7 | **Punjabi Bagh** | 32,512 | 36.8 | 0.654 | Delhi benchmark station |
| 8 | **R K Puram** | 32,618 | 37.3 | 0.597 | Delhi benchmark station |
| 9 | **Okhla Phase 2** | 33,307 | 29.2 | 0.735 | Delhi benchmark station |
| 10 | **Bawana** | 32,963 | 40.9 | 0.564 | Delhi benchmark station |

### 3.3 Explainability (`mean |SHAP|` via `TreeSHAP`)
Top global attributions computed over `400` held-out test observations (`XGBoost` best spatial model):

| Feature | Mean $|\text{SHAP}|$ ($\mu\text{g/m}^3$) | Physical Interpretation |
| :--- | :---: | :--- |
| **Month (cos)** (`cos_month`) | 38.282 | Driver of seasonal/diurnal boundary-layer & aerosol variance |
| **BLH** (`blh`) | 14.920 | Driver of seasonal/diurnal boundary-layer & aerosol variance |
| **Winter** (`is_winter`) | 7.933 | Driver of seasonal/diurnal boundary-layer & aerosol variance |
| **Hour (sin)** (`sin_hour`) | 7.655 | Driver of seasonal/diurnal boundary-layer & aerosol variance |
| **AOD** (`aod`) | 7.495 | Driver of seasonal/diurnal boundary-layer & aerosol variance |
| **Latitude** (`latitude`) | 6.189 | Driver of seasonal/diurnal boundary-layer & aerosol variance |

### 3.4 Conformalized Quantile Forest (`CQR`) Uncertainty — Non-Overlapping 2026 Split & Stratified Audit
- **Mutually Exclusive 2026 Calibration vs. Evaluation Split (`296,955` total rows):** The `2026` holdout array is randomly permuted once (`seed = 42`) and split into strictly **non-overlapping** partitions: **`n_cal = 5,000` calibration rows** (`perm_u[:5,000]`) used solely to compute `q_adj`, and **`n_eval = 20,000` disjoint evaluation rows** (`perm_u[5,000:25,000]`) used solely to measure empirical coverage and width — zero rows overlap between calibration and evaluation. The remaining `271,955` rows enter aggregate regression metrics & anomaly screening.
- **Coverage & Interval Width (`90%` Nominal):** Raw Quantile Forest coverage `55.6%` → **Calibrated CQR Coverage:** **`90.7%`** (`q_adj = ±32.7 µg/m³` widening adjustment; **Average Full Width = `163.2 µg/m³`**, half-width `±81.6 µg/m³`).

#### Stratified Coverage Audit (Reveals Episode Undercoverage Hidden by Aggregate Mean)
| Stratum | Sample Count ($n$) | Empirical 90% Coverage | Avg Full Width ($\mu\text{g/m}^3$) |
| :--- | :---: | :---: | :---: |
| Winter (Nov-Feb) | 5,584 | 81.1% | 253.3 |
| Summer (Mar-Jun) | 7,239 | 94.4% | 137.2 |
| Monsoon (Jul-Sep) | 4,919 | 96.6% | 88.0 |
| Post-Monsoon (Oct) | 2,258 | 90.2% | 187.7 |
| Good / Sat (<=60) | 10,441 | 94.6% | 121.0 |
| Mod / Poor (61-120) | 5,349 | 88.2% | 177.9 |
| Very Poor (121-250) | 3,490 | 85.7% | 241.7 |
| Severe (>250) | 720 | 77.2% | 286.2 |

*Key finding:* Aggregate coverage (`90.7%`) masks modest over-coverage in Monsoon (`96.6%`) and slight under-coverage during Winter inversions (`81.1%`) and Severe `>250 µg/m³` episodes (`77.2%`) — highlighting Mondrian/regime-conditional CQR as high-value future work.

---

## 4. Short-Term Evaluated ML Forecasts (`+1h` to `+24h`) vs. Experimental Extended NWP (`+36h` to `+72h`)
### 4.1 Part A — Evaluated Trained ML Models (`+1h` to `+24h`)
Trained via strict time-aligned residual-delta Random Forests (`y(t+h) - y(t)`) using past `24h` PM₂.₅ lags, rolling statistics (`shifted_1`), meteorology, and coordinates (without AOD, evaluated on unseen `Jan 01 – Dec 03, 2026`):

| Horizon | Test $R^2$ | RMSE ($\mu\text{g/m}^3$) | MAE ($\mu\text{g/m}^3$) | Tree Ensemble $\pm\sigma$ | Test Samples ($n$) | Validation Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **+1h** | 0.911 | 21.7 | 12.3 | ±4.8 | 290,989 | ✅ Evaluated ML Forecast |
| **+3h** | 0.779 | 34.0 | 20.8 | ±10.2 | 281,722 | ✅ Evaluated ML Forecast |
| **+6h** | 0.683 | 40.9 | 26.0 | ±15.2 | 269,993 | ✅ Evaluated ML Forecast |
| **+12h** | 0.630 | 44.2 | 28.8 | ±16.1 | 250,933 | ✅ Evaluated ML Forecast |
| **+24h** | 0.594 | 46.3 | 30.4 | ±18.7 | 222,541 | ✅ Evaluated ML Forecast |

### 4.2 Part B — Experimental Extended NWP Forecast (`+36h` to `+72h` — Un-Evaluated)
| Horizons | Status | Formulation |
| :--- | :--- | :--- |
| **`+36h, +48h, +60h, +72h`** | ⚠ **Experimental (No holdout metrics)** | `80%` Open-Meteo CAMS + ERA5 NWP forecast blended with `20%` `+24h` RF anchor & downwind plume advection; displayed in UI with `⚠ EXPERIMENTAL NWP` badge. |

---

## 5. Residual Anomaly Detection & Meteorological Simulator
- **Standardized Residual Threshold Math:** On `2026` predictions (`μ = -21.88 µg/m³`, `σ = 58.88 µg/m³`), one-sided upper anomalies are flagged where `(residual > μ + 2.5σ)` (`125.32 µg/m³`). Standardized z-scores are computed relative to the residual mean (`z = (residual - μ) / σ`), with `z ≥ 3.0σ` marked severe. For the peak flagged episode on `2026-03-26` at `ITO` (`observed = 897`, `expected = 114`, `residual = +783`), `z = (783 - (-21.88)) / 58.88 = 13.7σ` (zero-centered unshifted value would be `13.3σ`).
- **Sensitivity Simulator:** Perturbs baseline PM₂.₅ using explicit empirical sensitivity coefficients (wind `-0.35`, BLH `-0.42`, RH `+0.25`, temperature `-1.8 µg/m³ per °C`). Clearly labeled **Sensitivity analysis, not a chemical transport model**.

---

## 6. Carbon Emissions Intelligence (`Climate TRACE v5.11.0`)
- **Dataset Scope:** `emissions_co2e_100yr_v5_11_0.csv` (**Climate TRACE v5.11.0**), Geography: **`IND.25_1` (NCT of Delhi)**, Period: **`Jan 2021 – Jul 2026`**, Unit: **`Mt CO₂e` (100-yr GWP)**. (Note: NCT Delhi totals are distinct from broader multi-state NCR boundaries.)
- **Sector Totals (`2021–2026` cumulative NCT Delhi):** `Transport` (`50.7 Mt`, `60.7%`), `Buildings` (`17.4 Mt`, `20.8%`), `Power` (`9.1 Mt`, `10.9%`), `Industry/Manufacturing` (`4.6 Mt`, `5.5%`), `Agriculture` (`1.6 Mt`, `2.0%`). *(Direct Climate TRACE sector taxonomy; `agriculture` is no longer mapped to Waste.)*
- **Combined Insights:** Cross-sector monthly correlations with PM₂.₅ (`Power 0.68`, `Transport 0.41`, `Industry 0.37`, `Buildings -0.12`) are presented strictly as **indicative winter/seasonal co-variance, not chemical causality**.

---

## 7. Appendix A: Complete 51-Station Catalog & Data Cleaning Methodology
### Data Cleaning Protocol
1. Header encoding normalization (`clean_column_names`) across DPCC, CPCB, and IITM CSV exports.
2. Physical unit harmonization matching live Open-Meteo telemetry: wind speed converted `m/s -> km/h (×3.6)`, barometric pressure `mmHg -> hPa (×1.33322)`, with physical range bounds (`PM₂.₅ ∈ [5, 900] µg/m³`, `T ∈ [-2, 52] °C`, `RH ∈ [2, 100]%`).
3. Exact deduplication by `(site_key, Timestamp)` (`1,104,435 -> 1,094,930` valid hourly rows across `149` CSV files spanning `51` stations).
4. Collocation with Open-Meteo CAMS AOD + ERA5 reanalysis via 5-anchor Inverse Distance Weighting (`IDW`), followed by **train-only median fallback** (`2023–2025`) to prevent preprocessing leakage.

### Verified 51-Station Inventory (`2023–2026`)
| # | Site Key | Station Name | Agency | Latitude | Longitude | CSV Files | Valid Hours | Mean PM₂.₅ (µg/m³) |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `site_5024` | Alipur | DPCC | 28.8157 | 77.1525 | 4 | 32,598 | 97.2 |
| 2 | `site_301` | Anand Vihar | DPCC | 28.6508 | 77.3152 | 4 | 30,986 | 122.8 |
| 3 | `site_1420` | Ashok Vihar | DPCC | 28.6957 | 77.1813 | 4 | 32,729 | 100.9 |
| 4 | `site_108` | Aya Nagar | IITM | 28.4829 | 77.1267 | 4 | 31,723 | 80.3 |
| 5 | `site_100409` | Badarpur | DPCC | 28.5015 | 77.3023 | 1 | 1,348 | 96.0 |
| 6 | `site_1560` | Bawana | DPCC | 28.7758 | 77.0463 | 4 | 32,963 | 117.8 |
| 7 | `site_100408` | Burari | DPCC | 28.7536 | 77.2016 | 1 | 1,374 | 107.8 |
| 8 | `site_104` | Burari Crossing | IITM | 28.7256 | 77.2034 | 4 | 32,266 | 97.6 |
| 9 | `site_100410` | Chhawla | DPCC | 28.5624 | 76.9994 | 2 | 6,177 | 39.3 |
| 10 | `site_6079` | Commonwealth Complex | DPCC | 28.6130 | 77.2797 | 1 | 1,267 | 105.7 |
| 11 | `site_118` | DTU | CPCB | 28.7497 | 77.1163 | 4 | 32,143 | 77.9 |
| 12 | `site_6078` | Delhi Cantonment | DPCC | 28.5961 | 77.1319 | 1 | 5,984 | 28.4 |
| 13 | `site_1421` | Dr. Karni Singh Range | DPCC | 28.4997 | 77.2671 | 4 | 33,117 | 93.2 |
| 14 | `site_1422` | Dwarka Sec 8 | DPCC | 28.5769 | 77.0759 | 4 | 33,539 | 101.2 |
| 15 | `site_100418` | Ghoga | DPCC | 28.8428 | 77.0558 | 1 | 1,211 | 96.6 |
| 16 | `site_100413` | Ghummanhera | DPCC | 28.5508 | 76.8907 | 1 | 1,294 | 97.3 |
| 17 | `site_6080` | IGNOU Maidan Garhi | DPCC | 28.4976 | 77.2022 | 1 | 6,183 | 46.2 |
| 18 | `site_114` | IHBAS Dilshad Garden | CPCB | 28.6812 | 77.3025 | 4 | 32,110 | 77.2 |
| 19 | `site_117` | ITO | CPCB | 28.6286 | 77.2410 | 4 | 32,175 | 98.9 |
| 20 | `site_1424` | JLN Stadium | DPCC | 28.5828 | 77.2344 | 4 | 32,719 | 85.7 |
| 21 | `site_6076` | JNU | DPCC | 28.5402 | 77.1662 | 1 | 6,358 | 64.9 |
| 22 | `site_1423` | Jahangirpuri | DPCC | 28.7330 | 77.1720 | 4 | 32,458 | 123.2 |
| 23 | `site_100412` | Jharoda Kalan | DPCC | 28.6476 | 76.9475 | 1 | 1,227 | 85.7 |
| 24 | `site_100415` | Karala | DPCC | 28.7383 | 77.0324 | 1 | 1,283 | 99.7 |
| 25 | `site_100407` | Maidan Garhi | DPCC | 28.4944 | 77.1934 | 1 | 1,304 | 92.3 |
| 26 | `site_1425` | Major Dhyan Chand Stadium | DPCC | 28.6125 | 77.2374 | 4 | 32,560 | 92.1 |
| 27 | `site_122` | Mandir Marg | DPCC | 28.6341 | 77.2005 | 4 | 30,439 | 91.2 |
| 28 | `site_1561` | Mundka | DPCC | 28.6824 | 77.0305 | 4 | 33,049 | 114.7 |
| 29 | `site_100423` | NIH Narela | DPCC | 28.8527 | 77.0928 | 1 | 1,277 | 140.6 |
| 30 | `site_115` | NSIT Dwarka | CPCB | 28.6091 | 77.0325 | 4 | 31,995 | 90.3 |
| 31 | `site_6077` | NSUT Jaffarpur | DPCC | 28.5876 | 76.9128 | 1 | 6,407 | 74.7 |
| 32 | `site_1427` | Najafgarh | DPCC | 28.5727 | 76.9334 | 4 | 31,997 | 80.3 |
| 33 | `site_100422` | Nangloi | DPCC | 28.6819 | 77.0677 | 1 | 1,265 | 113.8 |
| 34 | `site_1426` | Narela | DPCC | 28.8206 | 77.1011 | 4 | 33,671 | 103.7 |
| 35 | `site_1429` | Nehru Nagar | DPCC | 28.5668 | 77.2514 | 4 | 32,933 | 110.9 |
| 36 | `site_1428` | Okhla Phase 2 | DPCC | 28.5313 | 77.2707 | 4 | 33,307 | 94.9 |
| 37 | `site_1431` | Patparganj | DPCC | 28.6202 | 77.2877 | 4 | 32,947 | 100.4 |
| 38 | `site_125` | Punjabi Bagh | DPCC | 28.6683 | 77.1167 | 4 | 32,512 | 112.2 |
| 39 | `site_1563` | Pusa | DPCC | 28.6370 | 77.1722 | 4 | 33,024 | 89.3 |
| 40 | `site_124` | R K Puram | DPCC | 28.5648 | 77.1744 | 4 | 32,618 | 110.2 |
| 41 | `site_1430` | Rohini | DPCC | 28.7327 | 77.1188 | 4 | 33,503 | 112.1 |
| 42 | `site_113` | Shadipur | CPCB | 28.6515 | 77.1581 | 4 | 32,368 | 103.6 |
| 43 | `site_119` | Siri Fort | CPCB | 28.5504 | 77.2159 | 5 | 30,468 | 100.0 |
| 44 | `site_1432` | Sonia Vihar | DPCC | 28.7101 | 77.2462 | 4 | 32,811 | 102.1 |
| 45 | `site_1562` | Sri Aurobindo Marg | DPCC | 28.5283 | 77.1893 | 4 | 33,275 | 78.2 |
| 46 | `site_6081` | Talkatora Garden | DPCC | 28.6226 | 77.1939 | 1 | 6,170 | 67.1 |
| 47 | `site_100417` | Tikri Kalan | DPCC | 28.6836 | 76.9682 | 1 | 1,194 | 100.4 |
| 48 | `site_100416` | Uttam Nagar | DPCC | 28.6219 | 77.0580 | 1 | 1,102 | 118.1 |
| 49 | `site_100411` | Vasundhara Enclave | DPCC | 28.6004 | 77.3193 | 1 | 1,314 | 85.8 |
| 50 | `site_1435` | Vivek Vihar | DPCC | 28.6721 | 77.3138 | 4 | 32,916 | 107.7 |
| 51 | `site_1434` | Wazirpur | DPCC | 28.7005 | 77.1656 | 4 | 33,272 | 118.1 |
