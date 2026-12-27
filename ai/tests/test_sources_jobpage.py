"""Reading a job page that marks its fields with `itemprop`, against the shapes the
SuccessFactors sites answered with on 2026-12-27. JSON-LD is in test_sources_sitemap.py."""

from __future__ import annotations

import pytest

from sources.jobpage import read

URL = "https://careers.acme.com/job/Bengaluru-AI-Engineer-IND-560035/1380509955/"
TITLE = '<h1><span itemprop="title">AI  Engineer\n </span></h1>'
BODY = '<span itemprop="description"><p>Build <b>things</b>.</p></span>'


def meta(**fields: str) -> str:
    return "".join(f'<meta itemprop="{key}" content="{value}">' for key, value in fields.items())


def label(name: str, value: str) -> str:
    return f'<div><span class="joblayouttoken-label">{name}: </span><span>{value}</span></div>'


def line(text: str) -> str:
    return f'<div class="joblayouttoken"><p>{text}</p></div>'


@pytest.mark.parametrize(
    ("place", "location", "country"),
    [
        (meta(streetAddress="Bangalore, IN"), "Bangalore, India", "India"),
        (meta(streetAddress="Kochi, KL, IN, 682303"), "Kochi, KL, India", "India"),
        # The last country named wins, or California would be in Canada.
        (meta(streetAddress="San Jose, CA, US, 95110"), None, "United States"),
        (meta(streetAddress="IN"), "India", "India"),
        (
            meta(addressLocality="Pune", addressRegion="INDI", addressCountry="IN"),
            "Pune, India",
            "India",
        ),
        (label("Job Location", "Bangalore, IND"), "Bangalore, India", "India"),
        (
            label("Job Location", "Bangalore, IND | Singapore, SGP"),
            "Bangalore, India; Singapore, Singapore",
            None,
        ),
        # Fujitsu names cities alone, and a city that is not known names no country.
        (label("Job Location", "Bangalore, Pune"), "Bangalore, Pune, India", "India"),
        (label("Job Location", "Berlin"), "Berlin", None),
        # A country that is named is never overruled by a city.
        (label("Job Location", "Hyderabad, PAK"), "Hyderabad, Pakistan", "Pakistan"),
        # Wipro names the country in the address alone.
        (
            label("City", "Bengaluru") + label("State/Province", "Karnataka"),
            "Bengaluru, Karnataka, India",
            "India",
        ),
        (line("AI Engineer") + line("India") + line("Noida, Uttar Pradesh"), "India", "India"),
        ("", "", None),
    ],
)
def test_reads_the_place(place: str, location: str | None, country: str | None) -> None:
    posting = read(TITLE + place + BODY, URL, "Acme", "1380509955")
    assert posting.country == country
    if location is not None:
        assert posting.location == location


def test_reads_the_rest() -> None:
    second = '<span itemprop="description">Second part</span>'
    page = TITLE + meta(datePosted="Fri Dec 18 02:00:00 UTC 2026") + BODY + second
    posting = read(page, URL, "Acme", "1380509955")
    assert (posting.refId, posting.title, posting.company) == ("1380509955", "AI Engineer", "Acme")
    assert "<b>things</b>" in posting.html and "Second part" in posting.html
    assert (
        posting.postedAt is not None and posting.postedAt.isoformat() == "2026-12-18T02:00:00+00:00"
    )


def test_an_ambiguous_date_is_left_out() -> None:
    page = TITLE + meta(datePosted="06/05/2026") + BODY
    assert read(page, URL, "Acme", "1").postedAt is None


@pytest.mark.parametrize("page", ["", TITLE, BODY, TITLE + '<i itemprop="description"> </i>'])
def test_a_page_without_a_posting_is_refused(page: str) -> None:
    with pytest.raises(ValueError):
        read(page, URL, "Acme", "1")
