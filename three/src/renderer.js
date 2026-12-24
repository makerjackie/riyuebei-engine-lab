import * as THREE from 'three';
import { makeReflectors } from './reflections.js';
import { loadStage } from './stage.js';
import { createWater } from './water.js';
import { filmChain, renderTarget } from './post.js';
import { NEAR, FAR } from './contract.js';

function offsets(count) {
  if (count === 1) return [[0, 0]];
  // Rook pattern: each row/column paired exactly once. Zero-centroid, static
  // jitter keeps camera framing and the same shutter instant for every sample.
  const ranks = {
    2: [1, 0],
    4: [1, 3, 0, 2],
    8: [4, 1, 7, 2, 5, 0, 6, 3],
    16: [6, 13, 2, 8, 15, 4, 10, 1, 14, 5, 11, 0, 7, 12, 3, 9],
  }[count];
  if (!ranks) throw new Error('Choose 1, 2, 4, 8 or 16 samples');
  return ranks.map((rank, i) => [(i+.5)/count-.5, (rank+.5)/count-.5]);
}

function adapterInfo(gl) {
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  return gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER);
}

export async function createEngine(canvas, book, shot, settings) {
  const { width, height } = book;
  const jitter = offsets(settings.samples);
  const renderer = new THREE.WebGLRenderer({
    canvas, alpha: false, antialias: false, preserveDrawingBuffer: settings.capture,
    powerPreference: 'high-performance', failIfMajorPerformanceCaveat: settings.capture,
  });
  const gl = renderer.getContext();
  const adapter = adapterInfo(gl);
  if (settings.capture && /swiftshader|llvmpipe|softpipe|basic render|software raster|\bwarp\b/i.test(adapter)) {
    throw new Error('Capture needs a hardware GPU, got: ' + adapter);
  }
  if (!renderer.extensions.has('EXT_color_buffer_float')) {
    throw new Error('Linear HDR needs EXT_color_buffer_float on WebGL 2');
  }
  let fault = null;
  renderer.debug.onShaderError = (ctx, program, vertex, fragment) => {
    fault = new Error([ctx.getProgramInfoLog(program), ctx.getShaderInfoLog(vertex),
      ctx.getShaderInfoLog(fragment)].filter(Boolean).join('\n') || 'Shader link failed');
    throw fault;
  };
  canvas.addEventListener('webglcontextlost', () => { fault = new Error('WebGL context lost'); });
  renderer.setSize(width, height, false);
  renderer.setClearColor(0x000000, 1);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .81 * settings.exposure;
  renderer.shadowMap.enabled = settings.shadow > 0;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const reflection = makeReflectors(width,height,settings);
  const { scene, sky, stats, sun } = await loadStage(renderer,shot,settings,reflection);
  renderer.autoClear = false;
  const filmCamera = new THREE.PerspectiveCamera(45, width / height, NEAR, FAR);
  const stage = renderTarget(width, height, { readDepth: true });
  const scale = settings.capture ? 1.25 : .75;
  const mirror = renderTarget(Math.round(width*scale), Math.round(height*scale), { readDepth: true, mips: true });
  const water = createWater(shot, sky, sun, stage, mirror, settings.capture ? 448 : 256);
  const film = filmChain(renderer, stage, shot.night, settings.ao);

  function drawWorld(camera, target) {
    renderer.setRenderTarget(target);
    renderer.clear();
    renderer.render(scene, camera);
  }
  function draw(camera, seconds) {
    if (fault) throw fault;
    camera.updateMatrixWorld(true);
    // All samples observe one time instant. Reflection overscan lets the
    // mirror be reused within the shutter without re-projecting past frames.
    reflection.render(camera,drawWorld,water.mirror(camera,seconds),mirror);
    for (const [i, [x,y]] of jitter.entries()) {
      camera.setViewOffset(width, height, x, y, width, height);
      drawWorld(camera, stage);
      film.prepare(camera, i);
      water.prepare(camera);
      renderer.render(water.scene, camera);
      film.sample(i, jitter.length);
    }
    camera.clearViewOffset();
    film.print();
    if (fault) throw fault;
  }
  function setFrame(frame) {
    filmCamera.position.fromArray(frame.eye);
    filmCamera.up.set(0,1,0);
    filmCamera.lookAt(...frame.target);
    filmCamera.fov = frame.vfov;
    filmCamera.updateProjectionMatrix();
  }
  function frame(number) {
    const value = shot.frames[number];
    if (!value) throw new Error('No frame ' + number);
    setFrame(value);
    draw(filmCamera, value.time);
  }
  function verify() {
    if (fault || gl.isContextLost()) throw fault ?? new Error('GPU context lost');
    const error = gl.getError();
    if (error !== gl.NO_ERROR) throw new Error('WebGL error 0x' + error.toString(16));
  }
  return {
    frame, draw, setFrame, camera: filmCamera, verify,
    info: { engine: 'Three.js r' + THREE.REVISION, adapter, ...stats, ...settings },
  };
}
