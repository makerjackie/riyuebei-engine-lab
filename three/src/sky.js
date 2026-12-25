import * as THREE from 'three';

export function airLight(shot) {
  // Match the horizon veil to the sky's decreasing nocturnal radiance.
  // Extinction remains in reciprocal metres and does not depend on exposure.
  const gain = .482 - .311*shot.night + .301*THREE.MathUtils.smoothstep(shot.night,.8,1);
  const haze = new THREE.Vector3().fromArray(shot.haze);
  const neutral = .213*haze.x + .715*haze.y + .072*haze.z;
  const adapt = .106*THREE.MathUtils.smoothstep(shot.night,.72,1);
  return haze.lerp(new THREE.Vector3().setScalar(neutral),adapt).multiplyScalar(gain);
}

// Three uploads the top of HDRLoader's equirectangular image at texture v=1.
// u=0.5 along +X, 0.75 along +Z. No extra environment rotations or Y flips.
export const skyGLSL = /* glsl */ `
  uniform sampler2D uSky;
  uniform float uSkyGain;
  uniform vec3 uHaze;
  vec3 skyRadiance(vec3 d) {
    vec2 uv = vec2(0.5 + atan(d.z, d.x) * 0.159154943091895,
                   0.5 + asin(clamp(d.y, -1., 1.)) * 0.318309886183791);
    vec3 sky = texture2D(uSky, uv).rgb * uSkyGain;
    // Preserve cloud strata against the bright horizon. Compress the
    // highlights in scene light before the common display transform.
    float y = dot(sky,vec3(.213,.715,.072));
    sky *= 1. / (1. + .095*max(y-.55,0.));
    return mix(uHaze, sky, smoothstep(-.014, .019, d.y));
  }
`;

export function addSky(scene, shot, sky) {
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, depthTest: true, toneMapped: false,
    uniforms: { uHaze: { value: airLight(shot) }, uSky: { value: sky }, uSkyGain: { value: shot.skyGain } },
    vertexShader: /* glsl */ `
      varying vec3 vRay;
      void main() {
        vRay = position;
        vec4 clip = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.);
        gl_Position = clip.xyww;
      }`,
    fragmentShader: /* glsl */ skyGLSL + `
      varying vec3 vRay;
      void main() { gl_FragColor = vec4(skyRadiance(normalize(vRay)), 1.); }
    `
  });
  // Draw at far depth after opaque surfaces and before transparency. The
  // centre follows both the film camera and the below-water mirror camera.
  const sphere = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), material);
  sphere.frustumCulled = false;
  sphere.renderOrder = 10_000;
  sphere.name = 'Radiance sky';
  scene.add(sphere);
}
