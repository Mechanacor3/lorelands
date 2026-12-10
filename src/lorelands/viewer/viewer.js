"use strict";

// World coordinates run 0..1 east and 0..1 south. At zoom 0 the world is one 512-pixel tile.
const $ = (id) => document.getElementById(id);
const TILE = 512;
const sharp = window.devicePixelRatio > 1 ? 1 : 0; // on dense screens, use tiles one level deeper
const at = (doc) => L.latLng(doc.y, doc.x);

const map = L.map("map", {
  crs: L.extend({}, L.CRS.Simple, { transformation: new L.Transformation(TILE, 0, TILE, 0) }),
  zoomControl: false, attributionControl: false, zoomSnap: 0.25, wheelPxPerZoomLevel: 90,
  minZoom: -1, maxBoundsViscosity: 0.8,
});
L.control.zoom({ position: "bottomright" }).addTo(map);
map.setMaxBounds([[-0.35, -0.35], [1.35, 1.35]]);

let world = null; // everything about the world on screen
let layers = {};

const pictures = new Map();
function picture(url) {
  if (!pictures.has(url)) {
    if (pictures.size > 400) pictures.delete(pictures.keys().next().value);
    pictures.set(url, new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => { pictures.delete(url); reject(new Error(url)); };
      image.src = url;
    }));
  }
  return pictures.get(url);
}

// Draw a tile from its own painting or, until that exists, from the closest painted ancestor.
async function draw(canvas) {
  const { z, x, y } = canvas.place;
  const shown = world;
  for (let up = 0; up <= z; up++) {
    const key = `${z - up}/${x >> up}/${y >> up}`;
    const version = shown.index[key];
    if (!version || canvas.version === key + version) { if (version) return; continue; }
    try {
      const image = await picture(`worlds/${shown.name}/tiles/${key}.webp?v=${version}`);
      const size = TILE / 2 ** up;
      const context = canvas.getContext("2d");
      context.imageSmoothingQuality = "high";
      context.drawImage(image, (x % 2 ** up) * size, (y % 2 ** up) * size, size, size, 0, 0, TILE, TILE);
      fade(context, z, x, y, shown.sea);
      canvas.version = key + version;
      return;
    } catch { /* try the next one up */ }
  }
}

const Paintings = L.GridLayer.extend({
  createTile(coords, done) {
    const canvas = L.DomUtil.create("canvas", "leaflet-tile");
    canvas.width = canvas.height = TILE;
    canvas.place = { z: coords.z + sharp, x: coords.x, y: coords.y };
    draw(canvas).then(() => done(null, canvas));
    return canvas;
  },
});

const json = async (path) => {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
};

async function open(name, view) {
  const base = `worlds/${name}`;
  const [legend, places, documents, settlements, index] = await Promise.all([
    json(`${base}/legend.json`), json(`${base}/places.json`), json(`${base}/documents.json`),
    json(`${base}/settlements.json`), json(`${base}/tiles/index.json`),
  ]);
  documents.forEach((doc) => { doc.home = places[doc.place]; });
  const first = documents.slice(); // those the map was made from
  const districts = [];
  for (const { places: parts, documents: newcomers } of Object.values(settlements)) {
    districts.push(...parts);
    for (const doc of newcomers) { doc.home = parts[doc.place].name; documents.push(doc); }
  }
  Object.values(layers).forEach((layer) => layer.remove());
  world = { name, legend, documents, index };
  await backdrop(world).catch(() => {});
  $("world").value = name;
  document.title = `${pretty(name)} · Lorelands`;
  hidePanel();

  layers = {
    paintings: new Paintings({
      tileSize: TILE >> sharp, bounds: [[0, 0], [1, 1]], noWrap: true, minZoom: -1, maxZoom: 12,
      minNativeZoom: 0, keepBuffer: 3,
    }),
    survey: L.imageOverlay(`${base}/maps/terrain.png`, [[0, 0], [1, 1]]),
    regions: L.layerGroup(legend.map((entry) => nameAt(middle(first.filter((d) => d.region === entry.region)), entry.name, "region", entry.documents))),
    places: L.layerGroup(places.map((place, i) => nameAt(middle(first.filter((d) => d.place === i)), place, "place", first.filter((d) => d.place === i).length))),
    districts: L.layerGroup(districts.map((part) => nameAt(L.latLng(part.y, part.x), part.name, "place"))),
    documents: L.layerGroup(),
  };
  $("regions").replaceChildren(...legend.map(legendRow));
  limits();
  if (view) map.setView([view.y, view.x], view.z, { animate: false });
  else map.fitBounds([[0.06, 0.06], [0.94, 0.94]], { animate: false });
  show();
}

const pretty = (name) => name.replace(/-/g, " ").replace(/^\w/, (c) => c.toUpperCase());
const text = (value) => { const span = document.createElement("span"); span.textContent = value; return span; };
const median = (values) => values.sort((a, b) => a - b)[values.length >> 1];
const middle = (docs) => L.latLng(median(docs.map((d) => d.y)), median(docs.map((d) => d.x)));
const nameAt = (point, name, kind, weight = 0) => L.marker(point, {
  interactive: false, keyboard: false,
  icon: L.divIcon({ className: `name ${kind}`, html: weighed(text(name), weight), iconSize: [0, 0] }),
});

const weighed = (span, weight) => { span.dataset.weight = weight; return span; };

// Names that would overlap give way to those with more documents.
function declutter() {
  const kept = [];
  const names = [...document.querySelectorAll(".leaflet-marker-pane .name span")].sort((a, b) => b.dataset.weight - a.dataset.weight);
  for (const name of names) {
    const box = name.getBoundingClientRect();
    const clash = kept.some((k) => box.left < k.right + 6 && box.right > k.left - 6 && box.top < k.bottom && box.bottom > k.top);
    name.style.visibility = clash ? "hidden" : "";
    if (!clash) kept.push(box);
  }
}

function marker(doc, titled) {
  return L.circleMarker(at(doc), { radius: 5, color: "#2c2318", weight: 1.5, fillColor: "#fffbef", fillOpacity: 1, bubblingMouseEvents: false })
    .bindTooltip(text(doc.title), titled
      ? { className: "title", permanent: true, direction: "right", offset: [8, 0] }
      : { className: "title", direction: "top", offset: [0, -6] })
    .on("click", () => showDocument(doc));
}

function legendRow(entry) {
  const row = document.createElement("li");
  const swatch = document.createElement("i");
  swatch.style.background = `rgb(${entry.colour.join(",")})`;
  const words = text(entry.name);
  words.append(Object.assign(document.createElement("small"), { textContent: `${entry.documents} documents: ${entry.keywords.join(", ")}` }));
  row.append(swatch, words);
  return row;
}

// Allow zooming two levels past the deepest painting.
function limits() {
  const depths = Object.keys(world.index).map((key) => Number(key.split("/")[0]));
  map.setMaxZoom(Math.max(3, Math.max(0, ...depths) + 2 - sharp));
  const count = depths.length;
  $("status").textContent = count
    ? `${world.documents.length.toLocaleString()} documents, ${count.toLocaleString()} tiles painted`
    : `${world.documents.length.toLocaleString()} documents, not painted yet`;
  $("survey").checked ||= !count;
}

function show() {
  if (!world) return;
  const zoom = map.getZoom();
  const names = $("names").checked;
  const toggle = (layer, on) => (on ? layer.addTo(map) : layer.remove());
  toggle(layers.paintings, !$("survey").checked);
  toggle(layers.survey, $("survey").checked);
  toggle(layers.regions, names && zoom < 2);
  toggle(layers.places, names && zoom >= 1.75 && zoom < 4);
  toggle(layers.districts, names && zoom >= 3.5 && zoom < 6.5);
  toggle(layers.documents, zoom >= 2);
  if (zoom >= 2) scatter(zoom, names);
  declutter();
}

// Dots keep this many pixels apart, so a crowd never hides the painting. Click anywhere for the closest documents.
const GAP = 44;

// Show as many documents in view as there is room for, and titles where those fit too.
// Earlier documents come first, so the same ones stay put while zooming in.
function scatter(zoom, names) {
  const view = map.getBounds().pad(0.1);
  const dots = new Set();
  const lines = new Map();
  const wanted = new Map();
  for (const doc of world.documents) {
    if (!view.contains(at(doc))) continue;
    const { x, y } = map.project(at(doc), zoom);
    const cell = (dx, dy) => `${Math.floor(x / GAP) + dx},${Math.floor(y / GAP) + dy}`;
    if (dots.has(cell(0, 0))) continue;
    dots.add(cell(0, 0));
    let titled = false;
    if (names && zoom >= 3.75) {
      const width = 24 + doc.title.length * 7.5;
      const row = Math.floor(y / 36);
      titled = [row - 1, row, row + 1].every((r) => (lines.get(r) ?? []).every(([from, to]) => x + width < from || x > to));
      if (titled) lines.set(row, [...(lines.get(row) ?? []), [x, x + width]]);
    }
    wanted.set(`${doc.id}/${titled}`, [doc, titled]);
  }
  layers.documents.eachLayer((layer) => (wanted.has(layer.key) ? wanted.delete(layer.key) : layers.documents.removeLayer(layer)));
  for (const [key, [doc, titled]] of wanted) layers.documents.addLayer(Object.assign(marker(doc, titled), { key }));
}

// Continue the sea past the edge of the world: find its colour a little way in from the pale rim,
// then fade the painting's outer edge into it, so the painting has no visible border.
const FADE = 0.09; // of the world's width

async function backdrop(shown) {
  const version = shown.index["0/0/0"];
  if (!version) return;
  const image = await picture(`worlds/${shown.name}/tiles/0/0/0.webp?v=${version}`);
  const canvas = Object.assign(document.createElement("canvas"), { width: TILE, height: TILE });
  const context = canvas.getContext("2d", { willReadFrequently: true });
  context.drawImage(image, 0, 0, TILE, TILE);
  const bands = [[16, 16, TILE - 32, 24], [16, TILE - 40, TILE - 32, 24], [16, 40, 24, TILE - 80], [TILE - 40, 40, 24, TILE - 80]];
  const channels = [[], [], []];
  for (const band of bands) {
    const data = context.getImageData(...band).data;
    for (let i = 0; i < data.length; i += 4) for (let c = 0; c < 3; c++) channels[c].push(data[i + c]);
  }
  shown.sea = channels.map((values) => median(values)).join(",");
  if (shown === world) {
    $("map").style.background = `rgb(${shown.sea})`;
    document.querySelectorAll("canvas.leaflet-tile").forEach((tile) => { tile.version = null; draw(tile); });
  }
}

function fade(context, z, x, y, sea) {
  if (!sea) return;
  const scale = TILE * 2 ** z; // pixels per world width at this level
  const width = FADE * scale;
  const edges = [[-x * TILE, 1, true], [(2 ** z - x) * TILE, -1, true], [-y * TILE, 1, false], [(2 ** z - y) * TILE, -1, false]];
  for (const [edge, inward, across] of edges) {
    const far = edge + inward * width;
    if (Math.max(edge, far) < 0 || Math.min(edge, far) > TILE) continue;
    const gradient = across ? context.createLinearGradient(edge, 0, far, 0) : context.createLinearGradient(0, edge, 0, far);
    for (const [at, alpha] of [[0, 1], [0.3, 0.75], [0.6, 0.3], [1, 0]]) gradient.addColorStop(at, `rgba(${sea},${alpha})`);
    context.fillStyle = gradient;
    context.fillRect(0, 0, TILE, TILE);
  }
}

function showDocument(doc) {
  const detail = $("detail");
  const heading = Object.assign(document.createElement("h2"), { textContent: doc.title });
  const where = Object.assign(document.createElement("p"), { className: "where", textContent: `${doc.home}, ${world.legend[doc.region].name}` });
  const body = Object.assign(document.createElement("p"), { textContent: doc.text });
  detail.replaceChildren(heading, where, body);
  if (/^https?:\/\//.test(doc.url ?? "")) {
    const source = document.createElement("p");
    source.append(Object.assign(document.createElement("a"), { href: doc.url, target: "_blank", rel: "noopener", textContent: "Read the source" }));
    if (doc.license) source.append(` (${doc.license})`);
    detail.append(source);
  }
  detail.append(...nearby(doc.x, doc.y, "Close by", doc));
  $("panel").hidden = false;
  $("panel").scrollTop = 0;
}

function nearby(x, y, title, except) {
  const list = document.createElement("ul");
  const near = world.documents.filter((doc) => doc !== except)
    .map((doc) => ({ doc, far: Math.hypot(doc.x - x, doc.y - y) })).sort((a, b) => a.far - b.far).slice(0, 5);
  for (const { doc } of near) {
    const row = document.createElement("li");
    const button = Object.assign(document.createElement("button"), { textContent: doc.title });
    button.onclick = () => visit(doc);
    row.append(button);
    list.append(row);
  }
  return [Object.assign(document.createElement("h3"), { textContent: title }), list];
}

function visit(doc) {
  // Close enough for this document to have a dot of its own.
  const closest = Math.min(...world.documents.map((d) => (d === doc ? 1 : Math.hypot(d.x - doc.x, d.y - doc.y))));
  const zoom = Math.min(map.getMaxZoom(), Math.max(3, Math.ceil(Math.log2(40 / TILE / Math.max(closest, 1e-5)))));
  map.flyTo(at(doc), Math.max(map.getZoom(), zoom), { duration: 1.2 });
  showDocument(doc);
}

function hidePanel() { $("panel").hidden = true; }

map.on("click", ({ latlng }) => {
  const closest = Math.min(...world.documents.map((doc) => Math.hypot(doc.x - latlng.lng, doc.y - latlng.lat)));
  if (closest > 0.08) return hidePanel(); // open sea
  $("detail").replaceChildren(...nearby(latlng.lng, latlng.lat, "Closest documents"));
  $("panel").hidden = false;
});
map.on("moveend", () => {
  if (!world) return;
  show();
  const { lat, lng } = map.getCenter();
  history.replaceState(null, "", `#${world.name}/${map.getZoom().toFixed(2)}/${lng.toFixed(5)}/${lat.toFixed(5)}`);
});

$("close").onclick = hidePanel;
$("names").onchange = show;
$("survey").onchange = show;
$("world").onchange = (event) => { $("survey").checked = false; open(event.target.value); };
$("search").oninput = (event) => {
  const wanted = event.target.value.trim().toLowerCase();
  const found = wanted.length < 2 ? [] : world.documents.filter((doc) => doc.title.toLowerCase().includes(wanted)).slice(0, 12);
  $("titles").replaceChildren(...found.map((doc) => Object.assign(document.createElement("option"), { value: doc.title })));
};
$("search").onchange = (event) => {
  const wanted = event.target.value.trim().toLowerCase();
  if (!wanted) return;
  const doc = world.documents.find((d) => d.title.toLowerCase() === wanted) ?? world.documents.find((d) => d.title.toLowerCase().includes(wanted));
  if (doc) { visit(doc); event.target.value = ""; } else $("status").textContent = `No title contains “${event.target.value}”.`;
};

// Pick up tiles painted while the map is open.
setInterval(async () => {
  if (!world || document.hidden) return;
  const shown = world;
  const index = await json(`worlds/${shown.name}/tiles/index.json`).catch(() => null);
  if (!index || shown !== world || Object.keys(index).length === Object.keys(shown.index).length) return;
  const first = !Object.keys(shown.index).length;
  shown.index = index;
  if (first) { $("survey").checked = false; backdrop(shown).catch(() => {}); }
  limits();
  show();
  document.querySelectorAll("canvas.leaflet-tile").forEach(draw);
}, 15000);

(async () => {
  const worlds = await json("worlds.json");
  if (!worlds.length) { $("status").textContent = "No worlds here yet."; return; }
  $("world").replaceChildren(...worlds.map(({ name }) => Object.assign(document.createElement("option"), { value: name, textContent: pretty(name) })));
  const [name, z, x, y] = decodeURIComponent(location.hash.slice(1)).split("/");
  const known = worlds.some((w) => w.name === name);
  const view = known && [z, x, y].every((v) => v && Number.isFinite(Number(v))) ? { z: +z, x: +x, y: +y } : null;
  await open(known ? name : worlds[0].name, view);
})().catch((error) => { $("status").textContent = `Could not load the map: ${error.message}`; });
