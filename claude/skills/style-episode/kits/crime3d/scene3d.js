// crime3d / scene3d.js: a night diorama of a small garden (house, fence and gate, path, shed, hedge, pond, an empty
// pedestal). Numbered evidence markers stand at the spots a "map" beat lists and a red route draws from one to the next.
// Drawn only from timeline time (hf-seek). Camera: one move per beat type, aimed at the beat's "focus" spot, blended
// from the previous beat's last pose. For a real case, rebuild the set in buildSet() from the owner's own reference material.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const DATA = JSON.parse(document.getElementById("scene3d-data").textContent);
const P = DATA.palette, BEATS = DATA.beats, W = 1920, H = 1080, TRANSITION = 1.0;
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const mix = (a, b, u) => a + (b - a) * u;
const clamp01 = (x) => Math.min(1, Math.max(0, x));

const SPOTS = { gate: [-5.2, 0, 4.4], path: [-2.6, 0, 2.2], pedestal: [0.8, 0, 0.6], shed: [4.8, 0, -2.4], hedge: [5.6, 0, 2.6], pond: [-3.6, 0, -1.6] };
const spot = (name) => SPOTS[name] || SPOTS.pedestal;
const MAP_BEAT = BEATS.find((b) => b.type === "map");
const CENTRE = MAP_BEAT && (MAP_BEAT.points || []).length
  ? [0, 1, 2].map((i) => MAP_BEAT.points.reduce((sum, p) => sum + spot(p.at)[i], 0) / MAP_BEAT.points.length) : null;

// camera moves per beat type: az/el degrees round the focus spot, dist, lift (target height), shift = px the picture
// slides right (positive) or left (negative) to leave room for the text
const MOVES = {
  title:  [{ az: -38, el: 11, dist: 17, lift: 1.0, shift: 460 }, { az: -24, el: 13, dist: 15, lift: 1.0, shift: 460 }],
  beat:   [{ az: 18, el: 16, dist: 8.5, lift: 0.6, shift: 260 }, { az: 32, el: 14, dist: 7.2, lift: 0.6, shift: 260 }],
  map:    [{ az: -8, el: 58, dist: 23, lift: 0, shift: 360 }, { az: 4, el: 64, dist: 22, lift: 0, shift: 360 }],
  source: [{ az: 34, el: 30, dist: 17, lift: 0.4, shift: -420 }, { az: 44, el: 32, dist: 16, lift: 0.4, shift: -420 }],
  end:    [{ az: 14, el: 16, dist: 19, lift: 1.0, shift: 330 }, { az: 4, el: 14, dist: 17.5, lift: 1.0, shift: 330 }],
};
const KEYS = ["az", "el", "dist", "lift", "shift", "tx", "tz"];
const lerpPose = (a, b, u) => Object.fromEntries(KEYS.map((k) => [k, mix(a[k], b[k], u)]));
function poseOf(k, u) {
  const b = BEATS[k], m = MOVES[b.type] || MOVES.beat;
  // beats aim at their focus spot, the map at the middle of its route, the rest at the whole set
  const f = b.type === "beat" ? spot(b.focus) : b.type === "map" && CENTRE ? CENTRE : [0, 0, 0.2];
  const p = lerpPose({ ...m[0], tx: f[0], tz: f[2] }, { ...m[1], tx: f[0], tz: f[2] }, smooth(u));
  return p;
}
function poseAt(t) {
  let k = BEATS.findIndex((b) => t < b.start + b.dur);
  if (k < 0) k = BEATS.length - 1;
  const b = BEATS[k];
  let pose = poseOf(k, (t - b.start) / b.dur);
  if (k > 0 && t - b.start < TRANSITION) pose = lerpPose(poseOf(k - 1, 1), pose, smooth((t - b.start) / TRANSITION));
  return pose;
}

const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.1;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

const scene = new THREE.Scene();
scene.background = new THREE.Color(P.bg);
scene.fog = new THREE.FogExp2(P.bg, 0.035);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.12;
const camera = new THREE.PerspectiveCamera(32, W / H, 0.1, 120);

const std = (color, rough = 0.85, metal = 0) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal });
const put = (mesh, x, y, z, shadow = true) => { mesh.position.set(x, y, z); mesh.castShadow = shadow; mesh.receiveShadow = true; scene.add(mesh); return mesh; };

function buildSet() {
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(90, 90), std(P.ground, 0.95));
  ground.rotation.x = -Math.PI / 2;
  put(ground, 0, 0, 0, false);
  const lawn = new THREE.Mesh(new THREE.PlaneGeometry(15, 11), std(P.lawn, 0.95));
  lawn.rotation.x = -Math.PI / 2;
  put(lawn, 0, 0.01, -0.2, false);
  // house with lit windows
  put(new THREE.Mesh(new RoundedBoxGeometry(6, 3.4, 3.6, 4, 0.08), std("#3a3f4a", 0.8)), -0.5, 1.7, -6.4);
  const roof = new THREE.Mesh(new THREE.ConeGeometry(4.6, 1.8, 4, 1), std("#23262d", 0.7));
  roof.rotation.y = Math.PI / 4;
  roof.scale.set(1, 1, 0.62);
  put(roof, -0.5, 4.3, -6.4);
  const lit = new THREE.MeshStandardMaterial({ color: "#ffd9a0", emissive: "#ffb85c", emissiveIntensity: 1.6 });
  for (const x of [-2.2, 1.2]) put(new THREE.Mesh(new THREE.PlaneGeometry(1.1, 1.0), lit), x, 1.9, -4.58, false);
  const windowGlow = new THREE.PointLight("#ffb85c", 8, 9, 2);
  windowGlow.position.set(-0.5, 2, -3.8);
  scene.add(windowGlow);
  // shed
  put(new THREE.Mesh(new RoundedBoxGeometry(2.2, 2.0, 1.8, 3, 0.06), std("#4a3b2c", 0.9)), 4.8, 1.0, -3.6);
  put(new THREE.Mesh(new THREE.PlaneGeometry(0.8, 1.5), std("#2a2119", 0.9)), 4.6, 0.75, -2.69, false);
  // fence along the front with a gap for the gate, and the gate itself left ajar
  const wood = std("#5a4a3a", 0.9);
  for (let x = -7.5; x <= 7.5; x += 0.75) {
    if (x > -6.0 && x < -4.4) continue;
    put(new THREE.Mesh(new THREE.BoxGeometry(0.12, 1.1, 0.12), wood), x, 0.55, 4.6);
  }
  put(new THREE.Mesh(new THREE.BoxGeometry(15.2, 0.1, 0.08), wood), 0, 0.85, 4.6, false);
  const gate = new THREE.Mesh(new THREE.BoxGeometry(1.4, 0.9, 0.08), wood);
  gate.geometry.translate(0.7, 0, 0);
  gate.rotation.y = -0.7;
  put(gate, -5.95, 0.55, 4.6);
  // stepping-stone path from the gate to the pedestal
  const stone = std("#6b6f76", 0.8);
  for (let k = 0; k < 7; k++) {
    const u = k / 6, x = mix(-5.2, 0.2, u), z = mix(4.0, 1.1, u) + Math.sin(u * Math.PI) * 0.4;
    put(new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.36, 0.06, 20), stone), x, 0.04, z, false);
  }
  // hedge and shrubs
  const leaf = std("#1d3324", 0.95);
  for (let k = 0; k < 4; k++) put(new THREE.Mesh(new RoundedBoxGeometry(1.5, 1.2, 1.1, 3, 0.3), leaf), 6.3, 0.6, 3.8 - k * 1.45);
  for (const [x, z] of [[-6.6, -3.2], [2.6, -4.2], [-1.8, -3.9]]) put(new THREE.Mesh(new THREE.SphereGeometry(0.7, 20, 14), leaf), x, 0.55, z);
  // pond
  const pond = new THREE.Mesh(new THREE.CircleGeometry(1.5, 48), new THREE.MeshStandardMaterial({ color: "#0d1a26", roughness: 0.08, metalness: 0.6 }));
  pond.rotation.x = -Math.PI / 2;
  put(pond, -3.6, 0.03, -1.6, false);
  // the empty pedestal and the outline of what is missing
  put(new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.5, 0.36, 28), std("#8b8f96", 0.7)), 0.8, 0.18, 0.6);
  const dash = new THREE.MeshBasicMaterial({ color: P.accent2 });
  for (let k = 0; k < 18; k++) {
    const a = k / 18 * Math.PI * 2, d = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.02, 0.05), dash);
    d.position.set(0.8 + Math.cos(a) * 0.75, 0.05, 0.6 + Math.sin(a) * 0.75);
    d.rotation.y = -a + Math.PI / 2;
    scene.add(d);
  }
}
buildSet();

const moon = new THREE.DirectionalLight(P.moon, 1.2);
moon.position.set(-8, 12, 6);
moon.castShadow = true;
moon.shadow.mapSize.set(2048, 2048);
Object.assign(moon.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 40 });
moon.shadow.bias = -0.0005;
scene.add(moon);
scene.add(new THREE.HemisphereLight("#33415c", "#050607", 0.5));
const torch = new THREE.SpotLight("#fff3d6", 60, 18, 0.28, 0.6, 2);
torch.castShadow = true;
torch.shadow.mapSize.set(1024, 1024);
scene.add(torch, torch.target);

// evidence markers, labels and route from the first map beat
const MAP = MAP_BEAT;
const POINTS = MAP ? (MAP.points || []).map((p) => ({ ...p, xyz: spot(p.at) })) : [];
await document.fonts.load('800 80px "ec-mono"');
function tag(n, time) {                          // one sprite per marker: yellow number disc with the time on a pill under it
  const w = 260, h = time ? 236 : 128, c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d");
  g.textBaseline = "middle"; g.textAlign = "center";
  g.fillStyle = P.accent; g.beginPath(); g.arc(w / 2, 64, 62, 0, Math.PI * 2); g.fill();
  g.fillStyle = "#111"; g.font = '800 72px "ec-mono"'; g.fillText(String(n), w / 2, 68);
  if (time) {
    g.fillStyle = "rgba(8, 10, 14, 0.9)"; g.beginPath(); g.roundRect(0, 140, w, 92, 46); g.fill();
    g.fillStyle = "#f4f6f8"; g.font = '700 54px "ec-mono"'; g.fillText(time, w / 2, 189);
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, toneMapped: false, fog: false, depthTest: false }));
  const size = 0.75;
  sp.scale.set(size * w / 128, size * h / 128, 1);
  sp.center.set(0.5, 1 - 64 / h);                 // anchor on the disc centre so it sits right above the marker
  sp.renderOrder = 10;                             // drawn over the set; shown only while the map is up
  return sp;
}
const markers = POINTS.map((p, k) => {
  const tent = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.42, 3), new THREE.MeshStandardMaterial({ color: P.accent, roughness: 0.5 }));
  tent.rotation.z = Math.PI / 2;
  tent.rotation.y = 0.4 + k;
  put(tent, p.xyz[0] + 0.35, 0.2, p.xyz[2] + 0.35);
  const num = tag(k + 1, p.time);
  num.position.set(p.xyz[0] + 0.35, 1.1, p.xyz[2] + 0.35);
  scene.add(num);
  return { tent, num };
});
let route = null, segs = 0;
if (POINTS.length > 1) {
  const curve = new THREE.CatmullRomCurve3(POINTS.map((p) => new THREE.Vector3(p.xyz[0], 0.08, p.xyz[2])), false, "centripetal");
  segs = 240;
  route = new THREE.Mesh(new THREE.TubeGeometry(curve, segs, 0.06, 8, false),
    new THREE.MeshStandardMaterial({ color: P.accent2, emissive: P.accent2, emissiveIntensity: 1.4 }));
  scene.add(route);
}

function routeProgress(t) {                     // 0 before the map beat, then draws across it (same pacing as map.html)
  if (!MAP) return 0;
  return clamp01((t - MAP.start - 0.6) / Math.max(1, MAP.dur - 1.4));
}

function render(t) {
  const p = poseAt(t), az = p.az * Math.PI / 180, el = p.el * Math.PI / 180;
  camera.position.set(p.tx + p.dist * Math.cos(el) * Math.sin(az), p.lift + p.dist * Math.sin(el), p.tz + p.dist * Math.cos(el) * Math.cos(az));
  camera.lookAt(p.tx, p.lift, p.tz);
  camera.setViewOffset(W, H, -p.shift, 0, W, H);
  // the torch sweeps slowly across the lawn
  torch.position.set(-6 + 2 * Math.sin(t * 0.3), 4.5, 7);
  torch.target.position.set(-1.5 + 3.5 * Math.sin(t * 0.45), 0, 0.5 + 1.5 * Math.cos(t * 0.37));
  const u = routeProgress(t), n = POINTS.length;
  if (route) route.geometry.setDrawRange(0, Math.floor(u * segs) * 8 * 6);
  markers.forEach((m, k) => {
    const on = MAP && t >= MAP.start ? clamp01((u - (n === 1 ? 0 : k / (n - 1))) * 8 + 1) : 0;
    const labels = on * (MAP ? 1 - clamp01((t - MAP.start - MAP.dur) / 0.6) : 0);   // numbers and times only while the map is up
    m.tent.visible = on > 0;
    m.num.material.opacity = labels;
    m.num.visible = labels > 0;
  });
  renderer.render(scene, camera);
}

window.addEventListener("hf-seek", (e) => render(e.detail.time));
render(0);
window.__scene3dReady.resolve();
