// The shared stage now includes real light channels over three pre-existing
// meshes. In earlier v1 exports those objects are neutral aluminium and glass.
// Derive the fallback emitters once; never light the same fitting twice.
const trim = { role: 1, radiance: [1.82,1.51,.982], spill: .45 };
const lens = { role: 2, radiance: [5.8,4.6,2.9], spill: 1.27 };

export function attachFixtures(meshes) {
  const active = new Set(meshes.filter(m => m.fx===11 && m.emission.some(v => v>0)).map(m => m.id));
  return meshes.map(m => {
    if (m.fx===0) {
      if (m.id===21 && m.label==='Architectural detail' && !active.has(4201)) return { ...m, fitting:trim };
      if (m.id===29 && m.label==='Weatherproof lens banks' && !active.has(4203)) return { ...m, fitting:lens };
    }
    if (m.fx===15 && active.has(4211)) return { ...m, hasLinkLights:true };
    return m;
  });
}
