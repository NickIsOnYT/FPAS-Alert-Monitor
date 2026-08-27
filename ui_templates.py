import os
import json
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
import subprocess
import webview

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.json")

DEFAULT_SETTINGS = {
    "HOME_LAT": 40.7128,
    "HOME_LON": -74.0060,
    "MONITOR_RADIUS_KM": 50.0,
    "CHECK_INTERVAL_SEC": 60,
    "UI_TEMPLATE": "US EAS",
    "UI_MODE": "classic",
    "FLIP_INTERVAL_SEC": 7,
    "PLAY_ALERT_TONE": True,
    "ENABLE_TTS": True,
    "ALERT_TONE_PATH": "alert_tone.wav",
    "DEFAULT_ESPEAK_LANG": "en",
    "TTS_VARIANT": "+m3",
    "TTS_PITCH": 50,
    "TTS_RATE": 160,
    "TTS_VOLUME": 1.0,
    "AUTO_CLOSE_SEC": 0,
    "TEST_MODE": False,
    "TEST_START_DELAY_SEC": 3,
    "TRANSLATE_ALL_TO_EN": True,
    "TRANSLATE_ALERT_TEXT": True,
    "GLOBAL_ALERTS": False
}

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
                for k, v in DEFAULT_SETTINGS.items():
                    if k not in loaded:
                        loaded[k] = v
                return loaded
        except Exception: return DEFAULT_SETTINGS
    return DEFAULT_SETTINGS

def save_settings(settings_dict):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings_dict, f, indent=4)
    except Exception as e:
        print(f"[-] Error writing configuration file: {e}")

class SettingsMenuWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("FOSSWARN Alert Monitor - Configuration Setup")
        self.geometry("600x710")
        self.resizable(False, False)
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
        
        self._build_ui()

    def _build_ui(self):
        main_frame = ttk.Frame(self, padding="15")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_lbl = ttk.Label(main_frame, text="FOSSWARN Alert Monitor Setup", font=("Arial", 14, "bold"), foreground="#ffffff")
        title_lbl.pack(pady=(0, 10))
        
        coord_frame = ttk.LabelFrame(main_frame, text=" Target Base Location Coordinates ", padding="10")
        coord_frame.pack(fill=tk.X, pady=4)
        
        ttk.Label(coord_frame, text="Latitude:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_lat = ttk.Entry(coord_frame, width=12)
        self.ent_lat.insert(0, str(self.settings["HOME_LAT"]))
        self.ent_lat.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(coord_frame, text="Longitude:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_lon = ttk.Entry(coord_frame, width=12)
        self.ent_lon.insert(0, str(self.settings["HOME_LON"]))
        self.ent_lon.grid(row=0, column=3, padx=5, pady=4)
        
        range_frame = ttk.LabelFrame(main_frame, text=" Operational Intervals & Scope ", padding="10")
        range_frame.pack(fill=tk.X, pady=4)
        
        ttk.Label(range_frame, text="Radius (KM):").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_radius = ttk.Entry(range_frame, width=10)
        self.ent_radius.insert(0, str(self.settings["MONITOR_RADIUS_KM"]))
        self.ent_radius.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(range_frame, text="Check Delay (s):").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_interval = ttk.Entry(range_frame, width=10)
        self.ent_interval.insert(0, str(self.settings["CHECK_INTERVAL_SEC"]))
        self.ent_interval.grid(row=0, column=3, padx=5, pady=4)

        self.var_global = tk.BooleanVar(value=self.settings.get("GLOBAL_ALERTS", False))
        ttk.Checkbutton(range_frame, text="Global Mode (Ignore Location & Radius, Show All Alerts)", variable=self.var_global).grid(row=1, column=0, columnspan=4, sticky=tk.W, padx=5, pady=4)
        
        ui_frame = ttk.LabelFrame(main_frame, text=" Interface Presentation Options ", padding="10")
        ui_frame.pack(fill=tk.X, pady=4)
        
        ttk.Label(ui_frame, text="Theme Template:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_template = ttk.Combobox(ui_frame, values=["US EAS", "Canada Alert Ready", "Japan J-ALERT", "Red", "Amber", "Gray", "Blue", "Black"], width=20, state="readonly")
        self.combo_template.set(self.settings["UI_TEMPLATE"])
        self.combo_template.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="UI Mode:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.combo_uimode = ttk.Combobox(ui_frame, values=["classic", "map"], width=14, state="readonly")
        self.combo_uimode.set(self.settings.get("UI_MODE", "classic"))
        self.combo_uimode.grid(row=0, column=3, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Rotation (s):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_flip = ttk.Entry(ui_frame, width=8)
        self.ent_flip.insert(0, str(self.settings["FLIP_INTERVAL_SEC"]))
        self.ent_flip.grid(row=1, column=1, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Auto Close (s):").grid(row=1, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_close = ttk.Entry(ui_frame, width=8)
        self.ent_close.insert(0, str(self.settings["AUTO_CLOSE_SEC"]))
        self.ent_close.grid(row=1, column=3, padx=5, pady=4)
        
        audio_frame = ttk.LabelFrame(main_frame, text=" Audio Tone & Direct eSpeak NG Configuration ", padding="10")
        audio_frame.pack(fill=tk.X, pady=4)
        
        self.var_tone = tk.BooleanVar(value=self.settings["PLAY_ALERT_TONE"])
        ttk.Checkbutton(audio_frame, text="Play Notification Siren Chime", variable=self.var_tone).grid(row=0, column=0, columnspan=2, sticky=tk.W, padx=5, pady=2)
        
        self.var_tts = tk.BooleanVar(value=self.settings.get("ENABLE_TTS", True))
        ttk.Checkbutton(audio_frame, text="Enable Speech Output Pipeline", variable=self.var_tts).grid(row=0, column=2, columnspan=2, sticky=tk.W, padx=5, pady=2)
        
        self.var_translate_all = tk.BooleanVar(value=self.settings.get("TRANSLATE_ALL_TO_EN", True))
        ttk.Checkbutton(audio_frame, text="Translate All Alerts to English for TTS", variable=self.var_translate_all).grid(row=1, column=0, columnspan=2, sticky=tk.W, padx=5, pady=2)

        self.var_translate_text = tk.BooleanVar(value=self.settings.get("TRANSLATE_ALERT_TEXT", True))
        ttk.Checkbutton(audio_frame, text="Translate Alert Text to English", variable=self.var_translate_text).grid(row=1, column=2, columnspan=2, sticky=tk.W, padx=5, pady=2)
        
        ttk.Label(audio_frame, text="Siren Path:").grid(row=3, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_tone_path = ttk.Entry(audio_frame, width=16)
        self.ent_tone_path.insert(0, self.settings["ALERT_TONE_PATH"])
        self.ent_tone_path.grid(row=3, column=1, padx=5, pady=4)
        
        ttk.Label(audio_frame, text="Default Voice:").grid(row=3, column=2, sticky=tk.W, padx=5, pady=4)
        self.combo_voice = ttk.Combobox(audio_frame, values=["en (English)", "ja (Japanese)", "uk (Ukrainian)", "es (Spanish)", "de (German)", "fr (French)"], width=16, state="readonly")
        self.combo_voice.grid(row=3, column=3, padx=5, pady=4)
        
        saved_lang = self.settings.get("DEFAULT_ESPEAK_LANG", "en")
        matched = False
        for val in self.combo_voice["values"]:
            if val.startswith(saved_lang):
                self.combo_voice.set(val)
                matched = True
                break
        if not matched: self.combo_voice.current(0)
        
        ttk.Label(audio_frame, text="Voice Variant:").grid(row=4, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_variant = ttk.Combobox(audio_frame, values=["+m1 (Male 1)", "+m3 (Male 3)", "+m7 (Male 7)", "+f1 (Female 1)", "+f2 (Female 2)"], width=16, state="readonly")
        self.combo_variant.set(self.settings.get("TTS_VARIANT", "+m3"))
        self.combo_variant.grid(row=4, column=1, padx=5, pady=4)

        ttk.Label(audio_frame, text="Engine Pitch (1-99):").grid(row=4, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_pitch = ttk.Entry(audio_frame, width=10)
        self.ent_pitch.insert(0, str(self.settings.get("TTS_PITCH", 50)))
        self.ent_pitch.grid(row=4, column=3, padx=5, pady=4)

        ttk.Label(audio_frame, text="Speech Rate:").grid(row=5, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_rate = ttk.Entry(audio_frame, width=10)
        self.ent_rate.insert(0, str(self.settings["TTS_RATE"]))
        self.ent_rate.grid(row=5, column=1, padx=5, pady=4)

        ttk.Label(audio_frame, text="Volume Multiplier:").grid(row=5, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_vol = ttk.Entry(audio_frame, width=10)
        self.ent_vol.insert(0, str(self.settings["TTS_VOLUME"]))
        self.ent_vol.grid(row=5, column=3, padx=5, pady=4)

        btn_test_audio = ttk.Button(audio_frame, text="🔊 Test Audio Tuning", command=self._preview_voice_configuration)
        btn_test_audio.grid(row=6, column=0, columnspan=4, sticky="ew", padx=5, pady=(8, 2))
        
        debug_frame = ttk.Frame(main_frame, padding="5")
        debug_frame.pack(fill=tk.X, pady=4)
        
        self.var_test = tk.BooleanVar(value=self.settings["TEST_MODE"])
        ttk.Checkbutton(debug_frame, text="Enable Test Mode (Simulate Hazards On Launch)", variable=self.var_test).pack(side=tk.LEFT, anchor=tk.W)
        
        btn_start = ttk.Button(main_frame, text="Initialize Alert Stream Monitor", command=self._on_confirm)
        btn_start.pack(fill=tk.X, ipady=8, pady=(10, 0))

    def _preview_voice_configuration(self):
        try:
            rate = int(self.ent_rate.get())
            volume = int(float(self.ent_vol.get()) * 100)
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
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
        except Exception as e:
            messagebox.showwarning("Audio Preview Error", f"Could not test audio: {e}")
        
    def _on_confirm(self):
        try:
            self.settings["HOME_LAT"] = float(self.ent_lat.get())
            self.settings["HOME_LON"] = float(self.ent_lon.get())
            self.settings["MONITOR_RADIUS_KM"] = float(self.ent_radius.get())
            self.settings["CHECK_INTERVAL_SEC"] = int(self.ent_interval.get())
            self.settings["UI_TEMPLATE"] = self.combo_template.get()
            self.settings["UI_MODE"] = self.combo_uimode.get()
            self.settings["FLIP_INTERVAL_SEC"] = int(self.ent_flip.get())
            self.settings["AUTO_CLOSE_SEC"] = int(self.ent_close.get())
            self.settings["PLAY_ALERT_TONE"] = self.var_tone.get()
            self.settings["ENABLE_TTS"] = self.var_tts.get()
            self.settings["TRANSLATE_ALL_TO_EN"] = self.var_translate_all.get()
            self.settings["TRANSLATE_ALERT_TEXT"] = self.var_translate_text.get()
            self.settings["GLOBAL_ALERTS"] = self.var_global.get()
            self.settings["ALERT_TONE_PATH"] = self.ent_tone_path.get()
            self.settings["TEST_MODE"] = self.var_test.get()
            
            self.settings["TTS_VARIANT"] = self.combo_variant.get().split(" ")[0].strip()
            self.settings["TTS_PITCH"] = int(self.ent_pitch.get())
            self.settings["TTS_RATE"] = int(self.ent_rate.get())
            self.settings["TTS_VOLUME"] = float(self.ent_vol.get())
            
            selected_str = self.combo_voice.get()
            self.settings["DEFAULT_ESPEAK_LANG"] = selected_str.split(" ")[0].strip()
            
            save_settings(self.settings)
            self.confirmed_start = True
            self.destroy()
        except ValueError:
            messagebox.showerror("Validation Error", "Please ensure all parameters are configured correctly.")

class ResizableScrollableAlertWindow(tk.Tk):
    def __init__(self, theme_name, alerts_list, rotation_sec):
        super().__init__()
        self.title("Emergency Alert System")
        self.geometry("800x580")
        self.minsize(550, 420)
        
        self.alerts = alerts_list
        self.base_rotation_ms = rotation_sec * 1000
        self.current_idx = 0
        self.auto_close_job = None
        self.rotation_timer_id = None
        
        themes = {
            "US EAS":              {"bg": "#000000", "panel": "#111111", "header": "#ff0000", "text": "#ffffff", "accent": "#ffff00", "banner": "EMERGENCY ALERT SYSTEM", "font": "Courier New"},
            "Canada Alert Ready":  {"bg": "#4a0000", "panel": "#1a0000", "header": "#ffffff", "text": "#ffffff", "accent": "#ffcc00", "banner": "ALERT READY / EN ALERTE", "font": "Arial"},
            "Japan J-ALERT":       {"bg": "#002b49", "panel": "#001f35", "header": "#ff3b30", "text": "#ffffff", "accent": "#4cd964", "banner": "J-ALERT (全国瞬時警報システム)", "font": "MS Gothic"},
            "Red":                 {"bg": "#2b0404", "panel": "#520808", "header": "#ff4d4d", "text": "#ffffff", "accent": "#ffb3b3", "banner": "EMERGENCY ALERT", "font": "Arial"},
            "Amber":               {"bg": "#1c1202", "panel": "#382303", "header": "#ff9d00", "text": "#fcedd7", "accent": "#ffd494", "banner": "WARNING PROTOCOL", "font": "Arial"},
            "Gray":                {"bg": "#121314", "panel": "#242629", "header": "#cfd2d6", "text": "#ffffff", "accent": "#a1a6ab", "banner": "INCIDENT UPDATE", "font": "Arial"},
            "Blue":                {"bg": "#051329", "panel": "#0b264f", "header": "#3399ff", "text": "#ffffff", "accent": "#99ccff", "banner": "WEATHER SERVICE", "font": "Arial"},
            "Black":               {"bg": "#000000", "panel": "#121212", "header": "#ffffff", "text": "#ffffff", "accent": "#e0e0e0", "banner": "ALERT DATA LINK", "font": "Arial"}
        }
        self.colors = themes.get(theme_name, themes["US EAS"])
        self.font_family = self.colors["font"]
        
        self.configure(bg=self.colors["bg"])
        self._setup_dynamic_ui()
        self.display_current_alert()
        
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
        
        self.lbl_inst_title = tk.Label(self.scroll_content_frame, text="INSTRUCTIONS:", font=(self.font_family, 11, "bold"), fg=self.colors["header"], bg=self.colors["bg"])
        self.lbl_inst_title.pack(anchor="w", pady=(5, 0))
        
        self.lbl_inst = tk.Label(self.scroll_content_frame, text="", font=(self.font_family, 12, "bold"), fg=self.colors["text"], bg=self.colors["bg"], justify=tk.LEFT, anchor="w")
        self.lbl_inst.pack(fill=tk.X, anchor="w", pady=(0, 10))

        self.lbl_meta_title = tk.Label(self.scroll_content_frame, text="ADDITIONAL DATA:", font=(self.font_family, 11, "bold"), fg=self.colors["accent"], bg=self.colors["bg"])
        self.lbl_meta_title.pack(anchor="w", pady=(5, 0))

        self.lbl_meta = tk.Label(self.scroll_content_frame, text="", font=(self.font_family, 10), fg=self.colors["text"], bg=self.colors["bg"], justify=tk.LEFT, anchor="w")
        self.lbl_meta.pack(fill=tk.X, anchor="w", pady=(0, 10))

        self.lbl_links_title = tk.Label(self.scroll_content_frame, text="LINKS & REFERENCES:", font=(self.font_family, 11, "bold"), fg=self.colors["accent"], bg=self.colors["bg"])
        self.lbl_links_title.pack(anchor="w", pady=(5, 0))

        self.lbl_links = tk.Label(self.scroll_content_frame, text="", font=(self.font_family, 10), fg="#66ccff", bg=self.colors["bg"], justify=tk.LEFT, anchor="w", cursor="hand2")
        self.lbl_links.pack(fill=tk.X, anchor="w", pady=(0, 15))
        
        self.footer_panel = tk.Frame(self, bg=self.colors["panel"])
        self.footer_panel.pack(fill=tk.X, side=tk.BOTTOM, padx=10, pady=10)
        
        self.lbl_issuer = tk.Label(self.footer_panel, text="Source Node", font=(self.font_family, 9), fg=self.colors["text"], bg=self.colors["panel"])
        self.lbl_issuer.pack(side=tk.LEFT, padx=8, pady=5)

    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self.canvas_window_id, width=event.width)
        wrap_width = event.width - 25
        if wrap_width > 100:
            self.lbl_event.configure(wraplength=wrap_width)
            self.lbl_severity.configure(wraplength=wrap_width)
            self.lbl_location.configure(wraplength=wrap_width)
            self.lbl_desc.configure(wraplength=wrap_width)
            self.lbl_inst.configure(wraplength=wrap_width)
            self.lbl_meta.configure(wraplength=wrap_width)
            self.lbl_links.configure(wraplength=wrap_width)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def display_current_alert(self):
        if not self.alerts or self.current_idx >= len(self.alerts): return
        alert = self.alerts[self.current_idx]
        self.canvas.yview_moveto(0)
        
        self.lbl_index.config(text=f"Threat Stream {self.current_idx + 1} of {len(self.alerts)}")
        event_text = str(alert.get("event", "Hazard Emergency")).upper()
        self.lbl_event.config(text=event_text)
        
        severity_text = str(alert.get("severity", "Unknown")).upper()
        self.lbl_severity.config(text=f"SEVERITY: {severity_text}")
        
        self.lbl_location.config(text=f"Target Perimeter: {alert.get('location', 'All Local Basins')}")
        self.lbl_time.config(text=f"Effective: {alert.get('start_time', 'Immediate')} -> Expires: {alert.get('end_time', 'Continuous')}")
        self.lbl_desc.config(text=alert.get("description", "No explicit technical log details found."))
        self.lbl_inst.config(text=alert.get("instruction", "Observe local safety management directives."))
        self.lbl_issuer.config(text=f"Reporting Agency: {alert.get('sender_name') or alert.get('issuer', 'FOSSWARN Node Network')} [{alert.get('language', 'en')}]")
        
        meta_parts = []
        if alert.get("urgency"): meta_parts.append(f"Urgency: {alert['urgency']}")
        if alert.get("certainty"): meta_parts.append(f"Certainty: {alert['certainty']}")
        if alert.get("category"): meta_parts.append(f"Category: {alert['category']}")
        if alert.get("headline"): meta_parts.append(f"Headline: {alert['headline']}")
        if alert.get("web"): meta_parts.append(f"Web: {alert['web']}")
        self.lbl_meta.config(text=" | ".join(meta_parts) if meta_parts else "No additional metadata available.")

        cap_link = f"https://alerts.kde.org/alert/{alert.get('identifier', '')}"
        link_parts = []
        if alert.get("web"):
            link_parts.append(alert['web'])
        link_parts.append(cap_link)
        self.lbl_links.config(text=" | ".join(link_parts))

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
        if self.auto_close_job: self.after_cancel(self.auto_close_job)
        self.auto_close_job = self.after(timeout_sec * 1000, self.destroy)

def trigger_visual_alert(template, alerts_list, flip_interval, audio_worker_callback=None):
    app = ResizableScrollableAlertWindow(theme_name=template, alerts_list=alerts_list, rotation_sec=flip_interval)
    if audio_worker_callback: audio_worker_callback(app)
    app.mainloop()

def trigger_map_visual_alert(alerts_list, home_lat, home_lon):
    page_html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ display: flex; flex-direction: row-reverse; height: 100vh; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; overflow: hidden; background: #0a0a1a; }}
#sidebar {{ width: 380px; min-width: 380px; background: #1a1a2e; color: #e0e0e0; display: flex; flex-direction: column; border-left: 2px solid #16213e; z-index: 1000; }}
#sidebar-header {{ padding: 16px; background: #16213e; border-bottom: 1px solid #0f3460; }}
#sidebar-header h2 {{ font-size: 15px; color: #e94560; margin-bottom: 12px; font-weight: 700; letter-spacing: 0.5px; }}
#search-container {{ display: flex; gap: 8px; }}
#search {{ flex: 1; padding: 9px 12px; border: 1px solid #0f3460; border-radius: 6px; background: #0f3460; color: #e0e0e0; font-size: 13px; outline: none; }}
#search:focus {{ border-color: #e94560; }}
#filter {{ padding: 9px 8px; border: 1px solid #0f3460; border-radius: 6px; background: #0f3460; color: #e0e0e0; font-size: 12px; outline: none; cursor: pointer; }}
#alert-count {{ padding: 8px 16px; font-size: 12px; color: #888; background: #16213e; border-bottom: 1px solid #0f3460; }}
#alert-list {{ flex: 1; overflow-y: auto; }}
#alert-list::-webkit-scrollbar {{ width: 6px; }}
#alert-list::-webkit-scrollbar-track {{ background: #1a1a2e; }}
#alert-list::-webkit-scrollbar-thumb {{ background: #0f3460; border-radius: 3px; }}
.alert-item {{ padding: 12px 16px; border-bottom: 1px solid #16213e; cursor: pointer; transition: background 0.15s; }}
.alert-item:hover {{ background: #16213e; }}
.alert-item.selected {{ background: #0f3460; border-left: 3px solid #e94560; }}
.alert-item-header {{ display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }}
.alert-item-name {{ font-weight: 600; font-size: 13px; flex: 1; }}
.severity-badge {{ padding: 2px 8px; border-radius: 10px; font-size: 10px; font-weight: 700; text-transform: uppercase; white-space: nowrap; }}
.alert-item-location {{ font-size: 11px; color: #999; margin-bottom: 2px; }}
.alert-item-time {{ font-size: 10px; color: #666; }}
#map {{ flex: 1; }}
.no-alerts {{ padding: 40px 16px; text-align: center; color: #666; font-size: 13px; }}
</style>
</head>
<body>
<div id="sidebar">
  <div id="sidebar-header">
    <h2>ALERT MONITOR</h2>
    <div id="search-container">
      <input type="text" id="search" placeholder="Search alerts..." oninput="filterAlerts()">
      <select id="filter" onchange="filterAlerts()">
        <option value="name">Name</option>
        <option value="severity">Severity</option>
        <option value="location">Location</option>
        <option value="issuer">Issuer</option>
        <option value="all">All Fields</option>
      </select>
    </div>
  </div>
  <div id="alert-count"></div>
  <div id="alert-list"></div>
</div>
<div id="map"></div>
<script>
var ALERTS = [];
var selectedId = null;
var map = L.map('map').setView([{home_lat}, {home_lon}], 7);
L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
  attribution: '&copy; OpenStreetMap contributors',
  maxZoom: 18
}}).addTo(map);

function setStatus(text) {{
  var ct = document.getElementById('alert-count');
  ct.textContent = text;
}}

function addAlert(jsonStr) {{
  addAlerts('[' + jsonStr + ']');
}}

function addAlerts(jsonArrStr) {{
  var arr = JSON.parse(jsonArrStr);
  var added = 0;
  for (var i = 0; i < arr.length; i++) {{
    var a = arr[i];
    if (!a || ALERTS.find(function(x) {{ return x.identifier === a.identifier; }})) continue;
    ALERTS.push(a);
    added++;
    if (a.polygon && a.polygon.length > 0) {{
      var sev = (a.severity || 'unknown').toLowerCase();
      var colors = {{ extreme: '#dc3545', severe: '#fd7e14', moderate: '#ffc107', minor: '#0d6efd', unknown: '#6c757d' }};
      var color = colors[sev] || '#6c757d';
      (function(json) {{
        L.polygon(a.polygon, {{ color: color, weight: 3, fill: true, fillColor: color, fillOpacity: 0.3 }})
          .addTo(map)
          .bindTooltip(a.event || 'Alert')
          .on('click', function() {{ showClassicAlert(json); }});
      }})(JSON.stringify(a));
    }}
  }}
  if (added > 0) filterAlerts();
}}

function showClassicAlert(jsonStr) {{
  var a = JSON.parse(jsonStr);
  selectedId = a.identifier;
  filterAlerts();
  if (a.polygon && a.polygon.length > 0) map.fitBounds(a.polygon, {{ padding: [50, 50], maxZoom: 12 }});
  if (window.pywebview) window.pywebview.api.open_classic_alert(jsonStr);
}}

function filterAlerts() {{
  var query = document.getElementById('search').value.toLowerCase();
  var field = document.getElementById('filter').value;
  var filtered = ALERTS.filter(function(a) {{
    if (!query) return true;
    if (field === 'all') {{
      return (a.event || '').toLowerCase().includes(query) ||
             (a.severity || '').toLowerCase().includes(query) ||
             (a.location || '').toLowerCase().includes(query) ||
             (a.issuer || '').toLowerCase().includes(query) ||
             (a.description || '').toLowerCase().includes(query);
    }} else {{
      var val = '';
      if (field === 'name') val = a.event || '';
      else if (field === 'severity') val = a.severity || '';
      else if (field === 'location') val = a.location || '';
      else if (field === 'issuer') val = a.issuer || '';
      return val.toLowerCase().includes(query);
    }}
  }});
  renderList(filtered);
}}

function getSeverityColor(sev) {{
  var s = (sev || 'unknown').toLowerCase();
  if (s === 'extreme') return '#dc3545';
  if (s === 'severe') return '#fd7e14';
  if (s === 'moderate') return '#ffc107';
  if (s === 'minor') return '#0d6efd';
  return '#6c757d';
}}

function formatDate(iso) {{
  if (!iso || iso === 'Immediate Activation' || iso === 'Now') return 'Immediate';
  if (iso === 'Until Further Notice' || iso === 'Later') return 'Until Further Notice';
  try {{ var d = new Date(iso); return d.toLocaleString(); }} catch(e) {{ return iso; }}
}}

function renderList(alerts) {{
  var el = document.getElementById('alert-list');
  var ct = document.getElementById('alert-count');
  ct.textContent = alerts.length + ' alert' + (alerts.length !== 1 ? 's' : '') + ' active';
  if (alerts.length === 0) {{
    el.innerHTML = '<div class="no-alerts">Monitoring for alerts...</div>';
    return;
  }}
  var html = '';
  alerts.forEach(function(a) {{
    var color = getSeverityColor(a.severity);
    var sel = a.identifier === selectedId ? ' selected' : '';
    html += '<div class="alert-item' + sel + '" onclick="selectAlert(\\'' + a.identifier + '\\')">';
    html += '<div class="alert-item-header">';
    html += '<span class="alert-item-name">' + (a.event || 'Unknown') + '</span>';
    html += '<span class="severity-badge" style="background:' + color + ';color:#fff">' + (a.severity || 'Unknown') + '</span>';
    html += '</div>';
    html += '<div class="alert-item-location">' + (a.location || 'Unknown') + '</div>';
    html += '<div class="alert-item-time">' + formatDate(a.start_time) + ' &rarr; ' + formatDate(a.end_time) + '</div>';
    html += '</div>';
  }});
  el.innerHTML = html;
}}

function selectAlert(id) {{
  selectedId = id;
  var a = ALERTS.find(function(x) {{ return x.identifier === id; }});
  if (!a) return;
  filterAlerts();
  showClassicAlert(JSON.stringify(a));
}}

renderList(ALERTS);
</script>
</body>
</html>"""

    class AlertAPI:
        def open_classic_alert(self, alert_json_str):
            alert = json.loads(alert_json_str)
            html = _build_classic_eas_html(alert)
            webview.create_window(
                alert.get("event", "Alert Details"),
                html=html,
                width=800, height=650,
                min_size=(600, 450),
                background_color="#000000"
            )

    api = AlertAPI()
    window = webview.create_window(
        "FPAS Alert Monitor - Map View",
        html=page_html,
        width=1400, height=850,
        min_size=(900, 600),
        js_api=api,
        background_color="#000000"
    )
    return window


def _build_classic_eas_html(alert):
    sev = alert.get("severity", "Unknown").lower()
    sev_colors = {"extreme": "#ff0000", "severe": "#ff4d00", "moderate": "#ff9900", "minor": "#ffcc00"}
    sev_color = sev_colors.get(sev, "#ffffff")

    banner_colors = {"extreme": "#ff0000", "severe": "#cc3300", "moderate": "#996600", "minor": "#666600"}
    banner_bg = banner_colors.get(sev, "#333333")

    def fmt(iso):
        if not iso or iso in ("Immediate Activation", "Now"): return "Immediate"
        if iso in ("Until Further Notice", "Later"): return "Until Further Notice"
        try:
            from datetime import datetime as _dt
            return _dt.fromisoformat(iso).strftime("%Y-%m-%d %H:%M:%S %Z")
        except Exception: return iso

    cap_link = f"https://alerts.kde.org/alert/{alert.get('identifier', '')}"
    web_link = alert.get("web", "")
    links_section = ""
    if web_link:
        links_section += f'<div style="margin-bottom:6px"><span style="color:#ffcc00">More Info:</span> <a href="{web_link}" style="color:#66ccff" target="_blank">{web_link}</a></div>'
    links_section += f'<div><span style="color:#ffcc00">CAP Source:</span> <a href="{cap_link}" style="color:#66ccff" target="_blank">{cap_link}</a></div>'

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ background: #000000; color: #ffffff; font-family: 'Courier New', monospace; overflow-y: auto; }}
.banner {{ background: {banner_bg}; padding: 14px 20px; text-align: center; font-size: 20px; font-weight: bold; letter-spacing: 3px; color: #ffffff; border-bottom: 3px solid {sev_color}; }}
.content {{ padding: 20px 24px; }}
.row {{ display: flex; gap: 20px; margin-bottom: 14px; }}
.col {{ flex: 1; }}
.label {{ font-size: 11px; font-weight: bold; color: #ffcc00; text-transform: uppercase; margin-bottom: 4px; letter-spacing: 1px; }}
.value {{ font-size: 14px; color: #ffffff; line-height: 1.5; }}
.value-bold {{ font-size: 14px; color: #ffffff; line-height: 1.5; font-weight: bold; }}
.severity-badge {{ display: inline-block; padding: 3px 12px; background: {sev_color}; color: #000000; font-weight: bold; font-size: 12px; letter-spacing: 1px; margin-bottom: 10px; }}
.divider {{ border: none; border-top: 1px solid #333333; margin: 14px 0; }}
.section-title {{ font-size: 12px; font-weight: bold; color: #ffcc00; text-transform: uppercase; margin-bottom: 8px; letter-spacing: 1px; }}
.desc-block {{ background: #111111; border: 1px solid #333333; padding: 12px; margin-bottom: 12px; line-height: 1.7; font-size: 13px; }}
.inst-block {{ background: #1a0a00; border: 1px solid #663300; padding: 12px; margin-bottom: 12px; line-height: 1.7; font-size: 13px; color: #ffcc00; }}
.links-block {{ background: #0a0a1a; border: 1px solid #1a1a4a; padding: 12px; margin-top: 4px; font-size: 12px; }}
.links-block a {{ text-decoration: none; }}
.links-block a:hover {{ text-decoration: underline; }}
.footer {{ padding: 10px 24px; font-size: 10px; color: #666666; border-top: 1px solid #222222; }}
</style>
</head>
<body>
<div class="banner">EMERGENCY ALERT SYSTEM</div>
<div class="content">
  <div class="severity-badge">{alert.get('severity', 'Unknown').upper()}</div>
  <div style="font-size:22px;font-weight:bold;margin-bottom:6px">{alert.get('event', 'Unknown Alert')}</div>
  <div style="font-size:13px;color:#aaaaaa;margin-bottom:10px">{alert.get('location', 'Unknown Location')}</div>

  <div class="section-title">Details &amp; Summary</div>
  <div class="desc-block">{alert.get('description', 'No description provided.')}</div>

  <div class="section-title">Instructions</div>
  <div class="inst-block">{alert.get('instruction', 'No specific instructions provided.')}</div>

  <hr class="divider">
  <div class="row">
    <div class="col"><div class="label">Reporting Agency</div><div class="value">{alert.get('sender_name') or alert.get('issuer', 'Unknown')}</div></div>
    <div class="col"><div class="label">Category</div><div class="value">{alert.get('category', 'N/A')}</div></div>
  </div>
  <div class="row">
    <div class="col"><div class="label">Urgency</div><div class="value">{alert.get('urgency', 'N/A')}</div></div>
    <div class="col"><div class="label">Certainty</div><div class="value">{alert.get('certainty', 'N/A')}</div></div>
  </div>
  <div class="row">
    <div class="col"><div class="label">Start Time</div><div class="value">{fmt(alert.get('start_time'))}</div></div>
    <div class="col"><div class="label">End Time</div><div class="value">{fmt(alert.get('end_time'))}</div></div>
  </div>
  {f'<div class="label" style="margin-top:8px">Headline</div><div class="value" style="margin-bottom:10px">{alert["headline"]}</div>' if alert.get('headline') else ''}

  <hr class="divider">
  <div class="section-title">Links &amp; References</div>
  <div class="links-block">{links_section}</div>
</div>
<div class="footer">Reporting Node: {alert.get('issuer', 'FOSSWARN')} | Language: {alert.get('language', 'en')} | ID: {alert.get('identifier', 'N/A')}</div>
</body>
</html>"""