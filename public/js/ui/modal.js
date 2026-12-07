const modalStack = [];
let keyListenerBound = false;

function ensureKeyListener() {
  if (keyListenerBound || typeof document === "undefined") return;
  keyListenerBound = true;
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !modalStack.length) return;
    const top = modalStack[modalStack.length - 1];
    event.stopPropagation();
    top.close();
  });
}

export function createModal({ id = "", cardClass = "modal-card", cardStyle = "", onClose = null } = {}) {
  ensureKeyListener();
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  if (id) backdrop.id = id;

  const card = document.createElement("div");
  card.className = cardClass;
  if (cardStyle) card.style.cssText = cardStyle;
  backdrop.appendChild(card);

  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    const idx = modalStack.indexOf(entry);
    if (idx >= 0) modalStack.splice(idx, 1);
    backdrop.remove();
    if (typeof onClose === "function") onClose();
  };

  const entry = { backdrop, close };
  modalStack.push(entry);

  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) close();
  });

  document.body.appendChild(backdrop);
  return { backdrop, card, close };
}

export function hasOpenModal() {
  return modalStack.length > 0;
}
