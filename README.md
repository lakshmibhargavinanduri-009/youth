# Yuva Nex — Multilingual AI Tourism Voice Assistant

Yuva Nex is a **multilingual tourism and voice assistant** for Andhra Pradesh and Telangana, with guidance on:
- Tourism information and destinations
- Tourism careers, internships, and skill development
- Indian cultural heritage, arts, crafts, and traditions
- Telangana tourism and heritage

## Key Voice Agent Features
- **Interactive AI Voice Orb** with live radial audio visualizer reacting to your microphone and speech state (`idle`, `listening`, `thinking`, `speaking`)
- **Multilingual voice (English `en-IN`, తెలుగు `te-IN`, हिन्दी `hi-IN`)**
  - Push-to-talk via the **Mic button**, **Orb click**, or **`Space`** key
  - **Hands-Free Call Mode** for continuous back-and-forth voice conversation
  - **Barge-in interrupt**: tap the mic or Stop while Yuva Nex is speaking to cut in naturally
- **Dual Text-to-Speech (TTS) Engine**
  - Natural Indian neural voices via `edge-tts` (`en-IN-NeerjaNeural`, `en-IN-PrabhatNeural`, `te-IN-ShrutiNeural`, `te-IN-MohanNeural`)
  - Seamless automatic fallback to the browser's `speechSynthesis` if `edge-tts` is unavailable or offline
- **Voice Controls**: Auto-speak toggle, mic language selection, Male/Female persona, speech speed slider (`0.8×`–`1.3×`), and per-message replay buttons
- **Universal Recording Fallback**: Uses browser Web Speech API (best in Chrome/Edge), with automatic `MediaRecorder` → `/api/transcribe` fallback when `GEMINI_API_KEY` is configured
- **Conversation Memory & SQLite RAG**: Multi-turn session memory saved in SQLite (`conversations` table), English/Telugu starter entries, and curated trilingual Telangana entries
- **Optional LLM Upgrade (Zero Extra SDKs)**: Works with local RAG, or configure Sarvam AI, Gemini, or an OpenAI-compatible provider for conversational responses

## 1. Requirements
- Python 3.10+
- Visual Studio Code
- Chrome or Microsoft Edge recommended (for built-in Web Speech API)

## 2. Run locally

Open the `yuva_nex_vscode` folder in VS Code, then open **Terminal → New Terminal**.

### Windows PowerShell
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** in Chrome or Edge, allow microphone access, and tap the orb to speak!

## 3. AI & Voice Providers (`.env`)
Copy `.env.example` to `.env` and add one of the following:
- **Sarvam AI (recommended for Indian-language chat and voice):**
  ```env
  SARVAM_API_KEY=sk_your_sarvam_api_key_here
  ```
  Automatically enables `sarvam-105b-conversations` chat, **Bulbul** TTS (`bulbul:v3`), and **Saaras** STT (`saaras:v4`). Hindi-specific Bulbul speakers can be configured with `SARVAM_SPEAKER_HI_FEMALE` and `SARVAM_SPEAKER_HI_MALE`. The top-right badge will show **Sarvam AI · Sarvam Voice**.
- **Google Gemini (alternative):**
  ```env
  GEMINI_API_KEY=your_key_here
  ```
- **OpenAI-compatible API (alternative):**
  ```env
  OPENAI_API_KEY=your_key_here
  ```

Restart `python app.py` after editing `.env`. If no key is set, Yuva Nex still works offline using local SQLite RAG and falls back to `edge-tts` or browser speech synthesis.

## 4. Project structure
```text
yuva_nex_vscode/
├── app.py                 # Flask API: chat, neural TTS, transcription, history, topics
├── assistant.py           # Language detection, spoken formatting, intents, Gemini/OpenAI/RAG
├── database.py            # SQLite bilingual knowledge base & conversation memory
├── .env.example           # Optional API & voice configuration template
├── requirements.txt       # Flask + edge-tts
├── templates/
│   └── index.html         # Voice agent UI with interactive orb & call controls
└── static/
    ├── app.js             # STT, live audio visualizer, dual TTS, hands-free loop
    └── style.css          # Gold / dark responsive voice theme
```

## 5. API Endpoints
| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Active AI mode, TTS engine, voice list, knowledge count |
| `POST` | `/api/chat` | Conversational reply with `spoken_reply`, `language`, `sources`, `session_id` |
| `POST` | `/api/tts` | Speech synthesis through Sarvam Bulbul or Edge TTS, with browser speech fallback |
| `POST` | `/api/transcribe` | Server-side audio transcription through Sarvam or Gemini |
| `GET` | `/api/topics` | Starter voice topics with English, Telugu, and Hindi prompts |
| `GET/DELETE` | `/api/history/<session_id>` | Read or clear conversation history |
| `GET/POST` | `/api/admin/knowledge` | List or add curated knowledge (local-only, unauthenticated) |

### Example: Add multilingual knowledge
```bash
curl -X POST http://127.0.0.1:5000/api/admin/knowledge \
  -H "Content-Type: application/json" \
  -d '{"title":"Srisailam","title_te":"శ్రీశైలం","title_hi":"श्रीशैलम","category":"tourism","content":"Srisailam is a pilgrimage and forest destination along the Krishna River.","content_te":"శ్రీశైలం కృష్ణా నది తీరంలోని ప్రసిద్ధ పుణ్యక్షేత్రం.","content_hi":"श्रीशैलम कृष्णा नदी के पास स्थित एक प्रसिद्ध तीर्थ और वन क्षेत्र है।","keywords":"srisailam temple forest krishna"}'
```

## 6. Notes
- If you previously ran the starter version, existing `yuva_nex.db` files auto-migrate on startup. To load the expanded bilingual seed knowledge, delete `yuva_nex.db` once and restart `python app.py`.
- The `/api/admin/knowledge` endpoint has no authentication — keep it local or protect it before deploying publicly.
- Turn `FLASK_DEBUG=false` and use a production WSGI server before deployment.
