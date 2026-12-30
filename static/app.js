(() => {
  const form = document.getElementById("chatForm");
  const input = document.getElementById("messageInput");
  const sendBtn = document.getElementById("sendBtn");
  const messagesEl = document.getElementById("messages");
  const languageSelect = document.getElementById("language");
  const micBtn = document.getElementById("micBtn");
  const voiceOrb = document.getElementById("voiceOrb");
  const orbCaption = document.getElementById("orbCaption");
  const orbCanvas = document.getElementById("orbCanvas");
  const orbCtx = orbCanvas.getContext("2d");
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");
  const voiceBanner = document.getElementById("voiceBanner");
  const voiceBannerLabel = document.getElementById("voiceBannerLabel");
  const interimText = document.getElementById("interimText");
  const interruptBtn = document.getElementById("interruptBtn");
  const callModeBtn = document.getElementById("callModeBtn");
  const clearBtn = document.getElementById("clearBtn");
  const autoSpeakToggle = document.getElementById("autoSpeak");
  const speechRateInput = document.getElementById("speechRate");
  const rateValue = document.getElementById("rateValue");
  const engineBadgeText = document.getElementById("engineBadgeText");
  const eqBars = Array.from(document.querySelectorAll(".eq span"));

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  // Persistent conversation session id
  let sessionId = localStorage.getItem("yuva_nex_session_id");
  if (!sessionId || sessionId.length < 6) {
    sessionId = "yn_" + Math.random().toString(36).slice(2, 12);
    localStorage.setItem("yuva_nex_session_id", sessionId);
  }

  const state = {
    agentState: "idle", // idle | listening | thinking | speaking
    handsFree: false,
    micLang: "en-IN",
    voiceGender: "female",
    rate: 1.0,
    ttsEngine: "browser",
    aiMode: "local-rag",
    serverStt: false,
    recognition: null,
    mediaRecorder: null,
    mediaStream: null,
    audioChunks: [],
    audioContext: null,
    analyser: null,
    freqData: null,
    currentAudio: null,
    ttsAbortController: null,
    playbackToken: 0,
    cancelListen: false,
    activeSpeakBtn: null,
    finalTranscript: "",
    isSending: false,
  };

  // Preload browser speechSynthesis voices
  let browserVoices = [];
  function loadBrowserVoices() {
    if ("speechSynthesis" in window) {
      browserVoices = window.speechSynthesis.getVoices() || [];
    }
  }
  loadBrowserVoices();
  if ("speechSynthesis" in window && "onvoiceschanged" in window.speechSynthesis) {
    window.speechSynthesis.onvoiceschanged = loadBrowserVoices;
  }

  // Fetch server health to discover AI & TTS capabilities
  async function loadHealth() {
    try {
      const resp = await fetch("/api/health");
      if (!resp.ok) throw new Error("health check failed");
      const data = await resp.json();
      state.aiMode = data.ai_mode || "local-rag";
      state.ttsEngine = data.tts_engine || "browser";
      state.serverStt = Boolean(data.server_stt);
      const aiLabel = state.aiMode === "sarvam"
        ? "Sarvam AI"
        : state.aiMode === "gemini"
          ? "Gemini AI"
          : state.aiMode === "openai"
            ? "OpenAI"
            : "Local RAG";
      const ttsLabel = state.ttsEngine === "sarvam-tts"
        ? "Sarvam Voice"
        : state.ttsEngine === "edge-tts"
          ? "Neural Voice"
          : "Browser Voice";
      engineBadgeText.textContent = `${aiLabel} · ${ttsLabel}`;
    } catch {
      engineBadgeText.textContent = "Offline";
    }
  }

  // State & visual updates
  function setAgentState(next, message = "") {
    state.agentState = next;
    voiceOrb.dataset.state = next;
    statusDot.className = `status-dot ${next}`;
    micBtn.classList.toggle("recording", next === "listening");

    if (next === "idle") {
      orbCaption.textContent = state.handsFree ? "CALL ACTIVE" : "TAP TO SPEAK";
      statusText.textContent = message || (state.handsFree ? "Hands-free call ready" : "Ready · Tap the mic or orb to speak");
      voiceBanner.classList.add("hidden");
      voiceBanner.className = "voice-banner hidden";
    } else if (next === "listening") {
      orbCaption.textContent = "LISTENING…";
      statusText.textContent = message || `Listening (${getEffectiveMicLang()})…`;
      voiceBanner.className = "voice-banner";
      voiceBannerLabel.textContent = `Listening (${getMicLanguageLabel()})…`;
      interimText.textContent = message || "Speak now… tap Stop when finished";
      interruptBtn.textContent = "Stop";
    } else if (next === "thinking") {
      orbCaption.textContent = "THINKING…";
      statusText.textContent = message || "Thinking…";
      voiceBanner.className = "voice-banner thinking";
      voiceBannerLabel.textContent = "Yuva Nex is thinking…";
      interimText.textContent = message || "Preparing a voice answer";
      interruptBtn.textContent = "Cancel";
    } else if (next === "speaking") {
      orbCaption.textContent = "SPEAKING…";
      statusText.textContent = message || "Speaking · Tap mic or Stop to interrupt";
      voiceBanner.className = "voice-banner speaking";
      voiceBannerLabel.textContent = "Speaking…";
      interimText.textContent = message || "Playing voice reply";
      interruptBtn.textContent = "Stop";
    }
  }

  function showBannerError(text) {
    voiceBanner.className = "voice-banner error";
    voiceBannerLabel.textContent = "Voice Notice";
    interimText.textContent = text;
    interruptBtn.textContent = "Dismiss";
    setTimeout(() => {
      if (state.agentState === "idle" && voiceBanner.classList.contains("error")) {
        voiceBanner.classList.add("hidden");
      }
    }, 5500);
  }

  function getEffectiveMicLang() {
    const languageCodes = { en: "en-IN", te: "te-IN", hi: "hi-IN" };
    if (languageCodes[languageSelect.value]) return languageCodes[languageSelect.value];
    return state.micLang;
  }

  function getMicLanguageLabel() {
    return {
      "en-IN": "English",
      "te-IN": "తెలుగు",
      "hi-IN": "हिन्दी",
    }[getEffectiveMicLang()] || "English";
  }

  // Animated Orb Canvas (live mic audio reactivity + smooth speaking wave)
  let animPhase = 0;
  function drawOrbVisualizer() {
    const w = orbCanvas.width;
    const h = orbCanvas.height;
    const cx = w / 2;
    const cy = h / 2;
    orbCtx.clearRect(0, 0, w, h);

    let level = 0;
    if (state.agentState === "listening" && state.analyser && state.freqData) {
      state.analyser.getByteFrequencyData(state.freqData);
      let sum = 0;
      for (let i = 0; i < state.freqData.length; i++) sum += state.freqData[i];
      level = Math.min(1, (sum / state.freqData.length) / 95);
      // Drive mini equalizer bars from live audio
      eqBars.forEach((bar, idx) => {
        const bin = state.freqData[Math.min(state.freqData.length - 1, idx * 3 + 1)] || 0;
        const px = 5 + Math.round((bin / 255) * 19);
        bar.style.height = `${px}px`;
      });
    } else if (state.agentState === "speaking") {
      level = 0.35 + 0.25 * Math.sin(animPhase * 4.5);
    } else if (state.agentState === "listening") {
      level = 0.2 + 0.15 * Math.sin(animPhase * 3.8);
      eqBars.forEach((bar, idx) => {
        bar.style.height = `${6 + Math.round(Math.abs(Math.sin(animPhase * 4 + idx)) * 14)}px`;
      });
    }

    if (state.agentState === "listening" || state.agentState === "speaking" || state.agentState === "thinking") {
      const bars = 40;
      const baseRadius = 68;
      const color = state.agentState === "listening"
        ? "rgba(110, 231, 168, 0.72)"
        : "rgba(255, 212, 118, 0.72)";
      orbCtx.strokeStyle = color;
      orbCtx.lineWidth = 2.6;
      orbCtx.lineCap = "round";

      for (let i = 0; i < bars; i++) {
        const angle = (i / bars) * Math.PI * 2 + animPhase * (state.agentState === "thinking" ? 1.4 : 0.35);
        let mag = 6;
        if (state.agentState === "listening" && state.freqData) {
          const bin = state.freqData[i % state.freqData.length] || 0;
          mag = 4 + (bin / 255) * 28;
        } else if (state.agentState === "speaking") {
          mag = 5 + (Math.abs(Math.sin(animPhase * 5 + i * 0.55)) * 20) + level * 8;
        } else if (state.agentState === "thinking") {
          mag = 3 + (Math.sin(animPhase * 3 + i * 0.4) * 0.5 + 0.5) * 10;
        }
        const x1 = cx + Math.cos(angle) * baseRadius;
        const y1 = cy + Math.sin(angle) * baseRadius;
        const x2 = cx + Math.cos(angle) * (baseRadius + mag);
        const y2 = cy + Math.sin(angle) * (baseRadius + mag);
        orbCtx.beginPath();
        orbCtx.moveTo(x1, y1);
        orbCtx.lineTo(x2, y2);
        orbCtx.stroke();
      }
    }

    animPhase += 0.03;
    requestAnimationFrame(drawOrbVisualizer);
  }
  requestAnimationFrame(drawOrbVisualizer);

  // Manage optional live microphone audio analyser
  async function startMicVisualizer() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return null;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      state.mediaStream = stream;
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) {
        state.audioContext = new AudioCtx();
        const source = state.audioContext.createMediaStreamSource(stream);
        state.analyser = state.audioContext.createAnalyser();
        state.analyser.fftSize = 64;
        source.connect(state.analyser);
        state.freqData = new Uint8Array(state.analyser.frequencyBinCount);
      }
      return stream;
    } catch {
      return null;
    }
  }

  function stopMicVisualizer() {
    if (state.mediaStream) {
      state.mediaStream.getTracks().forEach(t => t.stop());
      state.mediaStream = null;
    }
    if (state.audioContext) {
      state.audioContext.close().catch(() => {});
      state.audioContext = null;
    }
    state.analyser = null;
    state.freqData = null;
  }

  // Message rendering (safe DOM text creation)
  function addMessage(text, who, { sources = [], spokenText = "", lang = "en" } = {}) {
    const row = document.createElement("div");
    row.className = `message ${who}`;

    if (who === "assistant") {
      const avatar = document.createElement("div");
      avatar.className = "avatar";
      avatar.textContent = "YN";
      row.appendChild(avatar);
    }

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    const content = document.createElement("div");
    content.className = "bubble-content";
    const parts = (text || "").split(/(\*\*.*?\*\*)/g);
    parts.forEach(part => {
      if (part.startsWith("**") && part.endsWith("**")) {
        const strong = document.createElement("b");
        strong.textContent = part.slice(2, -2);
        content.appendChild(strong);
      } else {
        content.appendChild(document.createTextNode(part));
      }
    });
    bubble.appendChild(content);

    if (who === "assistant") {
      const footer = document.createElement("div");
      footer.className = "bubble-footer";

      if (sources.length) {
        const src = document.createElement("span");
        src.className = "sources-line";
        src.textContent = "Sources: " + sources.map(s => s.title).join(" · ");
        footer.appendChild(src);
      }

      const speakBtn = document.createElement("button");
      speakBtn.type = "button";
      speakBtn.className = "speak-btn";
      speakBtn.dataset.speakText = spokenText || text.replace(/\*\*/g, "");
      speakBtn.dataset.speakLang = lang || "en";
      speakBtn.innerHTML = "<span>🔊</span> Listen";
      speakBtn.addEventListener("click", () => {
        if (speakBtn.classList.contains("playing")) {
          stopSpeaking();
          setAgentState("idle");
        } else {
          speakText(speakBtn.dataset.speakText, speakBtn.dataset.speakLang, speakBtn);
        }
      });
      footer.appendChild(speakBtn);
      bubble.appendChild(footer);
    }

    row.appendChild(bubble);
    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  // Stop all active audio / speech synthesis
  function stopSpeaking() {
    state.playbackToken += 1;
    if (state.ttsAbortController) {
      state.ttsAbortController.abort();
      state.ttsAbortController = null;
    }
    if (state.currentAudio) {
      state.currentAudio.pause();
      if (state.currentAudio.dataset?.objectUrl) {
        URL.revokeObjectURL(state.currentAudio.dataset.objectUrl);
      }
      state.currentAudio = null;
    }
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (state.activeSpeakBtn) {
      state.activeSpeakBtn.classList.remove("playing");
      state.activeSpeakBtn.innerHTML = "<span>🔊</span> Listen";
      state.activeSpeakBtn = null;
    }
  }

  function pickBrowserVoice(lang) {
    loadBrowserVoices();
    const targetPrefix = { te: "te", hi: "hi", en: "en-in" }[lang] || "en-in";
    const fallbackPrefix = { te: "te", hi: "en", en: "en" }[lang] || "en";
    const wantMale = state.voiceGender === "male";

    let candidates = browserVoices.filter(v => v.lang.toLowerCase().startsWith(targetPrefix));
    if (!candidates.length) {
      candidates = browserVoices.filter(v => v.lang.toLowerCase().startsWith(fallbackPrefix));
    }
    if (!candidates.length) return null;

    const genderMatch = candidates.find(v => {
      const name = v.name.toLowerCase();
      return wantMale
        ? /(male|prabhat|mohan|david|ravi|daniel|mark)/.test(name)
        : /(female|neerja|shruti|zira|heera|samantha|aria|google)/.test(name);
    });
    return genderMatch || candidates[0];
  }

  function finishSpeakingCycle(token) {
    if (token !== state.playbackToken) return;
    if (state.activeSpeakBtn) {
      state.activeSpeakBtn.classList.remove("playing");
      state.activeSpeakBtn.innerHTML = "<span>🔊</span> Listen";
      state.activeSpeakBtn = null;
    }
    setAgentState("idle");
    if (state.handsFree && !state.isSending) {
      setTimeout(() => {
        if (state.handsFree && state.agentState === "idle") {
          startListening();
        }
      }, 450);
    }
  }

  function speakWithBrowser(text, lang, token) {
    if (!("speechSynthesis" in window)) {
      finishSpeakingCycle(token);
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = { te: "te-IN", hi: "hi-IN" }[lang] || "en-IN";
    utter.rate = state.rate;
    const voice = pickBrowserVoice(lang);
    if (voice) utter.voice = voice;

    utter.onend = () => finishSpeakingCycle(token);
    utter.onerror = () => finishSpeakingCycle(token);
    window.speechSynthesis.speak(utter);
  }

  async function speakText(text, lang = "en", triggerBtn = null) {
    const clean = (text || "").trim();
    if (!clean) return;

    stopListening(true);
    stopSpeaking();

    const token = state.playbackToken;
    if (triggerBtn) {
      state.activeSpeakBtn = triggerBtn;
      triggerBtn.classList.add("playing");
      triggerBtn.innerHTML = "<span>⏹</span> Stop";
    }

    const preview = clean.length > 82 ? clean.slice(0, 82) + "…" : clean;
    setAgentState("speaking", preview);

    if (state.ttsEngine === "sarvam-tts" || state.ttsEngine === "edge-tts") {
      try {
        const controller = new AbortController();
        state.ttsAbortController = controller;
        const resp = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: clean,
            language: lang,
            gender: state.voiceGender,
            rate: state.rate,
          }),
          signal: controller.signal,
        });
        if (token !== state.playbackToken) return;
        if (!resp.ok) throw new Error("TTS server fallback");

        const blob = await resp.blob();
        if (token !== state.playbackToken) return;

        const objectUrl = URL.createObjectURL(blob);
        const audio = new Audio(objectUrl);
        audio.dataset.objectUrl = objectUrl;
        state.currentAudio = audio;
        audio.onended = () => {
          URL.revokeObjectURL(objectUrl);
          if (state.currentAudio === audio) state.currentAudio = null;
          finishSpeakingCycle(token);
        };
        audio.onerror = () => {
          URL.revokeObjectURL(objectUrl);
          if (state.currentAudio === audio) state.currentAudio = null;
          speakWithBrowser(clean, lang, token);
        };
        try {
          await audio.play();
          return;
        } catch (playErr) {
          URL.revokeObjectURL(objectUrl);
          if (state.currentAudio === audio) state.currentAudio = null;
          throw playErr;
        }
      } catch (err) {
        if (err.name === "AbortError" || token !== state.playbackToken) return;
        // Seamless fallback to browser speechSynthesis
      }
    }

    speakWithBrowser(clean, lang, token);
  }

  // Voice Input: Web Speech API + optional MediaRecorder server transcription fallback
  function stopListening(cancel = false) {
    state.cancelListen = cancel;
    if (state.recognition) {
      try {
        if (cancel) state.recognition.abort();
        else state.recognition.stop();
      } catch {
        // ignore already stopped
      }
      state.recognition = null;
    }
    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      try {
        state.mediaRecorder.stop();
      } catch {
        // ignore
      }
    }
    stopMicVisualizer();
    if (cancel && state.agentState === "listening") {
      setAgentState("idle");
    }
  }

  async function startMediaRecorderFallback() {
    const stream = await startMicVisualizer();
    if (!stream) {
      setAgentState("idle");
      showBannerError("Microphone access denied or unavailable. Please check browser permissions.");
      return;
    }
    if (typeof MediaRecorder === "undefined") {
      stopMicVisualizer();
      setAgentState("idle");
      showBannerError("This browser does not support voice recording. Try Chrome or Edge.");
      return;
    }

    state.audioChunks = [];
    state.cancelListen = false;
    const recorder = new MediaRecorder(stream);
    state.mediaRecorder = recorder;

    recorder.ondataavailable = event => {
      if (event.data && event.data.size > 0) state.audioChunks.push(event.data);
    };

    recorder.onstop = async () => {
      stopMicVisualizer();
      state.mediaRecorder = null;
      if (state.cancelListen || !state.audioChunks.length) {
        setAgentState("idle");
        return;
      }
      const blob = new Blob(state.audioChunks, { type: recorder.mimeType || "audio/webm" });
      setAgentState("thinking", "Transcribing your voice…");
      try {
        const fd = new FormData();
        fd.append("audio", blob, "speech.webm");
        fd.append("language", languageSelect.value);
        const resp = await fetch("/api/transcribe", { method: "POST", body: fd });
        const data = await resp.json();
        if (!resp.ok || !data.transcript) {
          throw new Error(data.error || "Could not transcribe audio.");
        }
        sendMessage(data.transcript, { fromVoice: true });
      } catch (err) {
        setAgentState("idle");
        showBannerError(err.message || "Transcription failed. Try typing instead.");
      }
    };

    setAgentState("listening", "Recording… tap Stop when done");
    recorder.start();
  }

  async function startListening() {
    // Barge-in: interrupt AI speech immediately when user starts talking
    stopSpeaking();

    if (state.agentState === "listening") {
      stopListening(false);
      return;
    }

    if (!SpeechRecognition) {
      if (state.serverStt) {
        await startMediaRecorderFallback();
      } else {
        showBannerError("Voice input needs Chrome or Edge (Web Speech API), or add SARVAM_API_KEY in .env for universal recording.");
      }
      return;
    }

    state.cancelListen = false;
    state.finalTranscript = "";
    const recognition = new SpeechRecognition();
    recognition.lang = getEffectiveMicLang();
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;
    state.recognition = recognition;

    // Kick off live audio visualizer in parallel (safe if denied)
    startMicVisualizer();
    setAgentState("listening");

    recognition.onresult = event => {
      let interim = "";
      let finalChunk = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalChunk += transcript;
        } else {
          interim += transcript;
        }
      }
      if (finalChunk) state.finalTranscript += finalChunk;
      const preview = (state.finalTranscript + interim).trim();
      if (preview) {
        interimText.textContent = `"${preview}"`;
        input.value = preview;
      }
    };

    recognition.onerror = event => {
      stopMicVisualizer();
      state.recognition = null;
      if (state.cancelListen) {
        setAgentState("idle");
        return;
      }
      if (event.error === "no-speech") {
        setAgentState("idle");
        if (state.handsFree) {
          setTimeout(() => {
            if (state.handsFree && state.agentState === "idle") startListening();
          }, 500);
        } else {
          showBannerError("Didn't hear anything. Tap the mic and try again.");
        }
      } else if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        state.handsFree = false;
        callModeBtn.classList.remove("active");
        callModeBtn.setAttribute("aria-pressed", "false");
        setAgentState("idle");
        showBannerError("Microphone permission blocked. Allow mic access in your browser address bar.");
      } else if (event.error !== "aborted") {
        setAgentState("idle");
        showBannerError(`Voice recognition error: ${event.error}`);
      } else {
        setAgentState("idle");
      }
    };

    recognition.onend = () => {
      stopMicVisualizer();
      state.recognition = null;
      const transcript = state.finalTranscript.trim();
      if (!state.cancelListen && transcript) {
        sendMessage(transcript, { fromVoice: true });
      } else if (state.agentState === "listening") {
        setAgentState("idle");
        if (state.handsFree && !state.cancelListen && !state.isSending) {
          setTimeout(() => {
            if (state.handsFree && state.agentState === "idle") startListening();
          }, 600);
        }
      }
    };

    try {
      recognition.start();
    } catch {
      stopMicVisualizer();
      setAgentState("idle");
      showBannerError("Could not start microphone. Please try again.");
    }
  }

  // Send message to Flask backend
  async function sendMessage(rawMessage, { fromVoice = false } = {}) {
    const message = (rawMessage || "").trim();
    if (!message || state.isSending) return;

    stopSpeaking();
    addMessage(message, "user");
    input.value = "";
    state.finalTranscript = "";
    state.isSending = true;
    input.disabled = true;
    sendBtn.disabled = true;
    setAgentState("thinking", message);

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message,
          language: languageSelect.value,
          session_id: sessionId,
        }),
      });
      const data = await response.json();
      if (data.session_id) {
        sessionId = data.session_id;
        localStorage.setItem("yuva_nex_session_id", sessionId);
      }

      const reply = data.reply || "Sorry, something went wrong.";
      const spokenReply = data.spoken_reply || reply;
      const lang = data.language || "en";

      addMessage(reply, "assistant", {
        sources: data.sources || [],
        spokenText: spokenReply,
        lang,
      });

      const shouldSpeak = autoSpeakToggle.checked || fromVoice || state.handsFree;
      if (shouldSpeak) {
        state.isSending = false;
        input.disabled = false;
        sendBtn.disabled = false;
        await speakText(spokenReply, lang);
        return;
      }

      setAgentState("idle");
    } catch {
      addMessage(
        "I couldn't connect to the server. Please make sure the Flask app is running and try again.",
        "assistant"
      );
      setAgentState("idle");
    } finally {
      state.isSending = false;
      input.disabled = false;
      sendBtn.disabled = false;
      if (!state.handsFree) input.focus();
    }
  }

  // Event listeners
  form.addEventListener("submit", event => {
    event.preventDefault();
    const message = input.value.trim();
    if (message) sendMessage(message);
  });

  micBtn.addEventListener("click", () => {
    if (state.agentState === "speaking") {
      stopSpeaking();
      startListening();
    } else if (state.agentState === "listening") {
      stopListening(false);
    } else {
      startListening();
    }
  });

  voiceOrb.addEventListener("click", () => {
    if (state.agentState === "speaking") {
      stopSpeaking();
      setAgentState("idle");
    } else if (state.agentState === "listening") {
      stopListening(false);
    } else if (state.agentState === "idle") {
      startListening();
    }
  });

  interruptBtn.addEventListener("click", () => {
    if (state.agentState === "listening") {
      stopListening(true);
    } else if (state.agentState === "speaking") {
      stopSpeaking();
      setAgentState("idle");
    } else {
      voiceBanner.classList.add("hidden");
    }
  });

  callModeBtn.addEventListener("click", () => {
    state.handsFree = !state.handsFree;
    callModeBtn.classList.toggle("active", state.handsFree);
    callModeBtn.setAttribute("aria-pressed", String(state.handsFree));
    if (state.handsFree) {
      if (state.agentState === "idle") startListening();
    } else {
      stopListening(true);
      stopSpeaking();
      setAgentState("idle");
    }
  });

  // Spacebar push-to-talk shortcut (when not typing in an input)
  document.addEventListener("keydown", event => {
    if (event.code !== "Space") return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || tag === "button") return;
    event.preventDefault();
    if (state.agentState === "speaking") {
      stopSpeaking();
      startListening();
    } else if (state.agentState === "listening") {
      stopListening(false);
    } else if (state.agentState === "idle") {
      startListening();
    }
  });

  // Topic quick prompts
  document.querySelectorAll(".topic").forEach(button => {
    button.addEventListener("click", () => {
      document.querySelectorAll(".topic").forEach(item => item.classList.remove("active"));
      button.classList.add("active");
      const prompt = languageSelect.value === "te"
        ? (button.dataset.promptTe || button.dataset.prompt)
        : languageSelect.value === "hi"
          ? (button.dataset.promptHi || button.dataset.prompt)
          : button.dataset.prompt;
      sendMessage(prompt, { fromVoice: autoSpeakToggle.checked });
    });
  });

  // Segmented voice setting controls
  document.querySelectorAll("[data-mic-lang]").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-mic-lang]").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.micLang = btn.dataset.micLang;
    });
  });

  document.querySelectorAll("[data-voice-gender]").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-voice-gender]").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.voiceGender = btn.dataset.voiceGender;
    });
  });

  speechRateInput.addEventListener("input", () => {
    state.rate = parseFloat(speechRateInput.value) || 1.0;
    rateValue.textContent = `${state.rate.toFixed(2).replace(/\.00$/, ".0")}×`;
  });

  // Wire up initial greeting Listen button
  document.querySelectorAll(".speak-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      if (btn.classList.contains("playing")) {
        stopSpeaking();
        setAgentState("idle");
      } else {
        speakText(btn.dataset.speakText, btn.dataset.speakLang || "en", btn);
      }
    });
  });

  clearBtn.addEventListener("click", async () => {
    stopListening(true);
    stopSpeaking();
    messagesEl.innerHTML = "";
    try {
      await fetch(`/api/history/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
    } catch {
      // ignore offline clear failure
    }
    addMessage(
      "Conversation cleared. Tap the microphone or orb to start speaking with Yuva Nex.",
      "assistant",
      {
        spokenText: "Conversation cleared. Tap the microphone to start speaking with Yuva Nex.",
        lang: languageSelect.value === "te" || languageSelect.value === "hi"
          ? languageSelect.value
          : "en",
      }
    );
    setAgentState("idle");
  });

  loadHealth();
})();
