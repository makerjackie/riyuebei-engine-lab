import * as THREE from 'three';
import { airLight } from './sky.js';

// Insert finish properties before Three's physical light accumulation. The
// BRDF, direct shadow lookup, light transforms and PMREM stay native to Three.
const finishHead = /* glsl */ `
  varying vec3 vStagePoint;
  varying vec2 vStageUV;
  uniform float uStageNight;
  uniform float uStageFog;
  uniform float uWorldClip;
  uniform vec3 uStageHaze;
  uniform int uStageFx;
  uniform int uFitting;
  uniform float uLinkFallback;
  uniform vec3 uFixture;
  uniform vec3 uLightDirection;
  uniform vec3 uSunlight;

  float bayRand(vec2 i) {
    vec3 q = fract(vec3(i.xyx) * vec3(.13217, .10323, .16177));
    q += dot(q, q.yzx + 27.79);
    return fract((q.x + q.y) * q.z);
  }
  float bayNoise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f *= f * (3. - 2. * f);
    return mix(mix(bayRand(i), bayRand(i + vec2(1., 0.)), f.x),
               mix(bayRand(i + vec2(0., 1.)), bayRand(i + 1.), f.x), f.y);
  }

  // A narrow groove should converge to its average opacity, not flicker on
  // a moving facade. Width is the half-width measured in repeat units.
  float bayStrip(float delta, float width) {
    float edge = abs(delta);
    float footprint = max(fwidth(delta), .00002);
    return clamp(.5 + (width-edge)/footprint, 0., 1.) -
           clamp(.5 - (width+edge)/footprint, 0., 1.);
  }

  float bayLine(float phase, float width) {
    float edge = .5 - abs(fract(phase) - .5);
    float pixel = max(fwidth(phase), .00002);
    float covered = clamp(.5 + (width-edge)/pixel, 0., 1.) -
                    clamp(.5 - (width+edge)/pixel, 0., 1.);
    return mix(covered, 2. * width, smoothstep(.34, 1.1, pixel));
  }

  // Gradient of a metric height field in view space. On grazing surfaces a
  // smooth limit avoids pathological slopes or a glittering silhouette.
  vec3 bayBump(vec3 N, float height) {
    vec3 dx = dFdx(-vViewPosition), dy = dFdy(-vViewPosition);
    vec3 rx = cross(dy, N), ry = cross(N, dx);
    float det = dot(dx, rx);
    vec3 g = sign(det) * (rx * dFdx(height) + ry * dFdy(height)) / max(abs(det), 1e-10);
    return normalize(N - g * inversesqrt(1. + 23. * dot(g, g)));
  }
`;

// The exterior and interior are separate surfaces in the common stage.
// Resolved holes remain dark inside and pick up the inner light after dusk.
const shellFinish = /* glsl */ `
  vec2 p = vec2(vStageUV.x, abs(vStageUV.y));
  float radius = uStageFx == 1 ? 49.5 : 32.4;
  float radial = length(p);
  float angle = radial < .0001 ? 0. : atan(p.x, p.y);
  vec2 fan = vec2(angle * 43.2, radial / 1.16);
  float raised = 1. - step(0., vStageUV.y);
  float span = max(fwidth(fan.x), fwidth(fan.y));
  float readable = 1. - smoothstep(.32, .98, span);
  float panel = (bayRand(floor(fan)) - .5) * readable;
  float row = (bayRand(vec2(floor(fan.y), 73.)) - .5) * readable;
  float seam = max(bayLine(fan.x, .011), bayLine(fan.y, .010));
  float lip = max(bayLine(fan.x, .022), bayLine(fan.y, .019));
  float diagonal = max(bayLine(.47*fan.x + .342*fan.y, .029),
                       bayLine(.47*fan.x - .342*fan.y, .029));
  float brace = max(bayLine(.66*fan.x+.123*fan.y,.016),
                    bayLine(.66*fan.x-.123*fan.y,.016));

  vec2 pitch = p / .054;
  float holePixel = max(fwidth(pitch.x), fwidth(pitch.y));
  float dist = length(fract(pitch) - .5);
  float holes = 1. - smoothstep(.225 - .48*holePixel - .001,
                                .225 + .48*holePixel + .001, dist);
  holes = mix(holes, .159, smoothstep(.26, .86, holePixel));
  holes *= 1. - raised;

  float finish = (1. - .92*holes) * (1. - .51*seam - .049*lip) *
                 (1. - mix(.32,.55,uStageNight)*diagonal) * (1. - .28*brace);
  finish *= 1. + .113*panel + .055*row;
  finish *= mix(.68, 1., smoothstep(7.4, 19., vStagePoint.y));
  diffuseColor.rgb *= mix(vec3(.992, 1., 1.02) * finish, vec3(.70, .71, .75), raised);
  roughnessFactor = clamp(roughnessFactor + .082*panel + .054*holes - .082*raised, .20, .77);
  metalnessFactor = min(.52, metalnessFactor + .15*raised);
  normal = bayBump(normal, -.0027*seam - .00084*holes + .0009*lip + .00063*panel);

  float foot = max(vStagePoint.y - 8.32, 0.);
  float wash = exp(-foot / (radius*.408));
  float uplight = .54 + .46*cos(vStageUV.x*.59 + foot*.024);
  vec3 pearl = mix(vec3(.455,.624,.967),vec3(1.,.824,.789),smoothstep(.031,.59,wash));
  float lantern = (.042 + wash*(1.18 + .48*uplight*wash)) * (.95 + .18*panel);
  lantern += min(1., holes*2.6)*(.036 + .22*wash);
  lantern *= (1. - .51*seam) * (1. - .69*diagonal) * (1. - .358*brace) * (1. - .46*raised);
  vec3 edge = vec3(1.,.519,.239)*raised*(.109 + .27*wash);
  totalEmissiveRadiance += (pearl*lantern + edge) * uStageNight;
  // A small amount of sunlight makes it through the perforations at the
  // grazing rim where the screen and structure are separated by very little.
  vec3 sun = mat3(viewMatrix) * uLightDirection;
  vec3 eye = normalize(vViewPosition);
  float rim = pow(1. - clamp(dot(eye,normal),0.,1.), 3.);
  float transmission = rim * clamp(-dot(sun,eye),0.,1.) * (1. - diagonal*.54);
  totalEmissiveRadiance += uSunlight * transmission * (.135 + .23*holes);
`;

const glassFinish = /* glsl */ `
  vec2 pane = vStageUV / vec2(1.56, 1.95);
  float frame = max(bayLine(pane.x, .011), bayLine(pane.y, .014));
  float room = bayRand(floor(pane));
  float occupancy = smoothstep(.22, .68, room);
  float glancing = pow(1. - clamp(dot(normal, normalize(vViewPosition)),0.,1.), 4.);
  diffuseColor.rgb *= (.73 + room * .17) * (1. - .56*frame);
  roughnessFactor = clamp(roughnessFactor + .043*(room - .5) + .16*frame, .065, .56);
  metalnessFactor = max(metalnessFactor, .33);
  diffuseColor.a = mix(diffuseColor.a, 1., glancing*.82);
  vec3 windowLight = mix(vec3(1., .422, .157), vec3(1., .772, .477), room);
  if (uStageFx == 4) {
    // Auditorium light well. Spandrels wrap continuously around the void
    // despite UV seams between its outer louvres and the inner cylinder.
    float level = (vStagePoint.y-8.32)/5.38;
    float slab = bayLine(level, .094);
    float upright = max(bayLine(vStageUV.x/.886,.049),bayLine(vStageUV.x/3.544,.023));
    float barrier = max(slab,upright*.85);
    float soffit = bayLine(level-.199,.048);
    float reveal = step(.25,bayRand(floor(vec2(vStageUV.x/2.66,level))));
    float light = (.46+.223*room)*(.38+.62*reveal)*(1.-barrier*.897)*(1.-.5*frame);
    diffuseColor.rgb *= .594 - .437*barrier;
    roughnessFactor = mix(.243,.455,barrier);
    vec3 venueLight = mix(vec3(1.,.665,.438),vec3(1.,.903,.763),room);
    totalEmissiveRadiance += venueLight * (light+.166*soffit) * uStageNight;
  } else {
    diffuseColor.rgb *= vec3(.74,.73,.75);
    totalEmissiveRadiance += windowLight * .223 * (.23 + .77*occupancy)
                              * (1. - .72*frame) * uStageNight;
  }
`;

const fittingFinish = /* glsl */ `
  if (uFitting == 1) {
    float end = bayLine(vStageUV.y,.032);
    float segment = 1.-.87*end;
    float bezel = smoothstep(.255,.52,abs(vStageUV.x-.26));
    float brightness = mix(.23,1.,bezel) * segment;
    totalEmissiveRadiance += uFixture * uStageNight * brightness;
    diffuseColor.rgb *= 1. - .35*end;
  } else {
    vec2 inside = .5 - abs(vStageUV-.5);
    float border = min(inside.x,inside.y);
    float box = smoothstep(.0,.063+fwidth(border)*.3,border);
    float led = max(bayLine(vStageUV.x*5.,.076),bayLine(vStageUV.y*4.,.066));
    totalEmissiveRadiance += uFixture*uStageNight * box * (1.-.77*led);
    diffuseColor.rgb *= .56+.44*box;
    roughnessFactor = .183;
  }
`;

// The bridge is parameterized in metres, edge to edge across its arch.
const linkFinish = /* glsl */ `
  vec2 bay = vStageUV/vec2(1.3125,2.3);
  float joint = max(bayLine(bay.x,.012),bayLine(bay.y,.019));
  float pane = bayRand(floor(bay))-.5;
  float lowIron = bayLine(vStageUV.y*7.,.065);
  float rail = min(vStageUV.x,21.-vStageUV.x);
  float outer = bayStrip(rail-.35,.19);
  float inner = bayStrip(rail-6.483,.085) + bayStrip(rail-6.81,.038);
  float strip = outer + .41*inner;
  float edge = (1. - smoothstep(.38,2.15,rail));
  float lane = bayStrip(rail-6.57,.57);
  float segment = 1.-.73*bayLine(vStageUV.y/2.32,.025);
  diffuseColor.rgb *= vec3(.287,.371,.405) * (1.+.126*pane-.346*joint-.14*lowIron);
  roughnessFactor = clamp(.328+.052*pane+.182*joint,.18,.78);
  metalnessFactor = .19;
  totalEmissiveRadiance += vec3(1.,.748,.45) * uStageNight *
                           (2.76*strip*segment*uLinkFallback + .19*edge + .102*lane);
  normal = bayBump(normal, -.0037*joint + .00039*lowIron);
`;

const surfaceFinish = /* glsl */ `
  vec3 wp = vStagePoint;
  vec2 p = wp.xz;
  float Y = wp.y;
  float footprint = max(length(dFdx(p)), length(dFdy(p)));
  float grit = (bayNoise(p*68.) - .5) * (1. - smoothstep(.012, .072, footprint));
  float wear = bayNoise(p*.239 + .43*Y) - .5;
  if (uStageFx == 6) {
    vec3 N = transformDirectionByInverseViewMatrix(normal, viewMatrix);
    vec2 slab = abs(N.y) > .66 ? p / vec2(1.42, .79)
                              : vec2(dot(p, vec2(N.z, -N.x)) / 1.24, Y/.342);
    float joint = max(bayLine(slab.x, .0043), bayLine(slab.y, .0073));
    float tint = bayRand(floor(slab)) - .5;
    diffuseColor.rgb *= (1. + .171*tint + .159*wear + .102*grit) * (1. - .68*joint);
    roughnessFactor = clamp(roughnessFactor + .106*tint + .098*wear, .27, .92);
    normal = bayBump(normal, -.0049*joint + .00071*grit);
  } else if (uStageFx == 7 || uStageFx == 10) {
    float stain = bayNoise(p*2.91) - .5;
    diffuseColor.rgb *= 1. + .17*wear + .124*stain + .26*grit;
    roughnessFactor = clamp(roughnessFactor + .11*wear + .12*stain, .31, .92);
    normal = bayBump(normal, .00094*grit + .0012*stain);
  } else if (uStageFx == 8) {
    vec2 strata = vec2(p.x + p.y*.219, Y + .17*p.y);
    float rock = bayNoise(strata * vec2(1.7, 3.82));
    float wet = 1. - smoothstep(-2.34, -1.13, Y + .21*rock + .38*wear);
    diffuseColor.rgb *= (.85 + .23*rock + .18*wear) * (1. - .43*wet);
    roughnessFactor = mix(roughnessFactor, .29, wet);
    normal = bayBump(normal, .026*rock + .045*wear + .0011*grit);
  } else if (uStageFx == 9) {
    float seam = bayLine(vStageUV.x * 6., .014);
    float grain = bayNoise(vStageUV * vec2(97., 6.)) - .5;
    diffuseColor.rgb *= (1. + .135*grain + .109*wear) * (1. - .57*seam);
    normal = bayBump(normal, -.0028*seam + .00046*grain);
  } else if (uStageFx == 5 || uStageFx == 16) {
    diffuseColor.rgb *= 1. + .305*wear + .15*grit;
  }
`;

const cityFinish = /* glsl */ `
  vec2 grid = vStageUV * 6.;
  vec2 footprint = max(fwidth(grid), vec2(.001));
  float span = max(footprint.x, footprint.y);
  vec3 localNormal = transformDirectionByInverseViewMatrix(normal, viewMatrix);
  vec2 wall = floor(vec2(dot(localNormal, vStagePoint)*.109,
                        dot(localNormal.xz, vec2(37., 93.)))+.5);
  vec2 cell = floor(grid);
  float seed = bayRand(cell + wall);
  float block = bayRand(floor(cell / vec2(3., 2.)) + wall.yx);
  vec2 clipPane = clamp(.5 + (vec2(.296, .251) - abs(fract(grid) - .5)) / footprint, 0., 1.);
  float hue = smoothstep(.32, .8, block);
  vec3 light = mix(vec3(.663,.808,1.), vec3(1.,.625,.311), hue);
  // Contiguous flats share a lighting circuit. Reduce single-pixel
  // flicker while retaining an average occupancy of about one quarter.
  float cluster = bayRand(floor(cell / vec2(2.,1.)) + wall);
  float occupancy = mix(step(.73, seed),step(.73, cluster),.64);
  float resolved = clipPane.x * clipPane.y * occupancy * (.31 + seed*.50);
  float average = .27 * .297 * .63 * mix(.23 + 1.54*block, 1., smoothstep(1.21,3.5,span));
  totalEmissiveRadiance += uStageNight * light * mix(resolved,average,smoothstep(.31,.96,span));
  roughnessFactor = clamp(roughnessFactor - .16*clipPane.x*clipPane.y, .29, .82);
`;

const secondaryFinish = /* glsl */ `
  if (uStageFx == 3) {
    float height = max(0., vStagePoint.y - 8.32);
    float inward = .156 + .329*exp(-height*.045);
    totalEmissiveRadiance += vec3(1., .59, .23) * inward * uStageNight;
  } else if (uStageFx == 20) {
    // Broad wooded folds only. Preserve the stage's actual coastline,
    // silhouettes and terrain colours while giving a coarse face some relief.
    vec2 hills = vStagePoint.xz * .011 + vStagePoint.y*vec2(.002,.006);
    float upland = smoothstep(11.,108.,vStagePoint.y);
    float grove = bayNoise(hills) - .5;
    float fold = bayNoise(hills*.419 - .28) - .5;
    diffuseColor.rgb *= 1.+upland*(.218*grove+.153*fold);
    normal = bayBump(normal,upland*(2.38*grove+4.61*fold));
  } else if (uStageFx == 12 || uStageFx == 24) {
    vec3 sun = mat3(viewMatrix)*uLightDirection;
    vec3 eye = normalize(vViewPosition);
    float backlight = pow(clamp(-dot(sun,eye),0.,1.),4.);
    totalEmissiveRadiance += diffuseColor.rgb*uSunlight*backlight*vec3(.28,.47,.197);
  }
`;

function finishFor(fx, fitting) {
  if (fitting) return ['fitting', fittingFinish];
  if (fx === 15) return ['link', linkFinish];
  if (fx === 18) return ['city', cityFinish];
  if (fx === 1 || fx === 2) return ['shell', shellFinish];
  if ([4, 22, 33].includes(fx)) return ['glass', glassFinish];
  if ([5, 6, 7, 8, 9, 10, 16].includes(fx)) return ['ground', surfaceFinish];
  return ['other', secondaryFinish];
}

const floorBindings = /* glsl */ `
  uniform sampler2D uPavingImage;
  uniform mat4 uPavingVP;
  uniform float uPavingWeight;
  uniform float uPavingLevel;
  uniform float uPavingLod;
`;
const floorFinish = /* glsl */ `
  float flush = 1. - smoothstep(.085,.31,abs(vStagePoint.y-uPavingLevel));
  float visibleStone = flush * smoothstep(.72,.956,finishNormal.y) * uPavingWeight;
  if (visibleStone > .0001) {
    // Weathered or freshly polished patches broaden and weaken the reflected
    // image. Leave the high-frequency part of the BRDF to the stone itself.
    vec2 floorXZ = vStagePoint.xz;
    float age = bayNoise(floorXZ*vec2(.237,.351));
    float grainField = bayNoise(floorXZ*vec2(5.31,4.05));
    float polished = .21 + .58*age + .21*grainField;
    vec4 projectedStone = uPavingVP*vec4(floorXZ.x,uPavingLevel,floorXZ.y,1.);
    vec2 mirrorUV = .5 + .5*projectedStone.xy/max(.001,projectedStone.w);
    vec2 wiggle = (mat3(viewMatrix)*vec3(finishNormal.x,0.,finishNormal.z)).xy;
    mirrorUV += .094*wiggle+vec2(.001,.011)*(grainField-.5);
    vec2 safeBorder = min(mirrorUV,1.-mirrorUV);
    visibleStone *= smoothstep(.002,.034,min(safeBorder.x,safeBorder.y));
    float width = 3.21 + 3.26*roughnessFactor - 1.67*polished + uPavingLod;
    vec3 lit = textureLod(uPavingImage,clamp(mirrorUV,.001,.999),max(0.,width)).rgb;
    lit /= 1. + .27*dot(lit,vec3(.213,.715,.072));
    float cosEye = max(0.,dot(normal,normalize(vViewPosition)));
    float f0 = .026 + .254*pow(clamp(1.-cosEye,0.,1.),4.);
    float mixAmount = mix(.19,.54,uStageNight) * (.35+.77*polished);
    if (uStageFx != 6) mixAmount *= .44;
    reflectedLight.indirectSpecular = mix(reflectedLight.indirectSpecular, lit*f0,
                                          mixAmount*visibleStone);
  }
`;

const canopyBindings = /* glsl */ `
  uniform highp sampler3D uCanopy;
  uniform vec3 uSiteOffset;
  uniform vec3 uSiteScale;
`;

const canopyFinish = /* glsl */ `
  // Start outside the local surface to avoid shading a wall with itself.
  vec3 siteUV = (vStagePoint + .96*finishNormal - uSiteOffset)*uSiteScale;
  vec3 apron = min(siteUV, 1.-siteUV);
  if (all(greaterThan(apron,vec3(0.)))) {
    vec4 sectors = textureLod(uCanopy,siteUV,0.);
    vec4 weights = max(vec4(finishNormal.x,-finishNormal.x,
                            finishNormal.z,-finishNormal.z),0.);
    float mean = dot(sectors,vec4(.25));
    float facing = dot(sectors,weights)/max(.0001,dot(weights,vec4(1.)));
    float cover = mix(mean,facing,.77*(1.-abs(finishNormal.y)));
    float blend = smoothstep(.0,.025,min(apron.x,apron.z)) * smoothstep(0.,.09,apron.y);
    float blocked = blend * smoothstep(.051,.972,cover);
    skyAccess *= 1.-.666*blocked;
    reflectedLight.indirectSpecular *= 1.-.42*blocked;
  }
`;

const spillBindings = /* glsl */ `
  uniform highp sampler3D uFixtureLight;
  uniform vec3 uFixtureOffset;
  uniform vec3 uFixtureScale;
`;
const spillFinish = /* glsl */ `
  vec3 volumeUV = (vStagePoint - uFixtureOffset)*uFixtureScale;
  if (all(greaterThanEqual(volumeUV, vec3(.0))) && all(lessThanEqual(volumeUV, vec3(1.)))) {
    vec4 volume = textureLod(uFixtureLight, volumeUV, 0.);
    vec3 bounced = volume.rgb*volume.rgb*.74;
    float up = transformDirectionByInverseViewMatrix(normal,viewMatrix).y;
    float receive = .80 + .55*up*(volume.a*2.-1.);
    reflectedLight.indirectDiffuse += diffuseColor.rgb*(1.-metalnessFactor)*bounced*receive*uStageNight;
  }
`;

export function stageMaterial(source, map, shot, spill, visibility, reflection) {
  const { fx, two, opacity, cutoff, emission } = source;
  const fitting = source.fitting;
  const [name, finish] = finishFor(fx, fitting);
  const config = {
    name: source.label, color: new THREE.Color('#' + source.tint), map, vertexColors: true,
    roughness: source.rough, metalness: source.metal,
    side: two ? THREE.DoubleSide : THREE.FrontSide,
    opacity, transparent: opacity < 1, depthWrite: opacity >= 1, alphaTest: cutoff,
    emissive: new THREE.Color().fromArray(emission), emissiveIntensity: shot.night,
  };
  const material = name === 'shell'
    ? new THREE.MeshPhysicalMaterial({ ...config, clearcoat: .105, clearcoatRoughness: .39 })
    : new THREE.MeshStandardMaterial(config);
  // The mesh data is world-space. A varying avoids rebuilding metres from
  // screen-space depth and preserves stable tile alignment on oblique shots.
  const localLight = spill && ![1,2,4,11,17,18,19,20,60].includes(fx);
  const paving = reflection.stone && [6,7,10].includes(fx);
  const site = visibility && ![11,17,18,19,20,60].includes(fx);
  material.customProgramCacheKey = () =>
    'riyuebei-r188-' + name + (site ? '-site' : '') + (localLight ? '-spill' : '') + (paving ? '-stone' : '');
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, {
      uWorldClip: reflection.clip,
      uStageFx: { value: fx }, uStageNight: { value: shot.night },
      uStageFog: { value: shot.fog }, uStageHaze: { value: airLight(shot) },
      uFitting: { value: fitting?.role ?? 0 },
      uLinkFallback: { value: source.hasLinkLights ? 0 : 1 },
      uFixture: { value: new THREE.Vector3().fromArray(fitting?.radiance ?? [0,0,0]) },
      uLightDirection: { value: new THREE.Vector3().fromArray(shot.sun).normalize() },
      uSunlight: { value: new THREE.Vector3().fromArray(shot.sunColor) },
    });
    if (paving) {
      Object.assign(shader.uniforms, reflection.stone);
      shader.fragmentShader = floorBindings + shader.fragmentShader;
    }
    if (site) {
      Object.assign(shader.uniforms, {
        uCanopy: { value: visibility.texture },
        uSiteOffset: { value: visibility.origin }, uSiteScale: { value: visibility.scale },
      });
      shader.fragmentShader = canopyBindings + shader.fragmentShader;
    }
    if (localLight) {
      Object.assign(shader.uniforms, {
        uFixtureLight: { value: spill.texture },
        uFixtureOffset: { value: spill.origin }, uFixtureScale: { value: spill.scale },
      });
      shader.fragmentShader = spillBindings + shader.fragmentShader
        .replace('#include <lights_fragment_end>', '#include <lights_fragment_end>\n' + spillFinish);
    }
    shader.vertexShader = 'varying vec2 vStageUV; varying vec3 vStagePoint;\n' +
      shader.vertexShader.replace('#include <color_vertex>', `
        #include <color_vertex>
        vColor.rgb *= vColor.rgb;
        vStageUV = uv;
        vStagePoint = position;`);
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\n' + finishHead)
      .replace('#include <clipping_planes_fragment>', `
        #include <clipping_planes_fragment>
        if (vStagePoint.y < uWorldClip) discard;`)
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n' + finish)
      .replace('#include <lights_fragment_end>', `
        #include <lights_fragment_end>
        // The half-space below a vertical panel receives ground bounce,
        // not the unrestricted sky. Fully upward surfaces keep the most sky.
        vec3 finishNormal = transformDirectionByInverseViewMatrix(normal, viewMatrix);
        float skyAccess = .64 + .26*finishNormal.y;
        if (uStageFx == 1 || uStageFx == 2) skyAccess *= .94;
        if (uStageFx == 15) {
          reflectedLight.indirectSpecular *= .63;
          skyAccess *= .79;
        }
        ${paving ? floorFinish : ''}
        ${site ? canopyFinish : ''}
        reflectedLight.indirectDiffuse *= skyAccess;
        // A dim, broad return from illuminated stone at street level. This
        // includes small figures and railings without treating them as lamps.
        if (uStageNight>.02 && vStagePoint.y<13.) {
          float plazaFalloff = 1.-smoothstep(142.,285.,length(vStagePoint.xz));
          float returnLight = smoothstep(-1.8,-.17,vStagePoint.y) *
                              exp(-.275*max(vStagePoint.y-.41,0.)) *
                              (1.-smoothstep(8.,13.,vStagePoint.y));
          returnLight *= plazaFalloff * uStageNight*uStageNight * (.69+.31*skyAccess);
          reflectedLight.indirectDiffuse += diffuseColor.rgb*(1.-metalnessFactor) *
                                            vec3(.031,.033,.043)*returnLight;
        }`)
      .replace('#include <opaque_fragment>', `
        float airDistance = length(vViewPosition);
        // Use the same clear near-water layer as the sea shader.
        float path = airDistance * mix(.67,1.,smoothstep(430.,4100.,airDistance));
        float transmissionAir = exp(-uStageFog * path);
        vec3 scattered = uStageHaze;
        if (uStageFx==20) {
          // More suspended salt and moisture in low valleys than on peaks.
          float valley = 1.-smoothstep(22.,257.,vStagePoint.y);
          float farSide = smoothstep(1740.,4800.,airDistance);
          float fold = smoothstep(.083,.96,finishNormal.y);
          float gradient = .786+.223*valley+.208*farSide+.098*fold;
          gradient += .07*uStageNight*fold;
          scattered *= mix(1.,gradient,smoothstep(4.,55.,vStagePoint.y));
        }
        outgoingLight = mix(scattered, outgoingLight, transmissionAir);
        #include <opaque_fragment>`);
  };
  return material;
}
