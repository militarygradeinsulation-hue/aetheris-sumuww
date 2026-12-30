import json, sys
from pathlib import Path
root=Path(__file__).resolve().parent
target=Path(sys.argv[1])
assets={}
for route,name,mime in [("/", "index.html","text/html"),("/app.js","app.js","text/javascript"),("/style.css","style.css","text/css")]:
    value=(root.parent/"static"/name).read_text()
    if name=="index.html":
        value=value.replace("CONTINUOUS OBSERVATION","WATCHLIST").replace("Track changes in observed fields. Alerts reflect new evidence, not investment recommendations.","Check watched projects manually for changes. Alerts reflect new evidence; automatic background polling is not enabled in the hosted beta.")
    assets[route]=[mime+"; charset=utf-8",value]
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text("const ASSETS = "+json.dumps(assets,ensure_ascii=False)+";\n"+(root/"worker.mjs").read_text())
