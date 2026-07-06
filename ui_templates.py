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
    "AUTO_CLOSE_SEC": 0,
    "FLIP_INTERVAL_SEC": 8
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
        self.geometry("450x780")  # Slightly expanded window height to accommodate new field smoothly
        self.resizable(False, False)
        
        self.current_settings = load_settings()
        self.confirmed_start = False
        
        scroll_frame = ctk.CTkScrollableFrame(self, width=420, height=680, fg_color="transparent")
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
        self.template_dropdown = ctk.CTkOptionMenu(scroll_frame, values=["US", "CA", "JP", "UK", "AU", "EU"], width=380)
        self.template_dropdown.set(self.current_settings["UI_TEMPLATE"])
        self.template_dropdown.pack(pady=5, padx=20)

        # NEW: Alert Tone Audio File Path Field Configuration
        ctk.CTkLabel(scroll_frame, text="Alert Chime Audio File Path (.wav):", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.tone_path_entry = ctk.CTkEntry(scroll_frame, width=380, placeholder_text="e.g. alert_tone.wav")
        self.tone_path_entry.insert(0, str(self.current_settings.get("ALERT_TONE_PATH", "alert_tone.wav")))
        self.tone_path_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="TTS Voice Index Integer:", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.voice_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.voice_entry.insert(0, str(self.current_settings["TTS_VOICE_INDEX"]))
        self.voice_entry.pack(pady=5, padx=20)
        
        ctk.CTkLabel(scroll_frame, text="Auto-Close Timer Post-Speech (Seconds, 0=Never):", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.close_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.close_entry.insert(0, str(self.current_settings["AUTO_CLOSE_SEC"]))
        self.close_entry.pack(pady=5, padx=20)

        ctk.CTkLabel(scroll_frame, text="Screen Page Flip Delay (Seconds, 0=Disabled):", font=("Arial", 12, "bold")).pack(anchor="w", padx=20)
        self.flip_entry = ctk.CTkEntry(scroll_frame, width=380)
        self.flip_entry.insert(0, str(self.current_settings["FLIP_INTERVAL_SEC"]))
        self.flip_entry.pack(pady=5, padx=20)
        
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
            self.current_settings["FLIP_INTERVAL_SEC"] = int(self.flip_entry.get())
        except ValueError:
            print("[-] Formatting validation error: Input parameter calculations invalid.")
            return
            
        # Extract audio target config securely
        input_path = self.tone_path_entry.get().strip()
        self.current_settings["ALERT_TONE_PATH"] = input_path if input_path else "alert_tone.wav"
        
        self.current_settings["UI_TEMPLATE"] = self.template_dropdown.get()
        self.current_settings["PLAY_ALERT_TONE"] = self.tone_switch.get() == 1
        self.current_settings["TEST_MODE"] = self.test_switch.get() == 1
        save_settings(self.current_settings)
        self.confirmed_start = True
        self.destroy()

class AlertDisplayWindow(ctk.CTk):
    def __init__(self, template="US", alerts_list=None, flip_interval=8):
        super().__init__()
        self.title("EMERGENCY SYSTEM BROADCAST")
        self.geometry("840x560")
        self.resizable(False, False)
        
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.template = template.upper()
        self.alerts = alerts_list if alerts_list else []
        self.flip_interval = flip_interval
        self.current_index = 0
        self.content_container = None
        
        self.display_current_page()
        
        if len(self.alerts) > 1 and self.flip_interval > 0:
            self.schedule_next_page_flip()

    def display_current_page(self):
        if self.content_container:
            self.content_container.destroy()
            
        self.content_container = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.content_container.pack(fill="both", expand=True)
        
        if not self.alerts:
            return
            
        alert = self.alerts[self.current_index]
        page_string = f"{self.current_index + 1}/{len(self.alerts)}"
        
        if self.template == "US":
            self.render_us(alert, page_string)
        elif self.template == "CA":
            self.render_ca(alert, page_string)
        elif self.template == "JP":
            self.render_jp(alert, page_string)
        elif self.template == "UK":
            self.render_uk(alert, page_string)
        elif self.template == "AU":
            self.render_au(alert, page_string)
        elif self.template == "EU":
            self.render_eu(alert, page_string)
        else:
            self.render_us(alert, page_string)

    def schedule_next_page_flip(self):
        self.after(self.flip_interval * 1000, self.perform_page_flip)

    def perform_page_flip(self):
        try:
            if not self.winfo_exists():
                return
            self.current_index = (self.current_index + 1) % len(self.alerts)
            self.display_current_page()
            self.schedule_next_page_flip()
        except Exception:
            pass

    def schedule_auto_close(self, delay_seconds):
        if delay_seconds > 0:
            self.after(delay_seconds * 1000, self.execute_thread_safe_close)

    def execute_thread_safe_close(self):
        self.on_closing()

    def on_closing(self):
        self.quit()
        self.destroy()

    def render_us(self, data, page_str):
        self.configure(fg_color="#000000")
        
        header = ctk.CTkLabel(self.content_container, text="EMERGENCY ALERT SYSTEM", font=("Courier New", 26, "bold"), text_color="#FFFFFF")
        header.pack(pady=(25, 10))
        
        body_text = (
            f"ORIGIN: {data.get('issuer', 'UNKNOWN').upper()}\n"
            f"ID:     {data.get('identifier', 'UNKNOWN').upper()}\n"
            f"SEVERITY: {data.get('severity', 'UNKNOWN').upper()}\n\n"
            f"A {data['event'].upper()} HAS BEEN ISSUED FOR:\n{data['location'].upper()}\n\n"
            f"EFFECTIVE: {data['start_time'].upper()}\n"
            f"EXPIRES:   {data['end_time'].upper()}\n\n"
            f"{data['description'].upper()}\n\n"
            f"INSTRUCTIONS:\n{data['instruction'].upper()}"
        )
        content = ctk.CTkLabel(self.content_container, text=body_text, font=("Courier New", 13, "bold"), text_color="#FFFFFF", justify="left", wraplength=740)
        content.pack(fill="both", expand=True, padx=40)
        
        paginator = ctk.CTkLabel(self.content_container, text=page_str, font=("Courier New", 14, "bold"), text_color="#00FF00")
        paginator.place(relx=0.95, rely=0.95, anchor="se")

    def render_ca(self, data, page_str):
        self.configure(fg_color="#1A1A1A")
        banner = ctk.CTkFrame(self.content_container, fg_color="#CC0000", height=60, corner_radius=0)
        banner.pack(fill="x", side="top")
        
        banner_label = ctk.CTkLabel(banner, text="EMERGENCY ALERT / ALERTE D'URGENCE", font=("Arial", 22, "bold"), text_color="#FFFFFF")
        banner_label.pack(pady=15)
        
        main_frame = ctk.CTkFrame(self.content_container, fg_color="#2B2B2B", corner_radius=10)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        title = ctk.CTkLabel(main_frame, text=f"{data['event']} - {data['location']}", font=("Arial", 20, "bold"), text_color="#FFCC00")
        title.pack(pady=(15, 5), anchor="w", padx=20)
        
        meta_str = f"Issuer: {data.get('issuer', 'Unknown')} | Severity: {data.get('severity', 'Unknown')} | ID: {data.get('identifier', 'Unknown')}\nTimeline: {data['start_time']} until {data['end_time']}"
        time_lbl = ctk.CTkLabel(main_frame, text=meta_str, font=("Arial", 12, "italic"), text_color="#AAAAAA", justify="left")
        time_lbl.pack(anchor="w", padx=20, pady=(0, 10))
        
        body = ctk.CTkLabel(main_frame, text=f"{data['description']}\n\nInstructions:\n{data['instruction']}", font=("Arial", 13), text_color="#FFFFFF", justify="left", wraplength=760)
        body.pack(fill="both", expand=True, padx=20, pady=5)

        paginator = ctk.CTkLabel(banner, text=f"PAGE {page_str}", font=("Arial", 12, "bold"), text_color="#FFFFFF")
        paginator.place(relx=0.98, rely=0.5, anchor="e")

    def render_jp(self, data, page_str):
        self.configure(fg_color="#000088")
        border_frame = ctk.CTkFrame(self.content_container, fg_color="#FFFFFF", border_width=5, border_color="#FF0000", corner_radius=0)
        border_frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        header = ctk.CTkLabel(border_frame, text=f"【 {data['event'].upper()} 】", font=("MS Gothic", 26, "bold"), text_color="#FF0000")
        header.pack(pady=(20, 5))
        
        loc_str = f"Target Area: {data['location']} | Severity: {data.get('severity', 'Unknown')}\nID: {data.get('identifier', 'Unknown')} | Sender: {data.get('issuer', 'Unknown')}"
        loc_label = ctk.CTkLabel(border_frame, text=loc_str, font=("MS Gothic", 13, "bold"), text_color="#000000")
        loc_label.pack(pady=5)
        
        body_text = f"{data['description']}\n\n{data['instruction']}"
        body = ctk.CTkLabel(border_frame, text=body_text, font=("MS Gothic", 14), text_color="#000000", justify="left", wraplength=720)
        body.pack(fill="both", expand=True, padx=30, pady=10)

        paginator = ctk.CTkLabel(border_frame, text=f"【{page_str}】", font=("MS Gothic", 16, "bold"), text_color="#FF0000")
        paginator.place(relx=0.97, rely=0.03, anchor="ne")

    def render_uk(self, data, page_str):
        self.configure(fg_color="#1F1F1F")
        card_frame = ctk.CTkFrame(self.content_container, fg_color="#FFF200", corner_radius=15, border_width=2, border_color="#000000")
        card_frame.pack(padx=50, pady=40, fill="both", expand=True)
        
        title = ctk.CTkLabel(card_frame, text="⚠ Emergency Alert", font=("Helvetica", 24, "bold"), text_color="#000000")
        title.pack(pady=(20, 5), anchor="w", padx=25)
        
        body_text = (
            f"Issued By: {data.get('issuer', 'Unknown')} [ID: {data.get('identifier', 'Unknown')}]\n"
            f"Severity Status: {data.get('severity', 'Unknown')}\n"
            f"Active for {data['location']} ({data['start_time']} to {data['end_time']}).\n\n"
            f"Situation: {data['description']}\n\n"
            f"Action Required:\n{data['instruction']}"
        )
        body = ctk.CTkLabel(card_frame, text=body_text, font=("Helvetica", 13, "bold"), text_color="#000000", justify="left", wraplength=680)
        body.pack(fill="both", expand=True, padx=25, pady=(0, 20))

        paginator = ctk.CTkLabel(card_frame, text=f"Alert {page_str}", font=("Helvetica", 12, "bold"), text_color="#000000")
        paginator.place(relx=0.96, rely=0.05, anchor="ne")

    def render_au(self, data, page_str):
        self.configure(fg_color="#111111")
        header_stripe = ctk.CTkFrame(self.content_container, fg_color="#FF5500", height=15, corner_radius=0)
        header_stripe.pack(fill="x", side="top")
        
        main_frame = ctk.CTkFrame(self.content_container, fg_color="#1A1A1A", border_width=1, border_color="#333333")
        main_frame.pack(fill="both", expand=True, padx=30, pady=25)
        
        title = ctk.CTkLabel(main_frame, text="EMERGENCY ALERT AUSTRALIA", font=("Arial Black", 22), text_color="#FF5500")
        title.pack(pady=(15, 5))
        
        sub = ctk.CTkLabel(main_frame, text=f"WARNING: {data['event'].upper()} IN EFFECT", font=("Arial", 14, "bold"), text_color="#FFFFFF")
        sub.pack(pady=3)
        
        body_text = (
            f"Authority: {data.get('issuer', 'Unknown')} | Log ID: {data.get('identifier', 'Unknown')}\n"
            f"Classification Severity: {data.get('severity', 'Unknown')}\n"
            f"Location Affected: {data['location']} ({data['start_time']} -> {data['end_time']})\n\n"
            f"Details: {data['description']}\n\n"
            f"Response Directives: {data['instruction']}"
        )
        body = ctk.CTkLabel(main_frame, text=body_text, font=("Arial", 13), text_color="#DDDDDD", justify="left", wraplength=720)
        body.pack(fill="both", expand=True, padx=25, pady=10)

        paginator = ctk.CTkLabel(main_frame, text=page_str, font=("Arial", 12, "bold"), text_color="#FF5500")
        paginator.place(relx=0.97, rely=0.04, anchor="ne")

    def render_eu(self, data, page_str):
        self.configure(fg_color="#000399")
        civil_defense_sign = ctk.CTkFrame(self.content_container, fg_color="#FF9900", height=50, corner_radius=0)
        civil_defense_sign.pack(fill="x", side="top")
        
        sign_label = ctk.CTkLabel(civil_defense_sign, text="CIVIL PROTECTION ALERT / ALERTE PROTECTION CIVILE", font=("Arial Black", 16), text_color="#003399")
        sign_label.pack(pady=12)
        
        main_frame = ctk.CTkFrame(self.content_container, fg_color="#FFFFFF", corner_radius=0)
        main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        info_header = (
            f"ALERT TYPE: {data['event']} | SEVERITY: {data.get('severity', 'Unknown')}\n"
            f"BROADCASTER: {data.get('issuer', 'Unknown')} | REF: {data.get('identifier', 'Unknown')}\n"
            f"REGION: {data['location']} ({data['start_time']} to {data['end_time']})"
        )
        head = ctk.CTkLabel(main_frame, text=info_header, font=("Arial", 14, "bold"), text_color="#003399", justify="left")
        head.pack(pady=(15, 5), anchor="w", padx=20)
        
        body_text = f"{data['description']}\n\nSafety Action:\n{data['instruction']}"
        body = ctk.CTkLabel(main_frame, text=body_text, font=("Arial", 13), text_color="#333333", justify="left", wraplength=740)
        body.pack(fill="both", expand=True, padx=20, pady=5)

        paginator = ctk.CTkLabel(civil_defense_sign, text=f"INDEX: {page_str}", font=("Arial Black", 12), text_color="#003399")
        paginator.place(relx=0.97, rely=0.5, anchor="e")

def trigger_visual_alert(template, alerts_list, flip_interval=8, audio_worker_callback=None):
    ctk.set_appearance_mode("dark")
    app = AlertDisplayWindow(template, alerts_list, flip_interval)
    if audio_worker_callback:
        audio_worker_callback(app)
    app.mainloop()