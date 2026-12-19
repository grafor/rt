"""Crate of Eternal 공개 순위표 만들기.

PlayFab 서버 API(비밀 키)로 LeaveScore 리더보드 상위 20명을 읽고,
이름을 숨긴 사람(통계 NameHidden = 1)은 "익명의 실험체"로 바꿔 JSON 으로 저장한다.
비밀 키는 GitHub 저장소 Secrets(PLAYFAB_SECRET_KEY)에만 있고 게임·웹페이지에는 들어가지 않는다.

사용: python leaderboard.py <출력 파일>
"""
import datetime
import json
import os
import sys
import urllib.request

TITLE_ID = os.environ.get("PLAYFAB_TITLE_ID", "167DBE")
SECRET = os.environ["PLAYFAB_SECRET_KEY"]
BASE = f"https://{TITLE_ID}.playfabapi.com"
BOARD = "LeaveScore"
HIDDEN_STAT = "NameHidden"
ANON = "익명의 실험체"
COUNT = 20


def post(path, body, headers):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["data"]


def main(out_path):
    token = post("/Authentication/GetEntityToken", {}, {"X-SecretKey": SECRET})["EntityToken"]
    auth = {"X-EntityToken": token}

    board = post("/Leaderboard/GetLeaderboard",
                 {"LeaderboardName": BOARD, "StartingPosition": 1, "PageSize": COUNT}, auth)
    rows = board.get("Rankings") or []

    # 이름 공개 여부. 못 읽으면 전부 가린다 (실수로 드러나지 않게)
    keys = [r["Entity"] for r in rows if r.get("Entity")]
    hidden = set()
    if keys:
        try:
            stats = post("/Statistic/GetStatisticsForEntities",
                         {"Entities": keys, "StatisticNames": [HIDDEN_STAT]}, auth)
            for es in stats.get("EntitiesStatistics") or []:
                for st in es.get("Statistics") or []:
                    if st.get("Name") == HIDDEN_STAT and (st.get("Scores") or ["0"])[0] == "1":
                        hidden.add(es["EntityKey"]["Id"])
        except Exception as e:  # noqa: BLE001
            print("NameHidden 읽기 실패, 이름을 모두 가림:", e)
            hidden = {k["Id"] for k in keys}

    entries = []
    for r in rows:
        eid = (r.get("Entity") or {}).get("Id")
        h = eid in hidden
        entries.append({
            "rank": r.get("Rank"),
            "name": ANON if h else (r.get("DisplayName") or "손님"),
            "score": int((r.get("Scores") or ["0"])[0]),
            "hidden": h,
        })

    data = {
        "updatedUtc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "entries": entries,
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"{len(entries)}명 저장 ({len(hidden)}명 이름 숨김)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "leaderboard.json")
