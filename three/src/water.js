import * as THREE from 'three';
import { SEA_LEVEL } from './contract.js';
import { airLight, skyGLSL } from './sky.js';
import { mirrorView } from './reflections.js';
import { slopeAtlas } from './spectrum.js';

// Gravity waves and analytic slopes use identical phases on both sides of
// the rasterizer. The largest swell travels north-east to south-west in the
// stage's (east,south) axes. Frequencies are angular radians per metre.
const waves = /* glsl */ `
  uniform float uTime;
  uniform float uSeaLevel;
  vec3 swell(vec2 p, vec2 d, float k, float amplitude, float phase) {
    float angle = k * dot(p,d) - sqrt(9.81*k)*uTime + phase;
    return amplitude * vec3(sin(angle), k*cos(angle)*d);
  }
  vec3 displacement(vec2 p, float range) {
    vec3 wide = swell(p, normalize(vec2(-.82,.57)), .344, .072, .17);
    wide += swell(p, normalize(vec2(-.486,.873)), .575, .033, 2.37);
    vec3 localWaves = swell(p, normalize(vec2(-.991,-.123)), .927, .020, 4.31);
    localWaves += swell(p, normalize(vec2(.277,.961)), 1.912, .009, 1.61);
    return wide*(1.-smoothstep(325.,925.,range)) +
      localWaves*(1.-smoothstep(94.,286.,range));
  }
`;

const vertex = /* glsl */ waves + `
  varying vec3 vWater;
  void main() {
    // Camera-centred non-linear grid with dense vertices at the foreshore.
    // Vertices are displaced in absolute coordinates, independent of frame
    // rate, screen resolution or whether the viewer has moved since last draw.
    vec2 axis = vec2(position.x, -position.y);
    vec2 uv2 = axis*axis;
    vec2 uv4 = uv2*uv2;
    vec2 uv8 = uv4*uv4;
    vec2 delta = axis*(16. + 265.*abs(axis) + 2310.*uv4 + 21160.*uv8*uv4*uv2);
    vec2 p = cameraPosition.xz + delta;
    float h = uSeaLevel + displacement(p, length(delta)).x;
    vWater = vec3(p.x, h, p.y);
    gl_Position = projectionMatrix * viewMatrix * vec4(vWater, 1.);
  }
`;

const fragment = /* glsl */ waves + skyGLSL + `
  varying vec3 vWater;
  uniform mat4 uMirrorVP;
  uniform mat4 uInverseVP;
  uniform sampler2D uMirror;
  uniform sampler2D uMirrorDepth;
  uniform vec2 uMirrorClip;
  #ifdef SUN_PCF
    uniform mat4 uSunProjection;
    uniform highp sampler2DShadow uSunMap;
  #endif
  uniform sampler2D uSeaSlopes;
  uniform sampler2D uOpaque;
  uniform sampler2D uDepth;
  uniform vec2 uTexel;
  uniform vec3 uSun;
  uniform vec3 uSunColor;
  uniform float uFog;

  float hashWind(vec2 i) {
    vec3 p = fract(i.xyx * vec3(.13711,.17383,.12431));
    p += dot(p, p.yzx + 19.31);
    return fract((p.x + p.z) * p.y);
  }
  float wind(vec2 st) {
    vec2 cell = floor(st), f = fract(st);
    f = f*f*(3.-2.*f);
    return mix(mix(hashWind(cell), hashWind(cell + vec2(1.,0.)), f.x),
               mix(hashWind(cell + vec2(0.,1.)), hashWind(cell+1.), f.x), f.y);
  }

  // Integrate each capillary band over its projected pixel footprint. This
  // removes high-frequency white noise in the sun streak away from camera.
  vec2 ripple(vec2 p, vec2 dir, float k, float slope, float seed) {
    float phase = k*dot(dir, p);
    float spread = length(vec2(dFdx(phase), dFdy(phase)));
    float resolved = 1. - smoothstep(1.22, 4.61, spread);
    float speed = sqrt(k*9.81 + .000074*k*k*k);
    return slope * dir * cos(phase + seed - speed*uTime) * resolved;
  }
  // Perspective-compressed wavelengths on the far side of the bay are
  // represented by broader, less rapidly travelling spectral bands. Use
  // equivalent footprint area instead of culling on the longest derivative.
  vec4 slopes(vec2 p, float span, vec2 speed, float footprint) {
    float lod = clamp(log2(max(1., 207.*footprint/span)), 0., 8.);
    return textureLod(uSeaSlopes,(p+speed*uTime)/span,lod)*2.-1.;
  }
  vec3 seaNormal(vec2 p, float dist) {
    vec2 grad = displacement(p, dist).yz;
    float breeze = wind(.051*p + vec2(.087,-.044)*uTime);
    float fade = 1. - smoothstep(365., 1230., dist);
    float gust = (.44 + .96*breeze) * fade;
    vec2 st = p + .43*vec2(sin(dot(p,vec2(.217,.136))+.24*uTime),
                            cos(dot(p,vec2(.11,-.329))-.53*uTime));
    vec2 fine = ripple(st, vec2(-.765,.644), 2.81, .025, 4.7);
    fine += ripple(st, vec2(-.962,.272), 4.18, .023, 2.3);
    fine += ripple(st, vec2(-.371,.929), 6.15, .024, .9);
    fine += ripple(st, vec2(.165,.986), 8.74, .019, 2.7);
    fine += ripple(st, vec2(-.829,-.559), 12.6, .023, 3.4);
    fine += ripple(st, vec2(-.898,.440), 18.3, .012, 4.8);
    fine += ripple(st, vec2(-.47,.882), 25.1, .014, .5);
    fine += ripple(st, vec2(.497,.868), 41.8, .013, 1.3);
    fine += ripple(st, vec2(-.992,.122), 69.3, .012, 3.7);
    grad += gust*fine;

    vec2 dx=dFdx(p), dy=dFdy(p);
    float footprint = sqrt(max(.00001,abs(dx.x*dy.y-dx.y*dy.x)));
    float windField = wind(.0091*p+vec2(.016,-.011)*uTime);
    float gustField = (.64+.43*breeze+.38*windField);
    vec2 warped = st + 3.7*vec2(sin(p.y*.041+windField),cos(p.x*.029+breeze*.42));
    vec4 caps = slopes(st+vec2(-9.1,1.32), 11.34, vec2(.633,-.44),footprint);
    vec4 seaA = slopes(st, 26.2, vec2(1.02,-.64),footprint);
    vec4 seaB = slopes(st+vec2(32.,-.7), 85.7, vec2(1.57,-1.11),footprint);
    vec4 seaC = slopes(warped, 199.8, vec2(2.56,-1.84),footprint);
    vec4 seaD = slopes(warped, 440.3, vec2(3.21,-2.16),footprint);
    vec4 seaE = slopes(warped, 1190., vec2(5.22,-3.06),footprint);
    vec2 shortWind = .086*caps.zw + .093*seaA.xy + .078*seaB.zw;
    vec2 shoal = .071*seaC.xy + .047*seaD.zw + .033*seaE.xy;
    grad += gustField * (shortWind + shoal*mix(.42,1.,smoothstep(.28,2.1,footprint)));
    return normalize(vec3(-grad.x, 1., -grad.y));
  }
  float depthBelow(vec2 uv, float z) {
    vec4 hit = uInverseVP * vec4(uv*2.-1., z*2.-1., 1.);
    return clamp(vWater.y - hit.y/max(hit.w, .000001), 0., 18.);
  }
  vec3 bayReflection(vec3 reflected, float range, float nv) {
    // Follow the reflected ray above the wave, then project into the true
    // mirrored camera. Distant shorelines bend behind a ripple while near
    // piles and rocks stay attached to their bases.
    // Unproject the mirror's unperturbed hit distance. Reduce the deflection
    // continuously to zero at a pier or hull, including the contact line.
    vec4 flatHit = uMirrorVP * vec4(vWater.x, uSeaLevel, vWater.z, 1.);
    vec2 flatUV = flatHit.xy/max(.0001,flatHit.w)*.5+.5;
    float clipZ = texture2D(uMirrorDepth,clamp(flatUV,.001,.999)).r;
    float hit = uMirrorClip.x * uMirrorClip.y / mix(uMirrorClip.y,uMirrorClip.x,clipZ);
    float gap = max(0., range*(hit/max(.001,flatHit.w)-1.));
    float follow = min(gap,clamp(range*.663, 2., 430.));
    vec3 anchor = vWater + reflected * follow;
    vec4 projected = uMirrorVP * vec4(anchor, 1.);
    vec2 uv = projected.xy / max(.001, projected.w) * .5 + .5;
    vec2 edge = min(uv, 1.-uv);
    float quality = smoothstep(.003, .038, min(edge.x, edge.y));
    float blur = .46 + 1.24 * smoothstep(15., 288., follow) + .31*(1.-nv);
    vec3 image = textureLod(uMirror, clamp(uv, .002, .998), blur).rgb;
    vec3 env = skyRadiance(normalize(vec3(reflected.x, abs(reflected.y), reflected.z)));
    vec3 colour = mix(env, image, quality);
    // The HDR already contains the sun. Leave its wide aureole here and
    // put the sharp glint through the single microfacet lobe below.
    float core = smoothstep(.989, .9996, dot(reflected,uSun));
    float luminance = dot(colour,vec3(.241,.685,.074));
    return colour / (1. + (.134 + .39*core)*luminance);
  }
  float seaLight() {
    #ifdef SUN_PCF
      vec4 light = uSunProjection*vec4(vWater,1.);
      vec3 coord = light.xyz/light.w;
      vec3 edge = min(coord,1.-coord);
      float margin = min(edge.x,min(edge.y,edge.z));
      if (margin <= .001) return 1.;
      vec2 pixel = vec2(1.32,-.56)/vec2(textureSize(uSunMap,0));
      coord.z -= .00003;
      float shade = texture(uSunMap,coord + vec3(pixel,0.)) +
                    texture(uSunMap,coord - vec3(pixel,0.)) +
                    texture(uSunMap,coord + vec3(-pixel.y,pixel.x,0.)) +
                    texture(uSunMap,coord - vec3(-pixel.y,pixel.x,0.));
      return mix(1.,shade*.25,smoothstep(.001,.064,margin));
    #else
      return 1.;
    #endif
  }
  float visibility(float cosine, float a2) {
    return 2.*cosine / max(.0001, cosine + sqrt(a2+(1.-a2)*cosine*cosine));
  }
  vec3 sunTrail(vec3 V, vec3 N, float nv, float range) {
    float nl = max(dot(N, uSun), 0.);
    vec3 sum = V + uSun;
    vec3 H = sum * inversesqrt(max(.000001,dot(sum,sum)));
    float nh = clamp(dot(N,H), 0., 1.);
    float vh = clamp(dot(V,H), 0., 1.);
    float alpha = .034 + .034*smoothstep(68., 580., range);
    float a2 = alpha*alpha;
    float d = 1. + (a2-1.)*nh*nh;
    float f = .022 + .978*pow(1.-vh, 5.);
    float g = visibility(nv,a2)*visibility(nl,a2);
    float glint = a2 * f * g / max(.000001, 4.*nv*d*d);
    return uSunColor * .78*glint/(1.+glint*.153) * smoothstep(-.02, .043, uSun.y);
  }
  void main() {
    vec2 uv = gl_FragCoord.xy * uTexel;
    float z = texture2D(uDepth, uv).r;
    vec3 eye = cameraPosition - vWater;
    float range = length(eye);
    vec3 V = eye/max(range,.001);
    vec3 N = seaNormal(vWater.xz, range);
    // Derivatives for subpixel waves are evaluated before neighbouring
    // fragments can discard at silhouettes.
    if (gl_FragCoord.z >= z) discard;
    float nv = clamp(dot(N,V), .033, 1.);
    float f = (.021 + .979*pow(1.-nv, 5.)) * (.94 - .22*pow(1.-nv, 7.));
    vec3 waveRay = reflect(-V,N);
    float layer = depthBelow(uv, z);
    vec3 bounced = bayReflection(waveRay, range, nv);
    float sunlight = seaLight();
    vec3 energy = .27*uHaze + .32*sunlight*uSunColor*(.24 + max(.0,dot(uSun,N)));
    float shallow = 1.-smoothstep(.1, 2.95, layer);
    vec3 lagoon = mix(vec3(.022,.126,.162), vec3(.076,.28,.26), shallow);
    // Slowly changing turbidity at the sheltered edge of the channel.
    // The two wavelengths cross to break up uniform aerial reflections.
    float tide = wind(vWater.xz*.013 + .37*wind(vWater.xz*.032));
    lagoon *= mix(vec3(.58,.81,1.),vec3(1.15,1.18,.94),tide);
    vec3 body = lagoon * (energy + vec3(.003,.014,.026));
    // Refraction is evaluated only where there is a bottom to transmit.
    // Reject reprojected foreground texels to keep shoreline edges clean.
    if (layer < 7.5) {
      vec2 bent = uv + (mat3(viewMatrix)*vec3(N.x,0.,N.z)).xy * .068 * min(1.,layer);
      bent = clamp(bent, .001, .999);
      float behind = texture2D(uDepth, bent).r;
      float valid = step(gl_FragCoord.z, behind);
      vec3 bed = texture2D(uOpaque, mix(uv,bent,valid)).rgb;
      vec3 filterWater = exp(-vec3(1.36,.67,.49)*layer/max(.34,nv));
      body = mix(body, bed, .79*filterWater);
    }
    vec3 radiance = mix(body, bounced, f) + sunlight*sunTrail(V, N, nv, range);
    float breaking = 1.-smoothstep(.035,.54,layer);
    if (breaking > 0.) {
      float wash = wind(vWater.xz*3.7+N.xz*2.9+uTime*.12);
      float spray = smoothstep(.54,.93,wash+breaking*.15) * breaking;
      radiance = mix(radiance, energy*vec3(.77,.88,.89), .58*spray);
    }
    // The reflected scene already includes its own camera-to-object path.
    // Add extinction for the uncovered distant water without fogging twice.
    float path = range * mix(.67,1.,smoothstep(430.,4100.,range));
    float air = exp(-path*uFog*(1.-.68*f));
    gl_FragColor = vec4(mix(uHaze,radiance,air), 1.);
  }
`;

export function createWater(shot, sky, sun, opaque, mirror, columns) {
  const {pixels,size} = slopeAtlas();
  const slopeTexture = new THREE.DataTexture(pixels,size,size,THREE.RGBAFormat);
  slopeTexture.wrapS = slopeTexture.wrapT = THREE.RepeatWrapping;
  slopeTexture.generateMipmaps = true;
  slopeTexture.minFilter = THREE.LinearMipmapLinearFilter;
  slopeTexture.magFilter = THREE.LinearFilter;
  slopeTexture.needsUpdate = true;
  const observer = mirrorView(SEA_LEVEL,1.145);
  const uniforms = {
    uSeaSlopes: { value: slopeTexture },
    uSunMap: { value: null }, uSunProjection: { value: sun.shadow.matrix },
    uMirrorDepth: { value: mirror.depthTexture }, uMirrorClip: { value: new THREE.Vector2() },
    uSeaLevel: { value: SEA_LEVEL }, uTime: { value: 0 },
    uSun: { value: new THREE.Vector3().fromArray(shot.sun).normalize() },
    uSunColor: { value: new THREE.Vector3().fromArray(shot.sunColor) },
    uHaze: { value: airLight(shot) },
    uFog: { value: shot.fog }, uSkyGain: { value: shot.skyGain },
    uSky: { value: sky }, uMirror: { value: mirror.texture },
    uOpaque: { value: opaque.texture }, uDepth: { value: opaque.depthTexture },
    uTexel: { value: new THREE.Vector2(1/opaque.width, 1/opaque.height) },
    uMirrorVP: { value: observer.matrix }, uInverseVP: { value: new THREE.Matrix4() },
  };
  const material = new THREE.ShaderMaterial({
    defines: sun.castShadow ? { SUN_PCF: 1 } : {},
    name: 'Xianglu Bay', uniforms, vertexShader: vertex, fragmentShader: fragment,
    side: THREE.DoubleSide, toneMapped: false, depthWrite: true, depthTest: true
  });
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(2, 2, columns, columns), material);
  sea.frustumCulled = false;
  const scene = new THREE.Scene();
  scene.add(sea);

  return {
    scene,
    mirror(camera, time) {
      uniforms.uTime.value = time;
      uniforms.uMirrorClip.value.set(camera.near,camera.far);
      return observer.reflect(camera);
    },
    prepare(camera) {
      if (sun.castShadow) uniforms.uSunMap.value = sun.shadow.map.depthTexture;
      uniforms.uInverseVP.value.multiplyMatrices(camera.matrixWorld, camera.projectionMatrixInverse);
      uniforms.uTexel.value.set(1 / opaque.width, 1 / opaque.height);
    }
  };
}
