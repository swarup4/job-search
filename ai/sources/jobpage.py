"""One job's own page as a `Posting`, read from the schema.org `JobPosting` data that
careers sites publish for search engines: a JSON-LD block, or marks on the page itself.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from html import unescape
from typing import Any

from bs4 import BeautifulSoup

from sources.base import JOB_TYPES, Posting, plain_text
from sources.feed import country_name, is_country

# What a page that is not a usable posting raises.
UNREADABLE = (LookupError, TypeError, ValueError, AttributeError)

_JSON = re.compile(
    r"<script[^>]*application/ld(?:\+|&#x2B;|&#43;)json[^>]*>(.*?)</script>",
    re.DOTALL | re.IGNORECASE,
)
# SuccessFactors writes "Fri Dec 18 02:00:00 UTC 2026". A date like 06/05/2026 is left
# out, because nothing says which number is the month.
_DATES = ("%a %b %d %H:%M:%S UTC %Y", "%Y/%m/%d", "%d-%b-%Y")
# Wipro writes the country into the address only: `…-IND-560035/1380509955/`.
_CODE = re.compile(r"-([A-Z]{3})(?=[-/])")
# Fujitsu names cities and never a country.
# shortcut: India only, add a country's cities when a board that needs them is read.
_INDIAN_CITY = re.compile(
    r"\b(?:Bengaluru|Bangalore|Hyderabad|Pune|Mumbai|Chennai|Noida|Gurugram|Gurgaon|New Delhi"
    r"|Kolkata|Coimbatore|Ahmedabad|Kochi|Thiruvananthapuram|Trivandrum)\b",
    re.IGNORECASE,
)


def read(page: str, url: str, company: str, ref: str) -> Posting:
    """`ref` identifies the job when the page gives no reference of its own."""
    return from_data(json_ld(page) or _marked(page, url), url, company, ref)


def from_data(data: dict[str, Any], url: str, company: str, ref: str) -> Posting:
    """`data` has the names schema.org gives the fields of a `JobPosting`."""
    html = data["description"]
    if not plain_text(html).strip():
        raise ValueError("the posting has no description")
    location, country = _place(data.get("jobLocation"))

    reference = data.get("identifier")
    if isinstance(reference, dict):
        reference = reference.get("value")
    kind = data.get("employmentType")
    return Posting(
        refId=str(reference or ref),
        title=unescape(data["title"]).strip(),
        company=company,
        location=location,
        country=country,
        jobType=JOB_TYPES.get(re.sub("[_-]", " ", kind.lower())) if isinstance(kind, str) else None,
        workMode="remote" if data.get("jobLocationType") == "TELECOMMUTE" else None,
        postedAt=_date(data.get("datePosted")),
        listingUrl=url,
        html=html,
    )


def _date(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        date = datetime.fromisoformat(text)
        return date if date.tzinfo else date.replace(tzinfo=UTC)
    except ValueError:
        pass
    for shape in _DATES:
        try:
            return datetime.strptime(text, shape).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def json_ld(page: str) -> dict[str, Any] | None:
    for block in _JSON.findall(page):
        try:
            # Not strict: some descriptions carry raw line breaks.
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for item in _many(data):
            for entry in _many(item.get("@graph", item) if isinstance(item, dict) else item):
                if isinstance(entry, dict) and entry.get("@type") == "JobPosting":
                    return entry
    return None


def _marked(page: str, url: str) -> dict[str, Any]:
    """The same fields from a SuccessFactors page, which marks them with `itemprop`."""
    soup = BeautifulSoup(page, "html.parser")
    title = soup.select_one("[itemprop=title]")
    # Wipro splits one description over several elements.
    parts = soup.select("[itemprop=description]")
    if title is None or not parts:
        raise ValueError("the page has no JobPosting data")
    marked = {tag["itemprop"]: tag["content"] for tag in soup.select("meta[itemprop][content]")}
    return {
        "title": " ".join(title.get_text().split()),
        "description": "\n".join(str(part) for part in parts),
        "datePosted": marked.get("datePosted"),
        "jobLocation": {"address": _address(soup, marked, url)},
    }


def _address(soup: BeautifulSoup, marked: dict[str, Any], url: str) -> list[dict[str, str]]:
    if marked.get("addressLocality"):
        return [{key: marked.get(key, "") for key in ("addressLocality", "addressCountry")}]
    if marked.get("streetAddress"):
        return [_split(marked["streetAddress"])]

    labels = {}
    for label in soup.select(".joblayouttoken-label"):
        name = label.get_text(strip=True)
        whole = " ".join(label.parent.get_text(" ").split()) if label.parent else ""
        labels[name.rstrip(":").lower()] = whole.removeprefix(name).strip()
    if labels.get("job location"):
        places = [_split(place) for place in labels["job location"].split("|")]
        if not any(place["addressCountry"] for place in places):
            for place in places:
                if _INDIAN_CITY.search(place["addressLocality"]):
                    place["addressCountry"] = "India"
        return places
    if labels.get("city"):
        codes = [name for code in _CODE.findall(url) if (name := country_name(code))]
        return [
            {
                "addressLocality": labels["city"],
                "addressRegion": labels.get("state/province", ""),
                "addressCountry": codes[-1] if codes else "",
            }
        ]
    # HCLTech shows "Chennai, India" on a line of its own, with nothing to say what it is.
    for line in soup.select(".joblayouttoken"):
        address = _split(" ".join(line.get_text(" ").split()))
        if address.get("addressCountry") and len(address["addressLocality"]) < 80:
            return [address]
    return []


def _split(place: str) -> dict[str, str]:
    """ "Kochi, KL, IN, 682303" as its city and country. The country is the last part that
    names one, since "CA, US" is California."""
    parts = [part.strip() for part in place.split(",") if part.strip()]
    for index in range(len(parts) - 1, -1, -1):
        country = _country(parts[index])
        if country:
            return {"addressLocality": ", ".join(parts[:index]), "addressCountry": country}
    return {"addressLocality": ", ".join(parts), "addressCountry": ""}


def _country(text: str) -> str | None:
    if len(text) in (2, 3):
        return country_name(text)
    return text if is_country(text) else None


def _place(found: Any) -> tuple[str, str | None]:
    """Every place as text, and the country when they share one. Otherwise each place
    keeps its own, so a job in India and Singapore still reads as being in India."""
    places: list[tuple[str, str]] = []
    for address in _addresses(found):
        country = address.get("addressCountry") or ""
        if isinstance(country, dict):
            country = country.get("name") or ""
        parts = [address.get("addressLocality"), address.get("addressRegion")]
        name = ", ".join(dict.fromkeys(part.strip() for part in parts if part))
        places.append((name, country_name(country) or country))

    countries = {country for _, country in places if country}
    if len(countries) == 1:
        [country] = countries
        location = "; ".join(dict.fromkeys(name for name, _ in places if name))
        if country not in location:
            location = f"{location}, {country}" if location else country
        return location, country
    return "; ".join(dict.fromkeys(", ".join(filter(None, place)) for place in places)), None


def _addresses(found: Any) -> Iterator[dict[str, Any]]:
    for place in _many(found):
        yield from _many(place.get("address"))


def _many(value: Any) -> list[Any]:
    """schema.org allows one of a thing, or a list of them."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
