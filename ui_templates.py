import os
import json
import math
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
from tkinter import filedialog
import subprocess
import tempfile
import webbrowser

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.json")
LOG_FILE = os.path.join(SCRIPT_DIR, "alert_monitor.log")
SEEN_ALERTS_FILE = os.path.join(SCRIPT_DIR, "seen_alerts.json")
ICON_ICO = os.path.join(SCRIPT_DIR, "Logo.ico")
ICON_PNG = os.path.join(SCRIPT_DIR, "Logo.png")
COORDINATES_URL = "https://www.gps-coordinates.net/"

TEMPLATE_ALIASES = {
    "US EAS": "Preset 1",
    "Canada Alert Ready": "Preset 1",
    "Japan J-ALERT": "Preset 2",
    "Japan J-Alert": "Preset 2",
}
VALID_TEMPLATES = ["Preset 1", "Preset 2", "Red", "Amber", "Gray", "Blue", "Black"]

def set_window_icon(window):
    if os.name == "nt" and os.path.isfile(ICON_ICO):
        window.iconbitmap(ICON_ICO)
    if os.path.isfile(ICON_PNG):
        window._icon_image = tk.PhotoImage(file=ICON_PNG)
        window.iconphoto(True, window._icon_image)

def apply_dark_titlebar(window):
    """Ask Windows to render the native title bar using its dark theme."""
    if os.name != "nt":
        return

    def apply():
        try:
            if not window.winfo_exists():
                return
            import ctypes
            window.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
            if not hwnd:
                hwnd = window.winfo_id()
            enabled = ctypes.c_int(1)
            # 20 is the modern attribute; 19 works on older Windows 10 builds.
            for attribute in (20, 19):
                result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
                )
                if result == 0:
                    break
        except Exception:
            pass

    try:
        window.after(30, apply)
    except Exception:
        pass

def normalize_template_name(name):
    name = TEMPLATE_ALIASES.get(name, name)
    return name if name in VALID_TEMPLATES else VALID_TEMPLATES[0]

DEFAULT_SETTINGS = {
    "HOME_LAT": 40.7128,
    "HOME_LON": -74.0060,
    "MONITOR_RADIUS_KM": 50.0,
    "CHECK_INTERVAL_SEC": 60,
    "UI_TEMPLATE": "Preset 1",
    "FLIP_INTERVAL_SEC": 7,
    "PLAY_ALERT_TONE": True,
    "ENABLE_TTS": True,
    "ALERT_TONE_PATH": "alert_tone.wav",
    "ALERT_TONE_VOLUME": 1.0,
    "DEFAULT_ESPEAK_LANG": "en",
    "TTS_VARIANT": "+m3",
    "TTS_PITCH": 50,
    "TTS_RATE": 160,
    "TTS_VOLUME": 1.0,
    "AUTO_CLOSE_SEC": 0,
    "TEST_MODE": False,
    "TEST_START_DELAY_SEC": 3,
    "TRANSLATE_TTS_TO_ENGLISH": False,
    "TRANSLATE_TEXT_TO_ENGLISH": False,
    "RUN_IN_BACKGROUND": False,
    "ALWAYS_ON_TOP": False,
    "MIN_ALERT_SEVERITY": "Unknown",
    "MAX_ALERT_SEVERITY": "Extreme",
    "ENABLE_ALERT_FILTERS": True,
    "ALERT_KEYWORDS": ""
}

def atomic_write_json(path, data):
    """Write JSON through a temporary file so a crash cannot truncate the original."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    file_descriptor, temp_path = tempfile.mkstemp(
        prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=4)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise

INTEGER_SETTINGS = {
    "CHECK_INTERVAL_SEC", "FLIP_INTERVAL_SEC", "TTS_PITCH", "TTS_RATE",
    "AUTO_CLOSE_SEC", "TEST_START_DELAY_SEC",
}
FLOAT_SETTINGS = {
    "HOME_LAT", "HOME_LON", "MONITOR_RADIUS_KM",
    "ALERT_TONE_VOLUME", "TTS_VOLUME",
}

# key: (minimum, maximum, label). Maximum None means "minimum only".
SETTING_LIMITS = {
    "HOME_LAT": (-90.0, 90.0, "Latitude"),
    "HOME_LON": (-180.0, 180.0, "Longitude"),
    "MONITOR_RADIUS_KM": (0.1, None, "Radius"),
    "CHECK_INTERVAL_SEC": (1, None, "Check delay"),
    "FLIP_INTERVAL_SEC": (1, None, "Rotation interval"),
    "AUTO_CLOSE_SEC": (0, None, "Auto close delay"),
    "TEST_START_DELAY_SEC": (0, None, "Test start delay"),
    "TTS_PITCH": (0, 99, "TTS pitch"),
    "TTS_RATE": (80, 450, "TTS rate"),
    "ALERT_TONE_VOLUME": (0.0, 1.0, "Alert tone volume"),
    "TTS_VOLUME": (0.0, 1.0, "TTS volume"),
}

def _coerce_numeric_setting(key, value, default):
    """Normalize hand-edited or legacy numeric values so Tk timers get integers."""
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(numeric):
        return default
    if key in FLOAT_SETTINGS:
        return numeric
    return int(numeric)

def _clamp_numeric_setting(key, value):
    """Keep hand-edited settings inside the ranges the app can handle safely."""
    limits = SETTING_LIMITS.get(key)
    if limits is None:
        return value
    minimum, maximum, _ = limits
    if value < minimum:
        value = minimum
    if maximum is not None and value > maximum:
        value = maximum
    return value

def validate_settings(settings):
    """Return human-readable range problems for the current settings."""
    problems = []
    for key, (minimum, maximum, label) in SETTING_LIMITS.items():
        try:
            value = float(settings.get(key))
        except (TypeError, ValueError, OverflowError):
            problems.append(f"{label} must be a number.")
            continue
        if not math.isfinite(value):
            problems.append(f"{label} must be a finite number.")
        elif value < minimum:
            problems.append(f"{label} must be at least {minimum:g}.")
        elif maximum is not None and value > maximum:
            problems.append(f"{label} must be between {minimum:g} and {maximum:g}.")
    return problems

def load_settings():
    if not os.path.exists(SETTINGS_FILE):
        return dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8-sig") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            raise ValueError("settings file must contain a JSON object")
        for k, v in DEFAULT_SETTINGS.items():
            if k not in loaded:
                loaded[k] = v
        for key in INTEGER_SETTINGS:
            loaded[key] = _coerce_numeric_setting(key, loaded.get(key), DEFAULT_SETTINGS[key])
        for key in FLOAT_SETTINGS:
            loaded[key] = _coerce_numeric_setting(key, loaded.get(key), DEFAULT_SETTINGS[key])
        for key in SETTING_LIMITS:
            if key in loaded:
                loaded[key] = _clamp_numeric_setting(key, loaded[key])
        loaded["UI_TEMPLATE"] = normalize_template_name(loaded.get("UI_TEMPLATE"))
        return loaded
    except Exception as e:
        backup_path = f"{SETTINGS_FILE}.corrupt"
        print(f"[-] Could not read the settings file: {e}")
        try:
            os.replace(SETTINGS_FILE, backup_path)
            print(f"[-] The unreadable settings file was moved to {backup_path}.")
        except OSError:
            pass
        return dict(DEFAULT_SETTINGS)

def save_settings(settings_dict):
    try:
        atomic_write_json(SETTINGS_FILE, settings_dict)
    except Exception as e:
        print(f"[-] Error writing configuration file: {e}")

class SettingsMenuWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.title("FOSSWARN Alert Monitor - Configuration Setup")

        # Fit the window to the available screen space on small laptop displays.
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        win_w = min(600, max(380, screen_w - 80))
        win_h = min(820, max(300, screen_h - 100))
        pos_x = max(0, (screen_w - win_w) // 2)
        pos_y = max(0, (screen_h - win_h) // 2 - 20)
        self.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        self.minsize(380, 300)
        self.resizable(True, True)
        self.confirmed_start = False
        
        self.settings = load_settings()
        self.configure(bg="#18181c")
        self.style = ttk.Style()
        self.style.theme_use("clam")
        
        self.style.configure(".", background="#18181c", foreground="#e3e3e6")
        self.style.configure("TLabel", background="#18181c", foreground="#e3e3e6", font=("Arial", 10))
        self.style.configure("TLabelframe", background="#18181c", foreground="#a1a1a8", bordercolor="#2d2d34")
        self.style.configure("TLabelframe.Label", background="#18181c", foreground="#a1a1a8", font=("Arial", 9, "bold"))
        self.style.configure("TCheckbutton", background="#18181c", foreground="#e3e3e6")
        self.style.map("TCheckbutton", background=[("active", "#18181c")], foreground=[("active", "#e3e3e6")])
        self.style.configure("TEntry", fieldbackground="#252529", foreground="#ffffff", bordercolor="#2d2d34", insertcolor="#ffffff")
        self.style.configure("TCombobox", fieldbackground="#252529", background="#252529", foreground="#ffffff", arrowcolor="#ffffff", bordercolor="#2d2d34")
        self.style.map("TCombobox", fieldbackground=[("readonly", "#252529")], foreground=[("readonly", "#ffffff")])
        self.style.configure("TButton", background="#2d2d34", foreground="#ffffff", bordercolor="#3f3f46", font=("Arial", 10, "bold"))
        self.style.configure("TScale", background="#18181c", troughcolor="#2d2d34")
        self.style.configure("TSeparator", background="#2d2d34")
        
        self._build_ui()
        apply_dark_titlebar(self)

    def _build_ui(self):
        main_frame = ttk.Frame(self, padding="15")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Footer packed first so the start button stays clamped to the bottom
        # of the window no matter how small the window is resized.
        footer_frame = ttk.Frame(main_frame)
        footer_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        btn_start = ttk.Button(footer_frame, text="Initialize Alert Stream Monitor", command=self._on_confirm)
        btn_start.pack(fill=tk.X, ipady=8)

        # Everything else lives in a scrollable body that fills the remaining space.
        body_frame = ttk.Frame(main_frame)
        body_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.scroll_canvas = tk.Canvas(body_frame, bg="#18181c", highlightthickness=0)
        self.scroll_scrollbar = ttk.Scrollbar(body_frame, orient="vertical", command=self.scroll_canvas.yview)
        self.scroll_canvas.configure(yscrollcommand=self.scroll_scrollbar.set)

        self.scroll_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.scroll_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scroll_content = ttk.Frame(self.scroll_canvas)
        self.scroll_content = scroll_content
        self._scroll_window_id = self.scroll_canvas.create_window((0, 0), window=scroll_content, anchor="nw")

        scroll_content.bind("<Configure>", self._on_scroll_content_configure)
        self.scroll_canvas.bind("<Configure>", self._on_scroll_canvas_configure)
        self.bind("<MouseWheel>", self._on_config_mousewheel)
        self.bind("<Button-4>", self._on_config_mousewheel)
        self.bind("<Button-5>", self._on_config_mousewheel)

        title_lbl = ttk.Label(scroll_content, text="FOSSWARN Alert Monitor Setup", font=("Arial", 14, "bold"), foreground="#ffffff")
        title_lbl.pack(pady=(0, 10))
        
        coord_frame = ttk.LabelFrame(scroll_content, text=" Target Base Location Coordinates ", padding="10")
        coord_frame.pack(fill=tk.X, pady=4)
        
        ttk.Label(coord_frame, text="Latitude:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_lat = ttk.Entry(coord_frame, width=12)
        self.ent_lat.insert(0, str(self.settings["HOME_LAT"]))
        self.ent_lat.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(coord_frame, text="Longitude:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_lon = ttk.Entry(coord_frame, width=12)
        self.ent_lon.insert(0, str(self.settings["HOME_LON"]))
        self.ent_lon.grid(row=0, column=3, padx=5, pady=4)

        ttk.Label(coord_frame, text="Radius (KM):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_radius = ttk.Entry(coord_frame, width=10)
        self.ent_radius.insert(0, str(self.settings["MONITOR_RADIUS_KM"]))
        self.ent_radius.grid(row=1, column=1, padx=5, pady=4)

        ttk.Button(coord_frame, text="Find Coordinates", command=self._open_coordinate_finder).grid(
            row=1, column=2, columnspan=2, sticky="ew", padx=5, pady=4
        )
        ttk.Label(
            coord_frame, text="Recommended radius: 1 km - 1.5 km",
            font=("Arial", 8), foreground="#8a8a92"
        ).grid(row=2, column=0, columnspan=4, sticky=tk.W, padx=5, pady=(0, 2))
        
        ui_frame = ttk.LabelFrame(scroll_content, text=" Interface Presentation Options ", padding="10")
        ui_frame.pack(fill=tk.X, pady=4)
        
        ttk.Label(ui_frame, text="Theme Template:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_template = ttk.Combobox(ui_frame, values=VALID_TEMPLATES, width=20, state="readonly")
        self.combo_template.set(self.settings["UI_TEMPLATE"])
        self.combo_template.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Rotation (s):").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_flip = ttk.Entry(ui_frame, width=8)
        self.ent_flip.insert(0, str(self.settings["FLIP_INTERVAL_SEC"]))
        self.ent_flip.grid(row=0, column=3, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Auto Close (s):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_close = ttk.Entry(ui_frame, width=8)
        self.ent_close.insert(0, str(self.settings["AUTO_CLOSE_SEC"]))
        self.ent_close.grid(row=1, column=1, padx=5, pady=4)

        ttk.Label(ui_frame, text="Check Delay (s):").grid(row=1, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_interval = ttk.Entry(ui_frame, width=8)
        self.ent_interval.insert(0, str(self.settings["CHECK_INTERVAL_SEC"]))
        self.ent_interval.grid(row=1, column=3, padx=5, pady=4)

        self.var_topmost = tk.BooleanVar(value=bool(self.settings.get("ALWAYS_ON_TOP", False)))
        ttk.Checkbutton(
            ui_frame, text="Always Keep Alert Window On Top", variable=self.var_topmost
        ).grid(row=2, column=0, columnspan=4, sticky=tk.W, padx=5, pady=(4, 2))
        ttk.Label(
            ui_frame, text="Auto Close: 0 keeps the alert window open until dismissed.",
            font=("Arial", 8), foreground="#8a8a92"
        ).grid(row=3, column=0, columnspan=4, sticky=tk.W, padx=5, pady=(0, 2))
        
        audio_frame = ttk.LabelFrame(scroll_content, text=" Audio Tone & Direct eSpeak NG Configuration ", padding="10")
        audio_frame.pack(fill=tk.X, pady=4)
        audio_frame.columnconfigure(1, weight=1)
        audio_frame.columnconfigure(2, weight=1)
        
        self.var_tone = tk.BooleanVar(value=self.settings["PLAY_ALERT_TONE"])
        ttk.Checkbutton(audio_frame, text="Play Notification Siren Chime", variable=self.var_tone).grid(row=0, column=0, columnspan=2, sticky=tk.W, padx=5, pady=2)
        
        self.var_tts = tk.BooleanVar(value=self.settings.get("ENABLE_TTS", True))
        ttk.Checkbutton(audio_frame, text="Enable Speech Output Pipeline", variable=self.var_tts).grid(row=0, column=2, columnspan=2, sticky=tk.W, padx=5, pady=2)

        ttk.Label(audio_frame, text="Siren Path:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_tone_path = ttk.Entry(audio_frame, width=16)
        self.ent_tone_path.insert(0, self.settings["ALERT_TONE_PATH"])
        self.ent_tone_path.grid(row=1, column=1, columnspan=2, sticky="ew", padx=5, pady=4)
        ttk.Button(audio_frame, text="Browse...", command=self._browse_alert_tone).grid(row=1, column=3, sticky="ew", padx=5, pady=4)

        ttk.Label(audio_frame, text="Default Voice:").grid(row=2, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_voice = ttk.Combobox(audio_frame, values=["en (English)", "ja (Japanese)", "uk (Ukrainian)", "es (Spanish)", "de (German)", "fr (French)"], width=16, state="readonly")
        self.combo_voice.grid(row=2, column=1, padx=5, pady=4)
        
        saved_lang = self.settings.get("DEFAULT_ESPEAK_LANG", "en")
        matched = False
        for val in self.combo_voice["values"]:
            if val.startswith(saved_lang):
                self.combo_voice.set(val)
                matched = True
                break
        if not matched: self.combo_voice.current(0)
        
        ttk.Label(audio_frame, text="Voice Variant:").grid(row=2, column=2, sticky=tk.W, padx=5, pady=4)
        self.combo_variant = ttk.Combobox(audio_frame, values=["+m1 (Male 1)", "+m3 (Male 3)", "+m7 (Male 7)", "+f1 (Female 1)", "+f2 (Female 2)"], width=16, state="readonly")
        self.combo_variant.set(self.settings.get("TTS_VARIANT", "+m3"))
        self.combo_variant.grid(row=2, column=3, padx=5, pady=4)

        ttk.Label(audio_frame, text="Engine Pitch (1-99):").grid(row=3, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_pitch = ttk.Entry(audio_frame, width=10)
        self.ent_pitch.insert(0, str(self.settings.get("TTS_PITCH", 50)))
        self.ent_pitch.grid(row=3, column=1, padx=5, pady=4)

        ttk.Label(audio_frame, text="Speech Rate:").grid(row=3, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_rate = ttk.Entry(audio_frame, width=10)
        self.ent_rate.insert(0, str(self.settings["TTS_RATE"]))
        self.ent_rate.grid(row=3, column=3, padx=5, pady=4)

        ttk.Label(audio_frame, text="eSpeak Volume:").grid(row=4, column=0, sticky=tk.W, padx=5, pady=4)
        self.var_tts_volume = tk.DoubleVar(value=max(0.0, min(1.0, float(self.settings.get("TTS_VOLUME", 1.0)))) * 100.0)
        self.lbl_tts_volume = ttk.Label(audio_frame, text=f"{self.var_tts_volume.get():.0f}%", width=5)
        self.lbl_tts_volume.grid(row=4, column=3, sticky=tk.E, padx=5)
        self.var_tts_volume.trace_add("write", lambda *_: self._update_volume_label(self.lbl_tts_volume, self.var_tts_volume))
        ttk.Scale(
            audio_frame, from_=0, to=100, orient=tk.HORIZONTAL, variable=self.var_tts_volume
        ).grid(row=4, column=1, columnspan=2, sticky="ew", padx=5, pady=4)

        ttk.Label(audio_frame, text="Alert Tone Volume:").grid(row=5, column=0, sticky=tk.W, padx=5, pady=4)
        self.var_tone_volume = tk.DoubleVar(value=max(0.0, min(1.0, float(self.settings.get("ALERT_TONE_VOLUME", 1.0)))) * 100.0)
        self.lbl_tone_volume = ttk.Label(audio_frame, text=f"{self.var_tone_volume.get():.0f}%", width=5)
        self.lbl_tone_volume.grid(row=5, column=3, sticky=tk.E, padx=5)
        self.var_tone_volume.trace_add("write", lambda *_: self._update_volume_label(self.lbl_tone_volume, self.var_tone_volume))
        ttk.Scale(
            audio_frame, from_=0, to=100, orient=tk.HORIZONTAL, variable=self.var_tone_volume
        ).grid(row=5, column=1, columnspan=2, sticky="ew", padx=5, pady=4)

        self.var_translate_tts = tk.BooleanVar(value=self.settings.get("TRANSLATE_TTS_TO_ENGLISH", False))
        ttk.Checkbutton(audio_frame, text="Translate All Alert TTS to English", variable=self.var_translate_tts).grid(row=6, column=0, columnspan=2, sticky=tk.W, padx=5, pady=2)

        self.var_translate_text = tk.BooleanVar(value=self.settings.get("TRANSLATE_TEXT_TO_ENGLISH", False))
        ttk.Checkbutton(audio_frame, text="Translate All Alert Text to English", variable=self.var_translate_text).grid(row=6, column=2, columnspan=2, sticky=tk.W, padx=5, pady=2)

        audio_buttons = ttk.Frame(audio_frame)
        audio_buttons.grid(row=7, column=0, columnspan=4, sticky="ew", padx=5, pady=(8, 2))
        audio_buttons.columnconfigure(0, weight=1)
        audio_buttons.columnconfigure(1, weight=1)
        ttk.Button(
            audio_buttons, text="🔊 Test Audio Tuning", command=self._preview_voice_configuration
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        ttk.Button(
            audio_buttons, text="🔔 Test Alert Tone", command=self._preview_alert_tone
        ).grid(row=0, column=1, sticky="ew", padx=(4, 0))

        filter_frame = ttk.LabelFrame(scroll_content, text=" Popup Alert Filters ", padding="10")
        filter_frame.pack(fill=tk.X, pady=4)

        severity_names = ["Unknown", "Minor", "Moderate", "Severe", "Extreme"]
        self.var_filters = tk.BooleanVar(value=bool(self.settings.get("ENABLE_ALERT_FILTERS", True)))
        ttk.Checkbutton(
            filter_frame, text="Enable Alert Filters", variable=self.var_filters,
            command=self._update_filter_controls
        ).grid(row=0, column=0, columnspan=4, sticky=tk.W, padx=5, pady=(2, 6))

        ttk.Label(filter_frame, text="Minimum Severity:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_min_severity = ttk.Combobox(filter_frame, values=severity_names, width=12, state="readonly")
        self.combo_min_severity.set(self.settings.get("MIN_ALERT_SEVERITY", "Unknown"))
        self.combo_min_severity.grid(row=1, column=1, padx=5, pady=4)

        ttk.Label(filter_frame, text="Maximum Severity:").grid(row=1, column=2, sticky=tk.W, padx=5, pady=4)
        self.combo_max_severity = ttk.Combobox(filter_frame, values=severity_names, width=12, state="readonly")
        self.combo_max_severity.set(self.settings.get("MAX_ALERT_SEVERITY", "Extreme"))
        self.combo_max_severity.grid(row=1, column=3, padx=5, pady=4)

        ttk.Label(filter_frame, text="Title / Description / Location Keywords:").grid(row=2, column=0, columnspan=2, sticky=tk.W, padx=5, pady=(6, 2))
        self.ent_keywords = ttk.Entry(filter_frame, width=54)
        self.ent_keywords.insert(0, self.settings.get("ALERT_KEYWORDS", ""))
        self.ent_keywords.grid(row=3, column=0, columnspan=4, sticky="ew", padx=5, pady=4)
        self._update_filter_controls()

        maintenance_frame = ttk.LabelFrame(scroll_content, text=" Maintenance ", padding="10")
        maintenance_frame.pack(fill=tk.X, pady=4)
        ttk.Label(
            maintenance_frame,
            text="Clears alert_monitor.log and seen_alerts.json. Use this to remove history and reset the debug log."
        ).pack(anchor=tk.W, padx=5)
        ttk.Button(
            maintenance_frame, text="Clear Log and Alert History",
            command=self._clear_data_files
        ).pack(fill=tk.X, padx=5, pady=(6, 2))
        
        debug_frame = ttk.Frame(scroll_content, padding="5")
        debug_frame.pack(fill=tk.X, pady=4)
        
        self.var_test = tk.BooleanVar(value=self.settings["TEST_MODE"])
        ttk.Checkbutton(debug_frame, text="Enable Test Mode (Simulate Hazards On Launch)", variable=self.var_test).pack(side=tk.LEFT, anchor=tk.W)

        self.var_background = tk.BooleanVar(value=self.settings.get("RUN_IN_BACKGROUND", False))
        ttk.Checkbutton(debug_frame, text="Run in Background (System Tray)", variable=self.var_background).pack(side=tk.RIGHT, anchor=tk.E)

        for combo in (
            self.combo_template, self.combo_voice, self.combo_variant,
            self.combo_min_severity, self.combo_max_severity
        ):
            self._bind_combobox_wheel(combo)

    def _on_scroll_content_configure(self, event=None):
        self.scroll_canvas.configure(scrollregion=self.scroll_canvas.bbox("all"))

    def _on_scroll_canvas_configure(self, event):
        # Keep the scrollable content the same width as the visible canvas.
        self.scroll_canvas.itemconfig(self._scroll_window_id, width=event.width)

    def _bind_combobox_wheel(self, combobox):
        # Prevent the value from changing while the user scrolls the page.
        def forward_wheel(event):
            self._on_config_mousewheel(event)
            return "break"

        combobox.bind("<MouseWheel>", forward_wheel)
        combobox.bind("<Button-4>", forward_wheel)
        combobox.bind("<Button-5>", forward_wheel)

    def _on_config_mousewheel(self, event):
        delta = getattr(event, "delta", 0)
        if not delta:
            if getattr(event, "num", None) == 4:
                delta = 120
            elif getattr(event, "num", None) == 5:
                delta = -120
        if not delta:
            return "break"

        # Only scroll when the pointer is inside the scrollable body.
        widget = self.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if widget is self.scroll_canvas:
                steps = int(-delta / 120)
                if steps == 0:
                    steps = -1 if delta > 0 else 1
                self.scroll_canvas.yview_scroll(steps, "units")
                return "break"
            widget = getattr(widget, "master", None)
        return "break"

    def _update_volume_label(self, label, variable):
        try:
            label.config(text=f"{float(variable.get()):.0f}%")
        except Exception:
            pass

    def _open_coordinate_finder(self):
        try:
            webbrowser.open(COORDINATES_URL)
        except Exception as e:
            messagebox.showwarning("Could Not Open Browser", f"Could not open {COORDINATES_URL}:\n{e}", parent=self)

    def _browse_alert_tone(self):
        current = self.ent_tone_path.get().strip()
        initial = current if os.path.isabs(current) else os.path.join(SCRIPT_DIR, current)
        initial_dir = os.path.dirname(initial) if initial else SCRIPT_DIR
        if not os.path.isdir(initial_dir):
            initial_dir = SCRIPT_DIR
        selected = filedialog.askopenfilename(
            parent=self,
            title="Select Alert Tone",
            initialdir=initial_dir,
            filetypes=[
                ("Audio files", "*.wav *.mp3 *.ogg"),
                ("WAV audio files", "*.wav"),
                ("MP3 audio files", "*.mp3"),
                ("OGG audio files", "*.ogg"),
                ("All files", "*.*"),
            ],
        )
        if not selected:
            return
        selected = os.path.abspath(selected)
        # Keep the setting portable when the tone lives beside the script.
        value = os.path.basename(selected) if os.path.dirname(selected) == SCRIPT_DIR else selected
        self.ent_tone_path.delete(0, tk.END)
        self.ent_tone_path.insert(0, value)

    def _update_filter_controls(self):
        enabled = self.var_filters.get()
        combo_state = "readonly" if enabled else "disabled"
        self.combo_min_severity.configure(state=combo_state)
        self.combo_max_severity.configure(state=combo_state)
        self.ent_keywords.configure(state=tk.NORMAL if enabled else tk.DISABLED)

    def _clear_data_files(self):
        if not messagebox.askyesno(
            "Clear Log and Alert History",
            "Delete alert_monitor.log and seen_alerts.json?\n\nThis cannot be undone.",
            parent=self,
        ):
            return

        errors = []
        for path in (LOG_FILE, SEEN_ALERTS_FILE):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError as e:
                errors.append(f"{os.path.basename(path)}: {e}")

        if errors:
            messagebox.showerror("Clear Failed", "\n".join(errors), parent=self)
        else:
            messagebox.showinfo("Cleared", "The log and alert history have been cleared.", parent=self)

    def _preview_voice_configuration(self):
        try:
            rate = int(self.ent_rate.get())
            volume = int(float(self.var_tts_volume.get()))
            pitch = int(self.ent_pitch.get())
            variant = self.combo_variant.get().split(" ")[0].strip()
            
            selected_voice = self.combo_voice.get().split(" ")[0].strip()
            voice_tag = "ja" if selected_voice in ["ja", "jp"] else selected_voice

            if voice_tag == "ja":
                test_script = "This is a direct text to speech translation system test loop."
                current_voice = f"en{variant}"
            elif voice_tag == "uk":
                test_script = "Це тест двигуна мовлення." 
                current_voice = f"uk{variant}"
            else:
                test_script = "This is a text to speech engine test."
                current_voice = f"{voice_tag}{variant}"

            espeak_executable = "espeak-ng"
            common_windows_paths = [
                r"C:\Program Files\eSpeak NG\espeak-ng.exe",
                r"C:\Program Files (x86)\eSpeak NG\espeak-ng.exe"
            ]
            for path in common_windows_paths:
                if os.path.exists(path):
                    espeak_executable = path
                    break

            cmd = [
                espeak_executable,
                "-v", current_voice,
                "-s", str(rate),
                "-p", str(pitch),
                "-a", str(volume),
                test_script
            ]
            subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            
        except Exception as e:
            messagebox.showwarning("Audio Preview Error", f"Could not test audio: {e}")
        
    def _preview_alert_tone(self):
        tone_path = self.ent_tone_path.get().strip()
        if not tone_path:
            messagebox.showwarning("Alert Tone", "Choose a WAV, MP3, or OGG file for the alert tone first.", parent=self)
            return
        if not os.path.isabs(tone_path):
            tone_path = os.path.join(SCRIPT_DIR, tone_path)
        if not os.path.isfile(tone_path):
            messagebox.showwarning("Alert Tone", f"Alert tone file not found:\n{tone_path}", parent=self)
            return

        try:
            import sys
            monitor = sys.modules.get("alert_monitor") or sys.modules.get("__main__")
            if monitor is None or not hasattr(monitor, "play_sound"):
                try:
                    import alert_monitor as monitor
                except Exception:
                    monitor = None

            volume = max(0.0, min(1.0, float(self.var_tone_volume.get()) / 100.0))
            if monitor is None or not hasattr(monitor, "play_sound"):
                messagebox.showwarning(
                    "Alert Tone Error",
                    "The audio engine is unavailable, so the alert tone cannot be previewed.",
                    parent=self,
                )
                return

            # Pass the slider value directly instead of changing the live config.
            monitor.play_sound(tone_path, async_mode=True, volume=volume)
        except Exception as e:
            messagebox.showwarning("Alert Tone Error", f"Could not test alert tone: {e}", parent=self)

    def _on_confirm(self):
        try:
            lat = float(self.ent_lat.get())
            lon = float(self.ent_lon.get())
            radius_km = float(self.ent_radius.get())
            check_interval = int(self.ent_interval.get())
            flip_interval = int(self.ent_flip.get())
            auto_close_sec = int(self.ent_close.get())
            pitch = int(self.ent_pitch.get())
            rate = int(self.ent_rate.get())
            tone_volume = float(self.var_tone_volume.get()) / 100.0
            tts_volume = float(self.var_tts_volume.get()) / 100.0
        except (TypeError, ValueError):
            messagebox.showerror(
                "Validation Error",
                "Please enter valid numbers for latitude, longitude, radius, delays, pitch, and rate.",
            )
            return

        self.settings["HOME_LAT"] = lat
        self.settings["HOME_LON"] = lon
        self.settings["MONITOR_RADIUS_KM"] = radius_km
        self.settings["CHECK_INTERVAL_SEC"] = check_interval
        self.settings["UI_TEMPLATE"] = normalize_template_name(self.combo_template.get())
        self.settings["FLIP_INTERVAL_SEC"] = flip_interval
        self.settings["AUTO_CLOSE_SEC"] = auto_close_sec
        self.settings["PLAY_ALERT_TONE"] = self.var_tone.get()
        self.settings["ENABLE_TTS"] = self.var_tts.get()
        self.settings["ALERT_TONE_PATH"] = self.ent_tone_path.get().strip()
        self.settings["ALERT_TONE_VOLUME"] = tone_volume
        self.settings["TEST_MODE"] = self.var_test.get()
        self.settings["RUN_IN_BACKGROUND"] = self.var_background.get()
        self.settings["ALWAYS_ON_TOP"] = self.var_topmost.get()
        self.settings["TRANSLATE_TTS_TO_ENGLISH"] = self.var_translate_tts.get()
        self.settings["TRANSLATE_TEXT_TO_ENGLISH"] = self.var_translate_text.get()
        self.settings["ENABLE_ALERT_FILTERS"] = self.var_filters.get()
        self.settings["MIN_ALERT_SEVERITY"] = self.combo_min_severity.get()
        self.settings["MAX_ALERT_SEVERITY"] = self.combo_max_severity.get()
        self.settings["ALERT_KEYWORDS"] = self.ent_keywords.get().strip()

        self.settings["TTS_VARIANT"] = self.combo_variant.get().split(" ")[0].strip()
        self.settings["TTS_PITCH"] = pitch
        self.settings["TTS_RATE"] = rate
        self.settings["TTS_VOLUME"] = tts_volume

        selected_str = self.combo_voice.get()
        self.settings["DEFAULT_ESPEAK_LANG"] = selected_str.split(" ")[0].strip()

        problems = validate_settings(self.settings)
        if problems:
            messagebox.showerror("Validation Error", "\n".join(problems))
            return

        save_settings(self.settings)
        self.confirmed_start = True
        self.destroy()

class ResizableScrollableAlertWindow(tk.Tk):
    def __init__(self, theme_name, alerts_list, rotation_sec, test_mode=False,
                 always_on_top=False):
        super().__init__()
        set_window_icon(self)
        self.title("Emergency Alert System")
        self.geometry("800x580")
        self.minsize(550, 420)
        if always_on_top:
            self.attributes("-topmost", True)
        
        self.alerts = alerts_list
        try:
            self.base_rotation_ms = int(float(rotation_sec) * 1000)
        except (TypeError, ValueError):
            self.base_rotation_ms = 7000
        if self.base_rotation_ms <= 0:
            self.base_rotation_ms = 7000
        self.current_idx = 0
        self.auto_close_job = None
        self.rotation_timer_id = None
        self.test_mode = test_mode
        
        themes = {
            "Preset 1": {"bg": "#4a0000", "panel": "#1a0000", "header": "#ffffff", "text": "#ffffff", "accent": "#ffcc00", "banner": "ALERT READY / EN ALERTE", "font": "Arial"},
            "Preset 2": {"bg": "#002b49", "panel": "#001f35", "header": "#ff3b30", "text": "#ffffff", "accent": "#4cd964", "banner": "J-ALERT (全国瞬時警報システム)", "font": "MS Gothic"},
            "Red":      {"bg": "#2b0404", "panel": "#520808", "header": "#ff4d4d", "text": "#ffffff", "accent": "#ffb3b3", "banner": "EMERGENCY ALERT", "font": "Arial"},
            "Amber":    {"bg": "#1c1202", "panel": "#382303", "header": "#ff9d00", "text": "#fcedd7", "accent": "#ffd494", "banner": "WARNING PROTOCOL", "font": "Arial"},
            "Gray":     {"bg": "#121314", "panel": "#242629", "header": "#cfd2d6", "text": "#ffffff", "accent": "#a1a6ab", "banner": "INCIDENT UPDATE", "font": "Arial"},
            "Blue":     {"bg": "#051329", "panel": "#0b264f", "header": "#3399ff", "text": "#ffffff", "accent": "#99ccff", "banner": "WEATHER SERVICE", "font": "Arial"},
            "Black":    {"bg": "#000000", "panel": "#121212", "header": "#ffffff", "text": "#ffffff", "accent": "#e0e0e0", "banner": "REPORTING AGENCY", "font": "Arial"}
        }
        theme_name = normalize_template_name(theme_name)
        self.colors = themes.get(theme_name, themes["Preset 1"])
        self.font_family = self.colors["font"]
        
        self.configure(bg=self.colors["bg"])
        self._setup_dynamic_ui()
        self.display_current_alert()
        apply_dark_titlebar(self)
        
        if len(self.alerts) > 1:
            self._schedule_next_rotation(self.base_rotation_ms)

    def _setup_dynamic_ui(self):
        self.header_panel = tk.Frame(self, bg=self.colors["panel"], bd=2, relief=tk.RAISED)
        self.header_panel.pack(fill=tk.X, side=tk.TOP, padx=10, pady=(10, 5))
        
        if len(self.alerts) > 1:
            nav_container = tk.Frame(self.header_panel, bg=self.colors["panel"])
            nav_container.pack(side=tk.RIGHT, padx=15, fill=tk.Y)
            
            btn_prev = tk.Button(
                nav_container, text="◀", font=(self.font_family, 12, "bold"),
                fg=self.colors["text"], bg=self.colors["bg"], activebackground=self.colors["header"],
                activeforeground=self.colors["bg"], relief=tk.GROOVE, bd=2, width=4,
                command=lambda: self._navigate_alert(-1)
            )
            btn_prev.pack(side=tk.LEFT, padx=3, pady=8)
            
            btn_next = tk.Button(
                nav_container, text="▶", font=(self.font_family, 12, "bold"),
                fg=self.colors["text"], bg=self.colors["bg"], activebackground=self.colors["header"],
                activeforeground=self.colors["bg"], relief=tk.GROOVE, bd=2, width=4,
                command=lambda: self._navigate_alert(1)
            )
            btn_next.pack(side=tk.LEFT, padx=3, pady=8)
            
        text_container = tk.Frame(self.header_panel, bg=self.colors["panel"])
        text_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        self.lbl_banner = tk.Label(text_container, text=self.colors["banner"], font=(self.font_family, 16, "bold"), fg=self.colors["header"], bg=self.colors["panel"])
        self.lbl_banner.pack(anchor="w", pady=(6, 0))
        
        self.lbl_index = tk.Label(text_container, text="Alert 1 of 1", font=(self.font_family, 10, "bold"), fg=self.colors["accent"], bg=self.colors["panel"])
        self.lbl_index.pack(anchor="w", pady=(0, 6))

        if self.test_mode:
            self.lbl_test = tk.Label(text_container, text="TEST MODE ACTIVE", font=(self.font_family, 10, "bold"), fg="#000000", bg="#ffcc00")
            self.lbl_test.pack(anchor="w", pady=(0, 6))

        self.outer_container = tk.Frame(self, bg=self.colors["bg"])
        self.outer_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.canvas = tk.Canvas(self.outer_container, bg=self.colors["bg"], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self.outer_container, orient="vertical", command=self.canvas.yview)
        
        self.scroll_content_frame = tk.Frame(self.canvas, bg=self.colors["bg"])
        self.canvas_window_id = self.canvas.create_window((0, 0), window=self.scroll_content_frame, anchor="nw")
        
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.scroll_content_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_mousewheel)
        self.canvas.bind_all("<Button-5>", self._on_mousewheel)

        self.lbl_event = tk.Label(self.scroll_content_frame, text="HAZARD WARNING", font=(self.font_family, 20, "bold"), fg=self.colors["header"], bg=self.colors["bg"], justify=tk.LEFT)
        self.lbl_event.pack(anchor="w", pady=(5, 2))
        
        # Severity Metric Badge Element Hook
        self.lbl_severity = tk.Label(self.scroll_content_frame, text="SEVERITY: UNKNOWN", font=(self.font_family, 11, "bold"), fg=self.colors["accent"], bg=self.colors["bg"], justify=tk.LEFT)
        self.lbl_severity.pack(anchor="w", pady=(0, 2))
        
        self.lbl_location = tk.Label(self.scroll_content_frame, text="Location: Boundary Scan...", font=(self.font_family, 12, "bold"), fg=self.colors["accent"], bg=self.colors["bg"], justify=tk.LEFT)
        self.lbl_location.pack(anchor="w", pady=2)
        
        self.lbl_time = tk.Label(self.scroll_content_frame, text="Active Timeline", font=(self.font_family, 10, "italic"), fg=self.colors["text"], bg=self.colors["bg"], justify=tk.LEFT)
        self.lbl_time.pack(anchor="w", pady=(0, 10))
        
        self.lbl_desc_title = tk.Label(self.scroll_content_frame, text="DETAILS & SUMMARY INFO:", font=(self.font_family, 11, "bold"), fg=self.colors["accent"], bg=self.colors["bg"])
        self.lbl_desc_title.pack(anchor="w", pady=(5, 0))
        
        self.lbl_desc = tk.Label(self.scroll_content_frame, text="", font=(self.font_family, 12), fg=self.colors["text"], bg=self.colors["bg"], justify=tk.LEFT, anchor="w")
        self.lbl_desc.pack(fill=tk.X, anchor="w", pady=(0, 10))
        
        self.lbl_inst_title = tk.Label(self.scroll_content_frame, text="TACTICAL SAFETY INSTRUCTIONS:", font=(self.font_family, 11, "bold"), fg=self.colors["header"], bg=self.colors["bg"])
        self.lbl_inst_title.pack(anchor="w", pady=(5, 0))
        
        self.lbl_inst = tk.Label(self.scroll_content_frame, text="", font=(self.font_family, 12, "bold"), fg=self.colors["text"], bg=self.colors["bg"], justify=tk.LEFT, anchor="w")
        self.lbl_inst.pack(fill=tk.X, anchor="w", pady=(0, 15))
        
    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self.canvas_window_id, width=event.width)
        wrap_width = event.width - 25
        if wrap_width > 100:
            self.lbl_event.configure(wraplength=wrap_width)
            self.lbl_severity.configure(wraplength=wrap_width)
            self.lbl_location.configure(wraplength=wrap_width)
            self.lbl_desc.configure(wraplength=wrap_width)
            self.lbl_inst.configure(wraplength=wrap_width)

    def _on_mousewheel(self, event):
        if getattr(event, "num", None) == 4:
            steps = -1
        elif getattr(event, "num", None) == 5:
            steps = 1
        else:
            delta = getattr(event, "delta", 0)
            if not delta:
                return
            steps = int(-delta / 120)
            if steps == 0:
                steps = -1 if delta > 0 else 1
        self.canvas.yview_scroll(steps, "units")

    def display_current_alert(self):
        if not self.alerts or self.current_idx >= len(self.alerts): return
        alert = self.alerts[self.current_idx]
        self.canvas.yview_moveto(0)

        issuer = str(alert.get("issuer", "FOSSWARN Node Network"))
        if getattr(self, "colors", {}).get("banner") == "REPORTING AGENCY":
            self.lbl_banner.config(text=f"REPORTING AGENCY: {issuer}")
        elif getattr(self, "colors", {}).get("banner"):
            self.lbl_banner.config(text=self.colors["banner"])
        
        self.lbl_index.config(text=f"Threat Stream {self.current_idx + 1} of {len(self.alerts)}")
        event_text = str(alert.get("event", "Hazard Emergency")).upper()
        self.lbl_event.config(text=event_text)
        
        severity_text = str(alert.get("severity", "Unknown")).upper()
        self.lbl_severity.config(text=f"SEVERITY: {severity_text}")
        
        self.lbl_location.config(text=f"Target Perimeter: {alert.get('location', 'All Local Basins')}")
        self.lbl_time.config(text=f"Effective: {alert.get('start_time', 'Immediate')} -> Expires: {alert.get('end_time', 'Continuous')}")
        self.lbl_desc.config(text=alert.get("description", "No explicit technical log details found."))
        self.lbl_inst.config(text=alert.get("instruction", "Observe local safety management directives."))

    def _schedule_next_rotation(self, delay_ms):
        if self.rotation_timer_id: self.after_cancel(self.rotation_timer_id)
        self.rotation_timer_id = self.after(delay_ms, self._rotate_alert)

    def _rotate_alert(self):
        if not self.winfo_exists(): return
        self.current_idx = (self.current_idx + 1) % len(self.alerts)
        self.display_current_alert()
        self._schedule_next_rotation(self.base_rotation_ms)

    def _navigate_alert(self, step):
        if not self.alerts: return
        self.current_idx = (self.current_idx + step) % len(self.alerts)
        self.display_current_alert()
        extended_delay = self.base_rotation_ms + 8000
        self._schedule_next_rotation(extended_delay)

    def schedule_auto_close(self, timeout_sec):
        try:
            timeout_sec = float(timeout_sec)
        except (TypeError, ValueError):
            return
        # 0 (or any non-positive value) means keep the window open indefinitely.
        if timeout_sec <= 0:
            return
        if self.auto_close_job: self.after_cancel(self.auto_close_job)
        self.auto_close_job = self.after(int(timeout_sec * 1000), self.destroy)

def trigger_visual_alert(template, alerts_list, flip_interval, audio_worker_callback=None, test_mode=False,
                         always_on_top=False):
    app = ResizableScrollableAlertWindow(
        theme_name=template, alerts_list=alerts_list, rotation_sec=flip_interval,
        test_mode=test_mode, always_on_top=always_on_top
    )
    if audio_worker_callback: audio_worker_callback(app)
    app.mainloop()