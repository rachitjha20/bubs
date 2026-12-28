// The first start, in three short steps: pick the AI, paste its key, pick a model from the list the key can
// use. No model names to type, so no typos. Pure helpers here; window.js draws and wires them.

/** Providers on the first screen, in this order, with a plain label and a line on what they are. */
export const START_PROVIDERS = [
  ["anthropic", "Claude", "Anthropic's models. Needs an Anthropic key."],
  ["openai", "ChatGPT's models", "OpenAI's models. Needs an OpenAI key."],
  ["gemini", "Google Gemini", "Google's models. Has a free tier. Needs a Gemini key."],
  ["openrouter", "OpenRouter", "Many makers' models with one key."],
  ["ollama", "Ollama, on this computer", "Free and private. Needs Ollama installed and a model pulled."],
  ["lmstudio", "LM Studio, on this computer", "Free and private. Needs LM Studio running."],
];

/** Every other provider the app knows, by name, for "More providers". */
export function moreProviders(providers) {
  const first = new Set(START_PROVIDERS.map(([n]) => n));
  return (providers || []).filter((p) => !first.has(p.name) && p.name !== "mock");
}

export function providerLabel(name) {
  const p = START_PROVIDERS.find(([n]) => n === name);
  return p ? p[1] : name === "mock" ? "Offline demo" : String(name || "");
}

/** Does the AI still need setting up? True for the demo model, no provider, or a provider without its key. */
export function needsSetup(cfg) {
  if (!cfg || !Array.isArray(cfg.providers) || !cfg.providers.length) return false;   // not loaded yet
  if (!cfg.provider || cfg.provider === "mock") return true;
  const p = cfg.providers.find((x) => x.name === cfg.provider);
  return !!(p && p.needs_key && p.key === "missing");
}

// Names that are not models for writing text: embeddings, speech, pictures, moderation and the like.
const NOT_CHAT = /(embed|whisper|tts|transcri|dall-e|image|moderation|audio|realtime|search-preview|computer-use|davinci|babbage|^text-|omni-moderation|-vision-preview|aqa|veo|imagen|lyria)/i;

/** The provider's list cut to models that can do a task, keeping its order (newest first for Anthropic). */
export function chatModels(models) {
  const seen = new Set();
  return (models || []).filter((m) => typeof m === "string" && m && !NOT_CHAT.test(m) && !seen.has(m) && seen.add(m));
}

/** Which model to preselect: the one saved (if the key can use it), else the provider's default, else the first. */
export function pickModel(models, saved, fallback) {
  const list = models || [];
  if (saved && list.includes(saved)) return saved;
  if (fallback && list.includes(fallback)) return fallback;
  if (fallback) {   // "claude-opus-5-5" may be listed with a date after it
    const near = list.find((m) => m.startsWith(fallback));
    if (near) return near;
  }
  return list[0] || "";
}

/** A line under the model menu: how many the key can use, or why there's no list. */
export function modelNote(res, saved) {
  if (!res) return "Asking your provider which models your key can use…";
  if (!res.ok) return `Bubs couldn't get the list of models${res.detail ? ` (${res.detail})` : ""}. Check the key, or type a model name.`;
  const n = res.models.length;
  const off = saved && !res.models.includes(saved) ? ` "${saved}" isn't one of them, so pick another.` : "";
  return `${n} model${n === 1 ? "" : "s"} your key can use. Nothing was spent to check.${off}`;
}
