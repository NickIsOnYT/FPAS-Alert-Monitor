import time
import json
import os
import re
import requests
import threading
import asyncio
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from geopy.distance import distance

# Required for handling background thread COM marshaling on Windows
if os.name == 'nt':
    import pythoncom

from ui_templates import trigger_visual_alert, load_settings, SettingsMenuWindow

CONFIG = {}
API_BASE_URL = "https://alerts.kde.org"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEEN_ALERTS_FILE = os.path.join(SCRIPT_DIR, "seen_alerts.json")

ui_ready_event = threading.Event()
active_ui_window = None

def bridge_onecore_voices_runtime():
    pass

def check_audio_file():
    if CONFIG["PLAY_ALERT_TONE"]:
        if not os.path.exists(CONFIG["ALERT_TONE_PATH"]):
            print(f"[-] Warning: Audio file '{CONFIG['ALERT_TONE_PATH']}' not found. Disabling alert tone chimes.")
            CONFIG["PLAY_ALERT_TONE"] = False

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

def clean_for_english_fallback(text):
    cleaned = re.sub(r'[^\x00-\x7F]+', ' ', text)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned if cleaned else "Localized international text log received."


# ==================== WINRT TTS ENGINE PIPELINE ====================
async def run_winrt_tts_async(alert_list):
    import winrt.windows.media.speechsynthesis as tts
    from winrt.windows.media.playback import MediaPlayer
    
    synth = tts.SpeechSynthesizer()
    player = MediaPlayer()
    all_voices = tts.SpeechSynthesizer.all_voices
    total_alerts = len(alert_list)
    
    print(f"[*] WinRT Media Engine Active. Processing locales for {total_alerts} alerts...")
    
    for idx, alert in enumerate(alert_list):
        target_lang = alert.get("language", "en").split("-")[0].lower()
        matched_voice = None
        
        for v in all_voices:
            if target_lang in v.language.lower() or target_lang in v.display_name.lower():
                matched_voice = v
                break
                
        event_str = alert['event']
        loc_str = alert['location']
        desc_str = alert['description']
        inst_str = alert['instruction']
        
        if matched_voice:
            synth.voice = matched_voice
            print(f"    [+] WinRT Dynamic Match! Assigned: {matched_voice.display_name} [{matched_voice.language}].")
        else:
            fb_idx = CONFIG.get("TTS_VOICE_INDEX", 0)
            if fb_idx < len(all_voices):
                synth.voice = all_voices[fb_idx]
            print(f"    [-] Locale {target_lang.upper()} missing. Applied base dropdown choice: {synth.voice.display_name}.")
            
        script = (
            f"Alert {idx + 1} of {total_alerts}. "
            f"Notification: {event_str} for {loc_str}. "
            f"{desc_str}. {inst_str}."
        )
        
        stream = await synth.synthesize_text_to_stream_async(script)
        player.set_source(stream)
        player.play()
        
        word_count = len(script.split())
        await asyncio.sleep(max(3.0, (word_count / 2.5)))


# ==================== LEGACY PYTTSX3 ENGINE PIPELINE ====================
def run_pyttsx3_tts(alert_list):
    import pyttsx3
    engine = pyttsx3.init()
    engine.setProperty('rate', CONFIG.get("TTS_RATE", 165))
    engine.setProperty('volume', CONFIG.get("TTS_VOLUME", 1.0))
    all_voices = engine.getProperty('voices')
    
    total_alerts = len(alert_list)
    print(f"[*] pyttsx3 Engine Active. Processing locales for {total_alerts} alerts...")
    
    for idx, alert in enumerate(alert_list):
        target_lang = alert.get("language", "en").split("-")[0].lower()
        matched_voice_id = None
        
        for v in all_voices:
            v_languages = [lang.lower() for lang in v.languages] if hasattr(v, 'languages') and v.languages else []
            if target_lang in v_languages or target_lang in v.name.lower() or target_lang in v.id.lower():
                matched_voice_id = v.id
                break
        
        event_str = alert['event']
        loc_str = alert['location']
        desc_str = alert['description']
        inst_str = alert['instruction']

        if matched_voice_id:
            engine.setProperty('voice', matched_voice_id)
            print(f"    [+] SAPI5 Dynamic Match! Assigned {target_lang.upper()} driver configuration.")
        else:
            fb_idx = CONFIG.get("TTS_VOICE_INDEX", 0)
            if fb_idx < len(all_voices):
                engine.setProperty('voice', all_voices[fb_idx].id)
                
            event_str = clean_for_english_fallback(event_str)
            loc_str = clean_for_english_fallback(loc_str)
            desc_str = clean_for_english_fallback(desc_str)
            inst_str = clean_for_english_fallback(inst_str)
            print(f"    [-] Locale {target_lang.upper()} not found. Filtered translation using fallback index voice.")

        script = (
            f"Alert {idx + 1} of {total_alerts}. "
            f"Notification: {event_str} for {loc_str}. "
            f"{desc_str}. {inst_str}."
        )
        engine.say(script)
        engine.runAndWait()


# ==================== AUDIO WORKER EXECUTIVE SWITCHBOARD ====================
def audio_alert_worker(alert_list):
    global active_ui_window
    com_initialized = False
    try:
        # Initialize COM runtime for this background thread to stop OLE exceptions
        if os.name == 'nt':
            pythoncom.CoInitialize()
            com_initialized = True

        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"])
            time.sleep(1.8)
            
        if not CONFIG.get("ENABLE_TTS", True):
            print("[*] TTS Engine skipped (disabled via preferences).")
            return

        selected_engine = CONFIG.get("TTS_ENGINE", "pyttsx3")
        if selected_engine == "WinRT":
            try:
                asyncio.run(run_winrt_tts_async(alert_list))
            except Exception as e:
                print(f"[-] WinRT audio pipeline failed runtime check: {e}. Dropping back to pyttsx3...")
                run_pyttsx3_tts(alert_list)
        else:
            run_pyttsx3_tts(alert_list)
                
        ui_ready_event.wait(timeout=2)
        if active_ui_window and CONFIG["AUTO_CLOSE_SEC"] > 0:
            active_ui_window.schedule_auto_close(CONFIG["AUTO_CLOSE_SEC"])
            
    except Exception as e:
        print(f"[-] Audio worker background exception: {e}")
    finally:
        if com_initialized:
            pythoncom.CoUninitialize()

def capture_ui_reference(window_instance):
    global active_ui_window
    active_ui_window = window_instance
    ui_ready_event.set()

def calculate_bounding_box(lat, lon, radius_km):
    MAX_EARTH_RADIUS_KM = 20037.5
    if radius_km >= MAX_EARTH_RADIUS_KM:
        print(f"[!] Target radius ({radius_km} KM) exceeds planetary boundaries. Clamping scope to absolute global limits.")
        return {"min_lat": -90.0, "max_lat": 90.0, "min_lon": -180.0, "max_lon": 180.0}
        
    center = (lat, lon)
    north = distance(kilometers=radius_km).destination(center, 0).latitude
    south = distance(kilometers=radius_km).destination(center, 180).latitude
    east = distance(kilometers=radius_km).destination(center, 90).longitude
    west = distance(kilometers=radius_km).destination(center, 270).longitude
    return {
        "min_lat": max(-90.0, min(north, south)), "max_lat": min(90.0, max(north, south)),
        "min_lon": max(-180.0, min(west, east)), "max_lon": min(180.0, max(west, east))
    }

def load_seen_alerts():
    if os.path.exists(SEEN_ALERTS_FILE):
        try:
            with open(SEEN_ALERTS_FILE, 'r') as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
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
    if not timestamp_str or "Until Further Notice" in timestamp_str:
        return None
    try:
        ts = timestamp_str.replace("Z", "+00:00")
        return datetime.fromisoformat(ts)
    except Exception:
        return None

def prune_expired_alerts(seen_dict):
    if not seen_dict:
        return seen_dict
    now = datetime.now(timezone.utc)
    expired_keys = [k for k, v in seen_dict.items() if parse_iso_timestamp(v) and parse_iso_timestamp(v) < now]
    if expired_keys:
        for k in expired_keys:
            del seen_dict[k]
        print(f"[*] Registry Cleaner: Pruned {len(expired_keys)} expired threat records from cache.")
        save_seen_alerts(seen_dict)
    return seen_dict

def find_xml_text(element, tag_name, default=""):
    found = element.find(f".//{{*}}{tag_name}")
    return found.text if found is not None and found.text else default

def fetch_single_alert_details(alert_id, seen_alerts, counter_lock, status_dict):
    if not isinstance(alert_id, str) or alert_id in seen_alerts:
        return None
    try:
        detail_resp = requests.get(f"{API_BASE_URL}/alert/{alert_id}", timeout=7)
        if detail_resp.status_code == 200:
            root = ET.fromstring(detail_resp.content)
            return {
                "identifier": str(alert_id),
                "issuer": find_xml_text(root, "sender", "Unknown Authority"),
                "event": find_xml_text(root, "event", "Unknown Alert"),
                "severity": find_xml_text(root, "severity", "Unknown"),
                "language": find_xml_text(root, "language", "en-US"),
                "description": find_xml_text(root, "description", "No description provided."),
                "instruction": find_xml_text(root, "instruction", "No specific instructions provided."),
                "start_time": find_xml_text(root, "effective", "Immediate Activation"),
                "end_time": find_xml_text(root, "expires", "Until Further Notice"),
                "location": find_xml_text(root, "areaDesc", "Unknown Location")
            }
    except Exception:
        pass
    return None

def check_for_alerts(bbox, seen_alerts):
    global active_ui_window
    if not CONFIG["TEST_MODE"]:
        seen_alerts = prune_expired_alerts(seen_alerts)

    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating a dual-alert scenario...")
        time.sleep(CONFIG['TEST_START_DELAY_SEC'])
        parsed_new_alerts = [
            {"identifier": "MOCK-1", "issuer": "w-nws.gov", "event": "Severe Weather", "severity": "Severe", "language": "en-US", "description": "High winds expected.", "instruction": "Seek shelter.", "start_time": "Now", "end_time": "Later", "location": "Sector A"},
            {"identifier": "MOCK-2", "issuer": "jma.go.jp", "event": "気象警報", "severity": "Extreme", "language": "ja-JP", "description": "大雨と暴風の影響地域。", "instruction": "安全な場所に避難してください。", "start_time": "Now", "end_time": "Later", "location": "東京港"}
        ]
    else:
        params = {"min_lat": bbox["min_lat"], "max_lat": bbox["max_lat"], "min_lon": bbox["min_lon"], "max_lon": bbox["max_lon"]}
        print(f"[*] Querying area bounds global grid coordinates...")
        try:
            response = requests.get(f"{API_BASE_URL}/alert/area", params=params, timeout=12)
            if response.status_code != 200: return
            alert_ids = response.json()
        except Exception: return

        if not isinstance(alert_ids, list): return
        unseen_ids = [aid for aid in alert_ids if isinstance(aid, str) and aid not in seen_alerts]
        total_unseen = len(unseen_ids)

        print(f"[*] Area Results: Tracking {len(alert_ids)} total IDs. ({total_unseen} new alerts).")
        if total_unseen == 0: return

        parsed_new_alerts = []
        counter_lock = threading.Lock()
        status_dict = {"downloaded": 0, "total": total_unseen}

        print(f"[*] 0/{total_unseen} alerts successfully downloaded...", end="\r", flush=True)
        with ThreadPoolExecutor(max_workers=min(16, total_unseen)) as executor:
            future_to_id = {executor.submit(fetch_single_alert_details, aid, seen_alerts, counter_lock, status_dict): aid for aid in unseen_ids}
            for future in as_completed(future_to_id):
                result = future.result()
                if result:
                    seen_alerts[result["identifier"]] = result["end_time"]
                    parsed_new_alerts.append(result)
                    with counter_lock:
                        status_dict["downloaded"] += 1
                        print(f"[*] {status_dict['downloaded']}/{status_dict['total']} alerts successfully downloaded...", end="\r", flush=True)
        print("")

    if parsed_new_alerts:
        print(f"[!] Successfully processed {len(parsed_new_alerts)} active feeds.")
        ui_ready_event.clear()
        active_ui_window = None
        
        audio_thread = threading.Thread(target=audio_alert_worker, args=(parsed_new_alerts,), daemon=True)
        audio_thread.start()
        
        trigger_visual_alert(CONFIG["UI_TEMPLATE"], parsed_new_alerts, CONFIG["FLIP_INTERVAL_SEC"], capture_ui_reference)
        if not CONFIG["TEST_MODE"]: save_seen_alerts(seen_alerts)

def main():
    global CONFIG
    print("=== FOSS Public Alert Server Monitor ===")
    
    bridge_onecore_voices_runtime()
    
    menu = SettingsMenuWindow()
    menu.mainloop()
    if not menu.confirmed_start: return
    CONFIG = load_settings()
    check_audio_file()
    seen_alerts = {} if CONFIG["TEST_MODE"] else load_seen_alerts()
    bbox = calculate_bounding_box(CONFIG["HOME_LAT"], CONFIG["HOME_LON"], CONFIG["MONITOR_RADIUS_KM"])
    try:
        while True:
            check_for_alerts(bbox, seen_alerts)
            if CONFIG["TEST_MODE"]: break
            time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
    except KeyboardInterrupt:
        print("\n[*] Stopped by user command.")

if __name__ == "__main__":
    main()