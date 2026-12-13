const STORAGE_KEY = "ecolens_agent_session_v1";

class AgentStore {
  constructor() {
    this.session = null;
    this.messages = [];
    this.question = null;
    this.explanation = null;
    this.busy = false;
    this.panelOpen = false;
    this.listeners = new Set();
    this.hydrate();
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  notify() {
    this.listeners.forEach((fn) => fn(this));
  }

  hydrate() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && parsed.session?.session_id) {
        this.session = parsed.session;
        this.messages = Array.isArray(parsed.messages) ? parsed.messages : [];
        this.question = parsed.question || parsed.session.pending_question || null;
        this.explanation = parsed.explanation || null;
      }
    } catch {
      // Ignore storage quota or sandbox restrictions.
    }
  }

  persist() {
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          session: this.session,
          messages: this.messages.slice(-40),
          question: this.question,
          explanation: this.explanation,
        })
      );
    } catch {
      // Safe fallback on restricted storage.
    }
  }

  applyTurnResponse(resp, userEcho = null) {
    if (userEcho) {
      this.messages.push({ role: "user", text: userEcho });
    }
    this.session = resp.session || this.session;
    if (Array.isArray(resp.messages)) {
      this.messages.push(...resp.messages);
    }
    this.question = resp.question || null;
    if (resp.explanation !== undefined) {
      this.explanation = resp.explanation;
    }
    this.persist();
    this.notify();
  }

  reset() {
    this.session = null;
    this.messages = [];
    this.question = null;
    this.explanation = null;
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore storage error.
    }
    this.notify();
  }
}

export const agentStore = new AgentStore();
