/**
 * background.js — Envoie les téléchargements à l'application.
 * Seul ce script lit le code de connexion : les pages web n'y ont pas accès.
 */

// Chrome lance un service worker ; Firefox charge ces fichiers par le manifeste.
if (typeof importScripts === "function") importScripts("server.js");

const MAX_ITEMS = 50;
const BADGE_MS = 4000;
const KINDS = ["file", "stream", "page"];

function showBadge(ok, message) {
  chrome.action.setBadgeBackgroundColor({ color: ok ? "#15803d" : "#c62828" });
  chrome.action.setBadgeText({ text: ok ? "✓" : "!" });
  chrome.action.setTitle({ title: message });
  setTimeout(() => {
    chrome.action.setBadgeText({ text: "" });
    chrome.action.setTitle({ title: "VideoDownloader" });
  }, BADGE_MS);
}

function requestConnection(message) {
  chrome.tabs.create({ url: chrome.runtime.getURL("options.html") });
  return { ok: false, message };
}

// Renvoie "" ou un message d'erreur.
async function sendItem(item, token) {
  const file = item.kind === "file";
  const res = await fetch(`${BASE_URL}${file ? "/api/download" : "/api/video"}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
    body: JSON.stringify(file ? { urls: [item.url] } : { url: item.url, quality: item.quality || "best" }),
  });
  if (res.ok) return "";
  const { error } = await res.json();
  return error || `Erreur ${res.status}`;
}

async function sendAll(items, token) {
  const errors = [];
  for (const item of items) {
    const error = await sendItem(item, token);
    if (error) errors.push(error);
  }
  const added = items.length - errors.length;
  if (errors.length) return { ok: added > 0, message: errors[0] };
  return { ok: true, message: added > 1 ? `${added} téléchargements ajoutés` : "Téléchargement ajouté" };
}

async function download(items) {
  const valid = (Array.isArray(items) ? items : [])
    .filter((item) => item && KINDS.includes(item.kind) && /^https?:\/\//i.test(item.url))
    .slice(0, MAX_ITEMS);
  if (!valid.length) return { ok: false, message: "Aucune vidéo à télécharger" };
  const { token } = await chrome.storage.local.get("token");
  if (!token) return requestConnection("Connectez d'abord l'extension");
  try {
    if (!(await verifyServer(token))) {
      return requestConnection("Code invalide : reconnectez l'extension");
    }
    return await sendAll(valid, token);
  } catch (err) {
    console.warn("[VideoDownloader]", err);
    return { ok: false, message: "Ouvrez l'application VideoDownloader" };
  }
}

async function downloadAndNotify(items) {
  const result = await download(items);
  showBadge(result.ok, result.message);
  return result;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id || message.action !== "download") return false;
  downloadAndNotify(message.items).then(sendResponse);
  return true; // Réponse asynchrone.
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "vd-download-link",
      title: "Télécharger avec VideoDownloader",
      contexts: ["link"],
    });
    chrome.contextMenus.create({
      id: "vd-download-media",
      title: "Télécharger ce média avec VideoDownloader",
      contexts: ["image", "video", "audio"],
    });
  });
});

// L'application reconnaît elle-même les liens vers YouTube et les autres sites.
chrome.contextMenus.onClicked.addListener((info) => {
  const url = info.menuItemId === "vd-download-link" ? info.linkUrl : info.srcUrl;
  if (/^https?:/i.test(url || "")) downloadAndNotify([{ kind: "file", url }]);
  else downloadAndNotify([{ kind: "page", url: info.frameUrl || info.pageUrl }]);
});
