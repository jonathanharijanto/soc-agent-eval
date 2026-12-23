"use strict";

const $ = id => document.getElementById(id);
const families = {all: "Overall", signin: "Sign-in", grant: "IAM", endpoint: "Endpoint",
                  consent: "OAuth", sharing: "Sharing"};
const providers = {openai: "OpenAI", claude: "Claude", gemini: "Gemini"};
let state, shown, selected, mode, polling;
const pct = (n, total) => Number((100 * n / total).toFixed(1)) + "%";
const usd = n => "$" + Number(n.toFixed(5));
const esc = str => String(str).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const runName = r => esc(r.name) + ($("history").checked ? " · #" + r.id : "");

async function request(path, body) {
  const response = await fetch(path, body ? {
    method: "POST", body: JSON.stringify(body),
    headers: {"Content-Type": "application/json", "X-Console": document.querySelector("meta[name=console]").content}
  } : {});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Restart the console and reload this page.");
  return data;
}

function notice(message, error = false, running = false) {
  const box = $("notice");
  box.hidden = false;
  box.classList.toggle("error", error);
  box.textContent = message;
  const button = document.createElement("button");
  button.textContent = running ? "Stop" : "Dismiss";
  button.className = "quiet";
  button.onclick = async () => {
    if (!running) return box.hidden = true;
    try {
      await request("/run", {kind: "cancel"});
      notice("Stopping after the current investigation…");
    } catch (err) { notice(err.message, true); }
  };
  box.append(button);
}

async function refresh() {
  state = await request("/state");
  $("launch").disabled = !!state.job?.running;
  render();
  if (state.job?.running) watch(state.job);
}

function watch(job) {
  clearTimeout(polling);
  notice(job.current + " · " + job.done + " of " + job.total + " cases complete", false, true);
  polling = setTimeout(async () => {
    try {
      const progress = await request("/status");
      if (progress.running) return watch(progress);
      await refresh();
      const msg = progress.cancelled ? "Stopped. " : "";
      notice(msg + progress.added + (progress.added === 1 ? " run" : " runs") +
             " added. " + progress.errors.join(" · "), !!progress.errors.length);
    } catch { notice("Lost connection. Restart the console or reload to reconnect.", true); }
  }, 600);
}

function render() {
  const newest = [...state.runs].reverse();
  const latest = newest.filter((row, i) =>
    newest.findIndex(r => r.name === row.name && r.kind === row.kind) === i);
  const rows = $("history").checked ? newest : latest;
  document.querySelector(".history").hidden = newest.length === latest.length;
  // Keep the newest six on the plot. Every run remains available in the table.
  $("limit").hidden = rows.length <= 6;
  const plotted = rows.slice(0, 6);
  rows.sort((a, b) => b.score.passed - a.score.passed || a.id - b.id);
  shown = rows.filter(r => plotted.includes(r));
  const used = new Set();
  shown.forEach(r => {
    const first = state.runs.find(o => o.kind === r.kind && o.name === r.name);
    let n = (first.id - 1) % 6;
    while (used.has(n)) n = (n + 1) % 6;
    used.add(n);
    r.color = "c" + n;
  });
  $("legend").innerHTML = shown.map(key).join("");
  draw();
  $("results").innerHTML = rows.map(r => {
    const s = r.score;
    const rank = 1 + rows.findIndex(o => o.score.passed === s.passed);
    return `<tr data-id="${r.id}">
      <td>${rank}</td><td><button class="agent">
      ${shown.includes(r) ? dot(r) : ""}
      <span>${runName(r)}</span><small>${esc(r.kind)}</small></button></td>
      <td>${pct(s.passed, s.total)}</td><td>${s.correct_verdicts}/${s.total}</td>
      <td>${s.evidence_passes}/${s.total}</td>
      <td class="${s.false_closures ? "bad" : ""}">${s.false_closures}</td>
      <td>${r.usd === null ? "—" : usd(r.usd)}</td><td>›</td></tr>`;
  }).join("");
}

const dot = r => `<span class="dot ${r.color}"></span>`;
const key = r => `<span class="key">${dot(r)}<i>${runName(r)}</i></span>`;

function draw() {
  const metric = $("metric").value;
  const axis = [100,75,50,25,0].map(n => `<div class="tick"><span>${n}%</span></div>`);
  const groups = Object.entries(families).map(([id, name]) => {
    let bars = "", tip = "";
    for (const r of shown) {
      const s = r.score;
      const points = id === "all" ? s : s.by_family[id];
      const n = points[metric], total = points.total;
      const h = 100 * n / total;
      bars += `<svg aria-hidden="true" class="${r.color}" viewBox="0 0 30 100" preserveAspectRatio="none">
        <rect y="${100-h}" width="30" height="${h}" rx="2" ry="1"/>
        ${n === 0 ? '<path d="M0 99H30V100H0Z"/>' : ""}</svg>`;
      tip += `<div class="line">${key(r)}<b>${n}/${total}</b></div>`;
    }
    return `<div tabindex="0" class="group"><strong>${name}</strong>${bars}<div class="tip">${tip}</div></div>`;
  });
  $("chart").innerHTML = `<div class="axis">${axis.join("")}</div><div class="groups">${groups.join("")}</div>`;
}

$("metric").onchange = draw;
$("history").onchange = render;
$("results").onclick = e => {
  const tr = e.target.closest("tr");
  if (!tr) return;
  selected = state.runs.find(r => r.id === Number(tr.dataset.id));
  const s = selected.score;
  $("run-title").textContent = selected.name;
  const stats = [selected.kind, s.passed + "/" + s.total + " passed",
    s.correct_verdicts + " correct verdicts", s.evidence_passes + " evidence checks passed",
    s.false_closures + " false closures", s.missed_escalations + " missed escalations"];
  if (selected.seconds !== null) stats.push(selected.seconds < .01 ? "<0.01s" : selected.seconds.toFixed(2) + "s");
  if (selected.usd !== null) stats.push(selected.requests + " requests", selected.tokens + " tokens", usd(selected.usd) + " estimated");
  $("summary").textContent = stats.join(" · ");
  $("fails").checked = false;
  showCases();
  $("detail").showModal();
};

function showCases() {
  const items = Object.entries(selected.score.cases)
    .filter(([,c]) => !$("fails").checked || !c.passed)
    .sort(([,a],[,b]) => Number(a.passed) - Number(b.passed));
  $("cases").innerHTML = items.map(([id,c]) => {
    const {calls,decision} = selected.trace.cases[id];
    const alert = state.alerts[id];
    const records = calls.slice(0,2).map(src => {
      const source = state.sources[id];
      const rows = Object.hasOwn(source, src) ? source[src] : [];
      const reads = rows.map(row => {
        const context = [row.subject, row.status, row.ref, row.time].filter(Boolean);
        return `<div class="read"><code>${esc(row.id)}</code>
          <div>${esc(row.detail || row.status || row.subject)}<small>${esc(context.join(" · "))}</small></div></div>`;
      });
      return `<h3>${esc(src)}</h3>${reads.join("") || "<p>No records</p>"}`;
    });
    return `<details><summary><code>${id}</code>${families[c.family]} · ${esc(c.actual)}
        <span class="${c.passed ? "good" : "bad"}">${c.passed ? "Pass" : "Fail"}</span></summary>
      <p>${esc(alert.rule)} · ${esc(alert.subject)} · ${esc(alert.time)}</p>
      <p>Expected · ${c.expected} / ${state.policy[c.expected]} / ${state.answers[id].evidence.join(", ")}</p>
      <p>Received · ${esc(decision.verdict)} / ${esc(decision.action)} / ${esc(decision.citations.join(", ") || "No citations")}</p>
      <p class="bad">${c.issues.join(" · ").replaceAll("_", " ")}</p>
      <details><summary>Retrieved evidence · ${calls.length} of 2 lookups</summary>
      ${records.join("") || "<p>No records retrieved</p>"}
      ${calls.length > 2 ? "<p>Additional calls returned no records.</p>" : ""}</details></details>`;
  }).join("") || "<p>All cases passed.</p>";
}

$("fails").onchange = showCases;
$("export").onclick = () => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(selected.trace, null, 2)], {type: "application/json"}));
  link.download = selected.name.replace(/[^a-zA-Z0-9_.-]/g, "_") + "-" + selected.id + ".trace.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

$("import").onclick = () => $("file").click();
$("file").onchange = async e => {
  const [file] = e.target.files;
  if (!file) return;
  try {
    if (file.size > 524288) throw new Error("Choose a trace smaller than 512 KiB.");
    await request("/run", {kind: "import", name: file.name.replace(/(?:\.trace)?\.json$/i, "").slice(0, 80), text: await file.text()});
    await refresh();
    if (!state.job?.running) notice("Scored " + file.name);
  } catch (err) { notice(err.message, true); }
  finally { e.target.value = ""; }
};

$("method").onclick = () => $("about").showModal();
document.querySelectorAll(".cross").forEach(btn => btn.onclick = () => btn.closest("dialog").close());
$("launch").onclick = () => {
  $("agent").replaceChildren(...state.agents.map(name => new Option(name,name)));
  document.querySelector('[data-mode="providers"]').disabled = state.offline;
  $("keys").innerHTML = Object.entries(state.models).map(([id, m]) =>
    `<label for="${id}">${providers[id]}<small>${esc(m.model)}</small></label>
     <input id="${id}" type="password" autocomplete="off" spellcheck="false" placeholder="API key">`).join("");
  setMode("demo");
  $("setup").showModal();
};

function clearKeys() {
  $("keys").querySelectorAll("input").forEach(input => input.value = "");
  $("confirm").checked = false;
}
$("setup").onclose = clearKeys;

function setMode(next) {
  mode = next;
  clearKeys();
  $("problem").textContent = "";
  document.querySelectorAll("[data-mode]").forEach(btn => {
    const active = btn.dataset.mode === mode;
    btn.setAttribute("aria-pressed", active);
    $(btn.dataset.mode).hidden = !active;
  });
  configure();
}

const filled = () => Object.keys(state.models).filter(id => $(id).value.trim());
function configure() {
  const ids = filled();
  const total = ids.reduce((sum,id) => sum + state.models[id].estimated_usd, 0);
  $("price").textContent = (ids.length ? "Est. " + usd(total) + " · " : "") +
    "Up to 45 requests per model · $" + state.guard + " local guard";
  $("start").disabled = mode === "providers" ? !ids.length || !$("confirm").checked :
                        mode === "custom" && !$("agent").value;
  $("start").textContent = {demo: "Run demo", providers: "Run selected models", custom: "Run my agent"}[mode];
}

document.querySelectorAll("[data-mode]").forEach(btn => btn.onclick = () => setMode(btn.dataset.mode));
$("keys").oninput = () => { $("confirm").checked = false; configure(); };
$("confirm").onchange = configure;
$("start").onclick = async () => {
  const payload = {kind: mode};
  if (mode === "providers") {
    payload.keys = Object.fromEntries(filled().map(id => [id, $(id).value.trim()]));
    payload.confirmed = $("confirm").checked;
  }
  if (mode === "custom") payload.agent = $("agent").value;
  const count = mode === "demo" ? 2 : mode === "providers" ? filled().length : 1;
  $("start").disabled = true;
  clearKeys();
  try {
    const pending = request("/run", payload);
    delete payload.keys;
    await pending;
    $("setup").close();
    $("launch").disabled = true;
    watch({current: "Running", done: 0, total: 15 * count});
  } catch (err) {
    $("problem").textContent = err.message;
    configure();
  }
};
refresh().catch(() => notice("Cannot load results. Check the local server and reload.", true));
