"""Optional read-only live integration smoke; no trading or wallet access."""
from concurrent.futures import ThreadPoolExecutor
from scanner import enriched_scan

TARGETS=[
 ("ethereum","0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"),
 ("base","0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"),
 ("bnb","0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"),
 ("solana","EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"),
]
def check(target):
    chain,addr=target
    try:
        r=enriched_scan(chain,addr)
        return True,chain,r["kind"],r["summary"],r.get("market_index",{}).get("status"),r.get("security_index",{}).get("status")
    except Exception as exc:
        return False,chain,type(exc).__name__,str(exc)
if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(check,TARGETS))
    for r in results:print(r)
    raise SystemExit(0 if all(r[0] for r in results) else 1)
