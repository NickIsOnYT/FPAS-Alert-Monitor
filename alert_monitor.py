import time
import json
import os
import re
import sys
import array
import struct
import shutil
import tempfile
import requests
import threading
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from geopy.distance import distance

# 100% Offline Machine Translation Engines (imported lazily when translation is enabled)

from ui_templates import (
    trigger_visual_alert, load_settings, save_settings, SettingsMenuWindow,
    set_window_icon, apply_dark_titlebar, atomic_write_json
)

CONFIG = {}
API_BASE_URL = "https://alerts.kde.org"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SEEN_ALERTS_FILE = os.path.join(SCRIPT_DIR, "seen_alerts.json")

active_ui_window = None
active_ui_lock = threading.Lock()
seen_alerts_lock = threading.Lock()
monitor_running = True
monitor_stop_event = threading.Event()

class AlertSession:
    """Ties one audio worker to the specific alert window it belongs to."""

    def __init__(self):
        self.ready_event = threading.Event()
        self._window = None
        self._lock = threading.Lock()

    def set_window(self, window):
        with self._lock:
            self._window = window
        self.ready_event.set()

    def get_window(self):
        with self._lock:
            return self._window

# Thread-safe translation handle
offline_translator = None
translator_cache = {}

LOG_FILE = os.path.join(SCRIPT_DIR, "alert_monitor.log")
LOG_ROTATION_SEC = 24 * 60 * 60
_log_lock = threading.Lock()
_log_file_handle = None
_log_rotation_started = False

class _TeeStream:
    """Mirror print output to the original stream (if any) and the log file."""
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, file_handle, original=None):
        self._file_handle = file_handle
        self._original = original

    def write(self, data):
        if not data:
            return 0
        with _log_lock:
            if self._original is not None:
                try:
                    self._original.write(data)
                except Exception:
                    pass
            try:
                self._file_handle.write(data)
                self._file_handle.flush()
            except Exception:
                pass
        return len(data)

    def flush(self):
        with _log_lock:
            for stream in (self._original, self._file_handle):
                if stream is not None:
                    try:
                        stream.flush()
                    except Exception:
                        pass

    def isatty(self):
        return False

    def fileno(self):
        if self._original is not None:
            return self._original.fileno()
        raise OSError("Log stream has no file descriptor")

def setup_logging():
    """Capture all print output in a log file that the tray terminal viewer tails."""
    global _log_file_handle
    if _log_file_handle is not None:
        return
    try:
        _log_file_handle = open(LOG_FILE, "w", encoding="utf-8-sig", buffering=1)
    except Exception:
        return
    sys.stdout = _TeeStream(_log_file_handle, sys.stdout)
    sys.stderr = _TeeStream(_log_file_handle, sys.stderr)

def clear_log_file():
    """Truncate the live log without closing the handle used by the tee."""
    with _log_lock:
        if _log_file_handle is None:
            return False
        try:
            _log_file_handle.seek(0)
            _log_file_handle.truncate(0)
            _log_file_handle.flush()
            return True
        except Exception:
            return False

def start_log_rotation():
    """Clear the log once per 24 hours of runtime as well as on each launch."""
    global _log_rotation_started
    if _log_rotation_started:
        return
    _log_rotation_started = True

    def rotate_worker():
        while True:
            if monitor_stop_event.wait(LOG_ROTATION_SEC):
                return
            if clear_log_file():
                print(f"[*] Log auto-cleared after 24 hours of runtime. ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")

    threading.Thread(target=rotate_worker, daemon=True).start()

def has_attached_console():
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except Exception:
        return False

def tray_available():
    """Check that the tray dependencies and icon are present before relaunching."""
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
    except Exception:
        return False
    return os.path.exists(os.path.join(SCRIPT_DIR, "Logo.png"))

def show_error_dialog(message):
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, message, "FPAS Alert Monitor", 0x00000010
            )
            return
        except Exception:
            pass
    print(f"[-] {message}")

def relaunch_in_tray_mode():
    """Start a console-free pythonw copy so the original terminal can close."""
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        return False

    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        subprocess.Popen(
            [pythonw, os.path.abspath(__file__), "--tray"],
            cwd=SCRIPT_DIR,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
        return True
    except Exception as e:
        print(f"[-] Could not relaunch in tray mode: {e}")
        return False

_debug_viewer = None
_debug_viewer_lock = threading.Lock()

def is_debug_window_open():
    with _debug_viewer_lock:
        viewer = _debug_viewer
    return viewer is not None and viewer.poll() is None

def show_debug_window():
    global _debug_viewer
    with _debug_viewer_lock:
        if _debug_viewer is not None and _debug_viewer.poll() is None:
            return

        if os.name == "nt":
            executable = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(executable):
                executable = sys.executable
            creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            executable = sys.executable
            creationflags = 0

        try:
            _debug_viewer = subprocess.Popen(
                [executable, os.path.abspath(__file__), "--log-viewer"],
                cwd=SCRIPT_DIR,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
                close_fds=True,
            )
            print("[*] Debug log window opened.")
        except Exception as e:
            print(f"[-] Could not open the debug log window: {e}")

def hide_debug_window():
    global _debug_viewer
    with _debug_viewer_lock:
        viewer = _debug_viewer
        _debug_viewer = None
    if viewer is not None and viewer.poll() is None:
        try:
            viewer.terminate()
            viewer.wait(timeout=3)
        except Exception:
            try:
                viewer.kill()
            except Exception:
                pass
        print("[*] Debug log window closed.")

def toggle_debug_window():
    if is_debug_window_open():
        hide_debug_window()
    else:
        show_debug_window()

def run_log_viewer():
    """Standalone debug log window used by the tray's log option."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    set_window_icon(root)
    root.title("FPAS Alert Monitor - Debug Log")
    root.geometry("820x500")
    root.minsize(480, 260)
    root.configure(bg="#0c0c0f")
    apply_dark_titlebar(root)

    header = tk.Frame(root, bg="#18181c")
    header.pack(fill=tk.X)

    tk.Label(
        header, text="DEBUG LOG", font=("Consolas", 10, "bold"),
        fg="#8ecbff", bg="#18181c"
    ).pack(side=tk.LEFT, padx=(10, 6), pady=6)
    tk.Label(
        header, text=LOG_FILE, font=("Consolas", 8),
        fg="#8a8a92", bg="#18181c"
    ).pack(side=tk.LEFT, pady=6)
    tk.Button(
        header, text="Hide", command=root.destroy,
        font=("Arial", 9, "bold"), fg="#ffffff", bg="#2d2d34",
        activebackground="#3f3f46", activeforeground="#ffffff",
        relief=tk.FLAT, padx=10, pady=2, bd=0, highlightthickness=0
    ).pack(side=tk.RIGHT, padx=8, pady=4)

    body = tk.Frame(root, bg="#0c0c0f")
    body.pack(fill=tk.BOTH, expand=True)

    text = tk.Text(
        body, bg="#0c0c0f", fg="#d6d6da", insertbackground="#d6d6da",
        selectbackground="#264f78", selectforeground="#ffffff",
        font=("Consolas", 10), relief=tk.FLAT, bd=0,
        wrap=tk.WORD, state=tk.DISABLED
    )
    scrollbar = ttk.Scrollbar(body, orient=tk.VERTICAL, command=text.yview)
    text.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    last_state = {"value": None}

    def refresh():
        try:
            stat = os.stat(LOG_FILE)
            state = (stat.st_size, stat.st_mtime_ns)
        except OSError:
            state = None

        if state != last_state["value"]:
            try:
                with open(LOG_FILE, "r", encoding="utf-8-sig", errors="replace") as f:
                    content = f.read()

                at_bottom = text.yview()[1] >= 0.999
                position = text.yview()[0]
                text.configure(state=tk.NORMAL)
                text.delete("1.0", tk.END)
                text.insert(tk.END, content)
                text.configure(state=tk.DISABLED)
                if at_bottom:
                    text.see(tk.END)
                else:
                    text.yview_moveto(position)
                last_state["value"] = state
            except Exception:
                pass

        root.after(400, refresh)

    refresh()
    root.mainloop()

def init_offline_translation(from_code="ja", to_code="en"):
    global offline_translator
    print(f"[*] Initializing local offline translator [{from_code} -> {to_code}]...")
    try:
        import argostranslate.package
        import argostranslate.translate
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

def get_local_translator(from_code, to_code="en"):
    if not from_code:
        return None
    key = (from_code, to_code)
    if key in translator_cache:
        return translator_cache[key]
    try:
        import argostranslate.package
        import argostranslate.translate
        installed_languages = argostranslate.translate.get_installed_languages()
        from_lang = next((lang for lang in installed_languages if lang.code == from_code), None)
        to_lang = next((lang for lang in installed_languages if lang.code == to_code), None)
        if from_lang and to_lang:
            translator = from_lang.get_translation(to_lang)
            translator_cache[key] = translator
            return translator
        argostranslate.package.update_package_index()
        package = next((
            item for item in argostranslate.package.get_available_packages()
            if item.from_code == from_code and item.to_code == to_code
        ), None)
        if package:
            argostranslate.package.install_from_path(package.download())
            installed_languages = argostranslate.translate.get_installed_languages()
            from_lang = next((lang for lang in installed_languages if lang.code == from_code), None)
            to_lang = next((lang for lang in installed_languages if lang.code == to_code), None)
            if from_lang and to_lang:
                translator = from_lang.get_translation(to_lang)
                translator_cache[key] = translator
                return translator
    except Exception as e:
        print(f"[-] Local translation setup failure: {e}")
    return None

def local_translate(text, from_code=None):
    if not text or not str(text).strip():
        return ""
    try:
        translator = get_local_translator(from_code, "en") if from_code else offline_translator
        if translator:
            translated = translator.translate(str(text))
            return translated if translated else str(text)
    except Exception as e:
        print(f"[-] Local translation computation failure: {e}")
    return re.sub(r'[^\x00-\x7F]+', ' ', str(text))

def resolve_audio_path(file_path):
    """Resolve a tone setting relative to the script instead of the cwd."""
    if not file_path:
        return file_path
    if os.path.isabs(file_path):
        return file_path
    script_relative = os.path.join(SCRIPT_DIR, file_path)
    return script_relative if os.path.exists(script_relative) else file_path

def check_audio_file():
    if CONFIG["PLAY_ALERT_TONE"]:
        if not os.path.exists(resolve_audio_path(CONFIG["ALERT_TONE_PATH"])):
            print(f"[-] Warning: Audio file '{CONFIG['ALERT_TONE_PATH']}' not found. Disabling alert tone chimes.")
            CONFIG["PLAY_ALERT_TONE"] = False

def _read_wav_chunks(file_path):
    """Return (format chunk, audio data) or None when the WAV is malformed."""
    try:
        with open(file_path, "rb") as f:
            data = f.read()
    except OSError:
        return None

    if len(data) < 12 or data[0:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None

    fmt_chunk = None
    audio_data = None
    offset = 12
    while offset + 8 <= len(data):
        chunk_id = data[offset:offset + 4]
        chunk_size = struct.unpack_from("<I", data, offset + 4)[0]
        body_start = offset + 8
        body_end = body_start + chunk_size
        if body_end > len(data):
            break
        if chunk_id == b"fmt ":
            fmt_chunk = data[body_start:body_end]
        elif chunk_id == b"data" and audio_data is None:
            audio_data = data[body_start:body_end]
        offset = body_end + (chunk_size & 1)

    if fmt_chunk is None or audio_data is None or len(fmt_chunk) < 16:
        return None
    return fmt_chunk, audio_data

def _scale_wav_to_pcm16(file_path, volume):
    """Create a temporary 16-bit PCM copy of a WAV at the requested volume."""
    parsed = _read_wav_chunks(file_path)
    if parsed is None:
        return None
    fmt_chunk, audio_data = parsed

    format_tag, channels, sample_rate, _, _, bits = struct.unpack_from("<HHIIHH", fmt_chunk, 0)
    if format_tag == 0xFFFE and len(fmt_chunk) >= 26:
        format_tag = struct.unpack_from("<H", fmt_chunk, 24)[0]
    if channels <= 0 or sample_rate <= 0:
        return None

    samples_out = array.array("h")

    if format_tag == 3 and bits == 32:
        count = len(audio_data) // 4
        samples = array.array("f")
        samples.frombytes(audio_data[:count * 4])
        if sys.byteorder == "big":
            samples.byteswap()
        for sample in samples:
            if sample != sample:  # NaN
                sample = 0.0
            sample = max(-1.0, min(1.0, sample)) * volume
            samples_out.append(int(sample * 32767.0))
    elif format_tag == 3 and bits == 64:
        count = len(audio_data) // 8
        samples = array.array("d")
        samples.frombytes(audio_data[:count * 8])
        if sys.byteorder == "big":
            samples.byteswap()
        for sample in samples:
            if sample != sample:  # NaN
                sample = 0.0
            sample = max(-1.0, min(1.0, sample)) * volume
            samples_out.append(int(sample * 32767.0))
    elif format_tag == 1 and bits == 16:
        count = len(audio_data) // 2
        samples = array.array("h")
        samples.frombytes(audio_data[:count * 2])
        if sys.byteorder == "big":
            samples.byteswap()
        for sample in samples:
            samples_out.append(int(sample * volume))
    elif format_tag == 1 and bits == 8:
        for sample in audio_data:
            samples_out.append((int((sample - 128) * volume)) << 8)
    elif format_tag == 1 and bits == 24:
        for index in range(0, len(audio_data) - 2, 3):
            sample = int.from_bytes(audio_data[index:index + 3], "little", signed=True)
            samples_out.append(max(-32768, min(32767, int(sample * volume) >> 8)))
    elif format_tag == 1 and bits == 32:
        count = len(audio_data) // 4
        samples = array.array("i")
        samples.frombytes(audio_data[:count * 4])
        if sys.byteorder == "big":
            samples.byteswap()
        for sample in samples:
            scaled = (sample / 2147483648.0) * 32767.0 * volume
            samples_out.append(max(-32768, min(32767, int(scaled))))
    else:
        return None

    if sys.byteorder == "big":
        samples_out.byteswap()

    return _write_temp_wav(samples_out.tobytes(), channels, sample_rate)

SCALED_TONE_PREFIX = "fpas_alert_tone_"
SCALED_TONE_MAX_AGE_SEC = 60 * 60

def _write_temp_wav(pcm_data, channels, sample_rate):
    """Write little-endian 16-bit PCM bytes to a unique temporary WAV."""
    byte_rate = sample_rate * channels * 2
    block_align = channels * 2
    header = (
        b"RIFF" + struct.pack("<I", 36 + len(pcm_data)) + b"WAVE"
        + b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, 16)
        + b"data" + struct.pack("<I", len(pcm_data))
    )
    file_descriptor, output_path = tempfile.mkstemp(prefix=SCALED_TONE_PREFIX, suffix=".wav")
    try:
        with os.fdopen(file_descriptor, "wb") as output_file:
            output_file.write(header)
            output_file.write(pcm_data)
            output_file.flush()
            os.fsync(output_file.fileno())
    except Exception:
        try:
            os.unlink(output_path)
        except OSError:
            pass
        raise
    return output_path

def cleanup_scaled_alert_tone_files(max_age_sec=SCALED_TONE_MAX_AGE_SEC):
    """Remove decoded/scaled tone files left behind by previous runs."""
    removed = 0
    now = time.time()
    temp_dir = tempfile.gettempdir()
    try:
        names = os.listdir(temp_dir)
    except OSError:
        return
    for name in names:
        if not (name.startswith(SCALED_TONE_PREFIX) and name.endswith(".wav")):
            continue
        path = os.path.join(temp_dir, name)
        try:
            if now - os.path.getmtime(path) < max_age_sec:
                continue
            os.remove(path)
            removed += 1
        except OSError:
            pass
    if removed:
        print(f"[*] Removed {removed} old alert-tone cache file(s).")

def _decode_with_soundfile(file_path, volume):
    """Decode MP3/OGG (and other libsndfile formats) into a temporary WAV."""
    try:
        import soundfile
    except Exception:
        return None
    try:
        data, sample_rate = soundfile.read(file_path, dtype="float32", always_2d=True)
    except Exception as e:
        print(f"[-] Could not decode '{os.path.basename(file_path)}': {e}")
        return None
    if getattr(data, "size", 0) == 0 or sample_rate <= 0:
        return None
    channels = int(data.shape[1])
    try:
        import numpy as np
        scaled = np.nan_to_num(data, nan=0.0, posinf=1.0, neginf=-1.0) * float(volume)
        scaled = np.clip(scaled, -1.0, 1.0)
        pcm = (scaled * 32767.0).astype("<i2", copy=False).tobytes()
    except Exception as e:
        print(f"[-] Could not process decoded audio: {e}")
        return None
    return _write_temp_wav(pcm, channels, int(sample_rate))

def _decode_with_ffmpeg(file_path, volume):
    """Fallback decoder for MP3/OGG when soundfile is not installed."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        completed = subprocess.run(
            [
                ffmpeg, "-v", "error", "-i", file_path,
                "-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", "44100", "pipe:1",
            ],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=creationflags, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0 or not completed.stdout:
        return None
    raw = completed.stdout[: len(completed.stdout) // 2 * 2]
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder == "big":
        samples.byteswap()
    if volume < 0.999:
        samples = array.array(
            "h", (max(-32768, min(32767, int(sample * volume))) for sample in samples)
        )
    if sys.byteorder == "big":
        samples.byteswap()
    return _write_temp_wav(samples.tobytes(), 1, 44100)

def _decode_compressed_alert_tone(file_path, volume):
    decoded = _decode_with_soundfile(file_path, volume)
    if decoded:
        return decoded
    return _decode_with_ffmpeg(file_path, volume)

_scaled_tone_cache = {}
_scaled_tone_lock = threading.Lock()

def get_playable_alert_tone(file_path, volume):
    """Return a WAV path winsound can play at the requested volume."""
    try:
        volume = max(0.0, min(1.0, float(volume)))
    except (TypeError, ValueError):
        volume = 1.0

    extension = os.path.splitext(file_path)[1].lower()
    is_wav = extension == ".wav"
    if is_wav and volume >= 0.999:
        return file_path
    try:
        stat = os.stat(file_path)
    except OSError:
        return file_path

    cache_key = (os.path.abspath(file_path), stat.st_mtime_ns, stat.st_size, int(round(volume * 100)))
    with _scaled_tone_lock:
        cached_path = _scaled_tone_cache.get(cache_key)
        if cached_path and os.path.exists(cached_path):
            return cached_path

        try:
            if is_wav:
                prepared_path = _scale_wav_to_pcm16(file_path, volume)
            else:
                prepared_path = _decode_compressed_alert_tone(file_path, volume)
        except Exception as e:
            print(f"[-] Could not prepare alert tone: {e}")
            return file_path

        if prepared_path:
            _scaled_tone_cache[cache_key] = prepared_path
            return prepared_path
    return file_path

def play_sound(file_path, async_mode=True, volume=None):
    file_path = resolve_audio_path(file_path)
    if volume is None:
        volume = CONFIG.get("ALERT_TONE_VOLUME", 1.0)
    try:
        volume = float(volume)
    except (TypeError, ValueError):
        volume = 1.0
    volume = max(0.0, min(1.0, volume))
    if volume <= 0.0:
        return

    playback_path = get_playable_alert_tone(file_path, volume)
    if os.name == 'nt':
        import winsound
        if not playback_path or os.path.splitext(playback_path)[1].lower() != ".wav":
            print(f"[-] Could not prepare '{os.path.basename(file_path)}' for playback.")
            return
        flags = winsound.SND_FILENAME
        if async_mode:
            flags |= winsound.SND_ASYNC
        try:
            winsound.PlaySound(playback_path, flags)
        except RuntimeError as e:
            print(f"[-] Could not play alert tone: {e}")
    else:
        import subprocess
        for player in ['aplay', 'paplay', 'afplay', 'play']:
            try:
                if async_mode:
                    subprocess.Popen([player, playback_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.run([player, playback_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
    translate_tts = CONFIG.get("TRANSLATE_TTS_TO_ENGLISH", False)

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

    # When running under pythonw there is no console to inherit; without this
    # flag Windows would create a new console window for eSpeak.
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    for idx, alert in enumerate(alert_list):
        raw_lang = alert.get("language", fallback_lang).split("-")[0].lower()
        
        # Normalize 2-letter Chinese strings to espeak-ng's modern 3-letter ISO code
        if raw_lang == "zh":
            raw_lang = "cmn"
        
        event_str = alert['event']
        loc_str = alert['location']
        desc_str = alert['description']
        inst_str = alert['instruction']

        if (translate_tts and raw_lang != "en") or raw_lang in ["ja", "jp", "uk"]:
            print(f"    [*] Translating {raw_lang} alert text to English for item {idx + 1}...")
            source_lang = "ja" if raw_lang in ["ja", "jp"] else raw_lang
            t_event = local_translate(event_str, source_lang)
            t_loc = local_translate(loc_str, source_lang)
            t_desc = local_translate(desc_str, source_lang)
            t_inst = local_translate(inst_str, source_lang)
            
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
            current_voice = "uk" if raw_lang == "uk" else f"{raw_lang}{variant}"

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
            completed = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            if completed.returncode != 0 and raw_lang == "uk" and current_voice != "uk":
                fallback_cmd = [espeak_executable, "-v", "uk", "-s", str(rate), "-p", str(pitch), "-a", str(volume), script]
                subprocess.run(fallback_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            time.sleep(0.5)
        except FileNotFoundError:
            print(f"    [-] Execution Error: '{espeak_executable}' was not found.")
            break
        except Exception as e:
            print(f"    [-] Subprocess runtime failure: {e}")
            break

def audio_alert_worker(session, alert_list):
    try:
        if CONFIG["PLAY_ALERT_TONE"]:
            play_sound(CONFIG["ALERT_TONE_PATH"], async_mode=False)
            time.sleep(0.5)

        if CONFIG.get("ENABLE_TTS", True):
            run_direct_espeak_ng(alert_list)
    except Exception as e:
        print(f"[-] Audio worker background exception: {e}")
    finally:
        # Start the auto-close countdown only after the tone and speech finish.
        session.ready_event.wait(timeout=10)
        window_instance = session.get_window()
        try:
            timeout_sec = int(float(CONFIG.get("AUTO_CLOSE_SEC", 0) or 0))
        except (TypeError, ValueError):
            timeout_sec = 0
        if window_instance is not None and timeout_sec > 0:
            try:
                if window_instance.winfo_exists():
                    window_instance.after(0, lambda: window_instance.schedule_auto_close(timeout_sec))
            except Exception:
                pass

def capture_ui_reference(session, window_instance):
    global active_ui_window
    session.set_window(window_instance)
    with active_ui_lock:
        active_ui_window = window_instance

def calculate_bounding_box(lat, lon, radius_km):
    MAX_EARTH_RADIUS_KM = 20037.5
    try:
        lat = float(lat)
        lon = float(lon)
        radius_km = float(radius_km)
    except (TypeError, ValueError):
        lat, lon, radius_km = 0.0, 0.0, 0.1
    lat = max(-90.0, min(90.0, lat))
    lon = max(-180.0, min(180.0, lon))
    radius_km = max(0.1, radius_km)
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

def _normalize_seen_value(value):
    """Migrate legacy full-alert records to the current {id: end_time} format."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        end_time = value.get("end_time")
        if isinstance(end_time, str) and end_time.strip():
            return end_time
    # Keep unreadable or legacy identifiers suppressed instead of re-alerting.
    return "Until Further Notice"

def load_seen_alerts():
    if not os.path.exists(SEEN_ALERTS_FILE):
        return {}
    try:
        with open(SEEN_ALERTS_FILE, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
    except Exception as e:
        print(f"[-] Could not read the saved alert history: {e}")
        try:
            os.replace(SEEN_ALERTS_FILE, f"{SEEN_ALERTS_FILE}.corrupt")
            print(f"[-] The unreadable history file was moved to {SEEN_ALERTS_FILE}.corrupt.")
        except OSError:
            pass
        return {}

    if not isinstance(data, dict):
        print("[-] Saved alert history had an unexpected format; starting fresh.")
        try:
            os.replace(SEEN_ALERTS_FILE, f"{SEEN_ALERTS_FILE}.corrupt")
        except OSError:
            pass
        return {}

    normalized = {}
    changed = False
    for alert_id, value in data.items():
        new_value = _normalize_seen_value(value)
        normalized[alert_id] = new_value
        if new_value != value:
            changed = True

    if changed:
        print(f"[*] Upgraded {len(normalized)} saved alert history entries to the current format.")
        save_seen_alerts(normalized)
    return normalized

def save_seen_alerts(seen_dict):
    with seen_alerts_lock:
        try:
            atomic_write_json(SEEN_ALERTS_FILE, seen_dict)
        except Exception as e:
            print(f"[-] Error saving tracking file: {e}")

def parse_iso_timestamp(timestamp_str):
    if not isinstance(timestamp_str, str) or not timestamp_str:
        return None
    if "Until Further Notice" in timestamp_str:
        return None
    try:
        ts = timestamp_str.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(ts)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except Exception: return None

def prune_expired_alerts(seen_dict):
    if not seen_dict: return seen_dict
    now = datetime.now(timezone.utc)
    expired_keys = []
    for key, value in seen_dict.items():
        parsed = parse_iso_timestamp(value)
        if parsed and parsed < now:
            expired_keys.append(key)
    if expired_keys:
        for key in expired_keys:
            del seen_dict[key]
        save_seen_alerts(seen_dict)
    return seen_dict

def find_xml_text(element, tag_name, default=""):
    found = element.find(f".//{{*}}{tag_name}")
    return found.text if found is not None and found.text else default

def fetch_single_alert_details(alert_id, seen_alerts, counter_lock, status_dict):
    if not isinstance(alert_id, str):
        return None
    with seen_alerts_lock:
        if alert_id in seen_alerts:
            return None
    try:
        detail_resp = requests.get(f"{API_BASE_URL}/alert/{alert_id}", timeout=7)
        if detail_resp.status_code == 200:
            root = ET.fromstring(detail_resp.content)
            
            # Safely increment downloaded count and log current progress across threads
            with counter_lock:
                status_dict["downloaded"] += 1
                print(f"\r[*] Pulling active threat definitions: [{status_dict['downloaded']}/{status_dict['total']}] entries processed...", end="", flush=True)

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
                "location": find_xml_text(root, "areaDesc", "Unknown Location")
            }
    except Exception: pass
    return None

def severity_rank(severity):
    normalized = str(severity).strip().lower()
    ranks = {"unknown": 0, "minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
    return ranks.get(normalized, 0)

def alert_passes_filters(alert):
    if not CONFIG.get("ENABLE_ALERT_FILTERS", True):
        return True

    minimum = severity_rank(CONFIG.get("MIN_ALERT_SEVERITY", "Unknown"))
    maximum = severity_rank(CONFIG.get("MAX_ALERT_SEVERITY", "Extreme"))
    alert_rank = severity_rank(alert.get("severity", "Unknown"))
    if not (minimum <= alert_rank <= maximum):
        return False

    keywords = str(CONFIG.get("ALERT_KEYWORDS", "")).strip()
    if not keywords:
        return True
    searchable = " ".join([
        str(alert.get("event", "")),
        str(alert.get("description", "")),
        str(alert.get("instruction", "")),
        str(alert.get("location", "")),
        str(alert.get("issuer", ""))
    ]).lower()
    for keyword in (item.strip().lower() for item in keywords.split(",")):
        if keyword and keyword in searchable:
            return True
    return False

def translate_alert_text(alert):
    if not CONFIG.get("TRANSLATE_TEXT_TO_ENGLISH", False):
        return alert
    raw_lang = str(alert.get("language", "en")).split("-")[0].lower()
    if raw_lang in ("en", ""):
        return alert
    for field in ("event", "description", "instruction", "location"):
        alert[field] = local_translate(str(alert.get(field, "")), raw_lang)
    return alert

def check_for_alerts(bbox, seen_alerts):
    global active_ui_window
    if not CONFIG["TEST_MODE"]:
        seen_alerts = prune_expired_alerts(seen_alerts)

    if CONFIG["TEST_MODE"]:
        print(f"[*] [TEST MODE ACTIVE] Simulating threat feed parameters...")
        time.sleep(CONFIG['TEST_START_DELAY_SEC'])
        parsed_new_alerts = [
            {"identifier": "MOCK-1", "issuer": "w-nws.gov", "event": "Severe Thunderstorm Warning", "severity": "Severe", "language": "en-US", "description": "High winds and intense electrical hazards expected.", "instruction": "Seek immediate structural shelter.", "start_time": "Now", "end_time": "Later", "location": "Sector Alpha"},
            {"identifier": "MOCK-2", "issuer": "jma.go.jp", "event": "大雨特別警報", "severity": "Extreme", "language": "ja-JP", "description": "大雨と暴風の影響地域。", "instruction": "安全な場所に避難してください。", "start_time": "Now", "end_time": "Later", "location": "東京港"},
            {"identifier": "MOCK-3", "issuer": "dsns.gov.ua", "event": "Повітряна Тривога", "severity": "Extreme", "language": "uk-UA", "description": "Зафіксовано активність стратегічної авіації.", "instruction": "Негайно прямуйте до укриття.", "start_time": "Now", "end_time": "Later", "location": "Київ"}
        ]
    else:
        print(f"[*] Checking FOSS Public Alert Server for updates... ({datetime.now().strftime('%H:%M:%S')})")
        
        params = {"min_lat": bbox["min_lat"], "max_lat": bbox["max_lat"], "min_lon": bbox["min_lon"], "max_lon": bbox["max_lon"]}
        try:
            response = requests.get(f"{API_BASE_URL}/alert/area", params=params, timeout=12)
            if response.status_code != 200:
                print(f"[-] Alert server returned HTTP {response.status_code}; skipping this refresh.")
                return
            alert_ids = response.json()
        except Exception as e:
            print(f"[-] Alert refresh failed: {e}")
            return

        if not isinstance(alert_ids, list):
            print("[-] Alert server returned an unexpected response; skipping this refresh.")
            return
        with seen_alerts_lock:
            unseen_ids = [aid for aid in alert_ids if isinstance(aid, str) and aid not in seen_alerts]
        total_unseen = len(unseen_ids)

        if total_unseen == 0:
            print(f"[*] No new alerts found. Next check in {CONFIG['CHECK_INTERVAL_SEC']}s.")
            return

        parsed_new_alerts = []
        counter_lock = threading.Lock()
        status_dict = {"downloaded": 0, "total": total_unseen}

        with ThreadPoolExecutor(max_workers=min(16, total_unseen)) as executor:
            future_to_id = {executor.submit(fetch_single_alert_details, aid, seen_alerts, counter_lock, status_dict): aid for aid in unseen_ids}
            for future in as_completed(future_to_id):
                result = future.result()
                if result:
                    with seen_alerts_lock:
                        seen_alerts[result["identifier"]] = result["end_time"]
                    parsed_new_alerts.append(result)
        print("")

    total_candidates = len(parsed_new_alerts)
    filtered_alerts = []
    for alert in parsed_new_alerts:
        alert = translate_alert_text(alert)
        if alert_passes_filters(alert):
            filtered_alerts.append(alert)
    parsed_new_alerts = filtered_alerts

    # Persist newly seen IDs even when every alert is filtered out, so the
    # in-memory history and the on-disk history stay in sync.
    if not CONFIG["TEST_MODE"] and total_candidates:
        save_seen_alerts(seen_alerts)

    if not parsed_new_alerts:
        if total_candidates and CONFIG.get("ENABLE_ALERT_FILTERS", True):
            print(f"[*] No alerts matched the active filters ({total_candidates} checked).")
        else:
            print("[*] No new alerts to display.")
        return

    print(f"[!] Successfully processed {len(parsed_new_alerts)} active feeds.")
    if monitor_stop_event.is_set():
        return

    session = AlertSession()
    with active_ui_lock:
        active_ui_window = None

    audio_thread = threading.Thread(
        target=audio_alert_worker, args=(session, parsed_new_alerts), daemon=True
    )
    audio_thread.start()

    try:
        trigger_visual_alert(
            CONFIG["UI_TEMPLATE"], parsed_new_alerts, CONFIG["FLIP_INTERVAL_SEC"],
            lambda window: capture_ui_reference(session, window), CONFIG["TEST_MODE"],
            always_on_top=CONFIG.get("ALWAYS_ON_TOP", False),
        )
    finally:
        # Do not leave a destroyed window behind for the tray menu or a later
        # always-on-top toggle to touch.
        with active_ui_lock:
            if active_ui_window is session.get_window():
                active_ui_window = None

def set_always_on_top(enabled):
    enabled = bool(enabled)
    CONFIG["ALWAYS_ON_TOP"] = enabled

    settings = load_settings()
    settings["ALWAYS_ON_TOP"] = enabled
    save_settings(settings)

    with active_ui_lock:
        window_instance = active_ui_window
    if window_instance is not None:
        try:
            window_instance.after(0, lambda: window_instance.attributes("-topmost", enabled))
        except Exception as e:
            print(f"[-] Could not change always-on-top for the alert window: {e}")

    print(f"[*] Always on top {'enabled' if enabled else 'disabled'}.")

def main():
    global CONFIG, monitor_running
    if "--log-viewer" in sys.argv:
        run_log_viewer()
        return

    # The --tray flag is used by the console-free pythonw copy launched below.
    if "--tray" not in sys.argv:
        menu = SettingsMenuWindow()
        menu.mainloop()
        if not menu.confirmed_start: return

    CONFIG = load_settings()
    check_audio_file()

    # In tray mode, relaunch without a console so the original terminal window
    # closes instead of lingering in the taskbar.
    if (CONFIG.get("RUN_IN_BACKGROUND", False)
            and "--tray" not in sys.argv
            and has_attached_console()
            and tray_available()):
        if relaunch_in_tray_mode():
            return

    setup_logging()
    start_log_rotation()
    cleanup_scaled_alert_tone_files()
    print("=== FOSS Public Alert Server Monitor ===")

    tray_icon = None
    if CONFIG.get("RUN_IN_BACKGROUND", False):
        try:
            import pystray
            from PIL import Image

            icon_path = os.path.join(SCRIPT_DIR, "Logo.png")
            icon_image = Image.open(icon_path).convert("RGBA")

            def stop_monitor(icon, item):
                global monitor_running
                monitor_running = False
                monitor_stop_event.set()
                with active_ui_lock:
                    window_instance = active_ui_window
                if window_instance:
                    try:
                        window_instance.after(0, window_instance.destroy)
                    except Exception as e:
                        print(f"[-] Could not close the active alert window: {e}")
                hide_debug_window()
                icon.stop()

            def toggle_debug_log(icon, item):
                toggle_debug_window()

            def toggle_always_on_top(icon, item):
                set_always_on_top(not bool(CONFIG.get("ALWAYS_ON_TOP", False)))
                try:
                    icon.update_menu()
                except Exception:
                    pass

            tray_icon = pystray.Icon(
                "FPAS Alert Monitor",
                icon_image,
                "FPAS Alert Monitor",
                menu=pystray.Menu(
                    pystray.MenuItem("Show/Hide Debug Log", toggle_debug_log),
                    pystray.MenuItem(
                        "Always on Top", toggle_always_on_top,
                        checked=lambda item: bool(CONFIG.get("ALWAYS_ON_TOP", False))
                    ),
                    pystray.Menu.SEPARATOR,
                    pystray.MenuItem("Exit", stop_monitor)
                )
            )
            threading.Thread(target=tray_icon.run, daemon=True).start()
            print("[*] System tray icon active.")
        except Exception as e:
            print(f"[-] System tray unavailable: {e}")
            if "--tray" in sys.argv:
                show_error_dialog(f"System tray unavailable:\n{e}")
                return

    if CONFIG.get("TRANSLATE_TEXT_TO_ENGLISH") or CONFIG.get("TRANSLATE_TTS_TO_ENGLISH"):
        init_offline_translation("ja", "en")
    
    seen_alerts = {} if CONFIG["TEST_MODE"] else load_seen_alerts()
    bbox = calculate_bounding_box(CONFIG["HOME_LAT"], CONFIG["HOME_LON"], CONFIG["MONITOR_RADIUS_KM"])
    try:
        while monitor_running and not monitor_stop_event.is_set():
            check_for_alerts(bbox, seen_alerts)
            if CONFIG["TEST_MODE"]: break
            for _ in range(CONFIG["CHECK_INTERVAL_SEC"]):
                if not monitor_running or monitor_stop_event.is_set():
                    break
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n[*] Stopped by user command.")

if __name__ == "__main__":
    main()