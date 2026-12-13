#!/usr/bin/env python3
"""Build full Capital building/trap catalog and missing SVG placeholders."""
import csv, html, json, re, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PIN="https://raw.githubusercontent.com/Enjoyop2/Clash-of-Clans-data-assets/26587c9757d9535ce568b651de28e1196ff90b94/v18.200.9/logic/"
def records(filename,level_col,class_id,kind):
 p=ROOT/"data/interim/layout_logic_v18.200.9"/filename;p.parent.mkdir(parents=True,exist_ok=True)
 if not p.exists():
  with urllib.request.urlopen(PIN+filename,timeout=60) as r:p.write_bytes(r.read())
 with p.open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
 out=[];cur=None
 for row in rows[1:]:
  name=(row.get("Name") or "").strip();lv=int((row.get(level_col) or "1").strip() or 1)
  if name:
   slug=re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-")
   cur={"name":name,"kind":kind,"dataId":class_id*1000000+len(out),"width":max(1,int(row.get("Width") or 1)),"height":max(1,int(row.get("Height") or 1)),"maxLevel":max(1,lv),"asset":slug};out.append(cur)
  elif cur:cur["maxLevel"]=max(cur["maxLevel"],lv)
 return out
def svg(o):
 n=html.escape(o["name"]);ini="".join(x[0] for x in o["name"].split()[:2]).upper();c="#d97852" if o["kind"]=="trap" else "#9ac66c"
 return f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128"><rect x="5" y="5" width="118" height="118" rx="15" fill="#18251c" stroke="{c}" stroke-width="3"/><path d="M22 93L64 25L106 93Z" fill="{c}" fill-opacity=".22" stroke="{c}" stroke-width="3"/><text x="64" y="76" text-anchor="middle" font-family="Arial" font-size="26" font-weight="bold" fill="#f0f4eb">{ini}</text><text x="64" y="111" text-anchor="middle" font-family="Arial" font-size="9" fill="#dbe6d8">{n}</text></svg>'
def main():
 b=records("capital_buildings.csv","BuildingLevel",63,"building");t=records("capital_traps.csv","Level",67,"trap")
 out=ROOT/"web/layout-editor/data/object_catalog.json";out.parent.mkdir(parents=True,exist_ok=True)
 out.write_text(json.dumps({"source":{"repository":"Enjoyop2/Clash-of-Clans-data-assets","commit":"26587c9757d9535ce568b651de28e1196ff90b94","version":"v18.200.9"},"buildings":b,"traps":t},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
 made=0
 for o in b+t:
  folder=ROOT/"assets/capital"/("buildings" if o["kind"]=="building" else "traps");folder.mkdir(parents=True,exist_ok=True);p=folder/(o["asset"]+".svg")
  if not p.exists():p.write_text(svg(o)+"\n",encoding="utf-8");made+=1
 print(f"Catalog: {len(b)} buildings, {len(t)} traps; generated {made} missing SVG placeholders.")
if __name__=="__main__":main()
