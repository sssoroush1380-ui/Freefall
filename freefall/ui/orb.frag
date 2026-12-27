#version 440
// A small round window onto the sky. speed: how fast we fall; level: the user's voice; warm: dusk to sunrise.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float time;
    float fall;
    float speed;
    float level;
    float warm;
};

float hash(vec2 p) { return fract(sin(dot(p, vec2(41.3, 289.1))) * 45758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 5; i++) { v += a * noise(p); p = p * 2.03 + 7.1; a *= 0.5; }
    return v;
}

void main() {
    vec2 p = (qt_TexCoord0 - 0.5) * 2.0 / 0.80;
    float r = length(p), ang = atan(p.y, p.x);
    // The rim ripples with the voice.
    float edge = 0.94 + level * 0.10 * (noise(vec2(cos(ang), sin(ang)) * 2.2 + time * vec2(1.1, 2.0)) - 0.35);
    float px = fwidth(r) * 1.4;
    float inside = 1.0 - smoothstep(edge - px, edge, r);

    vec2 q = p * (1.0 + 0.32 * r * r);                    // bulge, like a lens
    float tilt = sin(time * 0.35) * 0.16;
    q = mat2(cos(tilt), -sin(tilt), sin(tilt), cos(tilt)) * q;
    float h = q.y + 0.10 * sin(time * 0.5) * (1.0 - speed); // height: negative is up

    vec3 night = vec3(0.055, 0.09, 0.25), blue = vec3(0.16, 0.40, 0.86);
    vec3 coral = vec3(1.0, 0.45, 0.36), gold = vec3(1.0, 0.80, 0.47);
    vec3 sky = mix(night, blue, smoothstep(-1.1, 0.05, h));
    sky = mix(sky, coral, smoothstep(-0.38, 0.22, h + warm * 0.35));
    sky = mix(sky, gold, smoothstep(0.02, 0.42, h + warm * 0.40) * 0.95);
    sky = mix(sky, vec3(0.20, 0.16, 0.42), smoothstep(0.42, 1.05, h));

    // Clouds rise past us as we fall, stretched by speed.
    vec2 c = vec2(q.x * mix(1.6, 3.4, speed), q.y * mix(2.6, 0.8, speed) + fall);
    float cloud = smoothstep(0.46, 0.80, fbm(c + fbm(c * 0.7 + time * 0.05) * 0.9));
    sky = mix(sky, mix(vec3(1.0, 0.90, 0.86), vec3(1.0), speed), cloud * (0.50 + 0.25 * speed));

    // Glass: rim light, shade below, highlight above.
    sky += vec3(0.75, 0.88, 1.0) * pow(clamp(r / edge, 0.0, 1.0), 7.0) * 0.40;
    sky *= 1.0 - 0.26 * smoothstep(0.0, 1.0, p.y) * r;
    sky += 0.42 * smoothstep(0.34, 0.0, length((p - vec2(-0.28, -0.56)) * vec2(0.75, 1.5)));

    float halo = (1.0 - inside) * exp(-(r - edge) * mix(13.0, 6.5, level)) * (0.30 + 0.45 * level + 0.18 * speed);
    halo *= smoothstep(1.25, 1.0, r);
    vec3 glow = mix(vec3(1.0, 0.56, 0.42), vec3(0.45, 0.72, 1.0), speed);
    float a = inside + halo;
    fragColor = vec4(sky * inside + glow * halo, a) * qt_Opacity;
}
