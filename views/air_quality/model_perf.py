"""
Air Quality: Model Performance View (v2).
Features:
  - 4-Model Comparison Table (Weather-only, AOD-only, Random Forest, XGBoost) with highlighted best
  - Validation methodology banner (temporal + LOSO)
  - Observed vs Predicted 1:1 scatter plot
  - LOSO Per-station error bars with amber worst station
  - TreeSHAP feature importances
  - Prediction Uncertainty card
  - Hourly Forecast Accuracy table (+1h to +24h)
  - Bottom gap-fill missing AOD banner
"""
import streamlit as st
from utils.chart_helpers import (
    render_scatter_obs_vs_pred,
    render_loso_bar_chart,
    render_shap_bar_chart
)
from data.model_metrics import (
    MODEL_COMPARISON,
    STATION_LOSO_ERRORS,
    SHAP_IMPORTANCE,
    SCATTER_POINTS,
    UNCERTAINTY_DATA,
    BEST_MODEL_NAME,
    TRAIN_PERIOD,
    TEST_PERIOD,
    VALIDATION_METHOD,
    LOSO_SCOPE,
    AOD_SOURCE,
    BLH_SOURCE,
    SHAP_METHOD,
    N_SAMPLES,
    N_TRAIN,
    N_TEST,
    FORECAST_HORIZONS,
    FORECAST_METHOD
)

def render_model_perf_view():
    # ── Validation Methodology Banner ──
    val_html = f"""<div style="background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; padding: 12px 16px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
<div style="font-size: 12px; color: #1e40af;">
<strong>🔬 Temporal Holdout:</strong> {VALIDATION_METHOD}<br>
<span style="font-size: 11px; color: #3b82f6;"><strong>🛰️ Inputs:</strong> {AOD_SOURCE} · {BLH_SOURCE}</span>
</div>
<div style="font-size: 11px; color: #3b82f6; display: flex; gap: 14px; flex-wrap: wrap;">
<span>📊 Train: {TRAIN_PERIOD} ({N_TRAIN:,} obs)</span>
<span>🧪 Test: {TEST_PERIOD} ({N_TEST:,} obs)</span>
<span>🏆 Best: {BEST_MODEL_NAME}</span>
<span>📐 {SHAP_METHOD}</span>
</div>
</div>"""
    st.markdown(val_html, unsafe_allow_html=True)

    # ── Model Comparison Table (4 models) ──
    header_html = """<div class="content-box-card" style="margin-bottom: 20px;">
<div class="card-header-row" style="margin-bottom: 12px;">
<div class="card-title-text">Model comparison <span class="help-circle-btn">?</span></div>
<div class="card-actions-row"><span class="pill-btn-small">CSV</span></div>
</div>
<div style="font-size: 11px; font-weight: 700; color: #64748b; border-bottom: 1px solid #e2e8f0; padding-bottom: 8px; margin-bottom: 4px; display: grid; grid-template-columns: 2fr 1fr 1fr 1fr;">
<span>Model</span><span style="text-align:right;">R²</span><span style="text-align:right;">RMSE</span><span style="text-align:right;">MAE</span>
</div>"""
    st.markdown(header_html, unsafe_allow_html=True)

    for row in MODEL_COMPARISON:
        if row["is_best"]:
            row_html = f"""<div style="background: #ccfbf1; border-radius: 6px; padding: 10px 8px; margin: 4px 0; display: grid; grid-template-columns: 2fr 1fr 1fr 1fr; font-size: 13.5px; font-weight: 700; color: #0f766e; border-left: 3px solid #0f766e;">
<span>🏆 {row['name']}</span><span style="text-align:right;">{row['r2']:.2f}</span><span style="text-align:right;">{row['rmse']:.1f}</span><span style="text-align:right;">{row['mae']:.1f}</span>
</div>"""
            st.markdown(row_html, unsafe_allow_html=True)
        else:
            row_html = f"""<div style="padding: 8px 8px; border-bottom: 1px solid #f1f5f9; display: grid; grid-template-columns: 2fr 1fr 1fr 1fr; font-size: 13px; color: #334155;">
<span>{row['name']}</span><span style="text-align:right;">{row['r2']:.2f}</span><span style="text-align:right;">{row['rmse']:.1f}</span><span style="text-align:right;">{row['mae']:.1f}</span>
</div>"""
            st.markdown(row_html, unsafe_allow_html=True)

    st.markdown("</div>", unsafe_allow_html=True)

    # ── Middle Row: 3 Diagnostic Charts ──
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown("""
        <div class="content-box-card" style="margin-bottom: 8px; padding-bottom: 4px;">
            <div class="card-header-row" style="margin-bottom: 4px;">
                <div class="card-title-text" style="font-size: 14px;">
                    Observed vs predicted <span class="help-circle-btn" title="Scatter: Each dot is one station-hour from the Oct-Dec test set. Dots near the dashed line mean accurate predictions.">?</span>
                </div>
            </div>
            <div style="font-size: 11px; color: #475569; margin-bottom: 4px;">
                Each dot is one station-hour. Dots near the dashed line mean accurate predictions.
            </div>
            <div style="font-size: 10.5px; color: #94a3b8;">
                teal dots, 40% opacity · dashed grey 1:1 line
            </div>
        </div>
        """, unsafe_allow_html=True)
        scatter_fig = render_scatter_obs_vs_pred(SCATTER_POINTS)
        st.plotly_chart(scatter_fig, use_container_width=True, config={"displayModeBar": False})

    with col2:
        st.markdown("""
        <div class="content-box-card" style="margin-bottom: 8px; padding-bottom: 4px;">
            <div class="card-header-row" style="margin-bottom: 4px;">
                <div class="card-title-text" style="font-size: 14px;">
                    Per-station spatial error (LOSO) <span class="help-circle-btn" title="10 held-out Delhi benchmark stations evaluated against models trained on the remaining 50 stations (spatial transferability, separate from temporal holdout).">?</span>
                </div>
            </div>
            <div style="font-size: 11px; color: #64748b;">
                10 held-out stations (spatial GroupKFold) · worst in amber<br>&nbsp;
            </div>
        </div>
        """, unsafe_allow_html=True)
        loso_fig = render_loso_bar_chart(STATION_LOSO_ERRORS)
        st.plotly_chart(loso_fig, use_container_width=True, config={"displayModeBar": False})

    with col3:
        st.markdown(f"""
        <div class="content-box-card" style="margin-bottom: 8px; padding-bottom: 4px;">
            <div class="card-header-row" style="margin-bottom: 4px;">
                <div class="card-title-text" style="font-size: 14px;">
                    Feature importance (mean |SHAP|) <span class="help-circle-btn" title="Mean absolute TreeSHAP contribution (µg/m³) computed over held-out test samples.">?</span>
                </div>
            </div>
            <div style="font-size: 11px; color: #64748b;">
                Method: {SHAP_METHOD} · AOD bar teal, others slate grey
            </div>
        </div>
        """, unsafe_allow_html=True)
        shap_fig = render_shap_bar_chart(SHAP_IMPORTANCE)
        st.plotly_chart(shap_fig, use_container_width=True, config={"displayModeBar": False})

    # ── Prediction Uncertainty Card ──
    unc = UNCERTAINTY_DATA
    unc_cov = unc.get("coverage_90", 0.90)
    raw_cov = unc.get("raw_coverage_90", 0.65)
    unc_qadj = unc.get("conformal_q_adj", 0.0)
    unc_width = unc.get("avg_width", 35.0)
    unc_method = unc.get("method", "Not computed")
    strat_seasons = unc.get("stratified_seasons", [])
    strat_bands = unc.get("stratified_bands", [])

    col_unc, col_fc = st.columns(2)

    with col_unc:
        strat_rows_html = ""
        if strat_seasons or strat_bands:
            strat_rows_html += "<div style='margin-top:10px; border-top:1px solid #e2e8f0; padding-top:8px;'>"
            strat_rows_html += "<div style='font-size:11px; font-weight:700; color:#475569; margin-bottom:4px;'>Stratified 90% CQR Coverage (Independent Eval Set)</div>"
            strat_rows_html += "<div style='display:grid; grid-template-columns:1fr 1fr; gap:8px;'>"
            if strat_seasons:
                s_lines = "".join(
                    f"<div style='display:flex; justify-content:space-between; font-size:11px; color:#334155;'><span>{r['stratum']}</span><span><strong>{r['coverage']:.1%}</strong> ({r['avg_width']:.0f}w)</span></div>"
                    for r in strat_seasons
                )
                strat_rows_html += f"<div style='background:#f8fafc; padding:6px 8px; border-radius:6px;'><div style='font-size:10px; font-weight:700; color:#64748b; margin-bottom:2px;'>By Season</div>{s_lines}</div>"
            if strat_bands:
                b_lines = "".join(
                    f"<div style='display:flex; justify-content:space-between; font-size:11px; color:#334155;'><span>{r['stratum']}</span><span><strong>{r['coverage']:.1%}</strong> ({r['avg_width']:.0f}w)</span></div>"
                    for r in strat_bands
                )
                strat_rows_html += f"<div style='background:#f8fafc; padding:6px 8px; border-radius:6px;'><div style='font-size:10px; font-weight:700; color:#64748b; margin-bottom:2px;'>By PM₂.₅ Band</div>{b_lines}</div>"
            strat_rows_html += "</div></div>"

    unc_cal = unc.get("n_cal", 5000)
    unc_eval = unc.get("n_eval", 20000)
    st.markdown(f"""
        <div class="content-box-card" style="margin-top: 14px; padding: 16px;">
            <div class="card-title-text" style="margin-bottom: 10px;">
                Prediction Uncertainty (90% CQR) <span class="help-circle-btn" title="Nominal 90% prediction interval calibrated via disjoint Conformalized Quantile Regression.">?</span>
            </div>
            <div style="display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; margin-bottom: 10px;">
                <div style="background: #f0fdf4; border-radius: 6px; padding: 10px; text-align: center;">
                    <div style="font-size: 20px; font-weight: 700; color: #15803d;">{unc_cov:.1%}</div>
                    <div style="font-size: 10.5px; color: #64748b;">Test Coverage (raw {raw_cov:.1%})</div>
                </div>
                <div style="background: #fefce8; border-radius: 6px; padding: 10px; text-align: center;">
                    <div style="font-size: 20px; font-weight: 700; color: #a16207;">{unc_width:.1f}</div>
                    <div style="font-size: 10.5px; color: #64748b;">Avg Full Width (µg/m³)</div>
                </div>
                <div style="background: #f1f5f9; border-radius: 6px; padding: 10px; text-align: center;">
                    <div style="font-size: 20px; font-weight: 700; color: #334155;">±{unc_qadj:.1f}</div>
                    <div style="font-size: 10.5px; color: #64748b;">CQR Widening Adj (µg/m³)</div>
                </div>
            </div>
            <div style="font-size: 11px; color: #64748b;">
                Non-overlapping 2026 splits: Calibration (n={unc_cal:,}) &amp; Evaluation (n={unc_eval:,}; mutually exclusive) · {unc_method}
            </div>
            {strat_rows_html}
        </div>
        """, unsafe_allow_html=True)

    # ── Hourly Forecast Accuracy Table ──
    with col_fc:
        fc_header = """<div class="content-box-card" style="margin-top: 14px; padding: 16px;">
<div class="card-title-text" style="margin-bottom: 10px;">Hourly forecast accuracy <span class="help-circle-btn" title="How well the model predicts PM2.5 at different future time horizons.">?</span></div>
<div style="font-size: 11px; font-weight: 700; color: #64748b; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; margin-bottom: 6px; display: grid; grid-template-columns: 1fr 1fr 1fr 1fr 1fr;">
<span>Horizon</span><span style="text-align:right;">R²</span><span style="text-align:right;">RMSE</span><span style="text-align:right;">MAE</span><span style="text-align:right;">±σ</span>
</div>"""
        st.markdown(fc_header, unsafe_allow_html=True)

        for horizon, metrics in sorted(FORECAST_HORIZONS.items(), key=lambda x: int(x[0].replace("+", "").replace("h", ""))):
            r2_val = metrics.get("r2", 0)
            # Color gradient: green for high R², orange for lower
            if r2_val >= 0.90:
                r2_color = "#15803d"
            elif r2_val >= 0.80:
                r2_color = "#a16207"
            else:
                r2_color = "#dc2626"

            row_html = f"""<div style="padding: 5px 0; border-bottom: 1px solid #f1f5f9; display: grid; grid-template-columns: 1fr 1fr 1fr 1fr 1fr; font-size: 12.5px; color: #334155;">
<span style="font-weight: 600;">{horizon}</span>
<span style="text-align:right; color: {r2_color}; font-weight: 600;">{metrics.get('r2', 0):.2f}</span>
<span style="text-align:right;">{metrics.get('rmse', 0):.1f}</span>
<span style="text-align:right;">{metrics.get('mae', 0):.1f}</span>
<span style="text-align:right; color: #64748b;">±{metrics.get('avg_uncertainty', 0):.0f}</span>
</div>"""
            st.markdown(row_html, unsafe_allow_html=True)

        st.markdown(f"""<div style="font-size: 11px; color: #64748b; margin-top: 8px;">
Evaluated ML models (+1h..+24h): {FORECAST_METHOD} · Extended map steps (+36h..+72h) are experimental CAMS+ERA5 NWP blends.</div></div>""", unsafe_allow_html=True)

    # ── Bottom Gap-Fill Alert Banner ──
    st.markdown("""
    <div class="alert-banner-amber" style="margin-top: 14px;">
        <span>Optical satellite AOD drops out during cloud/dense fog episodes; clouded pixels use the AOD-free <code>rf_pm25_gapfill.joblib</code> fallback model.</span>
        <span class="help-circle-btn">?</span>
    </div>
    """, unsafe_allow_html=True)
