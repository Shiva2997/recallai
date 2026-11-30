import { describe, expect, it } from "vitest";
import { halfLifeText, pct, relativeTime } from "./utils";

describe("utils", () => {
  it("formats percentages", () => {
    expect(pct(0.734)).toBe("73%");
    expect(pct(null)).toBe("—");
  });
  it("formats half-lives", () => {
    expect(halfLifeText(0.5)).toBe("12 h");
    expect(halfLifeText(3.25)).toBe("3.3 days");
  });
  it("formats relative times", () => {
    const now = new Date("2026-01-01T00:00:00Z");
    expect(relativeTime("2026-01-01T03:00:00", now)).toBe("in 3 h");
    expect(relativeTime("2026-01-04T00:00:00", now)).toBe("in 3 days");
    expect(relativeTime("2025-12-31T23:30:00", now)).toBe("30 min ago");
  });
});
