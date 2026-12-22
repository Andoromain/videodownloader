/**
 * background.js — Envoie les téléchargements à l'application.
 * Seul ce script lit le code de connexion : les pages web n'y ont pas accès.
 */

// Chrome lance un service worker ; Firefox charge ces fichiers par le manifeste.
if (typeof importScripts === "function") importScripts("server.js", "detector.js");

const MAX_ITEMS = 50;
const BADGE_MS = 4000;
const MAX_FALLBACKS = 5;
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

// Comme un navigateur : l'adresse complète pour le même site, sinon le site seul.
function refererFor(url, page) {
  if (!/^https?:/i.test(page || "")) return "";
  const source = new URL(page);
  source.hash = "";
  source.username = "";
  source.password = "";
  return source.origin === new URL(url).origin ? source.href : `${source.origin}/`;
}

// Flux déjà chargés par la page : le bon lecteur d'abord, du plus ancien au plus
// récent, car la liste principale est chargée avant ses variantes.
async function fallbacksFor(page) {
  if (page.tabId === undefined) return [];
  const known = await vdStreams(page.tabId);
  const near = known.filter((item) => item.frameId === page.frameId);
  const chosen = near.length ? near : known;
  return [...chosen.filter((item) => item.kind === "stream"), ...chosen.filter((item) => item.kind === "file")]
    .slice(0, MAX_FALLBACKS)
    .map((item) => ({ url: item.url, referer: refererFor(item.url, item.origin) }));
}

async function bodyFor(item, page) {
  const known = page.tabId === undefined ? [] : await vdStreams(page.tabId);
  const seen = known.find((entry) => entry.url === item.url);
  const referer = refererFor(item.url, (seen && seen.origin) || page.url);
  if (item.kind === "file") {
    return { urls: [item.url], referer, user_agent: navigator.userAgent };
  }
  const base = { url: item.url, quality: item.quality || "best", referer, title: page.title || "" };
  if (item.kind === "page") {
    // Une page ouverte directement n'a pas de page d'origine.
    return { ...base, referer: page.frameId ? referer : "", streams: await fallbacksFor(page) };
  }
  return base;
}

// Renvoie "" ou un message d'erreur.
async function sendItem(item, page, token) {
  const file = item.kind === "file";
  const res = await fetch(`${BASE_URL}${file ? "/api/download" : "/api/video"}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": `Bearer ${token}` },
    body: JSON.stringify(await bodyFor(item, page)),
  });
  if (res.ok) return "";
  const { error } = await res.json();
  return error || `Erreur ${res.status}`;
}

async function sendAll(items, page, token) {
  const errors = [];
  for (const item of items) {
    const error = await sendItem(item, page, token);
    if (error) errors.push(error);
  }
  const added = items.length - errors.length;
  if (errors.length) return { ok: added > 0, message: errors[0] };
  return { ok: true, message: added > 1 ? `${added} téléchargements ajoutés` : "Téléchargement ajouté" };
}

async function download(items, page) {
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
    return await sendAll(valid, page, token);
  } catch (err) {
    console.warn("[VideoDownloader]", err);
    return { ok: false, message: "Ouvrez l'application VideoDownloader" };
  }
}

// Lecteur intégré : la page d'origine est celle qui le contient.
function pageOf(sender) {
  return {
    tabId: sender.tab.id, frameId: sender.frameId, title: sender.tab.title,
    url: sender.frameId ? sender.tab.url : sender.url,
  };
}

async function downloadAndNotify(items, page) {
  const result = await download(items, page);
  showBadge(result.ok, result.message);
  return result;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return false;
  const fromPopup = !sender.tab || sender.url.startsWith(chrome.runtime.getURL(""));
  if (message.action === "streams" && fromPopup) {
    vdStreams(message.tabId).then(sendResponse);
    return true;
  }
  if (message.action !== "download") return false;
  downloadAndNotify(message.items, fromPopup ? message.page : pageOf(sender)).then(sendResponse);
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
chrome.contextMenus.onClicked.addListener((info, tab) => {
  const page = {
    tabId: tab && tab.id, frameId: info.frameId, title: tab && tab.title,
    url: info.frameUrl || info.pageUrl,
  };
  const url = info.menuItemId === "vd-download-link" ? info.linkUrl : info.srcUrl;
  if (/^https?:/i.test(url || "")) downloadAndNotify([{ kind: "file", url }], page);
  else downloadAndNotify([{ kind: "page", url: page.url }], page);
});
