import os
import json
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.json")

DEFAULT_SETTINGS = {
    "HOME_LAT": 40.7128,
    "HOME_LON": -74.0060,
    "MONITOR_RADIUS_KM": 50.0,
    "CHECK_INTERVAL_SEC": 60,
    "UI_TEMPLATE": "US EAS",
    "FLIP_INTERVAL_SEC": 7,
    "PLAY_ALERT_TONE": True,
    "ENABLE_TTS": True,
    "TTS_ENGINE": "pyttsx3",
    "ALERT_TONE_PATH": "alert_tone.wav",
    "TTS_VOICE_INDEX": 0,
    "TTS_RATE": 165,
    "TTS_VOLUME": 1.0,
    "AUTO_CLOSE_SEC": 0,
    "TEST_MODE": False,
    "TEST_START_DELAY_SEC": 3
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
        except Exception:
            return DEFAULT_SETTINGS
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
        self.geometry("580x640")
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
        
        self._discover_system_voices()
        self._build_ui()
        self._update_voice_dropdown_options()
        
    def _discover_system_voices(self):
        """Enumerate system voices for both active engine pools to populate dropdown options."""
        self.pyttsx3_options = []
        self.winrt_options = []
        
        # 1. Probe pyttsx3 / SAPI5 Desktop Voices
        try:
            import pyttsx3
            engine = pyttsx3.init()
            voices = engine.getProperty('voices')
            for idx, v in enumerate(voices):
                self.pyttsx3_options.append(f"{idx}: {v.name}")
        except Exception as e:
            print(f"[-] Pyttsx3 discovery alert: {e}")
            self.pyttsx3_options = ["0: Default System SAPI5"]

        if not self.pyttsx3_options:
            self.pyttsx3_options = ["0: Default System SAPI5"]

        # 2. Probe Native Windows Runtime (WinRT) Universal Voices
        try:
            import winrt.windows.media.speechsynthesis as tts
            all_v = tts.SpeechSynthesizer.all_voices
            for idx, v in enumerate(all_v):
                self.winrt_options.append(f"{idx}: {v.display_name} [{v.language}]")
        except Exception as e:
            print(f"[-] WinRT discovery alert: {e}")
            self.winrt_options = ["0: Default WinRT Media Voice"]

        if not self.winrt_options:
            self.winrt_options = ["0: Default WinRT Media Voice"]

    def _update_voice_dropdown_options(self, event=None):
        """Fires when engine selection changes to rebuild index items safely."""
        selected_engine = self.combo_engine.get()
        if selected_engine == "WinRT":
            options = self.winrt_options
        else:
            options = self.pyttsx3_options
            
        self.combo_voice['values'] = options
        
        saved_idx = self.settings.get("TTS_VOICE_INDEX", 0)
        if saved_idx < len(options):
            self.combo_voice.current(saved_idx)
        else:
            self.combo_voice.current(0)

    def _build_ui(self):
        main_frame = ttk.Frame(self, padding="15")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        title_lbl = ttk.Label(main_frame, text="FOSSWARN Alert Monitor Setup", font=("Arial", 14, "bold"), foreground="#ffffff")
        title_lbl.pack(pady=(0, 15))
        
        coord_frame = ttk.LabelFrame(main_frame, text=" Target Base Location Coordinates ", padding="10")
        coord_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(coord_frame, text="Latitude:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_lat = ttk.Entry(coord_frame, width=12)
        self.ent_lat.insert(0, str(self.settings["HOME_LAT"]))
        self.ent_lat.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(coord_frame, text="Longitude:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_lon = ttk.Entry(coord_frame, width=12)
        self.ent_lon.insert(0, str(self.settings["HOME_LON"]))
        self.ent_lon.grid(row=0, column=3, padx=5, pady=4)
        
        range_frame = ttk.LabelFrame(main_frame, text=" Operational Intervals & Scope ", padding="10")
        range_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(range_frame, text="Radius (KM):").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_radius = ttk.Entry(range_frame, width=10)
        self.ent_radius.insert(0, str(self.settings["MONITOR_RADIUS_KM"]))
        self.ent_radius.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(range_frame, text="Check Delay (s):").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_interval = ttk.Entry(range_frame, width=10)
        self.ent_interval.insert(0, str(self.settings["CHECK_INTERVAL_SEC"]))
        self.ent_interval.grid(row=0, column=3, padx=5, pady=4)
        
        ui_frame = ttk.LabelFrame(main_frame, text=" Interface Presentation Options ", padding="10")
        ui_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(ui_frame, text="Theme Template:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_template = ttk.Combobox(ui_frame, values=["US EAS", "Canada Alert Ready", "Japan J-ALERT", "Red", "Amber", "Gray", "Blue", "Black"], width=20, state="readonly")
        self.combo_template.set(self.settings["UI_TEMPLATE"])
        self.combo_template.grid(row=0, column=1, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Rotation (s):").grid(row=0, column=2, sticky=tk.W, padx=5, pady=4)
        self.ent_flip = ttk.Entry(ui_frame, width=8)
        self.ent_flip.insert(0, str(self.settings["FLIP_INTERVAL_SEC"]))
        self.ent_flip.grid(row=0, column=3, padx=5, pady=4)
        
        ttk.Label(ui_frame, text="Auto Close Window (s):").grid(row=1, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_close = ttk.Entry(ui_frame, width=8)
        self.ent_close.insert(0, str(self.settings["AUTO_CLOSE_SEC"]))
        self.ent_close.grid(row=1, column=1, padx=5, pady=4)
        
        audio_frame = ttk.LabelFrame(main_frame, text=" Audio Tone & Offline TTS Configuration ", padding="10")
        audio_frame.pack(fill=tk.X, pady=5)
        
        self.var_tone = tk.BooleanVar(value=self.settings["PLAY_ALERT_TONE"])
        ttk.Checkbutton(audio_frame, text="Play Notification Siren Chime", variable=self.var_tone).grid(row=0, column=0, columnspan=2, sticky=tk.W, padx=5, pady=4)
        
        self.var_tts = tk.BooleanVar(value=self.settings.get("ENABLE_TTS", True))
        ttk.Checkbutton(audio_frame, text="Enable TTS Voice Reading", variable=self.var_tts).grid(row=1, column=0, columnspan=2, sticky=tk.W, padx=5, pady=4)
        
        ttk.Label(audio_frame, text="TTS Engine:").grid(row=2, column=0, sticky=tk.W, padx=5, pady=4)
        self.combo_engine = ttk.Combobox(audio_frame, values=["pyttsx3", "WinRT"], width=12, state="readonly")
        self.combo_engine.set(self.settings.get("TTS_ENGINE", "pyttsx3"))
        self.combo_engine.grid(row=2, column=1, padx=5, pady=4)
        self.combo_engine.bind("<<ComboboxSelected>>", self._update_voice_dropdown_options)
        
        ttk.Label(audio_frame, text="Audio File Path:").grid(row=3, column=0, sticky=tk.W, padx=5, pady=4)
        self.ent_tone_path = ttk.Entry(audio_frame, width=20)
        self.ent_tone_path.insert(0, self.settings["ALERT_TONE_PATH"])
        self.ent_tone_path.grid(row=3, column=1, padx=5, pady=4)
        
        ttk.Label(audio_frame, text="Active Voice Profile:").grid(row=3, column=2, sticky=tk.W, padx=5, pady=4)
        self.combo_voice = ttk.Combobox(audio_frame, width=22, state="readonly")
        self.combo_voice.grid(row=3, column=3, padx=5, pady=4)
        
        debug_frame = ttk.Frame(main_frame, padding="5")
        debug_frame.pack(fill=tk.X, pady=5)
        
        self.var_test = tk.BooleanVar(value=self.settings["TEST_MODE"])
        ttk.Checkbutton(debug_frame, text="Enable Test Mode (Simulate Hazards On Launch)", variable=self.var_test).pack(side=tk.LEFT, anchor=tk.W)
        
        btn_start = ttk.Button(main_frame, text="Initialize Alert Stream Monitor", command=self._on_confirm)
        btn_start.pack(fill=tk.X, ipady=10, pady=(15, 0))
        
    def _on_confirm(self):
        try:
            self.settings["HOME_LAT"] = float(self.ent_lat.get())
            self.settings["HOME_LON"] = float(self.ent_lon.get())
            self.settings["MONITOR_RADIUS_KM"] = float(self.ent_radius.get())
            self.settings["CHECK_INTERVAL_SEC"] = int(self.ent_interval.get())
            self.settings["UI_TEMPLATE"] = self.combo_template.get()
            self.settings["FLIP_INTERVAL_SEC"] = int(self.ent_flip.get())
            self.settings["AUTO_CLOSE_SEC"] = int(self.ent_close.get())
            self.settings["PLAY_ALERT_TONE"] = self.var_tone.get()
            self.settings["ENABLE_TTS"] = self.var_tts.get()
            self.settings["TTS_ENGINE"] = self.combo_engine.get()
            self.settings["ALERT_TONE_PATH"] = self.ent_tone_path.get()
            
            selected_voice_str = self.combo_voice.get()
            if ":" in selected_voice_str:
                self.settings["TTS_VOICE_INDEX"] = int(selected_voice_str.split(":")[0])
            else:
                self.settings["TTS_VOICE_INDEX"] = 0
                
            self.settings["TEST_MODE"] = self.var_test.get()
            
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
        
        self.footer_panel = tk.Frame(self, bg=self.colors["panel"])
        self.footer_panel.pack(fill=tk.X, side=tk.BOTTOM, padx=10, pady=10)
        
        self.lbl_issuer = tk.Label(self.footer_panel, text="Source Node", font=(self.font_family, 9), fg=self.colors["text"], bg=self.colors["panel"])
        self.lbl_issuer.pack(side=tk.LEFT, padx=8, pady=5)

    def _on_canvas_resize(self, event):
        self.canvas.itemconfig(self.canvas_window_id, width=event.width)
        wrap_width = event.width - 25
        if wrap_width > 100:
            self.lbl_event.configure(wraplength=wrap_width)
            self.lbl_location.configure(wraplength=wrap_width)
            self.lbl_desc.configure(wraplength=wrap_width)
            self.lbl_inst.configure(wraplength=wrap_width)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def display_current_alert(self):
        if not self.alerts or self.current_idx >= len(self.alerts):
            return
            
        alert = self.alerts[self.current_idx]
        self.canvas.yview_moveto(0)
        
        self.lbl_index.config(text=f"Threat Stream {self.current_idx + 1} of {len(self.alerts)}")
        self.lbl_event.config(text=alert.get("event", "Hazard Emergency").upper())
        self.lbl_location.config(text=f"Target Perimeter: {alert.get('location', 'All Local Basins')}")
        self.lbl_time.config(text=f"Effective: {alert.get('start_time', 'Immediate')} -> Expires: {alert.get('end_time', 'Continuous')}")
        self.lbl_desc.config(text=alert.get("description", "No explicit technical log details found."))
        self.lbl_inst.config(text=alert.get("instruction", "Observe local safety management directives."))
        self.lbl_issuer.config(text=f"Reporting Agency: {alert.get('issuer', 'FOSSWARN Node Network')} [{alert.get('language', 'en')}]")

    def _schedule_next_rotation(self, delay_ms):
        if self.rotation_timer_id:
            self.after_cancel(self.rotation_timer_id)
        self.rotation_timer_id = self.after(delay_ms, self._rotate_alert)

    def _rotate_alert(self):
        if not self.winfo_exists():
            return
        self.current_idx = (self.current_idx + 1) % len(self.alerts)
        self.display_current_alert()
        self._schedule_next_rotation(self.base_rotation_ms)

    def _navigate_alert(self, step):
        if not self.alerts:
            return
        self.current_idx = (self.current_idx + step) % len(self.alerts)
        self.display_current_alert()
        
        extended_delay = self.base_rotation_ms + 8000
        self._schedule_next_rotation(extended_delay)

    def schedule_auto_close(self, timeout_sec):
        if self.auto_close_job:
            self.after_cancel(self.auto_close_job)
        self.auto_close_job = self.after(timeout_sec * 1000, self.destroy)


def trigger_visual_alert(template, alerts_list, flip_interval, audio_worker_callback=None):
    app = ResizableScrollableAlertWindow(theme_name=template, alerts_list=alerts_list, rotation_sec=flip_interval)
    if audio_worker_callback:
        audio_worker_callback(app)
    app.mainloop()