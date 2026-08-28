"""
Lighthouse B — Statutory Holiday ICS Generator
Fetches statutory holidays from canada-holidays.ca API and generates
province-specific ICS files for ON, BC, AB, QC, NL.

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

# Years to include (update this list annually or make it dynamic)
YEARS = [2026, 2027]

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))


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


def format_date(date_str: str) -> str:
    """Convert YYYY-MM-DD to YYYYMMDD for ICS format."""
    return date_str.replace("-", "")


def next_day(date_str: str) -> str:
    """Get the next day in YYYYMMDD format (for DTEND of all-day events)."""
    d = date.fromisoformat(date_str)
    return (d + timedelta(days=1)).strftime("%Y%m%d")


def generate_ics(province_code: str, province_name: str, all_holidays: list) -> str:
    """Generate ICS file content for a province."""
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


def main():
    print("Lighthouse B — Statutory Holiday ICS Generator")
    print("=" * 50)

    for code, name in PROVINCES.items():
        print(f"\nProcessing {name} ({code})...")
        all_holidays = []

        for year in YEARS:
            holidays = fetch_holidays(code, year)
            print(f"  {year}: {len(holidays)} holidays fetched")
            all_holidays.extend(holidays)

        if not all_holidays:
            print(f"  Skipping {code} — no data returned.")
            continue

        ics_content = generate_ics(code, name, all_holidays)
        filename = os.path.join(OUTPUT_DIR, f"{code}-StatutoryHolidays.ics")

        with open(filename, "wb") as f:
            f.write(ics_content.encode("utf-8"))

        print(f"  Saved: {filename}")

    print("\nDone! Import or subscribe to the .ics files in Confluence Team Calendars.")


if __name__ == "__main__":
    main()
