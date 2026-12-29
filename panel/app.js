const $ = (id) => document.getElementById(id);

async function api(path, keyHeader, keyValue, body) {
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "Content-Type": "application/json", [keyHeader]: keyValue },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Error ${res.status}`);
  return data;
}

const team = (path, body) => api(path, "X-Api-Key", $("teamKey").value, body);
const admin = (path, body) => api(path, "X-Admin-Key", $("adminKey").value, body);

// textContent evita que una respuesta del modelo se ejecute como HTML.
function line(parent, tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}

$("chat").addEventListener("submit", async (event) => {
  event.preventDefault();
  const card = document.createElement("article");
  const prompt = $("prompt").value;
  line(card, "strong", prompt);
  try {
    const r = await team("/api/chat", { prompt });
    line(card, "p", r.text);
    const origin = r.cached ? "desde la caché" : `modelo ${r.model}${r.fallback ? " (respaldo)" : ""}`;
    line(card, "small", `${origin} · $${r.cost_usd.toFixed(6)}`);
  } catch (error) {
    line(card, "p", error.message);
  }
  $("answers").prepend(card);
});

$("refresh").addEventListener("click", async () => {
  try {
    const [teams, m] = await Promise.all([admin("/api/teams"), admin("/api/metrics")]);
    $("teams").replaceChildren();
    for (const t of teams) {
      line($("teams"), "p", `${t.team}: $${t.spent_usd.toFixed(6)} de $${t.budget_usd.toFixed(2)}`);
      const bar = line($("teams"), "progress", "");
      bar.max = t.budget_usd;
      bar.value = t.spent_usd;
    }
    $("metrics").textContent = `Solicitudes: ${m.requests} · Caché: ${(m.cache_rate * 100).toFixed(0)} % · ` +
      `Rechazadas: ${m.rejected} · Errores: ${(m.error_rate * 100).toFixed(1)} % · p95: ${m.p95_ms.toFixed(1)} ms`;
  } catch (error) {
    $("metrics").textContent = error.message;
  }
});

for (const button of document.querySelectorAll("[data-down]")) {
  button.addEventListener("click", async () => {
    try {
      const r = await admin("/api/drill", { down: button.dataset.down || null });
      $("drill").textContent = r.down ? `Simulando la caída del modelo ${r.down}` : "Todos los modelos activos";
    } catch (error) {
      $("drill").textContent = error.message;
    }
  });
}
