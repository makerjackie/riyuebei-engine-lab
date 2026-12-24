import * as THREE from 'three';
import { renderTarget } from './post.js';
import { SEA_LEVEL } from './contract.js';

// Both horizontal reflectors reuse the same perspective construction.
// Overscan preserves image detail outside a distorted reflection's edges.
export function mirrorView(height, overscan) {
  const view = new THREE.PerspectiveCamera();
  const aim = new THREE.Vector3();
  const matrix = new THREE.Matrix4();
  function reflect(camera) {
    camera.getWorldDirection(aim);
    aim.y = -aim.y;
    view.position.copy(camera.position);
    view.position.y = 2*height - view.position.y;
    view.up.set(0,-1,0);
    view.lookAt(aim.add(view.position));
    view.near = camera.near;
    view.far = camera.far;
    view.aspect = camera.aspect;
    view.fov = THREE.MathUtils.radToDeg(2*Math.atan(
      overscan*Math.tan(.5*THREE.MathUtils.degToRad(camera.fov))));
    view.updateProjectionMatrix();
    view.updateMatrixWorld(true);
    matrix.multiplyMatrices(view.projectionMatrix,view.matrixWorldInverse);
    return view;
  }
  return { matrix, reflect };
}

// A lower-resolution image of the lights, glass and sky reflected in the
// plaza paving. Bind no image during either mirrored draw, so a material can
// never read from its active render target. The main camera then shares the
// two completed reflections across all its subpixel samples.
export function makeReflectors(width, height, settings) {
  const scale = settings.capture ? .625 : .375;
  const plane = -.042;
  const observer = mirrorView(plane,1.08);
  const target = settings.paving
    ? renderTarget(Math.round(width*scale),Math.round(height*scale),{ depth:true, mips:true })
    : null;
  const clip = { value: -100000 };
  const stone = target && {
    uPavingVP: { value: observer.matrix }, uPavingImage: { value: null },
    uPavingWeight: { value: 0 }, uPavingLevel: { value: plane },
    uPavingLod: { value: Math.log2(scale) },
  };
  function render(camera, draw, waterView, waterImage) {
    if (stone) {
      stone.uPavingImage.value = null;
      stone.uPavingWeight.value = 0;
    }
    clip.value = SEA_LEVEL - .01;
    draw(waterView,waterImage);
    if (stone && camera.position.y > .16) {
      const { x,y,z } = camera.position;
      const distance = Math.hypot(x,y,z-90);
      if (distance < 375) {
        clip.value = .086;
        draw(observer.reflect(camera),target);
        stone.uPavingWeight.value = 1.-THREE.MathUtils.smoothstep(distance,196,375);
        stone.uPavingImage.value = target.texture;
      }
    }
    clip.value = -100000;
  }
  return { clip, stone, render };
}
