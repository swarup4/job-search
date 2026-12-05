import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MONTHS, PRESENT, ago, cn, initials, joinMonthYear, splitMonthYear } from "@/util/helper";

describe("cn", () => {
    it("lets a later conflicting Tailwind class win", () => {
        expect(cn("p-2 text-sm", "p-4")).toBe("text-sm p-4");
    });

    it("drops falsy values and flattens conditionals", () => {
        expect(cn("a", false, null, undefined, 0, "", { b: true, c: false }, ["d"])).toBe("a b d");
    });

    it("returns an empty string for nothing", () => {
        expect(cn()).toBe("");
    });
});

describe("initials", () => {
    it.each([
        ["Jane Doe", "JD"],
        ["jane doe", "JD"],
        ["Jane Q Public", "JQ"],
        ["Jane", "J"],
        ["  Jane   Doe  ", "JD"],
    ])("%j -> %s", (name, expected) => {
        expect(initials(name)).toBe(expected);
    });

    it.each([[""], [null], [undefined], ["   "]])("falls back to ? for %j", (name) => {
        expect(initials(name)).toBe("?");
    });
});

describe("constants", () => {
    it("has twelve three-letter months in order", () => {
        expect(MONTHS).toHaveLength(12);
        expect(MONTHS[0]).toBe("Jan");
        expect(MONTHS[11]).toBe("Dec");
    });

    it("marks an ongoing role as Present", () => {
        expect(PRESENT).toBe("Present");
    });
});

describe("splitMonthYear", () => {
    it.each([
        ["Mar 2021", { month: "Mar", year: "2021" }],
        ["  Dec   1999 ", { month: "Dec", year: "1999" }],
        ["2020", { month: "", year: "2020" }],
    ])("parses %j", (value, expected) => {
        expect(splitMonthYear(value)).toEqual(expected);
    });

    it.each([
        [""],
        [null],
        [undefined],
        ["March 2021"],
        ["mar 2021"],
        ["Present"],
        ["21"],
        ["Mar 2021 extra"],
        ["20201"],
    ])("returns empty parts for unparseable %j", (value) => {
        expect(splitMonthYear(value)).toEqual({ month: "", year: "" });
    });

    it("round-trips with joinMonthYear", () => {
        const { month, year } = splitMonthYear("Jul 2018");
        expect(joinMonthYear(month, year)).toBe("Jul 2018");
    });
});

describe("joinMonthYear", () => {
    it("joins month and year", () => {
        expect(joinMonthYear("Mar", "2021")).toBe("Mar 2021");
    });

    it("keeps a bare year when there is no month", () => {
        expect(joinMonthYear("", "2021")).toBe("2021");
        expect(joinMonthYear(null, " 2021 ")).toBe("2021");
    });

    it("is empty without a year, even with a month", () => {
        expect(joinMonthYear("Mar", "")).toBe("");
        expect(joinMonthYear("Mar", "   ")).toBe("");
        expect(joinMonthYear("Mar", undefined)).toBe("");
    });
});

describe("ago", () => {
    const NOW = new Date("2026-06-15T12:00:00Z");

    beforeEach(() => {
        vi.useFakeTimers();
        vi.setSystemTime(NOW);
    });

    afterEach(() => {
        vi.useRealTimers();
    });

    const minus = (ms) => new Date(NOW.getTime() - ms).toISOString();
    const MIN = 60_000;

    it.each([[null], [undefined], [""], [0]])("is null for %j", (value) => {
        expect(ago(value)).toBeNull();
    });

    it("says just now under a minute", () => {
        expect(ago(minus(20_000))).toBe("just now");
    });

    it("treats a future timestamp as just now", () => {
        expect(ago(new Date(NOW.getTime() + 10 * MIN).toISOString())).toBe("just now");
    });

    it.each([
        [1, "1m ago"],
        [59, "59m ago"],
        [60, "1h ago"],
        [90, "2h ago"],
        [23 * 60, "23h ago"],
        [24 * 60, "1d ago"],
        [6 * 24 * 60, "6d ago"],
        [12 * 24 * 60, "12d ago"],
    ])("%i minutes ago -> %s", (minutes, expected) => {
        expect(ago(minus(minutes * MIN))).toBe(expected);
    });

    it("falls back to a date after a month", () => {
        const stamp = minus(31 * 24 * 60 * MIN);
        expect(ago(stamp)).toBe(new Date(stamp).toLocaleDateString(undefined, { dateStyle: "medium" }));
    });

    it("accepts epoch milliseconds", () => {
        expect(ago(NOW.getTime() - 5 * MIN)).toBe("5m ago");
    });
});
