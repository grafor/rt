"""순위 4개(나가기 점수·최대 기여·막타·접속 시간)를 새 버전으로 시작(초기화)한다. 지난 버전 기록은 PlayFab 에 남는다.
.github/reset-request.txt 를 바꿔 올리면 reset-leaderboards 워크플로가 한 번 돌린다. 결과는 reset-log 브랜치의 reset-log.json.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.request

TITLE_ID = os.environ.get("PLAYFAB_TITLE_ID", "167DBE")
SECRET = os.environ["PLAYFAB_SECRET_KEY"]
BASE = f"https://{TITLE_ID}.playfabapi.com"
NAMES = ["LeaveScore", "TotalDamage", "LastHits", "PlaySeconds"]


def post(path, body, headers):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return True, json.load(r).get("data")
    except urllib.error.HTTPError as e:
        try:
            d = json.load(e)
            return False, {"code": d.get("errorCode"), "error": d.get("error"), "message": d.get("errorMessage")}
        except Exception:  # noqa: BLE001
            return False, {"http": e.code}


def main(out):
    ok, tok = post("/Authentication/GetEntityToken", {}, {"X-SecretKey": SECRET})
    log = {"utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "results": {}}
    if not ok:
        log["token_error"] = tok
    else:
        auth = {"X-EntityToken": tok["EntityToken"]}
        for n in NAMES:
            r = {}
            # 통계와 이어진 리더보드는 통계 버전을 올리면 같이 새로 시작한다. 안 되면 리더보드 버전을 올린다
            ok1, d1 = post("/Statistic/IncrementStatisticVersion", {"Name": n}, auth)
            r["statistic"] = d1
            if not ok1:
                ok2, d2 = post("/Leaderboard/IncrementLeaderboardVersion", {"Name": n}, auth)
                r["leaderboard"] = d2
            log["results"][n] = r
            print(n, r)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "reset-log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
