import { useEffect, useRef, useState } from "react";
import { Pause, Play, Expand, Camera, SlidersHorizontal } from "lucide-react";
import { preview, prefs as storePrefs, base, Row, num, t, date } from "./core";
const palettes = [
  [
    [5, 12, 30],
    [20, 42, 87],
    [35, 103, 158],
    [49, 211, 197],
    [244, 232, 138],
    [255, 155, 72],
  ],
  [
    [10, 5, 27],
    [63, 16, 101],
    [135, 36, 103],
    [217, 76, 68],
    [252, 168, 47],
    [255, 252, 205],
  ],
  [
    [0, 0, 0],
    [52, 52, 52],
    [102, 102, 102],
    [153, 153, 153],
    [204, 204, 204],
    [255, 255, 255],
  ],
];
export function Scope({ c, full }: { c: Row; full: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null),
    box = useRef<HTMLDivElement>(null),
    rows = useRef<Row[]>([]);
  const [paused, pause] = useState(false),
    [zoom, z] = useState(1),
    [pan, p] = useState(0),
    [palette, pal] = useState(0),
    [floor, fl] = useState(""),
    [speed, sp] = useState(2),
    [options, opt] = useState(full),
    [readout, read] = useState(""),
    [noise, n] = useState<number>();
  const prefs = useRef<Row>({});
  prefs.current = { zoom, pan, palette, floor, speed, paused };
  useEffect(() => {
    let stopped = false,
      s: WebSocket,
      timer: number;
    rows.current = [];
    function open() {
      s = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          base +
          "live",
      );
      s.onclose = () => {
        if (!stopped) timer = window.setTimeout(open, 1500);
      };
      s.onmessage = (e) => {
        accept(JSON.parse(e.data), false);
      };
    }
    function accept(r: Row, seed: boolean) {
      if (!r?.db || prefs.current.paused) return;
      if (r.source !== c.source || rows.current[0]?.timestamp === r.timestamp)
        return;
      if (
        rows.current[0]?.session !== r.session ||
        rows.current[0]?.db.length !== r.db.length
      )
        rows.current = [];
      r.time = new Date(r.timestamp * 1000).toISOString();
      rows.current.unshift(r);
      rows.current.length = Math.min(500, rows.current.length);
      if (!seed) {
        n(r.noise);
        draw();
      }
    }
    const canvas = ref.current!,
      ctx = canvas.getContext("2d")!,
      strip = document.createElement("canvas"),
      g = strip.getContext("2d")!;
    let cachedScale = "",
      previousCount = 0,
      previousTime = -1;
    function draw() {
      const r = rows.current[0];
      if (!r) return;
      const { zoom, pan, palette, floor, speed } = prefs.current;
      const w = canvas.clientWidth,
        h = canvas.clientHeight;
      if (!w || !h) return;
      const d = devicePixelRatio;
      if (
        canvas.width !== Math.round(w * d) ||
        canvas.height !== Math.round(h * d)
      ) {
        canvas.width = Math.round(w * d);
        canvas.height = Math.round(h * d);
      }
      ctx.setTransform(d, 0, 0, d, 0, 0);
      const mid = Math.round(h * 0.38),
        left = 54,
        width = w - left - 14,
        top = mid + 26,
        height = h - top - 7;
      const len = Math.floor(r.db.length / zoom),
        start = Math.round(((r.db.length - len) * (pan + 1)) / 2),
        low = floor === "" ? Math.round(r.noise) - 8 : +floor;
      const freq = (i: number) => r.start + (start + i * (len - 1)) * r.bin;
      const x = (f: number) =>
        left + ((f - freq(0)) / ((len - 1) * r.bin)) * width;
      const y = (v: number) =>
        mid - Math.max(0, Math.min(1, (v - low) / 48)) * (mid - 13);
      const colors = palettes[palette],
        count = Math.min(rows.current.length, Math.ceil(height / speed));
      // Shift the previous waterfall once per new row. Repaint history only
      // when the transform, palette, display range or receiver session changes.
      const key = [r.session, len, start, palette, low].join("|");
      const shift =
        key === cachedScale &&
        previousCount >= count - 1 &&
        rows.current[1]?.timestamp === previousTime;
      if (strip.width !== len) {
        strip.width = len;
        strip.height = 500;
      }
      if (shift && count > 1)
        g.drawImage(strip, 0, 0, len, count - 1, 0, 1, len, count - 1);
      const paint = shift ? 1 : count;
      const im = g.createImageData(len, paint);
      for (let j = 0; j < paint; j++) {
        let a = rows.current[j].db;
        for (let i = 0; i < len; i++) {
          const f = Math.max(0, Math.min(4.999, (a[start + i] - low) / 7)),
            k = Math.floor(f),
            off = 4 * (j * len + i);
          for (let l = 0; l < 3; l++)
            im.data[off + l] =
              colors[k][l] + (colors[k + 1][l] - colors[k][l]) * (f - k);
          im.data[off + 3] = 255;
        }
      }
      g.putImageData(im, 0, 0);
      cachedScale = key;
      previousCount = count;
      previousTime = r.timestamp;
      ctx.fillStyle = "#08121f";
      ctx.fillRect(0, 0, w, h);
      ctx.drawImage(strip, 0, 0, len, count, left, top, width, count * speed);
      ctx.font = '10px "IBM Plex Mono",monospace';
      ctx.fillStyle = "#91a5bc";
      ctx.textAlign = "right";
      for (let i = 0; i <= 4; i++) {
        const v = low + i * 12;
        ctx.fillText(String(v), left - 9, y(v) + 3);
        ctx.fillRect(left, y(v), width, 0.28);
      }
      const ticks = w < 550 ? 4 : 8;
      ctx.textAlign = "center";
      for (let i = 0; i <= ticks; i++) {
        const a = left + (width * i) / ticks;
        ctx.fillRect(a, 12, 0.3, mid - 12);
        ctx.fillText(
          String(Math.round(freq(i / ticks))),
          Math.min(w - 18, a),
          mid + 16,
        );
      }
      ctx.textAlign = "right";
      for (let j = 0; j < count; j += Math.ceil(48 / speed))
        ctx.fillText(
          date(rows.current[j].time).slice(-5),
          left - 8,
          top + j * speed + 10,
        );
      ctx.save();
      ctx.beginPath();
      ctx.rect(left, 0, width, h);
      ctx.clip();
      ctx.fillStyle = "#51e3c00b";
      ctx.fillRect(x(-c.band), 0, x(c.band) - x(-c.band), mid);
      for (const f of [-c.band, c.band]) {
        ctx.strokeStyle = "#7edccc88";
        ctx.setLineDash([4, 5]);
        ctx.beginPath();
        ctx.moveTo(x(f), 0);
        ctx.lineTo(x(f), h);
        ctx.stroke();
      }
      ctx.setLineDash([]);
      ctx.beginPath();
      for (let i = 0; i < len; i++) {
        ctx.lineTo(left + (i / (len - 1)) * width, y(r.db[start + i]));
      }
      ctx.strokeStyle = "#62e5ca";
      ctx.lineWidth = 1.35;
      ctx.stroke();
      ctx.lineTo(left + width, mid);
      ctx.lineTo(left, mid);
      ctx.fillStyle = "#58ddc519";
      ctx.fill();
      if (r.marker != null) {
        ctx.fillStyle = "#ffc770";
        ctx.beginPath();
        ctx.arc(
          x(r.marker),
          y(r.db[Math.round((r.marker - r.start) / r.bin)]),
          4,
          0,
          7,
        );
        ctx.fill();
      }
      ctx.restore();
      ctx.fillStyle = "#91a5bc";
      ctx.textAlign = "left";
      ctx.fillText("dB", 5, 15);
      ctx.fillText("m:s", 5, mid + 16);
      if (preview || c.source === "demo" || c.source === "replay") {
        ctx.fillStyle = "#ffc770";
        ctx.textAlign = "right";
        ctx.fillText(preview ? "DEMO" : c.source.toUpperCase(), w - 18, 14);
      }
    }
    const obs = new ResizeObserver(draw);
    obs.observe(canvas);
    let cleanup: (() => void) | undefined;
    if (import.meta.env.MODE === "playground") {
      import("./playground").then((m) => {
        if (!stopped) cleanup = m.replay(accept);
      });
    } else open();
    canvas.onpointermove = (e) => {
      const i = (e.offsetX - 54) / (canvas.clientWidth - 68),
        r =
          rows.current[
            Math.max(
              0,
              Math.floor(
                (e.offsetY - canvas.clientHeight * 0.38 - 26) /
                  prefs.current.speed,
              ),
            )
          ];
      if (!r || i < 0 || i > 1) return read("");
      const len = Math.floor(r.db.length / prefs.current.zoom),
        k =
          Math.round(((r.db.length - len) * (prefs.current.pan + 1)) / 2) +
          Math.round(i * (len - 1));
      read(
        date(r.time) +
          " · " +
          num(r.start + k * r.bin) +
          " Hz · " +
          num(r.db[k]) +
          " dB",
      );
    };
    canvas.onpointerleave = () => read("");
    canvas.onfocus = draw;
    const repaint = window.setInterval(() => {
      if (prefs.current.paused) draw();
    }, 300);
    return () => {
      stopped = true;
      cleanup?.();
      s?.close();
      obs.disconnect();
      clearTimeout(timer);
      clearInterval(repaint);
    };
  }, [c.frequency, c.band, c.source]);
  return (
    <section ref={box} className="scope">
      <div className="bar">
        <h3>{t("Live spectrum", "Live-Spektrum")}</h3>
        <span className="mono">{num(c.frequency / 1e6, 3)} MHz</span>
        <div className="push" />
        <button title={t("Display", "Anzeige")} onClick={() => opt(!options)}>
          <SlidersHorizontal />
        </button>
        <button
          title={
            paused
              ? t("Resume", "Fortsetzen")
              : t("Pause display", "Anzeige pausieren")
          }
          onClick={() => pause(!paused)}
        >
          {paused ? <Play /> : <Pause />}
        </button>
        <button
          title="PNG"
          onClick={() => {
            const a = document.createElement("a");
            a.href = ref.current!.toDataURL();
            a.download = c.source + "-spectrum.png";
            a.click();
          }}
        >
          <Camera />
        </button>
        <button
          title={t("Full screen", "Vollbild")}
          onClick={() =>
            document.fullscreenElement
              ? document.exitFullscreen()
              : box.current?.requestFullscreen()
          }
        >
          <Expand />
        </button>
      </div>
      {options && (
        <div className="bar wrap">
          <select
            aria-label="Palette"
            value={palette}
            onChange={(e) => pal(+e.target.value)}
          >
            <option value="0">Ocean</option>
            <option value="1">Inferno</option>
            <option value="2">Mono</option>
          </select>
          <select
            aria-label="Zoom"
            value={zoom}
            onChange={(e) => z(+e.target.value)}
          >
            {[1, 2, 4, 8].map((x) => (
              <option key={x} value={x}>
                {x}×
              </option>
            ))}
          </select>
          {zoom > 1 && (
            <input
              aria-label="Pan"
              type="range"
              min="-1"
              max="1"
              step=".01"
              value={pan}
              onChange={(e) => p(+e.target.value)}
            />
          )}
          <label>
            dB{" "}
            <input
              type="number"
              placeholder="Auto"
              value={floor}
              onChange={(e) => fl(e.target.value)}
            />
          </label>
          <label>
            px{" "}
            <input
              type="range"
              min="1"
              max="6"
              value={speed}
              onChange={(e) => sp(+e.target.value)}
            />
          </label>
        </div>
      )}
      <canvas
        aria-label={t("Spectrum and waterfall", "Spektrum und Wasserfall")}
        className={full ? "large" : ""}
        ref={ref}
      />
      <div className="bar mono small">
        {paused ? "Ⅱ " : ""}
        {readout ||
          (noise == null
            ? t("Waiting for samples…", "Warte auf Daten…")
            : t("Noise ", "Rauschen ") +
              num(noise) +
              " dB · ±" +
              c.band +
              " Hz")}
        <div className="push" />Δ Hz · {storePrefs.zone || "UTC"}
      </div>
    </section>
  );
}
