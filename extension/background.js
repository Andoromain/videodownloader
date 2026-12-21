/**
 * background.js — Service worker de l'extension V2.
 * - Clic sur l'icône : analyse l'onglet actif.
 * - Menu contextuel clic-droit sur lien/image/vidéo : téléchargement direct.
 */

chrome.action.onClicked.addListener((tab) => {
  chrome.tabs.sendMessage(tab.id, { action: "scan" }, (response) => {
    if (chrome.runtime.lastError) {
      console.warn("[VideoDownloader]", chrome.runtime.lastError.message);
      return;
    }
    console.log(`[VideoDownloader] ${response.count} URL(s) détectée(s) sur l'onglet`);
  });
});

// Menu contextuel : clic-droit sur un lien ou une média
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

chrome.contextMenus.onClicked.addListener((info, tab) => {
  let url = null;
  if (info.menuItemId === "vd-download-link") {
    url = info.linkUrl;
  } else if (info.menuItemId === "vd-download-media") {
    url = info.srcUrl;
  }
  if (!url) return;

  chrome.tabs.sendMessage(tab.id, {
    action: "downloadUrl",
    url: url,
  }, (response) => {
    if (chrome.runtime.lastError) {
      console.warn("[VideoDownloader]", chrome.runtime.lastError.message);
    }
  });
});

// Réception de messages depuis le content script (détection automatique)
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.action === "detected") {
    console.log(`[VideoDownloader] ${msg.count} vidéo(s) détectée(s) automatiquement`);
    sendResponse({ ok: true });
  }
  return true;
});
