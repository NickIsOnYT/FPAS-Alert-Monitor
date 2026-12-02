1. Seen alerts list may not be filling out properly
2. The program's async handler will sometimes be deleted by the wrong thread, crashing the whole program.
3. Add a checkbox to translate all alert TTS to English
4. Add a checkbox to translate all alert text to English
5. Make speech output pipeline toggle persist on script restart
6. Change "radius (km)" option in the settings panel to be in the "target base location coordinate" category
7. Move "check delay (s)" option in the settings panel to the "interface presentation options" next to the "auto close (s)" option
8. clamp the "initialize alert stream monitor" button to the bottom of the window
9. Remove the "alert data link" text and move the "reporting agency" where the data link text was
10. Add a way to make the script run in the background (tray icon)
11. add a little indicator in the alert ui if test mode is active
12. The ukraine test alert doesn't speak the alert (console: [*] Synthesizing item 3 via eSpeak NG... [uk+m3])
13. Add options to filter alert popups to "x severity - x severity" or keywords in the title, desciption, location, etc (make it it's own category under the espeak/tts category)
