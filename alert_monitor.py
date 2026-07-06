import time
import json
import os
import requests
import pyttsx3
from geopy.distance import distance

# ==============================================================================
# CONFIGURATION SETTINGS
# ==============================================================================
CONFIG = {
    # --------------------------------------------------------------------------
    # TESTING TOGGLES
    # --------------------------------------------------------------------------
    "TEST_MODE": True,          # Set to True to inject a fake alert; False for the live server
    "TEST_START_DELAY_SEC": 3,  # How many seconds to wait before processing the test alert
    
    # --------------------------------------------------------------------------
    # LIVE MONITORING SETTINGS
    # --------------------------------------------------------------------------
    # Center Location (Latitude, Longitude)
    "HOME_LAT": 46.44, 
    "HOME_LON": -66.37,
    
    # Radius around your location to monitor (in kilometers)
    "MONITOR_RADIUS_KM": 50.0,
    
    # Check Interval (in seconds) - 60 seconds = 1 minute
    "CHECK_INTERVAL_SEC": 60,
    
    # Audio & Sound Settings
    "PLAY_ALERT_TONE": True,
    "ALERT_TONE_PATH": "alert_tone.wav",  # Path to a local .wav file
    
    # TTS Settings
    "TTS_VOICE_INDEX": 0,    # Index of the system voice (0 for default, 1 for alternate)
    "TTS_RATE": 150,         # Speed of speech (words per minute)
    "TTS_VOLUME": 1.0,       # Volume level (0.0 to 1.0)
}

API_BASE_URL = "https://alerts.kde.org"
SEEN_ALERTS_FILE = "seen_alerts.json"

# ==============================================================================
# AUDIO & TTS INITIALIZATION
# ==============================================================================
def init_tts():
    engine = pyttsx3.init()
    voices = engine.getProperty('voices')
    if 0 <= CONFIG["TTS_VOICE_INDEX"] < len(voices):
        engine.setProperty('voice', voices[CONFIG["TTS_VOICE_INDEX"]].id)
    engine.setProperty('rate', CONFIG["TTS_RATE"])
    engine.setProperty('volume', CONFIG["TTS_VOLUME"])
    return engine

def play_sound(file_path):
    """Cross-platform utility to play a WAV file asynchronously."""
    if not os.path.exists(file_path):
        print(f"[-] Warning: Audio file '{file_path}' not found.")
        return
        
    if os.name == 'nt':  # Windows
        import winsound
        winsound.PlaySound(file_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    else:  # Linux / macOS fallback
        import subprocess
        for player in ['aplay', 'paplay', 'afplay', 'play']:
            try:
                subprocess.Popen([player, file_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
            except FileNotFoundError:
                continue

# ==============================================================================
# GEOGRAPHIC HELPERS
# ==============================================================================
def calculate_bounding_box(lat, lon, radius_km):
    """Calculates a bounding box centered on a coordinate given a radius."""
    center = (lat, lon)
    north = distance(kilometers=radius_km).destination(center, 0).latitude
    south = distance(kilometers=radius_km).destination(center, 180).latitude
    east = distance(kilometers=radius_km).destination(center, 90).longitude
    west = distance(kilometers=radius_km).destination(center, 270).longitude
    
    return {
        "min_lat": min(north, south),
        "max_lat": max(north, south),
        "min_lon": min(east, west),
        "max_lon": max(east, west)
    }

# ==============================================================================
# DATA PERSISTENCE
# ==============================================================================
def load_seen_alerts():
    if os.path.exists(SEEN_ALERTS_FILE):
        try:
            with open(SEEN_ALERTS_FILE, 'r') as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()

def save_seen_alerts(seen_set):
    with open(SEEN_ALERTS_FILE, 'w') as f:
        json.dump(list(seen_set), f)

# ==============================================================================
# CORE MONITORING ENGINE
# ==============================================================================
def check_for_alerts(bbox, seen_alerts, tts_engine):
    # Determine data source based on toggle
    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating a brief delay of {CONFIG['TEST_START_DELAY_SEC']}s...")
        time.sleep(CONFIG["TEST_START_DELAY_SEC"])
        
        # Exact schema simulation derived from api.txt layouts
        alerts = [{
            "identifier": "internal-integration-test-id",
            "sender": "internal-test@local",
            "sent": "2026-07-06T00:00:00Z",
            "status": "Test", [cite: 56]
            "msgType": "Alert", [cite: 56]
            "scope": "Public", [cite: 56]
            "info": {
                "language": "en", [cite: 57]
                "category": "Safety",
                "event": "System Integration Test", [cite: 58]
                "urgency": "Immediate", [cite: 58]
                "severity": "Severe", [cite: 59]
                "certainty": "Observed", [cite: 59]
                "headline": "Local script integration test is functioning properly.", [cite: 60]
                "description": "This is a simulated weather alert checking your audio setup, parsing structures, and voice pacing.", [cite: 61]
                "instruction": "Please confirm that you can hear this text clearly and adjust your system parameters as necessary." [cite: 61]
            }
        }]
    else:
        print(f"[*] Querying area: Lat [{bbox['min_lat']:.4f} to {bbox['max_lat']:.4f}], Lon [{bbox['min_lon']:.4f} to {bbox['max_lon']:.4f}]") [cite: 34]
        endpoint = f"{API_BASE_URL}/alert/area" [cite: 34]
        params = {
            "min_lat": bbox["min_lat"], [cite: 34]
            "max_lat": bbox["max_lat"], [cite: 36]
            "min_lon": bbox["min_lon"], [cite: 37]
            "max_lon": bbox["max_lon"] [cite: 38]
        }
        try:
            response = requests.get(endpoint, params=params, timeout=10)
            if response.status_code != 200:
                print(f"[-] API Error: Received status code {response.status_code}")
                return
            alerts = response.json() [cite: 40]
        except requests.exceptions.RequestException as e:
            print(f"[-] Network connection error: {e}")
            return
        except Exception as e:
            print(f"[-] Unexpected network processing error: {e}")
            return

    new_alerts_found = False

    for alert in alerts:
        info = alert.get("info", {}) [cite: 56, 57]
        alert_id = alert.get("identifier") [cite: 55]
        
        if not alert_id or alert_id in seen_alerts:
            continue
            
        new_alerts_found = True
        seen_alerts.add(alert_id)
        
        event_name = info.get("event", "Unknown Alert") [cite: 58]
        description = info.get("description", "No description provided.") [cite: 61]
        instructions = info.get("instruction", "No specific instructions provided.") [cite: 61]
        
        print(f"\n[!] ALERT DETECTED: {event_name}")
        print(f"Description: {description}")
        
        # 1. Play Tone if toggled
        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"])
            time.sleep(1.5)  
            
        # 2. Speak via TTS Engine
        tts_text = f"New alert: {event_name}. {description}. {instructions}."
        tts_engine.say(tts_text)
        tts_engine.runAndWait()

    # Only persist seen flags to disk when tracking real network notifications
    if new_alerts_found and not CONFIG["TEST_MODE"]:
        save_seen_alerts(seen_alerts)
    elif not new_alerts_found:
        print("[+] No new alerts tracked inside target perimeter.")

def main():
    print("=== FOSS Public Alert Server Monitor ===")
    tts_engine = init_tts()
    
    # Load past tracking logs only for actual deployment
    seen_alerts = set() if CONFIG["TEST_MODE"] else load_seen_alerts()
    
    bbox = calculate_bounding_box(
        CONFIG["HOME_LAT"], 
        CONFIG["HOME_LON"], 
        CONFIG["MONITOR_RADIUS_KM"]
    )
    
    print(f"[*] Engine Initialized. Mode: {'[TESTING]' if CONFIG['TEST_MODE'] else '[PRODUCTION LURKING]'}")
    
    try:
        while True:
            check_for_alerts(bbox, seen_alerts, tts_engine)
            
            # If running a one-off test, break out right after instead of flooding loops
            if CONFIG["TEST_MODE"]:
                print("[*] Test iteration completed. Flip 'TEST_MODE' to False to run live tracking.")
                break
                
            time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
    except KeyboardInterrupt:
        print("\n[*] Monitoring stopped by user.")

if __name__ == "__main__":
    main()