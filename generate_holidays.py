"""
Lighthouse B — Statutory Holiday ICS Generator
Fetches statutory holidays from canada-holidays.ca API and generates
province-specific ICS files for ON, BC, AB, QC, NL, plus a merged calendar.

Run this script to regenerate ICS files. Set up as a scheduled task
or GitHub Action to run automatically every January 1.

Usage: python generate_holidays.py
"""

import urllib.request
import json
import os
from datetime import date, timedelta

# Provinces Lighthouse B operates in
PROVINCES = {
    "ON": "Ontario",
    "BC": "British Columbia",
    "AB": "Alberta",
    "QC": "Quebec",
    "NL": "Newfoundland & Labrador",
}

# Always generate current year + next year — no manual updates needed
YEARS = [date.today().year, date.today().year + 1]

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))

# Holidays to EXCLUDE per province.
# canada-holidays.ca includes regional/civic NL holidays that are NOT in
# Lighthouse B's statutory holiday registry (per Keriann Keith's registry, Aug 2026).
# Boxing Day is ON-only per the registry.
PROVINCE_EXCLUDE = {
    "NL": {
        "Saint Patrick's Day",
        "Saint George's Day",
        "Discovery Day",
        "Orangemen's Day",
        "Regatta Day",
        "Boxing Day",
    },
}

# Name aliases: normalize holiday names for the merged calendar so that
# equivalent holidays in different provinces are grouped as one event.
# e.g. NL calls Canada Day "Memorial Day" — same date, same meaning.
NAME_ALIASES = {
    "Memorial Day": "Canada Day",
}


def fetch_holidays(province: str, year: int) -> list:
    """Fetch statutory holidays from canada-holidays.ca API."""
    url = f"https://canada-holidays.ca/api/v1/provinces/{province}?year={year}"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            data = json.loads(response.read().decode())
            return data.get("province", {}).get("holidays", [])
    except Exception as e:
        print(f"  Warning: Could not fetch {province} {year}: {e}")
        return []


def normalize_apostrophes(text: str) -> str:
    """Normalize curly/smart apostrophes to straight ones for reliable comparison."""
    return text.replace("’", "'").replace("‘", "'")


def filter_holidays(holidays: list, province_code: str) -> list:
    """Remove holidays not in Lighthouse B's registry for this province."""
    excluded = PROVINCE_EXCLUDE.get(province_code, set())
    return [h for h in holidays if normalize_apostrophes(h.get("nameEn", "")) not in excluded]


def normalize_name(name: str) -> str:
    """Apply name aliases so equivalent holidays across provinces are grouped."""
    return NAME_ALIASES.get(normalize_apostrophes(name), normalize_apostrophes(name))


def format_date(date_str: str) -> str:
    """Convert YYYY-MM-DD to YYYYMMDD for ICS format."""
    return date_str.replace("-", "")


def next_day(date_str: str) -> str:
    """Get the next day in YYYYMMDD format (for DTEND of all-day events)."""
    d = date.fromisoformat(date_str)
    return (d + timedelta(days=1)).strftime("%Y%m%d")


def generate_ics(province_code: str, province_name: str, all_holidays: list) -> str:
    """Generate ICS file content for a single province."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Lighthouse B//Statutory Holidays//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{province_name} Statutory Holidays",
        f"X-WR-CALDESC:Lighthouse B statutory holidays for {province_name} employees",
        "REFRESH-INTERVAL;VALUE=DURATION:P7D",
        "X-PUBLISHED-TTL:P7D",
    ]

    for holiday in all_holidays:
        date_str = holiday.get("observedDate") or holiday.get("date")
        name = holiday.get("nameEn", "Holiday")
        uid = f"{date_str}-{province_code}-{holiday.get('id')}@lighthouseb.com"

        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTART;VALUE=DATE:{format_date(date_str)}",
            f"DTEND;VALUE=DATE:{next_day(date_str)}",
            f"SUMMARY:{name}",
            f"DESCRIPTION:Lighthouse B statutory holiday for {province_name} employees.",
            "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE",
            "END:VEVENT",
        ]

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def generate_merged_ics(province_holidays: dict) -> str:
    """
    Generate a single merged ICS across all provinces.
    - Holidays shared by all provinces: shown as-is (e.g. "Labour Day")
    - Holidays shared by some: shown with province codes (e.g. "Remembrance Day (BC, AB, NL)")
    - Holidays unique to one province: shown with province code (e.g. "BC Day (BC)")
    Holidays with different names on the same date (e.g. Canada Day / Memorial Day)
    are normalized via NAME_ALIASES and merged into one event.
    """
    all_codes = list(province_holidays.keys())
    total_provinces = len(all_codes)

    # Build map: (date, normalized_name) -> {province_code: original_name, ...}
    event_map = {}   # (date, name) -> set of province codes
    event_ids = {}   # (date, name) -> holiday id (for UID)

    for code, holidays in province_holidays.items():
        for h in holidays:
            date_str = h.get("observedDate") or h.get("date")
            raw_name = h.get("nameEn", "Holiday")
            name = normalize_name(raw_name)
            key = (date_str, name)
            if key not in event_map:
                event_map[key] = set()
                event_ids[key] = h.get("id")
            event_map[key].add(code)

    # Sort events by date then name
    sorted_events = sorted(event_map.items(), key=lambda x: (x[0][0], x[0][1]))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Lighthouse B//Statutory Holidays//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Lighthouse B Statutory Holidays",
        "X-WR-CALDESC:Statutory holidays for all Lighthouse B provinces (ON, BC, AB, QC, NL)",
        "REFRESH-INTERVAL;VALUE=DURATION:P7D",
        "X-PUBLISHED-TTL:P7D",
    ]

    for (date_str, name), codes in sorted_events:
        codes_sorted = sorted(codes)
        uid = f"{date_str}-MERGED-{event_ids[(date_str, name)]}@lighthouseb.com"

        if len(codes) == total_provinces:
            summary = name
            description = "Statutory holiday observed in all Lighthouse B provinces."
        elif len(codes) == 1:
            summary = f"{name} ({codes_sorted[0]})"
            description = f"Statutory holiday for {PROVINCES[codes_sorted[0]]} employees only."
        else:
            codes_str = ", ".join(codes_sorted)
            summary = f"{name} ({codes_str})"
            description = f"Statutory holiday for {codes_str} employees."

        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTART;VALUE=DATE:{format_date(date_str)}",
            f"DTEND;VALUE=DATE:{next_day(date_str)}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{description}",
            "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE",
            "END:VEVENT",
        ]

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)


def main():
    print("Lighthouse B — Statutory Holiday ICS Generator")
    print("=" * 50)
    print(f"Generating holidays for years: {YEARS}")

    province_holidays = {}

    for code, name in PROVINCES.items():
        print(f"\nProcessing {name} ({code})...")
        all_holidays = []

        for year in YEARS:
            holidays = fetch_holidays(code, year)
            filtered = filter_holidays(holidays, code)
            removed = len(holidays) - len(filtered)
            print(f"  {year}: {len(filtered)} holidays kept"
                  + (f" ({removed} excluded)" if removed else ""))
            all_holidays.extend(filtered)

        if not all_holidays:
            print(f"  Skipping {code} — no data returned.")
            continue

        province_holidays[code] = all_holidays

        ics_content = generate_ics(code, name, all_holidays)
        filename = os.path.join(OUTPUT_DIR, f"{code}-StatutoryHolidays.ics")
        with open(filename, "wb") as f:
            f.write(ics_content.encode("utf-8"))
        print(f"  Saved: {filename}")

    # Generate merged calendar
    print("\nGenerating merged calendar...")
    merged_content = generate_merged_ics(province_holidays)
    merged_filename = os.path.join(OUTPUT_DIR, "Merged-StatutoryHolidays.ics")
    with open(merged_filename, "wb") as f:
        f.write(merged_content.encode("utf-8"))
    print(f"  Saved: {merged_filename}")

    print("\nDone! Import or subscribe to the .ics files in Confluence Team Calendars.")


if __name__ == "__main__":
    main()
