// haptics.js: el aviso que no exige mirar la pantalla — vibración, tono y voz grabada, uno por estado.
// Se distingue de app.js, que trae el dato y dibuja, y de i18n.js, de donde saca la palabra que
// dice: acá solo vive cómo se avisa. Cada canal se detecta antes de usarse, porque Safari en iOS
// no tiene API de vibración y no se puede fingir.

import { voiceLanguage } from "./i18n.js";

// El patrón —vibración y tono— es el mismo en cualquier idioma: es la firma del estado y se
// aprende de memoria. Lo único que cambia es la palabra, que sale de la tabla de idiomas.
const PATTERNS = {
  AVANZA: { vibrate: [35], tone: [660, 0.08] },
  CUIDADO: { vibrate: [60, 70, 60], tone: [440, 0.12] },
  PARA: { vibrate: [140, 80, 140], tone: [220, 0.25] },
  "SIN CERTEZA": { vibrate: [25, 120, 25, 120, 25], tone: [330, 0.18] },
};

export const support = {
  vibrate: typeof navigator !== "undefined" && typeof navigator.vibrate === "function",
  audio: typeof window !== "undefined" && !!(window.AudioContext || window.webkitAudioContext),
  voice: typeof window !== "undefined" && typeof window.Audio === "function",
};

let context = null;
let last = "";
let enabled = true;
// El navegador descarta `navigator.vibrate()` mientras no haya habido un gesto del usuario, y
// además lo anota como error en consola. En vez de llamar y fallar, se guarda el patrón del
// estado vigente y se emite en cuanto llega el gesto: el aviso no se pierde y la consola queda
// limpia. Es la misma puerta que ya necesitaba el audio, así que la abre el mismo `unlock()`.
let gestured = false;
let pending = null;

/** Una sola forma de decir el estado por los canales que el dispositivo tenga. */
export function announce(state, { force = false, cue = null } = {}) {
  const pattern = PATTERNS[state];
  if (!pattern || !enabled) return { skipped: true };
  if (state === last && !force) return { skipped: true };
  last = state;

  const used = [];
  if (support.vibrate) {
    if (gestured) { if (navigator.vibrate(pattern.vibrate)) used.push("vibrate"); }
    else pending = pattern.vibrate;
  }
  if (playTone(pattern.tone)) used.push("tone");
  if (playClip(cue || CUES[state])) used.push("voice");
  return { state, used };
}

// Los mismos clips de ElevenLabs que trae la app móvil (mobile/assets/voices), servidos en
// /voices/, en inglés, castellano y portugués. Toda voz que suena es una de esas grabaciones: si
// un clip no suena, no se sustituye por la voz sintética del navegador; avisan vibración y tono.
const CUES = { AVANZA: "proceed", CUIDADO: "caution", PARA: "hold", "SIN CERTEZA": "unknown" };
const VOICE = "lumina";
let clip = null;

// Igual que la vibración: antes del gesto el clip no puede sonar, así que se guarda y suena
// en cuanto llega el gesto, en vez de perder el aviso del estado vigente.
let pendingClip = null;

// "Se perdió el enlace" suena justo cuando el servidor que sirve los clips ya no responde: si se
// pidiera en ese momento, no llegaría y el aviso quedaría mudo. Por eso se carga al arrancar (y al
// cambiar de idioma) y se reproduce desde memoria.
const OFFLINE = ["linkLost"];
const ready = {};

const clipUrl = (cue) => `/voices/${VOICE}/${voiceLanguage()}/${cue}.mp3`;

export function preloadOfflineClips() {
  if (!support.voice) return;
  for (const cue of OFFLINE) {
    const src = clipUrl(cue);
    if (ready[cue] && ready[cue].url === src) continue;
    try {
      const element = new window.Audio(src);
      element.preload = "auto";
      element.cueUrl = src;
      ready[cue] = { url: src, element };
      // Entero a memoria: con solo los metadatos (readyState 1) el navegador vuelve a pedir el
      // audio al reproducir, y con el servidor caído esa petición no llega.
      fetch(src).then((r) => (r.ok ? r.blob() : null)).then((blob) => {
        if (blob && ready[cue] && ready[cue].element === element) element.src = URL.createObjectURL(blob);
      }).catch(() => {});
    } catch {
      delete ready[cue];
    }
  }
}

function playClip(cue) {
  if (!support.voice) return false;
  if (!gestured) { pendingClip = cue; return false; }
  try {
    if (clip) clip.pause();
    const kept = ready[cue] && ready[cue].url === clipUrl(cue) ? ready[cue].element : null;
    clip = kept || new window.Audio(clipUrl(cue));
    if (kept) { try { kept.currentTime = 0; } catch { /* sin medios cargados aún */ } }
    const played = clip.play();
    if (played && played.catch) played.catch(() => {});
    return true;
  } catch {
    return false;
  }
}

/** El tono es el respaldo real en iPhone, donde no hay vibración desde el navegador. */
function playTone([frequency, seconds]) {
  // Misma puerta que la vibración: antes del gesto el navegador no deja sonar y avisa por
  // consola. Declarar que no sonó es más honesto que llamar, fallar y contarlo como usado.
  if (!support.audio || !gestured) return false;
  try {
    context = context || new (window.AudioContext || window.webkitAudioContext)();
    if (context.state === "suspended") context.resume();
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.type = "sine";
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0.0001, context.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.14, context.currentTime + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + seconds);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + seconds + 0.02);
    return true;
  } catch {
    return false;
  }
}

/** El audio del navegador necesita un gesto del usuario para arrancar: esto es ese gesto. */
export function unlock() {
  const first = !gestured;
  gestured = true;
  if (first && pending && support.vibrate) { navigator.vibrate(pending); pending = null; }
  if (first && pendingClip) { const cue = pendingClip; pendingClip = null; playClip(cue); }
  if (!support.audio) return false;
  try {
    context = context || new (window.AudioContext || window.webkitAudioContext)();
    if (context.state === "suspended") context.resume();
    return true;
  } catch {
    return false;
  }
}

export function setEnabled(value) {
  enabled = !!value;
  if (!enabled && clip) clip.pause();
  return enabled;
}

export function reset() {
  last = "";
  pending = null;
  pendingClip = null;
}

/** Lo que este dispositivo puede hacer de verdad, para mostrarlo en Fuentes sin prometer de más. */
export function channels() {
  return { vibrate: support.vibrate, tone: support.audio, voice: support.voice };
}
