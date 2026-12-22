/**
 * background.js — Service worker de l'extension.
 * Seul ce script connaît le code de connexion : les pages web n'y ont pas accès.
 */

// Chrome lance un service worker ; Firefox charge server.js par le manifeste.
if (typeof importScripts === "function") importScripts("server.js");

const API_URL = `${BASE_URL}/api/download`;
const MAX_URLS = 50;
const BADGE_MS = 4000;

function showBadge(text, color, title) {
  chrome.action.setBadgeBackgroundColor({ color });
  chrome.action.setBadgeText({ text });
  chrome.action.setTitle({ title });
  setTimeout(() => chrome.action.setBadgeText({ text: "" }), BADGE_MS);
}

function showError(message) {
  console.warn("[VideoDownloader]", message);
  showBadge("!", "#c62828", message);
}

function requestConnection(message) {
  showError(message);
  chrome.tabs.create({ url: chrome.runtime.getURL("options.html") });
}

async function sendUrl(url, token) {
  const res = await fetch(API_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`,
    },
    body: JSON.stringify({ urls: [url] }),
  });
  if (res.status === 401) return "unauthorized";
  return res.ok ? "ok" : "error";
}

// Un téléchargement par adresse : aria2 traite une liste comme des miroirs.
async function sendToBackend(urls) {
  const valid = urls
    .filter((url) => typeof url === "string" && /^https?:\/\//i.test(url))
    .slice(0, MAX_URLS);
  if (!valid.length) {
    showError("Aucune vidéo trouvée");
    return;
  }
  const { token } = await chrome.storage.local.get("token");
  if (!token) {
    requestConnection("Extension non connectée à l'application");
    return;
  }
  let added = 0;
  try {
    if (!(await verifyServer(token))) {
      requestConnection("Code invalide, ou un autre programme occupe le port 8090");
      return;
    }
    for (const url of valid) {
      const result = await sendUrl(url, token);
      if (result === "unauthorized") {
        requestConnection("Code de connexion invalide");
        return;
      }
      if (result === "ok") added += 1;
    }
  } catch (err) {
    showError("Application VideoDownloader injoignable. Démarrez-la.");
    return;
  }
  if (added) showBadge(String(added), "#15803d", `${added} téléchargement(s) ajouté(s)`);
  else showError("Adresse refusée par l'application");
}

// Clic sur l'icône : analyse l'onglet actif.
chrome.action.onClicked.addListener((tab) => {
  chrome.tabs.sendMessage(tab.id, { action: "scan" }, (response) => {
    if (chrome.runtime.lastError || !response) {
      showError("Page non analysable. Rechargez-la.");
      return;
    }
    sendToBackend(response.urls);
  });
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

chrome.contextMenus.onClicked.addListener((info) => {
  const url = info.menuItemId === "vd-download-link" ? info.linkUrl : info.srcUrl;
  if (url) sendToBackend([url]);
});
