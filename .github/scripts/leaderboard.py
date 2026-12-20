"""Crate of Eternal 공개 순위표 + 명예의 전당 만들기.

PlayFab 서버 API(비밀 키)로 리더보드 4개(나가기 점수·최대 기여·막타·접속 시간)의 상위 20명을 읽고,
이름을 숨긴 사람(통계 NameHidden = 1)은 "익명의 실험체"로 바꿔 leaderboard.json 으로 저장한다.
명예의 전당(halloffame.json): 매번 부문별 1~3위를 '지금 버전' 몫으로 기억해 두었다가,
Title Data NowVer 가 바뀌면 직전 기록을 그때 이름 그대로 박제한다.
비밀 키는 GitHub 저장소 Secrets(PLAYFAB_SECRET_KEY)에만 있고 게임·웹페이지에는 들어가지 않는다.

사용: python leaderboard.py <출력 폴더> [이전 halloffame.json]
"""
import datetime
import json
import os
import sys
import urllib.request

TITLE_ID = os.environ.get("PLAYFAB_TITLE_ID", "167DBE")
SECRET = os.environ["PLAYFAB_SECRET_KEY"]
BASE = f"https://{TITLE_ID}.playfabapi.com"
BOARDS = [
    ("LeaveScore", "나가기 점수"),
    ("TotalDamage", "최대 기여"),
    ("LastHits", "막타"),
    ("PlaySeconds", "접속 시간"),
    ("Interactions", "받은 교류"),
]
HIDDEN_STAT = "NameHidden"
ANON = "익명의 실험체"
COUNT = 20
HALL_TOP = 3
# 순위·명예의 전당에서 빼는 계정 (운영자). PlayFab Title player account ID
EXCLUDE_IDS = {
    "9270FD1C7633D7E9",  # 운영자 1
    "3189C9AEAD5430B",   # 운영자 2 (PlayFab 에서 확인한 값, 15자가 맞음)
}
# 같은 운영자 계정의 PlayFab ID(Master). 실행할 때 Title player ID 로 바꿔 EXCLUDE_IDS 에 더한다 (위 ID 가 틀려도 확실히 빠지게)
EXCLUDE_MASTER_IDS = ["7E38F469CC467F7F", "F3FED676CC81E843"]


def resolve_master_ids():
    for pid in EXCLUDE_MASTER_IDS:
        try:
            d = post("/Server/GetUserAccountInfo", {"PlayFabId": pid}, {"X-SecretKey": SECRET})
            tp = (((d.get("UserInfo") or {}).get("TitleInfo") or {}).get("TitlePlayerAccount") or {}).get("Id")
            if tp:
                EXCLUDE_IDS.add(tp)
                print(f"제외 계정 {pid} -> title player {tp}")
        except Exception as e:  # noqa: BLE001
            print(f"제외 계정 {pid} 조회 실패 (비밀 키 API 허용 목록 확인):", e)
# 에디터 MPPM 가상 플레이어 테스트 계정 이름 (새 게임은 에디터에서 순위를 안 보내지만, 예전 기록을 가린다)
EXCLUDE_NAME_PREFIXES = ("VPtest",)


def excluded(r):
    eid = ((r.get("Entity") or {}).get("Id") or "").upper()
    if any(eid == x.upper() for x in EXCLUDE_IDS):
        return True
    return (r.get("DisplayName") or "").startswith(EXCLUDE_NAME_PREFIXES)


def post(path, body, headers):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["data"]


def read_board(name, auth):
    try:
        board = post("/Leaderboard/GetLeaderboard",
                     {"LeaderboardName": name, "StartingPosition": 1, "PageSize": COUNT + 10}, auth)
    except Exception as e:  # noqa: BLE001  (리더보드가 아직 없으면 빈 목록)
        print(f"{name} 읽기 실패:", e)
        return []
    rows = [r for r in (board.get("Rankings") or []) if not excluded(r)][:COUNT]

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
            print(f"{name}: NameHidden 읽기 실패, 이름을 모두 가림:", e)
            hidden = {k["Id"] for k in keys}

    out = []
    for r in rows:
        h = (r.get("Entity") or {}).get("Id") in hidden
        out.append({
            "rank": len(out) + 1,  # 운영자·테스트 계정을 뺀 뒤 순위를 다시 매긴다
            "name": ANON if h else ((r.get("DisplayName") or "").rstrip("#") or "손님"),  # 1~2글자 닉네임은 # 을 채워 저장됨
            "score": int((r.get("Scores") or ["0"])[0]),
            "hidden": h,
        })
    print(f"{name}: {len(out)}명 ({sum(e['hidden'] for e in out)}명 이름 숨김)")
    return out


def now_version():
    try:
        d = post("/Server/GetTitleData", {"Keys": ["NowVer"]}, {"X-SecretKey": SECRET})
        return ((d.get("Data") or {}).get("NowVer") or "").strip() or None
    except Exception as e:  # noqa: BLE001
        print("NowVer 읽기 실패:", e)
        return None


def main(out_dir, prev_hall_path):
    token = post("/Authentication/GetEntityToken", {}, {"X-SecretKey": SECRET})["EntityToken"]
    auth = {"X-EntityToken": token}
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ver = now_version()
    resolve_master_ids()

    boards = {name: read_board(name, auth) for name, _ in BOARDS}
    titles = {name: title for name, title in BOARDS}
    data = {
        "updatedUtc": now,
        "version": ver,
        "titles": titles,
        "boards": boards,
        "entries": boards["LeaveScore"],  # 예전 페이지·게임 호환
    }

    # 명예의 전당
    hall = {"currentVer": None, "current": {}, "seasons": []}
    if prev_hall_path and os.path.exists(prev_hall_path):
        try:
            with open(prev_hall_path, encoding="utf-8") as f:
                hall.update(json.load(f))
        except Exception as e:  # noqa: BLE001
            print("이전 명예의 전당 읽기 실패:", e)
    # (보통은 patch 워크플로가 바로 박제한다. 이건 NowVer 를 PlayFab 에서 손으로 바꿨을 때의 예비)
    prev_top = {k: v for k, v in (hall.get("current") or {}).items() if v}  # 빈 부문은 박제하지 않는다
    done_before = any(s.get("ver") == hall.get("currentVer") for s in hall["seasons"])
    if ver and hall.get("currentVer") and hall["currentVer"] != ver and prev_top and not done_before:
        hall["seasons"].insert(0, {"ver": hall["currentVer"], "endedUtc": now, "boards": prev_top})
        print(f"버전 {hall['currentVer']} -> {ver}: 명예의 전당 박제")
    if ver:
        hall["currentVer"] = ver
        hall["current"] = {name: rows[:HALL_TOP] for name, rows in boards.items()}
    hall["titles"] = titles
    hall["updatedUtc"] = now

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "leaderboard.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "halloffame.json"), "w", encoding="utf-8") as f:
        json.dump(hall, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out", sys.argv[2] if len(sys.argv) > 2 else None)
