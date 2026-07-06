import time
import json
import os
import requests
import threading
from geopy.distance import distance

from ui_templates import trigger_visual_alert, load_settings, SettingsMenuWindow

CONFIG = {}
API_BASE_URL = "https://alerts.kde.org"
SEEN_ALERTS_FILE = "seen_alerts.json"

# Synchronization events to cleanly pass the window reference between threads
ui_ready_event = threading.Event()
active_ui_window = None

def check_audio_file():
    if CONFIG["PLAY_ALERT_TONE"]:
        if not os.path.exists(CONFIG["ALERT_TONE_PATH"]):
            print(f"[-] Warning: Audio file '{CONFIG['ALERT_TONE_PATH']}' not found.")
            print("[*] Disabling alert tone playback for this session.")
            CONFIG["PLAY_ALERT_TONE"] = False
        else:
            print(f"[+] Audio file verification successful: '{CONFIG['ALERT_TONE_PATH']}' loaded.")

def play_sound(file_path):
    if os.name == 'nt':
        import winsound
        winsound.PlaySound(file_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    else:
        import subprocess
        for player in ['aplay', 'paplay', 'afplay', 'play']:
            try:
                subprocess.Popen([player, file_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
            except FileNotFoundError:
                continue

def audio_alert_worker(event_name, location_name, description, instructions):
    """Background worker that runs TTS and sequentially instructs the UI window to begin auto-close sequences."""
    global active_ui_window
    try:
        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"])
            time.sleep(1.5)
            
        import pyttsx3
        engine = pyttsx3.init()
        voices = engine.getProperty('voices')
        if 0 <= CONFIG["TTS_VOICE_INDEX"] < len(voices):
            engine.setProperty('voice', voices[CONFIG["TTS_VOICE_INDEX"]].id)
        engine.setProperty('rate', CONFIG["TTS_RATE"])
        engine.setProperty('volume', CONFIG["TTS_VOLUME"])
        
        tts_text = f"New alert: {event_name} for {location_name}. {description}. {instructions}."
        engine.say(tts_text)
        engine.runAndWait()
        
        # Audio is completely done talking. Wait for UI window object instantiation if needed
        ui_ready_event.wait(timeout=5)
        
        if active_ui_window and CONFIG["AUTO_CLOSE_SEC"] > 0:
            print(f"[*] TTS finished. Starting {CONFIG['AUTO_CLOSE_SEC']}s window auto-close countdown...")
            active_ui_window.schedule_auto_close(CONFIG["AUTO_CLOSE_SEC"])
            
    except Exception as e:
        print(f"[-] Audio worker background exception: {e}")

def capture_ui_reference(window_instance):
    """Callback triggered within the main thread immediately before launching mainloop to lock thread contexts."""
    global active_ui_window
    active_ui_window = window_instance
    ui_ready_event.set()

def calculate_bounding_box(lat, lon, radius_km):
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

def check_for_alerts(bbox, seen_alerts):
    global active_ui_window
    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating a brief delay of {CONFIG['TEST_START_DELAY_SEC']}s...")
        time.sleep(CONFIG["TEST_START_DELAY_SEC"])
        
        alerts = [{
            "identifier": "internal-integration-test-id",
            "sender": "internal-test@local",
            "sent": "2026-07-06T00:00:00Z",
            "status": "Test",
            "msgType": "Alert",
            "scope": "Public",
            "info": {
                "language": "en",
                "category": "Safety",
                "event": "System Integration Test",
                "urgency": "Immediate",
                "severity": "Severe",
                "certainty": "Observed",
                "effective": "2026-07-06T01:00:00Z",
                "expires": "2026-07-06T05:00:00Z",
                "headline": "Local script integration test is functioning properly.",
                "description": "This is a simulated weather alert checking your audio setup, parsing structures, and voice pacing.",
                "instruction": "Please confirm that you can hear this text clearly and adjust your system parameters as necessary.",
                "area": {
                    "areaDesc": "Testing Zone Alpha"
                }
            }
        }]
    else:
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
            alerts = response.json()
        except requests.exceptions.RequestException as e:
            print(f"[-] Network connection error: {e}")
            return
        except Exception as e:
            print(f"[-] Unexpected network processing error: {e}")
            return

    new_alerts_found = False

    for alert in alerts:
        info = alert.get("info", {})
        alert_id = alert.get("identifier")
        
        if not alert_id or alert_id in seen_alerts:
            continue
            
        new_alerts_found = True
        seen_alerts.add(alert_id)
        
        event_name = info.get("event", "Unknown Alert")
        description = info.get("description", "No description provided.")
        instructions = info.get("instruction", "No specific instructions provided.")
        start_time = info.get("effective", "Immediate Activation")
        end_time = info.get("expires", "Until Further Notice")
        
        area_info = info.get("area", {})
        location_name = area_info.get("areaDesc", "Unknown Location")
        
        print(f"\n[!] ALERT DETECTED: {event_name}")
        print(f"Location: {location_name}")
        print(f"Effective: {start_time}")
        print(f"Expires: {end_time}")
        print(f"Description: {description}")
        print(f"Instructions: {instructions}")
        
        # Reset thread states prior to launch loop
        ui_ready_event.clear()
        active_ui_window = None
        
        audio_thread = threading.Thread(
            target=audio_alert_worker,
            args=(event_name, location_name, description, instructions),
            daemon=True
        )
        audio_thread.start()
        
        trigger_visual_alert(
            template=CONFIG["UI_TEMPLATE"],
            event=event_name,
            location=location_name,
            description=description,
            instruction=instructions,
            start_time=start_time,
            end_time=end_time,
            audio_worker_callback=capture_ui_reference
        )

    if new_alerts_found and not CONFIG["TEST_MODE"]:
        save_seen_alerts(seen_alerts)
    elif not new_alerts_found:
        print("[+] No new alerts tracked inside target perimeter.")

def main():
    global CONFIG
    print("=== FOSS Public Alert Server Monitor ===")
    
    menu = SettingsMenuWindow()
    menu.mainloop()
    
    if not menu.confirmed_start:
        print("[-] Initialization canceled by user. Exiting engine.")
        return
        
    CONFIG = load_settings()
    check_audio_file()
    
    seen_alerts = set() if CONFIG["TEST_MODE"] else load_seen_alerts()
    
    bbox = calculate_bounding_box(
        CONFIG["HOME_LAT"], 
        CONFIG["HOME_LON"], 
        CONFIG["MONITOR_RADIUS_KM"]
    )
    
    print(f"[*] Engine Initialized. Mode: {'[TESTING]' if CONFIG['TEST_MODE'] else '[PRODUCTION LURKING]'}")
    
    try:
        while True:
            check_for_alerts(bbox, seen_alerts)
            
            if CONFIG["TEST_MODE"]:
                print("[*] Test iteration completed. Change variables in UI menu to run live tracking.")
                break
                
            time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
    except KeyboardInterrupt:
        print("\n[*] Monitoring stopped by user.")

if __name__ == "__main__":
    main()