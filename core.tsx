/// <reference types="vite/client" />
import { useEffect, useState } from "react";
export type Row = Record<string, any>;
export const base = "/api/v1/";
export async function api(path: string, method = "GET", body?: unknown) {
  if (import.meta.env.MODE === "playground")
    return (await import("./playground")).request(path, method, body);
  const r = await fetch(base + path, {
    method,
    headers: { "X-Station": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail;
    throw Error(
      Array.isArray(d)
        ? d.map((x) => x.loc.slice(1).join(".") + " " + x.msg).join(", ")
        : d || String(r.status),
    );
  }
  return r.json();
}
export function useData(path: string, interval = 5000) {
  const [state, set] = useState<any>();
  useEffect(() => {
    let active = true,
      t: number;
    set(undefined);
    async function run() {
      try {
        const data = await api(path);
        if (active) set(data);
      } catch {
        if (active) set(null);
      } finally {
        if (active && interval) t = window.setTimeout(run, interval);
      }
    }
    run();
    return () => {
      active = false;
      clearTimeout(t);
    };
  }, [path, interval]);
  return state;
}
export let de = false;
export function locale(lang: string) {
  de = lang === "de";
  document.documentElement.lang = lang;
}
export function t(en: string, german: string) {
  return de ? german : en;
}
export function num(v: number, d = 1) {
  return v == null
    ? "—"
    : Number(v).toLocaleString(t("en-GB", "de-DE"), {
        minimumFractionDigits: d,
        maximumFractionDigits: d,
      });
}
export function date(v: string, day = false) {
  return new Date(v).toLocaleString(t("en-GB", "de-DE"), {
    timeZone: prefs.zone || "UTC",
    ...(day ? { day: "2-digit", month: "short" } : {}),
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}
export const classes = [
  "Probable Meteor",
  "Possible Meteor",
  "Short Signal",
  "Aircraft-like Reflection",
  "Interference",
  "Unknown",
];
export function label(x: string) {
  return t(
    x,
    [
      "Wahrscheinlicher Meteor",
      "Möglicher Meteor",
      "Kurzsignal",
      "Flugzeugähnliche Reflexion",
      "Störung",
      "Unbekannt",
    ][classes.indexOf(x)] || x,
  );
}
export function download(data: unknown, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
export const preview = import.meta.env.MODE === "playground";
export const prefs = preview ? sessionStorage : localStorage;
export function mediaURL(path: string, kind: "png" | "audio" | "iq") {
  if (!preview) return base + path + "/" + kind;
  return (
    "./samples/" +
    path.split("/")[1].split("-")[0] +
    "." +
    { png: "png", audio: "wav", iq: "cf32" }[kind]
  );
}
