"""패치 한 번에: NowVer 를 새 버전으로 바꾸고 -> 잠깐 기다렸다가 -> 그 순간 1~3위를 명예의 전당에 박제 -> 순위·상자 초기화.

patch 워크플로(Actions 탭 > patch > Run workflow, 새 버전 입력)가 돌린다. 접속자가 없어도 된다.
순서 이유:
  1) NowVer 먼저: 새 게임(1.0.3~)은 1분마다 버전을 다시 확인해서, 바뀌면 상자·순위 저장을 멈춘다.
  2) 75초 기다린 뒤 순위를 읽어 박제: 옛 버전 사람들이 마지막으로 낸 점수까지 들어간다.
  3) 그다음 초기화: 순위 5개 + 공식 상자(BoxProgress). 테스트 상자(BoxProgress_Test)는 건드리지 않는다.
빈 부문은 박제하지 않고, 모든 부문이 비었으면 그 버전은 박제하지 않는다.

사용: python patch.py <출력 폴더> <이전 halloffame.json> <새 버전>
"""
import datetime
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leaderboard as lb  # noqa: E402

RESET_NAMES = ["LeaveScore", "TotalDamage", "LastHits", "PlaySeconds", "Interactions", "BoxProgress"]
WAIT_SEC = int(os.environ.get("PATCH_WAIT_SEC", "75"))
PAGES = "https://grafor.github.io/rt/"


def build_folder(new_ver, given):
    """NewVerLink 에 쓸 웹 빌드 폴더. 비워 두면 저장소 맨 위에서 ele<버전>-* 폴더 중 이름이 가장 뒤인 것"""
    names = subprocess.run(["git", "ls-tree", "-d", "--name-only", "HEAD"], capture_output=True, text=True, check=True).stdout.split()
    if given:
        given = given.strip().strip("/")
        if given not in names:
            sys.exit(f"빌드 폴더 '{given}' 이 rt 에 없어요. 먼저 올리세요. 아무것도 하지 않았어요.")
        return given
    found = sorted(n for n in names if n.startswith(f"ele{new_ver}-"))
    if not found:
        sys.exit(f"rt 에 ele{new_ver}-... 빌드 폴더가 없어요. 빌드를 먼저 올리세요. 아무것도 하지 않았어요.")
    return found[-1]


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def reset(name, auth):
    # 통계와 이어진 리더보드는 통계 버전을 올리면 같이 새로 시작한다. 안 되면 리더보드 버전을 올린다
    try:
        return {"statistic": lb.post("/Statistic/IncrementStatisticVersion", {"Name": name}, auth)}
    except Exception as e1:  # noqa: BLE001
        try:
            return {"statistic_error": str(e1), "leaderboard": lb.post("/Leaderboard/IncrementLeaderboardVersion", {"Name": name}, auth)}
        except Exception as e2:  # noqa: BLE001
            return {"statistic_error": str(e1), "leaderboard_error": str(e2)}


def main(out_dir, prev_hall_path, new_ver, folder=""):
    new_ver = new_ver.strip()
    if not re.fullmatch(r"\d+(\.\d+)*", new_ver):
        sys.exit(f"새 버전 '{new_ver}' 이 숫자 버전(예: 1.0.3)이 아니에요. 테스트 버전(t)은 이 워크플로로 올리지 않아요.")
    link = PAGES + build_folder(new_ver, folder) + "/index.html"
    # 같은 버전으로 두 번 돌려 순위·상자를 또 지우지 않게: 지난 patch-log 가 같은 버전이면 멈춘다
    prev_log_path = os.path.join(os.path.dirname(prev_hall_path or "."), "patch-log.json")
    if os.path.exists(prev_log_path):
        with open(prev_log_path, encoding="utf-8") as f:
            if (json.load(f).get("newVer") or "") == new_ver:
                sys.exit(f"{new_ver} 패치는 이미 했어요 (patch-log). 아무것도 하지 않았어요.")

    hall = {"currentVer": None, "current": {}, "seasons": []}
    if prev_hall_path and os.path.exists(prev_hall_path):
        with open(prev_hall_path, encoding="utf-8") as f:
            hall.update(json.load(f))

    # 0) 받는 주소 먼저 (옛 버전 화면의 "최신 버전 받기"가 새 빌드로 가게)
    lb.post("/Server/SetTitleData", {"Key": "NewVerLink", "Value": link}, {"X-SecretKey": lb.SECRET})
    print("NewVerLink ->", link)

    old_ver = lb.now_version()
    if old_ver == new_ver:
        # NowVer 를 PlayFab 에서 먼저 손으로 바꿨으면: 지난 버전은 명예의 전당에 적힌 버전으로 보고, 박제·초기화만 한다
        old_ver = hall.get("currentVer") if hall.get("currentVer") != new_ver else None
        print(f"NowVer 가 이미 {new_ver} 예요. 박제(지난 버전 {old_ver})와 초기화만 해요.")
    else:
        # 1) NowVer
        lb.post("/Server/SetTitleData", {"Key": "NowVer", "Value": new_ver}, {"X-SecretKey": lb.SECRET})
        print(f"NowVer {old_ver} -> {new_ver}")
        print(f"{WAIT_SEC}초 기다림 (게임들이 저장을 멈추도록)")
        time.sleep(WAIT_SEC)
    log = {"utc": utc(), "oldVer": old_ver, "newVer": new_ver, "newVerLink": link}

    # 2) 박제
    token = lb.post("/Authentication/GetEntityToken", {}, {"X-SecretKey": lb.SECRET})["EntityToken"]
    auth = {"X-EntityToken": token}
    lb.resolve_master_ids()
    boards = {name: lb.read_board(name, auth) for name, _ in lb.BOARDS}
    top = {name: rows[:lb.HALL_TOP] for name, rows in boards.items() if rows}
    season_ver = old_ver
    if top and season_ver and not any(s.get("ver") == season_ver for s in hall["seasons"]):
        hall["seasons"].insert(0, {"ver": season_ver, "endedUtc": utc(), "boards": top})
        log["snapshot"] = {k: len(v) for k, v in top.items()}
        print(f"버전 {season_ver} 박제: {log['snapshot']}")
    else:
        log["snapshot"] = None
        print(f"박제 안 함 (순위가 비었거나 {season_ver} 이 이미 박제됨)")

    # 3) 초기화
    log["reset"] = {n: reset(n, auth) for n in RESET_NAMES}
    for n, r in log["reset"].items():
        print(n, r)

    now = utc()
    hall["currentVer"] = new_ver
    hall["current"] = {}
    hall["titles"] = {name: title for name, title in lb.BOARDS}
    hall["updatedUtc"] = now
    empty = {name: [] for name, _ in lb.BOARDS}
    data = {"updatedUtc": now, "version": new_ver, "titles": hall["titles"], "boards": empty, "entries": []}

    os.makedirs(out_dir, exist_ok=True)
    for fn, obj in (("leaderboard.json", data), ("halloffame.json", hall), ("patch-log.json", log)):
        with open(os.path.join(out_dir, fn), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    if any("leaderboard_error" in r for r in log["reset"].values()):
        print("초기화 실패한 항목이 있어요. patch-log.json 을 보세요.")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "")
