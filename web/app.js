// Bill Split page. Replays one recorded real run (data/run.json): the person's messages, the receipt photos,
// and every line, person and amount Bill Split answered with. The numbers come from data/proof.json.
// Line positions on the photos (data/photos.json) only place the highlights. The faces are drawn.
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
let RUN, PROOF, PHOTOS, S, at = 0, timers = [], drawn = null;

const FACES = { ana: "ana", ben: "ben", you: "you", ken: "ken" };
const name = (p) => (p === "you" ? "You" : p[0].toUpperCase() + p.slice(1));
function money(units, r) {
  const d = r.decimals ?? 2, sym = { USD: "$", EUR: "€", GBP: "£" }[(r.currency || "").toUpperCase()] ?? "";
  const v = d === 2 ? (units / 100).toFixed(2) : String(units);
  const [a, b] = v.split(".");
  return sym + a.replace(/\B(?=(\d{3})+(?!\d))/g, ",") + (b ? "." + b : "");
}
const frac = (f) => { const [n, d] = String(f).split("/").map(Number); return d ? n / d : n; };
const part = (f) => (frac(f) === 1 ? "" : `<b>${esc(f)}</b> `);
const short = (item) => String(item || "").replace(/\s+/g, " ").trim().replace(/\b([A-Z])([A-Z]+)\b/g, (m, a, b) => a + b.toLowerCase());
const price = (p, r) => { const n = Number(String(p).replace(/[^0-9.]/g, "")); return r.decimals === 2 ? Math.round(n * 100) : n; };

// ---- the receipt photo, cropped, with a highlight per line ----
function showPhoto(file, onReady) {
  const P = PHOTOS[file], img = $("photo");
  if (drawn === file && img.complete) return onReady && onReady();
  drawn = file;
  img.onload = () => {
    const [x1, y1, x2, y2] = P.crop, W = img.naturalWidth, H = img.naturalHeight;
    const phone = innerWidth < 900;
    const maxW = phone ? Math.min(innerWidth - 28, 360) : 380, maxH = phone ? 250 : 400;
    const aspect = ((x2 - x1) * W) / ((y2 - y1) * H);
    let w = maxW, h = w / aspect;
    if (h > maxH) { h = maxH; w = h * aspect; }
    const paper = $("paper");
    paper.style.width = `${w}px`; paper.style.height = `${h}px`;
    img.style.width = `${w / (x2 - x1)}px`;
    img.style.left = `${-x1 * w / (x2 - x1)}px`; img.style.top = `${-y1 * h / (y2 - y1)}px`;
    const rows = [...P.lines.map((y, i) => ["l" + i, y]), ["total", P.total], ["tax", P.tax], ["subtotal", P.subtotal]];
    const gap = P.lines.length > 1 ? (P.lines[1] - P.lines[0]) : 0.03;
    $("marks").innerHTML = rows.map(([id, y]) => {
      const top = ((y - y1) / (y2 - y1) - gap / (y2 - y1) * 0.55) * h, hh = gap / (y2 - y1) * h * 1.1;
      const left = ((P.x[0] - x1) / (x2 - x1)) * w, ww = ((P.x[1] - P.x[0]) / (x2 - x1)) * w;
      return `<span class="mark" id="m-${id}" style="top:${top}px;left:${left}px;width:${ww}px;height:${hh}px"></span>`;
    }).join("");
    onReady && onReady();
  };
  img.src = `img/receipts/${file}`;
}

// ---- the people and what each had ----
function people(r) {
  const order = r.shares.map((s) => s.person);
  $("people").style.setProperty("--n", order.length);
  $("people").innerHTML = order.map((p) =>
    `<article class="person" id="p-${p}"><img class="av" src="img/${FACES[p] || "you"}.jpg" alt=""><div class="nm">${esc(name(p))}</div>` +
    `<div class="amt small" id="a-${p}">–</div><ul class="items" id="i-${p}"></ul></article>`).join("");
}
function itemsOf(r, p) {
  return r.lines.map((l, i) => ({ l, i, f: l.who[p] })).filter((x) => x.f);
}
function itemsTotal(r, p) {
  return Math.round(itemsOf(r, p).reduce((t, x) => t + price(x.l.price, r) * frac(x.f), 0));
}
function sharedEvenly(r) {
  return r.shares.length > 1 && r.lines.every((l) => Object.keys(l.who).length === r.shares.length || !Object.keys(l.who).length);
}
function fillItems(r, p) {
  $("i-" + p).innerHTML = sharedEvenly(r)
    ? `<li class="chip"><b>1/${r.shares.length}</b> of everything</li>`
    : itemsOf(r, p).map((x) => `<li class="chip">${part(x.f)}${esc(short(x.l.item))}</li>`).join("");
}
function fly(fromEl, toEl, html, delay) {
  if (still || !fromEl || !toEl) return;
  const a = fromEl.getBoundingClientRect(), b = toEl.getBoundingClientRect();
  const c = document.createElement("span");
  c.className = "chip fly"; c.innerHTML = html;
  c.style.left = `${a.left}px`; c.style.top = `${a.top}px`;
  document.body.appendChild(c);
  const dx = b.left + b.width / 2 - a.left - c.offsetWidth / 2, dy = b.top + 10 - a.top;
  c.animate([{ transform: "translate(0,0) scale(1)", opacity: 0 }, { opacity: 1, offset: 0.15 },
    { transform: `translate(${dx}px,${dy}px) scale(.9)`, opacity: 1 }],
    { duration: 900, delay, easing: "cubic-bezier(.5,0,.3,1)", fill: "both" }).onfinish = () => c.remove();
}
function countTo(el, from, to, r, ms) {
  if (still) { el.textContent = money(to, r); return; }
  const t0 = performance.now();
  const tick = (t) => {
    const k = Math.min(1, (t - t0) / ms), e = 1 - (1 - k) ** 3;
    el.textContent = money(Math.round(from + (to - from) * e), r);
    if (k < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

// ---- steps ----
function said(step, extra) {
  $("said").innerHTML = esc(step.user_says) + (extra ? `<span class="mem">${extra}</span>` : "");
}
function sumBar(r, proof) {
  const parts = r.shares.map((s) => money(s.amount, r)).join(" + ");
  const how = r.tip ? `receipt ${money(r.receipt_total, r)} + ${esc(r.tip_note)} ${money(r.tip, r)}` : "the receipt total";
  return `<span class="eq"><span class="tick">✓</span>${parts} = ${money(r.total, r)}</span>` +
    `<span class="how">${how}</span>` + (proof ? `<span class="proof">${proof}</span>` : "");
}

function rail(k) {
  document.querySelectorAll(".rail button").forEach((b) => b.setAttribute("aria-current", Number(b.dataset.step) === k));
  const on = document.querySelector('.rail [aria-current="true"]');
  if (on) on.parentElement.scrollLeft = on.offsetLeft - 16;   // on a phone the row scrolls
}

function render(n, animate) {
  timers.forEach(clearTimeout); timers = [];
  at = n;
  $("stage").dataset.step = n;
  $("stage").classList.toggle("flagged", n === 5);
  rail(animate && n <= 3 ? 1 : n);
  const P = PROOF;
  const first = S.first, r = first.result;
  if (n <= 3) {
    showPhoto(first.photo, () => {
      people(r);
      said(first);
      document.querySelectorAll(".mark").forEach((m) => m.classList.remove("on", "bad"));
      $("sum").innerHTML = "";
      if (n === 0) return;
      // 1: each line goes to whoever had it
      r.lines.forEach((l, i) => {
        $("m-l" + i)?.classList.add("on");
        Object.keys(l.who).forEach((p, k) => fly($("m-l" + i), $("p-" + p), `${part(l.who[p])}${esc(short(l.item))}`, animate ? i * 260 + k * 90 : 0));
      });
      const after = animate && !still ? 1150 + r.lines.length * 260 : 0;
      timers.push(setTimeout(() => {
        r.shares.forEach((s) => {
          fillItems(r, s.person);
          $("a-" + s.person).textContent = money(itemsTotal(r, s.person), r);
        });
        if (n === 1) $("sum").innerHTML = `<span class="how">items only: ${r.shares.map((s) => money(itemsTotal(r, s.person), r)).join(" + ")} = ` +
          `${money(r.shares.reduce((t, s) => t + itemsTotal(r, s.person), 0), r)}, before tax and tip</span>`;
      }, after));
      if (n === 1) return;
      // 2: tax and tip, in proportion to what each had
      timers.push(setTimeout(() => {
        rail(2);
        ["tax", "total"].forEach((id) => $("m-" + id)?.classList.add("on"));
        r.shares.forEach((s, i) => {
          const el = $("a-" + s.person);
          el.classList.remove("small");
          countTo(el, itemsTotal(r, s.person), s.amount, r, animate ? 1100 : 0);
          if (animate) fly($("m-tax"), $("p-" + s.person), "+ tax + tip", i * 260);
        });
        $("sum").innerHTML = `<span class="how">+ tax and ${esc(r.tip_note)}, in proportion to what each person had</span>`;
      }, n === 2 ? after : (animate ? after + 200 : 0)));
      if (n === 2) return;
      // 3: the shares add up to the total, exactly
      timers.push(setTimeout(() => {
        rail(3);
        $("sum").innerHTML = sumBar(r, `Adds up to the total on <b>${P.splits_adding_up} of ${P.splits}</b> splits in the unseen test`);
      }, animate ? after + 1500 : 0));
    });
  } else if (n === 4) {
    const s4 = S.next_time, r4 = s4.result;
    showPhoto(s4.photo, () => {
      people(r4);
      const m = r4.remembered || {};
      said(s4, `From memory, said once last time: ${[m.split_with && `you split with ${esc(m.split_with)}`, m.usual_tip && `tip ${esc(m.usual_tip)}`].filter(Boolean).join(" · ")}`);
      r4.lines.forEach((l, i) => { $("m-l" + i)?.classList.add("on"); });
      r4.shares.forEach((s) => { fillItems(r4, s.person); const el = $("a-" + s.person); el.classList.remove("small"); countTo(el, 0, s.amount, r4, animate ? 900 : 0); });
      $("sum").innerHTML = sumBar(r4, "");
    });
  } else if (n === 5) {
    const s5 = S.bad_read, r5 = s5.result;
    showPhoto(s5.photo, () => {
      const m = r5.sums, f = (u) => money(u, r5);
      const parts = [f(m.subtotal ?? m.items), ...m.charges.map(([lab, v]) => `${esc(lab)} ${f(v)}`)].join(" + ");
      const fix = S.fixed && S.fixed.result && S.fixed.result.status === "split" ? S.fixed : null;
      $("people").style.setProperty("--n", 1);
      $("people").innerHTML = `<article class="flag">` +
        (r5.reason === "items"
          ? `<div class="math">The items add up to</div><div class="neq">${f(m.items)} <span>≠</span> <s>${f(m.subtotal)}</s></div>`
          : `<div class="math">${parts} =</div><div class="neq">${f(m.adds_to)} <span>≠</span> <s>${f(m.total)}</s></div>`) +
        `<div class="ask">${esc(s5.reply.replace(/^.*?\. /, "").split(" I won't")[0].replace(/ \([^)]*\)/g, ""))}</div>` +
        (fix ? `<div class="then">After you answer “${esc(fix.user_says)}”:<br>${fix.result.shares.map((x) => `${esc(name(x.person))} <b>${money(x.amount, fix.result)}</b>`).join(" · ")} ✓` +
          (fix.result.tip ? `<br><span class="how">${money(fix.result.receipt_total, fix.result)} + ${esc(fix.result.tip_note)} ${money(fix.result.tip, fix.result)} = ${money(fix.result.total, fix.result)}</span>` : "") + `</div>` : "") +
        `</article>`;
      said(s5);
      ["total", "tax", "subtotal"].forEach((id) => $("m-" + id)?.classList.add("bad"));
      $("sum").innerHTML = `<span class="eq bad"><span class="tick">✕</span>Doesn't add up: asks, never splits</span>` +
        `<span class="proof">Caught <b>${P.bad_reads_caught} of ${P.bad_reads}</b> bad reads in the unseen test</span>`;
    });
  }
}

function autoplay() {
  render(0);
  if (still) return render(3);
  timers.push(setTimeout(() => render(3, true), 300));   // lines fly, then tax and tip, then the check: about 4 s
}

function fillBelow() {
  const addr = Object.keys(RUN.agents).find((k) => RUN.agents[k] === "Bill Split");
  $("addr").textContent = addr;
  $("chat-link").href = `https://asi1.ai/ai/${addr}`;
  $("run-steps").innerHTML = RUN.steps.map((s) =>
    `<li><b>You</b>${s.photo ? " (photo)" : ""}: “${esc(s.user_says)}”<br>${esc(s.reply)}</li>`).join("");
}

document.querySelectorAll(".rail button").forEach((b) => b.onclick = () => render(Number(b.dataset.step), true));
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") render(Math.min(5, at + 1), true);
  if (e.key === "ArrowLeft") render(Math.max(1, at - 1), true);
});

Promise.all(["data/run.json", "data/proof.json", "data/photos.json"].map((u) => fetch(u).then((r) => r.json())))
  .then(([run, proof, photos]) => {
    RUN = run; PROOF = proof; PHOTOS = photos;
    S = Object.fromEntries(run.steps.map((s) => [s.id, s]));
    fillBelow();
    const want = parseInt(new URLSearchParams(location.search).get("step"));
    want ? render(want) : autoplay();
  })
  .catch(() => { document.querySelector(".headline").textContent = "Could not load the recorded run."; });
