enum SlimeShader {
    static let source = """
    #include <metal_stdlib>
    using namespace metal;

    struct Slime {
        float4 frame;
        float4 body;
        float4 left;
        float4 right;
        float4 look;
        float4 eyes;
        float4 brows;
        float4 mouth;
        float4 skin;
        float4 tint;
        float4 dye;
    };

    struct Flat { float4 position [[position]]; float2 uv; };

    vertex Flat slime_vertex(uint id [[vertex_id]]) {
        float2 p = float2((id << 1) & 2, id & 2);
        Flat out;
        out.position = float4(p * 2.0 - 1.0, 0.0, 1.0);
        out.uv = p * 2.0 - 1.0;
        return out;
    }

    static float hash(float2 p) { return fract(sin(dot(p, float2(127.1, 311.7))) * 43758.5453); }
    static float2 hash2(float2 p) { return float2(hash(p), hash(p + 17.3)); }
    static float2 turn(float2 p, float a) { float c = cos(a), s = sin(a); return float2(c * p.x - s * p.y, s * p.x + c * p.y); }

    static float smin(float a, float b, float k) {
        float h = max(k - abs(a - b), 0.0) / k;
        return min(a, b) - h * h * h * k / 6.0;
    }

    static float egg(float3 p, float3 r) {
        float a = length(p / r), b = length(p / (r * r));
        return a * (a - 1.0) / max(b, 1e-4);
    }

    static float limb(float3 p, float3 a, float3 b, float ra, float rb) {
        float3 pa = p - a, ba = b - a;
        float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
        return length(pa - ba * h) - mix(ra, rb, h * h);
    }

    static float arm(float3 q, float4 hand, float side) {
        float3 shoulder = float3(side * 0.60, -0.16, 0.20);
        float3 palm = float3(hand.x * side, hand.y, hand.z);
        float3 along = normalize(palm - shoulder + 1e-4);
        float d = limb(q, shoulder, palm, 0.17, 0.125);
        d = smin(d, length(q - palm) - mix(0.185, 0.155, hand.w), 0.11);
        if (hand.w > 0.02) {
            float3 across = normalize(cross(along, float3(0.0, 0.0, 1.0)));
            for (int i = 0; i < 4; i++) {
                float spread = (float(i) - 1.5) * 0.62;
                float3 way = normalize(along * cos(spread) + across * sin(spread));
                d = smin(d, length(q - palm - way * 0.195 * hand.w) - 0.064, 0.07);
            }
        }
        return d;
    }

    static float3 settle(float3 p, constant Slime &s) {
        float3 q = p;
        q.y -= s.body.w;
        q.x -= s.body.y * (q.y + 0.72) * 0.42;
        q.x += sin(q.y * 4.6 + s.frame.z * 3.4) * 0.018 * s.frame.w;
        q.xz = turn(q.xz, s.look.x * 0.55);
        return q;
    }

    static float shape(float3 p, constant Slime &s) {
        float3 q = settle(p, s);
        float flat = s.body.x, melt = s.body.z, t = s.frame.z;
        float breathe = 0.012 * sin(t * 1.7);
        float3 r = float3(0.76 * (1.0 + flat * 0.24), 0.70 * (1.0 - flat * 0.42) + breathe, 0.70 * (1.0 + flat * 0.16));
        float base = -0.70 + r.y;
        float d = egg(q - float3(0.0, base, 0.0), r);
        d = smin(d, egg(q - float3(0.0, -0.49, 0.02), float3(0.80 + melt * 0.22, 0.29, 0.70)), 0.30);
        float around = atan2(q.z, q.x);
        float ripple = 0.055 * sin(around * 5.0 + 0.6) + 0.035 * sin(around * 3.0 - t * 0.5) + 0.02 * sin(around * 9.0);
        d = smin(d, egg(q - float3(0.0, -0.70, 0.03), float3(0.86 + melt * 0.26 + ripple, 0.115, 0.72 + ripple)), 0.15);
        d = max(d, -(q.y + 0.775));

        float sway = 0.05 * sin(t * 1.9) + s.body.y * 0.12;
        float top = base + r.y;
        float3 a = float3(-0.02, top - 0.10, 0.0), b = float3(-0.04, top + 0.40, 0.02), c = float3(0.40 + sway, top + 0.34, 0.04), e = float3(0.36 + sway * 1.3, top + 0.06, 0.05);
        for (int i = 0; i < 9; i++) {
            float k = float(i) / 8.0, m = 1.0 - k;
            float3 at = a * m * m * m + b * 3.0 * m * m * k + c * 3.0 * m * k * k + e * k * k * k;
            float size = mix(0.225, 0.062, pow(k, 0.85));
            d = smin(d, length(q - at) - size, mix(0.20, 0.10, k));
        }
        d = smin(d, arm(q, s.left, -1.0), 0.11);
        d = smin(d, arm(q, s.right, 1.0), 0.11);
        return d;
    }

    static float3 normal(float3 p, constant Slime &s) {
        float2 e = float2(0.0035, -0.0035);
        return normalize(e.xyy * shape(p + e.xyy, s) + e.yyx * shape(p + e.yyx, s) + e.yxy * shape(p + e.yxy, s) + e.xxx * shape(p + e.xxx, s));
    }

    static float oval(float2 p, float2 r) { float a = length(p / r); return (a - 1.0) * min(r.x, r.y); }
    static float ink(float d, float aa) { return 1.0 - smoothstep(-aa, aa, d); }
    static void lay(thread float4 &under, float3 colour, float a) {
        a = clamp(a, 0.0, 1.0);
        under = float4(mix(under.rgb, colour, a), under.a + a * (1.0 - under.a));
    }
    static float stroke(float2 p, float2 a, float2 b) {
        float2 pa = p - a, ba = b - a;
        return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0));
    }

    static void eye(thread float4 &f, float2 e, float open, float style, float side, float2 gaze, float sparkle, float brow, float aa) {
        const float3 navy = float3(0.05, 0.08, 0.27);
        if (style > 2.5) {
            float2 x = float2(e.x * side, e.y);
            float d = min(stroke(x, float2(0.085, 0.072), float2(-0.062, 0.0)), stroke(x, float2(-0.062, 0.0), float2(0.085, -0.072)));
            lay(f, navy, ink(d - 0.0155, aa));
            return;
        }
        if (style > 0.5) {
            float way = style > 1.5 ? -1.0 : 1.0;
            float x = clamp(e.x, -0.118, 0.118);
            float2 on = float2(x, way * (0.052 - 6.2 * x * x));
            float d = length((e - on) * float2(1.0, 0.72));
            lay(f, navy, ink(d - mix(0.018, 0.008, abs(x) / 0.118), aa));
            return;
        }
        float2 r = float2(0.140, 0.190);
        float cut = mix(-r.y, r.y * 1.08, open) - e.x * e.x * 2.0 + e.x * side * brow * 0.44;
        float lid = e.y - cut;
        float white = max(oval(e, r), lid);
        lay(f, mix(float3(0.80, 0.90, 1.0), float3(1.0), smoothstep(0.16, 0.02, e.y)), ink(white, aa));
        float2 i = e - gaze * float2(0.030, 0.034) - float2(-side * 0.006, -0.004);
        float inside = ink(max(oval(i, float2(0.112, 0.163)), max(lid, oval(e, r))), aa);
        float3 iris = mix(float3(0.20, 0.66, 1.0), float3(0.05, 0.13, 0.52), smoothstep(-0.12, 0.07, i.y));
        iris = mix(iris, float3(0.05, 0.10, 0.40), smoothstep(0.72, 1.0, length(i / float2(0.112, 0.163))) * 0.85);
        iris = mix(iris, float3(0.02, 0.04, 0.17), ink(oval(i - float2(0.0, 0.014), float2(0.052, 0.082)), aa * 2.0));
        iris = mix(iris, float3(0.62, 0.95, 1.0), ink(oval(i + float2(0.0, 0.104), float2(0.062, 0.032)), 0.018) * 0.85);
        lay(f, iris, inside);
        float glint = ink(oval(i - float2(-0.040, 0.066), float2(0.042, 0.050)), aa);
        glint = max(glint, ink(length(i - float2(0.046, -0.054)) - 0.019, aa));
        glint = max(glint, ink(length(i - float2(0.046, 0.030)) - 0.008, aa) * 0.8);
        if (sparkle > 0.01) {
            float2 k = abs(i - float2(0.0, 0.005));
            float star = pow(k.x, 0.55) + pow(k.y, 0.55) - 0.40 * sparkle;
            lay(f, float3(1.0, 0.97, 0.80), ink(star, 0.03) * inside);
        }
        lay(f, float3(1.0), glint * inside);
        float edge = abs(max(oval(e, r), lid));
        float thick = mix(0.004, 0.020, smoothstep(-0.03, 0.11, e.y + (r.y - cut) * 0.5));
        lay(f, navy, ink(edge - thick, aa) * step(-0.05, e.y - cut + r.y));
        float2 lash = float2(e.x * side - 0.126, e.y - min(cut, r.y * 0.62));
        lay(f, navy, ink(stroke(lash, float2(-0.015, 0.012), float2(0.036, 0.038)) - mix(0.012, 0.003, smoothstep(-0.01, 0.036, lash.x)), aa) * smoothstep(0.2, 0.6, open));
    }

    static float4 face(float3 q, constant Slime &s, float aa) {
        float4 f = float4(0.0);
        const float3 navy = float3(0.05, 0.08, 0.27);
        float2 p = float2(q.x - s.look.y * 0.02, q.y - s.look.y * 0.06 + 0.02 + s.body.x * 0.16);
        for (int i = 0; i < 2; i++) {
            float side = i == 0 ? -1.0 : 1.0;
            float2 cheek = p - float2(side * 0.415, -0.085);
            float warm = exp(-(cheek.x * cheek.x / 0.0125 + cheek.y * cheek.y / 0.0052));
            lay(f, float3(1.0, 0.45, 0.56), warm * s.skin.x * 0.78);
            for (int k = -1; k <= 1; k++) {
                float2 m = cheek - float2(float(k) * 0.038, 0.0);
                lay(f, float3(0.98, 0.30, 0.42), ink(stroke(m, float2(-0.010, -0.018), float2(0.010, 0.018)) - 0.0042, aa) * s.skin.x * 0.7);
            }
            float open = i == 0 ? s.eyes.x : s.eyes.y;
            float style = i == 0 ? s.eyes.z : s.eyes.w;
            float2 e = p - float2(side * 0.275, 0.085);
            eye(f, e, open, style, side, s.look.zw, s.brows.w, s.brows.y, aa);
            float2 b = e - float2(side * 0.012, 0.238 + s.brows.x * 0.05);
            float slope = s.brows.y * 0.55 * side;
            b.y -= b.x * slope - b.x * b.x * 1.9;
            lay(f, navy, ink(abs(b.y) - 0.0095 * smoothstep(0.082, 0.02, abs(b.x)), aa) * step(abs(b.x), 0.082) * s.brows.z);
            if (s.skin.y > 0.01) {
                float run = fract(s.frame.z * 0.42 + float(i) * 0.37);
                float2 drop = p - float2(side * 0.300, -0.095 - run * 0.20);
                float w = 0.026 * (1.0 - smoothstep(-0.01, 0.045, drop.y));
                float tear = max(oval(drop, float2(max(w, 0.004), 0.040)), -1.0);
                lay(f, float3(0.86, 0.97, 1.0), ink(tear, aa) * s.skin.y * smoothstep(1.0, 0.75, run));
                lay(f, float3(0.86, 0.97, 1.0), ink(oval(p - float2(side * 0.262, -0.062), float2(0.082, 0.016)), aa * 2.0) * s.skin.y * 0.8);
            }
        }
        float2 m = p - float2(0.0, -0.118);
        float w = 0.045 + 0.085 * s.mouth.y, open = s.mouth.x;
        if (s.mouth.w > 0.5) {
            float d = oval(m + float2(0.0, 0.03), float2(0.030 + 0.030 * open, 0.030 + 0.065 * open));
            lay(f, navy, ink(d - 0.008, aa));
            lay(f, float3(0.56, 0.10, 0.20), ink(d, aa));
            lay(f, float3(1.0, 0.48, 0.52), ink(max(d + 0.004, oval(m + float2(0.0, 0.045 + 0.062 * open), float2(0.040, 0.035))), aa));
        } else if (open > 0.06) {
            float way = s.mouth.z < 0.0 ? -1.0 : 1.0;
            float2 n = float2(m.x, m.y * way + (way < 0.0 ? 0.075 * open : 0.0));
            float x = clamp(abs(n.x) / w, 0.0, 1.0);
            float upper = 0.010 * cos(x * 6.28) - 0.004 + 0.020 * x * x;
            float lower = -open * 0.165 * sqrt(max(1.0 - x * x * x, 0.0));
            float d = max(max(n.y - upper, lower - n.y), abs(n.x) - w) * 0.8;
            lay(f, navy, ink(d - 0.0095, aa));
            lay(f, float3(0.55, 0.08, 0.17), ink(d, aa));
            float tongue = oval(n - float2(0.0, -open * 0.150), float2(w * 0.68, open * 0.078));
            lay(f, float3(1.0, 0.50, 0.53), ink(max(tongue, d + 0.002), aa));
        } else {
            float x = clamp(m.x, -w, w);
            float cat = smoothstep(0.55, 0.9, s.mouth.z);
            float line = mix(s.mouth.z * (3.2 * x * x - 0.012), -0.024 * abs(sin(x / w * 3.1416)) + 0.010, cat);
            float d = length((m - float2(x, line)) * float2(1.0, 0.85));
            lay(f, navy, ink(d - mix(0.0095, 0.0055, abs(x) / w), aa));
        }
        return f;
    }

    static float2 cells(float2 p) {
        float2 g = floor(p), f = fract(p);
        float best = 9.0, second = 9.0, id = 0.0;
        for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
            float2 o = float2(x, y), h = hash2(g + o);
            float d = length(o + 0.15 + 0.7 * h - f);
            if (d < best) { second = best; best = d; id = hash(g + o + 3.7); } else if (d < second) { second = d; }
        }
        return float2(id, second - best);
    }

    fragment float4 slime_fragment(Flat in [[stage_in]], constant Slime &s [[buffer(0)]]) {
        float2 uv = in.uv * 1.46 + float2(0.0, 0.16);
        float pixel = 2.92 / s.frame.y;
        float t = s.frame.z;
        float3 eyeAt = float3(0.0, 0.72, 5.2);
        float3 to = normalize(float3(uv, 0.0) - eyeAt);
        float travel = 3.7, near = 9.0;
        float3 closest = float3(0.0), p = eyeAt;
        bool hit = false;
        for (int i = 0; i < 60; i++) {
            p = eyeAt + to * travel;
            float d = shape(p, s);
            if (d < near) { near = d; closest = p; }
            if (d < 0.0012) { hit = true; break; }
            travel += d * 0.88;
            if (travel > 7.0) break;
        }
        float cover = hit ? 1.0 : 1.0 - smoothstep(0.0, pixel * 1.3, near);

        float2 floorAt = (uv - float2(0.02, -0.80)) / float2(1.02 + s.body.z * 0.2, 0.115);
        float lift = clamp(s.body.w * 2.2, 0.0, 0.8);
        float under = exp(-dot(floorAt, floorAt) * 1.5) * (1.0 - lift);
        float caustic = exp(-pow(length(floorAt * float2(1.25, 1.0) - float2(0.0, 0.2)), 2.0) * 2.6) * (1.0 - lift);
        float4 ground = float4(float3(0.05, 0.16, 0.42) * under * 0.34, under * 0.34);
        ground.rgb += mix(s.tint.rgb * float3(0.35, 0.80, 1.0), s.dye.rgb, s.dye.w) * caustic * 0.30;
        ground.a = clamp(ground.a + caustic * 0.12, 0.0, 1.0);
        if (cover <= 0.001) return ground;
        if (!hit) p = closest;

        float3 n = normal(p, s), view = -to;
        float facing = clamp(dot(n, view), 0.0, 1.0);
        float3 inward = refract(to, n, 0.80);
        float depth = 0.05;
        for (int i = 0; i < 12; i++) {
            float d = -shape(p + inward * depth, s);
            if (d < 0.004) break;
            depth += max(d * 0.95, 0.02);
        }
        float3 out = p + inward * depth, q = settle(p, s);
        float thick = clamp(depth / 1.5, 0.0, 1.0);
        float high = clamp((q.y + 0.75) / 1.5, 0.0, 1.0);

        float3 pale = float3(0.76, 0.90, 1.00), mid = float3(0.33, 0.67, 1.00), deep = float3(0.07, 0.29, 0.93);
        float oven = exp(-dot((q.xy - float2(0.0, 0.02)) / float2(0.62, 0.42), (q.xy - float2(0.0, 0.02)) / float2(0.62, 0.42)));
        float3 colour = mix(mid, pale, clamp(oven * 0.95 + smoothstep(0.55, 1.05, high) * 0.25, 0.0, 1.0));
        colour = mix(colour, float3(0.20, 0.52, 0.99), smoothstep(0.34, 0.0, high) * 0.55);
        float2 cell = cells(out.xy * 3.4 + float2(0.0, t * 0.03));
        float2 fine = cells(p.xy * 5.2 + out.xy * 1.6 + 9.0);
        float calm = smoothstep(0.10, 0.62, length((q.xy - float2(0.0, 0.03)) / float2(0.72, 0.46)));
        colour += (cell.x - 0.5) * 0.15 * calm * smoothstep(0.0, 0.22, cell.y) + (fine.x - 0.5) * 0.09 * calm * smoothstep(0.0, 0.25, fine.y);
        colour += float3(0.16, 0.15, 0.08) * smoothstep(0.35, 1.0, cell.x) * calm;
        colour = mix(colour, float3(0.76, 0.68, 1.00), smoothstep(0.62, 1.0, sin(out.x * 3.1 - out.y * 2.3 + 1.2) * 0.5 + 0.5) * 0.34 * calm);
        colour = mix(colour, float3(0.35, 0.90, 1.00), exp(-pow((q.y + 0.55) / 0.15, 2.0)) * exp(-q.x * q.x * 3.2) * 0.80);
        colour = mix(colour, deep, smoothstep(0.70, 0.14, facing) * 0.86);
        colour *= mix(0.90, 1.06, smoothstep(-0.6, 0.7, n.y));
        float deepness = dot(colour, float3(0.24, 0.56, 0.20));
        float3 dyed = mix(s.dye.rgb * 0.40, s.dye.rgb, smoothstep(0.16, 0.52, deepness));
        dyed = mix(dyed, mix(s.dye.rgb, float3(1.0), 0.70), smoothstep(0.52, 0.92, deepness));
        colour = mix(colour, dyed, s.dye.w);
        colour = mix(colour, colour * s.tint.rgb * 1.12, s.tint.w);

        float3 grey = float3(dot(colour, float3(0.3, 0.55, 0.15)));
        colour = mix(colour, mix(grey, float3(0.70, 0.88, 1.0), 0.45), s.skin.w);

        float2 grid = q.xy * 6.5 + float2(0.0, -t * 0.16 * (1.0 - s.skin.w));
        float2 id = floor(grid), h = hash2(id);
        if (h.x > 0.62) {
            float2 at = fract(grid) - 0.25 - h * 0.5;
            float size = 0.05 + 0.13 * hash(id + 5.0), d = length(at);
            float ring = smoothstep(0.045, 0.0, abs(d - size)) * 0.42 + smoothstep(0.045, 0.0, length(at - size * float2(-0.35, 0.4))) * 0.8;
            colour += ring * smoothstep(0.35, 0.8, facing) * mix(0.35, 1.0, calm);
        }

        float4 mask = q.z > 0.0 ? face(q, s, pixel * 0.62) : float4(0.0);
        colour = mix(colour, mask.a > 0.0 ? mask.rgb / max(mask.a, 1e-3) * 1.0 : colour, mask.a * smoothstep(0.10, 0.34, facing));

        float3 back = reflect(to, n);
        float glow = dot(back, normalize(float3(-0.52, 0.86, 0.72)));
        float key = smoothstep(0.925, 0.975, glow) * 0.72 + smoothstep(0.72, 0.96, glow) * 0.22;
        float small = smoothstep(0.978, 0.990, dot(back, normalize(float3(-0.80, 0.42, 0.72))));
        float window = smoothstep(0.05, 0.0, abs(n.x - 0.60) - 0.035) * smoothstep(0.05, 0.0, abs(n.y - 0.30) - 0.20);
        float clear = 1.0 - mask.a * 0.9;
        colour += float3(1.0) * (key * 0.92 + small * 0.75) * clear + float3(1.0, 0.95, 1.0) * window * 0.42 * clear;
        float rim = pow(1.0 - facing, 3.2);
        colour += mix(float3(0.62, 0.86, 1.0), mix(s.dye.rgb, float3(1.0), 0.6), s.dye.w) * rim * 0.75 * smoothstep(-0.5, 0.6, n.y + 0.25);
        colour += float3(1.0, 0.72, 0.90) * rim * 0.45 * smoothstep(0.2, 0.9, n.x);

        float solid = mix(0.86, 0.985, smoothstep(0.75, 0.15, facing));
        solid = max(solid, max(mask.a, max(key, small)));
        float a = cover * clamp(solid, 0.0, 1.0);
        float3 lit = clamp(colour, 0.0, 1.0);
        return float4(lit * a + ground.rgb * (1.0 - a), a + ground.a * (1.0 - a));
    }
    """
}
