# Twilio + Sarvam AI Voice IVR Bot

A telephone IVR (Interactive Voice Response) bot that answers calls on a Twilio phone number, records the caller's speech, transcribes it using Sarvam AI, generates a text response, converts it back to speech with Sarvam TTS, and plays it back to the caller — all in a continuous loop.

---

## How It Works — End-to-End Flow

```
Caller dials Twilio number
        │
        ▼
Twilio hits /voice webhook (POST)
        │
        ▼
Flask greets caller + starts recording (max 30s or press #)
        │
        ▼
Twilio records audio, then hits /process-audio webhook (POST)
        │
        ▼
Flask downloads the .wav from Twilio
        │
        ▼
Sarvam STT (saaras:v3) transcribes speech → text
        │
        ▼
Bot logic matches keywords → generates reply text
        │
        ▼
Sarvam TTS (bulbul:v3) converts reply → audio file (.wav)
        │
        ▼
Flask saves file, exposes it at /audio/<filename>
        │
        ▼
Twilio plays the audio, then re-records next question
        │
        └── loop repeats until caller hangs up
```

---

## Why ngrok Is Needed

Twilio is a cloud service. When you call your Twilio number, Twilio sends HTTP POST requests ("webhooks") to your server. Your Flask app runs **locally on your laptop**, so Twilio cannot reach it directly — your laptop has no public IP.

**ngrok** solves this by creating a secure tunnel: it gives your local server a public HTTPS URL (e.g. `https://abc123.ngrok-free.app`) that Twilio can reach. Every request to that URL is forwarded to `localhost:3000`.

```
Twilio (cloud) ──HTTPS──► ngrok public URL ──tunnel──► localhost:3000 (Flask)
```

**Important:** The free ngrok plan gives you a random URL each restart — you must update `NGROK_URL` in `.env` and the Twilio webhook every time. To avoid this, claim your **free static domain** at https://dashboard.ngrok.com/domains (one free domain per account) and use `ngrok http --url=your-domain.ngrok-free.app 3000`.

---

## Technologies Used

| Tool | Purpose |
|---|---|
| **Python 3.10+** | Language |
| **Flask** | HTTP server that receives Twilio webhooks |
| **Twilio Voice API** | Phone calls, recording, TwiML response |
| **Sarvam AI SDK** | Speech-to-Text (`saaras:v3`) and Text-to-Speech (`bulbul:v3`) |
| **ngrok** | Expose local Flask server to the internet |
| **python-dotenv** | Load credentials from `.env` file |

---

## Prerequisites

1. Python 3.10 or higher
2. A [Twilio account](https://console.twilio.com) (free trial is fine — see note below)
3. A [Sarvam AI account](https://dashboard.sarvam.ai) with API key
4. [ngrok](https://ngrok.com/download) installed

### Twilio Free Trial Limitations

- You start with ~$15 in trial credits.
- You can **only call verified phone numbers** (numbers you manually verify in the Twilio console under "Verified Caller IDs"). Calls to unverified numbers are silently blocked — this is the most common reason calls drop immediately.
- The Twilio number you're assigned can receive inbound calls without restriction.
- Each recording, transcription, and minute of call time deducts from your credits.

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/Meenakshi007-max/telebot.git
cd telebot
```

### 2. Create a virtual environment and install dependencies

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file and fill in your credentials:

```bash
cp .env.example .env
```

Open `.env` and set:

```env
SARVAM_API_KEY=sk_...            # from dashboard.sarvam.ai
BASE_URL=https://api.sarvam.ai
NGROK_URL=https://your-subdomain.ngrok-free.app   # see step 5
TWILIO_ACCOUNT_SID=ACxxxxxxxx   # from console.twilio.com
TWILIO_AUTH_TOKEN=xxxxxxxx
TWILIO_PHONE_NUMBER=+1xxxxxxxxxx
PORT=3000
```

### 4. Start the Flask server

```bash
source venv/bin/activate   # if not already active
python api.py
```

You should see:
```
INFO:__main__:Starting Server On Port 3000
INFO:__main__:Webhook URL: https://your-subdomain.ngrok-free.app/voice
```

### 5. Start ngrok (in a separate terminal)

```bash
ngrok http 3000
```

> **The port number (`3000`) must match `PORT` in your `.env` exactly.**
> A common mistake is running `ngrok http 80` (ngrok's default hint) which tunnels to the wrong port — Twilio will get "connection refused" on the webhook and the call drops immediately.

ngrok will print something like:

```
Forwarding  https://abc123.ngrok-free.app -> http://localhost:3000
```

Copy that HTTPS URL and paste it as `NGROK_URL` in your `.env`, then **restart the Flask server** so it picks up the new URL.

> **Free plan caveat:** The URL is random and changes every time you restart ngrok. You must update `NGROK_URL` in `.env` *and* the Twilio webhook (Step 6) after every restart. To avoid this, get a **free static domain** at https://dashboard.ngrok.com/domains and start ngrok as:
> ```bash
> ngrok http --url=your-static-domain.ngrok-free.app 3000
> ```
> This gives you a permanent URL — update `.env` and Twilio once and never touch it again.

### 6. Configure the Twilio webhook

1. Go to [Twilio Console → Phone Numbers → Manage → Active Numbers](https://console.twilio.com/us1/develop/phone-numbers/manage/active)
2. Click your phone number
3. Under **Voice & Fax → A Call Comes In**, set:
   - **Webhook**: `https://your-ngrok-url/voice`
   - **HTTP Method**: `POST`
4. Save.

### 7. Verify your phone number (free trial only)

1. Go to [Twilio Console → Verified Caller IDs](https://console.twilio.com/us1/develop/phone-numbers/manage/verified)
2. Add the phone number you will **call from** (your mobile number)
3. Twilio will call or SMS that number with a code to confirm

This step is mandatory on the free trial. Without it, Twilio silently rejects your outbound call attempt and the call drops immediately.

### 8. Make a call

Call your Twilio number from your verified phone. The bot will:
1. Greet you and ask you to speak
2. Record up to 30 seconds (or press `#` to stop early)
3. Transcribe your speech via Sarvam STT
4. Reply via Sarvam TTS
5. Ask for your next question

---

## Code Walkthrough

### [api.py](api.py) — the entire application in one file

| Section | Lines | What it does |
|---|---|---|
| Config | 37–44 | Reads credentials from environment variables |
| `GET /` | 74–81 | Health-check endpoint — confirms server is running |
| `GET /audio/<filename>` | 87–98 | Serves the generated `.wav` files so Twilio can download and play them |
| `POST /voice` | 104–137 | Entry point for every incoming call. Returns TwiML XML that greets the caller and starts recording |
| `POST /process-audio` | 143–220 | Called by Twilio after each recording. Orchestrates the full STT → bot → TTS pipeline |
| `download_audio()` | 226–255 | Downloads the recorded `.wav` from Twilio's servers using Basic Auth |
| `speech_to_text()` | 261–307 | Saves audio to a temp file, sends it to Sarvam `saaras:v3`, returns transcript string |
| `process_bot_logic()` | 313–335 | Simple keyword matcher — returns a canned response based on what the caller said |
| `text_to_speech()` | 341–379 | Sends reply text to Sarvam `bulbul:v3`, saves the audio to `generated_audio/`, returns its public URL |
| `send_voice_response()` | 385–399 | Helper — wraps a plain text message in TwiML `<Say>` + `<Hangup>` for error cases |
| `send_audio_response()` | 405–432 | Helper — builds TwiML to play generated audio then re-record the next question |

### TwiML — what it is and why

TwiML (Twilio Markup Language) is XML that tells Twilio what to do during a call. Flask returns TwiML as the HTTP response body. Key verbs used here:

- `<Say>` — text-to-speech using Twilio's built-in voices (used for greetings and error messages)
- `<Record>` — records caller audio and posts it to an `action` URL when done
- `<Play>` — plays an audio file from a URL
- `<Hangup>` — ends the call

---

## Troubleshooting

### Call drops immediately
- Most likely cause on free trial: **your number is not verified**. Add it at Twilio Console → Verified Caller IDs.
- Check your ngrok terminal — is it still running? Twilio needs a live tunnel.
- Check Flask logs for any Python errors on startup.

### Bot says "I could not understand your speech"
- The recording was too short or silent. Speak clearly after the beep.
- Check Flask logs for `STT Error` — could be a Sarvam API key issue.

### Bot says "Failed generating voice response"
- Check Flask logs for `TTS Error`.
- Verify `SARVAM_API_KEY` is correct in `.env`.
- Verify `NGROK_URL` is current — if ngrok restarted, the URL changed.

### Twilio webhook shows 11200 error
- Twilio couldn't reach your webhook URL.
- Make sure ngrok is running and `NGROK_URL` in `.env` matches the current ngrok URL exactly (no trailing slash).
- Make sure Flask is running on the same port ngrok is tunneling.

### Audio plays but sounds wrong / garbled
- Sarvam TTS produces 22050 Hz mono WAV. Twilio expects 8000 Hz µ-law for best quality, but will accept standard WAV. This shouldn't cause issues but note the format difference.

---

## Project Structure

```
.
├── api.py              # Main Flask application
├── requirements.txt    # Python dependencies
├── .env                # Your credentials (never commit this)
├── .env.example        # Template — safe to commit
├── .gitignore          # Excludes .env, audio files, venv
├── README.md           # This file
└── generated_audio/    # Auto-created at runtime; holds TTS .wav files
```

---

## Next Steps / Potential Improvements

- **Hindi support**: Change `target_language_code` in `text_to_speech()` from `"en-IN"` to `"hi-IN"` and update `process_bot_logic()` to match Hindi keywords (Sarvam STT already handles Hindi with `saaras:v3`)
- **LLM integration**: Replace the keyword-matching `process_bot_logic()` with a call to Claude or GPT-4 for open-ended conversation
- **Conversation memory**: Pass conversation history to the LLM so responses are contextual
- **Production deployment**: Deploy Flask to a cloud server (Railway, Render, EC2) so you don't need ngrok
- **Graceful exit**: Detect keywords like "goodbye" / "bye" and respond with `<Hangup>` to end the call cleanly
