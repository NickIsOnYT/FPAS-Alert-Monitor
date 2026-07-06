import os
import pyttsx3

def main():
    print("=== Dynamic Windows TTS Registry Diagnostics ===")
    
    # Execute the real-time runtime synchronization
    bridge_onecore_voices_runtime()
    
    # Initialize pyttsx3 to read the refreshed index
    engine = pyttsx3.init()
    voices = engine.getProperty('voices')
    
    print(f"=== Active SAPI5 Desktop Voices Available ({len(voices)} Found) ===")
    for idx, voice in enumerate(voices):
        print(f"\nIndex ID: {idx}")
        print(f"  Name: {voice.name}")
        print(f"  System Registry ID: {voice.id}")
        print(f"  Target Locales: {getattr(voice, 'languages', 'System Handled')}")
        print(f"  Gender Property: {getattr(voice, 'gender', 'Unspecified')}")

if __name__ == "__main__":
    main()