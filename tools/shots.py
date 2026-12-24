"""Generate identical, time-addressable camera rails. Python 3, no dependencies."""
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FPS=30

# world sun bearing (clockwise from north), altitude, exposure, direct diffuse RGB,
# architectural lighting, air extinction in 1/m, linear horizon colour
LIGHTS = {
    "clouds": (144,47.86,1.30,[1.21,1.115,.995],0,.00031,[.62,.75,.91]),
    "gold":   (236,19.12,.66,[1.33,1.025,.724],0,.00034,[.73,.69,.645]),
    "west":   (289,6.02,.33,[1.21,.625,.254],.095,.0004,[.618,.455,.389]),
    "ember":  (297,2.37,.314,[.183,.099,.057],.775,.00038,[.19,.204,.259]),
    "ink":    (298,-5.1,.079,[.008,.009,.018],1,.00043,[.055,.066,.118])
}

# rails specify start and end, with optional control points. No stateful smoothing.
# Each control is [eye east,height,south, aim east,height,south, vertical FOV].
RAILS = [
    ("bay","ember",10,6.25,[
        [128,52,205, -26,28,13,40],
        [149,62,184, -27,29,14,39],
        [172,72,157, -25,30,9,38]]),
    ("plaza","clouds",7,3,[
        [33,2.26,138, -9,24,-1,54],
        [22,2.15,122, -8,26,-1,56],
        [8,2.08,108, -3,30,-3,59]]),
    ("coast","west",9,41,[
        [313,3.6,108, -14,24,-22,31],
        [297,4.9,80, -12,26,-22,30],
        [279,9.8,58, -8,29,-24,30]]),
    ("dusk","ink",9,72,[
        [58,43,175, -11,30,-19,43],
        [86,54,159, -10,31,-21,42],
        [113,67,137, -8,32,-23,40.5]]),
    ("skyline","clouds",8,23,[
        [251,157,83, -9,18,-35,45],
        [235,141,141, -13,19,-22,42],
        [199,126,195, -20,21,-10,39]]),
    ("sail","gold",6,18,[
        [-97,40,-103, 5,57,-52,46],
        [-108,50,-76, 10,57,-49,44],
        [-113,60,-48, 16,55,-36,42]]),
    ("steps","ember",6,51,[
        [26,2.05,129, -10,21,0,54],
        [20,2.2,119, -8,25,-3,56],
        [15,2.53,108, -6,30,-6,59]]),
    ("arc","gold",8,12,[
        [-276,57,136, 0,33,-20,34],
        [-238,49,194, 0,32,-26,33],
        [-198,39,236, 0,30,-32,33]]),
    ("crest","west",7,10,[
        [104,75,53, 6,55,-44,37],
        [81,86,70, 0,54,-42,38],
        [54,95,84, -5,51,-34,40]])
]


def blend(pts,t):
    while len(pts)>1:
        pts=[[a+(b-a)*t for a,b in zip(p,q)] for p,q in zip(pts,pts[1:])]
    return [round(x,6) for x in pts[0]]


def create():
    doc={"version":1,"width":1280,"height":720,"fps":FPS,"shots":[]}
    for name,key,seconds,clock,points in RAILS:
        az,el,gain,direct,dark,density,haze=LIGHTS[key]
        a,h=math.radians(az),math.radians(el)
        sun=[math.sin(a)*math.cos(h),math.sin(h),-math.cos(a)*math.cos(h)]
        shot=dict(id=name,sky="sky/"+key+".hdr",skyGain=gain,
                  sun=[round(x,8) for x in sun],sunColor=direct,night=dark,
                  fog=density,haze=haze,frames=[])
        count=round(FPS*seconds)
        for k in range(count):
            t=k/(count-1)
            # Preserve motion through editorial cuts, ease very gently near the ends.
            u=.81*t+.19*t*t*(3-2*t)
            p=blend(points,u)
            shot["frames"].append(dict(eye=p[:3],target=p[3:6],vfov=p[6],time=round(clock+k/FPS,6)))
        doc["shots"].append(shot)
    return doc


if __name__=="__main__":
    path=ROOT/"stage"/"shots.json"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes((json.dumps(create(),separators=(",",":"))+"\n").encode())
    print(f"{len(RAILS)} rails, {sum(x[2] for x in RAILS)} s at {FPS} fps")
