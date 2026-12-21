import { preview, prefs, mediaURL } from "./core";
import { message } from "./messages";
import { useEffect, useRef, useState } from "react";
import { api, base, Row, t, num, date, label, classes, useData } from "./core";
import {
  X,
  Star,
  Grid2x2,
  List,
  ChevronLeft,
  ChevronRight,
  Download,
} from "lucide-react";
function Trace({ data, name }: { data: number[][]; name: string }) {
  const a = data.map((x) => x[1]),
    min = Math.min(...a),
    max = Math.max(...a),
    duration = data.at(-1)?.[0] || 1;
  return (
    <div>
      <small>
        {name} · {num(min)} … {num(max)}
      </small>
      <svg viewBox="0 0 480 65" width="100%">
        <polyline
          fill="none"
          stroke="var(--mint)"
          strokeWidth="1.5"
          points={data
            .map(([x, y]) =>
              [
                (x / duration) * 478 + 1,
                60 - (55 * (y - min)) / (max - min || 1),
              ].join(","),
            )
            .join(" ")}
        />
      </svg>
    </div>
  );
}
function Sound({ url }: { url: string }) {
  const [a, set] = useState<number[][]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    fetch(url, { signal: ctrl.signal })
      .then((r) => r.arrayBuffer())
      .then((b) => {
        const samples = new Int16Array(b, 44),
          stride = Math.max(1, Math.floor(samples.length / 480));
        set(
          Array.from(
            { length: Math.min(480, Math.floor(samples.length / stride)) },
            (_, i) => [
              (i * stride) / 12000,
              Math.max(...samples.subarray(i * stride, (i + 1) * stride)) /
                32768,
            ],
          ),
        );
      })
      .catch(() => {});
    return () => ctrl.abort();
  }, [url]);
  return (
    <>
      {a.length > 0 && (
        <Trace data={a} name={t("Audio envelope", "Audio-Hüllkurve")} />
      )}
      <audio controls src={url} />
    </>
  );
}
function EventDetail({
  id,
  close,
  move,
}: {
  id: string;
  close: () => void;
  move: (i: number) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    path = "events/" + id,
    d = useData(path, 0),
    [err, error] = useState("");
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close}>
      <div className="bar">
        <button title={t("Previous", "Vorheriges")} onClick={() => move(-1)}>
          <ChevronLeft />
        </button>
        <button title={t("Next", "Nächstes")} onClick={() => move(1)}>
          <ChevronRight />
        </button>
        <strong>{d && date(d.utc, true)}</strong>
        <div className="push" />
        <button title={t("Close", "Schließen")} onClick={close}>
          <X />
        </button>
      </div>
      {d === null && (
        <p>{t("Event unavailable", "Ereignis nicht verfügbar")}</p>
      )}
      {d && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            try {
              await api(path, "PATCH", {
                classification: f.get("review") || null,
                notes: f.get("notes"),
                favorite: f.has("favorite"),
              });
              close();
            } catch {
              error(t("Could not save", "Speichern fehlgeschlagen"));
            }
          }}
        >
          <h2>{label(d.classification)}</h2>
          <p>
            {message(d.reason)} · {num(d.duration, 2)} s · {num(d.max_snr)} dB ·{" "}
            {num(d.doppler)} Hz
          </p>
          {d.has_png === 1 ? (
            <img
              className="plot"
              alt={t("Event spectrogram", "Spektrogramm")}
              src={mediaURL(path, "png")}
            />
          ) : (
            <p>{t("Image expired", "Bild abgelaufen")}</p>
          )}
          <div className="bar mono small">
            −4.5 kHz <div className="push" /> 0 Hz <div className="push" /> +4.5
            kHz
          </div>
          <p>
            {t(
              "Time runs upwards · includes context",
              "Zeit nach oben · mit Vor- und Nachlauf",
            )}
          </p>
          {d.trace?.length > 0 && (
            <div className="fields">
              {[1, 2].map((i) => (
                <Trace
                  key={i}
                  name={
                    (i === 1 ? "Δ Hz" : "SNR dB") +
                    " · 0–" +
                    num(d.trace.at(-1)[0], 2) +
                    " s"
                  }
                  data={d.trace.map((x: number[]) => [x[0], x[i]])}
                />
              ))}
            </div>
          )}
          {d.has_audio === 1 && <Sound url={mediaURL(path, "audio")} />}{" "}
          {d.has_iq === 1 && (
            <a href={mediaURL(path, "iq")} download={id + ".cf32"}>
              IQ ↓
            </a>
          )}
          <details>
            <summary>{t("Acquisition settings", "Empfangsparameter")}</summary>
            <pre>{JSON.stringify(d.parameters, null, 2)}</pre>
          </details>
          <div className="fields">
            <label>
              {t("Review", "Bewertung")}
              <select name="review" defaultValue={d.review || ""}>
                <option value="">{t("Unreviewed", "Ungeprüft")}</option>
                {classes
                  .filter((x) => x !== "Short Signal")
                  .map((x) => (
                    <option value={x} key={x}>
                      {label(x)}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              {t("Favorite", "Favorit")}
              <input
                type="checkbox"
                name="favorite"
                defaultChecked={!!d.favorite}
              />
            </label>
          </div>
          <label>
            {t("Notes", "Notizen")}
            <textarea name="notes" maxLength={4000} defaultValue={d.notes} />
          </label>
          {err}
          <button className="primary">
            {t("Save review", "Bewertung speichern")}
          </button>
        </form>
      )}
    </dialog>
  );
}
export function Events({
  compact = false,
  all,
}: {
  compact?: boolean;
  all?: () => void;
}) {
  const [filters, set] = useState<Row>({}),
    [id, open] = useState(""),
    [gallery, toggle] = useState(false),
    [offset, page] = useState(0),
    [rev, refresh] = useState(0);
  const query = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== ""),
    ).toString(),
    path = "events?" + query;
  const rows: Row[] =
    useData(
      path +
        "&limit=" +
        (compact ? 6 : 40) +
        "&offset=" +
        offset +
        "&rev=" +
        rev +
        (compact ? "&include_short=false" : ""),
      id ? 0 : 3000,
    ) || [];
  function filter(k: string, v: string) {
    page(0);
    set({ ...filters, [k]: v });
  }
  const input = (k: string, s: string, type = "number") => (
    <label key={k}>
      {s}
      <input
        step="any"
        type={type}
        value={filters[k] || ""}
        onChange={(e) => filter(k, e.target.value)}
      />
    </label>
  );
  return (
    <section>
      <div className="bar wrap">
        <h3>
          {compact
            ? t("Recent events", "Letzte Ereignisse")
            : t("Event archive", "Ereignisarchiv")}
        </h3>
        <div className="push" />
        {compact ? (
          <button onClick={all}>{t("View all", "Alle anzeigen")} →</button>
        ) : (
          <>
            <button
              title={t("Change view", "Ansicht ändern")}
              onClick={() => toggle(!gallery)}
            >
              {gallery ? <List /> : <Grid2x2 />}
            </button>
            {["csv", "json"].map((x) => (
              <a
                key={x}
                href={preview ? "#" : base + path + "&format=" + x}
                onClick={(e) => {
                  if (import.meta.env.MODE === "playground") {
                    e.preventDefault();
                    import("./playground").then((m) => m.exportRows(path, x));
                  }
                }}
              >
                <Download />
                {x.toUpperCase()}
              </a>
            ))}
          </>
        )}
      </div>
      {!compact && (
        <>
          <div className="bar wrap">
            <input
              type="search"
              placeholder={t("Search notes or ID", "Notizen oder ID")}
              value={filters.q || ""}
              onChange={(e) => filter("q", e.target.value)}
            />
            <select
              aria-label={t("Class", "Klasse")}
              value={filters.classification || ""}
              onChange={(e) => filter("classification", e.target.value)}
            >
              <option value="">{t("All classes", "Alle Klassen")}</option>
              <option value="Meteor">
                {t("Meteor candidates", "Meteorkandidaten")}
              </option>
              {classes.map((x) => (
                <option key={x} value={x}>
                  {label(x)}
                </option>
              ))}
            </select>
            {["favorite", "reviewed"].map((k, i) => (
              <button
                key={k}
                className={filters[k] ? "selected" : ""}
                onClick={() => filter(k, filters[k] ? "" : "true")}
              >
                {i ? t("Reviewed", "Geprüft") : <Star />}
              </button>
            ))}
            <button
              onClick={() => {
                set({});
                page(0);
              }}
            >
              {t("Clear", "Zurücksetzen")}
            </button>
          </div>
          <details>
            <summary>
              {t("Time, signal and sorting", "Zeitraum, Signal und Sortierung")}
            </summary>
            <div className="fields">
              {input("after", t("From UTC", "Ab UTC"), "datetime-local")}
              {input("before", t("Until UTC", "Bis UTC"), "datetime-local")}
              {input("snr", "SNR ≥ dB")}
              {input("min_duration", "Min s")}
              {input("max_duration", "Max s")}
              {input("min_doppler", "Min Hz")}
              {input("max_doppler", "Max Hz")}
              <select
                value={filters.sort || "utc"}
                onChange={(e) => filter("sort", e.target.value)}
              >
                {["utc", "max_snr", "doppler", "duration"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
              <button
                onClick={() =>
                  filter("order", filters.order === "asc" ? "desc" : "asc")
                }
              >
                {filters.order === "asc" ? "↑" : "↓"}
              </button>
            </div>
          </details>
        </>
      )}
      {!rows.length ? (
        <p>
          {t("No matching events yet.", "Noch keine passenden Ereignisse.")}
        </p>
      ) : gallery ? (
        <div className="gallery">
          {rows.map((r) => (
            <button key={r.id} onClick={() => open(r.id)}>
              {r.has_png === 1 && (
                <img
                  loading="lazy"
                  alt=""
                  src={mediaURL("events/" + r.id, "png")}
                />
              )}
              {label(r.review || r.classification)} · {date(r.utc)}
            </button>
          ))}
        </div>
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  prefs.zone || "UTC",
                  t("Classification", "Klasse"),
                  "SNR",
                  t("Duration", "Dauer"),
                  "Doppler",
                ].map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} onClick={() => open(r.id)}>
                  <td>
                    <button>{date(r.utc, !compact)}</button>
                  </td>
                  <td>
                    <span
                      className={
                        "dot c" + classes.indexOf(r.review || r.classification)
                      }
                    />
                    {label(r.review || r.classification)}{" "}
                    {r.favorite ? "★" : ""}
                    {r.review ? " ✓" : ""}
                  </td>
                  <td>{num(r.max_snr)} dB</td>
                  <td>{num(r.duration, 2)} s</td>
                  <td>{num(r.doppler, 0)} Hz</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!compact && (
        <div className="bar">
          <button disabled={!offset} onClick={() => page(offset - 40)}>
            ←
          </button>
          {offset + 1}–{offset + rows.length}
          <button disabled={rows.length < 40} onClick={() => page(offset + 40)}>
            →
          </button>
        </div>
      )}
      {id && (
        <EventDetail
          key={id}
          id={id}
          close={() => {
            open("");
            refresh(rev + 1);
          }}
          move={(i) => {
            const r = rows[rows.findIndex((x) => x.id === id) + i];
            if (r) open(r.id);
          }}
        />
      )}
    </section>
  );
}
