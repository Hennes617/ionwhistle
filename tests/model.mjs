import test from "node:test";
import assert from "node:assert/strict";
import { hours, span, crop } from "../model.mjs";
test("UTC midnight and missing hours", () => {
  const rows = hours(
    [{ bucket: "2025-03-31T23", total: 7 }],
    Date.parse("2025-04-01T00:03Z"),
  );
  assert.equal(rows[22].total, 7);
  assert.equal(rows[23].total, 0);
});
test("Zoom preserves zero bin", () =>
  assert.deepEqual(crop([1, 2, 3, 4, 5], 2), [2, 3, 4]));
test("Elapsed time does not wrap at midnight", () =>
  assert.equal(span(93784), "26:03:04"));
import { autoFloor, displayClass } from "../model.mjs";
test("Automatic scale follows noise and leaves headroom", () => {
  assert.equal(autoFloor(-91.2), -98);
  assert.equal(autoFloor(-71.2), -78);
  assert.equal(displayClass("Short Signal"), "Kurzsignal · ungeprüft");
});
