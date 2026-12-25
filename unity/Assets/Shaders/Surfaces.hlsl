#ifndef BAY_SURFACES
#define BAY_SURFACES

struct Finish
{
    float3 albedo;
    float3 light;
    float3 normal;
    float rough;
    float metal;
    float alpha;
    float enclosure;
    float glass;
    float leaf;
};

// A periodic line of physical half-width 'radius'. Integrate over one
// pixel, then converge to area coverage when several periods fit inside it.
float Joint(float t, float radius)
{
    float size = max(.0002, fwidth(t));
    float d = abs(frac(t + .5) - .5);
    float a = saturate((radius - d) / size + .5);
    float b = saturate((-radius - d) / size + .5);
    return lerp(a - b, radius * 2.0, smoothstep(.42, 1.25, size));
}

float Pore(float2 p)
{
    const float radius = .226;
    float2 tile = p / .054;
    float2 footprint = fwidth(tile);
    float width = max(.008, max(footprint.x, footprint.y));
    float d = length(frac(tile) - .5);
    float hole = 1 - smoothstep(radius - width * .48, radius + width * .48, d);
    return lerp(hole, PI * radius * radius, smoothstep(.22, .93, width));
}

float3 Relief(float3 p, float3 n, float bump)
{
    float3 x = ddx(p), y = ddy(p);
    float3 a = cross(y, n), b = cross(n, x);
    float det = dot(x, a);
    float3 gradient = ddx(bump) * a + ddy(bump) * b;
    return normalize(n - sign(det) * gradient / max(1e-7, abs(det)));
}

void Aluminium(inout Finish f, float3 p, float2 sheet, bool sun)
{
    float2 local = float2(sheet.x, abs(sheet.y));
    float r = length(local);
    float radius = sun ? 49.5 : 32.4;
    float2 q = float2(atan2(local.x, max(local.y, 1e-5)) * 43.2, r / 1.16);
    float panel = Hash21(floor(q));
    float cellWeight = 1 - smoothstep(.44, 1.55, max(fwidth(q.x), fwidth(q.y)));
    float variation = (panel - .5) * cellWeight;
    float rail = Joint(q.x, .009) + Joint(q.y, .0125);
    float supportA = Joint(q.x * .47 + q.y * .342, .042);
    float supportB = Joint(q.x * .47 - q.y * .342, .042);
    float truss = saturate((supportA + supportB) * .97);
    float recess = Pore(local);
    float seam = sheet.y < 0 ? 1 : 0;
    float edge = smoothstep(.89, 1.015, r / radius);
    float facing = saturate(1.0 - rail * .617 - seam * .213);
    // Ceramic powder coat, dark perforations and folded edge strips.
    f.albedo *= (.963 + variation * .144) * facing * (1 - .958 * recess);
    f.albedo *= 1 - .255 * truss;
    f.rough = clamp(f.rough + variation * .138 + rail * .12 - seam * .13, .18, .57);
    f.metal = saturate(f.metal + .26 * seam + edge * .07);
    f.enclosure *= .986 - .055 * edge;
    float3 basis = normalize(cross(abs(f.normal.y) < .99 ? float3(0, 1, 0) : float3(0, 0, 1), f.normal));
    float bend = .007 * variation + .00125 * sin(q.y * 3.1416) * cellWeight;
    f.normal = normalize(f.normal + basis * bend);

    // Light rises from the base of each screen. Behind the perforations
    // the triangular support carries a deeper, broader shadow than joints.
    float height = saturate((p.y - 8.32) / (sun ? 81.68 : 51.68));
    float pool = exp(-height * 4.154);
    float banks = .5 + .5 * cos(.871 * local.x + .0014 * local.y * local.y);
    float curtain = .892 + .108 * smoothstep(.02, .92, banks);
    float3 cool = float3(.032, .054, .103);
    float3 warm = lerp(float3(1.0, .752, .612), float3(.976, .89, .784), _Evening);
    float3 radiance = cool + warm * (1.32 * pool + .132 * (1 - height));
    float braces = 1 - (.631 + .211 * height) * truss;
    float holes = .797 + .865 * recess;
    float glow = braces * holes * (.407 + .593 * facing) * (.985 + variation * .151);
    f.light += max(.0, radiance * glow * curtain) * pow(saturate(_Evening), .72);
}

float3 OfficeWindows(float3 p, float3 n, float2 uv)
{
    float2 tiles = uv * 6.0;
    float2 w = frac(tiles) - .5;
    float2 distanceToEdge = abs(w);
    float2 footprint = max(.002, fwidth(tiles));
    float2 edge = saturate((float2(.343, .327) - distanceToEdge) / footprint + .5);
    float seed = floor(dot(n.xz, p.xz) * .17 + .13);
    float2 id = floor(tiles) + float2(seed, seed * .719);
    float2 adjacent = floor(tiles / float2(2,1)) + float2(seed, seed * .719);
    float window = step(.73, Hash21(adjacent));
    float temperature = Hash21(id + 141.26);
    float3 light = lerp(float3(1, .683, .327), float3(.659, .817, 1), step(.593, temperature));
    // Neighbouring offices on a floor share a lighting circuit. Leave
    // the 27 percent occupancy intact, but only a few desks burn brightly.
    float power = Hash21(id - 17.42);
    float circuit = .31 + .93 * Hash21(float2(seed, floor(tiles.y)));
    float brightness = (.035 + .297 * pow(power, 3.1) + .165 * pow(power, 8)) * circuit;
    float3 grid = light * brightness * edge.x * edge.y * window;
    float3 distant = float3(.86, .736, .599) * (.117 * .27 * .686 * .654);
    float spread = max(footprint.x, footprint.y);
    return _Evening * lerp(grid, distant, smoothstep(.235, 1.05, spread)) * saturate(1.0 - abs(n.y));
}

void Detail(inout Finish f, float3 p, float2 uv, int fx, bool painted)
{
    if (fx == 1 || fx == 2)
    {
        Aluminium(f, p, uv, fx == 1);
    }
    else if (fx == 3 || fx == 4)
    {
        float3 amber = float3(1, .741, .46);
        float height = max(0, p.y - 8.32);
        if (fx == 4)
        {
            // Louvres and balcony slabs occlude the uplight behind the glass.
            float level = height / 4.22;
            float rail = Joint(level, .070);
            float fin = Joint(uv.x, .044);
            float row = .64 + .36 * Hash21(float2(floor(level), floor(uv.x / 3.0)));
            float lining = (1 - .73 * rail) * (1 - .52 * fin) * row;
            float source = exp(-height * .033);
            f.light *= lining;
            f.light += _Evening * amber * ((.281 + .421 * source) * lining);
        }
        else
            f.light += _Evening * amber * (.042 + .049 * exp(-height * .062));
    }
    else if (fx == 5 || fx == 16)
    {
        float turf = ValueNoise(p.xz * 1.18) * .34 + ValueNoise(p.xz * .146) * .66;
        f.albedo *= lerp(float3(.848, .872, .779), float3(1.07, 1.052, .985), turf);
        f.rough = max(.73, f.rough);
    }
    else if (fx == 6 || fx == 7 || fx == 10)
    {
        float2 planar = abs(f.normal.y) > .615 ? p.xz :
                        abs(f.normal.x) > .65 ? p.zy : p.xy;
        float medium = ValueNoise(planar * .69);
        float close = 1 - smoothstep(.056, .192, length(fwidth(planar)));
        float grain = (ValueNoise(planar * 36) - .5) * close;
        float aggregate = (ValueNoise(planar * 8.3) - .5) * .038;
        float relief = grain * .0018 + aggregate * .006;
        if (fx == 6 && (!painted || (abs(p.y) < .09 && f.normal.y > .93)))
        {
            float2 slab = planar / float2(1.278, .716);
            float size = max(fwidth(slab.x), fwidth(slab.y));
            float crack = Joint(slab.x, .0042) + Joint(slab.y, .0056);
            float shade = (Hash21(floor(slab)) - .5) * (1 - smoothstep(.46, 1.4, size));
            f.albedo *= (.911 + .168 * shade) * (1 - .517 * crack);
            relief -= crack * .003;
        }
        f.albedo *= 1.0 + aggregate + grain * (fx == 7 ? .28 : .11) + (medium - .5) * .08;
        f.rough = clamp(f.rough + (medium - .5) * .10 + grain * .11, .215, .98);
        f.normal = Relief(p, f.normal, relief);
    }
    else if (fx == 8)
    {
        float2 face = p.xz + p.y * float2(.37, .72);
        float mottling = .37 * ValueNoise(face * 7.1) + .63 * ValueNoise(face * 1.3);
        float damp = 1 - smoothstep(.06, .93, p.y - _WaterLevel + mottling * .27);
        f.albedo *= (.873 + mottling * .19) * (1 - .372 * damp);
        f.rough = lerp(f.rough, .319, damp);
        f.normal = Relief(p, f.normal, mottling * .029);
    }
    else if (fx == 9)
    {
        float2 grainUV = (abs(f.normal.y) > .58 ? p.xz : p.xy) * float2(1.8, 37);
        float grain = (ValueNoise(grainUV) - .5) * (1 - smoothstep(1, 4, length(fwidth(grainUV))));
        f.albedo *= 1.0 + .188 * grain;
        f.rough = saturate(f.rough + grain * .069);
    }
    else if (fx == 12 || fx == 24)
    {
        f.leaf = 1.0;
        f.albedo *= .966 + .052 * ValueNoise(p.xz + p.y);
        f.rough = max(.615, f.rough);
    }
    else if (fx == 13)
    {
        f.albedo *= 1 - .12 * Joint((p.x - p.z) / .57, .021);
    }
    else if (fx == 20)
    {
        // Rounded, wooded folds on the actual terrain. Screen-space noise
        // would move against the ridge during the orbit.
        float2 slope = p.xz * .013 + p.y * float2(.009, -.003);
        float grove = ValueNoise(slope) + .52 * ValueNoise(slope * 3.17);
        float relief = smoothstep(5, 105, p.y) * (grove - .76);
        f.albedo *= 1 + .29 * relief;
        f.rough = max(.83, f.rough);
    }
    else if (fx == 18)
    {
        f.light += OfficeWindows(p, f.normal, uv);
    }
    else if (fx == 15 || fx == 22 || fx == 33)
    {
        f.glass = 1;
        f.rough = clamp(f.rough, .073, .276);
        f.albedo *= .68;
        f.metal = min(.32, f.metal);
        if (fx == 15)
        {
            float lanes = 1 - Joint(uv.x / 4.2, .034);
            float ribs = 1 - Joint(uv.y / 1.46, .026);
            f.glass = .31;
            f.metal = .114;
            f.rough = .34;
            f.light *= (.47 + .51 * lanes * ribs);
        }
        else if (fx == 33)
        {
            float bay = dot(p.xz, float2(f.normal.z, -f.normal.x)) * .25;
            float group = Hash21(float2(floor(bay), floor(p.y * .215)));
            float ledge = exp(-abs(p.y - 3.38) * 2.2);
            f.light *= (.76 + .81 * group + .55 * ledge);
        }
    }
}
#endif
