const EVENT_TRIAL = "imou_life_ai_insight_trial";
const ROOT_ID = "imou-life-trial-dialog";

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatMessage(message) {
  return escapeHtml(message).replaceAll("\n", "<br>");
}

function showTrialDialog(title, message, okLabel = "OK") {
  let root = document.getElementById(ROOT_ID);
  if (!root) {
    root = document.createElement("div");
    root.id = ROOT_ID;
    root.style.cssText =
      "position:fixed;inset:0;z-index:100000;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.45);";
    root.addEventListener("click", (event) => {
      if (event.target === root) {
        root.remove();
      }
    });
    document.body.appendChild(root);
  }
  const card = document.createElement("div");
  card.style.cssText =
    "max-width:min(28rem,92vw);margin:1rem;background:var(--card-background-color,#fff);color:var(--primary-text-color,#212121);border-radius:var(--ha-card-border-radius,12px);padding:1.25rem 1.5rem;box-shadow:var(--ha-card-box-shadow,0 4px 20px rgba(0,0,0,.25));";
  card.innerHTML = `
    <h2 style="margin:0 0 .75rem;font-size:1.25rem;font-weight:500;">${escapeHtml(title)}</h2>
    <div style="margin:0 0 1.25rem;line-height:1.5;">${formatMessage(message)}</div>
    <div style="text-align:right;">
      <button type="button" style="cursor:pointer;padding:.5rem 1.25rem;">${escapeHtml(okLabel)}</button>
    </div>`;
  card.querySelector("button").addEventListener("click", () => root.remove());
  root.replaceChildren(card);
}

const HASS_POLL_INTERVAL_MS = 200;
const HASS_POLL_MAX_MS = 30000;

function whenHassReady(callback) {
  const currentHass = () => document.querySelector("home-assistant")?.hass;
  const isReady = (hass) => Boolean(hass?.connection && hass?.user);

  const initial = currentHass();
  if (isReady(initial)) {
    callback(initial);
    return;
  }

  let done = false;
  const stop = () => {
    done = true;
    observer.disconnect();
    clearInterval(timer);
  };

  const check = () => {
    if (done) {
      return;
    }
    const hass = currentHass();
    if (isReady(hass)) {
      stop();
      callback(hass);
    }
  };

  const observer = new MutationObserver(check);
  observer.observe(document.body, { childList: true, subtree: true });

  const deadline = Date.now() + HASS_POLL_MAX_MS;
  const timer = setInterval(() => {
    check();
    if (!done && Date.now() >= deadline) {
      stop();
    }
  }, HASS_POLL_INTERVAL_MS);
}

if (!window.__imouLifeTrialBound) {
  window.__imouLifeTrialBound = true;
  whenHassReady((hass) => {
    if (!hass.user?.is_admin) {
      return;
    }
    hass.connection.subscribeEvents((ev) => {
      const data = ev?.data ?? {};
      const liveHass = document.querySelector("home-assistant")?.hass ?? hass;
      const okLabel = liveHass.localize?.("ui.common.ok") || "OK";
      showTrialDialog(
        data.title ?? "AI Insight trial",
        data.message ?? "",
        okLabel,
      );
    }, EVENT_TRIAL);
  });
}
