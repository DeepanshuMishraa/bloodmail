# Interaction sounds

To hear only incoming mail, leave **Quiet** selected in **Settings → General**. In **Settings → Notifications**, keep **New mail** on for the account, scroll to **Sounds** and turn on **Incoming mail**. Leave **Calendar reminder sound**, **Typing sounds** and **Interaction sounds** off. Muting a sound never turns off its banner.

These sound choices apply to all accounts on the device. The first upgrade inherits the previous interaction sound setting for all four switches. **Quiet** and **Classic** subsequently change typing and interaction feedback, not mail or calendar sounds. The **Toggle interaction sounds** shortcut only changes action feedback.

**Alert volume** adjusts built-in mail and calendar cues without changing typing, action or device volume. **Use system sound** hands background audio to your desktop instead. In-app alerts still use the built-in volume. On macOS, allow sounds for Bloodmail in **System Settings → Notifications**. Even foreground alerts use Notification Center to respect Focus. On Linux, built-in alerts check the notification server’s `Inhibited` property on Plasma or read `show-banners` directly from GNOME’s GSettings. On GNOME, alerts stay silent if that setting is unavailable. On desktops without a quiet-mode signal, choose system sound to follow the desktop’s background alert policy.

Typing feedback is limited to accepted edits in mail, calendar and chat. The audio code receives a number, never a key, email address, message or credential.

The local [Ruido library](../packages/ruido/README.md) by Ana (@AnaArsonist) provides the synthesis, effects, and glass, wood and synth themes. Bloodmail adds its own paper, liquid, archive, star and notification cues in [the sound design](../tools/sound_design.blood.in). Each stereo recording is rendered offline so the UI never runs an oscillator, filter or reverb. The bank includes [Ruido’s MIT notice](../packages/ruido/LICENSE).

With the pinned Blood toolchain, run `(cd tools/assets && blood run -- sounds --reel ../../build/cues.wav)` from the repository root to regenerate the bank, cue IDs and an audition file. The compiler stages the local library and [cue list](../tools/assets/cues.blood) in a temporary directory, uses Ruido’s locked audio dependency and writes deterministic 24 kHz stereo samples. Run `(cd tools/assets && blood run -- sounds --check)` to verify the generated assets with the same compiler and architecture.

Every cue is mastered to full scale. A short-lived worker applies gain per voice before limiting peaks that overlap. The queue retains repeated taps, including identical cues during device startup. It retries a failed audio block after reopening the output.

Linux uses PulseAudio or the PipeWire compatibility server with an ALSA fallback. Windows uses waveOut. macOS primes an Audio Queue before playback and packages the same two notification cues for Notification Center. System volume and alert controls stay in effect.

Run `bash tests/native_checks.sh` on Linux. The checks exercise repeated taps, device failures, overlapping cues, mute and shutdown. With ALSA available, a private file sink verifies all 27 cues against the audio bank.

Run `(cd tests/harness && blood pkg fetch && BLOOD_NO_VERDICT_CACHE=1 blood test -k 'mail-only audio' --timeout 240)` for a synthetic inbox, private D-Bus service and ALSA file sink. The test changes sounds in Settings, restarts, archives, types a draft, hides the window and receives two messages. It checks built-in volume, system sound, mute and Do Not Disturb separately. The GNOME cases use `gsettings-desktop-schemas` and an isolated keyfile, not your desktop preferences.
