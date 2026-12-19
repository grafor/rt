"""운영자 계정 PlayFab ID(Master)로 Title player ID 를 찾아 reset-log.json 에 덧붙인다 (순위 제외 목록을 채우는 용도)."""
import json
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
import leaderboard as lb  # noqa: E402

out = sys.argv[1] if len(sys.argv) > 1 else "out"
res = {}
for pid in lb.EXCLUDE_MASTER_IDS:
    try:
        d = lb.post("/Server/GetUserAccountInfo", {"PlayFabId": pid}, {"X-SecretKey": lb.SECRET})
        res[pid] = (((d.get("UserInfo") or {}).get("TitleInfo") or {}).get("TitlePlayerAccount") or {}).get("Id")
    except Exception as e:  # noqa: BLE001
        res[pid] = "조회 실패: " + str(e)
p = os.path.join(out, "reset-log.json")
log = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
log["titlePlayerIds"] = res
os.makedirs(out, exist_ok=True)
json.dump(log, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(res)
