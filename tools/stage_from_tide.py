"""Authoring bridge for an existing local island export.

The public reconstruction uses the frozen, authoring-tool-independent stage (see
prepare.py). Owners of the upstream .tide assets may re-run this bridge if needed.
Only the static, credited island and its surroundings are read; no avatar, audio,
marketplace assets, save files or user vehicles are needed.
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import shutil

import numpy as np
from PIL import Image

VERTEX = np.dtype([("p", "<3f"), ("n", "<3f"), ("uv", "<2f"), ("rgb", "4u1")])
ARCHIVES = ["Island", "Headlands", "Xiangzhou", "Seafront"]


def archive(path):
    with gzip.open(path, "rb") as f:
        def u32():
            return struct.unpack("<I", f.read(4))[0]
        if u32() != 0x54494445:
            raise ValueError(f"unknown file: {path}")
        count = u32()
        if not 0 < count <= 10000:
            raise ValueError("invalid item count")
        for _ in range(count):
            size = u32()
            if not 0 < size <= 100000:
                raise ValueError("bad material length")
            mat = json.loads(f.read(size))
            nv, ni = u32(), u32()
            if ni % 3 or not 0 < nv <= 4000000 or not 0 < ni <= 12000000:
                raise ValueError("bad mesh header")
            verts = np.frombuffer(f.read(36*nv), VERTEX).copy()
            faces = np.frombuffer(f.read(4*ni), "<u4").reshape(-1, 3)
            if len(verts) != nv or faces.size != ni or faces.max() >= nv:
                raise ValueError("bad topology")
            # The source stores north-positive, left-handed coordinates.
            # Convert both attributes and orientation explicitly. The source
            # stores triangles whose cross product follows the stored normals.
            faces = np.ascontiguousarray(faces[:, [0, 2, 1]])
            verts["p"][:, 2] *= -1
            verts["n"][:, 2] *= -1
            yield mat, verts, faces
        if f.read():
            raise ValueError("trailing bytes")


def bake_ambient(parts, samples):
    """Short-range ambient accessibility, deterministic in tangent space.

    Architectural creases, the interior of the foyers and the space beneath
    canopies should read even on renderers without screen-space occlusion.
    Remain conservative so engines can still layer their own indirect light.
    """
    from embreex.rtcore_scene import EmbreeScene
    from embreex.mesh_construction import TriangleMesh
    scene = EmbreeScene()
    geo = []
    for mat, v, faces in parts:
        if mat.get("opacity", 1) < 1 or mat.get("cutoff") or mat["fx"] in (11,14,17,25,33):
            continue
        geo.append(TriangleMesh(scene, np.ascontiguousarray(v["p"]), np.ascontiguousarray(faces, dtype="i4")))
    k = np.arange(samples, dtype="f") + .5
    a = 2.39996323*k
    rr = k/samples
    disk = np.stack((np.sqrt(rr)*np.cos(a), np.sqrt(rr)*np.sin(a), np.sqrt(1-rr)), axis=1)
    for mat, v, _ in parts:
        if mat["fx"] in (1,2,11,14,17,25,33) or mat.get("cutoff"):
            continue
        amount = .61 if mat["fx"] in (0,3,4,6,9,13,30) else .41
        for lo in range(0,len(v),18000):
            vv = v[lo:lo+18000]
            p, n = vv["p"], vv["n"]
            # Frisvad frame, right handed on either side of the equator.
            x,y,z=n.T
            sign = np.copysign(np.float32(1),z)
            c = -1/(sign+z)
            b = x*y*c
            u=np.column_stack((1+sign*x*x*c, sign*b, -sign*x))
            w=np.column_stack((b, sign+y*y*c, -y))
            basis=np.stack((u,w,n),axis=1)
            dirs = np.matmul(disk[None,:,:],basis).reshape(-1,3)
            origins=np.repeat(p+n*.044, samples, axis=0)
            dist=scene.run(origins,dirs,dists=np.full(len(origins), 6.0, dtype="f"),query="DISTANCE")
            occlusion = (np.clip(1-dist/6,0,1)**2).reshape(-1,samples).mean(1)
            vv["rgb"][:,:3]=np.rint(vv["rgb"][:,:3]*np.sqrt(1-amount*occlusion[:,None]))
    print(f"Ambient pass: {samples} rays per vertex, {len(geo)} opaque occluders",flush=True)


def emitted(m):
    fx, key = m["fx"], m["id"]
    if key in (6,16): return [3.6,.22,.04]
    if key in (85,86,191,212,223,252): return [1.65,1.07,.55]
    if key in (188,192,196,198,208,209,211): return [.155,.086,.042]
    if key in (45,46,66,67,87,90,91,112,216): return [.51,.38,.235]
    if key in (190,232): return [.07,.045,.023]
    if fx in (11,17,58,59,60):
        color=np.frombuffer(bytes.fromhex(m.get("tint","ffffff")),np.uint8)/255.
        return np.round((1.76 if fx==17 else 2.2)*color**2.2,4).tolist()
    return {3:[.19,.103,.058],4:[.29,.165,.078],13:[.07,.071,.078],
            15:[.18,.12,.071],22:[.12,.09,.055],29:[.34,.22,.128],30:[.018,.015,.012],
            33:[.235,.144,.084]}.get(fx,[0,0,0])


def fine(mat, v):
    # Hills have low saturation on the coast, darker vegetation higher inland.
    p=v["p"]
    if mat["fx"]==20:
        wind = .5*np.sin(.018*p[:,0]+.04*p[:,2]) + .5*np.sin(.047*p[:,0]-.024*p[:,2])
        weight = np.clip((p[:,1]-2)/36,0,1)*.82
        col = np.array([65.,83.,74.]) + (wind + (v["n"][:,1]-1)*2)[:,None]*9
        v["rgb"][:,:3] = np.rint(v["rgb"][:,:3]*(1-weight[:,None])+col*weight[:,None])
    # Island planters were moved in the drivable build. Carry that repair over.
    if 280 <= mat["id"] <= 288:
        mask=(p[:,0]-123.94)**2+(p[:,2]-409.11)**2<26
        p[mask,0]+=4.15
    lens=np.linalg.norm(v["n"],axis=1)
    v["n"][lens<.01] = (0,1,0)
    v["n"][lens>=.01] /= lens[lens>=.01,None]


def surface(m, art, root):
    fx, key = m["fx"], m["id"]
    tint = m.get("tint","ffffff")
    ground = {5:"grass_ground",16:"grass_ground",6:"concrete_pavement",7:"clean_asphalt",8:"rock_face"}
    stock=ground.get(fx)
    rel=""
    if stock:
        if key in (20,44): stock="brushed_concrete"
        if key in (129,133): stock="concrete_pavement_02"
        rel=f"textures/{stock}.jpg"
        src=art/(stock+"_diff_2k.jpg")
        if not (root/rel).exists():
            with Image.open(src) as im:
                im.convert("RGB").save(root/rel,quality=89,subsampling=0,optimize=True)
        if fx in (5,16): tint="a9d298"
        elif fx==6: tint="f5f6f6"
        elif fx==8: tint="fffefe"
    elif m.get("tex"):
        name=m["tex"]
        if not name.isascii() or not name.replace("_","").isalnum() or not name.startswith(("City_","Atlas_")):
            raise ValueError(name)
        src=art/(name+".png")
        if name.startswith("City_") or fx==9:
            rel=f"textures/{name}.jpg"
            if not (root/rel).exists():
                with Image.open(src) as im:
                    im.thumbnail((1536,1536),Image.Resampling.LANCZOS)
                    im.convert("RGB").save(root/rel,quality=92,subsampling=0,optimize=True)
        else:
            rel=f"textures/{name}.png"
            if not (root/rel).exists(): shutil.copyfile(src,root/rel)
    return {"id":key,"label":m["label"],"fx":fx,
            "tint":tint,"metal":m.get("metal",0),"rough":m.get("rough",.68),
            "two":m.get("two",False) or m.get("cutoff",0)>0,
            "cast":not m.get("nocast",False) and m.get("opacity",1)>=.998,
            "opacity":m.get("opacity",1),"cutoff":m.get("cutoff",0),
            "map":rel,"repeat":bool(stock) or m.get("repeat",False),"emission":emitted(m)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bay",type=Path)
    parser.add_argument("stage",type=Path)
    parser.add_argument("--ao",type=int,default=36)
    a=parser.parse_args()
    (a.stage/"textures").mkdir(parents=True,exist_ok=True)
    data={"version":1,"data":"scene.bin","meshes":[]}
    with (a.stage/"scene.bin").open("wb") as out:
        for source in ARCHIVES:
            parts=list(archive(a.bay/(source+".tide")))
            for m,v,idx in parts: fine(m,v)
            if a.ao>0 and source=="Island": bake_ambient(parts,a.ao)
            for m,v,idx in parts:
                if m["id"]==235: continue  # No ad screen or private artwork.
                row=surface(m,a.bay/"Textures",a.stage)
                row.update(offset=out.tell(),vertices=len(v),indices=idx.size)
                data["meshes"].append(row)
                out.write(v.tobytes())
                out.write(idx.tobytes())
            print(source, out.tell(), flush=True)
    assert len({m["id"]for m in data["meshes"]})==len(data["meshes"])
    (a.stage/"scene.json").write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(len(data["meshes"]), "objects,", sum(m["indices"]//3 for m in data["meshes"]), "triangles")

if __name__=="__main__": main()
