import asyncio
import importlib.util
import io
import os
import re
import uuid
from flask import Flask, Response, jsonify, render_template, request

from assistant import (
    get_ai_mode,
    get_answer,
    load_env_file,
    synthesize_sarvam_tts,
    to_spoken_text,
    transcribe_audio,
)
from database import (
    add_knowledge,
    clear_history,
    count_knowledge,
    get_history,
    init_db,
    list_knowledge,
    save_message,
    search_knowledge,
)

load_env_file()

app = Flask(__name__)
app.json.ensure_ascii = False

init_db()

EDGE_TTS_AVAILABLE = importlib.util.find_spec("edge_tts") is not None
TTS_ENABLED = os.environ.get("TTS_ENABLED", "true").strip().lower() not in ("0", "false", "no")

VOICE_MAP = {
    ("en", "female"): os.environ.get("VOICE_EN_FEMALE", "en-IN-NeerjaNeural"),
    ("en", "male"): os.environ.get("VOICE_EN_MALE", "en-IN-PrabhatNeural"),
    ("te", "female"): os.environ.get("VOICE_TE_FEMALE", "te-IN-ShrutiNeural"),
    ("te", "male"): os.environ.get("VOICE_TE_MALE", "te-IN-MohanNeural"),
    ("hi", "female"): os.environ.get("VOICE_HI_FEMALE", "hi-IN-SwaraNeural"),
    ("hi", "male"): os.environ.get("VOICE_HI_MALE", "hi-IN-MadhurNeural"),
}

SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{6,64}$")


def _sarvam_enabled():
    return bool(
        os.environ.get("SARVAM_API_KEY", "").strip()
        or os.environ.get("SARVAMAI_API_KEY", "").strip()
    )


def _active_tts_engine():
    if not TTS_ENABLED:
        return "browser"
    if _sarvam_enabled():
        return "sarvam-tts"
    if EDGE_TTS_AVAILABLE:
        return "edge-tts"
    return "browser"


def _clean_session_id(value):
    candidate = str(value or "").strip()
    if SESSION_ID_RE.match(candidate):
        return candidate
    return uuid.uuid4().hex[:16]


def _rate_to_edge_param(rate_value):
    try:
        rate = float(rate_value)
    except (TypeError, ValueError):
        rate = 1.0
    rate = max(0.75, min(1.35, rate))
    pct = round((rate - 1.0) * 100)
    return f"{pct:+d}%"


async def _synthesize_edge_tts(text, voice, rate_param):
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate_param)
    buffer = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio":
            buffer.write(chunk["data"])
    return buffer.getvalue()


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "ai_mode": get_ai_mode(),
        "tts_engine": _active_tts_engine(),
        "server_stt": _sarvam_enabled() or bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "knowledge_count": count_knowledge(),
        "voices": {
            "en": {"female": VOICE_MAP[("en", "female")], "male": VOICE_MAP[("en", "male")]},
            "te": {"female": VOICE_MAP[("te", "female")], "male": VOICE_MAP[("te", "male")]},
            "hi": {"female": VOICE_MAP[("hi", "female")], "male": VOICE_MAP[("hi", "male")]},
        },
    })


@app.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    message = (payload.get("message") or "").strip()
    language = payload.get("language", "auto")
    session_id = _clean_session_id(payload.get("session_id"))

    if not message:
        return jsonify({
            "reply": "Please speak or type a question.",
            "spoken_reply": "Please speak or type a question.",
            "sources": [],
            "session_id": session_id,
        }), 400

    history = get_history(session_id, limit=8)
    matches = search_knowledge(message, limit=4)
    result = get_answer(message, language, matches, history=history)

    save_message(session_id, "user", message, result["language"])
    save_message(session_id, "assistant", result["spoken_reply"], result["language"])

    result["session_id"] = session_id
    return jsonify(result)


@app.post("/api/tts")
def tts():
    engine = _active_tts_engine()
    if engine == "browser":
        return jsonify({
            "error": "Neural server TTS is not enabled. Use browser speech synthesis fallback.",
            "fallback": True,
        }), 501

    payload = request.get_json(silent=True) or {}
    raw_text = (payload.get("text") or "").strip()
    language = payload.get("language")
    if language not in ("en", "te", "hi"):
        language = "en"
    gender = "male" if payload.get("gender") == "male" else "female"
    rate_value = payload.get("rate", 1.0)

    text = to_spoken_text(raw_text)[:1200]
    if not text:
        return jsonify({"error": "text is required"}), 400

    # Try Sarvam Bulbul TTS first when SARVAM_API_KEY is configured
    if _sarvam_enabled():
        try:
            audio_bytes, mime_type = synthesize_sarvam_tts(
                text=text,
                language=language,
                gender=gender,
                pace=rate_value,
            )
            return Response(
                audio_bytes,
                mimetype=mime_type,
                headers={
                    "Cache-Control": "no-store",
                    "X-TTS-Engine": "sarvam-tts",
                },
            )
        except Exception as exc:
            if not EDGE_TTS_AVAILABLE:
                return jsonify({"error": f"Sarvam TTS failed: {exc}", "fallback": True}), 503

    # Fallback to edge-tts when installed
    if EDGE_TTS_AVAILABLE:
        voice = VOICE_MAP.get((language, gender), VOICE_MAP[("en", "female")])
        rate_param = _rate_to_edge_param(rate_value)
        try:
            audio_bytes = asyncio.run(_synthesize_edge_tts(text, voice, rate_param))
            if not audio_bytes:
                raise RuntimeError("Empty audio generated")
            return Response(
                audio_bytes,
                mimetype="audio/mpeg",
                headers={
                    "Cache-Control": "no-store",
                    "X-TTS-Engine": "edge-tts",
                    "X-TTS-Voice": voice,
                },
            )
        except Exception as exc:
            return jsonify({"error": f"TTS synthesis failed: {exc}", "fallback": True}), 503

    return jsonify({"error": "No server TTS available", "fallback": True}), 501


@app.post("/api/transcribe")
def transcribe():
    if not (_sarvam_enabled() or os.environ.get("GEMINI_API_KEY", "").strip()):
        return jsonify({
            "error": "Server transcription requires SARVAM_API_KEY or GEMINI_API_KEY in .env.",
            "fallback": True,
        }), 501

    audio_file = request.files.get("audio")
    if not audio_file:
        return jsonify({"error": "audio file is required"}), 400

    language = request.form.get("language", "auto")
    if language not in ("auto", "en", "te", "hi"):
        language = "auto"
    mime_type = (audio_file.mimetype or "audio/webm").split(";")[0].strip()
    audio_bytes = audio_file.read()
    if not audio_bytes:
        return jsonify({"error": "empty audio upload"}), 400

    try:
        transcript = transcribe_audio(audio_bytes, mime_type=mime_type, language=language)
        return jsonify({"transcript": transcript})
    except Exception as exc:
        return jsonify({"error": f"Transcription failed: {exc}"}), 502


@app.get("/api/history/<session_id>")
def read_history(session_id):
    if not SESSION_ID_RE.match(session_id):
        return jsonify({"messages": []})
    return jsonify({"messages": get_history(session_id, limit=40)})


@app.delete("/api/history/<session_id>")
def delete_history(session_id):
    if SESSION_ID_RE.match(session_id):
        clear_history(session_id)
    return jsonify({"status": "cleared"})


@app.get("/api/topics")
def topics():
    return jsonify({
        "topics": [
            {
                "id": "careers",
                "label": "Tourism careers",
                "label_te": "పర్యాటక రంగ కెరీర్లు",
                "label_hi": "पर्यटन क्षेत्र में करियर",
                "prompt": "How can I build a career in tourism, hospitality, or travel in India?",
                "prompt_te": "భారతదేశంలో పర్యాటకం, ఆతిథ్యం లేదా ప్రయాణ రంగంలో కెరీర్‌ను ఎలా నిర్మించుకోవాలి?",
                "prompt_hi": "भारत में पर्यटन, आतिथ्य या यात्रा क्षेत्र में करियर कैसे बनाएँ?",
            },
            {
                "id": "tourism",
                "label": "Tourism information",
                "label_te": "పర్యాటక సమాచారం",
                "label_hi": "पर्यटन जानकारी",
                "prompt": "Suggest tourism destinations in Andhra Pradesh and Telangana",
                "prompt_te": "ఆంధ్రప్రదేశ్ మరియు తెలంగాణలోని పర్యాటక ప్రదేశాలను సూచించండి",
                "prompt_hi": "आंध्र प्रदेश और तेलंगाना के पर्यटन स्थलों के बारे में बताइए",
            },
            {
                "id": "culture",
                "label": "Indian cultural heritage",
                "label_te": "భారతీయ సంస్కృతి మరియు వారసత్వం",
                "label_hi": "भारतीय संस्कृति और विरासत",
                "prompt": "Tell me about Indian cultural heritage, arts, and traditions",
                "prompt_te": "భారతీయ సంస్కృతి, కళలు మరియు సంప్రదాయాల గురించి చెప్పండి",
                "prompt_hi": "भारतीय सांस्कृतिक विरासत के बारे में बताइए",
            },
            {
                "id": "telangana",
                "label": "Telangana tourism",
                "label_te": "తెలంగాణ పర్యాటకం",
                "label_hi": "तेलंगाना पर्यटन",
                "prompt": "Suggest cultural and historic places to visit in Telangana",
                "prompt_te": "తెలంగాణలో సందర్శించదగిన సాంస్కృతిక మరియు చారిత్రక ప్రదేశాలను సూచించండి",
                "prompt_hi": "तेलंगाना में घूमने के लिए सांस्कृतिक और ऐतिहासिक स्थान सुझाइए",
            },
        ]
    })


# Local-only endpoints for inspecting/adding curated content. Protect before public deployment.
@app.get("/api/admin/knowledge")
def get_knowledge():
    return jsonify({"items": list_knowledge()})


@app.post("/api/admin/knowledge")
def create_knowledge():
    payload = request.get_json(silent=True) or {}
    required = ["title", "category", "content"]
    if any(not str(payload.get(k, "")).strip() for k in required):
        return jsonify({"error": "title, category and content are required"}), 400
    item_id = add_knowledge(
        title=payload["title"].strip(),
        category=payload["category"].strip(),
        content=payload["content"].strip(),
        keywords=str(payload.get("keywords", "")).strip(),
        title_te=str(payload.get("title_te", "")).strip(),
        content_te=str(payload.get("content_te", "")).strip(),
        title_hi=str(payload.get("title_hi", "")).strip(),
        content_hi=str(payload.get("content_hi", "")).strip(),
    )
    return jsonify({"id": item_id, "status": "created"}), 201


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "true").strip().lower() in ("1", "true", "yes")
    app.run(debug=debug, host=host, port=port)
