/** Static Pages adapter. Only reads the packaged synthetic observation. */
import type { Row } from "./core";
const storage = sessionStorage;
const now = Date.now();
const epoch = Number(storage.getItem("demo.epoch")) || now - 7600;
storage.setItem("demo.epoch", String(epoch));
let sky: Row;
let config: Row;
const edits: Record<string, Row> = JSON.parse(
  storage.getItem("demo.reviews") || "{}",
);
const loaded = fetch("./samples/sky.json")
  .then((r) => r.json())
  .then((data) => {
    sky = data;
    config = JSON.parse(storage.getItem("demo.config") || "null") || {
      ...sky.settings,
      station: "Aurora · Demo",
      language: storage.getItem("demo.lang") || "en",
    };
  });
const iso = (ms: number) => new Date(ms).toISOString();
const candidate = (x: Row) =>
  ["Possible Meteor", "Probable Meteor"].includes(x.review || x.classification);
const kind = (x: Row) => x.review || x.classification;
function event(e: Row, ms: number): Row {
  const id = e.key + "-" + Math.round(ms);
  return {
    ...e,
    id,
    utc: iso(ms),
    source: "demo",
    review: null,
    notes: "",
    favorite: false,
    parameters: sky.settings,
    ...edits[id],
  };
}
function archive() {
  const rows: Row[] = [],
    clock = Date.now(),
    period = sky.frames.length * 100;
  // Scatter replicas over one week to exercise the time filters without
  // confusing browser-generated timestamps with original detector times.
  for (let h = 1; h <= 167; h++) {
    for (let i = 0; i < 1 + ((h * 13) % 9); i++) {
      const sample = sky.events[(h * 5 + i * 3) % sky.events.length];
      rows.push(event(sample, epoch - h * 3600000 + (i + 1) * 320000));
    }
  }
  for (
    let cycle = Math.max(-2, Math.floor((clock - epoch) / period) - 99);
    cycle <= Math.floor((clock - epoch) / period);
    cycle++
  ) {
    for (const sample of sky.events) {
      const start = epoch + cycle * period;
      if (start + (sample.ready - 20) * 100 <= clock)
        rows.push(event(sample, start + (sample.offset - 2) * 1000));
    }
  }
  return rows.sort((a, b) => b.utc.localeCompare(a.utc));
}
function selected(q: URLSearchParams) {
  const cls = q.get("classification"),
    query = q.get("q")?.toLowerCase() || "";
  const min = (k: string) => (q.has(k) ? Number(q.get(k)) : -Infinity),
    max = (k: string) => (q.has(k) ? Number(q.get(k)) : Infinity);
  const rows = archive().filter(
    (r) =>
      (!cls || (cls === "Meteor" ? candidate(r) : kind(r) === cls)) &&
      (q.get("include_short") !== "false" || kind(r) !== "Short Signal") &&
      (!q.get("favorite") || r.favorite) &&
      (!q.get("reviewed") || r.review) &&
      (!query ||
        [r.id, r.notes, r.reason, kind(r)]
          .join(" ")
          .toLowerCase()
          .includes(query)) &&
      (!q.get("after") || r.utc >= q.get("after")!) &&
      (!q.get("before") || r.utc < q.get("before")!) &&
      r.max_snr >= min("snr") &&
      r.duration >= min("min_duration") &&
      r.duration <= max("max_duration") &&
      r.doppler >= min("min_doppler") &&
      r.doppler <= max("max_doppler"),
  );
  const k = q.get("sort") || "utc",
    sign = q.get("order") === "asc" ? 1 : -1;
  return rows.sort((a, b) => (a[k] === b[k] ? 0 : a[k] < b[k] ? -sign : sign));
}
export function exportRows(path: string, format: string) {
  const rows = selected(new URLSearchParams(path.split("?")[1]));
  const columns = [
    "id",
    "utc",
    "source",
    "classification",
    "review",
    "notes",
    "favorite",
    "duration",
    "max_snr",
    "doppler",
    "frequency",
    "reason",
  ];
  const csv = (v: unknown) => {
    let x = String(v ?? "");
    if (typeof v === "string" && /^\s*[=+@-]/.test(x)) x = "'" + x;
    return '"' + x.replaceAll('"', '""') + '"';
  };
  const contents =
    format === "json"
      ? JSON.stringify(
          rows.map((r) => Object.fromEntries(columns.map((k) => [k, r[k]]))),
        )
      : [
          columns.join(","),
          ...rows.map((r) => columns.map((k) => csv(r[k])).join(",")),
        ].join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([contents], {
      type: format === "csv" ? "text/csv" : "application/json",
    }),
  );
  a.download = "ionwhistle-demo." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function validate(body: Row) {
  const values = { ...sky.settings };
  for (const [k, s] of Object.entries(sky.schema) as [string, Row][]) {
    const v = body[k];
    if (v === undefined) continue;
    if (
      (s.enum && !s.enum.includes(v)) ||
      (s.type === "string" &&
        (typeof v !== "string" ||
          v.length > s.maxLength ||
          v.length < s.minLength)) ||
      (s.type === "boolean" && typeof v !== "boolean") ||
      (["number", "integer"].includes(s.type) &&
        (!Number.isFinite(v) ||
          v < s.minimum ||
          v > s.maximum ||
          (s.type === "integer" && !Number.isInteger(v))))
    )
      throw Error(k);
    values[k] = v;
  }
  if (
    !Array.isArray(values.masks) ||
    values.masks.some(
      (x: any) =>
        !Array.isArray(x) ||
        x.length !== 2 ||
        !x.every(Number.isFinite) ||
        x[0] >= x[1] ||
        x[0] < -4500 ||
        x[1] > 4500,
    )
  )
    throw Error("masks");
  for (const k of ["latitude", "longitude", "altitude"]) {
    const v = values[k],
      s = sky.schema[k].anyOf[0];
    if (v !== null && (!Number.isFinite(v) || v < s.minimum || v > s.maximum))
      throw Error(k);
  }
  if (
    !values.class_days ||
    typeof values.class_days !== "object" ||
    Object.values(values.class_days).some(
      (n: any) => !Number.isInteger(n) || n < 1 || n > 3650,
    )
  )
    throw Error("class_days");
  new Intl.DateTimeFormat("en", { timeZone: values.timezone });
  return values;
}
function stats(rows: Row[], period: string, start: number, clock: number) {
  const groups: Record<string, Row> = {};
  const bucket = (ms: number) => {
    const d = new Date(ms);
    if (period === "weekly") {
      d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
      return d.toISOString().slice(0, 10);
    }
    return d
      .toISOString()
      .slice(
        0,
        ({ hourly: 13, daily: 10, monthly: 7, yearly: 4 } as Row)[period] || 10,
      );
  };
  for (let cursor = start; cursor < clock; ) {
    const end = Math.min(clock, (Math.floor(cursor / 3600000) + 1) * 3600000),
      key = bucket(cursor);
    const group = (groups[key] ??= {
      bucket: key,
      observed: 0,
      total: 0,
      candidates: 0,
      confirmed: 0,
    });
    group.observed += (end - cursor) / 1000;
    cursor = end;
  }
  for (const r of rows) {
    const g = groups[bucket(Date.parse(r.utc))];
    if (!g) continue;
    g.total++;
    if (candidate(r)) g[r.review ? "confirmed" : "candidates"]++;
  }
  return Object.values(groups).map((r) => ({
    ...r,
    candidates_per_hour: ((r.candidates + r.confirmed) * 3600) / r.observed,
  }));
}
export async function request(url: string, method: string, body: any) {
  await loaded;
  const [path, params] = url.split("?"),
    q = new URLSearchParams(params),
    clock = Date.now();
  if (path === "settings") {
    if (method === "PUT") {
      config = validate(body);
      storage.setItem("demo.config", JSON.stringify(config));
    }
    return { ...config };
  }
  if (path === "validate") return validate(body);
  if (path === "defaults") return sky.settings;
  if (path === "devices")
    return [
      {
        index: 0,
        manufacturer: "Ionwhistle",
        name: "Virtual RTL-SDR",
        serial: "DEMO",
        status: "Demo",
        rates: [1200000, 1800000, 2400000],
        gains: [14.4, 28, 32.8],
      },
    ];
  if (path === "updates") return null;
  if (path === "calibration") return sky.quality;
  if (path === "gaps") return [];
  if (path === "storage")
    return {
      media: { audio: 9200000, iq: 25600000, png: 74100000 },
      limits_mb: {
        png: config.image_mb,
        audio: config.audio_mb,
        iq: config.iq_mb,
      },
    };
  if (path === "diagnostics")
    return {
      source: "synthetic browser replay",
      version: sky.version,
      hardware: false,
    };
  if (path === "events") {
    const offset = Number(q.get("offset"));
    return selected(q).slice(offset, offset + Number(q.get("limit") || 50));
  }
  if (path.startsWith("events/")) {
    const id = path.slice(7),
      r = archive().find((e) => e.id === id);
    if (!r) throw Error("Expired");
    if (method === "PATCH") {
      edits[id] = { ...edits[id], ...body, review: body.classification };
      delete edits[id].classification;
      storage.setItem("demo.reviews", JSON.stringify(edits));
    }
    return { ...r, ...edits[id] };
  }
  const events = archive();
  if (path === "status")
    return {
      utc: iso(clock),
      source: config.source,
      configured: true,
      since: epoch / 1000 - 3600,
      connected: true,
      version: sky.version,
      today: events.filter(
        (e) => candidate(e) && e.utc.slice(0, 10) === iso(clock).slice(0, 10),
      ).length,
      recent: events.filter((e) => e.utc >= iso(clock - 3600000)).length,
      unchecked_short: events.filter(
        (e) => !e.review && e.classification === "Short Signal",
      ).length,
      storage: 108900000,
      free: 32000000000,
      rss: 178000000,
      cpu: 12,
      ram: 27,
      disconnects: 0,
      latency_ms: null,
    };
  if (path === "decisions")
    return events
      .slice(0, 25)
      .map((r) => ({
        ...r,
        hz: r.doppler,
        snr: r.max_snr,
        action: r.classification,
      }));
  const days = Number(q.get("days") || 7),
    start = Math.max(clock - days * 86400000, epoch - 7 * 86400000),
    rows = events.filter((e) => e.utc >= iso(start));
  if (path.startsWith("stats/"))
    return stats(rows, path.slice(6), start, clock);
  if (path === "analytics") {
    const hist: Row = {},
      heat: Record<string, Row> = {};
    for (const [key, width] of [
      ["max_snr", 5],
      ["duration", 0.25],
      ["doppler", 100],
    ] as const) {
      const bins: Record<string, Row> = {};
      for (const r of rows) {
        const bucket = Math.floor(r[key] / width) * width;
        (bins[bucket] ??= { bucket, total: 0 }).total++;
      }
      hist[key] = Object.values(bins).sort((a, b) => a.bucket - b.bucket);
    }
    for (const r of rows.filter(candidate)) {
      const d = new Date(r.utc),
        weekday = d.getUTCDay(),
        hour = d.getUTCHours();
      (heat[weekday + "-" + hour] ??= { weekday, hour, total: 0 }).total++;
    }
    const observed = (clock - start) / 1000;
    return {
      observed,
      coverage: observed / (days * 86400),
      candidates_per_hour: (rows.filter(candidate).length * 3600) / observed,
      hist,
      heat: Object.values(heat),
      quality: [
        {
          bucket: iso(clock).slice(0, 16),
          noise: sky.quality.noise_db,
          clipping: sky.quality.clipping_pct,
          carriers: sky.quality.carriers,
          samples: sky.frames.length,
        },
      ],
    };
  }
  throw Error("Unsupported demo action");
}
export function replay(onFrame: (frame: Row, seed: boolean) => void) {
  let timer: number,
    closed = false;
  loaded.then(() => {
    if (closed) return;
    const send = (tick: number, seed: boolean) => {
      const r =
        sky.frames[
          ((tick % sky.frames.length) + sky.frames.length) % sky.frames.length
        ];
      onFrame(
        {
          ...r,
          db: r.db,
          session: epoch,
          timestamp: (epoch + tick * 100) / 1000,
          source: config.source,
        },
        seed,
      );
    };
    let last = Math.floor((Date.now() - epoch) / 100);
    for (let i = last - 189; i <= last; i++) send(i, i !== last);
    timer = window.setInterval(() => {
      const tick = Math.floor((Date.now() - epoch) / 100);
      if (tick !== last) {
        last = tick;
        send(tick, false);
      }
    }, 100);
  });
  return () => {
    closed = true;
    clearInterval(timer);
  };
}
