import base64
import json
import os
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path

TELUGU_RANGE = re.compile(r"[\u0C00-\u0C7F]")
HINDI_RANGE = re.compile(r"[\u0900-\u097F]")
THINK_TAG = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
MARKDOWN_BOLD = re.compile(r"\*\*(.*?)\*\*")
MARKDOWN_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.*?)(?<!\*)\*(?!\*)")
MARKDOWN_HEADING = re.compile(r"^\s*#{1,6}\s*", re.MULTILINE)
BULLET_LINE = re.compile(r"^\s*[-*•]\s+", re.MULTILINE)
MULTI_SPACE = re.compile(r"[ \t]+")
MULTI_NEWLINE = re.compile(r"\n{2,}")

SYSTEM_PROMPT = """You are Yuva Nex, a warm, helpful, multilingual AI voice assistant for Andhra Pradesh and Telangana.
You help users with:
1. Tourism careers, internships, youth opportunities, and skill development
2. Andhra Pradesh and Telangana tourism destinations and travel inspiration
3. Indian culture, heritage, arts, crafts, and traditions

Voice style rules:
- Keep answers concise and natural for spoken audio (around 2 to 4 short sentences unless the user asks for deep detail).
- Do NOT use markdown symbols like **, *, #, or tables.
- Always respond in the requested language: natural Telugu script for 'te', natural Hindi in Devanagari for 'hi', or clear Indian-friendly English for 'en'.
- Ground factual claims about Andhra Pradesh and Telangana in the provided local knowledge context when relevant.
- Remind users briefly to verify current job deadlines, timings, or ticket details on official websites when giving actionable travel or career guidance.
"""


def _get_sarvam_key():
    return (
        os.environ.get("SARVAM_API_KEY", "").strip()
        or os.environ.get("SARVAMAI_API_KEY", "").strip()
    )


def load_env_file(env_path=None):
    """Lightweight .env loader (handles UTF-8 BOM from Windows editors)."""
    path = Path(env_path) if env_path else Path(__file__).with_name(".env")
    if not path.exists():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


def get_ai_mode():
    if _get_sarvam_key():
        return "sarvam"
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini"
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return "openai"
    return "local-rag"


def detect_language(message, requested="auto"):
    if requested in ("en", "te", "hi"):
        return requested
    text = message or ""
    if TELUGU_RANGE.search(text):
        return "te"
    if HINDI_RANGE.search(text):
        return "hi"
    return "en"


def to_spoken_text(text):
    """Convert display reply text into clean, natural text ready for TTS playback."""
    cleaned = THINK_TAG.sub("", text or "")
    cleaned = MARKDOWN_BOLD.sub(r"\1", cleaned)
    cleaned = MARKDOWN_ITALIC.sub(r"\1", cleaned)
    cleaned = MARKDOWN_HEADING.sub("", cleaned)
    cleaned = BULLET_LINE.sub("", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = cleaned.replace("·", ",")
    cleaned = MULTI_NEWLINE.sub(". ", cleaned)
    cleaned = cleaned.replace("\n", " ")
    cleaned = re.sub(r"\.\s*\.", ".", cleaned)
    cleaned = MULTI_SPACE.sub(" ", cleaned).strip()
    return cleaned


def _detect_intent(message):
    text = (message or "").lower().strip()
    normalized = re.sub(r"[^\w\s\u0900-\u097F\u0C00-\u0C7F]", "", text)
    words = set(normalized.split())

    greetings = {
        "hi", "hello", "hey", "namaste", "namaskaram", "hii",
        "నమస్కారం", "హలో", "హాయ్", "నమస్తే",
        "नमस्ते", "नमस्कार", "हैलो", "हाय",
    }
    thanks = {"thanks", "thank", "thankyou", "dhanyavadalu", "ధన్యవాదాలు", "థాంక్స్", "धन्यवाद", "शुक्रिया"}
    bye = {"bye", "goodbye", "exit", "quit", "వెళ్తున్నా", "బై", "సెలవు", "अलविदा", "बाय"}

    if any(phrase in normalized for phrase in (
        "who are you", "what can you do", "your name", "నువ్వు ఎవరు", "ఏమి చేయగలవు",
        "तुम कौन हो", "आप कौन हैं", "क्या कर सकते हो",
    )):
        return "identity"
    if any(phrase in normalized for phrase in (
        "good morning", "good afternoon", "good evening", "శుభోదయం", "శుభ సాయంత్రం",
        "सुप्रभात", "शुभ प्रभात",
    )):
        return "greeting"
    if words & greetings and len(words) <= 4:
        return "greeting"
    if (words & thanks or "thank you" in normalized) and len(words) <= 5:
        return "thanks"
    if words & bye and len(words) <= 4:
        return "goodbye"
    return None


def _intent_reply(intent, lang):
    if lang == "hi":
        replies = {
            "greeting": (
                "नमस्कार! मैं युवा नेक्स हूँ, आपका पर्यटन और करियर मार्गदर्शन सहायक। "
                "आप पर्यटन, अवसरों या भारतीय संस्कृति के बारे में पूछ सकते हैं।"
            ),
            "identity": (
                "मैं युवा नेक्स हूँ। मैं हिंदी, तेलुगु और अंग्रेज़ी में पर्यटन, करियर "
                "और भारतीय सांस्कृतिक विरासत के बारे में जानकारी दे सकता हूँ।"
            ),
            "thanks": "आपका स्वागत है! कुछ और जानना हो तो पूछिए।",
            "goodbye": "अलविदा! फिर कभी युवा नेक्स से बात कीजिए।",
        }
        return replies.get(intent)

    if lang == "te":
        replies = {
            "greeting": (
                "నమస్కారం! నేను యువా నెక్స్, మీ ఆంధ్రప్రదేశ్ వాయిస్ సహాయకుడిని. "
                "యువత అవకాశాలు, పర్యాటక ప్రదేశాలు లేదా సంస్కృతి గురించి ఏదైనా అడగండి."
            ),
            "identity": (
                "నేను యువా నెక్స్ వాయిస్ ఏజెంట్. తెలుగు, హిందీ మరియు ఇంగ్లీష్‌లో పర్యాటకం, "
                "కెరీర్ అవకాశాలు మరియు భారతీయ సాంస్కృతిక వారసత్వం గురించి సమాచారం ఇస్తాను."
            ),
            "thanks": "మీకు స్వాగతం! మరేదైనా తెలుసుకోవాలనుకుంటే ఎప్పుడైనా అడగండి.",
            "goodbye": "సెలవు! మీకు శుభం కలగాలి. మళ్లీ ఎప్పుడైనా యువా నెక్స్‌తో మాట్లాడండి.",
        }
        return replies.get(intent)

    replies = {
        "greeting": (
            "Namaskaram! I am Yuva Nex, your Andhra Pradesh AI voice companion. "
            "Ask me about careers, Andhra Pradesh or Telangana tourism, or Indian cultural heritage."
        ),
        "identity": (
            "I am Yuva Nex, a multilingual AI voice agent for Andhra Pradesh and Telangana. "
            "I can chat in English, Telugu, or Hindi about careers, tourism, and cultural heritage."
        ),
        "thanks": "You're welcome! Let me know if you'd like to explore anything else about Andhra Pradesh or Telangana.",
        "goodbye": "Goodbye! Feel free to come back and talk to Yuva Nex anytime.",
    }
    return replies.get(intent)


def _format_context(matches):
    if not matches:
        return "No matching entries in local knowledge base."
    blocks = []
    for item in matches:
        te_part = f"\nTelugu: {item['content_te']}" if item.get("content_te") else ""
        hi_part = f"\nHindi: {item['content_hi']}" if item.get("content_hi") else ""
        blocks.append(f"- {item['title']} ({item['category']}): {item['content']}{te_part}{hi_part}")
    return "\n".join(blocks)


def _call_sarvam_chat(message, lang, matches, history):
    api_key = _get_sarvam_key()
    model = os.environ.get("SARVAM_CHAT_MODEL", "sarvam-105b-conversations").strip() or "sarvam-105b-conversations"
    base_url = os.environ.get("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")

    lang_instruction = {
        "te": "Respond strictly in natural Telugu script.",
        "hi": "Respond strictly in natural Hindi using Devanagari script.",
    }.get(lang, "Respond in clear, friendly Indian English.")
    context_text = _format_context(matches)

    messages = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n{lang_instruction}\n\nLocal context:\n{context_text}"}
    ]
    for turn in (history or [])[-6:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        content = (turn.get("content") or "").strip()
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 450,
    }

    endpoints = [f"{base_url}/v2/chat/completions", f"{base_url}/v1/chat/completions"]
    last_error = None
    for url in endpoints:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "api-subscription-key": api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            if not choices:
                raise ValueError("Sarvam returned no choices")
            raw_text = (choices[0].get("message") or {}).get("content", "") or ""
            text = THINK_TAG.sub("", raw_text).strip()
            if not text:
                raise ValueError("Sarvam returned empty content")
            return text
        except urllib.error.HTTPError as err:
            last_error = err
            if err.code in (404, 405):
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("Sarvam chat request failed")


def synthesize_sarvam_tts(text, language="en", gender="female", pace=1.0):
    """Synthesize speech using Sarvam Bulbul TTS. Returns (audio_bytes, mime_type)."""
    api_key = _get_sarvam_key()
    if not api_key:
        raise RuntimeError("SARVAM_API_KEY is not configured")

    base_url = os.environ.get("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
    model = os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3").strip() or "bulbul:v3"
    target_lang = {"te": "te-IN", "hi": "hi-IN"}.get(language, "en-IN")

    if language == "hi":
        speaker_key = "SARVAM_SPEAKER_HI_MALE" if gender == "male" else "SARVAM_SPEAKER_HI_FEMALE"
        fallback_speaker = (
            os.environ.get("SARVAM_SPEAKER_MALE", "vijay")
            if gender == "male"
            else os.environ.get("SARVAM_SPEAKER_FEMALE", "shruti")
        )
        speaker = os.environ.get(speaker_key, fallback_speaker).strip() or fallback_speaker
    elif gender == "male":
        speaker = os.environ.get("SARVAM_SPEAKER_MALE", "vijay").strip() or "vijay"
    else:
        speaker = os.environ.get("SARVAM_SPEAKER_FEMALE", "shruti").strip() or "shruti"

    try:
        pace_val = max(0.5, min(2.0, float(pace)))
    except (TypeError, ValueError):
        pace_val = 1.0

    clean_text = to_spoken_text(text)[:2400]
    if not clean_text:
        raise ValueError("text is empty")

    payload = {
        "inputs": [clean_text],
        "target_language_code": target_lang,
        "speaker": speaker,
        "model": model,
        "pace": pace_val,
    }

    req = urllib.request.Request(
        f"{base_url}/text-to-speech",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "api-subscription-key": api_key,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    audios = data.get("audios") or []
    if not audios or not audios[0]:
        raise ValueError("Sarvam TTS returned no audio data")

    return base64.b64decode(audios[0]), "audio/wav"


def _encode_multipart(fields, file_field, filename, file_bytes, content_type):
    boundary = "----YuvaNexBoundary" + uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        if value is None or value == "":
            continue
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _transcribe_sarvam(audio_bytes, mime_type="audio/webm", language="auto"):
    api_key = _get_sarvam_key()
    base_url = os.environ.get("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")
    model = os.environ.get("SARVAM_STT_MODEL", "saaras:v4").strip() or "saaras:v4"

    ext_map = {
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/mp4": "m4a",
        "audio/ogg": "ogg",
        "audio/flac": "flac",
        "audio/webm": "webm",
    }
    ext = ext_map.get(mime_type.lower(), "webm")
    fields = {"model": model}
    language_codes = {"te": "te-IN", "hi": "hi-IN", "en": "en-IN"}
    if language in language_codes:
        fields["language_code"] = language_codes[language]

    body, content_type = _encode_multipart(
        fields=fields,
        file_field="file",
        filename=f"speech.{ext}",
        file_bytes=audio_bytes,
        content_type=mime_type or "audio/webm",
    )

    req = urllib.request.Request(
        f"{base_url}/speech-to-text",
        data=body,
        headers={
            "Content-Type": content_type,
            "api-subscription-key": api_key,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("transcript") or "").strip()


def _call_gemini(message, lang, matches, history):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    lang_instruction = {
        "te": "Respond strictly in natural Telugu script.",
        "hi": "Respond strictly in natural Hindi using Devanagari script.",
    }.get(lang, "Respond in clear, friendly English.")
    context_text = _format_context(matches)

    contents = []
    for turn in (history or [])[-6:]:
        role = "model" if turn.get("role") == "assistant" else "user"
        text = (turn.get("content") or "").strip()
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})

    user_prompt = (
        f"{lang_instruction}\n\n"
        f"Local knowledge context:\n{context_text}\n\n"
        f"User message: {message}"
    )
    contents.append({"role": "user", "parts": [{"text": user_prompt}]})

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.55,
            "maxOutputTokens": 320,
        },
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidates = data.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini returned no candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise ValueError("Gemini returned empty text")
    return text


def _call_openai(message, lang, matches, history):
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    url = f"{base_url}/chat/completions"

    lang_instruction = {
        "te": "Respond strictly in natural Telugu script.",
        "hi": "Respond strictly in natural Hindi using Devanagari script.",
    }.get(lang, "Respond in clear, friendly English.")
    context_text = _format_context(matches)

    messages = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n{lang_instruction}\n\nContext:\n{context_text}"}
    ]
    for turn in (history or [])[-6:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        content = (turn.get("content") or "").strip()
        if content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.55,
        "max_tokens": 320,
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    choices = data.get("choices") or []
    if not choices:
        raise ValueError("OpenAI-compatible endpoint returned no choices")
    text = (choices[0].get("message") or {}).get("content", "").strip()
    if not text:
        raise ValueError("OpenAI-compatible endpoint returned empty content")
    return text


def _local_rag_reply(lang, matches):
    if matches:
        if lang == "te":
            sections = []
            spoken_parts = []
            for item in matches[:3]:
                title = item.get("title_te") or item["title"]
                body = item.get("content_te") or item["content"]
                sections.append(f"**{title}**\n{body}")
                spoken_parts.append(f"{title}. {body}")
            display = (
                "మీ ప్రశ్నకు సంబంధించిన సమాచారం:\n\n"
                + "\n\n".join(sections)
                + "\n\nప్రయాణం లేదా దరఖాస్తు చేసే ముందు అధికారిక వెబ్‌సైట్లలో తాజా వివరాలు నిర్ధారించుకోండి."
            )
            spoken = " ".join(spoken_parts[:2]) + " దయచేసి తాజా వివరాలను అధికారిక వెబ్‌సైట్లలో నిర్ధారించుకోండి."
            return display, to_spoken_text(spoken)

        if lang == "hi":
            sections = []
            spoken_parts = []
            for item in matches[:3]:
                title = item.get("title_hi") or item["title"]
                body = item.get("content_hi") or item["content"]
                sections.append(f"**{title}**\n{body}")
                spoken_parts.append(f"{title}. {body}")
            display = (
                "आपके प्रश्न से जुड़ी जानकारी:\n\n"
                + "\n\n".join(sections)
                + "\n\nयात्रा या आवेदन से पहले आधिकारिक वेबसाइट पर नवीनतम जानकारी जाँचें।"
            )
            spoken = " ".join(spoken_parts[:2]) + " कृपया आधिकारिक वेबसाइट पर नवीनतम जानकारी जाँचें।"
            return display, to_spoken_text(spoken)

        sections = [f"**{item['title']}**\n{item['content']}" for item in matches[:3]]
        spoken_parts = [f"{item['title']}. {item['content']}" for item in matches[:2]]
        display = (
            "Here is what I found for you:\n\n"
            + "\n\n".join(sections)
            + "\n\nPlease verify current details on official websites before travelling or applying."
        )
        spoken = " ".join(spoken_parts) + " Please verify current details on official websites."
        return display, to_spoken_text(spoken)

    if lang == "te":
        msg = (
            "క్షమించండి, ఈ అంశంపై నా స్థానిక సమాచారంలో సరిపడ వివరాలు లేవు. "
            "యువత అవకాశాలు, అరకు లోయ, విశాఖపట్నం, తిరుపతి లేదా ఆంధ్రప్రదేశ్ సంస్కృతి గురించి అడగండి."
        )
        return msg, msg

    if lang == "hi":
        msg = (
            "क्षमा कीजिए, इस विषय पर मेरी स्थानीय जानकारी में पर्याप्त विवरण नहीं हैं। "
            "आप पर्यटन, करियर के अवसर, हैदराबाद या भारतीय सांस्कृतिक विरासत के बारे में पूछ सकते हैं।"
        )
        return msg, msg

    msg = (
        "I don't have enough details on that yet. Try asking me about youth career opportunities, "
        "internships, Araku Valley, Visakhapatnam, Tirupati, Kuchipudi, or Kalamkari."
    )
    return msg, msg


def get_answer(message, language, matches, history=None):
    """
    Returns dict:
        reply, spoken_reply, sources, language, mode, intent
    """
    lang = detect_language(message, language)
    sources = [
        {
            "title": (
                item.get("title_te") if lang == "te" and item.get("title_te")
                else item.get("title_hi") if lang == "hi" and item.get("title_hi")
                else item["title"]
            ),
            "category": item["category"],
        }
        for item in matches
    ]

    # Fast conversational intents (greetings, thanks, identity, goodbye)
    intent = _detect_intent(message)
    if intent:
        reply = _intent_reply(intent, lang)
        return {
            "reply": reply,
            "spoken_reply": to_spoken_text(reply),
            "sources": [],
            "language": lang,
            "mode": get_ai_mode(),
            "intent": intent,
        }

    # Try configured LLM first for truly conversational voice replies
    mode = get_ai_mode()
    if mode == "sarvam":
        try:
            reply = _call_sarvam_chat(message, lang, matches, history)
            return {
                "reply": reply,
                "spoken_reply": to_spoken_text(reply),
                "sources": sources,
                "language": lang,
                "mode": "sarvam",
                "intent": None,
            }
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError, RuntimeError):
            pass

    if mode == "gemini":
        try:
            reply = _call_gemini(message, lang, matches, history)
            return {
                "reply": reply,
                "spoken_reply": to_spoken_text(reply),
                "sources": sources,
                "language": lang,
                "mode": "gemini",
                "intent": None,
            }
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError):
            pass

    if mode == "openai":
        try:
            reply = _call_openai(message, lang, matches, history)
            return {
                "reply": reply,
                "spoken_reply": to_spoken_text(reply),
                "sources": sources,
                "language": lang,
                "mode": "openai",
                "intent": None,
            }
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError):
            pass

    # Built-in bilingual retrieval fallback (works offline with zero API keys)
    display, spoken = _local_rag_reply(lang, matches)
    return {
        "reply": display,
        "spoken_reply": spoken,
        "sources": sources,
        "language": lang,
        "mode": "local-rag",
        "intent": None,
    }


def transcribe_audio(audio_bytes, mime_type="audio/webm", language="auto"):
    """
    Server-side transcription using Sarvam Saaras STT (preferred when
    SARVAM_API_KEY / SARVAMAI_API_KEY is set) or Gemini multimodal audio API.
    """
    if _get_sarvam_key():
        return _transcribe_sarvam(audio_bytes, mime_type=mime_type, language=language)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Server transcription requires SARVAM_API_KEY or GEMINI_API_KEY in .env")

    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    lang_hint = {
        "te": "The speaker is likely speaking Telugu.",
        "hi": "The speaker is likely speaking Hindi.",
        "en": "The speaker is likely speaking English (Indian accent).",
    }.get(language, "The speaker may be speaking English, Telugu, or Hindi.")
    prompt = f"Transcribe the spoken audio accurately. {lang_hint} Return only the transcript text, nothing else."

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(audio_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 200},
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    return "".join(p.get("text", "") for p in parts).strip()
