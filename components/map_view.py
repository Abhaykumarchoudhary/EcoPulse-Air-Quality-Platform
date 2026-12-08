"""
Interactive Leaflet-based Geospatial Map Component for EcoPulse.
High-resolution 1 km PM2.5 gridded surface with Retina basemaps,
smooth contour heat surface, animated wind flow vectors, floating inspection HUD,
numeric station pins, pulsing radar hotspots, and quick landmark camera fly-to controls.
"""
import json
from typing import List, Dict, Any, Optional
import streamlit.components.v1 as components
from config import DELHI_CENTER, AQI_CATEGORIES, NCR_BOUNDS
from data.stations import STATIONS
from data.grid import load_delhi_boundary_geojson

def _safe_json_dumps(obj: Any) -> str:
    def _default(o):
        if hasattr(o, "item"):
            return o.item()
        if hasattr(o, "tolist"):
            return o.tolist()
        return str(o)
    return json.dumps(obj, default=_default)

def render_leaflet_fused_map(
    grid_cells: List[Dict[str, Any]],
    active_layer: str = "fused",         # "original", "fused", "smooth", "aod", "gap_filled", "wind", "heat"
    show_stations: bool = True,
    show_anomalies: bool = True,
    opacity: float = 0.65,
    basemap_theme: str = "streets",     # "streets", "positron", "dark_matter", "satellite_hybrid", "topographic"
    selected_station_name: Optional[str] = "Anand Vihar",
    height: int = 560,
    is_overview: bool = False,
    stations: Optional[List[Dict[str, Any]]] = None,
    wind_data: Optional[Dict[str, Any]] = None,
    show_wind: bool = False,
    fire_hotspots: Optional[List[Dict[str, Any]]] = None,
    show_fires: bool = False,
    prediction_frames: Optional[List[Dict[str, Any]]] = None,
    initial_center: Optional[List[float]] = None,
    initial_zoom: int = 10,
    mask_delhi: bool = False
):
    """
    Renders ultra-high quality Leaflet map with Retina basemaps, dual discrete/smooth modes,
    live wind flow streamlines, floating inspection HUD, numeric station badges,
    and an interactive on-map Time-Prediction Cursor (Live -> +72h).
    """
    grid_json = _safe_json_dumps(grid_cells)
    active_stations = stations if (stations and len(stations) > 0) else STATIONS
    stations_json = _safe_json_dumps(active_stations)
    categories_json = _safe_json_dumps(AQI_CATEGORIES)
    wind_info = wind_data or {"wind_speed": 5.4, "wind_direction": 290}
    wind_json = _safe_json_dumps(wind_info)
    bounds_json = _safe_json_dumps(NCR_BOUNDS)
    fires_json = _safe_json_dumps(fire_hotspots or [])
    frames_json = _safe_json_dumps(prediction_frames or [])
    has_frames_js = "true" if (prediction_frames and len(prediction_frames) > 1) else "false"
    show_fires_js = "true" if show_fires else "false"
    is_overview_js = "true" if is_overview else "false"
    mask_delhi_js = "true" if mask_delhi else "false"
    need_delhi_poly = mask_delhi or ((not is_overview) and (show_wind or ("wind" in (active_layer or "").lower())))
    boundary_json = _safe_json_dumps(load_delhi_boundary_geojson()) if need_delhi_poly else "null"
    
    # Normalize basemap theme key
    theme_key = (basemap_theme or "positron").lower()
    if theme_key in ["light", "default", "positron (light retina)"]:
        theme_key = "positron"
    elif theme_key in ["dark", "dark matter", "dark_matter", "dark matter (neon)"]:
        theme_key = "dark_matter"
    elif theme_key in ["satellite", "hybrid", "satellite + roads (hybrid)", "satellite_hybrid"]:
        theme_key = "satellite_hybrid"
    elif theme_key in ["topo", "topographic"]:
        theme_key = "topographic"
    elif theme_key in ["streets", "openstreetmap"]:
        theme_key = "streets"
    
    # Normalize layer key
    layer_key = (active_layer or "fused").lower()
    if "original" in layer_key or "clean" in layer_key or "base" in layer_key:
        layer_mode = "original"
    elif "smooth" in layer_key or "contour" in layer_key:
        layer_mode = "smooth"
    elif "aod" in layer_key:
        layer_mode = "aod"
    elif "gap" in layer_key:
        layer_mode = "gap_filled"
    elif "wind" in layer_key:
        layer_mode = "wind"
    else:
        layer_mode = "fused"

    html_code = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
        <script src="https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js"></script>
        <style>
            * {{ box-sizing: border-box; }}
            body {{ margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: transparent; overflow: hidden; }}
            #map-container {{ position: relative; width: 100%; height: {height}px; border-radius: 12px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(15, 23, 42, 0.15), 0 8px 10px -6px rgba(15, 23, 42, 0.1); border: 1px solid #cbd5e1; background: #e2e8f0; }}
            #map {{ width: 100%; height: 100%; }}
            
            /* Glassmorphic Floating HUD (Inspection Card) */
            .map-hud {{
                position: absolute;
                top: 14px;
                left: 14px;
                z-index: 1000;
                background: rgba(15, 23, 42, 0.88);
                backdrop-filter: blur(12px);
                -webkit-backdrop-filter: blur(12px);
                border: 1px solid rgba(255, 255, 255, 0.18);
                border-radius: 10px;
                padding: 10px 14px;
                color: #ffffff;
                min-width: 260px;
                box-shadow: 0 12px 30px rgba(0,0,0,0.3);
                transition: all 0.2s ease;
                pointer-events: none;
            }}
            .hud-header {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                border-bottom: 1px solid rgba(255, 255, 255, 0.12);
                padding-bottom: 6px;
                margin-bottom: 6px;
            }}
            .hud-title-box {{
                display: flex;
                align-items: center;
                gap: 6px;
            }}
            .hud-live-dot {{
                width: 8px;
                height: 8px;
                border-radius: 50%;
                background: #10b981;
                box-shadow: 0 0 8px #10b981;
                animation: pulse-dot 2s infinite;
            }}
            @keyframes pulse-dot {{
                0% {{ opacity: 1; transform: scale(1); }}
                50% {{ opacity: 0.4; transform: scale(0.85); }}
                100% {{ opacity: 1; transform: scale(1); }}
            }}
            .hud-title {{
                font-size: 12px;
                font-weight: 700;
                letter-spacing: 0.3px;
                color: #f8fafc;
            }}
            .hud-coords {{
                font-size: 10.5px;
                color: #94a3b8;
                font-family: monospace;
            }}
            .hud-grid {{
                display: grid;
                grid-template-columns: 1fr 1fr;
                gap: 6px 12px;
            }}
            .hud-item {{
                display: flex;
                flex-direction: column;
            }}
            .hud-label {{
                font-size: 9.5px;
                font-weight: 600;
                color: #94a3b8;
                letter-spacing: 0.4px;
                text-transform: uppercase;
            }}
            .hud-val {{
                font-size: 13px;
                font-weight: 700;
                color: #f1f5f9;
            }}
            .hud-val-tag {{
                display: inline-block;
                padding: 1px 6px;
                border-radius: 4px;
                font-size: 11px;
                font-weight: 700;
                margin-top: 1px;
            }}

            /* Quick-Jump Landmark Navigation Bar */
            .map-quick-nav {{
                position: absolute;
                top: 14px;
                right: 14px;
                z-index: 1000;
                display: flex;
                gap: 6px;
                background: rgba(255, 255, 255, 0.92);
                backdrop-filter: blur(8px);
                padding: 4px 6px;
                border-radius: 8px;
                border: 1px solid #cbd5e1;
                box-shadow: 0 4px 12px rgba(0,0,0,0.1);
            }}
            .nav-chip {{
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 600;
                color: #1e293b;
                cursor: pointer;
                transition: all 0.15s ease;
                outline: none;
            }}
            .nav-chip:hover {{
                background: #0f766e;
                color: #ffffff;
                border-color: #0f766e;
                transform: translateY(-1px);
            }}
            .nav-chip.reset-chip {{
                background: #f1f5f9;
                color: #475569;
            }}
            .nav-chip.reset-chip:hover {{
                background: #334155;
                color: #ffffff;
            }}

            /* Map Legend Bottom Left */
            .map-legend-box {{
                position: absolute;
                bottom: 18px;
                left: 18px;
                z-index: 1000;
                background: rgba(255, 255, 255, 0.96);
                backdrop-filter: blur(10px);
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 10px 14px;
                box-shadow: 0 4px 16px rgba(0,0,0,0.12);
                font-size: 11px;
                color: #1e293b;
            }}
            .legend-title {{
                font-weight: 700;
                font-size: 11.5px;
                margin-bottom: 6px;
                color: #0f172a;
                display: flex;
                align-items: center;
                gap: 6px;
            }}
            .legend-swatches {{
                display: flex;
                height: 12px;
                border-radius: 3px;
                overflow: hidden;
                margin-bottom: 4px;
                border: 1px solid #cbd5e1;
            }}
            .legend-swatch {{
                width: 28px;
                height: 100%;
            }}
            .legend-swatch-hatch {{
                width: 30px;
                height: 100%;
                background: repeating-linear-gradient(
                    45deg,
                    #94a3b8,
                    #94a3b8 2px,
                    #e2e8f0 2px,
                    #e2e8f0 6px
                );
            }}
            .legend-scale-labels {{
                display: flex;
                justify-content: space-between;
                font-size: 9.5px;
                color: #64748b;
                font-weight: 600;
                margin-bottom: 3px;
            }}
            .legend-subnote {{
                font-size: 9.5px;
                color: #64748b;
            }}

            /* Zoom level badge */
            .zoom-level-label {{
                position: absolute;
                bottom: 18px;
                right: 18px;
                z-index: 1000;
                background: rgba(255, 255, 255, 0.92);
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 3px 9px;
                font-size: 11px;
                color: #475569;
                font-weight: 600;
                box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            }}

            /* Below-Map Time Prediction Cursor Panel */
            .map-time-cursor {{
                margin-top: 10px;
                width: 100%;
                background: #0f172a;
                border: 1px solid #1e293b;
                border-radius: 12px;
                padding: 12px 16px;
                color: #f8fafc;
                box-shadow: 0 6px 20px rgba(15, 23, 42, 0.14);
            }}
            .tc-top-row {{
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 8px;
                margin-bottom: 6px;
                flex-wrap: wrap;
            }}
            .tc-left {{
                display: flex;
                align-items: center;
                gap: 8px;
            }}
            .tc-play-btn {{
                width: 26px;
                height: 26px;
                border-radius: 50%;
                border: 1px solid rgba(45, 212, 191, 0.5);
                background: rgba(20, 184, 166, 0.22);
                color: #5eead4;
                font-size: 11px;
                cursor: pointer;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: all 0.15s ease;
            }}
            .tc-play-btn:hover {{
                background: #0f766e;
                color: #ffffff;
            }}
            .tc-badge {{
                font-size: 10.5px;
                font-weight: 800;
                padding: 2px 7px;
                border-radius: 4px;
                letter-spacing: 0.3px;
            }}
            .tc-badge-live {{
                background: rgba(16, 185, 129, 0.2);
                color: #34d399;
                border: 1px solid rgba(16, 185, 129, 0.4);
            }}
            .tc-badge-pred {{
                background: rgba(139, 92, 246, 0.25);
                color: #c4b5fd;
                border: 1px solid rgba(139, 92, 246, 0.45);
            }}
            .tc-time-text {{
                font-size: 12px;
                font-weight: 700;
                color: #f1f5f9;
            }}
            .tc-right {{
                display: flex;
                align-items: center;
                gap: 8px;
                font-size: 11px;
            }}
            .tc-pm-pill {{
                padding: 2px 8px;
                border-radius: 5px;
                font-weight: 800;
                font-size: 11.5px;
            }}
            .tc-met {{
                color: #94a3b8;
                font-size: 10.5px;
            }}
            .tc-slider {{
                width: 100%;
                height: 6px;
                -webkit-appearance: none;
                appearance: none;
                background: linear-gradient(90deg, #10b981 0%, #14b8a6 35%, #8b5cf6 100%);
                border-radius: 999px;
                outline: none;
                cursor: pointer;
                margin: 2px 0 4px 0;
            }}
            .tc-slider::-webkit-slider-thumb {{
                -webkit-appearance: none;
                appearance: none;
                width: 16px;
                height: 16px;
                border-radius: 50%;
                background: #ffffff;
                border: 3px solid #14b8a6;
                box-shadow: 0 0 10px rgba(20, 184, 166, 0.85);
                cursor: grab;
            }}
            .tc-slider::-moz-range-thumb {{
                width: 16px;
                height: 16px;
                border-radius: 50%;
                background: #ffffff;
                border: 3px solid #14b8a6;
                box-shadow: 0 0 10px rgba(20, 184, 166, 0.85);
                cursor: grab;
            }}
            .tc-ticks {{
                display: flex;
                justify-content: space-between;
                gap: 4px;
                font-size: 10px;
                color: #94a3b8;
            }}
            .tc-tick-btn {{
                background: transparent;
                border: none;
                color: #94a3b8;
                font-size: 10px;
                font-weight: 600;
                cursor: pointer;
                padding: 1px 4px;
                border-radius: 3px;
            }}
            .tc-tick-btn:hover, .tc-tick-btn.active {{
                color: #5eead4;
                background: rgba(20, 184, 166, 0.16);
            }}

            /* Custom Station Pin Badges */
            .station-pin-container {{
                display: flex;
                flex-direction: column;
                align-items: center;
                position: relative;
                cursor: pointer;
            }}
            .station-pin-badge {{
                width: 32px;
                height: 32px;
                border-radius: 50%;
                color: #ffffff;
                font-weight: 800;
                font-size: 11px;
                display: flex;
                align-items: center;
                justify-content: center;
                border: 2px solid #ffffff;
                box-shadow: 0 4px 10px rgba(0,0,0,0.35);
                transition: transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1);
                z-index: 2;
            }}
            .station-pin-container:hover .station-pin-badge {{
                transform: scale(1.22);
            }}
            .station-pin-name {{
                font-size: 10px;
                font-weight: 700;
                color: #0f172a;
                background: rgba(255, 255, 255, 0.96);
                padding: 1.5px 6px;
                border-radius: 4px;
                border: 1px solid #cbd5e1;
                margin-top: 2px;
                white-space: nowrap;
                box-shadow: 0 2px 5px rgba(0,0,0,0.12);
                z-index: 2;
            }}
            
            /* Pulsing Radar Ring on Worst Hotspot */
            .radar-ripple {{
                position: absolute;
                top: 0;
                left: 0;
                width: 32px;
                height: 32px;
                border-radius: 50%;
                border: 2px solid #ef4444;
                animation: ripple 2.2s cubic-bezier(0, 0.2, 0.8, 1) infinite;
                pointer-events: none;
                z-index: 1;
            }}
            .radar-ripple.delayed {{
                animation-delay: 1.1s;
            }}
            @keyframes ripple {{
                0% {{ transform: scale(0.9); opacity: 0.95; }}
                100% {{ transform: scale(2.6); opacity: 0; }}
            }}

            /* Wind vector arrow marker */
            .wind-arrow-wrap {{
                display: flex;
                align-items: center;
                justify-content: center;
                pointer-events: none;
                transition: transform 0.3s ease;
            }}
            .wind-arrow-icon {{
                color: rgba(14, 165, 233, 0.85);
                filter: drop-shadow(0 0 2px rgba(255,255,255,0.7));
            }}

            /* Leaflet popup customization */
            .leaflet-popup-content-wrapper {{
                background: #ffffff;
                border-radius: 10px;
                padding: 4px;
                box-shadow: 0 10px 25px rgba(0,0,0,0.2);
                border: 1px solid #e2e8f0;
            }}
            .custom-cell-popup {{
                padding: 6px 8px;
                font-family: inherit;
            }}
            .popup-station-name {{
                font-size: 14px;
                font-weight: 700;
                color: #0f172a;
                margin-bottom: 3px;
            }}
            .popup-pm-val {{
                font-size: 20px;
                font-weight: 800;
                color: #ef4444;
                margin-bottom: 2px;
            }}
            .popup-category {{
                font-size: 12px;
                font-weight: 600;
                color: #64748b;
                margin-bottom: 6px;
            }}
            .popup-meta {{
                font-size: 11px;
                color: #475569;
                border-top: 1px solid #f1f5f9;
                padding-top: 4px;
                display: flex;
                flex-direction: column;
                gap: 2px;
            }}
        </style>
    </head>
    <body>
        <div id="map-container">
            <div id="map"></div>

            <!-- Floating Glassmorphism Inspection HUD -->
            <div class="map-hud" id="map-hud">
                <div class="hud-header">
                    <div class="hud-title-box">
                        <span class="hud-live-dot"></span>
                        <span class="hud-title" id="hud-title">Delhi-NCR 1 km Surface</span>
                    </div>
                    <span class="hud-coords" id="hud-coords">28.614°N, 77.209°E</span>
                </div>
                <div class="hud-grid">
                    <div class="hud-item">
                        <span class="hud-label">Estimated PM₂.₅</span>
                        <span class="hud-val" id="hud-pm">Hover over map</span>
                    </div>
                    <div class="hud-item">
                        <span class="hud-label">Satellite AOD</span>
                        <span class="hud-val" id="hud-aod">--</span>
                    </div>
                    <div class="hud-item">
                        <span class="hud-label">Model Sigma</span>
                        <span class="hud-val" id="hud-sigma">--</span>
                    </div>
                    <div class="hud-item">
                        <span class="hud-label">Data Ingestion</span>
                        <span class="hud-val" id="hud-source">--</span>
                    </div>
                </div>
            </div>

            <!-- Quick Landmark Navigation Bar -->
            <div class="map-quick-nav">
                <button class="nav-chip" onclick="flyToLoc(28.6468, 77.3160, 12, 'Anand Vihar')">📍 Anand Vihar</button>
                <button class="nav-chip" onclick="flyToLoc(28.7328, 77.1706, 12, 'Jahangirpuri')">📍 Jahangirpuri</button>
                <button class="nav-chip" onclick="flyToLoc(28.6304, 77.2177, 12, 'Central Delhi')">📍 Connaught Pl</button>
                <button class="nav-chip" onclick="flyToLoc(28.5562, 77.1000, 12, 'IGI Airport')">📍 IGI Airport</button>
                <button class="nav-chip reset-chip" onclick="flyToLoc(28.6139, 77.2090, 10, 'Delhi-NCR')">🔄 NCR Full</button>
            </div>

            <!-- Bottom Left Legend -->
            <div class="map-legend-box">
                <div class="legend-title">
                    <span>PM<sub>2.5</sub> (µg/m³) · 1×1 km CPCB Scale</span>
                </div>
                <div class="legend-swatches" style="width: 210px; background: linear-gradient(90deg, #16a34a 0%, #22c55e 14%, #84cc16 28%, #eab308 42%, #f97316 56%, #ef4444 74%, #b91c1c 88%, #7f1d1d 100%);"></div>
                <div class="legend-scale-labels" style="width: 210px;">
                    <span>0</span><span>30</span><span>60</span><span>90</span><span>120</span><span>250+</span>
                </div>
                <div class="legend-subnote">{"Masked to NCT Delhi (~1,483 km²) · Dashed border = boundary cell" if mask_delhi else "Good · Sat · Mod · Poor · Very Poor · Severe"}</div>
            </div>

            <canvas id="wind-stream-canvas" style="position:absolute; top:0; left:0; width:100%; height:100%; z-index:450; pointer-events:none; display:none;"></canvas>
            <div id="wind-dir-pill" style="position:absolute; bottom:48px; right:18px; z-index:1000; background:rgba(15,23,42,0.88); color:#e0f2fe; border:1px solid rgba(56,189,248,0.45); border-radius:8px; padding:4px 10px; font-size:11px; font-weight:600; box-shadow:0 4px 12px rgba(0,0,0,0.2); display:none;">💨 --</div>
            <div class="zoom-level-label" id="zoom-label">Delhi · Zoom 10</div>
        </div>

        <!-- Interactive Time Prediction Cursor Below Map (Live Now -> +72h Forecast) -->
        <div class="map-time-cursor" id="map-time-cursor" style="display: {"block" if (prediction_frames and len(prediction_frames) > 1) else "none"};">
            <div class="tc-top-row">
                <div class="tc-left">
                    <button class="tc-play-btn" id="tc-play-btn" onclick="togglePlayCursor()" title="Animate future prediction">▶</button>
                    <span class="tc-badge tc-badge-live" id="tc-badge">● LIVE NOW</span>
                    <span class="tc-time-text" id="tc-time-label">Current Telemetry</span>
                </div>
                <div class="tc-right">
                    <span class="tc-met" id="tc-met-label">Wind -- · BLH --</span>
                    <span class="tc-pm-pill" id="tc-pm-pill" style="background:#fee2e2; color:#991b1b;">-- µg/m³</span>
                </div>
            </div>
            <input type="range" class="tc-slider" id="tc-slider" min="0" max="{max(0, len(prediction_frames or []) - 1)}" value="0" step="1" oninput="setPredictionFrame(parseInt(this.value))" />
            <div class="tc-ticks" id="tc-ticks"></div>
        </div>

        <!-- SVG Patterns for Gap-fill Hatching -->
        <svg width="0" height="0" style="position:absolute;">
            <defs>
                <pattern id="gapfill-hatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
                    <line x1="0" y1="0" x2="0" y2="8" stroke="#0f172a" stroke-width="2.5" opacity="0.65" />
                </pattern>
            </defs>
        </svg>

        <script>
            var center = {initial_center or DELHI_CENTER};
            var initZoom = {int(initial_zoom)};
            var map = L.map('map', {{
                center: center,
                zoom: initZoom,
                zoomControl: true,
                attributionControl: false,
                preferCanvas: true
            }});
            document.getElementById('zoom-label').innerText = 'Delhi · Zoom ' + initZoom;

            map.on('zoomend', function() {{
                document.getElementById('zoom-label').innerText = 'Delhi · Zoom ' + map.getZoom();
            }});

            // High-Resolution & 100% Free Basemap Providers (Zero API Keys Required)
            var basemaps = {{
                "streets": L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
                    maxZoom: 19,
                    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                }}),
                "positron": L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                    maxZoom: 19,
                    attribution: 'Esri World Street Map'
                }}),
                "dark_matter": L.tileLayer('https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
                    maxZoom: 19,
                    attribution: '&copy; OpenStreetMap'
                }}),
                "satellite_hybrid": L.layerGroup([
                    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                        maxZoom: 19,
                        attribution: 'Esri Satellite'
                    }}),
                    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                        maxZoom: 19,
                        attribution: 'Esri Reference'
                    }})
                ]),
                "topographic": L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                    maxZoom: 18,
                    attribution: 'Esri Topo'
                }})
            }};

            var requestedTheme = "{theme_key}";
            var activeBasemapLayer = basemaps[requestedTheme] || basemaps["streets"];
            activeBasemapLayer.addTo(map);

            var gridData = {grid_json};
            var stationsData = {stations_json};
            var windInfo = {wind_json};
            var ncrBounds = {bounds_json};
            var predictionFrames = {frames_json};
            var hasPredictionFrames = {has_frames_js};
            var categoriesList = {categories_json};
            var currentFrameIdx = 0;
            var playTimer = null;
            var layerMode = "{layer_mode}";
            var layerOpacity = {opacity};
            var showStations = {"true" if show_stations else "false"};
            var showAnomalies = {"true" if show_anomalies else "false"};
            var selectedStation = "{selected_station_name}";

            var hudTitle = document.getElementById('hud-title');
            var hudCoords = document.getElementById('hud-coords');
            var hudPm = document.getElementById('hud-pm');
            var hudAod = document.getElementById('hud-aod');
            var hudSigma = document.getElementById('hud-sigma');
            var hudSource = document.getElementById('hud-source');
            var hudDot = document.querySelector('.hud-live-dot');

            function getAqiCat(pm) {{
                var v = Math.max(0, Number(pm || 0));
                for (var idx = 0; idx < categoriesList.length; idx++) {{
                    var c = categoriesList[idx];
                    if (v <= c.max) return c;
                }}
                return categoriesList[categoriesList.length - 1];
            }}

            var COLOR_STOPS = [
                [0,   [22, 163, 74]],
                [30,  [34, 197, 94]],
                [60,  [132, 204, 22]],
                [90,  [234, 179, 8]],
                [120, [249, 115, 22]],
                [155, [239, 68, 68]],
                [250, [185, 28, 28]],
                [350, [127, 29, 29]]
            ];
            function getContinuousAqiColor(pm) {{
                var v = Math.max(0, Number(pm || 0));
                for (var i = 0; i < COLOR_STOPS.length - 1; i++) {{
                    var v0 = COLOR_STOPS[i][0], c0 = COLOR_STOPS[i][1];
                    var v1 = COLOR_STOPS[i + 1][0], c1 = COLOR_STOPS[i + 1][1];
                    if (v <= v1) {{
                        var t = (v - v0) / Math.max(v1 - v0, 1e-6);
                        var r = Math.round(c0[0] + t * (c1[0] - c0[0]));
                        var g = Math.round(c0[1] + t * (c1[1] - c0[1]));
                        var b = Math.round(c0[2] + t * (c1[2] - c0[2]));
                        return '#' + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
                    }}
                }}
                return '#7f1d1d';
            }}

            // Initialize mutable current fields for grid & live stations
            gridData.forEach(function(cell) {{
                cell.cur_pm25 = cell.pm25;
                cell.cur_aod = cell.aod;
                cell.cur_sigma = cell.sigma || 14.2;
                cell.cur_cat = cell.category;
                cell.cur_color = cell.color;
                cell.cur_bg = cell.bg_color;
                cell.cur_text = cell.text_color;
            }});
            stationsData.forEach(function(st) {{
                st.live_pm25 = st.pm25;
                st.cur_pm25 = st.pm25;
                st.cur_status = st.status;
            }});

            // Fly to landmark function
            window.flyToLoc = function(lat, lon, zoom, name) {{
                map.flyTo([lat, lon], zoom, {{ duration: 1.2, easeLinearity: 0.25 }});
                hudTitle.innerText = name;
                hudCoords.innerText = lat.toFixed(3) + '°N, ' + lon.toFixed(3) + '°E';
            }};

            // 0. Optional NCT Delhi Official Boundary Polygon Overlay
            var maskDelhi = {mask_delhi_js};
            var delhiBoundaryGeo = {boundary_json};
            if (maskDelhi && delhiBoundaryGeo) {{
                L.geoJSON(delhiBoundaryGeo, {{
                    style: {{
                        color: '#0f172a',
                        weight: 2.5,
                        opacity: 0.92,
                        fill: false,
                        dashArray: '6,4'
                    }},
                    interactive: false
                }}).addTo(map);
            }}

            // 1. Smooth Heatmap Mode via Leaflet-Heat (CPCB 0..300+ calibrated stops)
            var heatLayerObj = null;
            if (layerMode === "smooth") {{
                var heatPoints = [];
                gridData.forEach(function(cell) {{
                    if (!maskDelhi || cell.in_delhi !== false) {{
                        heatPoints.push([cell.center_lat, cell.center_lon, Math.min(1.0, Math.max(0.02, cell.cur_pm25 / 300.0))]);
                    }}
                }});
                heatLayerObj = L.heatLayer(heatPoints, {{
                    radius: 34,
                    blur: 22,
                    maxZoom: 14,
                    max: 1.0,
                    gradient: {{
                        0.10: '#22c55e',
                        0.20: '#84cc16',
                        0.30: '#eab308',
                        0.40: '#f97316',
                        0.60: '#ef4444',
                        0.85: '#b91c1c',
                        1.00: '#7f1d1d'
                    }}
                }}).addTo(map);
            }}

            // 2. High-Resolution Discrete 1 km Grid Cells
            var gridRects = [];
            if (layerMode !== "original") {{
                gridData.forEach(function(cell) {{
                    if (maskDelhi && cell.in_delhi === false) {{
                        gridRects.push(null);
                        return;
                    }}
                    var bounds = [[cell.lat_min, cell.lon_min], [cell.lat_max, cell.lon_max]];
                    var fillColor = getContinuousAqiColor(cell.cur_pm25);
                    var isBoundaryCell = maskDelhi && (cell.delhi_mask_status === "boundary");
                    var fillOpacity = (layerMode === "smooth") ? 0.03 : layerOpacity;
                    var strokeColor = (layerMode === "smooth") ? "transparent" : (isBoundaryCell ? "#0f766e" : (cell.is_gap_filled ? "#475569" : "rgba(255,255,255,0.45)"));
                    var strokeWidth = (layerMode === "smooth") ? 0 : (isBoundaryCell ? 1.15 : (cell.is_gap_filled ? 0.7 : 0.30));

                    if (layerMode === "aod") {{
                        var aodVal = cell.cur_aod;
                        fillColor = aodVal > 0.85 ? "#b91c1c" : aodVal > 0.60 ? "#f97316" : aodVal > 0.35 ? "#eab308" : "#22c55e";
                    }} else if (layerMode === "gap_filled") {{
                        if (!cell.is_gap_filled) {{
                            fillOpacity = 0.06;
                        }} else {{
                            fillColor = "#ef4444";
                            fillOpacity = 0.85;
                        }}
                    }}

                    var rect = L.rectangle(bounds, {{
                        color: strokeColor,
                        weight: strokeWidth,
                        dashArray: (isBoundaryCell || cell.is_gap_filled) ? '3,3' : null,
                        fillColor: fillColor,
                        fillOpacity: fillOpacity
                    }}).addTo(map);

                    // Hover interaction: Live update HUD for active cursor time
                    rect.on('mouseover', function() {{
                        rect.setStyle({{ color: '#38bdf8', weight: 2.0 }});
                        rect.bringToFront();

                        var fObj = hasPredictionFrames ? predictionFrames[currentFrameIdx] : null;
                        var timeTag = (fObj && fObj.is_forecast) ? (' (' + fObj.short_label + ' Forecast)') : '';
                        var distNote = cell.nearest_station_km !== undefined ? (' (' + cell.nearest_station_km + ' km)') : '';
                        hudTitle.innerText = cell.nearest_station + distNote + timeTag;
                        hudCoords.innerText = cell.center_lat.toFixed(3) + '°N, ' + cell.center_lon.toFixed(3) + '°E';
                        hudPm.innerHTML = `<span class="hud-val-tag" style="background:${{cell.cur_bg}}; color:${{cell.cur_text}};">${{cell.cur_pm25}} µg/m³ (${{cell.cur_cat}})</span>`;
                        hudAod.innerText = cell.cur_aod + ' (CAMS AOD)';
                        hudSigma.innerText = '± ' + cell.cur_sigma + ' µg/m³';
                        hudSource.innerText = (fObj && fObj.is_forecast) ? fObj.source : (cell.is_gap_filled ? 'Gap-Fill RF (No AOD)' : 'Exp 2b + Station Fusion');
                    }});

                    rect.on('mouseout', function() {{
                        rect.setStyle({{ color: strokeColor, weight: strokeWidth }});
                    }});

                    rect.bindPopup(function() {{
                        var fObj = hasPredictionFrames ? predictionFrames[currentFrameIdx] : null;
                        var hTxt = (fObj && fObj.is_forecast) ? ((fObj.is_experimental ? 'Experimental ' : 'Predicted ') + fObj.full_label) : 'Live 1×1 km Cell';
                        var ow = cell.delhi_overlap_weight !== undefined ? cell.delhi_overlap_weight : 1.0;
                        var bLine = (maskDelhi && cell.delhi_mask_status === 'boundary')
                            ? '<span>🗺️ Coverage: <strong>Partial Boundary (w=' + ow + ')</strong></span>'
                            : (maskDelhi ? '<span>🗺️ Coverage: <strong>Interior NCT Delhi (w=1.0)</strong></span>' : '');
                        var dKm = cell.nearest_station_km !== undefined ? (' (' + cell.nearest_station_km + ' km)') : '';
                        return `
                            <div class="custom-cell-popup">
                                <div class="popup-station-name">${{cell.nearest_station}}${{dKm}} (${{hTxt}})</div>
                                <div class="popup-pm-val" style="color:${{cell.cur_color}};">${{cell.cur_pm25}} µg/m³</div>
                                <div class="popup-category">${{cell.cur_cat}} Air Quality</div>
                                <div class="popup-meta">
                                    <span>🛰️ CAMS AOD (~40 km): <strong>${{cell.cur_aod}}</strong></span>
                                    <span>🎯 Uncertainty: <strong>± ${{cell.cur_sigma}} µg/m³</strong></span>
                                    <span>📡 Method: <strong>${{(fObj && fObj.is_forecast) ? fObj.source : (cell.is_gap_filled ? 'Gap-Fill RF Model' : 'Exp 2b + Station Fusion')}}</strong></span>
                                    ${{bLine}}
                                </div>
                            </div>
                        `;
                    }});

                    gridRects.push({{ rect: rect, cell: cell, strokeColor: strokeColor, strokeWidth: strokeWidth }});
                }});
            }}

            // 3. Live & Predicted Wind Streamlines & Animated Vectors (Full Map Delhi Polygon Only)
            var isOverviewMap = {is_overview_js};
            var windEnabled = (!isOverviewMap) && (layerMode === "wind" || { "true" if show_wind else "false" });
            var windMarkers = [];
            var activeWindDir = Number(windInfo.wind_direction || 290);
            var activeWindSpeed = Number(windInfo.wind_speed || 5.4);

            var delhiOuterRing = null;
            if (delhiBoundaryGeo && delhiBoundaryGeo.features && delhiBoundaryGeo.features.length > 0) {{
                var g0 = delhiBoundaryGeo.features[0].geometry;
                if (g0 && g0.type === "Polygon" && g0.coordinates.length > 0) {{
                    delhiOuterRing = g0.coordinates[0];
                }} else if (g0 && g0.type === "MultiPolygon" && g0.coordinates.length > 0 && g0.coordinates[0].length > 0) {{
                    delhiOuterRing = g0.coordinates[0][0];
                }}
            }}

            function isPointInDelhiRing(lon, lat) {{
                if (!delhiOuterRing || delhiOuterRing.length < 3) return true;
                var inside = false;
                for (var i = 0, j = delhiOuterRing.length - 1; i < delhiOuterRing.length; j = i++) {{
                    var xi = delhiOuterRing[i][0], yi = delhiOuterRing[i][1];
                    var xj = delhiOuterRing[j][0], yj = delhiOuterRing[j][1];
                    var intersect = ((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / ((yj - yi) || 1e-12) + xi);
                    if (intersect) inside = !inside;
                }}
                return inside;
            }}

            function degToCompass(deg) {{
                var dirs = ['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW'];
                return dirs[Math.round((((deg % 360) + 360) % 360) / 22.5) % 16];
            }}

            function updateWindOverlayState(wDir, wSpd) {{
                activeWindDir = Number(wDir || 290);
                activeWindSpeed = Math.max(1.0, Number(wSpd || 5.4));
                var downwindDeg = (activeWindDir + 180) % 360;

                var pill = document.getElementById('wind-dir-pill');
                if (pill) {{
                    if (windEnabled) {{
                        pill.style.display = 'block';
                        pill.innerText = '💨 Delhi Flow: ' + degToCompass(activeWindDir) + ' → ' + degToCompass(downwindDeg) + ' (' + Math.round(activeWindDir) + '°) · ' + activeWindSpeed.toFixed(1) + ' km/h';
                    }} else {{
                        pill.style.display = 'none';
                    }}
                }}

                var svgs = document.querySelectorAll('.wind-svg-rot');
                svgs.forEach(function(svg) {{
                    svg.style.transform = 'rotate(' + downwindDeg + 'deg)';
                }});
            }}

            if (windEnabled) {{
                var initDownwindDeg = (activeWindDir + 180) % 360;
                var latSpan = ncrBounds.lat_max - ncrBounds.lat_min;
                var lonSpan = ncrBounds.lon_max - ncrBounds.lon_min;
                for (var r_idx = 1; r_idx <= 7; r_idx++) {{
                    for (var c_idx = 1; c_idx <= 7; c_idx++) {{
                        var wLat = ncrBounds.lat_min + (r_idx / 8) * latSpan;
                        var wLon = ncrBounds.lon_min + (c_idx / 8) * lonSpan;
                        if (!isPointInDelhiRing(wLon, wLat)) continue;
                        var arrowSvg = `
                            <svg class="wind-svg-rot" width="22" height="22" viewBox="0 0 24 24" fill="none" style="transform: rotate(${{initDownwindDeg}}deg); transition: transform 0.3s ease;">
                                <path d="M12 2L19 21L12 17L5 21L12 2Z" fill="#0284c7" stroke="#ffffff" stroke-width="1.2" opacity="0.88"/>
                            </svg>
                        `;
                        var windIcon = L.divIcon({{
                            html: arrowSvg,
                            className: 'wind-arrow-wrap',
                            iconSize: [22, 22],
                            iconAnchor: [11, 11]
                        }});
                        var wm = L.marker([wLat, wLon], {{ icon: windIcon, interactive: false }}).addTo(map);
                        windMarkers.push(wm);
                    }}
                }}

                // Smooth 60 FPS Canvas Wind Streamlines clipped strictly to NCT Delhi boundary
                var windCanvas = document.getElementById('wind-stream-canvas');
                var mapBox = document.getElementById('map-container');
                if (windCanvas && mapBox) {{
                    windCanvas.style.display = 'block';
                    var ctx = windCanvas.getContext('2d');
                    var projRing = [];
                    var delhiBox = {{ minX: 0, maxX: 800, minY: 0, maxY: 560 }};

                    function updateProjectedDelhiPoly() {{
                        var W = windCanvas.width;
                        var H = windCanvas.height;
                        if (!delhiOuterRing || delhiOuterRing.length < 3) {{
                            projRing = [];
                            delhiBox = {{ minX: 0, maxX: W, minY: 0, maxY: H }};
                            return;
                        }}
                        projRing = [];
                        var mnX = Infinity, mxX = -Infinity, mnY = Infinity, mxY = -Infinity;
                        for (var i = 0; i < delhiOuterRing.length; i++) {{
                            var p = map.latLngToContainerPoint([delhiOuterRing[i][1], delhiOuterRing[i][0]]);
                            projRing.push([p.x, p.y]);
                            if (p.x < mnX) mnX = p.x;
                            if (p.x > mxX) mxX = p.x;
                            if (p.y < mnY) mnY = p.y;
                            if (p.y > mxY) mxY = p.y;
                        }}
                        delhiBox = {{
                            minX: Math.max(0, mnX),
                            maxX: Math.min(W, mxX),
                            minY: Math.max(0, mnY),
                            maxY: Math.min(H, mxY)
                        }};
                    }}

                    function resizeWindCanvas() {{
                        windCanvas.width = mapBox.clientWidth || 800;
                        windCanvas.height = mapBox.clientHeight || 560;
                        updateProjectedDelhiPoly();
                    }}
                    resizeWindCanvas();
                    window.addEventListener('resize', resizeWindCanvas);

                    function spawnPt() {{
                        var bw = Math.max(20, delhiBox.maxX - delhiBox.minX);
                        var bh = Math.max(20, delhiBox.maxY - delhiBox.minY);
                        return {{
                            x: delhiBox.minX + Math.random() * bw,
                            y: delhiBox.minY + Math.random() * bh,
                            age: 0,
                            maxAge: 42 + Math.floor(Math.random() * 42),
                            speedScale: 0.75 + Math.random() * 0.55
                        }};
                    }}

                    var numParticles = 150;
                    var particles = [];
                    for (var pIdx = 0; pIdx < numParticles; pIdx++) {{
                        var sp = spawnPt();
                        sp.age = Math.floor(Math.random() * sp.maxAge);
                        particles.push(sp);
                    }}

                    function stepWindStreamlines() {{
                        var W = windCanvas.width;
                        var H = windCanvas.height;
                        if (W > 0 && H > 0) {{
                            ctx.globalCompositeOperation = 'destination-out';
                            ctx.fillStyle = 'rgba(0, 0, 0, 0.16)';
                            ctx.fillRect(0, 0, W, H);
                            ctx.globalCompositeOperation = 'source-over';

                            ctx.save();
                            if (projRing.length >= 3) {{
                                ctx.beginPath();
                                ctx.moveTo(projRing[0][0], projRing[0][1]);
                                for (var pi = 1; pi < projRing.length; pi++) {{
                                    ctx.lineTo(projRing[pi][0], projRing[pi][1]);
                                }}
                                ctx.closePath();
                                ctx.clip();
                            }}

                            var downwindRad = ((activeWindDir + 180) % 360) * Math.PI / 180.0;
                            var baseVx = Math.sin(downwindRad);
                            var baseVy = -Math.cos(downwindRad);
                            var pxPerFrame = Math.min(4.2, Math.max(1.1, activeWindSpeed * 0.24));

                            ctx.lineWidth = 1.9;
                            ctx.lineCap = 'round';

                            for (var k = 0; k < particles.length; k++) {{
                                var pt = particles[k];
                                var oldX = pt.x;
                                var oldY = pt.y;
                                var swirl = 0.08 * Math.sin(pt.x * 0.014 + pt.y * 0.011);
                                var vx = (baseVx - baseVy * swirl) * pxPerFrame * pt.speedScale;
                                var vy = (baseVy + baseVx * swirl) * pxPerFrame * pt.speedScale;

                                pt.x += vx;
                                pt.y += vy;
                                pt.age += 1;

                                var alpha = Math.sin((pt.age / pt.maxAge) * Math.PI) * 0.88;
                                ctx.strokeStyle = 'rgba(56, 189, 248, ' + alpha.toFixed(3) + ')';
                                ctx.beginPath();
                                ctx.moveTo(oldX, oldY);
                                ctx.lineTo(pt.x, pt.y);
                                ctx.stroke();

                                if (pt.age >= pt.maxAge || pt.x < delhiBox.minX - 10 || pt.x > delhiBox.maxX + 10 || pt.y < delhiBox.minY - 10 || pt.y > delhiBox.maxY + 10) {{
                                    particles[k] = spawnPt();
                                }}
                            }}
                            ctx.restore();
                        }}
                        requestAnimationFrame(stepWindStreamlines);
                    }}

                    map.on('movestart zoomstart', function() {{
                        ctx.clearRect(0, 0, windCanvas.width, windCanvas.height);
                    }});
                    map.on('moveend zoomend viewreset', function() {{
                        updateProjectedDelhiPoly();
                    }});
                    requestAnimationFrame(stepWindStreamlines);
                }}
                updateWindOverlayState(activeWindDir, activeWindSpeed);
            }}

            // 4. Live API Station Markers (Persistent across Live & Future Cursor States)
            var stationMarkers = [];
            function buildStationTooltip(st, fObj) {{
                var isPred = (fObj && fObj.is_forecast);
                var delta = Math.round(st.cur_pm25 - st.live_pm25);
                var deltaStr = delta >= 0 ? ('▲ +' + delta) : ('▼ ' + delta);
                var deltaClr = delta > 0 ? '#dc2626' : '#16a34a';
                var predLine = isPred
                    ? `Predicted (${{fObj.short_label}}): <b>${{st.cur_pm25}} µg/m³</b> (${{st.cur_status}}) <span style="color:${{deltaClr}}; font-weight:700;">${{deltaStr}}</span><br>`
                    : '';
                return `
                    <div style="font-family:sans-serif; padding:2px;">
                        <strong>${{st.name}}</strong><br>
                        Live API Now: <b>${{st.live_pm25}} µg/m³</b> (${{st.status}})<br>
                        ${{predLine}}
                        <span style="font-size:10px; color:#64748b;">Source: ${{st.source || 'CPCB Live API'}}</span>
                    </div>
                `;
            }}

            if (showStations) {{
                stationsData.forEach(function(st, stIdx) {{
                    var isWorst = st.is_worst;
                    var isTarget = (selectedStation && selectedStation !== "None" && selectedStation !== "All stations" &&
                        (st.name.toLowerCase() === selectedStation.toLowerCase() || st.name.toLowerCase().indexOf(selectedStation.toLowerCase()) !== -1));
                    var markerColor = getAqiCat(st.cur_pm25).color;
                    var ringStyle = isTarget ? "box-shadow: 0 0 0 4px #38bdf8, 0 4px 12px rgba(0,0,0,0.45); transform: scale(1.15);" : "";

                    var badgeHtml = `
                        <div class="station-pin-container ${{isWorst ? 'worst-station' : ''}}">
                            ${{isWorst ? '<div class="radar-ripple"></div><div class="radar-ripple delayed"></div>' : ''}}
                            <div class="station-pin-badge" id="st-badge-${{stIdx}}" style="background:${{markerColor}}; ${{ringStyle}}">
                                <span class="station-pin-val" id="st-val-${{stIdx}}">${{st.cur_pm25}}</span>
                            </div>
                            <div class="station-pin-name">${{st.name}}</div>
                        </div>
                    `;

                    var pinIcon = L.divIcon({{
                        html: badgeHtml,
                        className: 'station-badge-icon',
                        iconSize: [36, 44],
                        iconAnchor: [18, 22]
                    }});

                    var marker = L.marker([st.lat, st.lon], {{ icon: pinIcon, zIndexOffset: isTarget ? 1200 : (isWorst ? 1000 : 500) }}).addTo(map);

                    marker.on('click', function() {{
                        var fObj = hasPredictionFrames ? predictionFrames[currentFrameIdx] : null;
                        map.flyTo([st.lat, st.lon], 12, {{ duration: 1.2 }});
                        hudTitle.innerText = st.name + ((fObj && fObj.is_forecast) ? (' (' + fObj.short_label + ' Forecast)') : ' (Live Sensor)');
                        hudCoords.innerText = st.lat.toFixed(3) + '°N, ' + st.lon.toFixed(3) + '°E';
                        var cObj = getAqiCat(st.cur_pm25);
                        var liveNote = (fObj && fObj.is_forecast) ? (' · Live: ' + st.live_pm25) : '';
                        hudPm.innerHTML = `<span class="hud-val-tag" style="background:${{cObj.bg}}; color:${{cObj.text}};">${{st.cur_pm25}} µg/m³ (${{st.cur_status}}${{liveNote}})</span>`;
                        hudAod.innerText = ((fObj ? fObj.aod : null) || st.aod || 0.48) + ' (Collocated)';
                        hudSigma.innerText = (fObj && fObj.is_forecast) ? ('± ' + fObj.uncertainty_sigma + ' µg/m³') : ('MAE ' + (st.loso_mae || 24.5) + ' µg/m³');
                        hudSource.innerText = st.source || 'CPCB Official Telemetry';
                    }});

                    marker.bindTooltip(buildStationTooltip(st, null), {{ direction: 'top', offset: [0, -16] }});
                    stationMarkers.push({{ marker: marker, st: st, idx: stIdx }});
                }});
            }}

            // 5. Time Prediction Cursor Controller
            window.setPredictionFrame = function(frameIdx) {{
                if (!hasPredictionFrames || !predictionFrames[frameIdx]) return;
                currentFrameIdx = frameIdx;
                var f = predictionFrames[frameIdx];

                var sliderEl = document.getElementById('tc-slider');
                if (sliderEl && parseInt(sliderEl.value) !== frameIdx) sliderEl.value = frameIdx;

                // Update cursor bar header
                var badgeEl = document.getElementById('tc-badge');
                var timeEl = document.getElementById('tc-time-label');
                var metEl = document.getElementById('tc-met-label');
                var pmPillEl = document.getElementById('tc-pm-pill');

                if (f.is_forecast) {{
                    if (f.is_experimental || f.offset_h > 24) {{
                        badgeEl.className = 'tc-badge tc-badge-pred';
                        badgeEl.style.background = 'rgba(245, 158, 11, 0.22)';
                        badgeEl.style.color = '#fcd34d';
                        badgeEl.style.borderColor = 'rgba(245, 158, 11, 0.45)';
                        badgeEl.innerText = '⚠ EXPERIMENTAL NWP';
                    }} else {{
                        badgeEl.className = 'tc-badge tc-badge-pred';
                        badgeEl.style.background = '';
                        badgeEl.style.color = '';
                        badgeEl.style.borderColor = '';
                        badgeEl.innerText = '🔮 EVALUATED ML';
                    }}
                    if (hudDot) {{
                        hudDot.style.background = (f.is_experimental || f.offset_h > 24) ? '#f59e0b' : '#a78bfa';
                        hudDot.style.boxShadow = (f.is_experimental || f.offset_h > 24) ? '0 0 8px #f59e0b' : '0 0 8px #a78bfa';
                    }}
                }} else {{
                    badgeEl.className = 'tc-badge tc-badge-live';
                    badgeEl.style.background = '';
                    badgeEl.style.color = '';
                    badgeEl.style.borderColor = '';
                    badgeEl.innerText = '● LIVE NOW';
                    if (hudDot) {{
                        hudDot.style.background = '#10b981';
                        hudDot.style.boxShadow = '0 0 8px #10b981';
                    }}
                }}
                timeEl.innerText = f.full_label;
                metEl.innerText = 'Wind ' + f.wind_speed + ' km/h (' + f.wind_direction + '°) · BLH ' + Math.round(f.blh) + ' m · ' + f.source;

                var displayMean = f.mean_pm25;
                if (maskDelhi && gridData.length > 0 && f.cell_pm) {{
                    var dSum = 0.0, dW = 0.0;
                    for (var mi = 0; mi < gridData.length; mi++) {{
                        if (gridData[mi].in_delhi !== false && f.cell_pm[mi] !== undefined) {{
                            var cw = gridData[mi].delhi_overlap_weight !== undefined ? Number(gridData[mi].delhi_overlap_weight) : 1.0;
                            if (cw > 0) {{
                                dSum += f.cell_pm[mi] * cw;
                                dW += cw;
                            }}
                        }}
                    }}
                    if (dW > 0) displayMean = Math.round((dSum / dW) * 10) / 10;
                }}
                var mCat = getAqiCat(displayMean);
                pmPillEl.style.background = mCat.bg;
                pmPillEl.style.color = mCat.text;
                pmPillEl.innerText = (maskDelhi ? 'NCT Delhi Weighted Mean ' : 'Mean ') + displayMean + ' µg/m³ · ' + mCat.name;

                // Update tick active state
                var tickBtns = document.querySelectorAll('.tc-tick-btn');
                tickBtns.forEach(function(b) {{
                    b.classList.toggle('active', parseInt(b.getAttribute('data-idx')) === frameIdx);
                }});

                // Update top-left HUD summary for selected time cursor
                var fTag = (f.is_experimental || f.offset_h > 24) ? 'Experimental NWP' : 'Forecast';
                hudTitle.innerText = f.is_forecast ? ((maskDelhi ? 'NCT Delhi ' : 'Urban Delhi 1×1 km ') + '(' + f.short_label + ' ' + fTag + ')') : (maskDelhi ? 'NCT Delhi 1×1 km Masked' : 'Urban Delhi 1×1 km (2,025 cells)');
                hudPm.innerHTML = `<span class="hud-val-tag" style="background:${{mCat.bg}}; color:${{mCat.text}};">${{displayMean}} µg/m³ (${{mCat.name}})</span>`;
                hudAod.innerText = f.aod + ' (CAMS/AOD)';
                hudSigma.innerText = '± ' + f.uncertainty_sigma + ' µg/m³';
                hudSource.innerText = f.source;

                // Update all 1 km grid cells
                var newHeat = [];
                for (var i = 0; i < gridData.length; i++) {{
                    var cell = gridData[i];
                    var pm = f.cell_pm[i] !== undefined ? f.cell_pm[i] : cell.pm25;
                    var aod = f.cell_aod[i] !== undefined ? f.cell_aod[i] : cell.aod;
                    var sig = f.cell_sigma[i] !== undefined ? f.cell_sigma[i] : (cell.sigma || 14.2);
                    var cat = getAqiCat(pm);

                    cell.cur_pm25 = pm;
                    cell.cur_aod = aod;
                    cell.cur_sigma = sig;
                    cell.cur_cat = cat.name;
                    cell.cur_color = getContinuousAqiColor(pm);
                    cell.cur_bg = cat.bg;
                    cell.cur_text = cat.text;

                    if (layerMode === "smooth" && (!maskDelhi || cell.in_delhi !== false)) {{
                        newHeat.push([cell.center_lat, cell.center_lon, Math.min(1.0, Math.max(0.02, pm / 300.0))]);
                    }}
                    if (gridRects[i]) {{
                        var rObj = gridRects[i];
                        var fCol = cell.cur_color;
                        var fOp = (layerMode === "smooth") ? 0.03 : layerOpacity;
                        if (layerMode === "aod") {{
                            fCol = aod > 0.85 ? "#b91c1c" : aod > 0.60 ? "#f97316" : aod > 0.35 ? "#eab308" : "#22c55e";
                        }} else if (layerMode === "gap_filled") {{
                            if (!cell.is_gap_filled) {{ fOp = 0.06; }} else {{ fCol = "#ef4444"; fOp = 0.85; }}
                        }}
                        rObj.rect.setStyle({{ fillColor: fCol, fillOpacity: fOp }});
                    }}
                }}
                if (heatLayerObj && newHeat.length > 0) {{
                    heatLayerObj.setLatLngs(newHeat);
                }}

                // Update animated wind streamlines & directional arrows to forecast wind
                updateWindOverlayState(f.wind_direction, f.wind_speed);

                // Update Live API Station badges with predicted value (while keeping Live Now in tooltip)
                stationMarkers.forEach(function(sm) {{
                    var st = sm.st;
                    var newStPm = (f.station_pm && f.station_pm[sm.idx] !== undefined) ? f.station_pm[sm.idx] : st.live_pm25;
                    var stCat = getAqiCat(newStPm);
                    st.cur_pm25 = newStPm;
                    st.cur_status = stCat.name;

                    var valSpan = document.getElementById('st-val-' + sm.idx);
                    var badgeDiv = document.getElementById('st-badge-' + sm.idx);
                    if (valSpan) valSpan.innerText = newStPm;
                    if (badgeDiv) badgeDiv.style.background = stCat.color;
                    sm.marker.setTooltipContent(buildStationTooltip(st, f));
                }});
            }};

            window.togglePlayCursor = function() {{
                var btn = document.getElementById('tc-play-btn');
                if (playTimer) {{
                    clearInterval(playTimer);
                    playTimer = null;
                    if (btn) btn.innerText = '▶';
                }} else {{
                    if (btn) btn.innerText = '⏸';
                    playTimer = setInterval(function() {{
                        var nextIdx = (currentFrameIdx + 1) % predictionFrames.length;
                        setPredictionFrame(nextIdx);
                    }}, 1300);
                }}
            }};

            // Build clickable time cursor ticks
            if (hasPredictionFrames) {{
                var ticksDiv = document.getElementById('tc-ticks');
                var tickHtml = '';
                predictionFrames.forEach(function(fr, idx) {{
                    // Show compact set of ticks on smaller overview maps
                    var showTick = {"true" if not is_overview else "false"} || (idx === 0 || fr.offset_h === 3 || fr.offset_h === 6 || fr.offset_h === 12 || fr.offset_h === 24 || fr.offset_h === 48 || fr.offset_h === 72);
                    if (showTick) {{
                        tickHtml += `<button class="tc-tick-btn ${{idx === 0 ? 'active' : ''}}" data-idx="${{idx}}" onclick="setPredictionFrame(${{idx}})">${{fr.short_label}}</button>`;
                    }}
                }});
                if (ticksDiv) ticksDiv.innerHTML = tickHtml;
                setPredictionFrame(0);
            }}

            // 5. Active Fire Hotspots (NASA FIRMS)
            var showFires = {show_fires_js};
            var firesData = {fires_json};
            if (showFires && firesData && firesData.length > 0) {{
                firesData.forEach(function(f) {{
                    var fireHtml = '<div style="position:relative; width:26px; height:26px; display:flex; align-items:center; justify-content:center;"><div class="radar-ripple" style="border-color:#ef4444; background:rgba(239,68,68,0.25);"></div><span style="font-size:18px; filter: drop-shadow(0 0 5px #ef4444); cursor:pointer;">🔥</span></div>';
                    var fireIcon = L.divIcon({{ html: fireHtml, className: 'fire-icon', iconSize: [26, 26], iconAnchor: [13, 13] }});
                    var fMarker = L.marker([f.lat, f.lon], {{ icon: fireIcon, zIndexOffset: 700 }}).addTo(map);
                    fMarker.bindTooltip('<div style="font-family:sans-serif; padding:4px 6px; font-size:11px;"><strong style="color:#b91c1c;">🔥 Active Fire Hotspot</strong><br>Power (FRP): <b>' + f.frp + ' MW</b><br>Brightness: <b>' + f.brightness + ' K</b><br>Acquired: <b>' + f.date + ' ' + (f.time || '') + '</b><br><span style="font-size:10px; color:#64748b;">Source: ' + (f.source || 'NASA FIRMS') + '</span></div>', {{ direction: 'top', offset: [0, -10] }});
                }});
            }}
        </script>
    </body>
    </html>
    """
    total_height = height + (116 if (prediction_frames and len(prediction_frames) > 1) else 16)
    components.html(html_code, height=total_height)

def render_combined_hotspot_map(
    grid_cells: List[Dict[str, Any]],
    hotspots: List[Dict[str, Any]],
    sector_filter: str = "All",
    height: int = 400
):
    """
    Renders Hotspot Map for Combined Insights (Wireframe 4).
    Overlays purple emission hotspot diamonds/squares sized by emissions tonnage
    over the high-resolution 1 km PM2.5 grid surface on a crisp Retina basemap.
    """
    grid_json = _safe_json_dumps(grid_cells)
    
    if sector_filter != "All":
        filtered_hotspots = [h for h in hotspots if h["sector"] == sector_filter]
    else:
        filtered_hotspots = hotspots
        
    hotspots_json = _safe_json_dumps(filtered_hotspots)
    
    html_code = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
        <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
        <style>
            body {{ margin: 0; padding: 0; font-family: -apple-system, sans-serif; }}
            #hotspot-map {{ width: 100%; height: {height}px; border-radius: 12px; z-index: 1; border: 1px solid #cbd5e1; }}
            
            .hotspot-marker {{
                background: linear-gradient(135deg, #8b5cf6, #6d28d9);
                border: 2px solid #ffffff;
                box-shadow: 0 4px 14px rgba(109, 40, 217, 0.6);
                transform: rotate(45deg);
                border-radius: 4px;
                transition: transform 0.2s ease;
            }}
            .hotspot-marker:hover {{
                transform: rotate(45deg) scale(1.2);
            }}
            .hotspot-legend {{
                position: absolute;
                bottom: 16px;
                left: 16px;
                z-index: 1000;
                background: rgba(255, 255, 255, 0.95);
                backdrop-filter: blur(8px);
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 700;
                color: #334155;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }}
        </style>
    </head>
    <body>
        <div id="hotspot-map"></div>
        <div class="hotspot-legend">◆ Climate TRACE Emission Hotspot · Sized by kt CO₂e</div>
        <script>
            var map = L.map('hotspot-map', {{
                center: {DELHI_CENTER},
                zoom: 10,
                zoomControl: true,
                attributionControl: false
            }});
            
            L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
                maxZoom: 20,
                subdomains: 'abcd',
                detectRetina: true,
                attribution: '&copy; CARTO'
            }}).addTo(map);

            var gridData = {grid_json};
            var hotspotsData = {hotspots_json};

            // Draw faded 1km grid background
            gridData.forEach(function(cell) {{
                var bounds = [[cell.lat_min, cell.lon_min], [cell.lat_max, cell.lon_max]];
                L.rectangle(bounds, {{
                    color: "transparent",
                    weight: 0,
                    fillColor: cell.color,
                    fillOpacity: 0.32
                }}).addTo(map);
            }});

            // Draw Emission Hotspots as glowing purple diamonds
            hotspotsData.forEach(function(hs) {{
                var size = hs.marker_size;
                var diamondIcon = L.divIcon({{
                    className: 'hotspot-marker',
                    iconSize: [size, size],
                    iconAnchor: [size/2, size/2]
                }});

                var marker = L.marker([hs.lat, hs.lon], {{ icon: diamondIcon }}).addTo(map);
                marker.bindPopup(`
                    <div style="font-family:sans-serif; padding:4px;">
                        <div style="font-weight:700; font-size:14px; color:#0f172a;">${{hs.name}}</div>
                        <div style="font-size:12px; color:#7c3aed; font-weight:600; margin:2px 0;">Sector: ${{hs.sector}}</div>
                        <div style="font-size:12px; color:#475569;">Annual CO₂e: <strong>${{hs.emissions_kt.toLocaleString()}} kt</strong></div>
                    </div>
                `);
            }});
        </script>
    </body>
    </html>
    """
    components.html(html_code, height=height + 16)
