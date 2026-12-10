(() => {
  const STATIC = "/imou_life_static";
  const BRIEFING_SHOT = `${STATIC}/trial-shot-briefing.png`;
  const MCP_SHOT = `${STATIC}/trial-shot-mcp.jpg?v=3`;

  const TRIAL_COPY = {
    en: {
      trialNote:
        "Want more chances to try it? Add the WeChat or WhatsApp below and contact us to start a trial.",
      wechat: "WeChat",
      whatsapp: "WhatsApp",
      copied: "Copied",
      shotAlt: "Daily briefing for the day you pick",
      mcpAlt: "Show me all the cameras in my account",
      prev: "Previous story",
      next: "Next story",
      clickHere: "Click here",
      slides: [
        {
          id: "insight",
          status: "live",
          kicker: "AI Insight",
          title: "✨ AI Insight tells you what the cameras saw",
          points: [
            [
              "🌅 A briefing for the day you pick",
              "Choose a date. People, vehicles, pets, packages, and the day's total appear on one chart.",
            ],
            [
              "🔍 Find an alarm in one sentence",
              "Type what you remember. Matching alarms show up with their time, picture, labels, and risk level.",
            ],
            [
              "🚶 🚗 🐾 Each kind of moment has its own icon",
              "A person, a vehicle, a pet, and a package each get a mark. The title is the sentence saved with that alarm.",
            ],
          ],
          mock: "insight",
          endpoint:
            "https://open.imoulife.com/aiInsightPackage?article_id=IjRQ34rAtq1hZaJS",
        },
        {
          id: "mcp",
          status: "live",
          kicker: "MCP",
          title: "✨ IMOU MCP lets you ask the cameras yourself",
          points: [
            [
              "📋 See every camera on the account",
              "Ask which ones are online. Name one, and it sends back the picture it sees now.",
            ],
            [
              "🕹️ Move it, and say when it should watch",
              "Pan, tilt, or zoom in one sentence. Turn motion detection on, set the sensitivity, and the hours it runs.",
            ],
            [
              "🔍 Ask about what already happened",
              'Give a time range, or a phrase like “person in black.” You can also ask for yesterday’s counts, and what looks like a risk.',
            ],
          ],
          mock: "mcp",
          endpoint:
            "https://open.imoulife.com/mcpServe?article_id=cSQp8alg4RQkQcdJ",
        },
      ],
    },
    zh: {
      trialNote:
        "想获得更多体验使用机会，请添加下方微信或whatsapp联系我们开始试用！",
      wechat: "微信",
      whatsapp: "WhatsApp",
      copied: "已复制",
      shotAlt: "选定某一天的每日简报",
      mcpAlt: "看看账号里有哪些摄像机",
      prev: "上一个",
      next: "下一个",
      clickHere: "点击这里",
      slides: [
        {
          id: "insight",
          status: "live",
          kicker: "AI 智见",
          title: "✨ AI 智见告诉你摄像机看到了什么",
          points: [
            [
              "🌅 选一天，看懂这一天",
              "选定日期。人、车、宠物、包裹和当天总数出现在同一张图上。",
            ],
            [
              "🔍 一句话，找回那条报警",
              "输入你记得的画面。匹配的报警会带上时间、截图、标签和风险等级。",
            ],
            [
              "🚶 🚗 🐾 每种画面都有自己的标记",
              "人、车、宠物、包裹各自一条。标题就是和这条报警一起保存的那句话。",
            ],
          ],
          mock: "insight",
          endpoint:
            "https://open.imoulife.com/aiInsightPackage?article_id=IjRQ34rAtq1hZaJS",
        },
        {
          id: "mcp",
          status: "live",
          kicker: "MCP",
          title: "✨ IMOU MCP，直接问摄像机就行",
          points: [
            [
              "📋 先看账号里有哪些摄像机",
              "问哪些在线。点名一台，它就把现在的画面发回来。",
            ],
            [
              "🕹️ 转动它，并说好什么时候看家",
              "一句话就能转云台、拉近。动检可以打开，灵敏度、看家的时间段一起说清。",
            ],
            [
              "🔍 用记得的话，问已经发生的事",
              "给一个时间段，或说「穿黑衣服的人」。也可以问昨天各类各有多少，以及哪里像有风险。",
            ],
          ],
          mock: "mcp",
          endpoint:
            "https://open.imoulife.com/mcpServe?article_id=cSQp8alg4RQkQcdJ",
        },
      ],
    },
  };

  function escapeHtml(text) {
    return String(text ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function chineseLang(hass) {
    const lang = (
      hass?.locale?.language ||
      hass?.language ||
      navigator.language ||
      "en"
    ).toLowerCase();
    return lang.startsWith("zh");
  }

  function panelFrom(hass, entityId) {
    const state = hass?.states?.[entityId];
    const panel = state?.attributes?.panel;
    return panel && typeof panel === "object" ? panel : null;
  }

  function sharedCardStyles() {
    return `
      :host { display: block; max-width: 44rem; margin-inline: auto; width: 100%; }
      ha-card {
        overflow: visible;
        --imou-ink: var(--primary-text-color, #0f172a);
        --imou-mute: var(--secondary-text-color, #64748b);
        --imou-line: color-mix(in srgb, var(--divider-color, #94a3b8) 50%, transparent);
        --imou-soft: color-mix(in srgb, var(--primary-color, #0288d1) 7%, var(--card-background-color, #fff));
        --imou-accent: var(--primary-color, #0288d1);
      }
      .pad { padding: 12px 14px 14px; }
      .title {
        font-size: 16px; font-weight: 600; padding: 14px 14px 0; color: var(--imou-ink);
      }
      .hint { color: var(--imou-mute); font-size: 13px; line-height: 1.45; }
      .empty {
        min-height: 9em; display:grid; place-items:center; gap: 8px; justify-items:center;
        text-align:center; padding: 1.5em 1.2em; color: var(--imou-mute);
        font-size: 14px; line-height: 1.45; border: 1px dashed var(--imou-line); border-radius: 12px;
        background: var(--imou-soft);
      }
      .empty strong { display:block; color: var(--imou-ink); font-size: 15px; font-weight: 600; }
      .empty .tips { display:flex; flex-wrap:wrap; gap:6px; justify-content:center; margin-top: 2px; }
      .empty .tips span {
        font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 999px;
        background: var(--card-background-color, #fff); color: var(--imou-accent); border: 1px solid var(--imou-line);
      }
      .panel-box { display: grid; gap: 16px; }
      .banner {
        border-radius: 12px; padding: 12px 14px; font-size: 15px; font-weight: 700; line-height: 1.35;
      }
      .banner.calm {
        background: color-mix(in srgb, var(--success-color, #22c55e) 16%, transparent);
        color: var(--success-color, #166534);
      }
      .banner.alert {
        background: color-mix(in srgb, var(--warning-color, #f59e0b) 18%, transparent);
        color: var(--warning-color, #9a3412);
      }
      .section-label {
        margin: 0 0 10px; font-size: 13px; font-weight: 700; color: var(--imou-mute);
      }
      .risk-grid { display:grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap:10px; }
      .risk-card {
        background: color-mix(in srgb, var(--imou-mute) 8%, var(--card-background-color, #fff));
        border-radius: 12px; padding: 12px 14px; min-width: 0;
      }
      .risk-card .k { display:block; font-size:12px; font-weight:700; color: var(--imou-mute); margin-bottom:6px; }
      .risk-card .v {
        font-size:18px; font-weight:700; color: var(--imou-ink); overflow-wrap:anywhere; line-height:1.3;
      }
      .hour-wrap { overflow-x: auto; padding-bottom: 2px; width: 100%; }
      .hour-table { display:grid; gap:6px; width: 100%; min-width: 0; }
      .hour-head, .hour-row {
        display:grid; grid-template-columns: 3.4em repeat(12, minmax(0,1fr));
        gap: 3px; align-items:center; width: 100%;
      }
      .hour-head span { text-align:center; font-size:10px; font-weight:600; color: var(--imou-mute); }
      .hour-row .name { font-size:12px; font-weight:600; color: var(--imou-ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .hour-cell {
        min-width: 0; height: 28px; border-radius: 7px; background: color-mix(in srgb, var(--imou-mute) 12%, transparent);
        display:grid; place-items:center; font-size:11px; font-weight:700;
      }
      .bar-row {
        display:grid; grid-template-columns:minmax(4.8em,auto) minmax(0,1fr) minmax(2.2em,auto);
        gap: 10px; align-items:center; margin-top: 10px; font-size: 14px;
      }
      .bar-row > span:first-child { color: var(--imou-ink); font-weight: 600; }
      .bar-row > span:last-child {
        text-align:right; font-variant-numeric: tabular-nums; font-weight:700; color: var(--imou-ink);
      }
      .bar { height: 12px; background: color-mix(in srgb, var(--imou-mute) 14%, transparent); border-radius:999px; overflow:hidden; min-width:0; }
      .bar > i { display:block; height:100%; border-radius:999px; }
      .feed { display:grid; gap: 10px; }
      .query {
        display:flex; align-items:center; gap:8px; background: var(--imou-soft);
        border:1px solid var(--imou-line); border-radius:12px;
        padding:10px 12px; color: var(--imou-mute); font-size:13px;
      }
      .query b { color: var(--imou-ink); font-weight: 650; }
      .event {
        display:grid; grid-template-columns:72px minmax(0,1fr) auto; gap:12px; align-items:center;
        background: var(--card-background-color, #fff); border:1px solid var(--imou-line);
        border-radius:14px; padding:10px;
      }
      .thumb-btn {
        display:block; border:0; padding:0; margin:0; background:transparent;
        border-radius:10px; cursor: zoom-in; line-height:0;
      }
      .thumb-btn:focus-visible {
        outline: 2px solid var(--imou-accent); outline-offset: 2px;
      }
      .thumb { width:72px; height:54px; border-radius:10px; object-fit:cover; background: color-mix(in srgb, var(--imou-mute) 18%, transparent); display:block; }
      .thumb.blank { box-shadow: inset 0 0 0 1px var(--imou-line); cursor: default; }
      .lightbox {
        position: fixed; inset: 0; z-index: 1000; display: none;
        place-items: center; padding: 16px; background: rgba(15, 23, 42, 0.78);
      }
      .lightbox.open { display: grid; }
      .lightbox figure {
        margin: 0; max-width: min(96vw, 960px); max-height: 90vh;
        display: grid; gap: 10px; justify-items: center;
      }
      .lightbox img {
        max-width: min(96vw, 960px); max-height: 78vh; border-radius: 12px;
        object-fit: contain; background: #0f172a; box-shadow: 0 16px 48px rgba(0,0,0,.35);
      }
      .lightbox figcaption {
        color: #fff; font-size: 13px; line-height: 1.4; text-align: center;
        max-width: 40em; overflow-wrap: anywhere;
      }
      .lightbox .close {
        position: absolute; top: 12px; right: 12px; width: 40px; height: 40px;
        border: 0; border-radius: 999px; cursor: pointer; font-size: 22px; line-height: 1;
        background: rgba(255,255,255,.92); color: #0f172a;
      }
      .lightbox .close:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
      .event time { color: var(--imou-accent); font-weight:700; font-size:12px; }
      .event p {
        margin:4px 0 0; font-size:13px; line-height:1.4; overflow-wrap:anywhere; color: var(--imou-ink);
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
      }
      .chip {
        font-size:11px; font-weight:700; border-radius:999px; padding:4px 10px; white-space:nowrap;
        background: color-mix(in srgb, var(--imou-accent) 14%, transparent);
        color: var(--imou-accent);
      }
      .risk { margin-top:6px; color: var(--imou-mute); font-size:12px; display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
      .risk-bar { width:72px; height:6px; background: color-mix(in srgb, var(--imou-mute) 16%, transparent); border-radius:999px; overflow:hidden; }
      .risk-bar > i { display:block; height:100%; background: var(--warning-color, #d97706); }
      .page-meta { margin:0; font-size:12px; font-weight:600; color: var(--imou-mute); }
      @media (max-width: 720px) {
        .risk-grid { grid-template-columns: 1fr; }
        .event { grid-template-columns: 56px minmax(0,1fr); }
        .event .chip { grid-column: 2; justify-self: start; }
        .thumb { width:56px; height:42px; }
      }
    `;
  }

  function idleCopy(hass) {
    if (chineseLang(hass)) {
      return {
        briefingTitle: "还没有简报",
        briefing: "选好摄像头和日期后，这里会汇总当天告警。",
        searchTitle: "还没有结果",
        search: "填好关键词和日期，点搜索后匹配的告警会出现在这里。",
        tips: ["人", "车", "宠物", "包裹"],
        alarms: "告警",
        hours: "各时段",
        risk: "风险",
        period: "时段",
        count: "次数",
        page: "第 {page} 页",
        query: "搜索",
        openImage: "查看大图",
        closeImage: "关闭",
      };
    }
    return {
      briefingTitle: "No briefing yet",
      briefing: "Pick a camera and date to load today’s totals.",
      searchTitle: "No results yet",
      search: "Set a keyword and dates, then search to list matching alarms here.",
      tips: ["person", "vehicle", "pet", "package"],
      alarms: "Alarms",
      hours: "Through the day",
      risk: "Risk",
      period: "Periods",
      count: "Count",
      page: "Page {page}",
      query: "Query",
      openImage: "View larger image",
      closeImage: "Close",
    };
  }

  function emptyBlock(title, detail, tips) {
    const tipHtml = Array.isArray(tips) && tips.length
      ? `<div class="tips">${tips.map((t) => `<span>${escapeHtml(t)}</span>`).join("")}</div>`
      : "";
    return `<div class="pad"><div class="empty"><strong>${escapeHtml(title)}</strong>${escapeHtml(detail)}${tipHtml}</div></div>`;
  }

  function renderBriefingBody(panel, hass) {
    const copy = idleCopy(hass);
    const calm = panel.calm !== false;
    const series = Array.isArray(panel.series) ? panel.series : [];
    const risks = Array.isArray(panel.risks) ? panel.risks : [];
    const hours = Array.isArray(panel.hours) ? panel.hours : [];
    const total = Number(panel.total) || 0;
    const hasCounts =
      total > 0 || series.some((row) => (Number(row.count) || 0) > 0);
    const hasRisks = risks.length > 0;
    const hasHours = hours.some((row) =>
      (row.buckets || []).some((n) => (Number(n) || 0) > 0)
    );
    const banner = `<div class="banner ${calm ? "calm" : "alert"}">${escapeHtml(panel.headline || "")}</div>`;
    const alarmLabel = panel.where
      ? `${copy.alarms} · ${panel.where}`
      : copy.alarms;
    if (!hasCounts && !hasRisks && !hasHours) {
      return `<div class="pad"><div class="panel-box">${banner}<div class="section-label">${escapeHtml(alarmLabel)}</div></div></div>`;
    }
    const max = Math.max(1, ...series.map((row) => Number(row.count) || 0));
    const bars = hasCounts
      ? `<div>
          <div class="section-label">${escapeHtml(alarmLabel)}</div>
          ${series
            .map((row) => {
              const count = Number(row.count) || 0;
              const width = count ? Math.max(8, Math.round((count / max) * 100)) : 0;
              return `<div class="bar-row"><span>${escapeHtml(row.label || "")}</span><div class="bar"><i style="width:${width}%;background:${escapeHtml(row.color || "#03a9f4")}"></i></div><span>${count}</span></div>`;
            })
            .join("")}
        </div>`
      : "";
    const riskHtml = hasRisks
      ? `<div>
          <div class="section-label">${escapeHtml(copy.risk)}</div>
          <div class="risk-grid">
            <div class="risk-card"><span class="k">${escapeHtml(copy.period)}</span><span class="v">${escapeHtml(risks.map((r) => r.period).filter(Boolean).join(" · ") || "—")}</span></div>
            <div class="risk-card"><span class="k">${escapeHtml(copy.count)}</span><span class="v">${risks.reduce((sum, r) => sum + (Number(r.count) || 0), 0)}</span></div>
          </div>
        </div>`
      : "";
    let hourHtml = "";
    if (hasHours) {
      const columns = Math.max(12, ...hours.map((row) => (row.buckets || []).length));
      const head = Array.from({ length: columns }, (_, i) => {
        const hour = String(i * 2).padStart(2, "0");
        return `<span>${hour}</span>`;
      }).join("");
      const body = hours
        .map((row) => {
          const buckets = [...(row.buckets || [])];
          while (buckets.length < columns) buckets.push(0);
          const peak = Math.max(1, ...buckets.map((n) => Number(n) || 0));
          const cells = buckets
            .slice(0, columns)
            .map((count) => {
              const n = Number(count) || 0;
              if (!n) return `<div class="hour-cell" title="0"></div>`;
              const alpha = Math.max(0.35, Math.min(1, n / peak));
              return `<div class="hour-cell" title="${n}" style="background:${escapeHtml(row.fill || "#d7e8f8")};color:${escapeHtml(row.color || "#1e4f86")};opacity:${alpha.toFixed(2)}">${n}</div>`;
            })
            .join("");
          return `<div class="hour-row"><div class="name" title="${escapeHtml(row.label || "")}">${escapeHtml(row.label || "")}</div>${cells}</div>`;
        })
        .join("");
      hourHtml = `<div>
        <div class="section-label">${escapeHtml(copy.hours)}</div>
        <div class="hour-wrap"><div class="hour-table">
          <div class="hour-head"><span></span>${head}</div>
          ${body}
        </div></div>
      </div>`;
    }
    return `<div class="pad"><div class="panel-box">
      ${banner}
      ${riskHtml}
      ${hourHtml}
      ${bars}
    </div></div>`;
  }

  class ImouBriefingCard extends HTMLElement {
    setConfig(config) {
      if (!config?.entity) throw new Error("entity is required");
      this._config = config;
    }
    set hass(hass) {
      this._hass = hass;
      this._render();
    }
    getCardSize() {
      return 8;
    }
    _render() {
      if (!this._config || !this._hass) return;
      const panel = panelFrom(this._hass, this._config.entity);
      const state = this._hass.states[this._config.entity];
      if (!this._root) {
        this._root = this.attachShadow({ mode: "open" });
      }
      const title = this._config.title || "";
      const copy = idleCopy(this._hass);
      let body = emptyBlock(copy.briefingTitle, copy.briefing, copy.tips);
      if (panel && !panel.empty && Array.isArray(panel.series)) {
        body = renderBriefingBody(panel, this._hass);
      } else if (panel?.empty) {
        body = emptyBlock(copy.briefingTitle, panel.headline || copy.briefing, copy.tips);
      } else if (state?.attributes?.markdown && state.state && state.state !== "unknown") {
        body = `<div class="pad"><div class="section hint">${escapeHtml(String(state.state))}</div></div>`;
      }
      this._root.innerHTML = `<style>${sharedCardStyles()}</style><ha-card>${title ? `<div class="title">${escapeHtml(title)}</div>` : ""}${body}</ha-card>`;
    }
  }

  class ImouSearchCard extends HTMLElement {
    setConfig(config) {
      if (!config?.entity) throw new Error("entity is required");
      this._config = config;
    }
    set hass(hass) {
      this._hass = hass;
      this._render();
    }
    getCardSize() {
      return 7;
    }
    _ensureRoot() {
      if (this._root) return;
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>${sharedCardStyles()}</style>
        <div class="lightbox" hidden>
          <button type="button" class="close" data-close-lightbox aria-label="Close">×</button>
          <figure>
            <img alt="">
            <figcaption></figcaption>
          </figure>
        </div>
        <div class="card-host"></div>`;
      this._lightbox = this._root.querySelector(".lightbox");
      this._lightboxImg = this._root.querySelector(".lightbox img");
      this._lightboxCap = this._root.querySelector(".lightbox figcaption");
      this._host = this._root.querySelector(".card-host");
      this._root.addEventListener("click", (event) => {
        const close = event.target.closest("[data-close-lightbox]");
        if (close || event.target === this._lightbox) {
          this._closeLightbox();
          return;
        }
        const open = event.target.closest("[data-full]");
        if (!open) return;
        const src = open.getAttribute("data-full");
        if (!src) return;
        this._openLightbox(src, open.getAttribute("data-caption") || "");
      });
      this._onKey = (event) => {
        if (event.key === "Escape") this._closeLightbox();
      };
    }
    _openLightbox(src, caption) {
      if (!this._lightbox) return;
      const copy = idleCopy(this._hass);
      this._lightboxImg.src = src;
      this._lightboxImg.alt = caption || copy.openImage;
      this._lightboxCap.textContent = caption;
      this._lightbox.querySelector(".close").setAttribute("aria-label", copy.closeImage);
      this._lightbox.hidden = false;
      this._lightbox.classList.add("open");
      window.addEventListener("keydown", this._onKey);
    }
    _closeLightbox() {
      if (!this._lightbox || this._lightbox.hidden) return;
      this._lightbox.classList.remove("open");
      this._lightbox.hidden = true;
      this._lightboxImg.removeAttribute("src");
      this._lightboxCap.textContent = "";
      window.removeEventListener("keydown", this._onKey);
    }
    disconnectedCallback() {
      this._closeLightbox();
    }
    _render() {
      if (!this._config || !this._hass) return;
      this._ensureRoot();
      const panel = panelFrom(this._hass, this._config.entity);
      const state = this._hass.states[this._config.entity];
      const title = this._config.title || "";
      const copy = idleCopy(this._hass);
      let body = emptyBlock(copy.searchTitle, copy.search, copy.tips);
      if (panel) {
        if (!panel.items?.length) {
          const emptyText =
            panel.empty && panel.empty !== "unknown" ? panel.empty : copy.search;
          body = emptyBlock(copy.searchTitle, emptyText, copy.tips);
        } else {
          const items = panel.items
            .map((item) => {
              const level = Number(item.risk_level);
              const risk =
                Number.isFinite(level) && level > 0
                  ? `<div class="risk">${escapeHtml(item.risk_word || "")} (${level}/10)<div class="risk-bar"><i style="width:${level * 10}%"></i></div></div>`
                  : "";
              const caption = [item.time, item.title].filter(Boolean).join(" · ");
              const thumb = item.image
                ? `<button type="button" class="thumb-btn" data-full="${escapeHtml(item.image)}" data-caption="${escapeHtml(caption)}" aria-label="${escapeHtml(copy.openImage)}"><img class="thumb" src="${escapeHtml(item.image)}" alt=""></button>`
                : `<span class="thumb blank" aria-hidden="true"></span>`;
              return `<article class="event">${thumb}<div><time>${escapeHtml(item.time || "")}</time><p>${escapeHtml(item.title || "")}</p>${risk}</div>${item.chip ? `<span class="chip">${escapeHtml(item.chip)}</span>` : "<span></span>"}</article>`;
            })
            .join("");
          const page =
            panel.page != null
              ? `<div class="page-meta">${escapeHtml(copy.page.replace("{page}", String(panel.page)))}</div>`
              : "";
          const query = panel.keyword
            ? `<div class="query"><span>${escapeHtml(copy.query)}</span><b>${escapeHtml(panel.keyword)}</b></div>`
            : "";
          body = `<div class="pad"><div class="panel-box feed">${page}${query}${items}</div></div>`;
        }
      } else if (state?.state && state.state !== "unknown") {
        body = emptyBlock(copy.searchTitle, String(state.state), copy.tips);
      }
      this._host.innerHTML = `<ha-card>${title ? `<div class="title">${escapeHtml(title)}</div>` : ""}${body}</ha-card>`;
    }
  }

  class ImouTrialCard extends HTMLElement {
    constructor() {
      super();
      this._index = 0;
      this._bound = false;
      this._lastZh = null;
      this._timer = 0;
      this._paused = false;
      this.addEventListener("pointerenter", () => this._pause());
      this.addEventListener("pointerleave", () => this._resume());
      this.addEventListener("focusin", () => this._pause());
      this.addEventListener("focusout", (event) => {
        if (!this.contains(event.relatedTarget)) this._resume();
      });
      this._onVisibility = () => {
        if (document.hidden) this._stop();
        else if (!this._paused) this._start();
      };
      document.addEventListener("visibilitychange", this._onVisibility);
    }
    disconnectedCallback() {
      this._stop();
      document.removeEventListener("visibilitychange", this._onVisibility);
    }
    _pause() {
      this._paused = true;
      this._stop();
    }
    _resume() {
      this._paused = false;
      this._start();
    }
    _stop() {
      if (!this._timer) return;
      clearInterval(this._timer);
      this._timer = 0;
    }
    _start() {
      this._stop();
      if (this._paused || document.hidden) return;
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const count = this._copy()?.slides?.length || 0;
      if (count < 2) return;
      this._timer = window.setInterval(() => this._advance(), 10000);
    }
    _advance() {
      const count = this._copy().slides.length;
      if (count < 2) return;
      this._index = (this._index + 1) % count;
      this._paint(true);
    }
    setConfig(config) {
      this._config = config || {};
    }
    set hass(hass) {
      this._hass = hass;
      const zh = chineseLang(hass);
      if (this._bound && this._lastZh === zh) {
        return;
      }
      this._lastZh = zh;
      this._bound = false;
      this._render();
    }
    getCardSize() {
      return 8;
    }
    _copy() {
      return TRIAL_COPY[chineseLang(this._hass) ? "zh" : "en"];
    }
    _paint(smooth) {
      const c = this._copy();
      const slides = c.slides;
      this._index = Math.max(0, Math.min(this._index, slides.length - 1));
      const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const track = this._root?.querySelector(".track");
      if (track) {
        track.style.transition = smooth && !reduceMotion ? "" : "none";
        const page = track.parentElement?.clientWidth || 0;
        track.style.transform = `translateX(-${this._index * page}px)`;
      }
      this._root?.querySelectorAll(".dots button").forEach((btn, i) => {
        if (i === this._index) btn.setAttribute("aria-current", "true");
        else btn.removeAttribute("aria-current");
      });
      const counter = this._root?.querySelector(".counter");
      if (counter) counter.textContent = `${this._index + 1} / ${slides.length}`;
    }
    _render() {
      if (!this._hass) return;
      if (!this._root) {
        this._root = this.attachShadow({ mode: "open" });
      }
      const c = this._copy();
      const cfg = this._config || {};
      const wechat = cfg.wechat || "17799860785";
      const whatsapp = cfg.whatsapp || "+86 19106884129";
      const wechatLabel = cfg.wechat_label || c.wechat;
      // Footer copy follows index.1.html trialNote; ignore stale dashboard overrides.
      const trialNote = c.trialNote;
      const slides = c.slides;
      const slideHtml = slides
        .map((slide) => {
          const points = slide.points
            .map(
              (p) =>
                `<li><span><b>${escapeHtml(p[0])}</b><span class="point-line">${escapeHtml(p[1])}</span></span></li>`
            )
            .join("");
          const endpoint = slide.endpoint
            ? `<p class="more">${escapeHtml(c.clickHere)}: <a class="endpoint" href="${escapeHtml(slide.endpoint)}" target="_blank" rel="noopener">${escapeHtml(slide.kicker)}</a></p>`
            : "";
          const shot =
            slide.mock === "mcp"
              ? `<div class="shot"><img src="${MCP_SHOT}" alt="${escapeHtml(c.mcpAlt)}"></div>`
              : `<div class="shot"><img src="${BRIEFING_SHOT}" alt="${escapeHtml(c.shotAlt)}"></div>`;
          return `<article class="slide" data-slide="${escapeHtml(slide.id)}">
            <div class="slide-grid">
              <div class="copy">
                <span class="status ${escapeHtml(slide.status)}">${escapeHtml(slide.kicker)}</span>
                <h2>${escapeHtml(slide.title)}</h2>
                <ul class="points">${points}</ul>
                ${endpoint}
              </div>
              ${shot}
            </div>
          </article>`;
        })
        .join("");
      const dots = slides
        .map(
          (_, i) =>
            `<button type="button" data-i="${i}" aria-label="${escapeHtml(slides[i].title)}"></button>`
        )
        .join("");
      this._root.innerHTML = `
        <style>
          ${sharedCardStyles()}
          .deck { display:flex; flex-direction:column; min-height:360px; }
          .window { flex:1; overflow:hidden; }
          .track { display:flex; width:100%; height:100%; transition: transform .35s cubic-bezier(.2,.7,.2,1); }
          .slide { flex:0 0 100%; width:100%; min-width:0; display:flex; }
          .slide-grid { flex:1; display:grid; grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr); gap:1.1em; align-items:stretch; padding:0.85em 1em 0.4em; min-height:0; }
          .copy { display:flex; flex-direction:column; justify-content:center; min-width:0; }
          .status { display:inline-flex; align-items:center; padding:0.05em 0.5em; border-radius:1em; font-size:0.78em; font-weight:500; background:#e8f5e9; color:#2e7d32; width:fit-content; }
          h2 { margin:0.3em 0 0.2em; font-size:1.28em; font-weight:500; }
          .points { list-style:none; margin:0; padding:0; display:grid; gap:0.55em; font-size:0.95em; }
          .points li { display:flex; gap:0.4em; align-items:flex-start; }
          .points b { display:block; font-weight:500; }
          .point-line { display:block; margin-top:0.12em; color: var(--secondary-text-color, rgba(0,0,0,.6)); font-weight:400; }
          .more { margin: 0.55em 0 0; font-size: 0.95em; color: var(--secondary-text-color, rgba(0,0,0,.6)); }
          .endpoint { color: var(--primary-color, #0288d1); text-decoration: none; }
          .endpoint:hover { color: #0277bd; }
          .shot { min-width:0; min-height:0; height:100%; display:flex; align-items:center; justify-content:center; }
          .shot img { max-width:100%; max-height:100%; width:auto; height:auto; object-fit:contain; display:block; border-radius:0.4em; }
          .trial { flex:0 0 auto; display:flex; flex-direction:column; align-items:center; gap:0.35em; padding:0.35em 1em 0.55em; text-align:center; }
          .trial-note { margin:0; color: var(--secondary-text-color, rgba(0,0,0,.6)); font-size:0.86em; }
          .pager { display:flex; align-items:center; justify-content:center; gap:0.55em; font-size:0.85em; }
          .dots { display:flex; gap:0.35em; align-items:center; }
          .dots button { width:0.45em; height:0.45em; border:0; padding:0; border-radius:1em; background:#cfd8dc; cursor:pointer; }
          .dots button[aria-current="true"] { width:1.15em; background: var(--primary-color, #03a9f4); }
          .counter { color: var(--disabled-text-color, rgba(0,0,0,.45)); font-variant-numeric: tabular-nums; }
          .contact-row { display:flex; justify-content:center; gap:0.55em; flex-wrap:wrap; }
          .contact { border:1px solid var(--divider-color, rgba(0,0,0,.12)); background: var(--card-background-color, #fff); border-radius:0.4em; padding:0.15em 0.45em; text-decoration:none; color: inherit; cursor:pointer; font: inherit; font-size:1em; }
          .contact b { font-weight:500; }
          @media (max-width: 720px) { .slide-grid { grid-template-columns:1fr; } }
        </style>
        <ha-card>
          <div class="deck">
            <div class="window"><div class="track" tabindex="0">${slideHtml}</div></div>
            <div class="trial">
              <div class="pager">
                <div class="dots" role="tablist">${dots}</div>
                <span class="counter"></span>
              </div>
              <p class="trial-note">${escapeHtml(trialNote)}</p>
              <div class="contact-row">
                <button class="contact" type="button" data-wechat="${escapeHtml(wechat)}"><b>${escapeHtml(wechatLabel)}</b> ${escapeHtml(wechat)}</button>
                <a class="contact" href="https://wa.me/${escapeHtml(whatsapp.replace(/[^\d]/g, ""))}" target="_blank" rel="noopener"><b>${escapeHtml(c.whatsapp)}</b> ${escapeHtml(whatsapp)}</a>
              </div>
            </div>
          </div>
        </ha-card>`;
      this._root.querySelectorAll(".dots button").forEach((btn) => {
        btn.addEventListener("click", () => {
          this._index = Number(btn.dataset.i);
          this._paint(true);
          if (!this._paused) this._start();
        });
      });
      const wechatBtn = this._root.querySelector("[data-wechat]");
      wechatBtn?.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(wechat);
        } catch (_err) {
          /* ignore */
        }
        wechatBtn.innerHTML = `<b>${escapeHtml(wechatLabel)}</b> ${escapeHtml(c.copied)}`;
        setTimeout(() => {
          wechatBtn.innerHTML = `<b>${escapeHtml(wechatLabel)}</b> ${escapeHtml(wechat)}`;
        }, 1400);
      });
      this._bound = true;
      requestAnimationFrame(() => this._paint(false));
      this._start();
    }
  }

  if (!customElements.get("imou-life-insight-briefing-card")) {
    customElements.define("imou-life-insight-briefing-card", ImouBriefingCard);
  }
  if (!customElements.get("imou-life-insight-search-card")) {
    customElements.define("imou-life-insight-search-card", ImouSearchCard);
  }
  if (!customElements.get("imou-life-insight-trial-card")) {
    customElements.define("imou-life-insight-trial-card", ImouTrialCard);
  }

  window.customCards = window.customCards || [];
  for (const card of [
    {
      type: "imou-life-insight-briefing-card",
      name: "Imou AI Insight briefing",
      description: "Colored daily totals for AI Insight",
    },
    {
      type: "imou-life-insight-search-card",
      name: "Imou AI Insight search",
      description: "Search hits with thumbnails and chips",
    },
    {
      type: "imou-life-insight-trial-card",
      name: "Imou AI Insight trial",
      description: "Request-a-trial carousel",
    },
  ]) {
    if (!window.customCards.some((row) => row.type === card.type)) {
      window.customCards.push(card);
    }
  }
})();
