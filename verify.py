import argparse, json
from thinking_engine.store import EventStore
p=argparse.ArgumentParser(); p.add_argument("--home",default="./data/runtime"); a=p.parse_args()
s=EventStore(f"{a.home}/thinking.db")
print(json.dumps(s.verify(),ensure_ascii=False,indent=2))
