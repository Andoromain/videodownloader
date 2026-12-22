const CHECK_URL = "http://127.0.0.1:8090/api/categories";
const input = document.getElementById("token");
const state = document.getElementById("state");

async function check(token) {
  try {
    const res = await fetch(CHECK_URL, { headers: { "Authorization": `Bearer ${token}` } });
    if (res.ok) return "";
    return res.status === 401 ? "Code invalide." : `Erreur ${res.status}.`;
  } catch (err) {
    return "Application injoignable. Démarrez VideoDownloader, puis réessayez.";
  }
}

document.getElementById("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const token = input.value.trim();
  const error = await check(token);
  if (error) {
    state.textContent = error;
    return;
  }
  await chrome.storage.local.set({ token });
  input.value = "";
  state.textContent = "Extension connectée. Vous pouvez fermer cette page.";
});
