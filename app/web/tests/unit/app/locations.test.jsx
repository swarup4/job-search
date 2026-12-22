import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { LocationPicker, groupsOf, narrow, suggestionsFor } from "@/component/LocationPicker";

const INDIA = { country: "India", code: "IN", cities: ["Bengaluru", "Hyderabad", "Pune"] };
const INDONESIA = { country: "Indonesia", code: "ID", cities: ["Jakarta"] };
const THAILAND = { country: "Thailand", code: "TH", cities: [] };
const COUNTRIES = [INDIA, INDONESIA, THAILAND];

function Harness({ start = [] }) {
    const [locations, setLocations] = useState(start);
    return (
        <>
            <LocationPicker locations={locations} onChange={setLocations} countries={COUNTRIES} />
            <div data-testid="value">{JSON.stringify(locations)}</div>
        </>
    );
}

const value = () => JSON.parse(screen.getByTestId("value").textContent);
const box = () => screen.getByRole("combobox");
const add = (name) => screen.getByRole("button", { name: `Add ${name}` });

describe("LocationPicker", () => {
    it("a picked country shows its cities as + chips that move into the selection", async () => {
        render(<Harness />);
        await userEvent.type(box(), "india");
        await userEvent.click(screen.getByRole("option", { name: /^India/ }));
        expect(box()).toHaveValue("");

        await userEvent.click(add("Bengaluru"));
        await userEvent.click(add("Hyderabad"));
        expect(value()).toEqual(["Bengaluru, IN", "Hyderabad, IN"]);
        expect(screen.queryByRole("button", { name: "Add Bengaluru" })).toBeNull();
        expect(screen.getByText("· 2 of 3 cities added")).toBeTruthy();

        await userEvent.click(screen.getByRole("button", { name: "Remove Hyderabad, IN" }));
        expect(add("Hyderabad")).toBeTruthy();
    });

    it("All of a country replaces its cities, with Undo", async () => {
        render(<Harness start={["Bengaluru, IN"]} />);
        await userEvent.click(screen.getByRole("button", { name: "Bengaluru, IN" }));
        await userEvent.click(screen.getByRole("button", { name: "Add all of India" }));
        expect(value()).toEqual(["India"]);
        expect(screen.getByRole("button", { name: "All of India added" })).toBeDisabled();

        await userEvent.click(screen.getByRole("button", { name: "Undo" }));
        expect(value()).toEqual(["Bengaluru, IN"]);
    });

    it("a city taken while the whole country is in narrows the country to it", async () => {
        render(<Harness start={["India"]} />);
        await userEvent.click(screen.getByRole("button", { name: "India · all cities" }));
        await userEvent.click(add("Pune"));
        expect(value()).toEqual(["Pune, IN"]);
        expect(screen.getByRole("status")).toHaveTextContent("Now only Pune, IN in India");
    });

    it("a city found by name is added straight away", async () => {
        render(<Harness />);
        await userEvent.type(box(), "beng");
        expect(screen.getByText("Beng", { selector: "mark" })).toBeTruthy();
        await userEvent.keyboard("{Enter}");
        expect(value()).toEqual(["Bengaluru, IN"]);
    });

    it("moves through the options with the arrow keys", async () => {
        render(<Harness />);
        await userEvent.type(box(), "ind");
        await userEvent.keyboard("{ArrowDown}");
        expect(screen.getByRole("option", { name: /^Indonesia/ })).toHaveAttribute("aria-selected", "true");
        await userEvent.keyboard("{Enter}");
        expect(add("Jakarta")).toBeTruthy();
    });

    it("a country with no city list can only be added whole", async () => {
        render(<Harness />);
        await userEvent.type(box(), "thai{Enter}");
        expect(screen.getByText("· no city list")).toBeTruthy();
        await userEvent.click(screen.getByRole("button", { name: "Add all of Thailand" }));
        expect(value()).toEqual(["Thailand"]);
    });

    it("lists the picks below, each removable, and Clear all can be undone", async () => {
        render(<Harness start={["Bengaluru, IN", "Hyderabad, IN", "Thailand"]} />);
        const selected = screen.getByRole("list", { name: "Selected locations" });
        expect(within(selected).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
            "Bengaluru, IN",
            "Hyderabad, IN",
            "Thailand · all cities",
        ]);
        await userEvent.click(screen.getByRole("button", { name: "Clear all" }));
        expect(value()).toEqual([]);
        await userEvent.click(screen.getByRole("button", { name: "Undo" }));
        expect(value()).toHaveLength(3);
    });

    it("shows each city's job count, with the + after the name", async () => {
        const counted = { ...INDIA, jobCount: 1250, cityJobCounts: { Bengaluru: 42, Pune: 1 } };
        render(<LocationPicker locations={[]} onChange={() => {}} countries={[counted]} />);
        await userEvent.type(box(), "india");
        expect(screen.getByRole("option", { name: /India/ })).toHaveTextContent("1.3K jobs · 3 cities");
        await userEvent.keyboard("{Enter}");

        const bengaluru = screen.getByRole("button", { name: "Add Bengaluru, 42 jobs" });
        expect(bengaluru).toHaveTextContent(/^Bengaluru42$/);
        expect(bengaluru.lastElementChild.tagName).toBe("svg");
        expect(screen.getByRole("button", { name: "Add Pune, 1 job" })).toBeTruthy();
        expect(screen.getByRole("button", { name: "Add Hyderabad" })).toHaveTextContent(/^Hyderabad$/);
        expect(screen.getByRole("button", { name: "Add all of India, 1.3K jobs" })).toBeTruthy();
    });

    it("says so when nothing matches", async () => {
        render(<Harness />);
        await userEvent.type(box(), "atlantis");
        expect(screen.getByText("No country or city matches “atlantis”.")).toBeTruthy();
    });
});

describe("suggestionsFor", () => {
    it("lists countries the query names, then cities", () => {
        expect(suggestionsFor("ind", COUNTRIES, []).map((o) => o.city ?? o.area.country)).toEqual(["India", "Indonesia"]);
        expect(suggestionsFor("ja", COUNTRIES, []).map((o) => o.city ?? o.area.country)).toEqual(["Jakarta"]);
        expect(suggestionsFor("n", COUNTRIES, []).map((o) => o.city ?? o.area.country)).toEqual([
            "India",
            "Indonesia",
            "Thailand",
            "Bengaluru",
            "Pune",
        ]);
    });

    it("with no query suggests the countries that have cities", () => {
        expect(suggestionsFor("", COUNTRIES).map((o) => o.area.country)).toEqual(["India", "Indonesia"]);
    });
});

describe("narrow", () => {
    it("swaps a whole country for its cities, in place", () => {
        expect(narrow(["Thailand", "India", "Remote"], INDIA, ["Bengaluru"])).toEqual(["Thailand", "Bengaluru, IN", "Remote"]);
    });

    it("goes back to the whole country when no city is left", () => {
        expect(narrow(["Bengaluru, IN", "Pune, IN", "Thailand"], INDIA, [])).toEqual(["India", "Thailand"]);
    });
});

describe("groupsOf", () => {
    it("keeps each country's cities together", () => {
        const rows = groupsOf(["Bengaluru, IN", "Thailand", "Pune, IN", "Remote"], COUNTRIES);
        expect(rows.map((row) => row.chips.map((chip) => chip.text))).toEqual([
            ["Bengaluru, IN", "Pune, IN"],
            ["Thailand · all cities"],
            ["Remote"],
        ]);
    });
});
