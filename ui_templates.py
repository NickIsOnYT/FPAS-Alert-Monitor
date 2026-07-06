import json
import os
import customtkinter as ctk

SETTINGS_FILE = "settings.json"

DEFAULT_SETTINGS = {
    "TEST_MODE": True,
    "TEST_START_DELAY_SEC": 3,
    "UI_TEMPLATE": "US",
    "HOME_LAT": 40.7128,
    "HOME_LON": -74.0060,
    "MONITOR_RADIUS_KM": 50.0,
    "CHECK_INTERVAL_SEC": 60,
    "PLAY_ALERT_TONE": True,
    "ALERT_TONE_PATH": "alert_tone.wav",
    "TTS_VOICE_INDEX": 0,
    "TTS_RATE": 150,
    "TTS_VOLUME": 1.0,
    "AUTO_CLOSE_SEC": 0
}

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
                return {**DEFAULT_SETTINGS, **loaded}
        except Exception:
            return DEFAULT_SETTINGS
    return DEFAULT_SETTINGS

def save_settings(settings_dict):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings_dict, f, indent=4)
    except Exception as e:
        print(f"[-] Error writing settings file: {e}")

class SettingsMenuWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        self.title("FPAS Monitor Settings")
        self.geometry("450x700")
        self.resizable(False, False)
        
        self.current_settings = load_settings()
        self.confirmed_start = False
        
        scroll_frame = ctk.CTkScrollableFrame(self, width=420, height=600, fg_color="transparent")
        scroll_frame.pack(pady=10, padx=10, fill="both", expand=True)
        
        title_label = ctk.CTkLabel(scroll_frame, text="System Parameter Configuration", font=("Arial", 18, "bold"))
        title_label.pack(pady=15)
        
        ctk.CTkLabel(scroll_frame, text="Home Latitude:", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.lat_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.lat_entry.insert(0, str(self.current_settings["HOME_LAT"]))
        self.lat_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="Home Longitude:", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.lon_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.lon_entry.insert(0, str(self.current_settings["HOME_LON"]))
        self.lon_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="Monitor Radius (Kilometers):", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.radius_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.radius_entry.insert(0, str(self.current_settings["MONITOR_RADIUS_KM"]))
        self.radius_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="Visual Screen Template Layout:", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.template_dropdown = ctk.CTkOptionMenu(
            scroll_frame, 
            values=["US", "CA", "JP", "UK", "AU", "EU"], 
            width=380
        )
        self.template_dropdown.set(self.current_settings["UI_TEMPLATE"])
        self.template_dropdown.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="TTS Voice Index Integer:", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.voice_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.voice_entry.insert(0, str(self.current_settings["TTS_VOICE_INDEX"]))
        self.voice_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="Auto-Close Timer Post-Speech (Seconds, 0=Never):", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.close_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.close_entry.insert(0, str(self.current_settings["AUTO_CLOSE_SEC"]))
        self.close_entry.pack(pady=5, padx=20)
        
        self.tone_switch = ctk.CTkSwitch(scroll_frame, text="Enable Chime Notification Tone")
        if self.current_settings["PLAY_ALERT_TONE"]:
            self.tone_switch.select()
        self.tone_switch.pack(pady=15, padx=20, anchor="w")
        
        self.test_switch = ctk.CTkSwitch(scroll_frame, text="Activate Integration Test Simulation Mode")
        if self.current_settings["TEST_MODE"]:
            self.test_switch.select()
        self.test_switch.pack(pady=10, padx=20, anchor="w")
        
        start_btn = ctk.CTkButton(self, text="Start Alert Monitoring Engine", command=self.apply_and_close, height=40, font=("Arial", 14, "bold"))
        start_btn.pack(pady=15, padx=20, fill="x")

    def apply_and_close(self):
        try:
            self.current_settings["HOME_LAT"] = float(self.lat_entry.get())
            self.current_settings["HOME_LON"] = float(self.lon_entry.get())
            self.current_settings["MONITOR_RADIUS_KM"] = float(self.radius_entry.get())
            self.current_settings["TTS_VOICE_INDEX"] = int(self.voice_entry.get())
            self.current_settings["AUTO_CLOSE_SEC"] = int(self.close_entry.get())
        except ValueError:
            print("[-] Formatting validation error: Coordinates, ranges, times, and voice IDs must be numbers.")
            return
            
        self.current_settings["UI_TEMPLATE"] = self.template_dropdown.get()
        self.current_settings["PLAY_ALERT_TONE"] = self.tone_switch.get() == 1
        self.current_settings["TEST_MODE"] = self.test_switch.get() == 1
        
        save_settings(self.current_settings)
        self.confirmed_start = True
        self.destroy()

class AlertDisplayWindow(ctk.CTk):
    def __init__(self, template="US", event_name="", location="", description="", instruction="", start_time="", end_time=""):
        super().__init__()
        
        self.title("EMERGENCY ALERT SYSTEM")
        self.geometry("820x540")
        self.resizable(False, False)
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        template_upper = template.upper()
        if template_upper == "US":
            self.setup_us_template(event_name, location, description, instruction, start_time, end_time)
        elif template_upper == "CA":
            self.setup_canada_template(event_name, location, description, instruction, start_time, end_time)
        elif template_upper == "JP":
            self.setup_japan_template(event_name, location, description, instruction, start_time, end_time)
        elif template_upper == "UK":
            self.setup_uk_template(event_name, location, description, instruction, start_time, end_time)
        elif template_upper == "AU":
            self.setup_australia_template(event_name, location, description, instruction, start_time, end_time)
        elif template_upper == "EU":
            self.setup_europe_template(event_name, location, description, instruction, start_time, end_time)
        else:
            self.setup_us_template(event_name, location, description, instruction, start_time, end_time)

    def schedule_auto_close(self, delay_seconds):
        """Thread-safe mechanism allowing background processes to request window closing after an explicit time interval."""
        if delay_seconds > 0:
            self.after(delay_seconds * 1000, self.execute_thread_safe_close)

    def execute_thread_safe_close(self):
        self.on_closing()

    def on_closing(self):
        self.quit()
        self.destroy()

    def setup_us_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#000000")
        main_frame = ctk.CTkFrame(self, fg_color="#000000")
        main_frame.pack(fill="both", expand=True, padx=40, pady=30)
        
        header = ctk.CTkLabel(main_frame, text="EMERGENCY ALERT SYSTEM", font=("Courier New", 28, "bold"), text_color="#FFFFFF")
        header.pack(pady=(20, 10))
        
        content_text = (
            f"A {event.upper()} HAS BEEN ISSUED FOR:\n{loc.upper()}\n\n"
            f"EFFECTIVE: {start.upper()}\n"
            f"EXPIRES:   {end.upper()}\n\n"
            f"{desc.upper()}\n\n"
            f"INSTRUCTIONS:\n{inst.upper()}"
        )
        content_label = ctk.CTkLabel(main_frame, text=content_text, font=("Courier New", 14, "bold"), text_color="#FFFFFF", justify="left", wraplength=720)
        content_label.pack(fill="both", expand=True)

    def setup_canada_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#1A1A1A")
        banner = ctk.CTkFrame(self, fg_color="#CC0000", height=60, corner_radius=0)
        banner.pack(fill="x", side="top")
        
        banner_label = ctk.CTkLabel(banner, text="EMERGENCY ALERT / ALERTE D'URGENCE", font=("Arial", 22, "bold"), text_color="#FFFFFF")
        banner_label.pack(pady=15)
        
        main_frame = ctk.CTkFrame(self, fg_color="#2B2B2B", corner_radius=10)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        title_label = ctk.CTkLabel(main_frame, text=f"{event} - {loc}", font=("Arial", 20, "bold"), text_color="#FFCC00")
        title_label.pack(pady=(15, 5), anchor="w", padx=20)
        
        time_text = f"Timeline: {start} until {end}"
        time_label = ctk.CTkLabel(main_frame, text=time_text, font=("Arial", 12, "italic"), text_color="#AAAAAA")
        time_label.pack(anchor="w", padx=20, pady=(0, 10))
        
        body_text = f"{desc}\n\nInstructions:\n{inst}"
        body_label = ctk.CTkLabel(main_frame, text=body_text, font=("Arial", 13), text_color="#FFFFFF", justify="left", wraplength=740)
        body_label.pack(fill="both", expand=True, padx=20, pady=5)

    def setup_japan_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#000088")
        border_frame = ctk.CTkFrame(self, fg_color="#FFFFFF", border_width=5, border_color="#FF0000", corner_radius=0)
        border_frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        header_label = ctk.CTkLabel(border_frame, text=f"【 {event.upper()} 】", font=("MS Gothic", 26, "bold"), text_color="#FF0000")
        header_label.pack(pady=(15, 5))
        
        loc_label = ctk.CTkLabel(border_frame, text=f"Target Area: {loc}  ({start} -> {end})", font=("MS Gothic", 16, "bold"), text_color="#000000")
        loc_label.pack(pady=5)
        
        body_text = f"{desc}\n\n{inst}"
        body_label = ctk.CTkLabel(border_frame, text=body_text, font=("MS Gothic", 14), text_color="#000000", justify="left", wraplength=720)
        body_label.pack(fill="both", expand=True, padx=30, pady=10)

    def setup_uk_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#1F1F1F")
        
        card_frame = ctk.CTkFrame(self, fg_color="#FFF200", corner_radius=15, border_width=2, border_color="#000000")
        card_frame.pack(padx=50, pady=40, fill="both", expand=True)
        
        title_label = ctk.CTkLabel(card_frame, text="⚠ Emergency Alert", font=("Helvetica", 24, "bold"), text_color="#000000")
        title_label.pack(pady=(20, 5), anchor="w", padx=25)
        
        body_text = f"An emergency warning has been issued for {loc}.\nActive from {start} to {end}.\n\nSituation: {desc}\n\nAction Required:\n{inst}"
        body_label = ctk.CTkLabel(card_frame, text=body_text, font=("Helvetica", 13, "bold"), text_color="#000000", justify="left", wraplength=660)
        body_label.pack(fill="both", expand=True, padx=25, pady=(0, 20))

    def setup_australia_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#111111")
        
        header_stripe = ctk.CTkFrame(self, fg_color="#FF5500", height=15, corner_radius=0)
        header_stripe.pack(fill="x", side="top")
        
        main_frame = ctk.CTkFrame(self, fg_color="#1A1A1A", border_width=1, border_color="#333333")
        main_frame.pack(fill="both", expand=True, padx=30, pady=25)
        
        title_label = ctk.CTkLabel(main_frame, text="EMERGENCY ALERT AUSTRALIA", font=("Arial Black", 22), text_color="#FF5500")
        title_label.pack(pady=(15, 5))
        
        sub_label = ctk.CTkLabel(main_frame, text=f"WARNING: {event.upper()} IN EFFECT", font=("Arial", 14, "bold"), text_color="#FFFFFF")
        sub_label.pack(pady=3)
        
        body_text = f"Location Affected: {loc}\nTimeline: {start} until {end}\n\nDetails: {desc}\n\nResponse Directives: {inst}"
        body_label = ctk.CTkLabel(main_frame, text=body_text, font=("Arial", 13), text_color="#DDDDDD", justify="left", wraplength=700)
        body_label.pack(fill="both", expand=True, padx=25, pady=10)

    def setup_europe_template(self, event, loc, desc, inst, start, end):
        self.configure(fg_color="#003399")
        
        civil_defense_sign = ctk.CTkFrame(self, fg_color="#FF9900", height=50, corner_radius=0)
        civil_defense_sign.pack(fill="x", side="top")
        
        sign_label = ctk.CTkLabel(civil_defense_sign, text="CIVIL PROTECTION ALERT / ALERTE PROTECTION CIVILE", font=("Arial Black", 16), text_color="#003399")
        sign_label.pack(pady=12)
        
        main_frame = ctk.CTkFrame(self, fg_color="#FFFFFF", corner_radius=0)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        info_header = f"ALERT TYPE: {event}\nREGION: {loc}\nDURATION: {start} to {end}"
        head_label = ctk.CTkLabel(main_frame, text=info_header, font=("Arial", 15, "bold"), text_color="#003399", justify="left")
        head_label.pack(pady=(15, 5), anchor="w", padx=20)
        
        body_text = f"{desc}\n\nSafety Action:\n{inst}"
        body_label = ctk.CTkLabel(main_frame, text=body_text, font=("Arial", 13), text_color="#333333", justify="left", wraplength=720)
        body_label.pack(fill="both", expand=True, padx=20, pady=5)

def trigger_visual_alert(template, event, location, description, instruction, start_time, end_time, audio_worker_callback=None):
    """Launches the window layout and accepts a callback function to bridge thread references."""
    ctk.set_appearance_mode("dark")
    app = AlertDisplayWindow(template, event, location, description, instruction, start_time, end_time)
    
    if audio_worker_callback:
        audio_worker_callback(app)
        
    app.mainloop()