import csv

print("=== metrics.csv ===")
with open("data/metrics.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
for r in rows[:15]:
    cat = r["category"][:28]
    name = r["name"][:33]
    print(f"  [{cat:28s}] {name:33s} = {r['value']:>8s} {r['unit']}")
print(f"  ... {len(rows)} total rows")

print()
print("=== articles.csv ===")
with open("data/articles.csv", encoding="utf-8") as f:
    arts = list(csv.DictReader(f))
for a in arts[:8]:
    print(f"  {a['title'][:58]:58s} | {a['url'][-45:]}")
print(f"  ... {len(arts)} total rows")

print()
print("=== raw_tables.csv ===")
with open("data/raw_tables.csv", encoding="utf-8") as f:
    tabs = list(csv.DictReader(f))
for t in tabs:
    cols = {k: v for k, v in t.items() if k not in ("table_id","row_index","source_url") and v}
    print(f"  [{t['table_id']}] row {t['row_index']}: {cols}")
print(f"  ... {len(tabs)} total rows")

print()
print("=== images.csv (first 8) ===")
with open("data/images.csv", encoding="utf-8") as f:
    imgs = list(csv.DictReader(f))
for i in imgs[:8]:
    print(f"  {i['alt_text'][:42]:42s} | {i['src_url'][-52:]}")
print(f"  ... {len(imgs)} total images")
