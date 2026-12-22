/**
 * popup.js — Montre les vidéos trouvées ; rien ne part sans un clic.
 */
const content = document.getElementById("content");
const state = document.getElementById("state");
let page = {};

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

async function send(item, button) {
  button.disabled = true;
  state.className = "";
  state.textContent = "Envoi…";
  const answer = await chrome.runtime.sendMessage({ action: "download", items: [item], page });
  state.className = answer.ok ? "" : "error";
  state.textContent = answer.message;
  button.disabled = answer.ok;
  if (answer.ok) button.textContent = "Ajouté";
}

function makeQualities() {
  const select = make("select");
  select.setAttribute("aria-label", "Qualité");
  select.append(...VD_QUALITIES.map(([value, text]) => new Option(text, value)));
  return select;
}

function makeCard(item) {
  const card = make("div", "card");
  const row = make("div", "row");
  const button = make("button", "", "Télécharger");
  const choice = item.kind === "file" ? make("span", "muted", item.host) : makeQualities();
  button.type = "button";
  button.addEventListener("click", () => send({ ...item, quality: choice.value }, button));
  row.append(choice, button);
  card.append(make("div", "name", item.name), row);
  card.title = item.url;
  return card;
}

function show({ page: video, files }) {
  const parts = [];
  if (video) parts.push(make("h2", "", "Vidéo de cette page"), makeCard(video));
  if (files.length) {
    parts.push(make("h2", "", `Fichiers trouvés (${files.length})`), ...files.map(makeCard));
  }
  if (!parts.length) {
    parts.push(make("p", "muted", "Aucune vidéo trouvée. Lancez la lecture, puis rouvrez cette fenêtre."));
  }
  content.replaceChildren(...parts);
}

// Ajoute ce que le navigateur a chargé, y compris dans les lecteurs intégrés.
function withStreams(scan, streams) {
  const seen = new Set(scan.files.map((file) => file.url));
  const added = streams
    .filter((item) => !seen.has(item.url) && !(scan.page && VD_YOUTUBE.test(new URL(scan.page.url).hostname)))
    .map((item) => ({ ...item, name: vdName(item.url) || "Vidéo", host: new URL(item.url).host }));
  return { ...scan, files: [...scan.files, ...added] };
}

async function start() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    page = { tabId: tab.id, frameId: 0, title: tab.title, url: tab.url };
    const scan = await chrome.tabs.sendMessage(tab.id, { action: "scan" }, { frameId: 0 });
    show(withStreams(scan, await chrome.runtime.sendMessage({ action: "streams", tabId: tab.id })));
  } catch (err) {
    content.replaceChildren(make("p", "muted", "Page non analysable. Rechargez-la, puis réessayez."));
  }
}

document.getElementById("connect").addEventListener("click", () => chrome.runtime.openOptionsPage());
start();
