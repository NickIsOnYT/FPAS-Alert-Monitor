# Plan: Add OpenStreetMap GUI with Alert Polygons

## Overview
Add a new map-based GUI option using pywebview + Folium that displays alerts on an OpenStreetMap with polygon overlays, a searchable/filterable sidebar, and severity-based color coding. The existing Tkinter alert display is preserved as an alternative via a new `UI_MODE` setting.

## Files to Modify

### 1. `alert_monitor.py` — Parse polygon + extra CAP fields

**In `fetch_single_alert_details()` (line 263-274):** Add parsing for:
- `area/polygon` → `"polygon"` field: list of `[lat, lon]` pairs parsed from the CAP XML string format (`"lat,lon lat,lon ..."`)
- `urgency` → `"urgency"` field
- `certainty` → `"certainty"` field
- `category` → `"category"` field
- `headline` → `"headline"` field
- `web` → `"web"` field
- `senderName` → `"sender_name"` field

The polygon string from the API is space-separated `lat,lon` pairs (e.g. `"45,-179.99 45,179.99 89.99,179.99"`). Parse by splitting on spaces, then splitting each token on `,` and converting to floats.

**In `fetch_single_alert_details()`:** The area element is nested under `<info><area>`, so use `find_xml_text(root, "area/...")` or directly search `root.find(".//{*}area/{*}polygon")`.

**In `check_for_alerts()` (line 332):** Add branching on `CONFIG["UI_MODE"]`:
- `"classic"` → existing `trigger_visual_alert()` (current behavior)
- `"map"` → new `trigger_map_visual_alert()` from `ui_templates.py`

**In test mode mock alerts (line 286-289):** Add `"polygon"` keys with rectangular coordinate lists to the existing MOCK-1, MOCK-2, MOCK-3 dicts (no new alerts created). Also add `"urgency"`, `"certainty"`, `"category"`, `"headline"`, `"web"`, `"sender_name"` to the mocks.

### 2. `ui_templates.py` — New map GUI class

**Add `DEFAULT_SETTINGS` entry:** `"UI_MODE": "classic"`

**New function `trigger_map_visual_alert(alerts_list, home_lat, home_lon, audio_worker_callback=None)`:**
- Generates a Folium map centered on `home_lat, home_lon`
- Adds OpenStreetMap tiles
- Adds alert polygons colored by severity with popups
- Adds a home location marker
- Generates the full HTML page (Folium map + sidebar HTML/CSS/JS)
- Launches pywebview window with the HTML

**Severity color mapping:**
- Extreme → Red (#dc3545)
- Severe → Orange (#fd7e14) 
- Moderate → Yellow (#ffc107)
- Minor → Blue (#0d6efd)
- Unknown → Gray (#6c757d)

**Sidebar features:**
- Search bar — filters by event name (case-insensitive)
- Filter dropdown — options: Name, Severity, Location, Issuer, All
- Alert list sorted by start_time (earliest first)
- Each list item shows: event name, severity badge (colored), location, start/end times
- Clicking an alert highlights it on the sidebar and flies to its polygon on the map
- Total alert count displayed

**`SettingsMenuWindow._build_ui()`:** Add a "UI Mode" combobox with options `["Classic Alert Display", "Map GUI (OpenStreetMap)"]` in the Interface section. Maps to `UI_MODE` setting (`"classic"` / `"map"`).

**`SettingsMenuWindow._on_confirm()`:** Read the UI_MODE from the combobox.

### 3. `requirements.txt` — Add dependencies

Add:
```
pywebview>=5.0
folium>=0.17.0
```

### 4. `settings.json` — Add UI_MODE

Add `"UI_MODE": "classic"` to the settings file.

## Implementation Details

### Polygon Parsing
```python
def parse_polygon_string(polygon_str):
    """Parse CAP polygon string 'lat,lon lat,lon ...' into [[lat, lon], ...]"""
    if not polygon_str:
        return []
    coords = []
    for pair in polygon_str.strip().split():
        parts = pair.split(",")
        if len(parts) == 2:
            coords.append([float(parts[0]), float(parts[1])])
    return coords
```

### Map HTML Structure
The HTML is a self-contained string with:
- Leaflet.js loaded from CDN (Folium handles this)
- Sidebar div (350px wide, dark themed)
- Map div (flex-grow, fills remaining space)
- Embedded JSON data for alerts
- JavaScript for search, filter, list rendering, and map interaction
- pywebview bridge for Python↔JS communication

### pywebview Integration
- `webview.create_window("FPAS Alert Monitor", html=html_content, width=1400, height=800)`
- `webview.start()` blocks until window is closed
- No JS API needed initially — all data embedded in HTML

## Verification
1. Set `TEST_MODE: true` and `UI_MODE: "map"` in settings.json
2. Run `python alert_monitor.py`
3. Verify map window opens with 3 mock alerts, polygons visible, sidebar works
4. Test search filtering by name
5. Test filter dropdown switching
6. Test clicking alerts in sidebar → map flies to polygon
7. Verify classic UI still works with `UI_MODE: "classic"`
