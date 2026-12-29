"use strict";
/* Secilen renk yalniz vurguyu degil butun arayuzu boyar: stilin zemin, panel, cizgi, yazi ve duvar kagidi renkleri ayni
   aciklikta kalir (okunurluk bozulmaz), tonlari secilen renge kayar. Hesap OKLCH uzayinda; DOM'a dokunmaz. */

const TINT_VARS = ["bg", "panel", "panel2", "line", "line-strong", "text", "muted", "glass", "edge", "wall", "b1", "b2", "b3", "hi", "lo", "field", "t1", "t2",
  "n1", "n2", "n3", "n4", "grid", "margin", "g1", "g2", "band1", "band2", "tray", "m2", "m3", "m4", "m5", "m6", "board"].map((x) => "--" + x);

const TINT = (() => {
  const lin = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const gam = (v) => 255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);
  const parse = (hex) => { const x = hex.slice(1), f = x.length === 3 ? [...x].map((c) => c + c).join("") : x; return [0, 2, 4].map((i) => parseInt(f.slice(i, i + 2), 16)); };
  const toHex = (rgb) => "#" + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("");
  function toLch(rgb) {
    const [r, g, b] = rgb.map(lin);
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    return { L: 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, C: Math.hypot(A, B), H: (Math.atan2(B, A) * 180 / Math.PI + 360) % 360 };
  }
  function raw({ L, C, H }) {
    const a = C * Math.cos(H * Math.PI / 180), b = C * Math.sin(H * Math.PI / 180);
    const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s];
  }
  function fromLch(c) {   // ekranda gosterilemeyen doygunluk azaltilir, aciklik korunur
    let k = c.C, v = raw(c);
    while (k > 0.001 && v.some((x) => x < -0.0005 || x > 1.0005)) { k *= 0.93; v = raw({ ...c, C: k }); }
    return v.map((x) => gam(Math.max(0, Math.min(1, x))));
  }
  const turn = (d) => ((d + 540) % 360) - 180;   // -180..180

  /* rgb: stilin rengi; base: stilin kendi vurgusu; to: secilen renk. Stil icindeki ton farklari daraltilarak korunur. */
  function shift(rgb, base, to) {
    const c = toLch(rgb), a = toLch(parse(to)), b = toLch(parse(base)), power = Math.min(1, a.C / 0.09);
    const gray = c.C < 0.028, least = c.L > 0.9 ? 0.022 : 0.03;
    const spread = gray || b.C < 0.03 ? 0 : turn(c.H - b.H) * 0.35;
    return fromLch({ L: c.L, C: Math.max(c.C, least) * power, H: a.H + spread });
  }
  function css(value, base, to) {
    if (!value || value.includes("color-mix")) return null;   // zaten vurgu renginden turetiliyor
    return value.replace(/#(?:[0-9a-f]{6}|[0-9a-f]{3})\b/gi, (x) => toHex(shift(parse(x), base, to)))
      .replace(/rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/g, (_, r, g, b) => "rgba(" + shift([+r, +g, +b], base, to).map(Math.round).join(", "));
  }
  /* grafikteki ikinci ve ucuncu cizgi vurgu rengiyle karismasin */
  function apart(value, to, by) {
    const c = toLch(parse(value)), a = toLch(parse(to));
    return a.C > 0.03 && Math.abs(turn(c.H - a.H)) < 45 ? toHex(fromLch({ ...c, H: a.H + by })) : value;
  }
  /* kullanicinin sectigi tek renkten acik ve koyu temada okunan ikili */
  function pair(hex) { const c = toLch(parse(hex)); return [toHex(fromLch({ ...c, L: Math.min(c.L, 0.5) })), toHex(fromLch({ ...c, L: Math.max(c.L, 0.8) }))]; }
  return { css, apart, pair, lch: (hex) => toLch(parse(hex)) };
})();
