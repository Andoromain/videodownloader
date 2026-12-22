/**
 * popup.js — Montre les vidéos trouvées ; rien ne part sans un clic.
 */
const content = document.getElementById("content");
const state = document.getElementById("state");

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
  const answer = await chrome.runtime.sendMessage({ action: "download", items: [item] });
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

function show({ page, files }) {
  const parts = [];
  if (page) parts.push(make("h2", "", "Vidéo de cette page"), makeCard(page));
  if (files.length) {
    parts.push(make("h2", "", `Fichiers trouvés (${files.length})`), ...files.map(makeCard));
  }
  if (!parts.length) {
    parts.push(make("p", "muted", "Aucune vidéo trouvée. Lancez la lecture, puis rouvrez cette fenêtre."));
  }
  content.replaceChildren(...parts);
}

async function start() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    show(await chrome.tabs.sendMessage(tab.id, { action: "scan" }, { frameId: 0 }));
  } catch (err) {
    content.replaceChildren(make("p", "muted", "Page non analysable. Rechargez-la, puis réessayez."));
  }
}

document.getElementById("connect").addEventListener("click", () => chrome.runtime.openOptionsPage());
start();
