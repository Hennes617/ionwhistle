export const labels = [
  "Probable Meteor",
  "Possible Meteor",
  "Aircraft-like Reflection",
  "Interference",
  "Unknown",
];
export function span(seconds) {
  const t = Math.max(0, Math.floor(seconds));
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, t % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}
export function hours(rows, now) {
  return Array.from({ length: 24 }, (_, i) => {
    const bucket = new Date(now - (23 - i) * 3600000)
      .toISOString()
      .slice(0, 13);
    return (
      rows.find((r) => r.bucket === bucket) || {
        bucket,
        total: 0,
        candidates: 0,
        confirmed: 0,
      }
    );
  });
}
export function crop(data, zoom) {
  const n = Math.floor(data.length / 2 / zoom);
  const mid = Math.floor(data.length / 2);
  return data.slice(mid - n, mid + n + 1);
}
export function autoFloor(noise) {
  return Math.round(noise - 7);
}
export function displayClass(name) {
  return name === "Short Signal" ? "Kurzsignal · ungeprüft" : name;
}
