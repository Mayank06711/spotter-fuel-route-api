"""
US Census Gazetteer place file -> city centroid lookup.

Why this exists
---------------
The supplied price CSV has no coordinates, only strings like
"I-44, EXIT 283 & US-69". Those are interchange descriptions, not street
addresses: a probe of 40 of them against the Census batch geocoder
returned 1 match. Street-level geocoding is therefore not viable here.

What is viable is the city + state pair, which is present and non-empty on
every one of the 8,151 rows. The Gazetteer place file maps those to a
centroid, offline and under a public-domain licence.

Accuracy
--------
A centroid is not the truck stop. The error is roughly the radius of the
town, typically a few miles, which is why the station corridor is matched
with a radius rather than a point test, and why every station records
whether its coordinates are street or city precision.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from pathlib import Path

import requests

GAZETTEER_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/"
    "{year}_Gazetteer/{year}_Gaz_place_national.zip"
)
DEFAULT_YEARS = (2024, 2023, 2022)

# Legal/statistical suffixes the Gazetteer appends to place names.
_LSAD = (
    r"(CDP|city|town|village|borough|municipality|township|comunidad"
    r"|zona urbana|plantation|gore|grant|location|reservation|purchase"
    r"|metropolitan government|consolidated government|unified government"
    r"|metro government)"
)


def name_variants(name: str) -> set[str]:
    """Expand one Gazetteer name into the forms a data file might use.

    'Nashville-Davidson metropolitan government (balance)' has to be
    reachable from the string 'Nashville'.
    """
    out = {name.strip()}
    stripped = re.sub(r"\s*\([^)]*\)", "", name).strip()
    out.add(stripped)
    for _ in range(2):  # 'Boise City city' needs two passes
        stripped = re.sub(rf"\s+{_LSAD}$", "", stripped, flags=re.I).strip()
        out.add(stripped)
    if "-" in stripped:
        out.add(stripped.split("-")[0].strip())
    return {value for value in out if value}


def lookup_keys(name: str) -> set[str]:
    """Normalised keys for a place name, covering common spelling drift.

    Handles 'Saint' vs 'St', 'Mc Calla' vs 'McCalla', punctuation and
    trailing 'City'.
    """
    text = name.strip().upper().replace(".", " ").replace("'", "")
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    saint_to_st = re.sub(r"^SAINT ", "ST ", text)
    keys = {
        text,
        saint_to_st,
        re.sub(r"^ST ", "SAINT ", text),
        text.replace(" ", ""),
        saint_to_st.replace(" ", ""),
    }
    if text.endswith(" CITY"):
        keys.add(text[: -len(" CITY")])
    return {key for key in keys if key}


def download(destination: Path, years: tuple[int, ...] = DEFAULT_YEARS) -> Path:
    """Fetch the Gazetteer archive, newest year that resolves."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0:
        return destination

    last_error: Exception | None = None
    for year in years:
        url = GAZETTEER_URL.format(year=year)
        try:
            response = requests.get(
                url, timeout=180, headers={"User-Agent": "spotter-fuel-route-api/1.0"}
            )
            response.raise_for_status()
        except requests.RequestException as exc:  # pragma: no cover - network
            last_error = exc
            continue
        destination.write_bytes(response.content)
        return destination

    raise RuntimeError(f"Could not download the Census Gazetteer: {last_error}")


def build_index(archive: Path) -> dict[tuple[str, str], tuple[float, float]]:
    """(state, normalised city) -> (latitude, longitude)."""
    with zipfile.ZipFile(archive) as bundle:
        member = next(n for n in bundle.namelist() if n.lower().endswith(".txt"))
        # The file is latin-1, not UTF-8; Puerto Rican place names break utf-8.
        text = bundle.read(member).decode("latin-1")

    index: dict[tuple[str, str], tuple[float, float]] = {}
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    for raw in reader:
        row = {k.strip(): (v.strip() if v else "") for k, v in raw.items()}
        try:
            point = (float(row["INTPTLAT"]), float(row["INTPTLONG"]))
        except (KeyError, ValueError):
            continue
        state = row.get("USPS", "")
        for variant in name_variants(row.get("NAME", "")):
            for key in lookup_keys(variant):
                index.setdefault((state, key), point)
    return index


def lookup(
    index: dict[tuple[str, str], tuple[float, float]], city: str, state: str
) -> tuple[float, float] | None:
    for key in lookup_keys(city):
        point = index.get((state.strip().upper(), key))
        if point is not None:
            return point
    return None
