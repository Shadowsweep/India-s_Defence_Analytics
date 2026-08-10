"""Build dashboard data JSON from all CSVs"""
import csv, json
from pathlib import Path

def load(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))

assets   = load("data/assets_detailed.csv")
manpower = load("data/manpower.csv")
tables   = load("data/raw_tables.csv")

# Compute summary stats
from collections import Counter

by_domain    = dict(Counter(r["page"] for r in assets))
by_assess    = dict(Counter(r["assessment_status"] for r in assets))
by_country   = dict(Counter(r["origin_country"] for r in assets if r["origin_country"]))
by_role      = dict(Counter(r["role"] for r in assets if r["role"]).most_common(12))
by_branch    = dict(Counter(r["service_branch"] for r in assets if r["service_branch"]))
total_units  = sum(int(r["units"]) for r in assets if r["units"].isdigit())

# Manpower KPIs
mp = {r["metric"]: r["value"] for r in manpower}

data = {
    "meta": {
        "title": "India Defence Intelligence Dashboard",
        "source": "warpowerindia.com",
        "generated": "2026-08-08",
        "total_records": len(assets),
        "total_units": total_units
    },
    "manpower": {
        "total_population":     mp.get("Total Population",""),
        "available_manpower":   mp.get("Available Manpower",""),
        "total_military":       mp.get("Total Military Personnel (est.)",""),
        "active_personnel":     mp.get("Active Personnel",""),
        "reserve_personnel":    mp.get("Reserve Personnel",""),
        "active_paramilitary":  mp.get("Active Paramilitary",""),
        "army_personnel":       mp.get("Army Personnel",""),
        "air_force_personnel":  mp.get("Air Force Personnel",""),
        "navy_personnel":       mp.get("Navy Personnel",""),
        "theoretical_pct":      mp.get("Theoretical Availability",""),
        "under_arms_pct":       mp.get("Personnel Under Arms",""),
        "active_army_pct":      mp.get("Active Army",""),
        "paramilitary_pct":     mp.get("On-Call Paramilitary",""),
    },
    "summary": {
        "by_domain": by_domain,
        "by_assessment": by_assess,
        "by_country": by_country,
        "by_role": by_role,
        "by_branch": by_branch
    },
    "fleet_tables": tables,
    "assets": assets
}

out = Path("dashboard/data.js")
out.write_text("const DEFENCE_DATA = " + json.dumps(data, indent=2, ensure_ascii=False) + ";",
               encoding="utf-8")
print(f"data.js written: {out.stat().st_size//1024} KB")
print(f"Assets: {len(assets)}  |  Manpower rows: {len(manpower)}  |  Total units: {total_units:,}")
