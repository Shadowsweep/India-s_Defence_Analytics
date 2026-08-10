import csv, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

print("=" * 80)
print("ASSETS_DETAILED.CSV  -  Sample Records")
print("=" * 80)

with open("data/assets_detailed.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))

samples = rows[:4] + [r for r in rows if r["page"]=="Land Power"][:3] + \
          [r for r in rows if r["page"]=="Naval Power"][:3] + \
          [r for r in rows if r["page"]=="Drone Force"][:3]

for r in samples:
    print()
    print(f"  PAGE          : {r['page']}  |  Branch: {r['service_branch']}")
    print(f"  Model Short   : {r['model_name_short']}")
    print(f"  Model Full    : {r['model_name_full']}")
    print(f"  Units         : {r['units']}")
    print(f"  Role          : {r['role']}")
    print(f"  Assessment    : {r['assessment']}  [{r['assessment_status']}]")
    print(f"  Origin        : {r['origin_country']}")
    print(f"  Flag URL      : {r['origin_flag_url']}")
    print(f"  Image URL     : {r['asset_image_url']}")
    print(f"  Description   : {r['description'][:110]}...")

print()
print("=" * 80)
print(f"TOTAL: {len(rows)} records")

from collections import Counter
print("\nBy Page         :", dict(Counter(r["page"] for r in rows)))
print("By Branch       :", dict(Counter(r["service_branch"] for r in rows)))
print("By Assessment   :", dict(Counter(r["assessment_status"] for r in rows)))
print("By Origin(top8) :", dict(Counter(r["origin_country"] for r in rows if r["origin_country"]).most_common(8)))
print("By Role (top8)  :", dict(Counter(r["role"] for r in rows if r["role"]).most_common(8)))
