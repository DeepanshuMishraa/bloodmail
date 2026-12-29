# Interaction sounds

**Settings → General → Interaction sounds** is on by default and follows the device across sign-out and account switches. You can also bind **Toggle interaction sounds** in Keyboard shortcuts. Muting clears pending sounds and stops playback. Typing feedback is limited to accepted edits in mail, calendar and chat. The audio code receives a number, never a key, email address, message or credential.

The local [Ruido library](../packages/ruido/README.md) by Ana (@AnaArsonist) provides the synthesis, effects, and glass, wood and synth themes. Bloodmail adds its own paper, liquid, archive, star and notification cues in [the sound design](../tools/sound_design.blood.in). Each stereo recording is rendered offline so the UI never runs an oscillator, filter or reverb. The bank includes [Ruido’s MIT notice](../packages/ruido/LICENSE).

With the pinned Blood toolchain, run `python3 tools/compile_sounds.py --reel build/cues.wav` to regenerate the bank, cue IDs and an audition file. The compiler stages the local library in a temporary directory, uses its locked audio dependency and writes deterministic 24 kHz stereo samples. Use `--check` to verify the generated assets with the same compiler and architecture.

Playback opens a short-lived output worker on demand. Four voices share a bounded buffer. Busy controls and mail bursts have individual cooldowns. Linux uses PulseAudio or the PipeWire compatibility server with an ALSA fallback. Windows uses waveOut. macOS uses Audio Queue Services and the same two notification cues packaged for Notification Center. Output failure leaves the UI usable. The system can still silence alerts.

Run `PYTHONPATH=tests python3 -m unittest sounds` on Linux. The test sends every sound to a private ALSA file sink and compares the output to the authored samples. It also checks the two packaged notification files, retrigger limits, voice mixing, mute and shutdown.
