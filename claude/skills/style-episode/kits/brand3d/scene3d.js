// brand3d / scene3d.js: one hero product (an invented mug with a glowing band) on a rounded pedestal in a soft studio.
// Drawn only from timeline time (hf-seek), so frames can render in any order. The camera has one move per beat type and
// blends from the previous beat's last pose over TRANSITION seconds. Product shape: replace makeProduct() for a real one.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

const DATA = JSON.parse(document.getElementById("scene3d-data").textContent);
const P = DATA.palette, BEATS = DATA.beats, W = 1920, H = 1080, TRANSITION = 0.9;
const hash = (k) => { const v = Math.sin(k * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const mix = (a, b, u) => a + (b - a) * u;

// camera poses per beat type: az/el in degrees round the target, dist, target height ty, shift = px the picture slides
// right (positive) or left (negative) to leave room for the text panels
const MOVES = {
  title:    [{ az: -42, el: 13, dist: 8.6, ty: 1.35, shift: 420 }, { az: -22, el: 11, dist: 7.8, ty: 1.35, shift: 420 }],
  beat:     [{ az: 28, el: 9, dist: 7.6, ty: 1.4, shift: 430 }, { az: 42, el: 11, dist: 6.9, ty: 1.4, shift: 430 }],
  features: [{ az: -12, el: 16, dist: 11.2, ty: 1.25, shift: 0 }, { az: 14, el: 16, dist: 10.8, ty: 1.25, shift: 0 }],
  source:   [{ az: 62, el: 16, dist: 8.8, ty: 1.3, shift: -430 }, { az: 74, el: 18, dist: 8.6, ty: 1.3, shift: -430 }],
  end:      [{ az: -18, el: 10, dist: 7.4, ty: 1.35, shift: 430 }, { az: 2, el: 9, dist: 7.0, ty: 1.35, shift: 430 }],
};
const KEYS = ["az", "el", "dist", "ty", "shift"];
const lerpPose = (a, b, u) => Object.fromEntries(KEYS.map((k) => [k, mix(a[k], b[k], u)]));
const poseOf = (k, u) => { const m = MOVES[BEATS[k].type] || MOVES.beat; return lerpPose(m[0], m[1], smooth(u)); };

const renderer = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

const scene = new THREE.Scene();
scene.background = new THREE.Color(P.bg);
scene.fog = new THREE.Fog(P.bg, 16, 34);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.5;
const camera = new THREE.PerspectiveCamera(30, W / H, 0.1, 100);

const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ color: P.floor, roughness: 0.92 }));
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);

const pedestal = new THREE.Mesh(new RoundedBoxGeometry(3.4, 0.6, 3.4, 6, 0.16),
  new THREE.MeshStandardMaterial({ color: P.pedestal, roughness: 0.5, metalness: 0.15 }));
pedestal.position.y = 0.3;
pedestal.castShadow = pedestal.receiveShadow = true;
scene.add(pedestal);

function makeProduct() {
  const g = new THREE.Group(), R = 0.8, Hm = 1.8;
  const profile = [[0, 0], [R - 0.07, 0], [R, 0.07], [R + 0.02, Hm * 0.5], [R + 0.045, Hm - 0.04], [R + 0.02, Hm],
                   [R - 0.06, Hm], [R - 0.075, 0.2], [0, 0.17]].map(([x, y]) => new THREE.Vector2(x, y));
  const ceramic = new THREE.MeshPhysicalMaterial({ color: P.mug, roughness: 0.3, clearcoat: 0.7, clearcoatRoughness: 0.2, side: THREE.DoubleSide });
  const body = new THREE.Mesh(new THREE.LatheGeometry(profile, 128), ceramic);
  const handle = new THREE.Mesh(new THREE.TorusGeometry(0.44, 0.09, 24, 64, Math.PI), ceramic);
  handle.rotation.z = -Math.PI / 2;
  handle.position.set(R + 0.02, Hm * 0.52, 0);
  const glowMat = new THREE.MeshStandardMaterial({ color: P.accent, emissive: P.accent, emissiveIntensity: 2 });
  const band = new THREE.Mesh(new THREE.TorusGeometry(R + 0.04, 0.035, 16, 128), glowMat);
  band.rotation.x = Math.PI / 2;
  band.position.y = 0.42;
  for (const m of [body, handle]) { m.castShadow = true; m.receiveShadow = true; }
  g.add(body, handle, band);
  return { group: g, glowMat };
}
const product = makeProduct();
product.group.position.y = 0.6;
scene.add(product.group);
const glow = new THREE.PointLight(P.accent, 6, 6, 2);
glow.position.set(0, 1.0, 0);
scene.add(glow);

const key = new THREE.DirectionalLight(0xffe7c9, 2.4);
key.position.set(4.5, 7.5, 5);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
Object.assign(key.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: 1, far: 25 });
key.shadow.bias = -0.0004;
key.shadow.radius = 4;
scene.add(key);
const rim = new THREE.DirectionalLight(0xa9bcff, 1.8);
rim.position.set(-6, 4, -6);
scene.add(rim);
scene.add(new THREE.HemisphereLight(0x8090b0, 0x101015, 0.35));

// floating specks: fixed seeds, height from time
const SPECKS = 40;
const specks = new THREE.InstancedMesh(new THREE.SphereGeometry(0.02, 8, 8),
  new THREE.MeshBasicMaterial({ color: P.accent2, transparent: true, opacity: 0.55 }), SPECKS);
scene.add(specks);
const tmp = new THREE.Object3D();

function poseAt(t) {
  let k = BEATS.findIndex((b) => t < b.start + b.dur);
  if (k < 0) k = BEATS.length - 1;
  const b = BEATS[k], u = (t - b.start) / b.dur;
  let pose = poseOf(k, u);
  if (k > 0 && t - b.start < TRANSITION) pose = lerpPose(poseOf(k - 1, 1), pose, smooth((t - b.start) / TRANSITION));
  return pose;
}

function render(t) {
  const p = poseAt(t), az = p.az * Math.PI / 180, el = p.el * Math.PI / 180;
  camera.position.set(p.dist * Math.cos(el) * Math.sin(az), p.ty + p.dist * Math.sin(el), p.dist * Math.cos(el) * Math.cos(az));
  camera.lookAt(0, p.ty, 0);
  camera.setViewOffset(W, H, -p.shift, 0, W, H);
  product.group.rotation.y = -0.6 + t * 0.3;
  const pulse = 1.6 + 0.6 * Math.sin(t * Math.PI);
  product.glowMat.emissiveIntensity = pulse;
  glow.intensity = 3 + 2 * pulse;
  for (let i = 0; i < SPECKS; i++) {
    const a = hash(i) * Math.PI * 2, r = 1.8 + hash(i + 100) * 3.4, y = 0.7 + ((hash(i + 200) * 4 + t * (0.12 + hash(i + 300) * 0.2)) % 4);
    tmp.position.set(Math.cos(a + t * 0.05) * r, y, Math.sin(a + t * 0.05) * r);
    tmp.scale.setScalar(0.6 + hash(i + 400) * 1.2);
    tmp.updateMatrix();
    specks.setMatrixAt(i, tmp.matrix);
  }
  specks.instanceMatrix.needsUpdate = true;
  renderer.render(scene, camera);
}

window.addEventListener("hf-seek", (e) => render(e.detail.time));
render(0);
window.__scene3dReady.resolve();
