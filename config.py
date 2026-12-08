"""
Configuration, constants, and color definitions for EcoPulse.
Aligned with Delhi-NCR geospatial coordinates and CPCB standards.
"""

# Geospatial Center & Bounding Box for Delhi-NCR
DELHI_CENTER = [28.6139, 77.2090]
DELHI_ZOOM = 10

# Bounding coordinates for 45x45 grid (each cell = 1.00 km x 1.00 km -> 45 km x 45 km = 2,025 km²)
# At 28.63°N: 1 km lat ≈ 0.009023°, 1 km lon ≈ 0.010235°
GRID_ROWS = 45
GRID_COLS = 45
GRID_CELL_KM = 1.0
NCR_BOUNDS = {
    "lat_min": 28.4270,
    "lat_max": 28.8330,
    "lon_min": 76.9350,
    "lon_max": 77.3956,
}

# Regional sub-domain presets matching Sidebar "Area" filter
AREA_PRESETS = {
    "All Delhi-NCR": {"center": [28.6139, 77.2090], "zoom": 10, "lat_min": 28.35, "lat_max": 28.90, "lon_min": 76.85, "lon_max": 77.55},
    "Central Delhi": {"center": [28.6304, 77.2177], "zoom": 12, "lat_min": 28.59, "lat_max": 28.67, "lon_min": 77.17, "lon_max": 77.26},
    "East Delhi":    {"center": [28.6508, 77.3152], "zoom": 12, "lat_min": 28.59, "lat_max": 28.72, "lon_min": 77.26, "lon_max": 77.38},
    "North Delhi":   {"center": [28.7330, 77.1720], "zoom": 12, "lat_min": 28.68, "lat_max": 28.86, "lon_min": 77.08, "lon_max": 77.26},
    "South Delhi":   {"center": [28.5450, 77.2050], "zoom": 12, "lat_min": 28.46, "lat_max": 28.60, "lon_min": 77.11, "lon_max": 77.31},
    "Noida":         {"center": [28.5898, 77.3400], "zoom": 12, "lat_min": 28.47, "lat_max": 28.66, "lon_min": 77.29, "lon_max": 77.49},
    "Gurugram":      {"center": [28.4501, 77.0667], "zoom": 12, "lat_min": 28.35, "lat_max": 28.52, "lon_min": 76.92, "lon_max": 77.16},
}

# CPCB PM2.5 standard categories and color hex codes (continuous upper bounds, zero float gaps)
AQI_CATEGORIES = [
    {"name": "Good", "min": 0.0, "max": 30.0, "color": "#22c55e", "bg": "#dcfce7", "text": "#15803d"},
    {"name": "Satisfactory", "min": 30.0, "max": 60.0, "color": "#84cc16", "bg": "#ecfccb", "text": "#3f6212"},
    {"name": "Moderate", "min": 60.0, "max": 90.0, "color": "#eab308", "bg": "#fef9c3", "text": "#854d0e"},
    {"name": "Poor", "min": 90.0, "max": 120.0, "color": "#f97316", "bg": "#ffedd5", "text": "#9a3412"},
    {"name": "Very Poor", "min": 120.0, "max": 250.0, "color": "#ef4444", "bg": "#fee2e2", "text": "#991b1b"},
    {"name": "Severe", "min": 250.0, "max": 9999.0, "color": "#7f1d1d", "bg": "#fef2f2", "text": "#450a0a"},
]

_COLOR_STOPS = [
    (0.0, (22, 163, 74)),      # #16a34a Rich Good green
    (30.0, (34, 197, 94)),     # #22c55e Good / Sat boundary
    (60.0, (132, 204, 22)),    # #84cc16 Satisfactory lime
    (90.0, (234, 179, 8)),     # #eab308 Moderate yellow
    (120.0, (249, 115, 22)),   # #f97316 Poor orange
    (155.0, (239, 68, 68)),    # #ef4444 Very Poor bright red
    (250.0, (185, 28, 28)),    # #b91c1c Upper Very Poor crimson
    (350.0, (127, 29, 29)),    # #7f1d1d Severe dark maroon
]

def get_pm25_color_hex(val: float) -> str:
    """Continuous piecewise-linear CPCB-anchored color hex preserving exact band hues."""
    v = max(0.0, float(val))
    for i in range(len(_COLOR_STOPS) - 1):
        v0, c0 = _COLOR_STOPS[i]
        v1, c1 = _COLOR_STOPS[i + 1]
        if v <= v1:
            t = (v - v0) / max(v1 - v0, 1e-6)
            r = int(round(c0[0] + t * (c1[0] - c0[0])))
            g = int(round(c0[1] + t * (c1[1] - c0[1])))
            b = int(round(c0[2] + t * (c1[2] - c0[2])))
            return f"#{r:02x}{g:02x}{b:02x}"
    return "#7f1d1d"

def get_pm25_category(val: float):
    v = max(0.0, float(val))
    for cat in AQI_CATEGORIES:
        if v <= cat["max"]:
            return cat
    return AQI_CATEGORIES[-1]

# App Theme Colors matching Wireframe Design
COLORS = {
    "sidebar_bg": "#0f172a",          # Deep navy
    "sidebar_hover": "#1e293b",
    "teal_primary": "#0f766e",        # Wireframe active teal
    "teal_light": "#ccfbf1",
    "teal_hover": "#115e59",
    "accent_orange": "#f97316",
    "accent_red": "#ef4444",
    "accent_amber": "#f59e0b",
    "card_bg": "#ffffff",
    "card_border": "#e2e8f0",
    "text_dark": "#0f172a",
    "text_muted": "#64748b",
    "bg_main": "#f8fafc",
    "alert_bg": "#fffbeb",
    "alert_border": "#f59e0b",
    "alert_text": "#92400e",
}

# Key dates
DEFAULT_DATE = "12 Jan 2025"
AVAILABLE_DATES = [
    "01 Jan 2025", "02 Jan 2025", "03 Jan 2025", "04 Jan 2025",
    "05 Jan 2025", "06 Jan 2025", "07 Jan 2025", "08 Jan 2025",
    "09 Jan 2025", "10 Jan 2025", "11 Jan 2025", "12 Jan 2025"
]
