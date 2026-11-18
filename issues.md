1. Seen alerts list may not be filling out properly
2. The program's async handler will sometimes be deleted by the wrong thread, crashing the whole program.
3. Add a checkbox to translate all alert TTS to English
4. Add a checkbox to translate all alert text to English
5. fix "C:\Users\nicks\AppData\Local\Programs\Python\Python314\Lib\site-packages\requests\__init__.py:109: RequestsDependencyWarning: urllib3 (2.8.0) or chardet (7.7.0)/charset_normalizer (3.4.7) doesn't match a supported version!"
6. Make speech output pipeline toggle persist on script restart
7. Change "radius (km)" option in the settings panel to be in the "target base location coordinate" category
8. Move "check delay (s)" option in the settings panel to the "interface presentation options" next to the "auto close (s)" option
9. clamp the "initialize alert stream monitor" button to the bottom of the window
10. Remove the "alert data link" text and move the "reporting agency" where the data link text was
11. Add a way to make the script run in the background (tray icon)
12. add a little indicator in the alert ui if test mode is active
13. The ukraine test alert doesn't speak the alert (console: [*] Synthesizing item 3 via eSpeak NG... [uk+m3])