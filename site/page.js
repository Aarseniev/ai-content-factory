// The examples in recorded/ come from the live demo. Approving and the plan are simulated here, nothing is published.
const API = new URLSearchParams(location.search).get("api") || "https://larkmoor-demo.denmarkeast.cloudapp.azure.com/content-factory/api/";
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const { videos, caught, writes } = await (await fetch("recorded/all.json")).json();
let now, busy = false;

// Writes the article and wraps the sentence behind each scene, so that it can be marked while the voice speaks.
function write(box, text, scenes) {
  const plain = s => s.toLowerCase().replace(/[’‘]/g, "'").replace(/[“”]/g, '"').replace(/\s/g, " ");
  const all = plain(text), found = [];
  scenes.forEach((s, i) => {
    const q = plain(s.quote).trim().replace(/^["'.…\s]+|["'.…,;:\s]+$/g, "");
    const at = q ? all.indexOf(q) : -1;
    if (at >= 0) found.push([at, at + q.length, i]);
  });
  const cuts = [...new Set([0, text.length, ...found.flatMap(f => f.slice(0, 2)), ...[...text.matchAll(/\n+/g)].flatMap(m => [m.index, m.index + m[0].length])])].sort((a, b) => a - b);
  let p = el("p");
  box.append(p);
  cuts.slice(0, -1).forEach((from, n) => {
    const piece = text.slice(from, cuts[n + 1]);
    if (!piece.trim() && piece.includes("\n")) { p = el("p"); box.append(p); return; }
    const of = found.filter(f => f[0] <= from && f[1] >= cuts[n + 1]).map(f => f[2]);
    p.append(of.length ? Object.assign(el("span", {}, piece), { of }) : piece);
  });
}

function follow(film, box, job, line) {
  let last = -1;
  const step = () => {
    const v = job(), t = film.currentTime + .05;
    if (!v) return;
    let i = v.starts.findLastIndex(s => s <= t);
    if (i >= v.scenes.length) i = -1;   // the closing line of the company
    if (film.currentTime === 0 && film.paused && !film.autoplay) i = box.dataset.first ? 0 : -1;
    const key = v.file + i;
    if (key === last) return;
    last = key;
    let first;
    for (const s of box.querySelectorAll("span, mark")) {
      const on = s.of?.includes(i), m = on === (s.tagName === "MARK") ? s : Object.assign(el(on ? "mark" : "span", {}, s.textContent), { of: s.of });
      if (m !== s) s.replaceWith(m);
      if (on) first ??= m;
    }
    if (first && box.scrollHeight > box.clientHeight) box.scrollTo({ top: first.offsetTop - box.clientHeight / 3, behavior: calm ? "auto" : "smooth" });
    if (line) line.textContent = v.scenes[i] ? `In the article: “${v.scenes[i].quote}”` : "";
  };
  for (const e of ["timeupdate", "seeked", "play", "loadedmetadata"]) film.addEventListener(e, step);
  return step;
}

const film = $("film");
const step = follow(film, $("text"), () => now, $("now"));
$("text").dataset.first = "1";

function show(v, scroll) {
  now = v;
  $("text").replaceChildren(el("h3", { textContent: v.article }));
  write($("text"), v.text, v.scenes);
  film.poster = v.cover; film.src = v.file;
  $("title").textContent = v.title;
  $("about").textContent = v.description;
  $("tags").textContent = v.hashtags.map(h => "#" + h).join(" ");
  $("made").textContent = `${Math.round(v.seconds)} seconds long. Made in ${Math.floor(v.took / 60)} min ${Math.round(v.took % 60)} s on the demo server.` +
    (v.problems.length ? ` Please check: ${v.problems.map(p => p.why).join(" ")}` : " All sentences passed the fact check.");
  $("reply").textContent = "";
  for (const b of ["yes", "no", "again"]) $(b).disabled = false;
  for (const b of $("picks").children) b.setAttribute("aria-pressed", String(b.slug === v.slug));
  $("fresh").disabled = busy || !v.slug;
  step();
  if (scroll) film.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
}

for (const v of videos) {
  const b = el("button", { type: "button", slug: v.slug, onclick: () => show(v) }, el("img", { src: v.cover, alt: "", width: 50, height: 64, loading: "lazy" }), v.short);
  $("picks").append(b);
}

// The plan: Tuesday, Thursday and Saturday at 9:00, like in the settings of the demo
const plan = [];
function slot() {
  const d = new Date(Math.max(Date.now(), ...plan.filter(r => r.at).map(r => r.at)));
  do d.setDate(d.getDate() + 1); while (![2, 4, 6].includes(d.getDay()));
  d.setHours(9, 0, 0, 0);
  return d;
}
const nice = d => d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }) + ", 09:00";
function draw() {
  $("plan").replaceChildren(...(plan.length ? plan.map(r => el("tr", {}, ...[r.title, r.status, r.at ? nice(r.at) : "", r.at ? "YouTube, Instagram, TikTok" : ""].map(t => el("td", {}, t)))) :
    [el("tr", {}, el("td", { colSpan: 4, textContent: "Approve a video to see it here." }))]));
}
function decide(status) {
  const row = plan.find(r => r.file === now.file) || (plan.push({ file: now.file, title: now.title }), plan.at(-1));
  if (status === "Approved" && !row.at) row.at = slot();
  if (status === "Stopped") row.at = 0;
  row.status = status;
  $("reply").textContent = status === "Approved" ? `Approved. It goes out on ${nice(row.at)}.` : "Stopped. This video will not go out.";
  $("yes").disabled = status === "Approved"; $("no").disabled = status === "Stopped";
  draw();
}
$("yes").onclick = () => decide("Approved");
$("no").onclick = () => decide("Stopped");

async function call(path, body) {
  let r;
  try { r = await fetch(API + path, body && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }); }
  catch { throw new Error("The live demo does not answer right now. The recorded examples still work."); }
  const out = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(out.error || "The live demo does not answer right now. The recorded examples still work.");
  return out;
}
const SAYS = { script: "Claude writes the script, and the checks read it.", pictures: "Claude picks a photo for each scene.", voice: "The voice reads the script.", video: "FFmpeg adds the subtitles and cuts the video." };
function stage(s) {
  const order = Object.keys(SAYS), at = order.indexOf(s);
  for (const li of $("steps").children) { const n = order.indexOf(li.dataset.s); li.className = n < at || s === "done" ? "past" : n === at ? "on" : ""; }
}
async function make(order, about) {
  if (busy) return;
  busy = true;
  const buttons = [$("fresh"), $("own").querySelector("[type=submit]"), $("again")];
  buttons.forEach(b => b.disabled = true);
  $("steps").hidden = false; stage(""); $("live").textContent = "Asking the demo server.";
  try {
    const { id } = await call("make", order);
    for (let missed = 0; ;) {
      await new Promise(r => setTimeout(r, 1500));
      let j;
      try { j = await call("job/" + id); missed = 0; } catch (e) { if (++missed > 8) throw e; continue; }
      if (j.stage === "failed") throw new Error(j.error);
      stage(j.stage);
      if (j.stage === "waiting") $("live").textContent = j.ahead ? `Waiting. Videos before yours: ${j.ahead}.` : "Starting.";
      else if (SAYS[j.stage]) $("live").textContent = SAYS[j.stage];
      if (j.stage === "done") {
        $("live").textContent = "Your video is ready. It plays next to the text above.";
        busy = false;
        show({ ...about, ...j.script, id, file: API + j.video.file, cover: API + j.video.cover, starts: j.video.starts, seconds: j.video.seconds, took: j.took }, true);
        break;
      }
    }
  } catch (e) { $("live").textContent = e.message; }
  busy = false;
  buttons.forEach(b => b.disabled = false);
  $("fresh").disabled = !now.slug;
}
const about = () => ({ slug: now.slug, short: now.short, article: now.article, text: now.text });
$("fresh").onclick = () => make({ article: now.slug }, about());
$("again").onclick = () => { $("own").scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); make(now.id ? { again: now.id } : { article: now.slug }, about()); };
$("own").onsubmit = e => {
  e.preventDefault();
  const text = $("paste").value.trim();
  if (text.split(/\s+/).length < 80) { $("live").textContent = "Please paste at least 80 words, so there are enough facts for a video."; return; }
  make({ text }, { slug: "", short: "", article: "Your text", text });
};

$("caught").replaceChildren(...caught.map(c => el("div", {}, el("p", {}, el("span", {}, "The article"), c.source), el("p", {}, el("span", {}, "Planted in the script"), el("s", {}, c.planted)), el("p", {}, el("span", {}, "The check says"), c.why))));
$("writes").textContent = writes;

const hero = videos[0], top = $("hero-film"), button = $("hero-play");
write($("hero-text"), hero.text, hero.scenes);
follow(top, $("hero-text"), () => hero)();
const label = () => { button.textContent = top.paused ? "Play" : "Pause"; };
top.addEventListener("play", label); top.addEventListener("pause", label);
button.onclick = () => top.paused ? top.play() : top.pause();
if (!calm) top.play().catch(() => {});
label();
show(videos[0]);
draw();
