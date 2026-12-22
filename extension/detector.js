/**
 * detector.js — Retient, par onglet, les flux que le navigateur charge.
 *
 * Gardé en mémoire de session seulement : rien n'est écrit sur le disque ni
 * envoyé avant un clic de l'utilisateur.
 */
const VD_MAX_STREAMS = 20;
const VD_STREAM_PATH = /\.(m3u8|mpd)$/i;
const VD_STREAM_TYPE = /^(application\/(vnd\.apple\.mpegurl|x-mpegurl|dash\+xml)|audio\/(x-)?mpegurl)/i;
const VD_MEDIA_TYPE = /^(video|audio)\//i;
const VD_SEGMENT_PATH = /\.(ts|m4s|aac)$/i;
// YouTube découpe ses vidéos : ces morceaux ne servent à rien seuls.
const VD_IGNORED_HOST = /(^|\.)googlevideo\.com$/i;

const vdKey = (tabId) => `streams-${tabId}`;
let vdQueue = Promise.resolve();

// Une écriture à la fois : deux requêtes simultanées s'effaceraient.
function vdSerial(task) {
  vdQueue = vdQueue.then(task).catch((err) => console.warn("[VideoDownloader]", err));
  return vdQueue;
}

async function vdStreams(tabId) {
  await vdQueue;
  const key = vdKey(tabId);
  return (await chrome.storage.session.get(key))[key] || [];
}

function vdDetect({ url, type, responseHeaders = [] }) {
  const { pathname, hostname } = new URL(url);
  if (VD_IGNORED_HOST.test(hostname) || VD_SEGMENT_PATH.test(pathname)) return null;
  const header = responseHeaders.find((item) => item.name.toLowerCase() === "content-type");
  const mime = (header && header.value) || "";
  if (VD_STREAM_PATH.test(pathname) || VD_STREAM_TYPE.test(mime)) return "stream";
  return type === "media" && VD_MEDIA_TYPE.test(mime) ? "file" : null;
}

function vdOnHeaders(details) {
  if (details.tabId < 0 || details.statusCode >= 400) return;
  const kind = vdDetect(details);
  if (!kind) return;
  const { tabId, frameId, url } = details;
  const origin = details.originUrl || details.initiator || "";
  vdSerial(async () => {
    const key = vdKey(tabId);
    const known = (await chrome.storage.session.get(key))[key] || [];
    if (known.some((item) => item.url === url)) return;
    const entry = { url, kind, frameId, origin };
    await chrome.storage.session.set({ [key]: [...known, entry].slice(-VD_MAX_STREAMS) });
  });
}

const vdForget = (tabId) => vdSerial(() => chrome.storage.session.remove(vdKey(tabId)));

chrome.webRequest.onHeadersReceived.addListener(
  vdOnHeaders, { urls: ["http://*/*", "https://*/*"], types: ["xmlhttprequest", "media", "other"] },
  ["responseHeaders"]);
chrome.webRequest.onBeforeRequest.addListener(
  // Une page préchargée en arrière-plan ne remplace pas la page affichée.
  (details) => { if (details.documentLifecycle !== "prerender") vdForget(details.tabId); }, { urls: ["http://*/*", "https://*/*"], types: ["main_frame"] });
chrome.tabs.onRemoved.addListener((tabId) => { vdForget(tabId); });
