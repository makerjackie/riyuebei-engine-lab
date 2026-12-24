// Low-frequency sky visibility in the building volume. Each XZ column holds
// one occupancy bit per metre-scale vertical cell. A bit shift traces an
// entire column of probes concurrently. No dependence on a particular camera.
export const siteGrid = {
  size: [224,26,224], origin: [-224,-4,-240], pitch: 2,
};

export function buffers(layout, data) {
  const { offset, vertices, indices } = layout;
  return [
    new Float32Array(data, offset, vertices*9),
    new Uint32Array(data, offset + vertices*36, indices),
  ];
}

// Project the dominant axis at cell centres, recording height in one bit.
// For the local-light blockers we request only horizontal decks. For the sky
// field walls and roof edges are just as important as horizontal surfaces.
export function surfaceMask(list, data, grid, decksOnly) {
  const { size:[w,h,d], origin:[ox,oy,oz], pitch } = grid;
  if (h>31 || h<1) throw new RangeError('Expected between 1 and 31 height cells');
  const mask = new Uint32Array(w*d);
  function draw(u,v,t, au,av,at, bu,bv,bt, maxU,maxV,maxT,axis) {
    const det = au*bv-av*bu;
    if (Math.abs(det)<.15 || Math.max(t,t+at,t+bt)<0 || Math.min(t,t+at,t+bt)>=maxT) return;
    const u0 = Math.max(0, Math.ceil(u+Math.min(au,bu,0)));
    const u1 = Math.min(maxU-1,Math.floor(u+Math.max(au,bu,0)));
    const v0 = Math.max(0, Math.ceil(v+Math.min(av,bv,0)));
    const v1 = Math.min(maxV-1,Math.floor(v+Math.max(av,bv,0)));
    for (let j=v0; j<=v1; j++) {
      for (let i=u0; i<=u1; i++) {
        const a = ((i-u)*bv-(j-v)*bu)/det;
        const b = (au*(j-v)-av*(i-u))/det;
        if (a<0 || b<0 || a+b>1) continue;
        const cell = Math.floor(t+a*at+b*bt);
        if (cell<0 || cell>=maxT) continue;
        if (axis === 1) mask[j*w+i] |= 1<<cell;
        else if (axis === 0) mask[i*w+cell] |= 1<<j;
        else mask[cell*w+i] |= 1<<j;
      }
    }
  }
  for (const mesh of list) {
    if (mesh.opacity < .99) continue;
    if (decksOnly) {
      if (![6,7,9,16].includes(mesh.fx)) continue;
    } else if (!mesh.cast || mesh.cutoff>0 || [8,11,12,14,17,18,19,20,24,60].includes(mesh.fx)) {
      continue;
    }
    const [p,ix] = buffers(mesh,data);
    for (let k=0; k<ix.length; k+=3) {
      const i=ix[k]*9, j=ix[k+1]*9, l=ix[k+2]*9;
      const x=(p[i]-ox)/pitch, y=(p[i+1]-oy)/pitch, z=(p[i+2]-oz)/pitch;
      const ax=(p[j]-p[i])/pitch, ay=(p[j+1]-p[i+1])/pitch, az=(p[j+2]-p[i+2])/pitch;
      const bx=(p[l]-p[i])/pitch, by=(p[l+1]-p[i+1])/pitch, bz=(p[l+2]-p[i+2])/pitch;
      const nx=Math.abs(ay*bz-az*by), ny=Math.abs(az*bx-ax*bz), nz=Math.abs(ax*by-ay*bx);
      if (decksOnly || (ny>=nx && ny>=nz)) draw(x-.5,z-.5,y, ax,az,ay, bx,bz,by, w,d,h,1);
      else if (nx>=nz) draw(z-.5,y-.5,x, az,ay,ax, bz,by,bx, d,h,w,0);
      else draw(x-.5,y-.5,z, ax,ay,az, bx,by,bz, w,h,d,2);
    }
  }
  return mask;
}

export function skyField(list, data, grid = siteGrid) {
  const { size:[w,h,d] } = grid;
  const occupied = surfaceMask(list,data,grid,false);
  const bytes = new Uint8Array(w*h*d*4);
  // Four sectors (+X, -X, +Z, -Z), three azimuths per sector and three
  // elevations per azimuth. Each channel holds nine contributions of 28.
  for (const [index,cardinal] of [0,180,90,270].entries()) {
    for (const angle of [-30,0,30]) {
      const theta = (cardinal+angle)*Math.PI/180;
      for (const slope of [.37,1,2.61]) {
        const len = Math.hypot(1,slope);
        const dx = Math.cos(theta)/len, dz = Math.sin(theta)/len;
        const offsets = [];
        let prior = -1;
        for (let i=1; i<=16; i++) {
          const x=Math.round(i*dx), y=Math.max(1,Math.round(i*slope/len)), z=Math.round(i*dz);
          const key=(x+16) + 33*((z+16) + 33*y);
          if (key!==prior) offsets.push({ x,y,z, delta:x+z*w });
          prior=key;
        }
        const hits = new Uint32Array(w*d);
        for (const {x,y,z,delta} of offsets) {
          const z0=Math.max(0,-z), z1=Math.min(d,d-z);
          const x0=Math.max(0,-x), x1=Math.min(w,w-x);
          for (let row=z0; row<z1; row++) {
            for (let col=row*w+x0, end=row*w+x1; col<end; col++) {
              hits[col] |= occupied[col+delta] >>> y;
            }
          }
        }
        for (let z=0; z<d; z++) {
          for (let x=0; x<w; x++) {
            let bits = hits[z*w+x];
            while (bits) {
              const y = 31-Math.clz32(bits & -bits);
              bytes[4*(x+w*(y+z*h))+index]+=28;
              bits &= bits-1;
            }
          }
        }
      }
    }
  }
  return { bytes, grid };
}
