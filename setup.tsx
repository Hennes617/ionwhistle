import { preview, prefs } from "./core";
import { message } from "./messages";
import { useState } from "react";
import { api, classes, label, Row, t, num, download, useData } from "./core";
import { ArrowRight, Radio } from "lucide-react";
const transmitters: Record<number, [string, number, number]> = {
  143050000: ["GRAVES · Dijon, FR", 47.348, 5.5151],
  49970000: ["BRAMS · Dourbes, BE", 50.0972, 4.5847],
};
function geometry(c: Row) {
  const tx = transmitters[c.frequency];
  if (!tx || c.latitude == null || c.longitude == null) return null;
  const rad = Math.PI / 180,
    a = c.latitude * rad,
    b = tx[1] * rad,
    l = (tx[2] - c.longitude) * rad;
  const dist =
    6371 *
    Math.acos(
      Math.min(
        1,
        Math.sin(a) * Math.sin(b) + Math.cos(a) * Math.cos(b) * Math.cos(l),
      ),
    );
  const bearing =
    (Math.atan2(
      Math.sin(l) * Math.cos(b),
      Math.cos(a) * Math.sin(b) - Math.sin(a) * Math.cos(b) * Math.cos(l),
    ) /
      rad +
      360) %
    360;
  return (
    <p>
      ≈ {num(c.units === "imperial" ? dist / 1.609344 : dist, 0)}{" "}
      {c.units === "imperial" ? "mi" : "km"} · {num(bearing)}°{" "}
      {t("from true north to transmitter", "von geografisch Nord zum Sender")}
    </p>
  );
}
export function Setup({
  initial,
  wizard,
  done,
  lang,
}: {
  initial: Row;
  wizard: boolean;
  done: () => void;
  lang: (s: string) => void;
}) {
  const [seconds, estimate] = useState(60),
    [c, set] = useState(initial),
    [step, go] = useState(0),
    [err, error] = useState(""),
    [devices, dev] = useState<Row[]>(),
    [busy, wait] = useState(false),
    [active, apply] = useState(initial),
    [mask, m] = useState(JSON.stringify(initial.masks));
  const cal = useData("calibration", 1800),
    status = useData("status", 2000),
    schema = useData("defaults", 0);
  const [profileName, nameProfile] = useState("");
  const [profiles, storeProfiles] = useState<string[]>(() =>
    Object.keys(prefs)
      .filter((k) => k.startsWith("ionwhistle.profile."))
      .sort(),
  );
  async function loadProfile(key: string) {
    try {
      const values = await api(
        "validate",
        "POST",
        JSON.parse(prefs.getItem(key) || "null"),
      );
      set(values);
      m(JSON.stringify(values.masks));
      lang(values.language);
      error("");
    } catch {
      error(t("Invalid profile", "Ungültiges Profil"));
    }
  }
  async function saveProfile() {
    try {
      const key = "ionwhistle.profile." + profileName.trim();
      if (prefs.getItem(key) !== null) {
        error(t("Choose a new name", "Neuen Namen wählen"));
        return;
      }
      const values = await api("validate", "POST", {
        ...c,
        masks: JSON.parse(mask),
      });
      prefs.setItem(key, JSON.stringify(values));
      storeProfiles([...profiles, key].sort());
      nameProfile("");
      error("");
    } catch {
      error(
        t(
          "Check settings and browser storage",
          "Einstellungen und Browserspeicher prüfen",
        ),
      );
    }
  }
  const change = (k: string, v: any) => {
    set({ ...c, [k]: v });
    if (k === "language") lang(v);
  };
  const names: Row = {
    units: t("Distance and antenna units", "Entfernung und Antennenmaße"),
    station: t("Station name", "Stationsname"),
    country: t("Country", "Land"),
    region: "Region",
    latitude: t("Latitude °", "Breite °"),
    longitude: t("Longitude °", "Länge °"),
    altitude: t("Elevation m", "Höhe m"),
    timezone: t("Time zone", "Zeitzone"),
    source: t("Receiver", "Empfänger"),
    level: t("Experience", "Erfahrung"),
    language: t("Language", "Sprache"),
    frequency: t("Frequency Hz", "Frequenz Hz"),
    serial: t("Serial number", "Seriennummer"),
    antenna: t("Antenna", "Antenne"),
    limit_mb: t("Total MB", "Gesamt MB"),
    days: t("Retention days", "Aufbewahrung in Tagen"),
    short_days: t("Short signals · days", "Kurzsignale · Tage"),
    rate: "Sample rate · S/s",
    threshold: t("Threshold dB", "Schwelle dB"),
    band: t("Search ± Hz", "Suchbereich ± Hz"),
    gain: "Gain dB",
    audio: t("Record audio", "Audio speichern"),
    iq: t("Record IQ", "IQ speichern"),
    demo_drop: t("Simulate outages", "Ausfälle simulieren"),
    updates: t("Check GitHub for updates", "GitHub auf Updates prüfen"),
    minimum_ms: t("Minimum hit time ms", "Mindesttrefferzeit ms"),
    merge_ms: t("Merge gap ms", "Zusammenführen bis ms"),
    window: t("FFT window", "FFT-Fenster"),
    carrier_limit: t("Carrier occupancy", "Trägerbelegung"),
    strong_margin: t("Strong signal margin dB", "Starkes Signal ab Δ dB"),
    noise_seconds: t("Noise adaptation s", "Rauschanpassung s"),
    drift_limit: t("Residual spread Hz", "Reststreuung Hz"),
    shift_hz: t("Frequency shift Hz", "Frequenzversatz Hz"),
    filter_cutoff: t("FIR cutoff ratio", "FIR-Grenzfrequenz relativ"),
  };
  function field(k: string, choices?: any[], titles?: string[]) {
    const v = c[k],
      numeric =
        ["latitude", "longitude", "altitude"].includes(k) ||
        typeof initial[k] === "number";
    return (
      <label
        key={k}
        title={
          schema
            ? t("Default", "Standard") + " · " + String(schema[k] ?? "—")
            : undefined
        }
      >
        <span>
          {names[k] || k.replaceAll("_", " ")}
          {schema && schema[k] !== v && !wizard && (
            <button
              className="reset"
              type="button"
              title={t("Reset", "Zurücksetzen")}
              onClick={(e) => {
                e.preventDefault();
                change(k, schema[k]);
              }}
            >
              ↺
            </button>
          )}
        </span>
        {choices ? (
          <select
            value={v}
            onChange={(e) =>
              change(k, numeric ? +e.target.value : e.target.value)
            }
          >
            {choices.map((x, i) => (
              <option value={x} key={x}>
                {titles?.[i] || x}
              </option>
            ))}
          </select>
        ) : typeof v === "boolean" ? (
          <input
            type="checkbox"
            checked={v}
            onChange={(e) => change(k, e.target.checked)}
          />
        ) : (
          <input
            type={numeric ? "number" : "text"}
            step="any"
            value={v ?? ""}
            onChange={(e) =>
              change(
                k,
                numeric
                  ? e.target.value === ""
                    ? null
                    : +e.target.value
                  : e.target.value,
              )
            }
          />
        )}
      </label>
    );
  }
  const group = (keys: string) => (
    <div className="fields">{keys.split(" ").map((k) => field(k))}</div>
  );
  async function save(finish = true, values = c) {
    wait(true);
    error("");
    try {
      const next = { ...values, masks: JSON.parse(mask) };
      await api("settings", "PUT", next);
      apply(next);
      if (finish) done();
    } catch (e) {
      error(
        t("Check settings", "Einstellungen prüfen") +
          " · " +
          (e as Error).message,
      );
    } finally {
      wait(false);
    }
  }
  const titles = [
    t("Welcome to Ionwhistle", "Willkommen bei Ionwhistle"),
    t("Your experience", "Deine Erfahrung"),
    t("Signal source", "Signalquelle"),
    t("Observing site", "Beobachtungsort"),
    t("Transmitter", "Sender"),
    t("Antenna", "Antenne"),
    t("Signal check", "Signalprüfung"),
    t("Ready to observe", "Bereit zur Beobachtung"),
  ];
  const steps = [
    <>
      <p>
        {t(
          "Listen for meteors with a radio receiver. An ionized trail can scatter a distant transmitter’s signal back to your antenna, even in daylight. Try synthetic signals first or connect an RTL-SDR and an antenna.",
          "Mit einem Funkempfänger kannst du Meteore auch bei Tageslicht beobachten. Ihre ionisierten Spuren streuen Funksignale zu deiner Antenne. Starte mit synthetischen Signalen oder nutze einen RTL-SDR mit Antenne.",
        )}
      </p>
      {field("language", ["en", "de"], ["English", "Deutsch"])}
    </>,
    <>
      {field(
        "level",
        ["beginner", "advanced", "expert"],
        [
          t("Beginner", "Einsteiger"),
          t("Advanced", "Fortgeschritten"),
          t("Expert", "Experte"),
        ],
      )}
      <p>
        {t(
          "Start with presets. Advanced adds recording and tuner controls. Expert opens filters and masks. Change this anytime.",
          "Starte mit Voreinstellungen. Fortgeschrittene steuern Empfang und Aufnahme, Experten zusätzlich Filter und Masken. Jederzeit änderbar.",
        )}
      </p>
    </>,
    <>
      {field(
        "source",
        ["demo", "tcp", "usb", "replay"],
        [
          t("Demo · synthetic", "Demo · synthetisch"),
          "RTL-TCP",
          "RTL-SDR · USB",
          "IQ · replay.cu8",
        ],
      )}
      {c.source === "tcp" ? (
        <>
          {group("host port")}
          <p>
            {t(
              "Local network only. Close any other RTL-TCP client.",
              "Nur lokales Netz. Andere RTL-TCP-Clients vorher schließen.",
            )}
          </p>
        </>
      ) : c.source === "usb" ? (
        <>
          {field("serial")}
          <button
            onClick={() =>
              api("devices")
                .then(dev)
                .catch(() => dev([]))
            }
          >
            {t("Scan USB", "USB suchen")}
          </button>
          {devices?.length === 0 && (
            <p>
              {t(
                "Check device mapping and permissions.",
                "Gerätefreigabe und Rechte prüfen.",
              )}
            </p>
          )}
          {devices?.map((d) => (
            <button key={d.index} onClick={() => change("serial", d.serial)}>
              {d.manufacturer} {d.name} {d.serial} · {message(d.status)}{" "}
              {d.rates?.join(", ")} {d.gains?.join(", ")}
            </button>
          ))}
        </>
      ) : c.source === "demo" ? (
        field("demo_drop")
      ) : (
        <p>
          {t(
            "Mount replay.cu8 read-only. Match the sample rate and quarter-rate offset.",
            "replay.cu8 schreibgeschützt einbinden. Abtastrate und Viertelratenversatz beachten.",
          )}
        </p>
      )}
    </>,
    <>
      {group("station country region timezone latitude longitude altitude")}
      {field("units", ["metric", "imperial"], ["km · m", "mi · ft"])}
      <p>
        {preview
          ? t(
              "Use example coordinates only. Changes stay in this tab.",
              "Bitte nur Beispielkoordinaten verwenden. Änderungen bleiben in diesem Tab.",
            )
          : t(
              "Optional coordinates stay on this server. Use an IANA zone such as Europe/Paris.",
              "Optionale Koordinaten bleiben auf diesem Server. IANA-Zeitzone wie Europe/Paris verwenden.",
            )}
      </p>
    </>,
    <>
      <div className="bar wrap">
        {Object.entries(transmitters).map(([v, [s]]) => (
          <button
            key={v}
            className={+v === c.frequency ? "selected" : ""}
            onClick={() => change("frequency", +v)}
          >
            {s}
          </button>
        ))}
      </div>
      {field("frequency")}
      {geometry(c)}
      <p>
        {t(
          "European profiles. Enter another frequency for a local beacon. Reception depends on geometry, interference and the beam pattern.",
          "Europäische Profile. Für lokale Sender eine eigene Frequenz eingeben. Empfang hängt von Geometrie, Störungen und Richtdiagramm ab.",
        )}
      </p>
    </>,
    <>
      {field(
        "antenna",
        ["", "Dipole", "Yagi", "Ground plane", "Other"],
        [
          "—",
          t("Dipole", "Dipol"),
          "Yagi",
          "Ground plane",
          t("Other", "Andere"),
        ],
      )}
      <p>
        {t(
          "Half-wave dipole, each arm approximately",
          "Halbwellendipol, je Schenkel etwa",
        )}{" "}
        {num(
          (71.25e6 / c.frequency) * (c.units === "imperial" ? 1 / 0.3048 : 1),
          2,
        )}{" "}
        {c.units === "imperial" ? "ft" : "m"}.{" "}
        {t(
          "Try horizontal and vertical orientation. Keep clear of power lines, computers and chargers.",
          "Horizontale und vertikale Ausrichtung testen. Abstand zu Stromleitungen, Computern und Ladegeräten halten.",
        )}
      </p>
    </>,
    <>
      {JSON.stringify(active) !== JSON.stringify(c) ? (
        <button disabled={busy} onClick={() => save(false)}>
          {t(
            "Apply and test this source",
            "Übernehmen und diese Quelle testen",
          )}
        </button>
      ) : (
        <>
          <p>
            {status?.connected
              ? t("Receiving", "Empfang aktiv")
              : message(status?.error) || t("Connecting…", "Verbinde…")}
          </p>
          {cal && (
            <>
              <p>
                {num(cal.noise_db)} dB · {num(cal.clipping_pct, 3)} % Clipping ·{" "}
                {cal.carriers} {t("carrier groups", "Trägergruppen")} ·{" "}
                {num(cal.seconds)} s
              </p>
              <button onClick={() => change("threshold", cal.threshold)}>
                {t("Use suggested threshold", "Schwelle übernehmen")} ·{" "}
                {cal.threshold} dB
              </button>
            </>
          )}
        </>
      )}
      <p>
        {t(
          "Reduce gain if clipping occurs. A higher threshold rejects weaker peaks. PPM needs a known reference. Applying changes restarts reception.",
          "Bei Übersteuerung Gain reduzieren. Eine höhere Schwelle verwirft schwächere Spitzen. PPM braucht eine Referenz. Übernehmen startet den Empfang neu.",
        )}
      </p>
    </>,
    <>
      <p>
        {c.station} · {c.source.toUpperCase()} · {num(c.frequency / 1e6, 3)} MHz
        · {c.threshold} dB
      </p>
      <p>
        {t("Media budget", "Medienbudget")} {c.limit_mb} MB ·{" "}
        {t("per recorded second, excluding PNG", "je Aufnahmesekunde ohne PNG")}{" "}
        {24 * Number(c.audio) + 96 * Number(c.iq)} kB
      </p>
      <label>
        {t(
          "Expected recorded seconds per day",
          "Erwartete Aufnahmesekunden pro Tag",
        )}
        <input
          type="number"
          min="0"
          max="86400"
          value={seconds}
          onChange={(e) =>
            estimate(Math.min(86400, Math.max(0, +e.target.value)))
          }
        />
      </label>
      <p>
        ≈{" "}
        {num(
          (seconds * (24 * Number(c.audio) + 96 * Number(c.iq)) * c.days) /
            1000,
        )}{" "}
        MB · {c.days}{" "}
        {t(
          "days of audio and IQ before limits, excluding images and database",
          "Tage Audio und IQ vor Speichergrenzen, ohne Bilder und Datenbank",
        )}
      </p>
      {status?.error && <p>{message(status.error)}</p>}
    </>,
  ];
  return (
    <div className={wizard ? "wizard" : "prefs"}>
      {preview && wizard && (
        <p>
          {t(
            "Simulation only. Use example values. Hardware and DSP changes do not alter the recorded samples.",
            "Nur Simulation. Bitte Beispieldaten verwenden. Hardware- und DSP-Einstellungen ändern die Aufzeichnung nicht.",
          )}
        </p>
      )}
      {wizard && (
        <div className="bar">
          <img src="./mark.svg" width="38" />
          <strong>Ionwhistle</strong>
          <div className="push" />
          {step + 1} / 8
        </div>
      )}
      {steps.map((s, i) =>
        wizard && i !== step ? null : (
          <section key={i}>
            <h2>{titles[i]}</h2>
            {s}
          </section>
        ),
      )}
      {!wizard && (
        <>
          <section>
            <h2>{t("Detection and storage", "Erkennung und Speicher")}</h2>
            <div className="bar wrap">
              {[16, 13, 11].map((x, i) => (
                <button
                  key={x}
                  className={x === c.threshold ? "selected" : ""}
                  onClick={() => change("threshold", x)}
                >
                  {
                    [
                      t("Conservative", "Konservativ"),
                      t("Balanced", "Ausgewogen"),
                      t("Sensitive", "Empfindlich"),
                    ][i]
                  }{" "}
                  · {x} dB
                </button>
              ))}
            </div>
            {group("limit_mb days short_days updates")}
            {c.level !== "beginner" && (
              <details>
                <summary>
                  {t(
                    "Shorter retention by reviewed or automatic class",
                    "Kürzere Aufbewahrung je geprüfter oder automatischer Klasse",
                  )}
                </summary>
                <p>
                  {t(
                    "Blank uses the overall limit. Favorites are protected. A review overrides the automatic class.",
                    "Leer übernimmt die allgemeine Frist. Favoriten sind geschützt. Die Bewertung hat Vorrang.",
                  )}
                </p>
                <div className="fields">
                  {classes
                    .filter((x) => x !== "Short Signal")
                    .map((x) => (
                      <label key={x}>
                        {label(x)} · {t("days", "Tage")}
                        <input
                          type="number"
                          min="1"
                          max={c.days}
                          placeholder={String(c.days)}
                          value={c.class_days[x] ?? ""}
                          onChange={(e) => {
                            const values = { ...c.class_days };
                            if (!e.target.value) delete values[x];
                            else values[x] = Number(e.target.value);
                            change("class_days", values);
                          }}
                        />
                      </label>
                    ))}
                </div>
              </details>
            )}
          </section>
          {c.level !== "beginner" && (
            <section>
              <h2>SDR & DSP</h2>
              <div className="fields">
                {field("rate", [1200000, 1800000, 2400000])}
                {field("fft", [512, 1024, 2048, 4096])}
              </div>
              {group(
                "gain ppm band threshold minimum_ms merge_ms audio iq audio_mb image_mb iq_mb",
              )}
              <p>
                Δf = {num(12000 / c.fft, 2)} Hz ·{" "}
                {num(100 * (1 - (c.hop_ms * 12) / c.fft))} %{" "}
                {t("overlap", "Überlappung")}
              </p>
            </section>
          )}
          {c.level === "expert" && (
            <section>
              {field("window", ["hann", "blackman", "hamming"])}
              {group(
                "hop_ms noise_seconds carrier_limit drift_limit strong_margin shift_hz filter_cutoff",
              )}
              <label>
                {t("Excluded bands in Hz", "Ausgeblendete Bereiche in Hz")} ·
                [[100,150]]
                <input value={mask} onChange={(e) => m(e.target.value)} />
              </label>
            </section>
          )}
          <section>
            <h2>
              {t(
                "Private configuration profiles",
                "Private Konfigurationsprofile",
              )}
            </h2>
            <p>
              {t(
                "Files contain station coordinates and receiver details. Review all values before saving.",
                "Die Datei enthält Koordinaten und Empfängerdaten. Vor dem Speichern alle Werte prüfen.",
              )}
            </p>
            <p>
              {t(
                "Named profiles are stored in this browser, including location and device details. Only save on a trusted device.",
                "Benannte Profile mit Standort und Gerätedaten bleiben in diesem Browser. Nur auf einem vertrauenswürdigen Gerät speichern.",
              )}
            </p>
            <div className="bar wrap">
              <input
                placeholder={t("Profile name", "Profilname")}
                maxLength={60}
                value={profileName}
                onChange={(e) => nameProfile(e.target.value)}
              />
              <button disabled={!profileName.trim()} onClick={saveProfile}>
                {t("Save in browser", "Im Browser speichern")}
              </button>
            </div>
            {profiles.map((key) => (
              <div key={key} className="line">
                <strong>{key.slice("ionwhistle.profile.".length)}</strong>
                <button onClick={() => loadProfile(key)}>
                  {t("Load draft", "Entwurf laden")}
                </button>
                <button
                  onClick={() => {
                    if (
                      confirm(
                        t(
                          "Delete this browser profile?",
                          "Dieses Browserprofil löschen?",
                        ),
                      )
                    ) {
                      prefs.removeItem(key);
                      storeProfiles(profiles.filter((k) => k !== key));
                    }
                  }}
                >
                  {t("Delete", "Löschen")}
                </button>
              </div>
            ))}
            <button
              disabled={!schema}
              onClick={() => {
                set(schema);
                m("[]");
                lang(schema.language);
              }}
            >
              {t("Restore defaults", "Standardwerte laden")}
            </button>
            <button
              onClick={() => {
                try {
                  download(
                    { ...c, masks: JSON.parse(mask) },
                    "ionwhistle-settings",
                  );
                } catch {
                  error(t("Invalid mask", "Ungültige Maske"));
                }
              }}
            >
              JSON ↓
            </button>
            <input
              type="file"
              accept=".json"
              onChange={async (e) => {
                try {
                  const v = await api(
                    "validate",
                    "POST",
                    JSON.parse(await e.target.files![0].text()),
                  );
                  if (!schema || Object.keys(schema).some((k) => !(k in v)))
                    throw Error();
                  set(v);
                  lang(v.language);
                  m(JSON.stringify(v.masks));
                } catch {
                  error(t("Invalid profile", "Ungültiges Profil"));
                }
              }}
            />
          </section>
        </>
      )}
      <footer>
        {err && <p role="alert">{err}</p>}
        <div className="bar wrap">
          {wizard && step > 0 && (
            <button onClick={() => go(step - 1)}>{t("Back", "Zurück")}</button>
          )}
          {wizard && step === 0 && (
            <button
              disabled={busy}
              onClick={() => save(true, { ...c, source: "demo" })}
            >
              <Radio />
              {t("Try demo", "Demo starten")}
            </button>
          )}
          <div className="push" />
          <button
            className="primary"
            disabled={busy}
            onClick={() => (wizard && step < 7 ? go(step + 1) : save())}
          >
            {wizard
              ? step === 7
                ? t("Start observing", "Beobachtung starten")
                : t("Continue", "Weiter")
              : t("Save settings", "Speichern")}
            <ArrowRight />
          </button>
        </div>
      </footer>
    </div>
  );
}
