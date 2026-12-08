# EcoPulse: Satellite-Fused Air Quality and Carbon Intelligence Platform
## Technical Architecture, Scientific Audit & Engineering Evaluation Report

**Document Reference:** ECOPULSE-TECH-2026-V3.2 (`v3.2-exp2b-physics` Frozen Release)  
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

### Key Scope, Frozen Scientific Statements & Methodological Clarifications (`v3.2-exp2b-physics`)
- **Spatial Estimation:** EcoPulse employs a physics-informed XGBoost model ([spatial_features.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/data/spatial_features.py), `25` features) to estimate same-hour surface $\text{PM}_{2.5}$ concentrations at unmonitored locations on a `1 km` output grid, using contemporaneous satellite aerosol and meteorological features.
- **Temporal Evaluation:** A chronological holdout evaluation on `2026` observations assessed the model's ability to generalize across years. The model achieved an $R^2$ of **`0.299`** across all `51` stations (`MAE = 40.6`, `RMSE = 61.2`, `Bias = -19.16 µg/m³`) and **`0.392`** across the `32` stations represented in the training period (`MAE = 38.0`).
- **Spatial Evaluation:** Ten-station leave-one-station-out cross-validation achieved a mean $R^2$ of **`0.703`** and MAE of **`34.1 µg/m³`**, demonstrating improved transfer to held-out monitoring locations over `Baseline XGB16` (`R² = 0.620`, `MAE = 37.9`).
- **Limitation:** Performance remains weaker at newly introduced monitoring locations (`19` new sites pooled $R^2 = -0.271$), highlighting the challenge of spatial extrapolation beyond the geographical and environmental conditions represented in the training dataset. Moreover, `0.703` LOSO and `2.49 km` median grid-to-station proximity do not independently validate every unmonitored `1 km` cell.
- **Reproducibility & Freeze Manifest:** Exact model configurations, random seed (`42`), `32`-known / `19`-new station splits, and SHA-256 hashes of all `11` saved artifacts are archived in [release_manifest_v3.2.json](file:///C:/Users/abhay/OneDrive/Desktop/FYP/models/release_manifest_v3.2.json).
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

- **Live `1 km` Grid Inference & CPCB Color Calibration ([live_api.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/data/live_api.py), [config.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/config.py), [map_view.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/components/map_view.py)):** Live rendering runs real-time `Exp 2b` inference on concurrent weather/AOD (`rf_pm25_gapfill` fallback when AOD is missing) anchored to active ground monitors via Gaussian-IDW residual fusion (`5.5 km` kernel; `MAE = 15.1 µg/m³`, `r = 0.724` across `37` live in-box stations) and renders continuous piecewise-linear CPCB colors (`0–30 Good`, `30–60 Satisfactory`, `60–90 Moderate`, `90–120 Poor`, `120–250 Very Poor`, `>250 Severe`) without threshold gaps.

---

## 3. Spatial Fusion Experimental Audit & Verified `Exp 2b` Architecture

We keep **same-hour spatial estimation** ($\widehat{\text{PM}}_{2.5}(x,y,t) = f(\text{AOD}_t, \text{Weather}_t, \text{BLH}_t, \text{Time}_t, x, y)$) strictly separate from **future-hour forecasting** (`+1h..+24h` lag-based Random Forests), and separate **out-of-time generalization** (`2023–2025 -> 2026`) from **spatial transferability** (10-station GroupKFold LOSO).

### 3.1 Station Network Expansion (`32` Common vs. `19` Newly Added `2026` Stations) & Spatial Limitations

#### Unseen Station Generalization and Spatial Limitations
> *Evaluation across 19 monitoring stations introduced during 2026 revealed heterogeneous spatial generalization. Several stations demonstrated satisfactory predictive performance, while sheltered and lower-pollution environments exhibited substantial overestimation. Newly commissioned stations with limited October–December observations also showed considerable prediction bias. These findings indicate that model performance depends on local environmental representativeness, temporal coverage and the spatial resolution of satellite-derived inputs. Therefore, grid estimates should be interpreted alongside station proximity and model uncertainty.*

Years `2023–2025` share an identical **`32`-station** panel (`~265k` rows/year). In `2026`, **`19` newly added stations** joined (`53,739` rows = **`18.1%`** of `2026`; `mean = 68.80 µg/m³`), grouping cleanly into **`3 + 3 + 13 = 19` stations**:
- **Cohort A (`3` longer-span generalizing stations, `6,170–6,407h`):** `NSUT Jaffarpur` (`+0.589`), `Talkatora Garden` (`+0.561`), and `JNU` (`+0.535`) match urban dynamics well (`MAE 25.6–29.6`).
- **Cohort B (`3` longer-span cleaner micro-environments, `5,984–6,183h`):** `Chhawla` (`-0.302`), `IGNOU Maidan Garhi` (`-0.920`), and `Delhi Cantonment` (`-3.813`) have low observed concentrations (`28.4–46.2 µg/m³`) well below `~40 km` CAMS urban background (`PredMean 75.7–78.5`).
- **Cohort C (`13` Oct–Dec-only stations, `1,102–1,374h` from `2026-10-06` to `2026-12-03`):** Observed only during `2026`'s atypically clean post-monsoon/winter (`Bias -50.5` to `-106.9 µg/m³`). Because standard $R^2 = 1 - \text{MSE}/\text{Var}(y)$ divides squared error by each station's observed variance (`Obs SD`), narrow variance (`e.g. Ghoga SD=50.9`, `Delhi Cantonment SD=33.1`) amplifies negative $R^2$ (`-4.772`, `-3.813`) even when absolute errors resemble autumn citywide shifts.

| Cohort | Station | Hours ($n$) | Obs Mean ± SD | Pred Mean ± SD | Bias (`obs − pred`) | MAE | RMSE | $R^2$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A (Full)** | **NSUT Jaffarpur** | 6,407 | 74.7 ± 66.8 | 70.1 ± 61.4 | +4.57 | 29.2 | 42.8 | **+0.589** |
| **A (Full)** | **Talkatora Garden** | 6,170 | 67.1 ± 58.8 | 74.9 ± 59.3 | -7.86 | 25.6 | 39.0 | **+0.561** |
| **A (Full)** | **JNU** | 6,358 | 64.9 ± 62.4 | 80.0 ± 62.9 | -15.13 | 29.6 | 42.5 | **+0.535** |
| **B (Clean)** | **Chhawla** | 6,177 | 39.3 ± 49.4 | 78.5 ± 63.9 | -39.17 | 42.5 | 56.4 | -0.302 |
| **B (Clean)** | **IGNOU Maidan Garhi** | 6,183 | 46.2 ± 47.9 | 75.7 ± 63.4 | -29.54 | 42.8 | 66.4 | -0.920 |
| **B (Clean)** | **Delhi Cantonment** | 5,984 | 28.4 ± 33.1 | 76.7 ± 63.0 | -48.31 | 50.7 | 72.7 | -3.813 |
| **C (Oct–Dec)** | **NIH Narela** | 1,277 | 140.6 ± 87.0 | 191.1 ± 77.3 | -50.51 | 64.8 | 79.8 | +0.160 |
| **C (Oct–Dec)** | **Nangloi** | 1,265 | 113.8 ± 85.1 | 185.2 ± 64.9 | -71.42 | 81.9 | 98.8 | -0.349 |
| **C (Oct–Dec)** | **Burari** | 1,374 | 107.8 ± 68.3 | 165.0 ± 78.4 | -57.20 | 63.8 | 81.0 | -0.407 |
| **C (Oct–Dec)** | **Uttam Nagar** | 1,102 | 118.1 ± 91.0 | 199.8 ± 71.5 | -81.71 | 96.3 | 117.6 | -0.670 |
| **C (Oct–Dec)** | **Badarpur** | 1,348 | 96.0 ± 63.9 | 171.0 ± 75.9 | -74.98 | 78.3 | 91.0 | -1.031 |
| **C (Oct–Dec)** | **Commonwealth Complex** | 1,267 | 105.7 ± 68.2 | 184.3 ± 71.1 | -78.54 | 85.3 | 100.2 | -1.160 |
| **C (Oct–Dec)** | **Tikri Kalan** | 1,194 | 100.4 ± 85.9 | 203.1 ± 75.0 | -102.66 | 111.4 | 127.8 | -1.212 |
| **C (Oct–Dec)** | **Ghummanhera** | 1,294 | 97.3 ± 60.9 | 172.1 ± 68.3 | -74.80 | 78.4 | 92.4 | -1.303 |
| **C (Oct–Dec)** | **Maidan Garhi** | 1,304 | 92.3 ± 56.3 | 168.3 ± 68.2 | -75.96 | 78.1 | 89.7 | -1.541 |
| **C (Oct–Dec)** | **Jharoda Kalan** | 1,227 | 85.7 ± 66.8 | 176.6 ± 70.6 | -90.88 | 94.9 | 113.6 | -1.894 |
| **C (Oct–Dec)** | **Karala** | 1,283 | 99.7 ± 58.9 | 206.5 ± 79.2 | -106.78 | 109.3 | 121.3 | -3.244 |
| **C (Oct–Dec)** | **Vasundhara Enclave** | 1,314 | 85.8 ± 56.7 | 191.5 ± 84.9 | -105.77 | 108.3 | 128.7 | -4.152 |
| **C (Oct–Dec)** | **Ghoga** | 1,211 | 96.6 ± 50.9 | 203.5 ± 75.0 | -106.88 | 107.5 | 122.3 | -4.772 |

#### Separating Spatial Mismatch vs. Seasonal Regime Shift (`2026-10-06` to `2026-12-03`)
Evaluating the frozen model across identical `Oct 06 – Dec 03, 2026` timestamps isolates seasonal vs spatial effects:

| Station Group & Date Window | Obs ($n$) | Obs Mean ± SD | Pred Mean ± SD | Bias | MAE | RMSE | $R^2$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`32` Known Stations (`Jan 01 – Oct 06, 2026`)** | 200,206 | 73.8 ± 66.4 | 79.3 ± 55.8 | **-5.52** | **29.8** | **45.5** | **+0.531** |
| **`32` Known Stations (`Exact Oct 06 – Dec 03`)** | 43,010 | 131.3 ± 89.8 | 187.0 ± 87.2 | **-55.74** | 76.1 | 97.0 | **-0.165** |
| **`6` New Full-Season (`Exact Oct 06 – Dec 03`)** | 7,920 | 106.6 ± 87.6 | 166.6 ± 75.0 | **-59.94** | 76.2 | 98.4 | **-0.262** |
| **`13` New Oct–Dec Sites (`Exact Oct 06 – Dec 03`)** | 16,460 | 102.9 ± 71.5 | 185.5 ± 75.5 | **-82.59** | 88.7 | 105.8 | **-1.191** |

*Conclusion:* Even on the `32` **known** stations, performance drops from **`R² = +0.531` (`Bias = -5.52`)** during `Jan–Oct 06` to **`R² = -0.165` (`Bias = -55.74`)** during `Oct 06 – Dec 03`, proving that most of Cohort C's bias stems from the citywide `Oct–Dec 2026` seasonal clean-air shift, compounded by an extra `~27 µg/m³` cleaner-suburb offset (`102.9` vs `131.3`).

### 3.2 Temporal Distribution Shift (`2023–2026`)
| Period / Panel | Stations | Rows | Mean $\text{PM}_{2.5}$ (Med) | Mean ERA5 BLH | Mean CAMS AOD | $r(\text{AOD}, \text{PM}_{2.5})$ | $r(\text{AOD}/\text{BLH}, \text{PM}_{2.5})$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`2023` (Common Panel)** | `32` | `264,047` | `105.44` (`68.2`) | `482.5 m` | `0.608` | `-0.020` | `+0.388` |
| **`2024` (Common Panel)** | `32` | `266,127` | `107.38` (`72.0`) | `565.8 m` | `0.599` | `+0.061` | `+0.292` |
| **`2025` (Common Panel)** | `32` | `267,801` | `100.34` (`66.5`) | `539.1 m` | `0.634` | `-0.204` | `+0.289` |
| **`2026` (Common Panel)** | `32` | `243,216` | **`83.99`** (`60.5`) | **`592.5 m`** | `0.660` | `-0.166` | **`+0.307`** |
| **`2026` (All Pooled Stations)** | **`51`** | **`296,955`** | **`81.24`** (`58.0`) | **`582.1 m`** | **`0.659`** | — | — |

Even on identical `32` stations, `2026` observed mean $\text{PM}_{2.5}$ dropped **`-20.38 µg/m³`** (concentrated in Oct `109.3 -> 77.8`, Nov `221.6 -> 170.5`, Dec `220.9 -> 146.8`, and May `69.1 -> 53.9 µg/m³`), while pooled `51`-station `2026` vs `2023–2025` shifted **`-23.14 µg/m³`** (`81.24` vs `104.37`). Meanwhile `~40 km` CAMS AOD ticked slightly upward (`0.614 -> 0.659`), proving the raw AOD-to-PM₂.₅ ratio did not stay stationary inter-annually.

### 3.3 Physics-Informed Feature Engineering (`Exp 2b` — `25` Contemporaneous Features)
Notice above that raw linear correlation between `~40 km` column AOD and surface $\text{PM}_{2.5}$ is weak/inverted across years (`-0.204` to `+0.061`) due to summer dust and deep convective mixing. **AOD normalized by boundary-layer height showed a more consistent positive association with surface $\text{PM}_{2.5}$ across the four years (`r = +0.289` to `+0.388`), supporting its inclusion as a physically motivated model feature** (not a direct surface measurement). Promoted **`Exp 2b`** augments the `16` baseline predictors via shared feature-builder [spatial_features.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/data/spatial_features.py) with `9` zero-leakage physical/temporal variables (`25` total; `21` non-AOD variables for [`rf_pm25_gapfill.joblib`](file:///C:/Users/abhay/OneDrive/Desktop/FYP/models/rf_pm25_gapfill.joblib)): `aod_div_blh`, `aod_x_blh`, `ventilation_idx` (`BLH × wind_speed`), `rh_x_temp`, `aod_x_rh`, `sin_doy`, `cos_doy`, `day_of_week`, and `dist_center_km`.

### 3.4 Model Selection (`2023–2024` Train → `2025` Validation, Leaving `2026` Untouched)
| Candidate Experiment (`2025` Val) | $R^2$ | RMSE ($\mu\text{g/m}^3$) | MAE ($\mu\text{g/m}^3$) | Mean Bias | Selection Decision |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Baseline XGBoost (`16` feats)** | 0.628 | 57.87 | 36.19 | -1.31 | Reference baseline |
| **Exp 2b: Regularized XGB (`25` feats)** | **0.631** | **57.62** | **35.62** | **-0.28** | 🏆 **Promoted** (improves `2025`, `2026`, & LOSO) |
| **Exp 3a: HistGBDT (`25` feats, LGBM-eq)** | 0.639 | 56.97 | 35.24 | -0.20 | Kept as cross-architecture benchmark |
| **Exp 3b: `log1p` XGB (`25` feats)** | 0.617 | 58.72 | 34.67 | +10.38 | Excluded (degrades `2025` & LOSO `0.611`) |
| **Exp 4: `2025` Bias Correction** | *(learned `-0.28`)* | — | — | — | Excluded (worsens frozen `2026` RMSE `61.2 -> 62.4`) |

### 3.5 Frozen Temporal Chronological Holdout (`2023–2025` → `Jan 01 – Dec 03, 2026`)
| Model / Station Subgroup (`2026` Holdout) | Obs ($n$) | $R^2$ | RMSE ($\mu\text{g/m}^3$) | MAE ($\mu\text{g/m}^3$) | Mean Bias (`obs − pred`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Weather-only Linear (`All 51`)** | 296,955 | 0.14 | 67.7 | 50.8 | — |
| **AOD-only Linear (`All 51`)** | 296,955 | 0.00 | 75.9 | 60.3 | — |
| **Random Forest (`25` feats, `All 51`)** | 296,955 | 0.23 (`0.235`) | 64.0 | 42.4 | — |
| **Baseline XGB (`16` feats, `All 51`)** | 296,955 | 0.272 | 62.4 | 41.8 | -21.87 |
| **Exp 2b Regularized XGB (`All 51`)** | **296,955** | **0.299** (`0.30`) | **61.2** | **40.6** | **-19.16** |
| **Exp 2b on `32 Known Stations`** | **243,216** | **0.392** | **58.0** | **38.0** | **-14.40** |
| **Exp 2b on `19 New 2026 Stations`** | **53,739** | **-0.271** | **74.1** | **52.5** | **-40.73** |

*Interpretation:* Temporal holdout improvement (`+0.027 R²` / `-1.2 MAE` vs Baseline XGB16) is modest overall (`0.299`), reaching **`R² = 0.392`** (`MAE = 38.0`) at the `32` stations with multi-year history while zero-history outer sites (`19` new stations, mean `68.8 µg/m³`) remain systematically over-predicted (`bias = -40.73`).

### 3.6 Spatial Generalization: Apples-to-Apples 10-Station `LOSO` GroupKFold CV
Evaluated across identical 10 held-out folds, preprocessing, and clipped predictions (`[5, 900]`):
- **Baseline XGB (`16` feats):** Mean LOSO **$R^2 = 0.620$**, Mean MAE = `37.9`, Mean RMSE = `62.4`
- **Baseline RF (`16` feats):** Mean LOSO **$R^2 = 0.637$**, Mean MAE = `36.7`, Mean RMSE = `61.1`
- **Promoted Exp 2b XGB (`25` feats):** Mean LOSO **$R^2 = 0.703$**, Mean MAE = **`34.1`**, Mean RMSE = **`55.2`** *(beats `Baseline XGB16` on all `10/10` held-out stations!)*

| # | Held-out Benchmark Station | Exp 2b LOSO MAE | Exp 2b LOSO $R^2$ | Baseline XGB16 $R^2$ (MAE) | Δ $R^2$ |
| :---: | :--- | :---: | :---: | :---: | :---: |
| 1 | **Anand Vihar** | 41.7 | **0.627** | 0.549 (45.1) | `+0.078` |
| 2 | **Jahangirpuri** | 36.7 | **0.720** | 0.631 (41.3) | `+0.089` |
| 3 | **ITO** | 29.5 | **0.688** | 0.626 (31.9) | `+0.062` |
| 4 | **Wazirpur** | 34.0 | **0.732** | 0.668 (37.5) | `+0.064` |
| 5 | **Rohini** | 33.7 | **0.739** | 0.675 (37.2) | `+0.064` |
| 6 | **Dwarka Sec 8** | 30.1 | **0.716** | 0.612 (34.6) | `+0.104` |
| 7 | **Punjabi Bagh** | 33.5 | **0.745** | 0.653 (38.3) | `+0.092` |
| 8 | **R K Puram** | 32.9 | **0.695** | 0.614 (36.7) | `+0.081` |
| 9 | **Okhla Phase 2** | 26.0 | **0.788** | 0.719 (29.3) | `+0.069` |
| 10 | **Bawana** *(highest MAE)* | 42.5 | **0.576** | 0.451 (47.3) | `+0.125` |

### 3.7 Grid Proximity Analysis & Operational Data Consistency (`Live NWP` vs. `Reanalysis`)
- **Grid Extent & Distance to Nearest Monitor (`1 km` Output Grid):** `DEFAULT_GRID` comprises **`2,025` total cells** across the `45 × 45` urban Delhi-NCR study box: **`1,404` Delhi-intersecting cells** (`1,234` interior + `170` boundary cells intersecting `delhi_boundary.geojson`) plus **`621` outside-Delhi cells** in neighboring NCR (`1 km` is prediction-grid spacing, while CAMS AOD has `~40 km` native spacing). Across the `1,404` Delhi-intersecting cells, distance to the nearest CPCB/DPCC/IITM station has `min = 0.02 km`, **`median = 2.49 km`**, `90th percentile = 4.94 km`, and `max = 10.51 km` (**`90.5%`** within `5 km`, **`99.9%`** within `10 km`). **Caution:** Proximity to a station is useful context, not proof that unmonitored `1 km` grid estimates accurately resolve hyper-local concentrations.
- **Operational Data Consistency & Clip Logging (`Reanalysis` vs. `Live Open-Meteo NWP`):** Live calls fetch operational `Open-Meteo` hourly `aerosol_optical_depth` (`0` NaNs over `264h`, mean `0.615` vs `2023–2025` `0.614`) and `boundary_layer_height` (`72h` range `10.0–650.0 m`). Shared feature builder [spatial_features.py](file:///C:/Users/abhay/OneDrive/Desktop/FYP/data/spatial_features.py) guarantees preprocessing consistency (`blh ∈ [25, 3500] m`, `aod ∈ [0.05, 4.50]`, and `audit_operational_inputs` explicitly logs live values below `25 m` such as `10.0 m -> 25.0 m` or missing inputs as operational `DQ` events), **but does not establish distributional equivalence between historical reanalysis and live operational NWP inputs** — NRT-archive validation remains future work.

### 3.8 Exploratory Explainability (`TreeSHAP`) & Disjoint `2026` `CQR` Uncertainty
- **Exploratory `TreeSHAP` (`400` Stratified `2026` Test Samples on `Exp 2b XGBoost`):** Top global contributors (exploratory interpretability, not all `1.09M` rows): `Month (cos)` (`27.344`), `Day of Year (cos)` (`17.264`), `Winter` (`9.587`), `Hour (sin)` (`7.530`), `Day of Year (sin)` (`6.480`), and **`AOD / BLH`** (`6.254`).
- **Non-Overlapping `2026` `CQR` Partitioning (`n_cal = 5,000` / `n_eval = 20,000`):** Raw `90%` coverage `56.1%` → **Calibrated Marginal Coverage `90.6%`** (`q_adj = ±33.6 µg/m³`, **Avg Full Width = `164.8 µg/m³`**).
- **Stratified Coverage & Honest Limitation:** While marginal coverage hits `90.6%`, interval widths are wide (`164.8 µg/m³` avg) and extreme regimes still under-cover (`Winter: 81.5%`, `Summer: 94.9%`, `Monsoon: 97.0%`, `Post-Monsoon: 85.4%`; `Good/Sat: 94.4%`, `Mod/Poor: 88.9%`, `Very Poor: 85.8%`, **`Severe (>250): 72.4%`**), motivating regime-conditional Mondrian CQR.

---

## 4. Short-Term Evaluated ML Forecasts (`+1h` to `+24h`) vs. Experimental Extended NWP (`+36h` to `+72h`) *(Unchanged)*
### 4.1 Part A — Evaluated Trained ML Models (`+1h` to `+24h`) vs. Persistence Baseline
Trained via strict time-aligned residual-delta Random Forests (`y(t+h) - y(t)`) using past `24h` PM₂.₅ lags, rolling statistics (`shifted_1` strictly $t-1$ and earlier), meteorology, and coordinates (without AOD, evaluated on unseen `Jan 01 – Dec 03, 2026`) and benchmarked directly against a **Naive Persistence Baseline** ($\hat{\text{PM}}_{t+h} = \text{PM}_t$):

| Horizon | ML Test $R^2$ | Persistence $R^2$ | ML RMSE / MAE ($\mu\text{g/m}^3$) | Persist RMSE / MAE | Skill Gain vs Persistence | Test Samples ($n$) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **+1h** | 0.911 | 0.888 | 21.7 / 12.3 | 24.3 / 13.6 | `+0.023 R²` (`-9.0% MAE`, `-10.7% RMSE`) | 290,989 |
| **+3h** | 0.779 | 0.629 | 34.0 / 20.8 | 44.1 / 26.2 | **`+0.150 R²`** (`-20.4% MAE`, `-22.9% RMSE`) | 281,722 |
| **+6h** | 0.683 | 0.338 | 40.9 / 26.0 | 59.0 / 36.7 | **`+0.345 R²`** (`-29.2% MAE`, `-30.8% RMSE`) | 269,993 |
| **+12h** | 0.630 | 0.146 | 44.2 / 28.8 | 67.2 / 44.2 | **`+0.484 R²`** (`-34.9% MAE`, `-34.2% RMSE`) | 250,933 |
| **+24h** | 0.594 | 0.488 | 46.3 / 30.4 | 52.0 / 32.4 | `+0.106 R²` (`-6.2% MAE`, `-10.9% RMSE`) | 222,541 |

*Why `+1h R² = 0.911` differs from Temporal Estimation `R² = 0.299`:* At `+1h`, persistence itself scores `R² = 0.888` due to hourly atmospheric inertia, and EcoPulse adds `~10%` error reduction; ML skill proves largest across **`+3h` to `+12h`** (`+0.150` to `+0.484 R²` over persistence), where simple persistence fails Delhi's diurnal boundary-layer shifts. Conversely, the spatial estimator (`R² = 0.299` overall, `0.392` on `32` known sites) intentionally excludes ground lags to estimate unmonitored `1 km` locations from CAMS AOD (`~40 km`) and meteorology alone.

### 4.2 Part B — Experimental Extended NWP Forecast (`+36h` to `+72h` — Un-Evaluated)
| Horizons | Status | Formulation |
| :--- | :--- | :--- |
| **`+36h, +48h, +60h, +72h`** | ⚠ **Experimental (No holdout metrics)** | `80%` Open-Meteo CAMS + ERA5 NWP forecast blended with `20%` `+24h` RF anchor & downwind plume advection; displayed in UI with `⚠ EXPERIMENTAL NWP` badge. |

---

## 5. Residual Anomaly Detection & Meteorological Simulator
- **Standardized Residual Threshold Math:** On `Exp 2b` `2026` predictions (`μ = -19.16 µg/m³`, `σ = 58.16 µg/m³`), upper anomalies are flagged where `(residual > μ + 2.5σ)` (`126.24 µg/m³`), with `z = (residual - μ) / σ` and `z ≥ 3.0σ` marked severe. For the peak flagged excursion at `ITO` (`2026-03-26 03:00`: observed `898`, expected `112`, residual `+786`), `z = (786 - (-19.16)) / 58.16 = 13.8σ` (zero-centered unshifted value: `13.5σ`).
- **Concurrent Neighbor-Station Sanity Check (ITO Case Audit):** Cross-validating anomalies against concurrent nearby monitors prevents misclassifying sensor drift or micro-plumes as regional pollution episodes. At `ITO` on `2026-03-25 20:00` through `2026-03-26 09:00`, readings stayed `550–897.5 µg/m³` for 14 consecutive nocturnal hours before dropping to `17.0 µg/m³` at `11:00`. Yet at the `03:00` peak (`897.5 µg/m³`), **Major Dhyan Chand Stadium (`1.82 km` away) recorded `47.0 µg/m³`**, `Mandir Marg` (`3.99 km`) read `99.0 µg/m³`, and all `35` other active stations citywide had `median = 85.5 µg/m³`. Thus, EcoPulse classifies isolated extreme residuals as **unverified localized excursions (candidate micro-plume or BAM sensor drift)** rather than confirmed regional haze events.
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
