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
    # Center Location (Latitude, Longitude)
    "HOME_LAT": 46.44, 
    "HOME_LON": -66.37,
    
    # Radius around your location to monitor (in kilometers)
    "MONITOR_RADIUS_KM": 50.0,
    
    # Check Interval (in seconds) - 60 seconds = 1 minute
    "CHECK_INTERVAL_SEC": 60,
    
    # Audio Settings
    "PLAY_ALERT_TONE": True,
    "ALERT_TONE_PATH": "alert_tone.wav",  # Path to a local .wav file
    
    # TTS Settings
    "TTS_VOICE_INDEX": 0,    # Index of the system voice (0 for default, 1 for alternate, etc.)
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
    
    # Apply configured voice index if within bounds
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
    else:  # Linux / macOS (Fallback to common CLI players)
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
    # Move North, South, East, West to determine max boundaries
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
    print(f"[*] Querying area: Lat [{bbox['min_lat']:.4f} to {bbox['max_lat']:.4f}], Lon [{bbox['min_lon']:.4f} to {bbox['max_lon']:.4f}]")
    
    endpoint = f"{API_BASE_URL}/alert/area"
    params = {
        "min_lat": bbox["min_lat"],
        "max_lat": bbox["max_lat"],
        "min_lon": bbox["min_lon"],
        "max_lon": bbox["max_lon"]
    }
    
    try:
        response = requests.get(endpoint, params=params, timeout=10)
        if response.status_code != 200:
            print(f"[-] API Error: Received status code {response.status_code}")
            return

        alerts = response.json()  # Array of alert_response items [cite: 40, 70]
        new_alerts_found = False

        for alert in alerts:
            # Handle standard CAP syntax mapped into the JSON structure [cite: 55, 57]
            info = alert.get("info", {})
            alert_id = alert.get("identifier")
            
            # Skip if we already processed this alert ID
            if not alert_id or alert_id in seen_alerts:
                continue
                
            new_alerts_found = True
            seen_alerts.add(alert_id)
            
            # Extract CAP fields [cite: 57, 60, 61]
            event_name = info.get("event", "Unknown Alert")
            description = info.get("description", "No description provided.")
            instructions = info.get("instruction", "No specific instructions provided.")
            
            print(f"\n[!] NEW ALERT DETECTED: {event_name}")
            print(f"Description: {description}")
            
            # 1. Play Tone if toggled
            if CONFIG["PLAY_ALERT_TONE"]:
                play_sound(CONFIG["ALERT_TONE_PATH"])
                time.sleep(1.5)  # Let the sound breathe before speech
                
            # 2. Speak via TTS Engine
            tts_text = f"New alert: {event_name}. {description}. {instructions}."
            tts_engine.say(tts_text)
            tts_engine.runAndWait()

        if new_alerts_found:
            save_seen_alerts(seen_alerts)
        else:
            print("[+] No new alerts in your area.")

    except requests.exceptions.RequestException as e:
        print(f"[-] Network connection error: {e}")
    except Exception as e:
        print(f"[-] Unexpected processing error: {e}")

def main():
    print("=== FOSS Public Alert Server Monitor ===")
    tts_engine = init_tts()
    seen_alerts = load_seen_alerts()
    
    # Calculate target bounding box once
    bbox = calculate_bounding_box(
        CONFIG["HOME_LAT"], 
        CONFIG["HOME_LON"], 
        CONFIG["MONITOR_RADIUS_KM"]
    )
    
    print(f"[*] Tracking started. Checking every {CONFIG['CHECK_INTERVAL_SEC']} seconds.")
    
    try:
        while True:
            check_for_alerts(bbox, seen_alerts, tts_engine)
            time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
    except KeyboardInterrupt:
        print("\n[*] Monitoring stopped by user.")

if __name__ == "__main__":
    main()