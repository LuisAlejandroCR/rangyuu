// geo.js: optional street context in Now, drawn from OpenStreetMap raster tiles. A secondary
// card beside the site plan holds a minimap; "Expand map" opens a larger dialog. The browser is
// asked for a location only when the person presses "Show my location" in that card;
// the point is rounded to about 100 m and kept in memory for drawing, nowhere else (no storage,
// no backend, no console, no URL of ours). It never touches the indoor plan, the route or the
// decision: those come only from the server. Se distingue de app.js (dato y decisión del sitio)
// y de i18n.js (cómo se dice).
import { t } from "./i18n.js";

const $ = (id) => document.getElementById(id);
const ZOOM = 15;                    // ~1 km per tile: neighbourhood context, not an address
const TILE = 256;
const ROUND = 1000;                 // 3 decimals ≈ 110 m
// Chosen 2026-10-22: a public square, used only when the person picks it, and labeled as such.
const DEMO = { lat: 4.598, lon: -74.076 };

// The one point being shown and where it came from. Memory only: gone on reload.
let point = null, statusKey = null, sourceKey = null, miniKey = "geo.miniEmpty";

const round = (v) => Math.round(v * ROUND) / ROUND;

function tileXY(lat, lon) {
  const n = 2 ** ZOOM, rad = (lat * Math.PI) / 180;
  return [((lon + 180) / 360) * n * TILE,
          ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n * TILE];
}

function setStatus(key) {
  statusKey = key;
  $("geo-status").textContent = key ? t(key) : "";
  $("geo-status").hidden = !key;
}

function setSource(key, mini) {
  sourceKey = key;
  miniKey = mini;
  $("geo-source").textContent = key ? t(key) : "";
  $("geo-mini-label").textContent = t(mini);
}

/** Draws only the tiles the box shows: no prefetch, no other zoom levels. */
function draw(box, { lat, lon }) {
  const url = $("geo-card").dataset.tiles;
  const width = box.clientWidth, height = box.clientHeight;
  if (!width || !height) return;
  const [cx, cy] = tileXY(lat, lon);
  const left = cx - width / 2, top = cy - height / 2;
  const parts = [];
  for (let x = Math.floor(left / TILE); x <= Math.floor((left + width) / TILE); x++) {
    for (let y = Math.floor(top / TILE); y <= Math.floor((top + height) / TILE); y++) {
      const src = url.replace("{z}", ZOOM).replace("{x}", x).replace("{y}", y);
      parts.push(`<img class="geo-tile" alt="" src="${src}" ` +
                 `style="left:${x * TILE - left}px;top:${y * TILE - top}px">`);
    }
  }
  // The circle is the rounding, drawn on purpose: the dot is not a doorstep.
  parts.push(`<span class="geo-spot" style="left:${width / 2}px;top:${height / 2}px"></span>`);
  box.innerHTML = parts.join("");
}

function paint() {
  $("geo-dialog-empty").hidden = Boolean(point);
  if (!point) return;
  $("geo-empty").hidden = true;
  const mini = $("geo-mini-map");
  draw(mini, point);
  if ($("geo-dialog").open) {
    $("geo-map").hidden = false;
    $("geo-attribution").hidden = false;
    draw($("geo-map"), point);
  }
}

function show(next, source, mini) {
  point = next;
  setStatus(null);
  setSource(source, mini);
  paint();
}

function showDevice() {
  if (!("geolocation" in navigator)) { setStatus("geo.unavailable"); return; }
  setStatus("geo.asking");
  navigator.geolocation.getCurrentPosition(
    (position) => show({ lat: round(position.coords.latitude), lon: round(position.coords.longitude) },
                       "geo.sourceDevice", "geo.miniDevice"),
    (error) => setStatus(error && error.code === 1 ? "geo.denied" : "geo.failed"),
    { enableHighAccuracy: false, maximumAge: 60000, timeout: 10000 });
}

function open() {
  $("geo-dialog").showModal();
  paint();
}

function close() {
  $("geo-dialog").close();
}

export function repaintGeo() {
  if (statusKey) setStatus(statusKey);
  if (sourceKey) $("geo-source").textContent = t(sourceKey);
  $("geo-mini-label").textContent = t(miniKey);
}

$("geo-device").addEventListener("click", showDevice);
$("geo-demo").addEventListener("click", () => show(DEMO, "geo.sourceDemo", "geo.miniDemo"));
$("geo-expand").addEventListener("click", open);
$("geo-close").addEventListener("click", close);
// Back to the plan where the person left it: focus returns to the button that opened the map.
$("geo-dialog").addEventListener("close", () => $("geo-expand").focus());
window.addEventListener("resize", paint);
