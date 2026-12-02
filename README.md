# FPAS Alert Monitor
Monitor alerts like it was on your tv

## Instructions

- Req [Python 3.14.10](https://www.python.org/downloads/release/python-31410/)
- Req [eSpeak](https://github.com/espeak-ng/espeak-ng/releases) (install in default location)
- Run `pip install -r requirements.txt`
- Run `python alert_monitor.py`


## Config

### Custom alert tone:
- Place a .wav file in the same folder as the script, then enter its file name. Or paste the file path in the box

### Location:
- Open Google Maps/Earth
- Place a pin on the map, then enter its properties
- Copy the coordinates (lat & lon)
- Put the coordinates in the correct boxes in the config menu

### Window and tray icon:
- `Logo.ico` and `Logo.png` are used for application windows and the system tray icon.
- Enable **Run in Background (System Tray)** in the settings to show the tray icon. Right-click it and select **Exit** to stop the monitor.
