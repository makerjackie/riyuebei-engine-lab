// Two independent tileable fields of slopes, generated from a small bank of
// directional harmonics. The render samples them at different spatial scales
// and phase speeds. No random calls, image assets or wall-clock dependence.
export function slopeAtlas() {
  const size = 256;
  const total = size*size;
  const phase = new Float32Array(size);
  const slopes = new Float32Array(total*4);
  const pixels = new Uint8Array(total*4);
  let state = 385989;
  function rand() {
    state = (Math.imul(state,1664525)+1013904223) >>> 0;
    return state / 4294967296;
  }
  for (let i=0; i<size; i++) phase[i] = Math.cos(2*Math.PI*i/size);
  for (let channel=0; channel<4; channel+=2) {
    for (let i=0; i<52; i++) {
      const theta = (channel ? .87 : 2.53) + (rand()+rand()-1)*1.52;
      const n = 9 + 57*rand();
      const kx = Math.round(n*Math.cos(theta)), kz = Math.round(n*Math.sin(theta));
      const offset = Math.floor(rand()*size);
      const scale = (.63+rand()*.83)/Math.hypot(kx,kz);
      for (let z=0; z<size; z++) {
        let t = offset+kz*z;
        let j = z*size*4+channel;
        for (let x=0; x<size; x++,j+=4,t+=kx) {
          const value = scale*phase[t&255];
          slopes[j]+=kx*value;
          slopes[j+1]+=kz*value;
        }
      }
    }
    let variance = 0;
    for (let i=channel; i<slopes.length; i+=4) {
      variance += slopes[i]*slopes[i] + slopes[i+1]*slopes[i+1];
    }
    // Vector RMS in the decoded [-1,1] range is approximately .34.
    const scale = 43.5/Math.sqrt(variance/total);
    for (let i=channel; i<slopes.length; i+=4) {
      pixels[i] = Math.round(Math.max(0, Math.min(255,127.5+slopes[i]*scale)));
      pixels[i+1] = Math.round(Math.max(0, Math.min(255,127.5+slopes[i+1]*scale)));
    }
  }
  return { pixels,size };
}
