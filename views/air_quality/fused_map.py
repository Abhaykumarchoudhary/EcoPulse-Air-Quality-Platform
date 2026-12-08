"""
Air Quality: Fused Map View (Wireframe 2a).
Interactive 1 km Leaflet map with layer selection, opacity slider, basemap toggle,
ranked polluted stations list, and bottom timeline scrubber player.
"""
import streamlit as st
from components.map_view import render_leaflet_fused_map
from data.grid import DEFAULT_GRID
from data.stations import get_most_polluted_stations, STATIONS
from data.live_api import (
    fetch_live_telemetry_bundle,
    generate_live_grid,
    build_map_prediction_frames
)
from config import AVAILABLE_DATES, AREA_PRESETS, DELHI_CENTER


def _match_station_record(target_name: str, stations: list):
    """Find a station dict matching target_name by exact, substring, or token overlap."""
    if not target_name or target_name == "All stations" or not stations:
        return None
    t = target_name.strip().lower()
    for s in stations:
        if s["name"].strip().lower() == t:
            return s
    for s in stations:
        sn = s["name"].strip().lower()
        if t in sn or sn in t:
            return s
    t_tokens = {tok for tok in t.replace(",", " ").replace("-", " ").split() if len(tok) >= 3}
    if t_tokens:
        best = None
        best_score = 0
        for s in stations:
            sn_tokens = {tok for tok in s["name"].lower().replace(",", " ").replace("-", " ").split() if len(tok) >= 3}
            score = len(t_tokens & sn_tokens)
            if score > best_score:
                best_score = score
                best = s
        if best_score > 0:
            return best
    return None


def resolve_map_focus(stations: list, filter_area: str = "All Delhi-NCR", focus_station: str = None):
    """Return (center_latlon, zoom, canonical_station_name) from Area & Station filters."""
    init_center = DELHI_CENTER
    init_zoom = 10
    if filter_area in AREA_PRESETS:
        init_center = AREA_PRESETS[filter_area]["center"]
        init_zoom = AREA_PRESETS[filter_area]["zoom"]

    matched_station = _match_station_record(focus_station, stations) if focus_station else None
    if matched_station:
        init_center = [matched_station["lat"], matched_station["lon"]]
        init_zoom = 13
        focus_station = matched_station["name"]
    elif focus_station == "All stations":
        focus_station = None
    return init_center, init_zoom, focus_station


def render_fused_map_view():
    # Always keep ground stations, air quality & weather synced concurrently with Live APIs
    # so the interactive map cursor smoothly predicts future PM2.5 (+1h to +72h).
    bundle = fetch_live_telemetry_bundle()
    fires = bundle["fires"]
    traffic = bundle["traffic"]
    aq = bundle["aq"]
    weather = bundle["weather"]
    stations = bundle["stations"]
    active_grid = generate_live_grid(DEFAULT_GRID, aq["pm2_5"], aq["aod"], weather, stations=stations)
    prediction_frames = build_map_prediction_frames(active_grid, stations, aq, weather)

    filter_area = st.session_state.get("filter_area", "All Delhi-NCR")
    filter_station = st.session_state.get("filter_station", "All stations")

    if st.session_state.get("_last_sidebar_station") != filter_station:
        st.session_state["_last_sidebar_station"] = filter_station
        st.session_state["selected_station"] = None if filter_station == "All stations" else filter_station

    if "selected_station" not in st.session_state:
        st.session_state["selected_station"] = None

    area_subtitle = ""
    display_pool = stations
    if filter_area in AREA_PRESETS and filter_area != "All Delhi-NCR":
        bbox = AREA_PRESETS[filter_area]
        area_matches = [
            s for s in stations
            if bbox["lat_min"] <= s["lat"] <= bbox["lat_max"]
            and bbox["lon_min"] <= s["lon"] <= bbox["lon_max"]
        ]
        if len(area_matches) >= 2:
            display_pool = area_matches
            area_subtitle = f"Filtered: {filter_area} ({len(area_matches)} stations)"
        else:
            area_subtitle = f"Region: {filter_area} (showing NCR top stations)"

    sorted_st = sorted(display_pool, key=lambda s: s["pm25"], reverse=True)
    top_stations = sorted_st[:6]

    init_center, init_zoom, focus_station = resolve_map_focus(
        stations, filter_area=filter_area, focus_station=st.session_state.get("selected_station")
    )
    
    # Build real CSV export data from active 1x1 km grid cells (optionally masked to NCT Delhi)
    if "mask_delhi" not in st.session_state:
        st.session_state["mask_delhi"] = False

    # Session state initialization for map view
    if "selected_station" not in st.session_state:
        st.session_state["selected_station"] = "Anand Vihar"
    if "layer_option" not in st.session_state:
        st.session_state["layer_option"] = "Fused 1 km Grid (Crisp)"
    if "map_opacity" not in st.session_state:
        st.session_state["map_opacity"] = 65
    if "basemap_theme" not in st.session_state:
        st.session_state["basemap_theme"] = "OpenStreetMap (Real Streets)"
    if "show_stations" not in st.session_state:
        st.session_state["show_stations"] = True
    if "show_anomalies" not in st.session_state:
        st.session_state["show_anomalies"] = True
    if "show_wind" not in st.session_state:
        st.session_state["show_wind"] = True
    if "show_fires" not in st.session_state:
        st.session_state["show_fires"] = True
    if "timeline_date_idx" not in st.session_state:
        st.session_state["timeline_date_idx"] = len(AVAILABLE_DATES) - 1
    if "timeline_playing" not in st.session_state:
        st.session_state["timeline_playing"] = False

    col_map, col_controls = st.columns([72, 28])

    # Right Controls Panel (Wireframe 2a Right Side)
    with col_controls:
        # Layers Card
        st.markdown("""
        <div class="content-box-card" style="padding: 16px; margin-bottom: 16px;">
            <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 12px;">Map Layers</div>
        </div>
        """, unsafe_allow_html=True)
        
        layer_options = [
            "Original Base Map (Clean)",
            "Fused 1 km Grid (Crisp)",
            "Smooth Continuous Surface",
            "Raw MODIS AOD",
            "Gap-filled only",
            "Wind Flow Vectors"
        ]
        curr_layer = st.session_state["layer_option"] if st.session_state["layer_option"] in layer_options else layer_options[0]
        layer_choice = st.radio(
            "Layer Selection",
            layer_options,
            index=layer_options.index(curr_layer),
            label_visibility="collapsed",
            key="radio_layer"
        )
        st.session_state["layer_option"] = layer_choice
        
        # Checkboxes
        c_st = st.checkbox("Numeric Station Pins", value=st.session_state["show_stations"], key="chk_stations")
        c_an = st.checkbox("Anomaly Hotspot Flags", value=st.session_state["show_anomalies"], key="chk_anomalies")
        c_wind = st.checkbox("Wind Flow Streamlines", value=st.session_state["show_wind"], key="chk_wind")
        fire_label = f"🔥 Active Satellite Fires ({len(fires)} Live FIRMS)"
        if fires and fires[0].get("source", "").endswith("(Reference)"):
            fire_label = f"🔥 Reference Fires ({len(fires)} Offline Fallback)"
        c_fires = st.checkbox(fire_label, value=st.session_state["show_fires"], key="chk_fires")
        c_mask = st.checkbox(
            "🗺️ Mask with Delhi Boundary",
            value=st.session_state["mask_delhi"],
            key="chk_mask_delhi",
            help="Clip grid cells to the official NCT Delhi polygon, highlight boundary-intersecting cells, and filter CSV export to Delhi."
        )
        st.session_state["show_stations"] = c_st
        st.session_state["show_anomalies"] = c_an
        st.session_state["show_wind"] = c_wind
        st.session_state["show_fires"] = c_fires
        st.session_state["mask_delhi"] = c_mask

        import pandas as pd
        export_source = [c for c in active_grid if c.get("in_delhi", True)] if c_mask else active_grid
        export_rows = [
            {
                "cell_id": c.get("cell_id"),
                "latitude": c.get("center_lat"),
                "longitude": c.get("center_lon"),
                "pm25_ug_m3": c.get("pm25"),
                "satellite_aod": c.get("aod"),
                "uncertainty_sigma_ug_m3": c.get("sigma"),
                "category": c.get("category"),
                "is_gap_filled": c.get("is_gap_filled", False),
                "in_nct_delhi": c.get("in_delhi", True),
                "delhi_mask_status": c.get("delhi_mask_status", "interior"),
                "delhi_overlap_weight": c.get("delhi_overlap_weight", 1.0),
                "nearest_monitoring_station": c.get("nearest_station"),
                "lat_min": c.get("lat_min"),
                "lat_max": c.get("lat_max"),
                "lon_min": c.get("lon_min"),
                "lon_max": c.get("lon_max"),
            }
            for c in export_source
        ]
        export_csv_bytes = pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8")
        
        # Opacity Slider
        st.markdown("<div style='font-size:11px; font-weight:700; color:#64748b; text-transform:uppercase; margin-top:12px;'>SURFACE OPACITY</div>", unsafe_allow_html=True)
        opacity_val = st.slider(
            "Opacity",
            min_value=10,
            max_value=100,
            value=st.session_state["map_opacity"],
            step=5,
            label_visibility="collapsed",
            key="slider_opacity"
        )
        st.session_state["map_opacity"] = opacity_val
        
        # Basemap Dropdown
        basemap_options = [
            "OpenStreetMap (Real Streets)",
            "Esri World Street Map",
            "Satellite + Roads (Hybrid)",
            "Topographic",
            "Dark Matter"
        ]
        curr_base = st.session_state["basemap_theme"] if st.session_state["basemap_theme"] in basemap_options else basemap_options[0]
        basemap = st.selectbox(
            "Basemap Style",
            basemap_options,
            index=basemap_options.index(curr_base),
            key="select_basemap"
        )
        st.session_state["basemap_theme"] = basemap

        # Most Polluted Stations Card
        sub_html = f"<div style='font-size:11px; color:#64748b; margin-top:2px;'>{area_subtitle}</div>" if area_subtitle else ""
        st.markdown(f"""
        <div class="content-box-card" style="padding: 16px; margin-top: 14px;">
            <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 4px;">Most polluted stations</div>
            {sub_html}
        </div>
        """, unsafe_allow_html=True)
        
        for idx, st_item in enumerate(top_stations, 1):
            dot_color = "#ef4444" if st_item["pm25"] >= 121 else "#f97316"
            is_active = (focus_station is not None and st_item["name"] == focus_station)
            active_bg = "background: #f1f5f9; font-weight:700;" if is_active else ""
            
            c_label, c_btn = st.columns([8, 2])
            with c_label:
                st.markdown(f"""
                <div style="display:flex; justify-content:space-between; align-items:center; padding: 6px 8px; border-radius:6px; font-size:13px; color:#1e293b; {active_bg}">
                    <span><strong>{idx}</strong> {st_item['name']} <strong>{st_item['pm25']}</strong></span>
                    <span style="display:inline-block; width:10px; height:10px; border-radius:50%; background:{dot_color};"></span>
                </div>
                """, unsafe_allow_html=True)
            with c_btn:
                if st.button("📍", key=f"btn_st_{st_item['id']}", help=f"Focus on {st_item['name']}"):
                    st.session_state["selected_station"] = st_item["name"]
                    st.rerun()

        # Traffic & Arterial Congestion Telemetry Card
        st.markdown(f"""
        <div class="content-box-card" style="padding: 14px; margin-top: 14px; margin-bottom: 8px; border-left: 3px solid #3b82f6;">
            <div style="font-size: 13px; font-weight: 700; color: #0f172a; display:flex; justify-content:space-between; align-items:center;">
                <span>🚗 Traffic Congestion</span>
                <span style="font-size:10px; font-weight:600; color:{'#10b981' if traffic.get('is_live_tomtom') else '#64748b'};">
                    {'● TomTom Live' if traffic.get('is_live_tomtom') else '● Delhi Corridor Model'}
                </span>
            </div>
            <div style="display:flex; justify-content:space-between; margin-top:8px; font-size:11px; color:#475569;">
                <span>Avg Congestion Delay:</span>
                <b style="color:{'#dc2626' if traffic['avg_delay_pct'] > 40 else '#d97706'};">+{traffic['avg_delay_pct']}%</b>
            </div>
            <div style="display:flex; justify-content:space-between; margin-top:4px; font-size:11px; color:#475569;">
                <span>Corridor Speed:</span>
                <b>{traffic['avg_speed_kmh']} km/h</b>
            </div>
            <div style="display:flex; justify-content:space-between; margin-top:4px; font-size:11px; color:#475569;">
                <span>Idling Emission Impact:</span>
                <b style="color:#b91c1c;">{traffic['emission_multiplier']}x factor</b>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # Data Export Card in Sidebar
        cur_date_str = AVAILABLE_DATES[st.session_state["timeline_date_idx"]]
        cur_date_slug = cur_date_str.lower().replace(" ", "_").replace("(", "").replace(")", "")
        if st.session_state["mask_delhi"]:
            n_int = sum(1 for c in export_source if c.get("delhi_mask_status") == "interior")
            n_bnd = sum(1 for c in export_source if c.get("delhi_mask_status") == "boundary")
            w_sum = sum(float(c.get("delhi_overlap_weight", 1.0)) for c in export_source)
            w_mean = round(sum(float(c["pm25"]) * float(c.get("delhi_overlap_weight", 1.0)) for c in export_source) / max(w_sum, 1.0), 1)
            export_note = (
                f"Export {len(export_source):,} NCT Delhi cells ({n_int:,} interior + {n_bnd} weighted boundary) "
                f"· Area-weighted mean: <strong>{w_mean} µg/m³</strong>."
            )
        else:
            export_note = f"Export all {len(export_source):,} grid cells (1×1 km) with ML PM₂.₅ estimates, AOD, and uncertainty (±σ)."
        st.markdown(f"""
        <div class="content-box-card" style="padding: 16px; margin-top: 14px; margin-bottom: 8px;">
            <div style="font-size: 15px; font-weight: 700; color: #0f172a; margin-bottom: 6px;">Export Surface Data</div>
            <p style="font-size: 11.5px; color: #64748b; line-height: 1.45; margin-bottom: 10px;">
                {export_note}
            </p>
        </div>
        """, unsafe_allow_html=True)
        st.download_button(
            label="📥 Download 1 km Grid (CSV)",
            data=export_csv_bytes,
            file_name=f"ecopulse_delhi_1km_grid_{cur_date_slug}.csv",
            mime="text/csv",
            use_container_width=True,
            key="btn_export_grid_csv_sidebar"
        )

    # Left Map Panel
    with col_map:
        layer_key_map = {
            "Original Base Map (Clean)": "original",
            "Fused 1 km Grid (Crisp)": "fused",
            "Smooth Continuous Surface": "smooth",
            "Raw MODIS AOD": "aod",
            "Gap-filled only": "gap_filled",
            "Wind Flow Vectors": "wind"
        }
        active_layer_code = layer_key_map.get(st.session_state["layer_option"], "fused")
        
        basemap_code_map = {
            "OpenStreetMap (Real Streets)": "streets",
            "Esri World Street Map": "positron",
            "Positron (Light Retina)": "positron",
            "Satellite + Roads (Hybrid)": "satellite_hybrid",
            "Topographic": "topographic",
            "Dark Matter": "dark_matter",
            "Dark Matter (Neon)": "dark_matter",
            "OpenStreetMap": "streets"
        }
        active_basemap_code = basemap_code_map.get(st.session_state["basemap_theme"], "positron")
        
        render_leaflet_fused_map(
            grid_cells=active_grid,
            active_layer=active_layer_code,
            show_stations=st.session_state["show_stations"],
            show_anomalies=st.session_state["show_anomalies"],
            opacity=st.session_state["map_opacity"] / 100.0,
            basemap_theme=active_basemap_code,
            selected_station_name=focus_station,
            height=560,
            is_overview=False,
            stations=stations,
            wind_data=weather,
            show_wind=st.session_state["show_wind"],
            fire_hotspots=fires,
            show_fires=st.session_state["show_fires"],
            prediction_frames=prediction_frames,
            initial_center=init_center,
            initial_zoom=init_zoom,
            mask_delhi=st.session_state["mask_delhi"]
        )

    # Bottom Bar: CSV Export Action
    c_info, c_exp = st.columns([80, 20])
    with c_info:
        st.markdown(
            f'<div style="font-size:12px; color:#64748b; padding: 8px 4px;">'
            f'Showing <strong>{len(stations)} Live CPCB Stations</strong> · Move the time-prediction cursor directly below the map to scrub from Live Now up to +72h.'
            f'</div>',
            unsafe_allow_html=True
        )
    with c_exp:
        st.download_button(
            label="📥 Export CSV",
            data=export_csv_bytes,
            file_name=f"ecopulse_delhi_1km_grid_{cur_date_slug}.csv",
            mime="text/csv",
            key="btn_dl_csv_timeline",
            use_container_width=True,
            help="Download all 2,025 1×1 km cells as CSV"
        )
