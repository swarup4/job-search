"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import { Check, MapPin, Plus, Search, X } from "lucide-react";

import { Input } from "@/component/ui/field";
import { Button } from "@/component/ui/button";
import { cn } from "@/util/helper";

// A city entry, as the server writes it: "Bengaluru, IN".
const CITY = /^(.+), ([A-Z]{2})$/;
const MAX_OPTIONS = 6;
const MAX_CHIPS = 24;
// Noto Sans JP sits ~2px low in its line box; trimming to the cap height and baseline
// lets flex centring line up the letters, not the font's padding.
const UNDO_MS = 6000;

const belongs = (place, area) =>
  place.toLowerCase() === area.country.toLowerCase() ||
  place.endsWith(`, ${area.code}`);

const isWhole = (locations, area) =>
  locations.some((place) => place.toLowerCase() === area.country.toLowerCase());

const chosenCities = (locations, area) =>
  locations
    .filter((place) => place.endsWith(`, ${area.code}`))
    .map((place) => place.slice(0, -(area.code.length + 2)));

/** `locations` with `area`'s country swapped for these cities, or for the whole country
 * when there are none. Kept where the country was, so the selection does not jump. */
export function narrow(locations, area, cities) {
  const at = locations.findIndex((place) => belongs(place, area));
  const rest = locations.filter((place) => !belongs(place, area));
  const own = cities.length
    ? cities.map((city) => `${city}, ${area.code}`)
    : [area.country];
  rest.splice(at === -1 ? rest.length : at, 0, ...own);
  return rest;
}

/** The selection grouped by country, each entry with the text its chip shows. */
export function groupsOf(locations, countries) {
  const groups = new Map();
  for (const place of locations) {
    const code = place.match(CITY)?.[2];
    const area = countries.find((candidate) =>
      code
        ? candidate.code === code
        : candidate.country.toLowerCase() === place.toLowerCase(),
    );
    const key = area?.code ?? code ?? place;
    const group = groups.get(key) ?? { key, area, chips: [] };
    group.chips.push({
      value: place,
      text: area && !code ? `${area.country} · all cities` : place,
    });
    groups.set(key, group);
  }
  return [...groups.values()];
}

/** The dropdown's options: countries the query names, then cities it names (each
 * with its country). No query: the countries that have a city list. */
export function suggestionsFor(query, countries) {
  const term = query.trim().toLowerCase();
  if (!term) {
    return countries
      .filter((area) => area.cities.length)
      .slice(0, MAX_OPTIONS)
      .map((area) => ({ area }));
  }
  const rank = (text) => (text.toLowerCase().startsWith(term) ? 0 : 1);
  const named = countries
    .filter((area) => area.country.toLowerCase().includes(term))
    .sort((a, b) => rank(a.country) - rank(b.country))
    .slice(0, MAX_OPTIONS)
    .map((area) => ({ area }));
  const cities = countries
    .flatMap((area) =>
      area.cities
        .filter((city) => city.toLowerCase().includes(term))
        .map((city) => ({ area, city })),
    )
    .sort((a, b) => rank(a.city) - rank(b.city))
    .slice(0, MAX_OPTIONS);
  return [...named, ...cities];
}

/**
 * Type a country (or a city) and pick it. The country's cities then sit under the box
 * as + chips; each one clicked moves into Selected locations, and back out with its ×.
 */
export function LocationPicker({ locations, onChange, countries }) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [browsing, setBrowsing] = useState(null);
  // The last change, read out to screen readers; a removal also carries Undo.
  const [notice, setNotice] = useState(null);
  const box = useRef(null);
  const input = useRef(null);

  useEffect(() => {
    if (!open) return;
    const close = (event) => {
      if (!box.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, [open]);

  useEffect(() => {
    if (!notice?.previous) return;
    const timer = setTimeout(() => setNotice({ text: notice.text }), UNDO_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  function change(next, text, undoable = false) {
    onChange(next);
    setNotice({ text, previous: undoable ? locations : null });
  }

  function addCity(area, city) {
    const chosen = chosenCities(locations, area);
    if (chosen.includes(city)) return;
    // Taking a city while the whole country is in narrows the country to it.
    const whole = isWhole(locations, area);
    change(
      narrow(locations, area, [...chosen, city]),
      whole ? `Now only ${city}, ${area.code} in ${area.country}` : `${city}, ${area.code} added`,
      whole,
    );
  }

  function addWhole(area) {
    const chosen = chosenCities(locations, area);
    change(
      narrow(locations, area, []),
      chosen.length
        ? `All of ${area.country} replaces ${chosen.length} cit${chosen.length === 1 ? "y" : "ies"}`
        : `All of ${area.country} added`,
      chosen.length > 0,
    );
  }

  function pick(option) {
    setBrowsing(option.area);
    if (option.city) addCity(option.area, option.city);
    setQuery("");
    setOpen(false);
  }

  const term = query.trim().toLowerCase();
  const options = suggestionsFor(query, countries);
  const groups = groupsOf(locations, countries);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <span id="locations-label" className="text-13 font-medium">
          Locations
        </span>
        <div ref={box} className="relative">
          <Search
            aria-hidden
            className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            ref={input}
            role="combobox"
            aria-expanded={open}
            aria-controls="location-options"
            aria-labelledby="locations-label"
            aria-activedescendant={open && options[active] ? `location-option-${active}` : undefined}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActive(0);
              setOpen(true);
            }}
            onClick={() => setOpen(true)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                event.preventDefault();
                const step = event.key === "ArrowDown" ? 1 : -1;
                setOpen(true);
                setActive((at) => (at + step + options.length) % Math.max(options.length, 1));
              } else if (event.key === "Enter" && open && options[active]) {
                event.preventDefault();
                pick(options[active]);
              } else if (event.key === "Escape") {
                setOpen(false);
              }
            }}
            placeholder="Search a country or city — e.g. India, Bengaluru"
            className="pl-10"
          />
          {open ? (
            <ul
              id="location-options"
              role="listbox"
              aria-labelledby="locations-label"
              className="location-menu absolute top-full right-0 left-0 z-30 mt-1.5 max-h-80 overflow-y-auto rounded-sm border border-border bg-card py-1.5 shadow-raise"
            >
              {options.length ? (
                options.map((option, index) => {
                  const heading =
                    index === 0
                      ? term
                        ? option.city
                          ? "Cities"
                          : "Countries"
                        : "Suggested"
                      : option.city && !options[index - 1].city
                        ? "Cities"
                        : null;
                  return (
                    <Fragment key={`${option.area.code}:${option.city ?? ""}`}>
                      {heading ? (
                        <li
                          role="presentation"
                          className="px-3.5 pt-2 pb-1 text-[11.5px] font-medium tracking-wide text-muted-foreground uppercase"
                        >
                          {heading}
                        </li>
                      ) : null}
                      <li
                        id={`location-option-${index}`}
                        role="option"
                        aria-selected={index === active}
                        // mousedown, not click: it lands before the input loses focus.
                        onMouseDown={(event) => {
                          event.preventDefault();
                          pick(option);
                        }}
                        onMouseEnter={() => setActive(index)}
                        className={cn(
                          "mx-1.5 flex cursor-pointer items-center gap-2.5 rounded-sm px-2.5 py-2 text-[13.5px]",
                          index === active && "bg-primary-tint text-accent-foreground",
                        )}
                      >
                        <MapPin aria-hidden className="size-3.5 shrink-0 text-muted-foreground" />
                        <span className="truncate">
                          <Highlight text={option.city ?? option.area.country} term={term} />
                        </span>
                        <span className="ml-auto shrink-0 pl-3 text-[12px] text-muted-foreground">
                          {[
                            jobsLabel(
                              option.city
                                ? option.area.cityJobCounts?.[option.city]
                                : option.area.jobCount,
                            ),
                            option.city
                              ? option.area.country
                              : option.area.cities.length
                                ? `${option.area.cities.length} cities`
                                : "whole country",
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      </li>
                    </Fragment>
                  );
                })
              ) : (
                <li role="presentation" className="px-3.5 py-2.5 text-13 text-muted-foreground">
                  {term ? `No country or city matches “${query.trim()}”.` : "Type a country or a city."}
                </li>
              )}
            </ul>
          ) : null}
        </div>

        {browsing ? (
          <CityChips
            key={browsing.code}
            area={browsing}
            locations={locations}
            onAddCity={(city) => addCity(browsing, city)}
            onAddWhole={() => addWhole(browsing)}
            onClose={() => setBrowsing(null)}
          />
        ) : (
          <span className="text-[12px] text-muted-foreground">
            Pick a country to see its cities, then add the ones you want, or all of it.
          </span>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex min-h-7 items-center gap-2">
          <span id="selected-locations" className="text-13 font-medium">
            Selected locations
          </span>
          {locations.length ? (
            <span className="text-[12px] text-muted-foreground">{locations.length}</span>
          ) : null}
          <span className="grow" />
          {notice?.previous ? (
            <span className="text-[12.5px] text-muted-foreground">
              <span aria-hidden>{notice.text} · </span>
              <button
                type="button"
                onClick={() => {
                  onChange(notice.previous);
                  setNotice({ text: "Restored" });
                }}
                className="rounded-sm font-medium text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring/50"
              >
                Undo
              </button>
            </span>
          ) : locations.length ? (
            <button
              type="button"
              onClick={() =>
                change([], `Cleared ${locations.length} location${locations.length === 1 ? "" : "s"}`, true)
              }
              className="rounded-sm text-[12.5px] text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
            >
              Clear all
            </button>
          ) : null}
        </div>
        <p role="status" className="sr-only">
          {notice?.text}
        </p>
        {locations.length ? (
          <ul aria-labelledby="selected-locations" className="flex flex-wrap gap-2">
            {groups.flatMap((group) =>
              group.chips.map((chip) => (
                <li
                  key={chip.value}
                  className="location-chip btn-glass inline-flex h-8 items-center gap-1.5 rounded-full pr-1 pl-3 text-13 text-foreground transition-colors hover:border-primary"
                >
                  <MapPin aria-hidden className="size-3.5 text-muted-foreground" />
                  {group.area ? (
                    <button
                      type="button"
                      title={`Show ${group.area.country}'s cities`}
                      onClick={() => setBrowsing(group.area)}
                      className="rounded-sm outline-none hover:text-primary focus-visible:ring-2 focus-visible:ring-ring/50"
                    >
                      {chip.text}
                    </button>
                  ) : (
                    <span>{chip.text}</span>
                  )}
                  <button
                    type="button"
                    aria-label={`Remove ${chip.value}`}
                    onClick={() =>
                      change(
                        locations.filter((place) => place !== chip.value),
                        `Removed ${chip.text}`,
                        true,
                      )
                    }
                    className="grid size-6 place-items-center rounded-full text-muted-foreground outline-none hover:bg-secondary hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
                  >
                    <X className="size-3.5" />
                  </button>
                </li>
              )),
            )}
          </ul>
        ) : (
          <p className="rounded-(--field-radius) border border-dashed border-border px-3.5 py-3 text-13 text-muted-foreground">
            No locations yet. Search a country above, then add its cities or all of it.
          </p>
        )}
      </div>
    </div>
  );
}

function CityChips({ area, locations, onAddCity, onAddWhole, onClose }) {
  const [showAll, setShowAll] = useState(false);
  const whole = isWhole(locations, area);
  const chosen = chosenCities(locations, area);
  const left = area.cities.filter((city) => !chosen.includes(city));
  const shown = showAll ? left : left.slice(0, MAX_CHIPS);

  return (
    <div className="location-menu flex flex-col gap-3 rounded-(--field-radius) border border-border px-3.5 py-3">
      <div className="flex items-center gap-2">
        <MapPin aria-hidden className="size-4 text-primary" />
        <span className="text-[13.5px] font-medium">{area.country}</span>
        <span className="text-[12.5px] text-muted-foreground">
          {whole
            ? "· every city is searched"
            : chosen.length
              ? `· ${chosen.length} of ${area.cities.length} cities added`
              : area.cities.length
                ? `· ${area.cities.length} cities`
                : "· no city list"}
        </span>
        <span className="grow" />
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="size-7"
          aria-label={`Close ${area.country}'s cities`}
          onClick={onClose}
        >
          <X />
        </Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="soft"
          size="sm"
          disabled={whole}
          aria-label={
            whole
              ? `All of ${area.country} added`
              : withJobs(`Add all of ${area.country}`, area.jobCount)
          }
          className="h-8 rounded-full pr-2.5 pl-3.5 text-13"
          onClick={onAddWhole}
        >
          <span>All of {area.country}</span>
          <JobCount count={area.jobCount} />
          {whole ? <Check /> : <Plus />}
        </Button>
        {shown.map((city) => (
          <Button
            key={city}
            type="button"
            variant="outline"
            size="sm"
            aria-label={withJobs(`Add ${city}`, area.cityJobCounts?.[city])}
            className="h-8 rounded-full pr-2.5 pl-3.5 text-13"
            onClick={() => onAddCity(city)}
          >
            <span>{city}</span>
            <JobCount count={area.cityJobCounts?.[city]} />
            <Plus />
          </Button>
        ))}
        {left.length > shown.length ? (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-8 px-3 text-13"
            onClick={() => setShowAll(true)}
          >
            Show {left.length - shown.length} more
          </Button>
        ) : null}
      </div>
      {area.cities.length && !left.length ? (
        <span className="text-[12.5px] text-muted-foreground">Every listed city is added.</span>
      ) : null}
    </div>
  );
}

const compact = new Intl.NumberFormat("en", { notation: "compact" });

/** "42 jobs", or nothing for none: a known city with no stored jobs shows no count. */
const jobsLabel = (count) =>
  count ? `${compact.format(count)} job${count === 1 ? "" : "s"}` : null;

const withJobs = (label, count) => (count ? `${label}, ${jobsLabel(count)}` : label);

/** Live stored jobs there; hidden from screen readers, which hear it in the label. */
function JobCount({ count }) {
  if (!count) return null;
  return (
    <span
      aria-hidden
      className="inline-flex h-[18px] min-w-5 items-center justify-center rounded-full bg-foreground/10 px-1.5 text-[11.5px] leading-[18px] text-muted-foreground tabular-nums"
    >
      {compact.format(count)}
    </span>
  );
}

/** `text` with the part that matched the search picked out. */
function Highlight({ text, term }) {
  const at = term ? text.toLowerCase().indexOf(term) : -1;
  if (at < 0) return text;
  return (
    <>
      {text.slice(0, at)}
      <mark className="bg-transparent font-semibold text-primary">
        {text.slice(at, at + term.length)}
      </mark>
      {text.slice(at + term.length)}
    </>
  );
}
