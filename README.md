# FPAS Alert Monitor
Monitor alerts like it's your TV.

## Instructions

- Req [Python 3.14.10](https://www.python.org/downloads/release/python-31410/)
- Req [eSpeak](https://github.com/espeak-ng/espeak-ng/releases) (install in default location)
- Run `pip install -r requirements.txt`
- Run `python alert_monitor.py` (or double-click `run.bat`)


## Config

### Custom alert tone:
- Place an audio file (WAV only) in the same folder as the script, then enter its file name (do not remove the .wav) or rename the file to `alert_tone`.

### Location:
- Look and click the desired location on [this site](https://www.gps-coordinates.net/).
- Copy the coordinates (lat & lon) on the left side.
- Put the coordinates in the correct boxes in the config menu.

### Tray icon:
- Enable `Run in Background (System Tray)` in the settings to only show the tray icon.
- Right-clicking on the tray icon allows you to quit the program and open/hide a custom log window.
