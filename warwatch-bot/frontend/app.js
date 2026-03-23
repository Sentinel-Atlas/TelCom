const tabs = document.querySelectorAll(".tab");
const tabContent = document.querySelectorAll(".tab-content");

tabs.forEach((btn) => {
  btn.addEventListener("click", () => {
    tabs.forEach((b) => b.classList.remove("active"));
    tabContent.forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(btn.dataset.tab).classList.add("active");
  });
});

const els = {
  settingsStatus: document.getElementById("settings_status"),
  aiProvider: document.getElementById("ai_provider"),
  aiApiKeyGroup: document.getElementById("ai_api_key_group"),
  ollamaHostGroup: document.getElementById("ollama_host_group"),
};

function providerDefaults(provider) {
  if (provider === "gemini") return "gemini-1.5-flash";
  if (provider === "ollama") return "llama3";
  return "llama3-8b-8192";
}

function applyProviderVisibility() {
  const provider = els.aiProvider.value;
  els.aiApiKeyGroup.style.display = provider === "ollama" ? "none" : "flex";
  els.ollamaHostGroup.style.display = provider === "ollama" ? "flex" : "none";
}

els.aiProvider.addEventListener("change", () => {
  applyProviderVisibility();
  const model = document.getElementById("ai_model");
  model.value = providerDefaults(els.aiProvider.value);
});

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `HTTP ${res.status}`);
  }
  return res.json();
}

async function loadSettings() {
  const s = await api("/api/settings");
  for (const key of [
    "telegram_bot_token",
    "telegram_user_id",
    "ai_provider",
    "ai_api_key",
    "ai_model",
    "ollama_host",
  ]) {
    const input = document.getElementById(key);
    if (input && s[key] != null) input.value = s[key];
  }
  document.getElementById("auto_notify").checked = !!s.auto_notify;
  applyProviderVisibility();
}

async function saveSettings() {
  const payload = {
    telegram_bot_token: document.getElementById("telegram_bot_token").value.trim(),
    telegram_user_id: document.getElementById("telegram_user_id").value.trim(),
    ai_provider: document.getElementById("ai_provider").value,
    ai_api_key: document.getElementById("ai_api_key").value.trim(),
    ai_model: document.getElementById("ai_model").value.trim(),
    auto_notify: document.getElementById("auto_notify").checked,
    ollama_host: document.getElementById("ollama_host").value.trim(),
  };
  const out = await api("/api/settings", { method: "POST", body: JSON.stringify(payload) });
  els.settingsStatus.textContent = `Saved.\nProvider: ${out.ai_provider}\nModel: ${out.ai_model}`;
}

async function testConnection() {
  const status = await api("/api/status");
  els.settingsStatus.textContent = JSON.stringify(status, null, 2);
}

async function loadChannels() {
  const data = await api("/api/channels");
  const tbody = document.getElementById("channels_table");
  tbody.innerHTML = "";
  for (const ch of data) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${ch.username}</td>
      <td class="${ch.is_active ? "badge-ok" : "badge-paused"}">${ch.is_active ? "✅ Active" : "⏸ Inactive"}</td>
      <td>${ch.last_scanned || "-"}</td>
      <td>
        <button data-action="toggle" data-username="${ch.username}" data-status="${!ch.is_active}">${ch.is_active ? "Pause" : "Activate"}</button>
        <button data-action="remove" data-username="${ch.username}">Remove</button>
      </td>
    `;
    tbody.appendChild(tr);
  }
}

async function addChannel() {
  const value = document.getElementById("channel_input").value.trim();
  if (!value) return;
  await api("/api/channels", { method: "POST", body: JSON.stringify({ username: value }) });
  document.getElementById("channel_input").value = "";
  await loadChannels();
}

document.getElementById("channels_table").addEventListener("click", async (e) => {
  const btn = e.target.closest("button");
  if (!btn) return;
  const username = btn.dataset.username;
  if (btn.dataset.action === "remove") {
    await api(`/api/channels/${encodeURIComponent(username)}`, { method: "DELETE" });
  } else if (btn.dataset.action === "toggle") {
    await api(`/api/channels/${encodeURIComponent(username)}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: btn.dataset.status === "true" }),
    });
  }
  await loadChannels();
});

async function scanAllNow() {
  await api("/api/trigger-summary", { method: "POST", body: JSON.stringify({ hours: 24 }) });
  await loadSummaries();
}

async function generateSummary() {
  const hours = Number(document.getElementById("summary_hours").value);
  await api("/api/trigger-summary", { method: "POST", body: JSON.stringify({ hours }) });
  await loadSummaries();
}

async function loadSummaries() {
  const list = await api("/api/summaries?limit=20");
  const root = document.getElementById("summaries_list");
  root.innerHTML = "";
  list.forEach((item) => {
    const wrap = document.createElement("div");
    wrap.className = "summary-item";
    wrap.innerHTML = `
      <div class="summary-head">
        <strong>${item.created_at || "-"}</strong>
        <span>${item.time_range_hours}h • ${item.trigger}</span>
      </div>
      <div class="summary-body">${item.summary_text || ""}</div>
    `;
    root.appendChild(wrap);
  });
}

async function runSearch() {
  const q = document.getElementById("search_query").value.trim();
  if (!q) return;
  const out = await api(`/api/search?q=${encodeURIComponent(q)}`);
  document.getElementById("search_summary").textContent = out.summary || "No summary.";
  const root = document.getElementById("search_results");
  root.innerHTML = "";
  out.messages.forEach((msg) => {
    const card = document.createElement("div");
    card.className = "msg-card";
    card.innerHTML = `
      <div><strong>${msg.channel_username}</strong> <span class="muted">${msg.timestamp}</span></div>
      <div>${(msg.text || msg.media_caption || "").slice(0, 350)}</div>
    `;
    root.appendChild(card);
  });
}

document.getElementById("save_settings").addEventListener("click", saveSettings);
document.getElementById("test_connection").addEventListener("click", testConnection);
document.getElementById("add_channel").addEventListener("click", addChannel);
document.getElementById("scan_now").addEventListener("click", scanAllNow);
document.getElementById("generate_summary").addEventListener("click", generateSummary);
document.getElementById("search_btn").addEventListener("click", runSearch);

loadSettings();
loadChannels();
loadSummaries();
setInterval(loadSummaries, 30000);
