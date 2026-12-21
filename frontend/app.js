/**
 * app.js — Frontend du gestionnaire de téléchargements.
 * Appelle l'API REST du backend Python.
 */
const BASE = "";
const tbody = document.getElementById("tbody");
const empty = document.getElementById("empty");
const urlInput = document.getElementById("urlInput");
const addBtn = document.getElementById("addBtn");

let downloads = [];

function statusClass(status) {
  switch (status) {
    case "active": return "active";
    case "waiting": return "waiting";
    case "complete": return "complete";
    case "error": return "error";
    default: return "waiting";
  }
}

function fmtBytes(num) {
  if (!num || num === "0") return "0 B";
  const n = Number(num);
  const k = 1024;
  const sizes = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.floor(Math.log(n) / Math.log(k));
  return parseFloat((n / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
}

function render() {
  const all = [...downloads.active, ...downloads.waiting, ...downloads.stopped];
  tbody.innerHTML = "";
  if (all.length === 0) {
    empty.style.display = "block";
    return;
  }
  empty.style.display = "none";

  all.forEach((d) => {
    const total = Number(d.totalLength || 0);
    const done = Number(d.completedLength || 0);
    const pct = total > 0 ? Math.round((done / total) * 100) : 0;
    const status = d.status || "unknown";
    const gid = d.gid || "";

    const row = document.createElement("tr");
    row.innerHTML = `
      <td>
        <div style="font-weight:500;">${d.files?.[0]?.path || gid}</div>
        <div class="size" style="max-width:400px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${d.files?.[0]?.uri?.[0] || ""}</div>
      </td>
      <td><span class="status ${statusClass(status)}">${status}</span></td>
      <td>
        <div style="background:#eee;height:6px;border-radius:3px;width:100%;overflow:hidden;">
          <div style="background:#0071e3;height:100%;width:${pct}%;"></div>
        </div>
        <div class="size">${pct}%</div>
      </td>
      <td class="size">${formatSpeed(d.downloadSpeed)}</td>
      <td class="size">${fmtBytes(total)}</td>
      <td class="actions">
        ${status === "active"
          ? `<button onclick="action('${gid}','pause')">Pause</button>`
          : `<button onclick="action('${gid}','resume')">Reprendre</button>`}
        <button class="danger" onclick="action('${gid}','remove')">Suppr.</button>
      </td>
    `;
    tbody.appendChild(row);
  });
}

function formatSpeed(speed) {
  if (!speed) return "0 B/s";
  return fmtBytes(speed) + "/s";
}

async function fetchJSON(path, opts = {}) {
  const res = await fetch(BASE + path, opts);
  return res.json();
}

async function load() {
  try {
    downloads = await fetchJSON("/api/downloads");
    render();
  } catch (e) {
    console.error(e);
    empty.textContent = "Impossible de joindre le backend. Démarrez-le avec `python backend/main.py`.";
    empty.style.display = "block";
  }
}

async function action(gid, act) {
  await fetchJSON(`/api/download/${gid}?action=${act}`, { method: "POST" });
  load();
}

async function addDownload() {
  const url = urlInput.value.trim();
  if (!url) return;
  addBtn.disabled = true;
  try {
    await fetchJSON("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ urls: [url] }),
    });
    urlInput.value = "";
    load();
  } catch (e) {
    alert("Erreur: " + e.message);
  } finally {
    addBtn.disabled = false;
  }
}

addBtn.addEventListener("click", addDownload);
urlInput.addEventListener("keydown", (e) => { if (e.key === "Enter") addDownload(); });

load();
setInterval(load, 3000);
