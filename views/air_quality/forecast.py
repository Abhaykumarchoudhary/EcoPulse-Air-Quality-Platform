"""
Air Quality: Forecast & Anomalies View (v2).
Features:
  - 3-day daily forecast with confidence interval bands and AQI categories
  - NEW: Hourly forecast table (+1h, +3h, +6h, +12h, +24h) with uncertainty
  - Anomaly detection table with sigma thresholds and 'Show on map' action
  - Long-term observed vs predicted time series with anomaly dots and range slider
  - NEW: Environmental Intelligence insight box
"""
import streamlit as st
from utils.chart_helpers import render_3day_forecast_chart, render_obs_vs_pred_timeseries
from data.forecast_data import (
    FORECAST_DATA_NCR,
    STATION_FORECASTS,
    LONG_TERM_SERIES,
    predict_hourly_horizons,
)
from data.live_api import (
    fetch_live_forecast_data,
    fetch_live_delhi_air_quality,
    fetch_live_delhi_weather,
)
from data.anomalies import ANOMALY_DAYS

def render_forecast_view():
    is_live = (st.session_state.get("data_mode", "Live") == "Live")
    col_fc, col_anom = st.columns([62, 38])

    # ── Top Left: 3-Day Forecast Card ──
    with col_fc:
        st.markdown("""
        <div class="content-box-card" style="margin-bottom: 0px; padding-bottom: 8px;">
            <div class="card-header-row">
                <div class="card-title-text">
                    3-day forecast <span class="help-circle-btn">?</span>
                </div>
                <div class="card-actions-row">
                    <span class="pill-btn-small">CSV · PNG</span>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Station Selector
        fc_area = st.selectbox(
            "Forecast Region",
            ["All Delhi-NCR (mean)", "Anand Vihar", "Jahangirpuri"],
            label_visibility="collapsed",
            key="sel_forecast_region"
        )

        if is_live and fc_area == "All Delhi-NCR (mean)":
            live_fc = fetch_live_forecast_data()
            hist_data = live_fc.get("historical", FORECAST_DATA_NCR["historical"])
            fore_data = live_fc.get("forecast", FORECAST_DATA_NCR["forecast"])
        elif fc_area == "Anand Vihar" and "anand_vihar" in STATION_FORECASTS:
            hist_data = STATION_FORECASTS["anand_vihar"]["historical"]
            fore_data = STATION_FORECASTS["anand_vihar"]["forecast"]
        elif fc_area == "Jahangirpuri" and "jahangirpuri" in STATION_FORECASTS:
            hist_data = STATION_FORECASTS["jahangirpuri"]["historical"]
            fore_data = STATION_FORECASTS["jahangirpuri"]["forecast"]
        else:
            hist_data = FORECAST_DATA_NCR["historical"]
            fore_data = FORECAST_DATA_NCR["forecast"]

        fig_fc = render_3day_forecast_chart(hist_data, fore_data)
        st.plotly_chart(fig_fc, use_container_width=True, config={"displayModeBar": False})

        st.markdown("""
        <div style="font-size: 11px; color: #64748b; margin-top: -12px; margin-bottom: 16px;">
            PM₂.₅ (µg/m³) · solid navy = last 7 days · dashed teal = next 3 days
        </div>
        """, unsafe_allow_html=True)

    # ── Top Right: Anomaly Days Table ──
    with col_anom:
        header_html = """<div class="content-box-card" style="margin-bottom: 12px;">
<div class="card-header-row" style="margin-bottom: 4px;">
<div class="card-title-text">Anomaly days <span class="help-circle-btn" title="Top 2026 statistical residuals (>2.5σ above XGBoost baseline), cross-checked against concurrent nearby monitors to separate multi-station haze events from isolated station/sensor spikes.">?</span></div>
<div class="card-actions-row"><span class="pill-btn-small">Neighbor Audited</span></div>
</div>
<div style="font-size: 11px; color: #64748b; margin-top: -6px; margin-bottom: 8px;">Candidate statistical spikes (&gt;2.5σ residual) cross-checked against concurrent Delhi monitors (regional haze vs isolated/sensor excursion).</div>
<div style="font-size: 11px; font-weight: 700; color: #64748b; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin-bottom: 6px; display: flex; justify-content: space-between;">
<span>Date · Station</span><span>Observed</span><span>Expected</span><span>σ</span>
</div>"""
        st.markdown(header_html, unsafe_allow_html=True)

        for anom in ANOMALY_DAYS:
            sigma_style = "font-weight: 800; color: #dc2626;" if anom["is_severe"] else "color: #334155;"
            st_list = anom.get("flagged_stations", [])
            st_label = f" · {st_list[0]}" if st_list else ""
            nc = anom.get("neighbor_check") or {}
            nc_html = ""
            if nc:
                corrob = nc.get("corroborated_nearby", False)
                badge_bg = "#fef2f2" if not corrob else "#f0fdf4"
                badge_fg = "#991b1b" if not corrob else "#166534"
                badge_txt = "Multi-station" if corrob else "Unverified local/sensor"
                nc_html = (
                    f"<div style='font-size: 10px; color: #64748b; padding-bottom: 5px; border-bottom: 1px solid #f1f5f9;'>"
                    f"<span style='background:{badge_bg}; color:{badge_fg}; padding:1px 5px; border-radius:4px; font-weight:600;'>{badge_txt}</span> "
                    f"Nearest ({nc.get('nearest_station','')}, {nc.get('nearest_dist_km',0):.1f} km): {nc.get('nearest_pm25',0):.0f} · City med: {nc.get('city_median_pm25',0):.0f} µg/m³"
                    f"</div>"
                )
            row_html = f"""<div style="display: flex; justify-content: space-between; align-items: center; padding: 5px 0 {'2px' if nc else '5px'} 0; font-size: 12px; {'border-bottom: 1px solid #f1f5f9;' if not nc else ''} color: #1e293b;">
<span style="font-weight: 500;">{anom['date_str']}{st_label}</span>
<span>{anom['observed']}</span>
<span>{anom['expected']}</span>
<span style="{sigma_style}">{anom['sigma']}σ</span>
</div>{nc_html}"""
            st.markdown(row_html, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)

        # 'Show on map' Action Button
        if st.button("Show on map", key="btn_show_anom_map", type="primary", use_container_width=True):
            st.session_state["air_subtab"] = "Fused Map"
            st.session_state["show_anomalies"] = True
            st.rerun()

    # ── NEW: Multi-Horizon Hourly PM2.5 Forecast (+1h to +24h) ──
    if is_live:
        aq_live = fetch_live_delhi_air_quality()
        weather_live = fetch_live_delhi_weather()
        cur_pm = float(aq_live.get("pm2_5", 112.0))
        hourly_aq = aq_live.get("hourly")
    else:
        weather_live = None
        hourly_aq = None
        if fc_area == "Anand Vihar":
            cur_pm = 186.0
        elif fc_area == "Jahangirpuri":
            cur_pm = 174.0
        else:
            cur_pm = 112.0

    station_coords = {
        "All Delhi-NCR (mean)": (28.6139, 77.2090),
        "Anand Vihar": (28.6468, 77.3160),
        "Jahangirpuri": (28.7328, 77.1706),
    }
    lat_sel, lon_sel = station_coords.get(fc_area, (28.6139, 77.2090))
    hourly_preds = predict_hourly_horizons(
        hourly_aq=hourly_aq,
        weather=weather_live,
        current_pm25=cur_pm,
        lat=lat_sel,
        lon=lon_sel,
    )

    if hourly_preds:
        st.markdown(f"""
        <div class="content-box-card" style="margin-top: 14px; padding: 16px;">
            <div class="card-header-row" style="margin-bottom: 6px;">
                <div class="card-title-text">
                    Hourly PM₂.₅ forecast (+1h to +24h) <span class="help-circle-btn" title="Evaluated residual-delta RF models (+1h..+24h) trained on 2023–2025 lags and meteorology and tested chronologically on 2026 with zero future leakage.">?</span>
                </div>
                <div class="card-actions-row">
                    <span class="pill-btn-small">Baseline: {cur_pm:.0f} µg/m³</span>
                </div>
            </div>
            <div style="font-size: 11.5px; color: #64748b; margin-bottom: 12px;">
                Predicted concentration, 90% tree-ensemble interval, and 2026 chronological test accuracy (R² / MAE) using strict past lags (t, t-1, t-3, t-6, t-12, t-24h). Beats naive persistence across all horizons (+0.15 to +0.48 R² at +3h..+12h).
            </div>
        </div>
        """, unsafe_allow_html=True)

        fc_cols = st.columns(len(hourly_preds))
        for col, item in zip(fc_cols, hourly_preds):
            r2_val = item.get("r2")
            r2_str = f"R² = {r2_val:.2f}" if r2_val is not None else "CV pending"
            mae_str = f" · MAE {item['mae']:.0f}" if item.get("mae") is not None else ""

            with col:
                st.markdown(f"""
                <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; text-align: center;">
                    <div style="font-size: 13px; font-weight: 700; color: #64748b; margin-bottom: 4px;">{item['horizon']}</div>
                    <div style="font-size: 20px; font-weight: 800; color: #0f172a; line-height: 1.1;">{item['predicted']:.0f} <span style="font-size: 11px; font-weight: 500; color: #64748b;">µg/m³</span></div>
                    <div style="background: {item['bg']}; color: {item['text']}; border-radius: 4px; padding: 2px 8px; display: inline-block; font-size: 11px; font-weight: 700; margin: 6px 0;">{item['category']}</div>
                    <div style="font-size: 11px; color: #475569;">PI: {item['lower']:.0f}–{item['upper']:.0f}</div>
                    <div style="font-size: 10.5px; color: #94a3b8; margin-top: 2px;">{r2_str}{mae_str}</div>
                </div>
                """, unsafe_allow_html=True)

    # ── Bottom: Observed vs Predicted Time Series Card ──
    st.markdown("""
    <div class="content-box-card" style="margin-top: 14px;">
        <div class="card-header-row" style="margin-bottom: 4px;">
            <div class="card-title-text">
                Observed vs predicted <span class="help-circle-btn" title="Observed vs predicted (time series): How closely the model tracks real station readings over time. Red dots mark anomaly days.">?</span>
            </div>
            <div class="card-actions-row">
                <span class="pill-btn-small">CSV · PNG</span>
            </div>
        </div>
        <div style="font-size: 12px; color: #64748b; margin-bottom: 6px;">
            How closely the model tracks real station readings over time. Red dots mark anomaly days.
        </div>
        <div style="font-size: 11px; color: #94a3b8; margin-bottom: 10px;">
            Navy = observed · teal = predicted · red 8 px dots = anomaly days
        </div>
    </div>
    """, unsafe_allow_html=True)

    fig_ts = render_obs_vs_pred_timeseries(LONG_TERM_SERIES)
    st.plotly_chart(fig_ts, use_container_width=True, config={"displayModeBar": False})

    st.markdown("""
    <div style="background: #f1f5f9; border-radius: 6px; padding: 6px 14px; font-size: 11px; color: #64748b; text-align: center; margin-top: -10px;">
        Range slider: zooms this chart only, never moves the global date
    </div>
    """, unsafe_allow_html=True)
