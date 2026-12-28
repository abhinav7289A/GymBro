import { describe, expect, it } from "vitest";
import en from "./en.json";
import hi from "./hi.json";
import bn from "./bn.json";

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "string" ? [`${prefix}${k}`] : keys(v as object, `${prefix}${k}.`),
  );
}

function placeholders(obj: object): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  const walk = (o: object, p: string) => {
    for (const [k, v] of Object.entries(o)) {
      if (typeof v === "string") out[`${p}${k}`] = (v.match(/\{\w+\}/g) ?? []).sort();
      else walk(v as object, `${p}${k}.`);
    }
  };
  walk(obj, "");
  return out;
}

describe("language files", () => {
  it("have the same keys", () => {
    expect(keys(hi).sort()).toEqual(keys(en).sort());
    expect(keys(bn).sort()).toEqual(keys(en).sort());
  });

  it("use the same placeholders", () => {
    const base = placeholders(en);
    expect(placeholders(hi)).toEqual(base);
    expect(placeholders(bn)).toEqual(base);
  });

  it("have no empty strings", () => {
    const values = (o: object): string[] =>
      Object.values(o).flatMap((v) => (typeof v === "string" ? [v] : values(v as object)));
    for (const d of [en, hi, bn]) for (const v of values(d)) expect(v.trim()).not.toBe("");
  });
});
