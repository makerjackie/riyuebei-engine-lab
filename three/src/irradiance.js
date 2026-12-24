import { buffers, surfaceMask } from './visibility.js';

// Deterministic, view-independent, one-bounce approximation for luminous
// signs, architectural strips and shop fronts. Input radiance is integrated
// over the actual triangle area; tessellation density is not light power.
// The modest range also keeps detached buildings from lighting one another.
const localLights = new Map([
  [11, 1.93],   // concealed fixtures
  [17, .72],    // small indicators and lenses
  [29, .148],   // lit corridor wall
  [33, .174],   // warm light behind a shop front
]);
export const volumeGrid = {
  size: [256,18,256], origin: [-224,-3.5,-239.75], pitch: 1.75,
};

function gather(list, data, grid) {
  const { size:[w,h,d], origin:[ox,oy,oz], pitch } = grid;
  const lights = new Map();
  const maxEdge = (pitch*1.66)**2;
  for (const mesh of list) {
    const fitting = mesh.fitting;
    const gain = fitting?.spill ?? localLights.get(mesh.fx);
    const radiance = fitting?.radiance ?? mesh.emission;
    if (!gain || !radiance.some(x => x>0)) continue;
    const [p, ix] = buffers(mesh, data);
    const [r,g,b] = radiance;
    const power = gain * (mesh.fx === 33 ? mesh.opacity*.7+.3 : 1);
    // Long thin LED strips must still create a long light. Subdivide along
    // the longest edge, preserving total area exactly at each bisection.
    function add(x,y,z, ax,ay,az, bx,by,bz, weight, depth) {
      const a2 = ax*ax+ay*ay+az*az;
      const b2 = bx*bx+by*by+bz*bz;
      const cx = bx-ax, cy = by-ay, cz = bz-az;
      const c2 = cx*cx+cy*cy+cz*cz;
      const edge = Math.max(a2,b2,c2);
      if (edge > maxEdge && depth < 10) {
        if (a2 === edge) {
          add(x,y,z, ax/2,ay/2,az/2, bx,by,bz, weight*.5,depth+1);
          add(x+ax,y+ay,z+az, -ax/2,-ay/2,-az/2, cx,cy,cz, weight*.5,depth+1);
        } else if (b2 === edge) {
          add(x,y,z, ax,ay,az, bx/2,by/2,bz/2, weight*.5,depth+1);
          add(x+bx,y+by,z+bz, -cx,-cy,-cz, -bx/2,-by/2,-bz/2, weight*.5,depth+1);
        } else {
          const mx=(ax+bx)*.5, my=(ay+by)*.5, mz=(az+bz)*.5;
          add(x,y,z, ax,ay,az, mx,my,mz, weight*.5,depth+1);
          add(x,y,z, mx,my,mz, bx,by,bz, weight*.5,depth+1);
        }
        return;
      }
      const u = (x+(ax+bx)/3-ox)/pitch, v = (y+(ay+by)/3-oy)/pitch, t = (z+(az+bz)/3-oz)/pitch;
      if (u<0 || u>=w || v<0 || v>=h || t<0 || t>=d) return;
      const key = Math.floor(u) + w*(Math.floor(v)+h*Math.floor(t));
      let cell = lights.get(key);
      if (!cell) {
        cell = { x:0, y:0, z:0, power:0, r:0, g:0, b:0 };
        lights.set(key,cell);
      }
      cell.x+=u*weight; cell.y+=v*weight; cell.z+=t*weight; cell.power+=weight;
      cell.r+=r*weight; cell.g+=g*weight; cell.b+=b*weight;
    }
    for (let k = 0; k < ix.length; k += 3) {
      const i=ix[k]*9, j=ix[k+1]*9, l=ix[k+2]*9;
      const x=p[i], y=p[i+1], z=p[i+2];
      const ax=p[j]-x, ay=p[j+1]-y, az=p[j+2]-z;
      const bx=p[l]-x, by=p[l+1]-y, bz=p[l+2]-z;
      const area = .5*Math.hypot(ay*bz-az*by, az*bx-ax*bz, ax*by-ay*bx);
      if (area>1e-8) add(x,y,z, ax,ay,az, bx,by,bz, area*power, 0);
    }
  }
  return lights;
}

export function bakeSpill(list, data, grid = volumeGrid) {
  const sources = gather(list, data, grid);
  if (!sources.size) return null;
  const { size:[w,h,d], pitch } = grid;
  const mask = surfaceMask(list, data, grid, true);
  const energy = new Float32Array(w*h*d*4);
  for (const {x,y,z,power,r,g,b} of sources.values()) {
    const u=x/power, v=y/power, t=z/power;
    const flux = .25*r + .68*g + .07*b;
    const range = Math.min(6.5, (5.35+2.31*Math.sqrt(flux))/pitch);
    const x0=Math.max(0,Math.floor(u-range)), x1=Math.min(w-1,Math.floor(u+range));
    const y0=Math.max(0,Math.floor(v-range)), y1=Math.min(h-1,Math.floor(v+range));
    const z0=Math.max(0,Math.floor(t-range)), z1=Math.min(d-1,Math.floor(t+range));
    for (let k=z0; k<=z1; k++) {
      const dz=k+.5-t;
      for (let j=y0; j<=y1; j++) {
        const dy=j+.5-v, yz=dz*dz+dy*dy;
        const lower=Math.min(Math.floor(v),j)+1, upper=Math.max(Math.floor(v),j);
        const between=lower<upper ? (1<<upper)-(1<<lower) : 0;
        for (let i=x0; i<=x1; i++) {
          const dx=i+.5-u;
          const d2=dx*dx+yz;
          if (d2 >= range*range) continue;
          const reach=1-d2/(range*range);
          const blocked=(mask[k*w+i]&between)!==0;
          const attenuation = (blocked ? .068 : 1) * reach*reach/(1.78 + pitch*pitch*d2 + .42*flux);
          const point = 4*(i + w*(j + h*k));
          energy[point]+=r*attenuation;
          energy[point+1]+=g*attenuation;
          energy[point+2]+=b*attenuation;
          energy[point+3]+=-dy*flux*attenuation/Math.sqrt(d2+.16);
        }
      }
    }
  }

  // Linear interpolation of square-root encoded values keeps dim tails smooth.
  // A stores the first vertical moment for normal-dependent reception.
  const bytes = new Uint8Array(energy.length);
  for (let i = 0; i < energy.length; i+=4) {
    if (!(energy[i]+energy[i+1]+energy[i+2])) { bytes[i+3]=128; continue; }
    for (let c = 0; c < 3; c++) {
      const linear = energy[i+c];
      bytes[i+c] = Math.round(255*Math.sqrt(linear/(linear+.74)));
    }
    const lum = .25*energy[i]+.68*energy[i+1]+.07*energy[i+2];
    bytes[i+3] = 128 + Math.round(126*energy[i+3]/Math.max(lum,.000001));
  }
  return { bytes, grid, emitters: sources.size };
}
