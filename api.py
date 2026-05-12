import os
import uuid
import logging
import requests

from flask import Flask, request, Response, send_file
from twilio.twiml.voice_response import VoiceResponse
from twilio.rest import Client
from dotenv import load_dotenv

from sarvamai import SarvamAI
from sarvamai.play import save

# ======================================================
# LOAD ENV
# ======================================================

load_dotenv()

# ======================================================
# LOGGING
# ======================================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ======================================================
# FLASK APP
# ======================================================

app = Flask(__name__)

# ======================================================
# CONFIG
# ======================================================

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE = os.getenv("TWILIO_PHONE")

NGROK_URL = os.getenv("NGROK_URL")

SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")

# ======================================================
# TWILIO CLIENT
# ======================================================

twilio_client = Client(
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN
)

# ======================================================
# SARVAM CLIENT
# ======================================================

sarvam_client = SarvamAI(
    api_subscription_key=SARVAM_API_KEY
)

# ======================================================
# AUDIO DIRECTORY
# ======================================================

AUDIO_DIR = "generated_audio"

os.makedirs(AUDIO_DIR, exist_ok=True)

# ======================================================
# HOME ROUTE
# ======================================================

@app.route("/", methods=["GET"])
def home():

    return {
        "status": "running",
        "message": "Twilio + Sarvam Voice Bot Running",
        "webhook": f"{NGROK_URL}/voice"
    }, 200

# ======================================================
# SERVE AUDIO FILE
# ======================================================

@app.route("/audio/<filename>")
def serve_audio(filename):

    filepath = os.path.join(
        AUDIO_DIR,
        filename
    )

    return send_file(
        filepath,
        mimetype="audio/wav"
    )

# ======================================================
# VOICE WEBHOOK
# ======================================================

@app.route("/voice", methods=["POST"])
def voice():

    try:

        logger.info("Incoming Call")

        response = VoiceResponse()

        response.say(
            "Hello Princess. I am your AI voice assistant. Please speak after the beep.",
            voice="alice"
        )

        response.record(
            max_length=30,
            finish_on_key="#",
            action=f"{NGROK_URL}/process-audio",
            method="POST",
            transcribe=False
        )

        return Response(
            str(response),
            mimetype="text/xml"
        )

    except Exception as e:

        logger.error(f"Voice Route Error: {str(e)}")

        return send_voice_response(
            "An error occurred."
        )

# ======================================================
# PROCESS AUDIO
# ======================================================

@app.route("/process-audio", methods=["POST"])
def process_audio():

    try:

        logger.info("Processing Audio")

        recording_url = request.form.get("RecordingUrl")

        logger.info(f"Recording URL: {recording_url}")

        if not recording_url:

            return send_voice_response(
                "No recording received."
            )

        # ==========================================
        # DOWNLOAD TWILIO AUDIO
        # ==========================================

        audio_data = download_audio(recording_url)

        if not audio_data:

            return send_voice_response(
                "Failed to download recording."
            )

        # ==========================================
        # SPEECH TO TEXT
        # ==========================================

        user_text = speech_to_text(audio_data)

        logger.info(f"User Text: {user_text}")

        if not user_text:

            return send_voice_response(
                "I could not understand your speech."
            )

        # ==========================================
        # BOT RESPONSE
        # ==========================================

        bot_response = process_bot_logic(user_text)

        logger.info(f"Bot Response: {bot_response}")

        # ==========================================
        # TEXT TO SPEECH
        # ==========================================

        audio_url = text_to_speech(bot_response)

        logger.info(f"Generated Audio URL: {audio_url}")

        if not audio_url:

            return send_voice_response(
                "Failed generating voice response."
            )

        # ==========================================
        # RETURN AUDIO RESPONSE
        # ==========================================

        return send_audio_response(audio_url)

    except Exception as e:

        logger.error(f"Process Audio Error: {str(e)}")

        return send_voice_response(
            "An error occurred while processing your request."
        )

# ======================================================
# DOWNLOAD TWILIO RECORDING
# ======================================================

def download_audio(recording_url):

    try:

        wav_url = f"{recording_url}.wav"

        response = requests.get(
            wav_url,
            auth=(
                TWILIO_ACCOUNT_SID,
                TWILIO_AUTH_TOKEN
            ),
            timeout=30
        )

        logger.info(f"Download Status: {response.status_code}")

        if response.status_code == 200:

            logger.info("Audio Download Success")

            return response.content

        return None

    except Exception as e:

        logger.error(f"Download Audio Error: {str(e)}")

        return None

# ======================================================
# SPEECH TO TEXT
# ======================================================

def speech_to_text(audio_data):

    try:

        temp_filename = "temp_audio.wav"

        # SAVE TEMP AUDIO

        with open(temp_filename, "wb") as f:
            f.write(audio_data)

        logger.info("Sending Audio To Sarvam STT")

        # SARVAM STT

        response = sarvam_client.speech_to_text.transcribe(
            file=open(temp_filename, "rb"),
            model="saaras:v3",
            mode="transcribe"
        )

        logger.info(f"STT Response: {response}")

        # DELETE TEMP FILE

        os.remove(temp_filename)

        # EXTRACT TRANSCRIPT

        if hasattr(response, "transcript"):

            return response.transcript

        if isinstance(response, dict):

            return response.get(
                "transcript",
                ""
            )

        return ""

    except Exception as e:

        logger.error(f"STT Error: {str(e)}")

        return ""

# ======================================================
# BOT LOGIC
# ======================================================

def process_bot_logic(user_query):

    user_query = user_query.lower()

    if "hello" in user_query:

        return "Hello Princess. How can I help you today?"

    elif "your name" in user_query:

        return "I am your AI voice assistant powered by Twilio and Sarvam."

    elif "weather" in user_query:

        return "I currently do not have weather information."

    elif "who are you" in user_query:

        return "I am an AI voice bot built using Flask, Twilio and Sarvam AI."

    else:

        return f"You said {user_query}. I understood your request successfully."

# ======================================================
# TEXT TO SPEECH
# ======================================================

def text_to_speech(text):

    try:

        filename = f"{uuid.uuid4()}.wav"

        filepath = os.path.join(
            AUDIO_DIR,
            filename
        )

        logger.info("Sending Text To Sarvam TTS")

        # SARVAM TTS

        audio = sarvam_client.text_to_speech.convert(
            target_language_code="en-IN",
            text=text,
            model="bulbul:v3",
            speaker="shubh"
        )

        # SAVE AUDIO FILE

        save(audio, filepath)

        # PUBLIC URL

        public_url = f"{NGROK_URL}/audio/{filename}"

        logger.info(f"Audio Saved: {public_url}")

        return public_url

    except Exception as e:

        logger.error(f"TTS Error: {str(e)}")

        return None

# ======================================================
# SIMPLE VOICE RESPONSE
# ======================================================

def send_voice_response(message):

    response = VoiceResponse()

    response.say(
        message,
        voice="alice"
    )

    response.hangup()

    return Response(
        str(response),
        mimetype="text/xml"
    )

# ======================================================
# PLAY GENERATED AUDIO
# ======================================================

def send_audio_response(audio_url):

    response = VoiceResponse()

    # PLAY GENERATED AUDIO

    response.play(audio_url)

    # ASK NEXT QUESTION

    response.say(
        "Please ask your next question after the beep.",
        voice="alice"
    )

    # RECORD AGAIN

    response.record(
        max_length=30,
        finish_on_key="#",
        action=f"{NGROK_URL}/process-audio",
        method="POST"
    )

    return Response(
        str(response),
        mimetype="text/xml"
    )

# ======================================================
# GLOBAL ERROR HANDLER
# ======================================================

@app.errorhandler(Exception)
def handle_error(error):

    logger.error(f"Unhandled Error: {str(error)}")

    return send_voice_response(
        "An error occurred. Please try again later."
    )

# ======================================================
# MAIN
# ======================================================

if __name__ == "__main__":

    port = int(
        os.getenv("PORT", 3000)
    )

    logger.info(
        f"Starting Server On Port {port}"
    )

    logger.info(
        f"Webhook URL: {NGROK_URL}/voice"
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
    