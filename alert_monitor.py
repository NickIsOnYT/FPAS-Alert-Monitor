import time
import json
import os
import requests
import threading
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from geopy.distance import distance

from ui_templates import trigger_visual_alert, load_settings, SettingsMenuWindow

CONFIG = {}
API_BASE_URL = "https://alerts.kde.org"

# Force the registry tracking file to live in the exact execution folder
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEEN_ALERTS_FILE = os.path.join(SCRIPT_DIR, "seen_alerts.json")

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

def audio_alert_worker(alert_list):
    global active_ui_window
    try:
        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"])
            time.sleep(1.8)
            
        if CONFIG.get("ENABLE_TTS", True):
            import pyttsx3
            engine = pyttsx3.init()
            voices = engine.getProperty('voices')
            if 0 <= CONFIG["TTS_VOICE_INDEX"] < len(voices):
                engine.setProperty('voice', voices[CONFIG["TTS_VOICE_INDEX"]].id)
            engine.setProperty('rate', CONFIG["TTS_RATE"])
            engine.setProperty('volume', CONFIG["TTS_VOLUME"])
            
            full_script_segments = []
            total_alerts = len(alert_list)
            
            for idx, alert in enumerate(alert_list):
                segment = (
                    f"Alert {idx + 1} of {total_alerts}. "
                    f"A {alert['event']} has been issued for {alert['location']}. "
                    f"{alert['description']}. "
                    f"{alert['instruction']}."
                    f"Severity is {alert['severity']}. "
                )
                full_script_segments.append(segment)
                
            master_tts_text = " ... ... ".join(full_script_segments)
            
            print(f"[*] TTS Engine active. Speaking all {total_alerts} alerts sequentially...")
            engine.say(master_tts_text)
            engine.runAndWait()
            print("[+] TTS Engine playback sequence successfully finished.")
        else:
            print("[*] TTS engine skipped (disabled via runtime configuration preferences).")
        
        ui_ready_event.wait(timeout=5)
        if active_ui_window and CONFIG["AUTO_CLOSE_SEC"] > 0:
            print(f"[*] Starting {CONFIG['AUTO_CLOSE_SEC']}s window auto-close countdown...")
            active_ui_window.schedule_auto_close(CONFIG["AUTO_CLOSE_SEC"])
            
    except Exception as e:
        print(f"[-] Audio worker background exception: {e}")

def capture_ui_reference(window_instance):
    global active_ui_window
    active_ui_window = window_instance
    ui_ready_event.set()

def calculate_bounding_box(lat, lon, radius_km):
    MAX_EARTH_RADIUS_KM = 20037.5
    if radius_km >= MAX_EARTH_RADIUS_KM:
        print(f"[!] Target radius ({radius_km} KM) exceeds planetary boundaries. Clamping scope to absolute global limits.")
        return {
            "min_lat": -90.0, "max_lat": 90.0, "min_lon": -180.0, "max_lon": 180.0
        }
        
    center = (lat, lon)
    north = distance(kilometers=radius_km).destination(center, 0).latitude
    south = distance(kilometers=radius_km).destination(center, 180).latitude
    east = distance(kilometers=radius_km).destination(center, 90).longitude
    west = distance(kilometers=radius_km).destination(center, 270).longitude
    
    return {
        "min_lat": max(-90.0, min(north, south)),
        "max_lat": min(90.0, max(north, south)),
        "min_lon": max(-180.0, min(west, east)),
        "max_lon": min(180.0, max(west, east))
    }

def load_seen_alerts():
    """Loads tracker log registry dictionary mapping alert IDs to expiration strings."""
    if os.path.exists(SEEN_ALERTS_FILE):
        try:
            with open(SEEN_ALERTS_FILE, 'r') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
                elif isinstance(data, list):
                    # Migration fallback if upgrading older logs
                    return {aid: "2030-01-01T00:00:00Z" for aid in data}
        except Exception:
            return {}
    return {}

def save_seen_alerts(seen_dict):
    try:
        with open(SEEN_ALERTS_FILE, 'w') as f:
            json.dump(seen_dict, f, indent=4)
    except Exception as e:
        print(f"[-] Error saving tracking file: {e}")

def parse_iso_timestamp(timestamp_str):
    """Converts standard CAP ISO 8601 strings safely into localized comparison dates."""
    if not timestamp_str or "Until Further Notice" in timestamp_str:
        return None
    try:
        # Standard cleaning normalization formatting rules
        ts = timestamp_str.replace("Z", "+00:00")
        return datetime.fromisoformat(ts)
    except Exception:
        return None

def prune_expired_alerts(seen_dict):
    """Iterates over seen registry data to prune expired elements."""
    if not seen_dict:
        return seen_dict
        
    now = datetime.now(timezone.utc)
    expired_keys = []
    
    for alert_id, expire_time_str in seen_dict.items():
        expire_dt = parse_iso_timestamp(expire_time_str)
        if expire_dt and expire_dt < now:
            expired_keys.append(alert_id)
            
    if expired_keys:
        for k in expired_keys:
            del seen_dict[k]
        print(f"[*] Cleaner Maintenance: Pruned {len(expired_keys)} expired threat entries out of local cache database registry.")
        save_seen_alerts(seen_dict)
        
    return seen_dict

def find_xml_text(element, tag_name, default=""):
    found = element.find(f".//{{*}}{tag_name}")
    return found.text if found is not None and found.text else default

def fetch_single_alert_details(alert_id, seen_alerts, counter_lock, status_dict):
    if not isinstance(alert_id, str) or alert_id in seen_alerts:
        return None
        
    detail_endpoint = f"{API_BASE_URL}/alert/{alert_id}"
    try:
        detail_resp = requests.get(detail_endpoint, timeout=7)
        if detail_resp.status_code == 200:
            root = ET.fromstring(detail_resp.content)
            
            alert_data = {
                "identifier": str(alert_id),
                "issuer": find_xml_text(root, "sender", "Unknown Authority"),
                "event": find_xml_text(root, "event", "Unknown Alert"),
                "severity": find_xml_text(root, "severity", "Unknown"),
                "description": find_xml_text(root, "description", "No description provided."),
                "instruction": find_xml_text(root, "instruction", "No specific instructions provided."),
                "start_time": find_xml_text(root, "effective", "Immediate Activation"),
                "end_time": find_xml_text(root, "expires", "Until Further Notice"),
                "location": find_xml_text(root, "areaDesc", "Unknown Location")
            }
            return alert_data
        return None
    except Exception:
        return None

def check_for_alerts(bbox, seen_alerts):
    global active_ui_window
    
    # Pre-emptively sweep out any expired indices prior to initiating requests
    if not CONFIG["TEST_MODE"]:
        seen_alerts = prune_expired_alerts(seen_alerts)

    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating a dual-alert scenario delay of {CONFIG['TEST_START_DELAY_SEC']}s...")
        time.sleep(CONFIG['TEST_START_DELAY_SEC'])
        
        parsed_new_alerts = [
            {
                "identifier": "NWS-ID-ALPHA-2026-991A",
                "issuer": "w-nws.webmaster@noaa.gov",
                "event": "Severe Thunderstorm Warning",
                "severity": "Severe",
                "description": "Radars indicate a severe cell moving northeast capable of producing 70 MPH wind gusts.",
                "instruction": "Move to an interior room on the lowest floor.",
                "start_time": "2026-07-06T01:30:00Z",
                "end_time": "2026-07-06T03:00:00Z",
                "location": "New York County (Manhattan)"
            },
            {
                "identifier": "NWS-ID-BETA-2026-884B",
                "issuer": "w-nws.webmaster@noaa.gov",
                "event": "Flash Flood Warning",
                "severity": "Extreme",
                "description": "Torrential rainfall is causing immediate hazardous drainage overflows.",
                "instruction": "Do not attempt to travel across flooded roadways.",
                "start_time": "2026-07-06T01:32:00Z",
                "end_time": "2026-07-06T05:30:00Z",
                "location": "Queens and Kings Counties"
            }
        ]
    else:
        params = {
            "min_lat": bbox["min_lat"], "max_lat": bbox["max_lat"],
            "min_lon": bbox["min_lon"], "max_lon": bbox["max_lon"]
        }
        print(f"[*] Querying area: Lat [{params['min_lat']:.4f} to {params['max_lat']:.4f}], Lon [{params['min_lon']:.4f} to {params['max_lon']:.4f}]")
        
        endpoint = f"{API_BASE_URL}/alert/area"
        try:
            response = requests.get(endpoint, params=params, timeout=12)
            if response.status_code != 200:
                print(f"[-] Area API error status received: {response.status_code}")
                return
            alert_ids = response.json()
        except Exception as e:
            print(f"[-] Connection Error: {e}")
            return

        if not isinstance(alert_ids, list):
            print(f"[*] Unexpected API return context (non-list raw payload): {alert_ids}")
            return

        unseen_ids = [aid for aid in alert_ids if isinstance(aid, str) and aid not in seen_alerts]
        total_unseen = len(unseen_ids)

        print(f"[*] Diagnostic: API returned {len(alert_ids)} total IDs. ({total_unseen} new alerts require downloading).")
        if total_unseen == 0:
            print("[+] No new unseen alerts tracked inside target perimeter.")
            return

        parsed_new_alerts = []
        counter_lock = threading.Lock()
        status_dict = {"downloaded": 0, "total": total_unseen}

        print(f"[*] 0/{total_unseen} alerts successfully downloaded...", end="\r", flush=True)

        max_workers = min(16, total_unseen)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_id = {
                executor.submit(fetch_single_alert_details, aid, seen_alerts, counter_lock, status_dict): aid 
                for aid in unseen_ids
            }
            
            for future in as_completed(future_to_id):
                result = future.result()
                if result:
                    # Capture identifier alongside concrete expiration matrix 
                    seen_alerts[result["identifier"]] = result["end_time"]
                    parsed_new_alerts.append(result)
                    
                    with counter_lock:
                        status_dict["downloaded"] += 1
                        print(f"[*] {status_dict['downloaded']}/{status_dict['total']} alerts successfully downloaded...", end="\r", flush=True)
        print("") 

    if parsed_new_alerts:
        print(f"\n[!] Successfully processed {len(parsed_new_alerts)} NEW ACTIVE ALERTS!")
        
        for idx, item in enumerate(parsed_new_alerts):
            print(f"--- Console Summary Alert #{idx+1} ---")
            print(f"  ID:       {item['identifier']}")
            print(f"  ISSUER:   {item['issuer']}")
            print(f"  EVENT:    {item['event']}")
            print(f"  SEVERITY: {item['severity']}")
            print(f"--------------------------------------")
            
        ui_ready_event.clear()
        active_ui_window = None
        
        audio_thread = threading.Thread(target=audio_alert_worker, args=(parsed_new_alerts,), daemon=True)
        audio_thread.start()
        
        trigger_visual_alert(
            template=CONFIG["UI_TEMPLATE"],
            alerts_list=parsed_new_alerts,
            flip_interval=CONFIG["FLIP_INTERVAL_SEC"],
            audio_worker_callback=capture_ui_reference
        )
        if not CONFIG["TEST_MODE"]:
            save_seen_alerts(seen_alerts)

def main():
    global CONFIG
    print("=== FOSS Public Alert Server Monitor ===")
    menu = SettingsMenuWindow()
    menu.mainloop()
    
    if not menu.confirmed_start:
        return
        
    CONFIG = load_settings()
    check_audio_file()
    
    seen_alerts = {} if CONFIG["TEST_MODE"] else load_seen_alerts()
    bbox = calculate_bounding_box(CONFIG["HOME_LAT"], CONFIG["HOME_LON"], CONFIG["MONITOR_RADIUS_KM"])
    
    try:
        while True:
            check_for_alerts(bbox, seen_alerts)
            if CONFIG["TEST_MODE"]:
                break
            time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
    except KeyboardInterrupt:
        print("\n[*] Monitoring stopped by user.")

if __name__ == "__main__":
    main()