"""공식 공유 상자(BoxProgress)만 처음(흰 상자)부터 다시 시작한다. 순위는 건드리지 않는다.
reset-box 워크플로가 돌린다. 게임을 켜 둔 사람이 있으면 그 방이 예전 상자를 다시 저장하므로, 모두 나간 뒤에 돌릴 것.
지우기 전·후의 맨 위 기록을 로그에 남긴다 (상자 번호 = 값 / 1,000,000,000).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leaderboard as lb  # noqa: E402
from patch import reset  # noqa: E402

NAME = "BoxProgress"


def top(auth):
    try:
        b = lb.post("/Leaderboard/GetLeaderboard", {"LeaderboardName": NAME, "StartingPosition": 1, "PageSize": 3}, auth)
    except Exception as e:  # noqa: BLE001
        return f"읽기 실패: {e}"
    rows = b.get("Rankings") or []
    return [(r.get("DisplayName"), (r.get("Scores") or ["?"])[0], int((r.get("Scores") or ["0"])[0]) // 1_000_000_000) for r in rows] or "비어 있음"


token = lb.post("/Authentication/GetEntityToken", {}, {"X-SecretKey": lb.SECRET})["EntityToken"]
auth = {"X-EntityToken": token}
print("지우기 전 (이름, 값, 상자 번호):", top(auth))
print("초기화:", reset(NAME, auth))
print("지운 뒤:", top(auth))
