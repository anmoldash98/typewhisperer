# Typewhisperer

Typewhisperer turns a Raspberry Pi 5 into a Bluetooth dictation keyboard. Press **RECORD**, speak, and press it again to finish. The Pi transcribes speech locally and types into the focused app. The receiving computer only needs Bluetooth keyboard support.

The web dashboard lets you switch paired devices, edit replacements, add vocabulary hints, filter fillers, review temporary recordings, and tune live corrections. Once installed, the keyboard can work without Wi-Fi. The dashboard needs a network connection.

**Source-available under Apache License 2.0 with Commons Clause v1.0.** See [licensing](#licensing) before distributing a product or service.

## Build and install

The reference build uses Raspberry Pi OS Lite 64-bit, a Pi 5 with Bluetooth, an INMP441 microphone, three momentary switches, and a 16-pixel WS2812B ring. [Standalone controls](#standalone-controls) lists BCM signal assignments. This is a software project, not a complete electrical schematic. Disconnect power before wiring.

A [3D-printed case](case/README.md) for this build is included, with print files and assembly steps.

1. Set up a Pi named `typewhisperer` with Wi-Fi and SSH public-key access. Use a regular account with audio, GPIO, SPI and Bluetooth access. Verify the SSH host key before using the Mac launchers.
2. On the Pi, install dependencies, clone the project and download the model. The virtual environment uses the OS GPIO and SPI bindings.

```sh
sudo apt update
sudo apt install git curl python3-venv python3-gpiozero python3-lgpio python3-spidev alsa-utils libsndfile1 bluez avahi-daemon
git clone https://github.com/anmoldash98/typewhisperer.git ~/typewhisperer
cd ~/typewhisperer
python3 -m venv --system-site-packages ~/dictation-venv
. ~/dictation-venv/bin/activate
python -m pip install -r requirements.txt
python fetch_model.py
python -m unittest
```

3. With the hardware connected, review and run `sudo sh ~/typewhisperer/enable_hardware.sh`. It backs up the boot configuration, enables the microphone and SPI, and reboots. Reconnect over SSH after boot.
4. Install the two user services on the Pi.

```sh
cd ~/typewhisperer
mkdir -p ~/.config/systemd/user
cp typewhisperer*.service ~/.config/systemd/user/
sudo loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now typewhisperer-ble.service typewhisperer.service
```

5. Clone this repo on your Mac as well. In that checkout create `launcher.local` with the following settings, adapted to your Pi. Get the numeric UID with `id -u` on the Pi. This file is sourced as shell code and ignored by Git.

```sh
PI_USER=pi
PI_UID=1000
PI_KEY="$HOME/.ssh/typewhisperer_pi"
# Optional fallback when Bonjour fails. Use the Pi Wi-Fi address from arp -an.
PI_WIFI_MAC=''
```

6. Open **Typewhisperer Web.command**, choose **Device → Pair a device**, then connect to **Type Whisper Keyboard** in Bluetooth settings. Select your computer in the dashboard. Test in an empty text document with the cursor stationary. Live correction can send Backspace and cannot detect focus changes.

### Optional services

- Run `sudo sh ~/typewhisperer/install_power.sh` from the Pi recorder account to allow that account to request a normal shutdown without a password.
- For mobile access, run `sh ~/typewhisperer/make_certificate.sh` on the Pi on your home Wi-Fi before starting the recorder. If already running, restart the recorder only after saving any needed transcripts or reviews. Copy only `~/.config/typewhisperer/tls/Typewhisperer.cer` over verified SSH. Verify the certificate fingerprint before trusting it. Installing a trusted root affects the entire phone. See [Device and iPhone](#device-and-iphone).
- For recurring Bluetooth disconnects, read [the Bluetooth investigation](BLUETOOTH-AUDIT.md) before applying any system changes.

## Licensing

Copyright 2026 Anmol Dash. This source-available project uses the [Apache License 2.0 with the Commons Clause v1.0](LICENSE). You may use, modify and share the code subject to the combined terms. The restriction on selling includes paid products or services whose value comes entirely or substantially from this software. Keep the Commons Clause notice with required license notices and attributions.

For separate commercial permission, contact [Anmol Dash](https://github.com/anmoldash98) through GitHub or open a [licensing inquiry](https://github.com/anmoldash98/typewhisperer/issues/new) without confidential information.

The [Parakeet model export and sample](https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8) download separately. Third-party models, dependencies and datasets retain their own license terms.

## Standalone controls

After power-on, wait for Linux to start the user services and the model to load. The ring is off during early firmware boot. With steady green, focus the destination on the paired Mac, press RECORD, speak, then press RECORD again. Keep the cursor in place until the ring returns to green. No web launcher or Wi-Fi connection is needed for the buttons.

| Ring | Meaning |
|---|---|
| Pulsing blue | Loading the recognizer |
| Dim green | Mic configured and Mac subscribed to keyboard reports |
| Green with a blue pulse | Mic configured, Bluetooth keyboard disconnected. Reconnect Type Whisper Keyboard from Mac Bluetooth settings. |
| Red | Recording and sending stable phrases during physical dictation |
| Pulsing yellow | Transcribing |
| Purple | Sending keystrokes |
| Bright green flash | Take completed |
| Blinking orange | Check mic, Bluetooth or unsupported characters |

CANCEL discards a take or stops remaining keystrokes. It cannot remove text already typed. RETYPE sends the most recent completed transcript again. At the two-minute timeout, check the transcript for unsent words. Text already sent stays in the app. If disconnected, reconnect before pressing RETYPE. No automatic replay occurs.

The Pi uses GPIO 17/27/22 for RECORD/CANCEL/RETYPE, respectively. Switches connect to ground. SPI0 MOSI on GPIO 10 drives the 16-pixel ring. The INMP441 uses the left channel on GPIO 18/19/20 for SCK/WS/SD. The Yeti remains an alternate input via TYPEWHISPERER_DEVICE=plughw:CARD=Microphone,DEV=0. Automatic selection looks for the I²S driver, which can exist even if the mic is unplugged.

## Optional web studio

Double-click **Typewhisperer Web.command** on the paired Mac. Keep its Terminal window open and visit [the local studio](http://127.0.0.1:8765/). If it is already running, reopen the link. Control-C in the launcher disconnects the session.

- **Record** starts the selected microphone. **Stop** transcribes the take. **Discard** cancels it. The limit is two minutes. Stop or discard before closing the tab.
- **Corrected** is editable. **Original** shows what the recognizer heard. Copy uses the visible version. Manual edits live in that browser tab until a new take, reload or clear.
- Select a phrase and choose **Add selection to dictionary**, or use **Add**. Click a row to edit or delete. Matching ignores case, uses whole phrases, and runs in list order. Rules apply immediately to an unedited transcript. If you edited it by hand, the edits stay and new rules apply on the next take.
- **Type in 5s** sends the displayed text to whichever field has focus after the countdown. Switch to the destination before it ends. Click Cancel during the countdown to abort. Use a US keyboard layout. Copy handles characters outside the supported keyboard set.
- **Typewhisperer.command** and **Bluetooth Dictation.command** are separate Terminal clients. Only use one recorder at a time. Physical switches and web controls share the latest transcript. The separate Terminal clients do not.

## Storage and connection

The Mac listens on 127.0.0.1 only. SSH forwards requests to a private Unix socket on the Pi. No cloud service or internet connection is required. The Pi keeps the latest transcript in memory until cleared, replaced or the standalone service exits. Audio is held in memory during capture and inference. Copy places text on the Mac clipboard. The Pi stores corrections in ~/typewhisperer/dictionary.json. The built-in default is clawed → Claude until the first save. Back up dictionary.json before replacing the SD card.

Run python3 -m unittest to check dictionary behavior, UI state transitions and HID mappings. The launcher targets the Pi account and key configured in the setup steps.

## Services

Enable lingering for the recorder account so the services start at boot. Use systemctl --user status typewhisperer typewhisperer-ble over SSH. To restart after a code change, run systemctl --user restart typewhisperer-ble typewhisperer while idle. To stop auto-start, use systemctl --user disable --now typewhisperer typewhisperer-ble. The web launcher starts these services on demand. The boot configuration backup is /boot/firmware/config.txt.typewhisperer-*.

If the paired Mac connects without subscribing to keyboard reports for 15 seconds, the recorder waits for idle and requests one restart of the Bluetooth service. Wait for steady green before dictating. If the blue pulse continues, check Mac Bluetooth settings. Over SSH, the manual recovery command is `systemctl --user restart typewhisperer-ble.service`.

## Personal accuracy dashboard

Open **Accuracy → Start session** from the local studio. Choose 1, 4 or 10 hours. Capture defaults to off after a restart. Use only with speech you're allowed to keep, especially at work. You can close the browser and SSH launcher during a session. Tap **Stop capture** in Accuracy to stop saving new takes. The Pi keeps operating normally.

- Each completed button or web take that starts and finishes within the same active session gets audio, the original recognition, dictionary output at capture, and elapsed decode time. No background audio, canceled recordings, RETYPE duplicates, or Terminal-client takes are added. Stopping capture while recording excludes that take. Canceling during Bluetooth delivery interrupts typing after transcription has already completed.
- Review a take, listen, and enter what you said as spoken. Use **Mark correct** for good takes too. Reviewing only errors biases the scores. Compare raw and corrected word error rate on the same reviewed clips. WER is word-level edit distance summed across takes divided by total reference words. Case and punctuation are ignored. Corrections to consider are phrase suggestions. Save one to the dictionary only after checking it should apply everywhere.
- Only the browser's playback action requests a WAV over SSH or authenticated HTTPS. Reviews, audio and scores live in the recorder process and disappear on service restart or power loss. The app writes no audio files. OS swap and browser memory may still hold data. Each take expires after 24 hours. Oldest takes are evicted at 500 clips or 256 MiB of audio (about 140 spoken minutes). **Delete all** stops capture, removes reviews and clears the latest transcript, including RETYPE. A saved dictionary entry persists until you delete it from the dictionary.

## Device and iPhone

Open **Device** from the Mac dashboard. On the home Wi-Fi, use Safari at https://typewhisperer.local:8766/ after installing and trusting the verified Typewhisperer Home Root on your iPhone. Stop if you get a certificate warning. Use **Connect iPhone** on the Mac to generate a one-time code (five minutes, five attempts). A successful login replaces the previous phone session. In Safari, open **Device → iPhone access**. **Remember this iPhone** renews your 30-day sign-in once a day during use. Turning it off starts a fixed 30 days. Private browsing or clearing cookies can still end a session sooner.

Choose **Set up Face ID passkey** while signed in. Confirm the system prompt. On a later visit choose **Sign in with a passkey** if prompted. Apple may offer device verification or sync your passkey across devices. The Pi stores one public credential and requires user verification. If the browser declines the local address or you lose the key, use a Mac code. **Revoke access** on the Mac invalidates the session, passkey, pending challenges and unused code. Remove the old passkey in Passwords before enrolling a replacement.

Install the verifier with `~/dictation-venv/bin/python -m pip install fido2==2.3.0` when rebuilding. Passkeys require the same trusted HTTPS hostname. Remove the profile from your phone when you retire the Pi. The server certificate lasts one year. Renewal needs a new trusted certificate because the issuer key was discarded.

**Pair a device** opens code-free Bluetooth pairing for up to 90 seconds, closing when a new pairing is detected. Nearby devices can attempt pairing during this window. Choose Type Whisper Keyboard in the new device’s Bluetooth settings. Select only your own device in the dashboard. Forget unfamiliar entries. Selecting a saved destination disconnects previously selected hosts automatically, keeping their pairings. If needed, connect to Type Whisper Keyboard from the selected device. The Pi requires a single connected, paired, selected host. Wait for steady green. RETYPE can repeat a prior transcript on the new destination, so clear private text before switching.

**Power off Pi** requires an idle recorder and confirmation. Save your reviews first. This asks systemd-logind for normal shutdown and clears the in-memory session. Wait until the Pi 5’s onboard indicator stays red before unplugging. A disconnected browser or dark ring alone cannot confirm standby. The polkit rule in install_power.sh permits the recorder account to request normal shutdown without a password. It does not grant forced shutdown or reboot.

## Bluetooth troubleshooting

The keyboard uses Bluetooth LE. The dashboard and phone login use Wi-Fi independently. Pairing uses Just Works with no passkey. Open pairing only in a trusted place. A nearby device can try to pair while the window is open. Select the destination separately.

- While connected to the selected host, the Pi stops its keyboard advertisement. While waiting for a saved host, it uses an unnamed, non-discoverable reconnect advertisement. A scanner may still detect it and a previously paired computer can show a cached entry. Explicit pairing advertises Type Whisper Keyboard by name.
- A blue pulse over green means the selected device is unavailable, there are multiple connections, or the keyboard subscription is pending. See Device for the reason. The keyboard checks the selected identity before every character and never automatically replays text after a disconnect.
- After BlueZ restarts, the keyboard process exits so systemd can register the HID service with the new daemon. Inspect the service with `journalctl --user-unit=typewhisperer-ble -b`. Inspect the system daemon with `journalctl -u bluetooth -b`.
- On this Pi, Bluetooth MIDI access on the Mac triggered repeated authentication errors. The Pi's Bluetooth MIDI plugin is disabled in `/etc/systemd/system/bluetooth.service.d/80-typewhisperer-no-midi.conf`. From the Pi project directory, `sudo /bin/sh bluetooth_midi.sh undo` restores the original BlueZ service and briefly interrupts Bluetooth. Use `sudo /bin/sh bluetooth_midi.sh install` to reapply on this image. Refresh this override if the vendor ExecStart changes.

## Filler removal

In **Dictation → Transcript**, turn on **Remove “um” and “uh”**. The setting is saved on the Pi and applies to the physical recorder, dashboard and CLI. It also refreshes the current corrected preview unless you edited it. **Original** keeps the recognizer’s wording. Existing accuracy reviews and RETYPE keep the output from the time of capture.

Cleanup removes standalone um and uh, including stretched spellings such as umm and uhh, before applying dictionary rules. It leaves ambiguous phrases such as “like”, “so” and “you know” alone. This is a text rule, so turn it off when dictating literal examples of those hesitation sounds. A filler-only take sends no keys and clears the previous RETYPE text. Review capture, when enabled, still keeps the original wording for scoring.

## Personal Vocabulary

In **Dictation → Personal Vocabulary**, add a term such as auth or a short phrase. Select a saved term to change or remove it. The list starts with auth at Strong. A review correction also has **Add to vocabulary** beside the exact dictionary action. The dashboard never learns a word without your approval.

- Vocabulary influences recognition before the Original text is created. Dictionary replacements and optional filler removal happen afterward. Existing review snapshots, manual edits and RETYPE memory stay unchanged.
- The Pi uses two-path modified beam search. Low, Medium and Strong set a shared per-token score of 0.5, 1.5 and 3. A boost can also bias the wrong word, especially with long phrases. Reduce it if normal speech changes. There is no guaranteed spelling or capitalization.
- An empty list or turning vocabulary off restores greedy decoding. Switching decoder type takes a few seconds. Other edits apply immediately to future dashboard and hardware takes. A separate CLI reads settings at launch.
- The Pi saves up to 100 terms of up to six words and 64 characters each in vocabulary.json. Use letters, numbers, spaces, apostrophes, periods and hyphens supported by the model. The recognizer breaks words into matching model tokens. The benchmark validated auth specifically.

### Live transcription

During button and dashboard recordings, the Dictation tab shows a provisional transcript. Parakeet runs locally on a worker thread. It starts a draft after about 0.8 seconds of active input and checks again about 0.64 seconds later. It reuses completed phrases at natural pauses. Early pauses need 840 ms of quiet. After 5.5 seconds that drops to 280 ms, then 140 ms after 7 seconds. Long uninterrupted speech can take longer to finish. Drafts can change, especially near phrase boundaries. The decode metric includes time spent on drafts during recording.

Physical RECORD types complete words shared by consecutive drafts. After typing starts, it holds back an extra word on longer drafts to allow context corrections. It finishes settled phrases at pauses. Keep the intended text field focused throughout. The keyboard cannot detect focus changes. At Stop the yellow ring marks a fresh recognition pass over the whole recording on the Pi. The dashboard, RETYPE and enabled Accuracy reviews use this final result. Keep focus until green. Backspaces are limited to the recent edit window, so older revisions may only appear on the dashboard. If the final decode fails after a completed phrase, the recorder tries to recover by decoding the remaining audio and flags the fallback. Cancel prevents sending the result but cannot interrupt a native decode already running. Web recordings stay preview-only until you choose to type. Cancel during recording stops further output and preserves the previous RETYPE. It cannot undo text already typed. **Dictation → Live Autocorrect** lets the physical keyboard send Backspace and retype up to eight recent words (64 Backspaces maximum) after a revision. Keep focus and the cursor fixed through the green light. The Pi cannot see cursor movement, selections or app-side edits. Changing fields or typing manually can cause unrelated text to be erased. Cancel may interrupt a correction partway through. The choice persists across restarts. Web typing and RETYPE remain plain text. With the switch off or a change outside the limit, earlier text stays untouched and the keyboard uses neighboring words to resume. The dashboard flags differences and retains the final transcript. If the position is ambiguous or Bluetooth fails, check the dashboard and edit manually. RETYPE repeats the entire finished transcript. Accuracy capture saves one completed take if enabled. The interactive terminal recorder still uses whole-take decoding.


### Measuring latency

Run `~/dictation-venv/bin/python benchmark_live.py` from the project directory on the Pi. It plays the bundled speech sample through the decoder in real time, plus synthetic sequences when the vocabulary fixtures are present. The keyboard is simulated at 17 ms per character or Backspace with Live Autocorrect on. The table below predates the full-recording pass and used simulated append-only output. No microphone or keyboard connection is used. The first-key time starts at the beginning of the audio. Stop-to-last-key includes waiting for decoding and simulated typing. These are pipeline timings and exclude Bluetooth host and display delay. More frequent previews increase CPU use.

| Sample | First key before → after | Stop to last key before → after |
|---|---|---|
| Samantha, 10.77 s | 4.74 → 2.00 s | 1.85 → 1.77 s |
| Daniel, 8.86 s | 4.84 → 1.81 s | 3.54 → 1.97 s |
| Bundled speech, 3.85 s | 4.53 → 1.79 s | 2.03 → 1.99 s |

One run per setting, Pi 5, December 16, 2026. All three simulated outputs matched their final transcripts. This checks delivery consistency. Recognition still made errors, including “Take tomorrow auth” on the Samantha sequence.
