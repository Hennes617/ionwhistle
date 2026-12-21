// Keep archive values stable across language changes and localize at display time.
import { label, t } from "./core";

const german: Record<string, string> = {
  Ignored: "Ignoriert",
  Interrupted: "Abgebrochen",
  "Persistent carrier masked": "Dauerträger ausgeblendet",
  "Outside search band or masked":
    "Außerhalb des Suchbereichs oder ausgeblendet",
  "Holdoff after sustained signal": "Sperrzeit nach Dauersignal",
  "Broadband impulse": "Breitbandimpuls",
  "Stationary carrier": "Stationärer Träger",
  "Long, smooth track": "Lange, gleichmäßige Spur",
  "Ambiguous track": "Uneindeutige Spur",
  "Duration and SNR met": "Mindestdauer und Signal-Rausch-Abstand erreicht",
  "Receiver stopped during detection": "Empfang vor Spurende beendet",
  "RTL-TCP disconnected": "RTL-TCP-Verbindung getrennt",
  "RTL-TCP requires a private IPv4 address":
    "Für RTL-TCP ist eine private IPv4-Adresse erforderlich",
  "Invalid RTL-TCP header": "Ungültige RTL-TCP-Antwort",
  "Replay finished": "Wiedergabe beendet",
  "Sample gap": "Lücke im Datenstrom",
  "Simulated disconnect": "Simulierter Verbindungsabbruch",
  "stop/settings": "Stopp oder Einstellungsänderung",
  "unexpected restart": "Unerwarteter Neustart",
  "Install librtlsdr with support for your tuner":
    "Passende librtlsdr-Version für den Tuner installieren",
  "USB read failed": "Lesefehler am USB-Empfänger",
  "Duplicate RTL-SDR serial numbers": "Doppelte RTL-SDR-Seriennummern",
  "RTL-SDR not found. Check USB permissions and device mapping":
    "RTL-SDR fehlt. USB-Rechte und Gerätefreigabe prüfen",
  "RTL-SDR busy. Close other clients and check DVB kernel driver":
    "RTL-SDR belegt. Andere Programme schließen und DVB-Kerneltreiber prüfen",
  "USB device changed during selection. Rescan devices":
    "USB-Gerät während der Auswahl gewechselt. Erneut suchen",
  "USB reset failed": "USB-Puffer konnte nicht zurückgesetzt werden",
  available: "Verfügbar",
  "missing serial": "Seriennummer fehlt",
  "permission or busy": "Zugriff verweigert oder belegt",
  "busy or kernel driver": "Belegt oder vom Kerneltreiber beansprucht",
  "duplicate serial": "Doppelte Seriennummer",
  "Disk reserve reached": "Speicherreserve erreicht",
  "timed out": "Zeitüberschreitung",
};
const errors: Record<string, [string, string]> = {
  FileNotFoundError: [
    "Mount replay.cu8 before playback",
    "Vor der Wiedergabe replay.cu8 einbinden",
  ],
  ConnectionRefusedError: [
    "Connection refused. Check the RTL-TCP server and port.",
    "Verbindung abgelehnt. RTL-TCP-Server und Port prüfen.",
  ],
  ConnectionResetError: [
    "The server closed the connection.",
    "Der Server hat die Verbindung getrennt.",
  ],
  gaierror: [
    "Cannot resolve the receiver hostname.",
    "Der Empfängername konnte nicht aufgelöst werden.",
  ],
};
export function message(value?: string | null): string {
  if (!value) return "";
  if (Object.hasOwn(errors, value)) return t(...errors[value]);
  const translated = value
    .split(" · ")
    .map((part) => {
      if (Object.hasOwn(german, part)) return german[part];
      return label(part)
        .replace(/^Too short$/, "Zu kurz")
        .replace(
          /^(\d+) ms below (\d+) ms minimum$/,
          "$1 ms unter der Mindestdauer von $2 ms",
        )
        .replace(/^Below threshold of /, "Unter der Schwelle von ")
        .replace(/× merged$/, "× zusammengeführt");
    })
    .join(" · ");
  return t(value, translated);
}
