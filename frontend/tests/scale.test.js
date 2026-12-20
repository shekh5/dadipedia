import test from "node:test";
import assert from "node:assert/strict";
import { scaleValue } from "../src/scale.js";

test("servings preserve ranges, fractions, and missing values", () => {
  assert.equal(scaleValue("4-5 chammach", 2), "8-10 chammach");
  assert.equal(scaleValue("~1/8 tsp", 2), "~¼ tsp");
  assert.equal(scaleValue("~1/8 tsp", 0.5), "~0.0625 tsp");
  assert.equal(scaleValue("500 ml", 2), "1 litre");
  assert.equal(scaleValue(null, 2), null);
});
