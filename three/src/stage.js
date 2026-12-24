import * as THREE from 'three';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { meshViews, resource, stageUrl } from './contract.js';
import { stageMaterial } from './surfaces.js';
import { attachFixtures } from './fixtures.js';
import { bakeSpill } from './irradiance.js';
import { skyField } from './visibility.js';
import { addSky } from './sky.js';

function geometryFor(data, descriptor) {
  const { floats, index, colour } = meshViews(data, descriptor);
  const buffer = new THREE.InterleavedBuffer(floats, 9);
  const geometry = new THREE.BufferGeometry();
  for (const [name, n, offset] of [['position', 3, 0], ['normal', 3, 3], ['uv', 2, 6]]) {
    geometry.setAttribute(name, new THREE.InterleavedBufferAttribute(buffer, n, offset));
  }
  geometry.setAttribute('color', new THREE.BufferAttribute(colour, 3, true));
  geometry.setIndex(new THREE.BufferAttribute(index, 1));
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
  return geometry;
}

function volumeTexture(field, name) {
  if (!field) return null;
  const { size, origin, pitch } = field.grid;
  const texture = new THREE.Data3DTexture(field.bytes, ...size);
  texture.name = name;
  texture.format = THREE.RGBAFormat;
  texture.type = THREE.UnsignedByteType;
  texture.minFilter = texture.magFilter = THREE.LinearFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return {
    texture, emitters: field.emitters,
    origin: new THREE.Vector3().fromArray(origin),
    scale: new THREE.Vector3().fromArray(size.map(n => 1/(n*pitch))),
  };
}

async function makeStage(renderer, world, shot, settings, reflection) {
  const layout = await resource('scene.json');
  if (layout.version !== 1 || !Array.isArray(layout.meshes)) throw new Error('Unsupported scene.json');
  const loader = new THREE.TextureLoader();
  const images = new Map();
  const key = mesh => (mesh.repeat ? 'wrap:' : 'clamp:') + mesh.map;
  const filtering = Math.min(16, renderer.capabilities.getMaxAnisotropy());
  const meshes = attachFixtures(layout.meshes.filter(m => m.vertices && m.indices));
  const dataPromise = resource(layout.data, 'arrayBuffer');
  for (const mesh of meshes) {
    if (!mesh.map || images.has(key(mesh))) continue;
    const promise = loader.loadAsync(stageUrl(mesh.map)).then(map => {
      map.colorSpace = THREE.SRGBColorSpace;
      map.flipY = true;
      map.anisotropy = filtering;
      if (mesh.repeat) map.wrapS = map.wrapT = THREE.RepeatWrapping;
      map.minFilter = THREE.LinearMipmapLinearFilter;
      map.magFilter = THREE.LinearFilter;
      map.generateMipmaps = true;
      map.needsUpdate = true;
      return map;
    });
    images.set(key(mesh), promise);
  }
  const [binary] = await Promise.all([dataPromise, ...images.values()]);
  const spill = settings.spill && shot.night > .001
    ? volumeTexture(bakeSpill(meshes, binary), 'Local fixture spill') : null;
  const visibility = settings.ao ? volumeTexture(skyField(meshes,binary), 'Site horizon cones') : null;
  const bindings = new Map();
  let triangles = 0;
  for (const source of meshes) {
    const { tint, fx, metal, rough, two, opacity, cutoff, emission } = source;
    const hash = [key(source), source.fitting?.role, source.hasLinkLights, tint, fx, metal, rough, two, opacity, cutoff, ...emission].join('|');
    if (!bindings.has(hash)) {
      const map = source.map ? await images.get(key(source)) : null;
      bindings.set(hash, stageMaterial(source, map, shot, spill, visibility, reflection));
    }
    const geometry = geometryFor(binary, source);
    const node = new THREE.Mesh(geometry, bindings.get(hash));
    node.name = source.label || 'Mesh ' + source.id;
    node.castShadow = Boolean(source.cast);
    node.receiveShadow = true;
    node.matrixAutoUpdate = false;
    node.updateMatrix();
    world.add(node);
    triangles += source.indices / 3;
  }
  return {
    meshes: meshes.length, triangles, maps: images.size, materials: bindings.size,
    lightCells: spill?.emitters ?? 0, horizonCells: visibility ? visibility.texture.image.data.length/4 : 0,
    fallbackLights: meshes.filter(m => m.fitting || (m.fx===15 && !m.hasLinkLights)).length,
  };
}

// Three's direct irradiance uses Lambert's 1/pi. The stage specifies the
// resulting response of a perpendicular white patch instead.
function addSun(world, shot, size) {
  const light = new THREE.DirectionalLight(new THREE.Color().fromArray(shot.sunColor), Math.PI);
  const toward = new THREE.Vector3().fromArray(shot.sun).normalize();
  const centre = new THREE.Vector3(-12, 10, -25);
  light.position.copy(centre).addScaledVector(toward, 850);
  light.target.position.copy(centre);
  world.add(light, light.target);
  light.castShadow = size > 0 && Math.max(...shot.sunColor) > 0;
  // World-locked orthographic shadow. The camera and its jitter do not move
  // this projection, so fine seams and foliage keep the same penumbra.
  const shadow = light.shadow;
  shadow.mapSize.set(size, size);
  const extent = 285;
  Object.assign(shadow.camera, {
    left: -extent, right: extent, bottom: -extent, top: extent, near: 10, far: 1520
  });
  shadow.camera.updateProjectionMatrix();
  shadow.normalBias = size > 2048 ? 0.046 : 0.078;
  shadow.bias = -0.000018;
  shadow.radius = size > 2048 ? 1.55 : 1.1;
  shadow.autoUpdate = false;
  shadow.needsUpdate = true;
  return light;
}

export async function loadStage(renderer, shot, settings, reflection) {
  const scene = new THREE.Scene();
  const [stats, sky] = await Promise.all([
    makeStage(renderer, scene, shot, settings, reflection),
    new HDRLoader().loadAsync(stageUrl(shot.sky))
  ]);
  sky.mapping = THREE.EquirectangularReflectionMapping;
  sky.wrapS = THREE.RepeatWrapping;
  sky.flipY = true;
  sky.needsUpdate = true;
  const converter = new THREE.PMREMGenerator(renderer);
  const radiance = converter.fromEquirectangular(sky);
  converter.dispose();
  scene.environment = radiance.texture;
  scene.environmentIntensity = shot.skyGain;
  addSky(scene, shot, sky);
  const sun = addSun(scene, shot, Math.min(settings.shadow, renderer.capabilities.maxTextureSize));
  return { scene, sky, stats, sun };
}
