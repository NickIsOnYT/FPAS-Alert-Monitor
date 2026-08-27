import time
import json
import os
import re
import requests
import threading
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed, wait, FIRST_COMPLETED
from geopy.distance import distance

# 100% Offline Machine Translation Engines
import argostranslate.package
import argostranslate.translate

import webview
from ui_templates import trigger_visual_alert, trigger_map_visual_alert, load_settings, SettingsMenuWindow

CONFIG = {}
API_BASE_URL = "https://alerts.kde.org"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEEN_ALERTS_FILE = os.path.join(SCRIPT_DIR, "seen_alerts.json")

ui_ready_event = threading.Event()
active_ui_window = None
map_window = None
window_loaded = threading.Event()
_cached_alerts_emitted = False
cache_lock = threading.Lock()
stop_event = threading.Event()

# Thread-safe translation handle
offline_translator = None

def init_offline_translation(from_code="ja", to_code="en"):
    global offline_translator
    print(f"[*] Initializing local offline translator [{from_code} -> {to_code}]...")
    try:
        installed_languages = argostranslate.translate.get_installed_languages()
        from_lang = list(filter(lambda x: x.code == from_code, installed_languages))
        to_lang = list(filter(lambda x: x.code == to_code, installed_languages))
        
        if from_lang and to_lang:
            offline_translator = from_lang[0].get_translation(to_lang[0])
            print("[+] Local translation package model loaded from storage.")
            return

        print(f"[*] Local translation model not found. Fetching '{from_code}_{to_code}' package (First-time setup only)...")
        argostranslate.package.update_package_index()
        available_packages = argostranslate.package.get_available_packages()
        
        package_to_install = next(
            filter(lambda x: x.from_code == from_code and x.to_code == to_code, available_packages), 
            None
        )
        
        if package_to_install:
            download_path = package_to_install.download()
            argostranslate.package.install_from_path(download_path)
            
            installed_languages = argostranslate.translate.get_installed_languages()
            from_lang = list(filter(lambda x: x.code == from_code, installed_languages))[0]
            to_lang = list(filter(lambda x: x.code == to_code, installed_languages))[0]
            offline_translator = from_lang.get_translation(to_lang)
            print("[+] Local machine translation system configured successfully.")
        else:
            print(f"[-] Could not find an offline translation package for {from_code} -> {to_code}.")
    except Exception as e:
        print(f"[-] Error setting up offline translation package: {e}")

def local_translate(text):
    global offline_translator
    if not text.strip():
        return ""
    try:
        if offline_translator:
            return offline_translator.translate(text)
    except Exception as e:
        print(f"[-] Local translation computation failure: {e}")
    return text

def translate_to_english(text, from_code):
    if not text.strip() or from_code == "en":
        return text
    if from_code in ("ja", "jp") and offline_translator:
        return local_translate(text)
    try:
        installed = argostranslate.translate.get_installed_languages()
        from_lang = next((l for l in installed if l.code == from_code), None)
        to_lang = next((l for l in installed if l.code == "en"), None)
        if from_lang and to_lang:
            translator = from_lang.get_translation(to_lang)
            return translator.translate(text)
    except Exception as e:
        print(f"[-] Translation to English failed for '{from_code}': {e}")
    return text

def translate_alert_text(alert):
    if not CONFIG.get("TRANSLATE_ALERT_TEXT", True):
        return alert
    raw_lang = alert.get("language", "en").split("-")[0].lower()
    if raw_lang == "en":
        return alert
    fields = ["event", "description", "instruction", "location", "headline"]
    for f in fields:
        if alert.get(f):
            alert[f] = translate_to_english(alert[f], raw_lang)
    return alert

def check_audio_file():
    if CONFIG["PLAY_ALERT_TONE"]:
        if not os.path.exists(CONFIG["ALERT_TONE_PATH"]):
            print(f"[-] Warning: Audio file '{CONFIG['ALERT_TONE_PATH']}' not found. Disabling alert tone chimes.")
            CONFIG["PLAY_ALERT_TONE"] = False

def play_sound(file_path, async_mode=True):
    if os.name == 'nt':
        import winsound
        flags = winsound.SND_FILENAME
        if async_mode:
            flags |= winsound.SND_ASYNC
        winsound.PlaySound(file_path, flags)
    else:
        import subprocess
        for player in ['aplay', 'paplay', 'afplay', 'play']:
            try:
                if async_mode:
                    subprocess.Popen([player, file_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.run([player, file_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
            except FileNotFoundError:
                continue

def run_direct_espeak_ng(alert_list):
    total_alerts = len(alert_list)
    print(f"[*] Audio Engine Processing {total_alerts} items sequentially...")

    rate = CONFIG.get("TTS_RATE", 160)
    volume = int(CONFIG.get("TTS_VOLUME", 1.0) * 100)
    pitch = CONFIG.get("TTS_PITCH", 50)
    variant = CONFIG.get("TTS_VARIANT", "+m3")
    fallback_lang = CONFIG.get("DEFAULT_ESPEAK_LANG", "en").lower()

    espeak_executable = "espeak-ng"
    common_windows_paths = [
        r"C:\Program Files\eSpeak NG\espeak-ng.exe",
        r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe"
    ]
    if os.name == 'nt':
        for path in common_windows_paths:
            if os.path.exists(path):
                espeak_executable = path
                break

    for idx, alert in enumerate(alert_list):
        raw_lang = alert.get("language", fallback_lang).split("-")[0].lower()
        
        # Normalize 2-letter Chinese strings to espeak-ng's modern 3-letter ISO code
        if raw_lang == "zh":
            raw_lang = "cmn"
        
        event_str = alert['event']
        loc_str = alert['location']
        desc_str = alert['description']
        inst_str = alert['instruction']

        translate_all = CONFIG.get("TRANSLATE_ALL_TO_EN", True)

        if raw_lang in ["ja", "jp"]:
            print(f"    [*] Translating Japanese via local model neural pipeline for item {idx + 1}...")
            t_event = local_translate(event_str)
            t_loc = local_translate(loc_str)
            t_desc = local_translate(desc_str)
            t_inst = local_translate(inst_str)
            
            script = (
                f"Emergency announcement, alert {idx + 1} of {total_alerts}. "
                f"Target area: {t_loc}. Event: {t_event}. "
                f"Details: {t_desc}. Action required: {t_inst}."
            )
            current_voice = f"en{variant}"  
        elif translate_all and raw_lang != "en":
            print(f"    [*] Translating '{raw_lang}' alert to English for TTS item {idx + 1}...")
            t_event = translate_to_english(event_str, raw_lang)
            t_loc = translate_to_english(loc_str, raw_lang)
            t_desc = translate_to_english(desc_str, raw_lang)
            t_inst = translate_to_english(inst_str, raw_lang)

            script = (
                f"Emergency announcement, alert {idx + 1} of {total_alerts}. "
                f"Target area: {t_loc}. Event: {t_event}. "
                f"Details: {t_desc}. Action required: {t_inst}."
            )
            current_voice = f"en{variant}"
        else:
            script = (
                f"Alert {idx + 1} of {total_alerts}. "
                f"Notification: {event_str} for {loc_str}. "
                f"{desc_str}. {inst_str}."
            )
            if raw_lang == "en":
                current_voice = f"{raw_lang}{variant}"
            else:
                current_voice = raw_lang

        print(f"    [*] Synthesizing item {idx + 1} via eSpeak NG... [{current_voice}]")
        try:
            cmd = [
                espeak_executable,
                "-v", current_voice,
                "-s", str(rate),
                "-p", str(pitch),
                "-a", str(volume),
                script
            ]
            result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            if result.returncode != 0:
                print(f"    [-] eSpeak NG returned error for voice '{current_voice}', retrying without variant...")
                fallback_cmd = [
                    espeak_executable,
                    "-v", raw_lang,
                    "-s", str(rate),
                    "-p", str(pitch),
                    "-a", str(volume),
                    script
                ]
                subprocess.run(fallback_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.5)
        except FileNotFoundError:
            print(f"    [-] Execution Error: '{espeak_executable}' was not found.")
            break
        except Exception as e:
            print(f"    [-] Subprocess runtime failure: {e}")
            break

def audio_alert_worker(alert_list):
    global active_ui_window
    try:
        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"], async_mode=False)
            time.sleep(0.5)
            
        if not CONFIG.get("ENABLE_TTS", True):
            return

        run_direct_espeak_ng(alert_list)
                
        ui_ready_event.wait(timeout=2)
        if active_ui_window and CONFIG["AUTO_CLOSE_SEC"] > 0:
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
        except Exception: return {}
    return {}

def save_seen_alerts(seen_dict):
    try:
        # Snapshot under lock so serialization never races with worker mutations
        with cache_lock:
            snapshot = dict(seen_dict)
        # Atomic write: write to a temp file then rename, so an interrupted write
        # (Ctrl+C / crash mid-dump) never corrupts the cache file.
        tmp = SEEN_ALERTS_FILE + ".tmp"
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(snapshot, f, indent=None)
        os.replace(tmp, SEEN_ALERTS_FILE)
    except Exception as e:
        print(f"[-] Error saving tracking file: {e}")

def parse_iso_timestamp(timestamp_str):
    if not timestamp_str or "Until Further Notice" in timestamp_str:
        return None
    try:
        ts = timestamp_str.replace("Z", "+00:00")
        return datetime.fromisoformat(ts)
    except Exception: return None

def prune_expired_alerts(seen_dict):
    if not seen_dict: return seen_dict
    now = datetime.now(timezone.utc)
    expired_keys = []
    for k, v in seen_dict.items():
        # v may be a full alert dict or a bare end_time string (legacy)
        end_time = v.get("end_time") if isinstance(v, dict) else v
        ts = parse_iso_timestamp(end_time)
        if ts and ts < now:
            expired_keys.append(k)
    if expired_keys:
        for k in expired_keys: del seen_dict[k]
        save_seen_alerts(seen_dict)
    return seen_dict

def find_xml_text(element, tag_name, default=""):
    found = element.find(f".//{{*}}{tag_name}")
    return found.text if found is not None and found.text else default

def parse_polygon_string(polygon_str):
    if not polygon_str:
        return []
    coords = []
    for pair in polygon_str.strip().split():
        parts = pair.split(",")
        if len(parts) == 2:
            try:
                coords.append([float(parts[0]), float(parts[1])])
            except ValueError:
                continue
    return coords

def fetch_single_alert_details(alert_id, seen_alerts, counter_lock, status_dict, session=None):
    if not isinstance(alert_id, str) or alert_id in seen_alerts:
        return None
    try:
        http = session if session is not None else requests
        detail_resp = http.get(f"{API_BASE_URL}/alert/{alert_id}", timeout=(5, 10))
        if detail_resp.status_code == 200:
            root = ET.fromstring(detail_resp.content)
            alert = _build_alert_dict(alert_id, root)
            # Cache immediately so it won't be re-downloaded on the next load
            with cache_lock:
                seen_alerts[alert_id] = alert
                status_dict["downloaded"] += 1
                print(f"\r[*] Pulling active threat definitions: [{status_dict['downloaded']}/{status_dict['total']}] entries processed...", end="", flush=True)
            return alert
    except Exception: pass
    return None

def _build_alert_dict(alert_id, root):
    return {
        "identifier": str(alert_id),
        "issuer": find_xml_text(root, "sender", "Unknown Authority"),
        "event": find_xml_text(root, "event", "Unknown Alert"),
        "severity": find_xml_text(root, "severity", "Unknown"),
        "language": find_xml_text(root, "language", "ja-JP"),
        "description": find_xml_text(root, "description", "No description provided."),
        "instruction": find_xml_text(root, "instruction", "No specific instructions provided."),
        "start_time": find_xml_text(root, "effective", "Immediate Activation"),
        "end_time": find_xml_text(root, "expires", "Until Further Notice"),
        "location": find_xml_text(root, "areaDesc", "Unknown Location"),
        "urgency": find_xml_text(root, "urgency", "Unknown"),
        "certainty": find_xml_text(root, "certainty", "Unknown"),
        "category": find_xml_text(root, "category", "Unknown"),
        "headline": find_xml_text(root, "headline", ""),
        "web": find_xml_text(root, "web", ""),
        "sender_name": find_xml_text(root, "senderName", ""),
        "polygon": parse_polygon_string(find_xml_text(root, "polygon", ""))
    }

def check_for_alerts(bbox, seen_alerts):
    global active_ui_window, map_window
    if not CONFIG["TEST_MODE"]:
        seen_alerts = prune_expired_alerts(seen_alerts)

    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating threat feed parameters...")
        time.sleep(CONFIG['TEST_START_DELAY_SEC'])
        parsed_new_alerts = [
            {
                "identifier": "MOCK-1", "issuer": "w-nws.gov", "event": "Severe Thunderstorm Warning",
                "severity": "Severe", "language": "en-US",
                "description": "High winds and intense electrical hazards expected.",
                "instruction": "Seek immediate structural shelter.",
                "start_time": "2026-08-27T14:00:00-04:00", "end_time": "2026-08-27T20:00:00-04:00",
                "location": "Sector Alpha",
                "urgency": "Immediate", "certainty": "Observed", "category": "Met",
                "headline": "Severe Thunderstorm Warning for Sector Alpha",
                "web": "https://alerts.kde.org", "sender_name": "NWS",
                "polygon": [[40.9, -74.2], [40.9, -73.8], [40.5, -73.8], [40.5, -74.2], [40.9, -74.2]]
            },
            {
                "identifier": "MOCK-2", "issuer": "jma.go.jp", "event": "大雨特別警報",
                "severity": "Extreme", "language": "ja-JP",
                "description": "大雨と暴風の影響地域。",
                "instruction": "安全な場所に避難してください。",
                "start_time": "2026-08-27T10:00:00+09:00", "end_time": "2026-08-28T06:00:00+09:00",
                "location": "東京港",
                "urgency": "Immediate", "certainty": "Observed", "category": "Met",
                "headline": "大雨特別警報 - 東京港",
                "web": "https://www.jma.go.jp", "sender_name": "Japan Meteorological Agency",
                "polygon": [[35.7, 139.7], [35.7, 140.0], [35.5, 140.0], [35.5, 139.7], [35.7, 139.7]]
            },
            {
                "identifier": "MOCK-3", "issuer": "dsns.gov.ua", "event": "Повітряна Тривога",
                "severity": "Extreme", "language": "uk-UA",
                "description": "Зафіксовано активність стратегічної авіації.",
                "instruction": "Негайно прямуйте до укриття.",
                "start_time": "2026-08-27T12:00:00+03:00", "end_time": "2026-08-27T18:00:00+03:00",
                "location": "Київ",
                "urgency": "Immediate", "certainty": "Observed", "category": "Sec",
                "headline": "Повітряна Тривога - Київ",
                "web": "https://alerts.dsns.gov.ua", "sender_name": "DSNS Ukraine",
                "polygon": [[50.5, 30.3], [50.5, 30.8], [50.3, 30.8], [50.3, 30.3], [50.5, 30.3]]
            }
        ]
        parsed_new_alerts = [translate_alert_text(a) for a in parsed_new_alerts]
    else:
        print(f"[*] Checking FOSS Public Alert Server for updates... ({datetime.now().strftime('%H:%M:%S')})")
        
        if CONFIG.get("GLOBAL_ALERTS", False):
            params = {"min_lat": -90.0, "max_lat": 90.0, "min_lon": -180.0, "max_lon": 180.0}
        else:
            params = {"min_lat": bbox["min_lat"], "max_lat": bbox["max_lat"], "min_lon": bbox["min_lon"], "max_lon": bbox["max_lon"]}
        try:
            response = requests.get(f"{API_BASE_URL}/alert/area", params=params, timeout=12)
            if response.status_code != 200: return
            alert_ids = response.json()
        except Exception: return

        if not isinstance(alert_ids, list): return

        # Include already-cached (non-expired) alerts from the previous run so they
        # display immediately without re-downloading. Only emit them once.
        global _cached_alerts_emitted
        if not _cached_alerts_emitted:
            _cached_alerts_emitted = True
            parsed_new_alerts = [
                seen_alerts[aid] for aid in alert_ids
                if isinstance(aid, str) and isinstance(seen_alerts.get(aid), dict)
            ]
        else:
            parsed_new_alerts = []

        unseen_ids = [aid for aid in alert_ids if isinstance(aid, str) and aid not in seen_alerts]
        total_unseen = len(unseen_ids)

        if total_unseen > 0:
            counter_lock = threading.Lock()
            status_dict = {"downloaded": 0, "total": total_unseen}

            def _update_map_status(text):
                global map_window
                if map_window:
                    try:
                        safe = text.replace("'", "\\'")
                        map_window.evaluate_js(f"setStatus('{safe}')")
                    except Exception:
                        pass

            _update_map_status(f"Fetching {total_unseen} alerts...")

            # Use a reusable session for connection pooling (much faster for many requests)
            thread_local = threading.local()

            def _get_session():
                if not hasattr(thread_local, "session"):
                    thread_local.session = requests.Session()
                return thread_local.session

            max_workers = 32
            done_count = 0
            with ThreadPoolExecutor(max_workers=min(max_workers, total_unseen)) as executor:
                def _fetch(aid):
                    return fetch_single_alert_details(aid, seen_alerts, counter_lock, status_dict, _get_session())
                futures = [executor.submit(_fetch, aid) for aid in unseen_ids]
                pending = set(futures)
                # Wait in bounded windows so a single stuck socket never blocks the whole batch.
                # Allow ample time per worker to avoid aborting a large batch prematurely.
                hard_deadline = time.time() + max(600, total_unseen / max_workers * 15)
                while pending and time.time() < hard_deadline and not stop_event.is_set():
                    done, pending = wait(pending, timeout=2.0, return_when=FIRST_COMPLETED)
                    for future in done:
                        done_count += 1
                        if done_count % 500 == 0:
                            _update_map_status(f"Processed {done_count}/{total_unseen} alerts...")
                            if not CONFIG["TEST_MODE"]:
                                save_seen_alerts(seen_alerts)
                        result = future.result()
                        if result:
                            parsed_new_alerts.append(result)
                if pending:
                    print(f"\n[*] Batch interrupted/exhausted, {len(pending)} alerts skipped (will retry next refresh).")
                    _update_map_status(f"Done. {len(parsed_new_alerts)} new alerts ({len(pending)} skipped).")
                    # Do not block on in-flight sockets when stopping: abandon the executor
                    # so Ctrl+C / deadline shutdown returns immediately.
                    executor.shutdown(wait=False, cancel_futures=True)
            print("")
            seen_alerts = prune_expired_alerts(seen_alerts)
            save_seen_alerts(seen_alerts)
            parsed_new_alerts = [translate_alert_text(a) for a in parsed_new_alerts]

    if parsed_new_alerts:
        print(f"[!] Successfully processed {len(parsed_new_alerts)} active feeds.")
        
        if CONFIG.get("UI_MODE", "classic") == "map":
            audio_thread = threading.Thread(target=audio_alert_worker, args=(parsed_new_alerts,), daemon=True)
            audio_thread.start()

            window_loaded.wait(timeout=15)
            if map_window:
                # Batch-add alerts in chunks so we don't re-render per-alert (O(n^2))
                # and don't send one enormous JSON string in a single evaluate_js call.
                chunk = 500
                for i in range(0, len(parsed_new_alerts), chunk):
                    batch = parsed_new_alerts[i:i + chunk]
                    alerts_json = json.dumps(batch, default=str).replace("\\", "\\\\").replace("'", "\\'")
                    try:
                        map_window.evaluate_js(f"addAlerts('{alerts_json}')")
                    except Exception:
                        pass
                if parsed_new_alerts:
                    first_alert_json = json.dumps(parsed_new_alerts[0], default=str).replace("\\", "\\\\").replace("'", "\\'")
                    try:
                        map_window.evaluate_js(f"showClassicAlert('{first_alert_json}')")
                    except Exception:
                        pass
        else:
            ui_ready_event.clear()
            active_ui_window = None
            
            audio_thread = threading.Thread(target=audio_alert_worker, args=(parsed_new_alerts,), daemon=True)
            audio_thread.start()
            
            trigger_visual_alert(CONFIG["UI_TEMPLATE"], parsed_new_alerts, CONFIG["FLIP_INTERVAL_SEC"], capture_ui_reference)

def main():
    global CONFIG, map_window
    print("=== FOSS Public Alert Server Monitor ===")

    def _on_sigint(signum, frame):
        print("\n[!] Interrupt received, shutting down...")
        stop_event.set()
        try:
            for w in webview.windows:
                try:
                    w.destroy()
                except Exception:
                    pass
        except Exception:
            pass

    try:
        import signal as _signal
        _signal.signal(_signal.SIGINT, _on_sigint)
    except Exception:
        pass

    menu = SettingsMenuWindow()
    menu.mainloop()
    if not menu.confirmed_start: return
    # Free the Tk settings UI and its Variable widgets on the main thread while Tk is
    # still valid, so they don't get garbage-collected later from a wrong thread.
    try:
        menu.destroy()
        del menu
        import gc
        gc.collect()
    except Exception:
        pass
    CONFIG = load_settings()
    check_audio_file()
    
    init_offline_translation("ja", "en")
    
    seen_alerts = {} if CONFIG["TEST_MODE"] else load_seen_alerts()
    bbox = calculate_bounding_box(CONFIG["HOME_LAT"], CONFIG["HOME_LON"], CONFIG["MONITOR_RADIUS_KM"])

    if CONFIG.get("UI_MODE", "classic") == "map":
        map_window = trigger_map_visual_alert([], CONFIG["HOME_LAT"], CONFIG["HOME_LON"])
        def _poll_loop():
            time.sleep(1.0)
            window_loaded.set()
            try:
                while map_window and not stop_event.is_set():
                    check_for_alerts(bbox, seen_alerts)
                    if CONFIG["TEST_MODE"]: break
                    time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
            except KeyboardInterrupt:
                pass
            finally:
                if not CONFIG["TEST_MODE"]:
                    save_seen_alerts(seen_alerts)
        _t = threading.Thread(target=_poll_loop, daemon=True)
        _t.start()
        webview.start()
    else:
        try:
            while not stop_event.is_set():
                check_for_alerts(bbox, seen_alerts)
                if CONFIG["TEST_MODE"]: break
                time.sleep(CONFIG["CHECK_INTERVAL_SEC"])
        except KeyboardInterrupt:
            pass
        if stop_event.is_set() and not CONFIG["TEST_MODE"]:
            save_seen_alerts(seen_alerts)

if __name__ == "__main__":
    main()