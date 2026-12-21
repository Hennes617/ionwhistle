import { preview, prefs } from "./core";
import { message } from "./messages";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import {
  LayoutDashboard,
  AudioLines,
  Archive,
  ChartNoAxesCombined,
  Cpu,
  Settings2,
  RadioTower,
  SunMoon,
  Orbit,
} from "lucide-react";
import "@fontsource-variable/inter/wght.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "./theme.css";
import { api, Row, t, locale, num, date, useData, download } from "./core";
import { span, hours } from "./model.mjs";
import { Scope } from "./scope";
import { Setup } from "./setup";
import { Events } from "./archive";
function Bars({ rows, field = "total" }: { rows: Row[]; field?: string }) {
  const max = Math.max(1, ...rows.map((x) => x[field] || 0));
  return (
    <>
      <div className="bars">
        {rows.map((r, i) => (
          <div
            key={i}
            title={r.bucket + " · " + (r[field] ?? "—")}
            style={{
              height: ((r[field] || 0) / max) * 100 + "%",
              opacity: r[field] ? 1 : 0.16,
            }}
          />
        ))}
      </div>
      <div className="bar mono small">
        {rows[0]?.bucket}
        <div className="push" />
        {rows.at(-1)?.bucket}
      </div>
    </>
  );
}
function Log({ gaps = false }) {
  const rows = useData(gaps ? "gaps?limit=12" : "decisions?limit=25") || [];
  return (
    <section>
      <h3>
        {gaps
          ? t("Outages", "Ausfälle")
          : t("Detection log", "Detektionsprotokoll")}
      </h3>
      {!rows.length && <p>—</p>}
      {rows.map((r: Row, i: number) => (
        <div className="line" key={i}>
          <small>{date(r.utc || r.start, true)}</small>
          <span>
            {message(r.action)} {message(r.reason)}
          </span>
          <small>
            {gaps
              ? r.end && date(r.end, true)
              : num(r.snr) + " dB · " + num(r.hz, 0) + " Hz"}
          </small>
        </div>
      ))}
    </section>
  );
}
function Analytics() {
  const [period, p] = useState("hourly"),
    [days, d] = useState(7),
    a = useData("analytics?days=" + days, 15000),
    rows = useData("stats/" + period + "?days=" + days, 15000) || [];
  return (
    <>
      <section>
        <div className="bar wrap">
          <h3>
            {t("Activity per observed hour", "Aktivität je Beobachtungsstunde")}
          </h3>
          <div className="push" />
          <select value={period} onChange={(e) => p(e.target.value)}>
            {["hourly", "daily", "weekly", "monthly", "yearly"].map((x, i) => (
              <option value={x} key={x}>
                {t(x, ["Stunde", "Tag", "Woche", "Monat", "Jahr"][i])}
              </option>
            ))}
          </select>
          <select value={days} onChange={(e) => d(+e.target.value)}>
            {[1, 7, 30, 90, 365, 3650].map((x) => (
              <option key={x} value={x}>
                {x} {t("days", "Tage")}
              </option>
            ))}
          </select>
        </div>
        {a && (
          <p>
            {span(a.observed)} · {num(a.coverage * 100, 3)} %{" "}
            {t("coverage", "Abdeckung")} · {num(a.candidates_per_hour)} / h
          </p>
        )}
        <Bars rows={rows} field="candidates_per_hour" />
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "UTC",
                  "Auto",
                  t("Reviewed", "Geprüft"),
                  t("Observed", "Beobachtet"),
                  "/ h",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows
                .slice(-100)
                .reverse()
                .map((r: Row) => (
                  <tr key={r.bucket}>
                    <td>{r.bucket}</td>
                    <td>{r.candidates}</td>
                    <td>{r.confirmed}</td>
                    <td>{span(r.observed)}</td>
                    <td>{num(r.candidates_per_hour)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>
      {a && (
        <>
          <section>
            <h3>
              {t(
                "Candidates by weekday · Sunday first",
                "Kandidaten nach Wochentag · ab Sonntag",
              )}{" "}
              · UTC
            </h3>
            <div className="heat">
              {Array.from({ length: 168 }, (_, i) => {
                const count =
                  a.heat.find(
                    (r: Row) =>
                      +r.weekday === Math.floor(i / 24) && +r.hour === i % 24,
                  )?.total || 0;
                return (
                  <div
                    key={i}
                    title={
                      Math.floor(i / 24) + " · " + (i % 24) + "h · " + count
                    }
                    style={{
                      opacity: count
                        ? 0.35 +
                          (0.65 * count) /
                            Math.max(...a.heat.map((r: Row) => r.total))
                        : 0.08,
                    }}
                  />
                );
              })}
            </div>
          </section>
          {a.quality?.length > 0 && (
            <section>
              <h3>
                {t(
                  "Receiver history · 10 minute intervals",
                  "Empfangsverlauf · 10-Minuten-Intervalle",
                )}
              </h3>
              <div className="scroll">
                <table>
                  <thead>
                    <tr>
                      <th>UTC</th>
                      <th>{t("Mean noise", "Mittleres Rauschen")}</th>
                      <th>Max. clipping</th>
                      <th>{t("Max. carriers", "Max. Träger")}</th>
                      <th>n</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...a.quality].reverse().map((r: Row) => (
                      <tr key={r.bucket}>
                        <td>{r.bucket}</td>
                        <td>{num(r.noise)} dB</td>
                        <td>{num(r.clipping, 3)} %</td>
                        <td>{r.carriers}</td>
                        <td>{r.samples}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          <div className="cols">
            {Object.keys(a.hist).map((k, i) => (
              <section key={k}>
                <h3>
                  {
                    [
                      "SNR · dB",
                      t("Duration · s", "Dauer · s"),
                      "Doppler · Hz",
                    ][i]
                  }
                </h3>
                <Bars rows={a.hist[k]} />
              </section>
            ))}
          </div>
        </>
      )}
      <Log gaps />
    </>
  );
}
function System({ s }: { s: Row }) {
  const disk = useData("storage"),
    cal = useData("calibration");
  return (
    <>
      <section>
        <div className="bar wrap">
          <h3>Ionwhistle v{s.version}</h3>
          <div className="push" />
          <button
            onClick={async () =>
              download(await api("diagnostics"), "diagnostics")
            }
          >
            {t("Export diagnostics", "Diagnose exportieren")} ↓
          </button>
          <a href={preview ? "./samples/openapi.json" : "/openapi.json"}>
            OpenAPI
          </a>
        </div>
        {Object.entries({
          CPU: s.cpu + " %",
          RAM: s.ram + " %",
          RSS: num(s.rss / 1e6) + " MB",
          [t("Database", "Datenbank")]: num(s.storage / 1e6) + " MB",
          [t("Free", "Frei")]: num(s.free / 1e9) + " GB",
          [t("Disconnects", "Abbrüche")]: s.disconnects,
          "RTL-TCP": num(s.latency_ms) + " ms",
          ...Object.fromEntries(
            Object.entries(disk?.media || {}).map(([k, v]) => [
              k.toUpperCase(),
              num(Number(v) / 1e6, 2) + " / " + disk.limits_mb[k] + " MB",
            ]),
          ),
          [t("Background", "Rauschen")]: num(cal?.noise_db) + " dB",
          [t("Clipped samples", "Übersteuerte Samples")]:
            num(cal?.clipping_pct, 3) + " %",
          [t("Persistent carrier groups", "Dauerträgergruppen")]:
            cal?.carriers ?? "—",
          [t("Suggested threshold", "Empfohlene Schwelle")]:
            num(cal?.threshold) + " dB",
          [t("Signal check", "Signalprüfung")]: cal
            ? (
                {
                  nominal: t("Nominal", "Unauffällig"),
                  clipping: t("Reduce gain", "Gain reduzieren"),
                  carriers: t("Check carriers", "Träger prüfen"),
                } as Row
              )[cal.quality]
            : "—",
        }).map(([k, v]) => (
          <div key={k} className="line">
            <span>{k}</span>
            <code>{String(v)}</code>
          </div>
        ))}
      </section>
      <Log gaps />
      <Log />
    </>
  );
}
function Update() {
  const info = useData("updates", 3600000),
    [hide, set] = useState(false);
  if (
    !info ||
    hide ||
    info.version === prefs.skip ||
    Number(prefs.after) > Date.now()
  )
    return null;
  return (
    <section>
      <h3>
        {t("Update available", "Update verfügbar")} · {info.version}
      </h3>
      <pre>{info.notes}</pre>
      <div className="bar wrap">
        <a href={info.url}>{t("Release notes", "Versionshinweise")}</a>
        <button
          onClick={() => navigator.clipboard.writeText("./scripts/update.sh")}
        >
          ./scripts/update.sh ⧉
        </button>
        <button
          onClick={() => {
            prefs.after = Date.now() + 86400000;
            set(true);
          }}
        >
          {t("Later", "Später")}
        </button>
        <button
          onClick={() => {
            prefs.skip = info.version;
            set(true);
          }}
        >
          {t("Skip", "Überspringen")}
        </button>
      </div>
    </section>
  );
}
function App() {
  const s = useData("status", 2000),
    c = useData("settings", 5000),
    stats = useData("stats/hourly?days=1"),
    [page, go] = useState(0),
    [wizard, setup] = useState(false),
    [language, lang] = useState(""),
    [theme, setTheme] = useState(prefs.theme || "auto"),
    [zone, setZone] = useState(prefs.zone || "UTC");
  locale(language || c?.language || "en");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    prefs.theme = theme;
  }, [theme]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.altKey && /^[1-6]$/.test(e.key)) go(+e.key - 1);
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  useEffect(() => {
    if (s?.configured === false) setup(true);
  }, [s?.configured]);
  if (s === null || c === null)
    return (
      <p role="alert">
        {t(
          "Station unavailable. Check your connection.",
          "Station nicht erreichbar. Verbindung prüfen.",
        )}{" "}
        <button onClick={() => location.reload()}>
          {t("Retry", "Erneut versuchen")}
        </button>
      </p>
    );
  if (!s || !c) return <p>Ionwhistle…</p>;
  const done = () => {
    prefs.zone = "UTC";
    location.reload();
  };
  const tour = preview && (
    <div className="demo-strip">
      <strong>{t("Browser demo", "Browser-Demo")}</strong>
      <span>
        {t(
          "Synthetic replay · Changes stay in this tab",
          "Synthetische Wiedergabe · Änderungen bleiben in diesem Tab",
        )}
      </span>
      <div className="push" />
      <button
        onClick={() => {
          const l = t("de", "en");
          sessionStorage.setItem("demo.lang", l);
          const conf = JSON.parse(
            sessionStorage.getItem("demo.config") || "null",
          );
          if (conf)
            sessionStorage.setItem(
              "demo.config",
              JSON.stringify({ ...conf, language: l }),
            );
          lang(l);
        }}
      >
        {t("DE", "EN")}
      </button>
      <button onClick={() => setup(!wizard)}>
        {wizard ? t("Overview", "Übersicht") : t("Setup", "Einrichtung")}
      </button>
      <button
        onClick={() => {
          for (const k of Object.keys(sessionStorage))
            if (
              k.startsWith("demo.") ||
              k.startsWith("ionwhistle.profile.") ||
              ["zone", "theme", "skip", "after"].includes(k)
            )
              sessionStorage.removeItem(k);
          location.reload();
        }}
      >
        {t("Reset demo", "Demo zurücksetzen")}
      </button>
      <a href="../#install">{t("Install", "Installieren")} ↗</a>
    </div>
  );
  if (!s.configured || wizard)
    return (
      <>
        {tour}
        <div className="welcome">
          <Setup initial={c} wizard done={done} lang={lang} />
        </div>
      </>
    );
  if (c.source !== s.source && page !== 5)
    return <p>{t("Switching receiver…", "Empfängerwechsel…")}</p>;
  const tabs = [
    t("Overview", "Übersicht"),
    t("Live spectrum", "Live-Spektrum"),
    t("Events", "Ereignisse"),
    t("Analytics", "Analyse"),
    "System",
    t("Settings", "Einstellungen"),
  ];
  const icons = [
    LayoutDashboard,
    AudioLines,
    Archive,
    ChartNoAxesCombined,
    Cpu,
    Settings2,
  ];
  const metrics = [
    [t("Candidates today", "Kandidaten heute"), s.today],
    [t("Events · last hour", "Ereignisse · letzte Stunde"), s.recent],
    [
      t("Unreviewed short signals", "Ungeprüfte Kurzsignale"),
      s.unchecked_short,
    ],
    [
      t("Session time", "Sitzungsdauer"),
      s.since ? span(Date.now() / 1000 - s.since) : "—",
    ],
  ];
  return (
    <>
      {tour}
      <div className="app">
        <aside>
          <div className="brand">
            <img width="35" src="./mark.svg" />
            Ionwhistle
          </div>
          <nav>
            {tabs.map((x, i) => {
              const Icon = icons[i];
              return (
                <button
                  key={i}
                  title={x + " · Alt+" + (i + 1)}
                  aria-current={page === i ? "page" : undefined}
                  onClick={() => {
                    go(i);
                    window.scrollTo(0, 0);
                  }}
                >
                  <Icon />
                  <span>{x}</span>
                </button>
              );
            })}
          </nav>
          <div className="foot">
            <RadioTower />
            <strong>{c.station}</strong>
            <small>
              {num(c.rate / 1e6)} MS/s · {c.gain} dB
            </small>
            <small>Ionwhistle {s.version}</small>
          </div>
        </aside>
        <main key={c.source + ":" + c.frequency}>
          <header>
            <h1>{tabs[page]}</h1>
            <div className="push" />
            <span className={"source " + s.source}>
              {preview || s.source === "demo"
                ? t("Synthetic demo", "Synthetische Demo")
                : s.source.toUpperCase()}
            </span>
            <span className="connection">
              <i className={"dot " + (s.connected ? "c0" : "c3")} />
              {s.connected
                ? t("Receiving", "Empfang")
                : t("Offline", "Offline")}
            </span>
            <button
              className="mono clock"
              onClick={() => {
                prefs.zone = zone === "UTC" ? c.timezone : "UTC";
                setZone(prefs.zone);
              }}
            >
              {date(s.utc)} {zone}
            </button>
            <button
              title={t("Theme", "Farbmodus") + " · " + theme}
              onClick={() =>
                setTheme(
                  theme === "auto"
                    ? "dark"
                    : theme === "dark"
                      ? "light"
                      : "auto",
                )
              }
            >
              <SunMoon />
            </button>
          </header>
          {s.error && <p role="alert">{message(s.error)}</p>}
          {s.storage > c.limit_mb * 900000 && (
            <p role="alert">{t("Storage above 90%", "Speicher über 90 %")}</p>
          )}
          {!preview && c.updates && <Update />}
          {preview && (page === 4 || page === 5) && (
            <p className="simulation-note">
              {t(
                "Sample system values. Receiver settings are drafts. No devices, external hosts or update servers are contacted. The recorded DSP and 7-day example archive stay fixed.",
                "Systemwerte sind Beispiele. Empfangseinstellungen sind Entwürfe. Keine Verbindung zu Geräten, externen Hosts oder Updateservern. Signalverarbeitung und Beispielarchiv über sieben Tage bleiben unverändert.",
              )}
            </p>
          )}
          {page === 0 && (
            <>
              <div className="metrics">
                {metrics.map(([k, v]) => (
                  <div key={k}>
                    <small>{k}</small>
                    <strong>{v}</strong>
                  </div>
                ))}
              </div>
              <Scope c={c} full={false} />
              <div className="bottom">
                <Events compact all={() => go(2)} />
                <section>
                  <h3>{t("Activity · 24 h", "Aktivität · 24 h")}</h3>
                  <Bars
                    rows={hours(stats || [], Date.now()).map((r: Row) => ({
                      ...r,
                      bucket: r.bucket.slice(-2) + "h",
                      total: r.candidates + r.confirmed,
                    }))}
                  />
                  <div className="line">
                    CPU {num(s.cpu)} % <span>RAM {num(s.ram)} %</span>
                  </div>
                  <div className="line">
                    {t("Storage", "Speicher")}{" "}
                    <span>
                      {num(s.storage / 1e6)} / {c.limit_mb} MB
                    </span>
                  </div>
                </section>
              </div>
            </>
          )}
          {page === 1 && (
            <>
              <Scope c={c} full />
              <Log />
            </>
          )}
          {page === 2 && <Events />}
          {page === 3 && <Analytics />}
          {page === 4 && <System s={s} />}
          {page === 5 && (
            <>
              <button onClick={() => setup(true)}>
                <Orbit />
                {t("Restart setup", "Einrichtung neu starten")}
              </button>
              <Setup initial={c} wizard={false} done={done} lang={lang} />
            </>
          )}
        </main>
      </div>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
