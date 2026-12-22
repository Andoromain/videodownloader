/**
 * content.js — Liste les vidéos de la page quand l'extension le demande.
 */
function vdFindFiles() {
  const urls = new Set();
  document.querySelectorAll("video, audio, source").forEach((el) => {
    urls.add(el.currentSrc || el.src);
  });
  document.querySelectorAll("a[href]").forEach((link) => urls.add(link.href));
  performance.getEntriesByType("resource").forEach((entry) => urls.add(entry.name));
  // Les morceaux de flux, les miniatures et les scripts n'ont pas de type connu.
  return [...urls]
    .map((url) => ({ url, kind: url ? vdKind(url) : null }))
    .filter((item) => item.kind)
    .map((item) => ({ ...item, name: vdName(item.url), host: vdParse(item.url).host }));
}

function vdScan() {
  const onYoutube = VD_YOUTUBE.test(location.hostname);
  const players = [...document.querySelectorAll("video")].filter(vdIsPlayer);
  const embedded = players.some((video) => (vdSource(video) || {}).kind === "page");
  const known = onYoutube && VD_YOUTUBE_VIDEO.test(location.pathname);
  const page = known || (embedded && !onYoutube) ? vdPageUrl(onYoutube ? null : players[0]) : null;
  return {
    page: page ? { kind: "page", url: page, name: document.title } : null,
    files: onYoutube ? [] : vdFindFiles(),
  };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message.action === "scan") sendResponse(vdScan());
});
