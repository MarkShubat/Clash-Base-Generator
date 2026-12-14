// Режим «Атака»: высадки поверх базы -> рецепт scenarios/*.json. Расстановку не меняет.
// Координаты: те же xy()/поворот группы, что и у редактора базы. Время: тики по 50 мс.
(() => {
const UNITS = ["Super Barbarian","Sneaky Archer Squad","Super Giant","Battle Ram","Minion Squad","Super Wizard","Rocket Balloon Squad","Skeleton Barrel Squad","Flying Fortress","Siege Cart Squad","Super PEKKA","Hog Squad","Super Dragon","Mountain Golem","InfernoDragon","Super Miner","Mega Sparky"];
const SPELLS = ["Heal","Jump","Lightning","Frost","Rage","Graveyard","Endless Haste"];
const LAST = 3599, KEY = "attack-draft";
let on = false, orders = [], card = null, now = 0, span = 1200, moving = null, red = new Set();
const short = n => n.split(" ").map(w => w[0]).join("").slice(0, 3);
const sec = t => (t / 20).toFixed(2);
const left = t => { const r = 180 - t / 20; return Math.floor(r / 60) + ":" + (r % 60).toFixed(2).padStart(5, "0"); };
const isSpell = n => SPELLS.includes(n);

document.head.insertAdjacentHTML("beforeend", `<style>
#atk{display:none;margin-top:10px}.attacking #atk{display:block}.attacking main>aside,.attacking .head,.attacking .legend,.attacking .foot{display:none}
.attacking main{grid-template-columns:1fr}.attacking .board{width:min(100%,760px,calc(100vh - 340px));min-width:320px}
#atk .row{display:flex;gap:5px;flex-wrap:wrap;align-items:center;justify-content:center;margin:6px 0}
#atk button,#atk select{padding:4px 8px;font-size:12px}#atk button.on{border-color:var(--green);background:#31452f}#atk button.spell{color:#c9b6ff}
#time{width:100%}#marks{position:relative;height:8px}#marks i{position:absolute;width:2px;height:8px;background:var(--green)}
#atk input[type=number]{width:80px;background:#101813;color:var(--text);border:1px solid var(--line)}
#list{max-height:220px;overflow:auto;font-size:12px}#list .row{justify-content:flex-start;margin:2px 0}#list .cur{color:#fff0a0}</style>`);
const board = document.querySelector(".board");
board.insertAdjacentHTML("beforebegin", `<div id="atk">
<div class="row"><b id="clock"></b><button data-step="-20">−1 с</button><button data-step="-1">−1 тик</button><button data-step="1">+1 тик</button><button data-step="20">+1 с</button>
<label>Шкала <select id="span"><option value="600">30 с</option><option value="1200" selected>60 с</option><option value="3599">180 с</option></select></label>
<label>Секунда <input id="secs" type="number" min="0" max="179.95" step="0.05"></label></div>
<input id="time" type="range" min="0" step="4"><div id="marks"></div>
<div class="row" id="cards">${[...UNITS, ...SPELLS].map(n => `<button draggable="true" data-card="${n}" class="${isSpell(n) ? "spell" : ""}">${n}</button>`).join("")}</div>
<div class="row"><label>Привязка <select id="snap"><option value="1">центр клетки</option><option value="0.5" selected>полклетки</option><option value="0.1">0,1 клетки</option></select></label><label>Штук за клик <input id="many" type="number" min="1" max="50" value="1"></label><label>Имя <input id="rname" value="my_attack"></label>
<button id="save">Экспорт рецепта</button><button id="open">Импорт рецепта</button><input id="rfile" type="file" accept=".json" hidden><button id="wipe">Очистить атаку</button></div></div>`);
board.insertAdjacentHTML("afterend", `<div id="alist"></div>`);
document.querySelector(".actions").insertAdjacentHTML("afterbegin", `<button id="mode">⚔ Атака</button>`);
const atk = $("atk"); $("alist").append(Object.assign(document.createElement("div"), {id: "list"}));

const persist = () => { try { localStorage.setItem(KEY, JSON.stringify({district, orders})); } catch {} };
function redZone() {
  const s = new Set();
  for (const o of placed) {
    const i = item(o); if (o.kind === "trap" || i.name === "Wall") continue;
    for (let x = o.x - 4; x < o.x + i.width + 4; x++) for (let y = o.y - 4; y < o.y + i.height + 4; y++) s.add(x + "," + y);
  }
  return s;
}
function paint() {
  const g = map.firstElementChild; if (!on || !g) return;
  let s = "";
  red = redZone();
  for (const k of red) { const [x, y] = k.split(",").map(Number); if (topo.map.cells[y]?.[x] === "deployment_zone") s += `<rect x="${x*16}" y="${y*16}" width="16" height="16" fill="#c01c28" fill-opacity=".4" pointer-events="none"/>`; }
  const cells = new Map();
  orders.forEach((o, n) => { const k = o.x + "," + o.y; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(n); });
  for (const list of cells.values()) {
    const shown = list.filter(n => orders[n].at <= now), n = shown.at(-1) ?? list[0], o = orders[n];
    const cx = o.x * 16 + 8, cy = o.y * 16 + 8, fresh = shown.some(i => now - orders[i].at < 20);
    s += `<g data-order="${n}" opacity="${shown.length ? 1 : .3}" transform="rotate(-90 ${cx} ${cy})"><circle cx="${cx}" cy="${cy}" r="11" fill="${isSpell(o.card) ? "#7b4fd0" : "#d0342c"}" stroke="${fresh ? "#fff0a0" : "#000"}" stroke-width="${fresh ? 3 : 1}"/><text class="mode-mark" x="${cx}" y="${cy}" font-size="10">${short(o.card)}</text>${list.length > 1 ? `<text class="mode-mark" x="${cx+10}" y="${cy-10}" font-size="11">${shown.length}/${list.length}</text>` : ""}<title>${list.map(i => sec(orders[i].at) + " с " + orders[i].card).join("\n")}</title></g>`;
  }
  g.insertAdjacentHTML("beforeend", s);
}
function panel() {
  $("time").max = span; $("time").value = Math.min(now, span);
  $("secs").value = sec(now);
  $("clock").textContent = `${sec(now)} с · тик ${now} · на таймере ${left(now)}`;
  $("marks").innerHTML = orders.filter(o => o.at <= span).map(o => `<i style="left:${o.at / span * 100}%"></i>`).join("");
  $("list").innerHTML = orders.map((o, n) => `<div class="row ${o.at === now ? "cur" : ""}"><input type="number" step="0.05" min="0" max="179.95" value="${sec(o.at)}" data-at="${n}"> с <button data-jump="${n}">${o.card}</button> (${o.x},${o.y}) <button data-del="${n}">✕</button></div>`).join("") || "<p>Выберите карту и кликните по клетке (или перетащите). Юниты — жёлтая зона, заклинания — куда угодно.</p>";
}
const baseDraw = draw;
draw = () => { baseDraw(); paint(); };
const refresh = () => { orders.sort((a, b) => a.at - b.at); persist(); draw(); panel(); };
const setTime = t => { if (!Number.isFinite(t)) return; now = Math.max(0, Math.min(LAST, Math.round(t))); if (now > span) { span = LAST; $("span").value = LAST; } draw(); panel(); };

function allowed(name, x, y) {
  const [cx, cy] = [x, y].map(v => Math.floor(v + .5));
  if (isSpell(name)) return true;
  if (topo.map.cells[cy][cx] !== "deployment_zone") { msg("Юнита можно ставить только в жёлтую зону.", "error"); return false; }
  // Позже первого тика здания могли быть разрушены: решает движок.
  const first = orders.length ? orders[0].at : now;
  if (red.has(cx + "," + cy) && now <= first) { msg("Красная клетка: слишком близко к зданию в начале боя.", "error"); return false; }
  msg(red.has(cx + "," + cy) ? "Клетка была запретной: сработает, только если здание рядом уже разрушено." : "", red.has(cx + "," + cy) ? "error" : "");
  return true;
}
// Целое число - центр клетки, .5 - граница между клетками.
function point(e) {
  const r = map.getBoundingClientRect(), step = +$("snap").value;
  const snap = v => +Math.max(-.5, Math.min(49.4, Math.round(v / step) * step)).toFixed(2);
  return [snap((e.clientY - r.top) / r.height * 50 - .5), snap(49.5 - (e.clientX - r.left) / r.width * 50)];
}
function drop(e, name) {
  const [x, y] = point(e);
  if (!allowed(name, x, y)) return;
  const many = Math.max(1, Math.min(50, +$("many").value || 1));
  for (let k = 0; k < many; k++) orders.push({card: name, x, y, at: now});
  refresh();
}
// В режиме атаки события карты перехватываются до редактора базы.
const catchMap = (type, fn) => board.addEventListener(type, e => { if (!on) return; e.stopPropagation(); e.preventDefault(); fn(e); }, true);
catchMap("pointerdown", e => { const g = e.target.closest("[data-order]"); moving = g ? {o: orders[+g.dataset.order], from: point(e).join()} : null; });
catchMap("pointerup", e => {
  if (!moving) return;
  const {o, from} = moving, [x, y] = point(e);
  if (point(e).join() !== from) { moving.done = true; if (allowed(o.card, x, y)) { o.x = x; o.y = y; refresh(); } }
});
catchMap("click", e => { const skip = moving?.done; moving = null; if (!skip && card) drop(e, card); });
catchMap("dragover", () => {});
catchMap("drop", e => { const n = e.dataTransfer.getData("text/plain"); if (n) drop(e, n); });

$("mode").onclick = () => {
  on = !on; document.body.classList.toggle("attacking", on); $("alist").hidden = !on;
  $("mode").textContent = on ? "← К базе" : "⚔ Атака"; tool = selected = null;
  if (on && !orders.length) try { const d = JSON.parse(localStorage.getItem(KEY)); if (d?.district === district) orders = d.orders; } catch {}
  draw(); panel();
};
$("district").addEventListener("change", () => { orders = []; panel(); });
$("time").oninput = e => setTime(+e.target.value);
$("span").onchange = e => { span = +e.target.value; setTime(Math.min(now, span)); };
$("secs").onchange = e => setTime(e.target.value * 20);
atk.addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.step) setTime(now + +b.dataset.step);
  if (b.dataset.card) { card = b.dataset.card; atk.querySelectorAll("[data-card]").forEach(c => c.classList.toggle("on", c === b)); }
});
$("cards").addEventListener("dragstart", e => e.dataTransfer.setData("text/plain", e.target.dataset.card));
$("list").onclick = e => {
  const d = e.target.dataset;
  if (d.del !== undefined) { orders.splice(+d.del, 1); refresh(); }
  if (d.jump !== undefined) setTime(orders[+d.jump].at);
};
$("list").onchange = e => { const o = orders[+e.target.dataset.at]; if (o) { o.at = Math.max(0, Math.min(LAST, Math.round(e.target.value * 20) || 0)); refresh(); } };
$("wipe").onclick = () => { orders = []; refresh(); };
$("save").onclick = () => {
  if (!orders.length) return msg("Нет высадок.", "error");
  if (orders.length > 400) return msg("Движок принимает не больше 400 высадок.", "error");
  const name = $("rname").value.trim().replace(/[^\w-]+/g, "_") || "my_attack";
  const rows = orders.map(o => "    " + JSON.stringify(o)).join(",\n");
  const text = `{\n  "name": "${name}",\n  "district": "${DISTRICT_IDS[district]}",\n  "orders": [\n${rows}\n  ]\n}\n`;
  const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(new Blob([text], {type: "application/json"})), download: name + ".json"});
  a.click(); URL.revokeObjectURL(a.href);
  msg(`Положите файл в scenarios/${district}/`, "ok");
};
$("open").onclick = () => $("rfile").click();
$("rfile").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const r = JSON.parse(await f.text());
    if (r.district !== DISTRICT_IDS[district]) throw Error("рецепт для другого района: " + r.district);
    orders = r.orders.map(({card, x, y, at}) => ({card, x, y, at})); $("rname").value = r.name; refresh();
  } catch (err) { msg("Импорт: " + err.message, "error"); }
  e.target.value = "";
};
window.addEventListener("keydown", e => {
  if (!on || ["INPUT", "SELECT"].includes(document.activeElement.tagName)) return;
  e.stopPropagation();
  const step = {ArrowLeft: -1, ArrowRight: 1}[e.key];
  if (step) { e.preventDefault(); setTime(now + step * (e.shiftKey ? 20 : 4)); }
}, true);
$("alist").hidden = true;
})();
