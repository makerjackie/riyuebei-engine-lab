import * as THREE from 'three';

// Half-float linear HDR until the last pass. Targets never store display RGB
// or rely on the default framebuffer's MSAA or operating-system colour profile.
export function renderTarget(width, height, { depth = false, readDepth = false, mips = false } = {}) {
  const target = new THREE.WebGLRenderTarget(width, height, {
    depthBuffer: depth || readDepth, stencilBuffer: false, type: THREE.HalfFloatType,
    colorSpace: THREE.LinearSRGBColorSpace, generateMipmaps: mips,
    minFilter: mips ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
  });
  if (readDepth) {
    target.depthTexture = new THREE.DepthTexture(width, height, THREE.UnsignedIntType);
    target.depthTexture.minFilter = target.depthTexture.magFilter = THREE.NearestFilter;
  }
  return target;
}

const vertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    gl_Position = vec4(position.xy, 0., 1.);
    vUv = position.xy*.5 + .5;
  }
`;

function screenPass(renderer, name, shader, values, toneMapped = false) {
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute([-1,-1,0, 3,-1,0, -1,3,0], 3));
  const uniforms = Object.fromEntries(Object.entries(values).map(([k, value]) => [k, { value }]));
  const material = new THREE.ShaderMaterial({
    name, uniforms, vertexShader: vertex,
    fragmentShader: 'varying vec2 vUv;\n' + shader,
    depthTest: false, depthWrite: false, toneMapped,
  });
  const mesh = new THREE.Mesh(geo, material);
  mesh.frustumCulled = false;
  const scene = new THREE.Scene();
  const camera = new THREE.Camera();
  scene.add(mesh);
  return {
    uniforms,
    draw(target) {
      renderer.setRenderTarget(target);
      renderer.render(scene, camera);
    },
  };
}

// Screen-space contact occlusion using a metre radius, view-space depth
// and discontinuity-aware normals. No frame history or changing noise seed.
const ambient = /* glsl */ `
  uniform sampler2D uScene;
  uniform sampler2D uDepth;
  uniform mat4 uInvProjection;
  uniform vec2 uPixel;
  uniform float uFocal;
  uniform float uStrength;
  uniform float uAngle;
  vec3 cameraSpace(vec2 uv) {
    vec4 h = uInvProjection * vec4(uv*2.-1., texture2D(uDepth, uv).r * 2. - 1., 1.);
    return h.xyz / max(.000001,h.w);
  }
  vec3 neighbour(vec3 p, vec2 offset) {
    vec3 a = p - cameraSpace(vUv-offset);
    vec3 b = cameraSpace(vUv+offset) - p;
    return abs(a.z) < abs(b.z) ? a : b;
  }
  void main() {
    vec3 colour = texture2D(uScene, vUv).rgb;
    vec3 p = cameraSpace(vUv);
    float fade = 1. - smoothstep(285., 580., -p.z);
    if (uStrength*fade < .0001) { gl_FragColor = vec4(colour, 1.); return; }
    vec3 dx = neighbour(p, vec2(uPixel.x,0.));
    vec3 dy = neighbour(p, vec2(0.,uPixel.y));
    vec3 n = cross(dx,dy);
    n *= inversesqrt(max(dot(n,n),1.e-17));
    float radius = clamp(-p.z*.028, .46, 2.25);
    float samplePx = clamp(-uFocal*radius / p.z, 2.4, 43.);
    vec2 turn = vec2(-.737369, .675490);
    float phase = fract(52.982*fract(dot(gl_FragCoord.xy, vec2(.06711,.005838))))*6.283 + uAngle;
    vec2 spoke = vec2(cos(phase),sin(phase));
    float shadow = 0.;
    for (int i=0; i<13; i++) {
      float r = (float(i)+.63)/13.;
      vec2 uv = vUv + round(spoke*(1.15 + r*r*samplePx))*uPixel;
      vec3 dv = cameraSpace(uv) - p;
      float d2 = dot(dv,dv);
      float falloff = max(0., 1.-d2/(radius*radius));
      float horizon = (dot(dv,n) - .004 + p.z*.000042)*inversesqrt(max(.0001,d2));
      shadow += clamp(horizon-.055, 0., 1.)*falloff;
      spoke = vec2(dot(spoke,vec2(turn.x,-turn.y)), dot(spoke,turn.yx));
    }
    float edge = min(min(vUv.x,1.-vUv.x), min(vUv.y,1.-vUv.y));
    float bright = max(colour.r, max(colour.g,colour.b));
    float ink = min(.46, shadow*.155)*fade*uStrength*smoothstep(.0,.017,edge);
    colour *= 1. - ink*(1.-.66*smoothstep(.50,1.41,bright));
    gl_FragColor = vec4(colour, 1.);
  }
`;

const combine = /* glsl */ `
  uniform sampler2D uCurrent;
  uniform sampler2D uPrior;
  uniform float uWeight;
  void main(){
    vec3 next = texture2D(uCurrent,vUv).rgb;
    vec3 old = texture2D(uPrior,vUv).rgb;
    gl_FragColor = vec4(mix(old, next, uWeight),1.);
  }
`;

const downsample = /* glsl */ `
  uniform sampler2D uImage;
  uniform vec2 uPixel;
  uniform float uThreshold;
  vec3 tap(vec2 d) {
    vec3 c = texture2D(uImage, vUv + d*uPixel).rgb;
    if (uThreshold < 0.) return c;
    float peak = max(c.r,max(c.g,c.b));
    float knee = .57*uThreshold;
    float gain = smoothstep(uThreshold-knee,uThreshold+knee,peak);
    // A soft gain cap limits isolated subpixel glints and the HDR solar disk.
    return gain*c*(1./(1.+.064*peak));
  }
  void main() {
    vec3 a = tap(vec2(0.));
    vec3 b = tap(vec2(-1.,0.))+tap(vec2(1.,0.))+tap(vec2(0.,-1.))+tap(vec2(0.,1.));
    vec3 c = tap(vec2(-1.,-1.))+tap(vec2(1.,-1.))+tap(vec2(1.,1.))+tap(vec2(-1.,1.));
    gl_FragColor = vec4(a*.25 + b*.125 + c*.0625,1.);
  }
`;

const grade = /* glsl */ `
  uniform sampler2D uFilm;
  uniform sampler2D uTight;
  uniform sampler2D uMedium;
  uniform sampler2D uWide;
  uniform float uGlow;
  uniform float uNight;
  uniform vec2 uPixel;
  vec3 soft(sampler2D image, float stepSize) {
    vec2 p = uPixel*stepSize;
    return .25*(texture2D(image,vUv+p).rgb + texture2D(image,vUv-p).rgb
      + texture2D(image,vUv+vec2(p.x,-p.y)).rgb + texture2D(image,vUv+vec2(-p.x,p.y)).rgb);
  }
  void main() {
    vec3 base = max(texture2D(uFilm,vUv).rgb,vec3(0.));
    // A bounded local residual after subpixel integration keeps lit
    // seams legible without spreading highlights into neighbouring panels.
    vec3 residual = .15*(base-soft(uFilm,1.12));
    vec3 limit = min(.076*base,vec3(.043));
    base += clamp(residual,-limit,limit);
    vec3 light = .47*soft(uTight,1.1) + .34*soft(uMedium,4.4) + .19*soft(uWide,14.5);
    // Gently open the toe at twilight. Exact black remains black. Bright
    // architectural lamps keep their colour and still roll into ACES.
    float blueHour = smoothstep(.785,1.,uNight);
    float y = dot(base,vec3(.213,.715,.072));
    float toe = 1./(1.+34.*y);
    vec3 balance = mix(vec3(.217,.671,1.736),vec3(1.64,1.896,2.39),blueHour);
    base *= 1.+uNight*toe*toe*balance;
    base *= mix(vec3(1.),vec3(.991,1.,1.04),blueHour);
    gl_FragColor = vec4(base + uGlow*light, 1.);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
    float dither = fract(52.982*fract(dot(gl_FragCoord.xy, vec2(.06711, .005837))));
    gl_FragColor.rgb += (dither-.5)/255.;
  }
`;

export function filmChain(renderer, scene, night, useAO) {
  const w = scene.width, h = scene.height;
  const frame = renderTarget(w, h, { depth: true });
  const history = [renderTarget(w,h), renderTarget(w,h)];
  const pyramid = [2,4,8,16,32].map(d => renderTarget(Math.floor(w/d), Math.floor(h/d)));
  const texel = new THREE.Vector2(1/w, 1/h);
  const shade = screenPass(renderer, 'Contact shade', ambient, {
    uScene: scene.texture, uDepth: scene.depthTexture, uPixel: texel,
    uInvProjection: new THREE.Matrix4(), uFocal: 540, uAngle: 0, uStrength: useAO ? 1.16 : 0,
  });
  const average = screenPass(renderer, 'Subpixel accumulation', combine, {
    uCurrent: frame.texture, uPrior: frame.texture, uWeight: 1,
  });
  const scatter = screenPass(renderer, 'Bloom prefilter', downsample, {
    uImage: frame.texture, uPixel: new THREE.Vector2(), uThreshold: 1,
  });
  const finish = screenPass(renderer, 'Print', grade, {
    uFilm: frame.texture, uPixel: texel, uNight: night, uGlow: .036 + .081*night,
    uTight: pyramid[0].texture, uMedium: pyramid[2].texture, uWide: pyramid[4].texture,
  }, true);
  let result;
  return {
    prepare(camera, sample) {
      shade.uniforms.uAngle.value = 2.39996 * sample;
      shade.uniforms.uInvProjection.value.copy(camera.projectionMatrixInverse);
      shade.uniforms.uFocal.value = camera.projectionMatrix.elements[5]*h*.5;
      renderer.setRenderTarget(frame);
      renderer.clear();
      shade.draw(frame);
    },
    sample(index, count) {
      if (count === 1) {
        result = frame;
        return;
      }
      // Even the first sample binds a different target at uPrior. Its value
      // must not influence a frame rendered as an independent partial job.
      average.uniforms.uPrior.value = index ? history[(index-1)%2].texture : frame.texture;
      average.uniforms.uWeight.value = 1/(index+1);
      result = history[index%2];
      average.draw(result);
    },
    print() {
      let source = result;
      for (const level of pyramid) {
        scatter.uniforms.uImage.value = source.texture;
        scatter.uniforms.uPixel.value.set(1/source.width, 1/source.height);
        scatter.uniforms.uThreshold.value = source === result ? 1.23-.68*night : -1;
        scatter.draw(level);
        source = level;
      }
      finish.uniforms.uFilm.value = result.texture;
      finish.draw(null);
    },
  };
}
