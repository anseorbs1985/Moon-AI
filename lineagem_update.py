"""
lineagem_update.py — 메인런처 [🔄 업데이트] 버튼용 원클릭 업데이트.

git pull(Moon-AI) → 런처 종료 → 파일을 실행 폴더(바탕화면)로 복사 → 워치독으로 재시작.
- 코드 파일(.py)은 항상 저장소 버전으로 동기화.
- 데이터 파일(coords.json 등)은 '이번 pull에서 실제로 바뀐 것만' 복사
  → 이 컴퓨터에서 아직 push 안 한 좌표를 실수로 덮어쓰지 않음.
"""
import os, sys, subprocess, shutil, time, json
import tkinter as tk

def _merge_local_first(remote, local, stats):
    """로컬 우선 병합: 이 컴퓨터에 이미 등록된 좌표/값은 절대 건드리지 않고,
    로컬이 비어 있는 슬롯·새로 생긴 키만 원격(GitHub)에서 채운다."""
    if local is None:
        return remote
    if remote is None:
        return local
    if isinstance(local, dict) and isinstance(remote, dict):
        lc = local.get("coords")
        if isinstance(lc, list):                   # 슬롯 dict
            if any(c for c in lc):
                if local != remote:
                    stats[0] += 1                  # 로컬 등록 슬롯 → 통째로 유지
                return local
            return remote                          # 로컬 미등록 슬롯 → 원격으로 채움
        out = {}
        for k in set(remote) | set(local):
            out[k] = _merge_local_first(remote.get(k), local.get(k), stats)
        return out
    if isinstance(local, list) and isinstance(remote, list):
        out = []
        for i in range(max(len(remote), len(local))):
            li = local[i] if i < len(local) else None
            ri = remote[i] if i < len(remote) else None
            out.append(_merge_local_first(ri, li, stats))
        return out
    if local != "" and local is not None:          # 스칼라: 로컬 값 있으면 유지
        return local
    return remote


def _merge_3way(base, remote, local, stats):
    """3자 병합: base(이 컴퓨터가 마지막으로 받았던 원격 버전) 기준으로
    - 로컬이 base에서 안 바뀐 부분 → 원격(메인의 수정) 반영
    - 로컬이 직접 수정한 부분 → 로컬 유지
    - 둘 다 바뀐 부분 → 안쪽으로 내려가 항목별 판정, 최종 충돌은 로컬 우선.
    stats = [로컬 유지 수, 원격 반영 수]"""
    if local == base:                              # 로컬 무수정 → 원격 채택
        if remote != local:
            stats[1] += 1
        return remote
    if remote == base:                             # 원격 무변경 → 로컬 유지
        stats[0] += 1
        return local
    if isinstance(remote, dict) and isinstance(local, dict):
        b = base if isinstance(base, dict) else {}
        out = {}
        for k in set(remote) | set(local):
            out[k] = _merge_3way(b.get(k), remote.get(k), local.get(k), stats)
        return out
    if isinstance(remote, list) and isinstance(local, list):
        b = base if isinstance(base, list) else []
        out = []
        for i in range(max(len(remote), len(local))):
            bi = b[i] if i < len(b) else None
            ri = remote[i] if i < len(remote) else None
            li = local[i] if i < len(local) else None
            if li is None:
                out.append(ri)
            elif ri is None:
                out.append(li)
            else:
                out.append(_merge_3way(bi, ri, li, stats))
        return out
    stats[0] += 1                                  # 스칼라 충돌 → 로컬 우선
    return local


def _atomic_json(path, data):
    """🚨 coords.json 은 **임시파일 → 교체** 로만 쓴다 (2026-12-01 DESKTOP-DH2FG11 사고).
    그냥 "w" 로 열면 쓰는 도중(0.1초) 파일이 반쯤 빈 상태가 되고, 그 순간 막 켜진 런처가
    읽으면 '좌표 없음' 으로 보고 키 2개짜리로 덮어 좌표가 전멸했다."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _top_keys(path):
    """좌표 파일 맨 위 키 개수 (못 읽으면 -1)."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return len(d) if isinstance(d, dict) else -1
    except Exception:
        return -1


def _count_coords(path):
    """파일 안의 [x, y] 좌표 개수 — 동기화 결과 확인용."""
    try:
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
        cnt = [0]
        def walk(v):
            if isinstance(v, list):
                if (len(v) == 2 and all(isinstance(x, (int, float)) for x in v)):
                    cnt[0] += 1
                else:
                    for x in v: walk(x)
            elif isinstance(v, dict):
                for x in v.values(): walk(x)
        walk(data)
        return cnt[0]
    except Exception:
        return -1


HERE = os.path.dirname(os.path.abspath(__file__))


def _is_repo(p):
    return bool(p) and os.path.isdir(os.path.join(p, ".git"))


def find_repo(here):
    """저장소 위치를 자동으로 찾는다 — 컴퓨터마다 폴더 구조가 달라도 되도록.
    (실행 폴더 아래 / 실행 폴더 자체 / 상위 폴더 / 사용자 폴더·바탕화면 순으로 탐색)"""
    home = os.path.expanduser("~")
    cands = [
        os.path.join(here, "Moon-AI"),          # 실행 폴더\Moon-AI (기본 배치)
        here,                                    # 실행 폴더가 곧 저장소
        os.path.join(home, "Moon-AI"),           # C:\Users\<이름>\Moon-AI
        os.path.join(home, "Desktop", "Moon-AI"),
        os.path.join(home, "OneDrive", "Desktop", "Moon-AI"),
    ]
    # 상위 폴더로 거슬러 올라가며 탐색 (…\Moon-AI\ 안에서 실행된 경우 포함)
    p = here
    for _ in range(4):
        cands.append(p)
        cands.append(os.path.join(p, "Moon-AI"))
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    for c in cands:
        if _is_repo(c):
            return c
    return None


REPO = find_repo(HERE)
# 배포 대상(DESK)은 런처가 실제로 실행되는 폴더. 저장소 안에서 실행됐다면 그 상위.
DESK = os.path.dirname(HERE) if os.path.basename(HERE).lower() == "moon-ai" else HERE

CODE_FILES = ["lineagem_launcher.py", "lineagem_ocr.py", "lineagem_island.py",
              "lineagem_dungeon.py", "lineagem_watchdog.py", "precise_click.py",
              "open_launcher.pyw", "lineagem_update.py", "moon.ico"]
# 2026-08-05: 업데이트(🔄) 한 번으로 좌표까지 받게 복귀 — 메인이 올린 좌표를
# 메인이 아닌 컴퓨터가 통째로 받는다. 덮어쓰기 전 자동 백업 + 런처의 [♻ 좌표복구]로
# 자기가 저장해둔 좌표로 언제든 되돌릴 수 있음.
# 다야 측정값(daya_counts·history)은 머신별 — 업데이트로 절대 덮어쓰지 않음
# 2026-08-09: 로컬은 섬/던전 좌표(island_coords.json)만 받는다.
# coords.json(메인런처 좌표)은 컴퓨터마다 달라서 동기화하지 않음.
# 2026-08-09: 좌표는 컴퓨터마다 위치가 달라 더 이상 통째로 배포하지 않는다.
#             대신 아래 sync_times()가 '클릭 간격(시간)'만 합쳐 넣는다.
DATA_FILES = ["island_counts.json"]
DATA_DIRS  = ["reroll_templates", "click_templates"]   # 이미지 클릭 그림도 배포


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║ 🔒🔒 코드가 막는 것 — 목록에 뭐라고 적혀 있든 **절대 받지 않는다**        ║
# ╚══════════════════════════════════════════════════════════════════════════╝
# 사용자 2026-10-14 (최우선): "섬/던전 실행기 여기 있는 것들이 돌아가면 내가 정말
#   미쳐버림… 이것들만 지켜주면 된다. 인형탐험이랑 이건 다른 컴퓨터들과 다 달라서."
#
# 지금까지는 share_*.json 의 목록을 **비워두는 것**으로 막았는데 **두 번 샜다**
# (2026-09-30 · 10-13 — 배포하려고 열어놓고 안 닫았다). 사람이 기억해야 하는 방식은
# 또 샌다. 그래서 **코드에 박는다.**
#
# 🚫 클로드는 이것을 '잠깐만' 풀지 말 것. 정말 배포해야 하면 **사용자에게 먼저 말하고**
#    코드를 고치고, 받은 뒤 되돌린다. 코드를 고치면 커밋에 남아 잊어버리지 않는다.
# 🔓 2026-11-04 — 사용자가 **역산한 좌표를 올리라고** 해서 잠금을 풀었다
#    (*"역산한 좌표 안 올렸냐 이거 전부 올려줘야지"*).
#    🚫 **배포가 끝나면 다시 True 로 돌려놓을 것** (2026-10-14 사용자 지시).
#       물약 칸은 `share_island.json` 의 `keep_cells` 가 로컬 것을 지킨다.
NEVER_ISLAND = True   # 🔒 island_coords.json 은 **어떤 경로로도 받지 않는다**  (2026-11-09 잊섬 1회 배포 끝 → 되돌림)
#    🚨 2026-10-14 사용자 최우선 지시로 **코드에 박은** 보호다.
#       *"섬/던전 실행기 여기 있는 것들이 돌아가면 내가 정말 미쳐버림"*
#    🚫 **끄지 말 것.** 2026-11-04 에 클로드가 끄고 5시간 26분 열어둬
#       로컬 잊섬·악몽·에카·오만 좌표와 프리셋이 통째로 날아갔다.
#    ✅ 2026-11-09 에 사용자 요청으로 1회 뿌리고 **그 대화에서 바로 닫았다.**
#       정말 뿌려야 하면: 사용자가 콕 집어 말할 때만, 그 대화 안에서 켜고
#       **받았다는 확인을 듣는 즉시** 되돌린 뒤 py check_share.py 로 확인한다.
#       주석에 '나중에 되돌린다' 고 적어두는 것으로 **끝내지 말 것.**
#    🎯 2026-11-12 — 뿌릴 때는 이것을 끄지 않고 **`once`(1회 배포)** 를 쓴다
#       (`_island_once`). 컴퓨터마다 한 번만 받으므로 닫는 것을 잊어도
#       **다시 덮지 않는다.** 그래도 받았다는 말을 들으면 once 묶음을 지운다.

NEVER_COORD_KEYS = {"doll_slots", "char_btns"}


def load_coord_lock():
    """🔒 좌표 잠금 — 이 컴퓨터에서 잠근 항목은 업데이트가 절대 건드리지 않는다.
    (%LOCALAPPDATA%\\MoonAI\\coord_lock.json — 머신별 파일이라 git과 무관)"""
    try:
        f = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "coord_lock.json")
        with open(f, encoding="utf-8") as fp:
            d = json.load(fp) or {}
        return set(d.get("keys") or []), set(d.get("island") or [])
    except Exception:
        return set(), set()


def load_done(done_p):
    """↩ '이 컴퓨터에서 이미 했다' 표시를 읽는다 — 항상 **사전**으로 돌려준다.
    (%LOCALAPPDATA%\\MoonAI\\restore_done.json — 머신별 파일이라 git과 무관)

    ⚠ 이 파일은 그동안 **두 가지 형식**으로 쓰여 왔다:
      · `apply_restore_order`         → 목록  ["20260819_lastrun_rollback"]
      · `fix_omanst_floor_once` ·
        `restore_local_coords_once`   → 사전  {"20261105_omanst_floor": "…"}
    목록이 들어 있는 컴퓨터에서 사전 쪽이 `done.get(…)` 을 불러
    **'list' object has no attribute 'get' 으로 업데이트 파일복사가 통째로 멈췄다**
    (2026-11-08 — `fix_omanst_floor_once` 는 자기 try/except 가 없어서 예외가
    파일복사 핸들러까지 올라갔다. 그 뒤에 있는 `click_templates` 배포가
    영영 건너뛰어져, 수호성·복구 그림이 저장소엔 있는데 바탕화면엔 없었다.
    실측: 막혀 있던 파일 92개. 🔄 를 몇 번 눌러도 같은 자리에서 실패).

    🚫 클로드는 이 함수를 거치지 않고 `restore_done.json` 을 직접 읽지 말 것.
       형식이 또 갈리면 같은 사고가 돌아온다."""
    try:
        with open(done_p, encoding="utf-8") as fp:
            d = json.load(fp)
    except Exception:
        return {}
    if isinstance(d, list):                  # 옛 형식(목록) → 사전으로 맞춘다
        return {str(x): True for x in d}
    return d if isinstance(d, dict) else {}


def save_done(done_p, done):
    """위 표시를 **사전 형식으로** 저장한다 (실패해도 조용히 넘어간다)."""
    try:
        os.makedirs(os.path.dirname(done_p), exist_ok=True)
        with open(done_p, "w", encoding="utf-8") as fp:
            json.dump(done, fp, ensure_ascii=False, indent=2)
    except Exception:
        pass


def sync_times(log):
    # 🔒🔒 간격(gap_list)도 island_coords.json 을 고치는 길이라 함께 막는다
    if NEVER_ISLAND:
        return

    """좌표는 그대로 두고 '클릭 간격(gap_list)'만 메인 것으로 맞춘다.
    share_times.json 에 적힌 던전만 대상 (컴퓨터마다 좌표 위치가 다르기 때문)."""
    try:
        man = os.path.join(REPO, "share_times.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            keys = (json.load(f) or {}).get("keys") or []
            _, lock_i = load_coord_lock()
            # 🔓 ignore_lock 이면 잠금을 뚫는다 (2026-11-04) — 간격만 바꾸므로
            #    좌표와 무관하지만, 잠긴 던전은 간격도 안 받고 있었다.
            try:
                with open(man, encoding="utf-8") as f:
                    if (json.load(f) or {}).get("ignore_lock"):
                        lock_i = set()
            except Exception:
                pass
            keys = [k for k in keys if k not in lock_i]   # 🔒 잠근 던전은 제외
        if not keys:
            return
        src_p = os.path.join(REPO, "island_coords.json")
        dst_p = os.path.join(DESK, "island_coords.json")
        if not (os.path.exists(src_p) and os.path.exists(dst_p)):
            log("   시간 동기화: 섬/던전 좌표 파일이 없어 건너뜁니다")
            return
        with open(src_p, encoding="utf-8") as f:
            src = json.load(f)
        with open(dst_p, encoding="utf-8") as f:
            dst = json.load(f)
        n = 0
        for key in keys:
            a, b = src.get(key), dst.get(key)
            if not isinstance(a, list) or not isinstance(b, list):
                continue
            for i, s_slot in enumerate(a):
                if i >= len(b) or not isinstance(s_slot, dict) or not isinstance(b[i], dict):
                    continue
                gl = s_slot.get("gap_list")
                if gl is not None and b[i].get("gap_list") != gl:
                    b[i]["gap_list"] = list(gl)      # 시간만 교체 — 좌표는 그대로
                    n += 1
        if not n:
            log("   시간 동기화: 이미 메인과 같습니다")
            return
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log(f"   ⏱ 클릭 간격(시간) 동기화: {', '.join(keys)} — 슬롯 {n}개 (좌표는 그대로)")
    except Exception as e:
        log(f"   ⚠ 시간 동기화 실패: {e}")


def sync_recs(log):
    """녹화(⏺)만 메인 것으로 받는다 — share_recs.json 의 keys.
    좌표·이름·간격·방향은 전혀 건드리지 않는다 (그 던전이 잠겨 있으면 건너뜀).
    예) {"화요일_에카": [23]} → 에카의 클릭23 녹화만 받는다."""
    try:
        man = os.path.join(REPO, "share_recs.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            cfgm = json.load(f) or {}
        keys = cfgm.get("keys") or {}
        if not keys:
            return
        _, lock_i = load_coord_lock()
        if cfgm.get("ignore_lock"):
            log("   ⏺ 녹화 공유는 잠금과 무관 (좌표는 잠금 그대로 보호)")
        if not cfgm.get("ignore_lock"):
            skip = [k for k in keys if k in lock_i]
            if skip:
                log(f"   🔒 잠금 — 녹화 공유 건너뜀: {', '.join(skip)}")
            keys = {k: v for k, v in keys.items() if k not in lock_i}
            if not keys:
                return
        src_p = os.path.join(REPO, "island_coords.json")
        dst_p = os.path.join(DESK, "island_coords.json")
        if not (os.path.exists(src_p) and os.path.exists(dst_p)):
            return
        with open(src_p, encoding="utf-8") as f:
            src = json.load(f)
        with open(dst_p, encoding="utf-8") as f:
            dst = json.load(f)
        got = []
        for key, clicks in keys.items():
            a_, b_ = src.get(key), dst.get(key)
            if not (isinstance(a_, list) and isinstance(b_, list)):
                continue
            for i in range(min(len(a_), len(b_))):
                sr = (a_[i].get("recs") or {})
                for c in (clicks or []):
                    j = str(int(c) - 1)          # 클릭 번호 → 저장 인덱스
                    ev = sr.get(j)
                    if ev is None:
                        continue
                    if (b_[i].get("recs") or {}).get(j) != ev:
                        b_[i].setdefault("recs", {})[j] = ev
                        got.append(f"{key} #{i+1:02d} 클릭{c}({len(ev)}개)")
        if not got:
            log("   녹화 공유: 이미 메인과 같습니다")
            return
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log(f"   ⏺ 녹화만 받음 — {', '.join(got[:6])}"
            + (f" 외 {len(got)-6}개" if len(got) > 6 else "") + " (좌표는 그대로)")
    except Exception as e:
        log(f"   ⚠ 녹화 공유 실패: {e}")


def _last_run_times(log=None):
    """repeat_log.txt 에서 던전별 '마지막으로 실제 클릭이 돌아간 시각'을 뽑는다."""
    import re as _re, datetime as _dt
    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
    p = os.path.join(ldir, "repeat_log.txt")
    if not os.path.exists(p):
        return {}
    year = _dt.date.today().year
    out = {}
    try:
        for ln in open(p, encoding="utf-8", errors="replace"):
            m = _re.match(r"\[(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\]\s+(?:\[클릭\]\s+)?(\S+)", ln)
            if not m:
                continue
            mm, dd, hh, mi, ss, key = m.groups()
            if not any(x in key for x in ("섬", "탑", "에카", "주문서", "카매사")):
                continue
            try:
                t = _dt.datetime(year, int(mm), int(dd), int(hh), int(mi), int(ss))
            except ValueError:
                continue
            if t > _dt.datetime.now() + _dt.timedelta(days=1):
                t = t.replace(year=year - 1)          # 해 넘어간 로그
            if key not in out or t > out[key]:
                out[key] = t
    except Exception:
        return {}
    return out


def _island_backups():
    """섬/던전 좌표 백업 — (실제 저장시각, 경로) 오래된 것부터."""
    import glob as _g, datetime as _dt
    bdir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "backups")
    rows = []
    for p in _g.glob(os.path.join(bdir, "*island_coords.json")):
        try:
            rows.append((_dt.datetime.fromtimestamp(os.path.getmtime(p)), p))
        except Exception:
            pass
    rows.sort()
    return rows


def _restore_last_run(log, order):
    """던전마다 '그 던전을 마지막으로 실행했을 때'의 좌표로 되돌린다.
    - 던전별로 시점이 달라도 각각 맞춰서 고른다
    - 녹화(⏺)는 지금 것을 그대로 둔다"""
    import datetime as _dt
    dst = os.path.join(DESK, "island_coords.json")
    if not os.path.exists(dst):
        log("   되돌리기: island_coords.json 이 없습니다"); return False
    runs = _last_run_times()
    if not runs:
        log("   되돌리기: 실행 기록(repeat_log.txt)이 없어 건너뜁니다"); return False
    backups = _island_backups()
    if not backups:
        log("   되돌리기: 섬/던전 백업이 없어 건너뜁니다"); return False
    want = order.get("keys") or list(runs.keys())
    keep = bool(order.get("keep_recs", True))
    if order.get("ignore_lock"):
        log("   ↩ 이번 복구는 🔒 잠금과 무관하게 진행 (잠금 설정 자체는 그대로 남습니다)")
    if not order.get("ignore_lock"):          # 🔒 잠근 던전은 되돌리기도 하지 않는다
        _, lock_i = load_coord_lock()
        skip = [k for k in want if k in lock_i]
        if skip:
            log(f"   🔒 잠금 — 되돌리기 건너뜀: {', '.join(skip)}"
                f" (되돌리려면 그 던전 잠금을 잠깐 풀고 업데이트)")
        want = [k for k in want if k not in lock_i]
        if not want:
            return False
    with open(dst, encoding="utf-8") as f:
        cur = json.load(f)
    now = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "backups")
    os.makedirs(bdir, exist_ok=True)
    shutil.copy2(dst, os.path.join(bdir, f"{now}_before_restore_island_coords.json"))
    done = []
    for key in want:
        t = runs.get(key)
        if not t:
            log(f"   {key}: 실행 기록이 없어 건너뜀"); continue
        pick = None
        import glob as _g, datetime as _dt2
        snapd = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "runsnap")
        snaps = sorted((_dt2.datetime.fromtimestamp(os.path.getmtime(x)), x)
                       for x in _g.glob(os.path.join(snapd, f"{key}_*.json")))
        for bt, bp in snaps:            # 실행 직전에 남긴 스냅샷이 가장 정확
            if bt <= t + _dt2.timedelta(seconds=90):
                pick = (bt, bp)
        if not pick:
            for bt, bp in backups:
                if bt <= t:
                    pick = (bt, bp)
        if not pick:
            log(f"   {key}: 마지막 실행({t:%m-%d %H:%M}) 이전 백업이 없어 건너뜀"); continue
        try:
            with open(pick[1], encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            continue
        slots = old.get(key)
        if not isinstance(slots, list) or not slots:
            log(f"   {key}: 그 백업에 자료가 없어 건너뜀"); continue
        slots = json.loads(json.dumps(slots))         # 깊은 복사
        cslots = cur.get(key)
        if keep and isinstance(cslots, list):         # 녹화는 지금 것 유지
            for i, sl in enumerate(slots):
                if not isinstance(sl, dict) or i >= len(cslots):
                    continue
                c = cslots[i]
                if not isinstance(c, dict):
                    continue
                for fld in ("recs", "recs_off"):
                    if fld in c:
                        sl[fld] = c[fld]
                    else:
                        sl.pop(fld, None)
        cur[key] = slots
        done.append(f"{key}(실행 {t:%m-%d %H:%M} → 백업 {pick[0]:%m-%d %H:%M})")
    if not done:
        log("   되돌리기: 되돌린 던전이 없습니다"); return False
    tmp = dst + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, indent=2)
    os.replace(tmp, dst)
    log("   ↩ 던전별로 '마지막 실행 시점'의 좌표로 되돌림"
        + (" (녹화는 지금 것 그대로)" if keep else ""))
    for d in done:
        log(f"      · {d}")
    log(f"      되돌리기 직전 상태는 backups\\{now}_before_restore_* 에 백업")
    return True


def apply_restore_order(log):
    """저장소의 restore_order.json 이 시키면 '한 번만' 좌표를 되돌린다.
    - 되돌리는 것은 좌표·이름·간격·방향·프리셋
    - 녹화(⏺)는 지금 것을 그대로 둔다 (keep_recs)
    - 한 번 한 컴퓨터는 다시 하지 않는다 (restore_done.json 에 표시)"""
    try:
        man = os.path.join(REPO, "restore_order.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            order = json.load(f) or {}
        oid = str(order.get("id") or "")
        if not oid:
            return
        ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
        done_p = os.path.join(ldir, "restore_done.json")
        done = load_done(done_p)
        if oid in done:
            return                                    # 이미 되돌린 컴퓨터
        if str(order.get("mode") or "") == "last_run":
            _restore_last_run(log, order)
            done[oid] = time.strftime("%Y-%m-%d %H:%M:%S")
            save_done(done_p, done)
            return
        bdir = os.path.join(ldir, "backups")
        if not os.path.isdir(bdir):
            log("   되돌리기: 백업 폴더가 없어 건너뜁니다")
            return
        import glob as _g
        picked = {}
        for f in MERGE_FILES:
            pat = os.path.join(bdir, f"*_before_update_{f}")
            cand = sorted(_g.glob(pat))
            if cand:
                picked[f] = cand[-1]                  # 가장 최근 '업데이트 직전' 백업
        if not picked:
            log("   되돌리기: '업데이트 직전' 백업이 없어 건너뜁니다")
            return
        import datetime as _dt
        now = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        keep = bool(order.get("keep_recs", True))
        msgs = []
        for f, src in picked.items():
            dst = os.path.join(DESK, f)
            if not os.path.exists(dst):
                continue
            try:
                with open(src, encoding="utf-8") as fa:
                    old = json.load(fa)
            except Exception:
                continue
            if not old:
                continue
            shutil.copy2(dst, os.path.join(bdir, f"{now}_before_restore_{f}"))
            if keep and f == "island_coords.json":
                try:
                    with open(dst, encoding="utf-8") as fb:
                        cur = json.load(fb)
                except Exception:
                    cur = {}
                # 좌표는 백업 것, 녹화(recs)는 지금 것 그대로
                for key, slots in old.items():
                    if key.startswith("_") or not isinstance(slots, list):
                        continue
                    cslots = cur.get(key)
                    if not isinstance(cslots, list):
                        continue
                    for i, sl in enumerate(slots):
                        if not isinstance(sl, dict) or i >= len(cslots):
                            continue
                        c = cslots[i]
                        if not isinstance(c, dict):
                            continue
                        for fld in ("recs", "recs_off"):
                            if fld in c:
                                sl[fld] = c[fld]
                            else:
                                sl.pop(fld, None)
            tmp = dst + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fo:
                json.dump(old, fo, ensure_ascii=False, indent=2)
            os.replace(tmp, dst)
            msgs.append(os.path.basename(src))
        if msgs:
            log(f"   ↩ 좌표 되돌림 — {', '.join(msgs)}"
                + (" (녹화는 지금 것 그대로)" if keep else ""))
            log(f"      되돌리기 직전 상태는 backups\\{now}_before_restore_* 에 백업")
        done[oid] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_done(done_p, done)
    except Exception as e:
        log(f"   ⚠ 되돌리기 실패: {e}")


def _is_empty_cell(v):
    """그 칸이 '비어 있다' 고 볼 값인가."""
    return v is None or v == "" or v == [] or v == {}


def fill_empty_slot(dst_slot, src_slot, keep=()):
    """🏝 **비어 있는 칸만** 메인 것으로 채운 슬롯을 돌려준다.

    사용자(2026-10-03): "빈 칸만 채우기" — 로컬이 이미 찍어둔 좌표는
    **절대 건드리지 않는다.** 새로 늘어난 자리(라스타바드 26~35번 등)만 들어온다.

    · `coords`·`dirs`·`gap_list`·`click_names` → **칸(index) 단위**로 비었을 때만
    · `recs`(녹화) → **번호 단위**로 그 자리에 녹화가 없을 때만
    · `keep` 에 적힌 항목(이름=물약 선택·ON/OFF·반복)은 아예 손대지 않는다
    · 로컬에 없던 항목은 그대로 들어온다 (새 기능이 생겨도 안전)

    🚫 이미 값이 있는 칸을 덮어쓰지 말 것 — 이것이 이 함수의 존재 이유다."""
    out = json.loads(json.dumps(dst_slot or {}, ensure_ascii=False))
    src = src_slot or {}
    n_cell = n_rec = 0
    for fld in ("coords", "dirs", "gap_list", "click_names"):
        if fld in keep:
            continue
        sv = src.get(fld)
        if not isinstance(sv, list):
            continue
        dv = list(out.get(fld) or [])
        while len(dv) < len(sv):          # 늘어난 자리를 만든다
            dv.append(None)
        for i, v in enumerate(sv):
            if _is_empty_cell(v):
                continue
            if _is_empty_cell(dv[i]):
                dv[i] = v
                n_cell += 1
        out[fld] = dv
    sr = src.get("recs")
    if isinstance(sr, dict) and "recs" not in keep:
        dr = dict(out.get("recs") or {})
        for k, v in sr.items():
            if v and not dr.get(k):
                dr[k] = v
                n_rec += 1
        if dr:
            out["recs"] = dr
    return out, n_cell, n_rec


def _island_once(log):
    """🎯 섬/던전 **1회 배포** — 이 컴퓨터에 **딱 한 번만** 넣는다 (2026-11-12).

    사용자: *"전체물약이랑 전부 다 변경해놨으니까 전부 다 배포해줘.
            잠겨 있어도 받을 수 있게 강제로 해줘"*

    ■ 왜 따로 만들었나
      예전 방식(`keys` + `NEVER_ISLAND = False`)은 **닫는 것을 잊으면** 로컬이
      🔄 할 때마다 좌표를 다시 덮었다 (2026-09-30 · 10-13 · 10-17 · 11-04 — 네 번).
      이 통로는 `id` 를 `restore_done.json` 에 적어 **컴퓨터마다 한 번만** 돈다.
      받은 뒤 로컬에서 고친 것은 다음 업데이트가 건드리지 않는다.
    ■ 옛 업데이터는 이것을 모른다
      `share_island.json` 의 맨 위 `keys` 는 **비워둔 채** `once` 묶음에만 적는다.
      값도 `share_island_data.json` 이 아니라 **따로 둔 파일**(`data`)에서 읽는다.
      → 옛 코드는 아무것도 하지 않는다 (옛 `fix_omanst_floor_once` 도 볼 것이 없다).
    ■ `NEVER_ISLAND` 는 **True 그대로** 둔다 — 이 통로만 그것을 지나간다.
    🚫 그래도 **받았다는 말을 들으면 `once` 묶음과 data 파일을 지울 것** —
       새로 세팅하는 컴퓨터가 몇 달 뒤에 받으면 안 된다.
    🚫 `id` 를 바꾸면 **모든 컴퓨터가 다시 받는다.** 사용자가 다시 뿌리라고 할 때만."""
    try:
        man = os.path.join(REPO, "share_island.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            once = (json.load(f) or {}).get("once")
        if not isinstance(once, dict):
            return
        oid = str(once.get("id") or "").strip()
        if not oid or not (once.get("keys") or once.get("presets_only")
                           or once.get("fill_only")):
            return
        ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
        done_p = os.path.join(ldir, "restore_done.json")
        tag = "island_once:" + oid
        _was = load_done(done_p).get(tag)
        if _was:
            log(f"   🏝 섬/던전 1회 배포({oid}) — 이 컴퓨터는 **이미 받았습니다** "
                f"({_was}) · 다시 덮지 않습니다")
            return
        data_p = os.path.join(
            REPO, os.path.basename(str(once.get("data") or "share_island_once.json")))
        if not os.path.exists(data_p):
            log(f"   ⚠ 섬/던전 1회 배포({oid}) — 값 파일이 없습니다: "
                f"{os.path.basename(data_p)}")
            return
        log(f"   🏝 섬/던전 **1회 배포** ({oid}) — 이 컴퓨터에 한 번만 넣습니다 "
            "(직전 좌표는 backups\\…_before_update_island_coords.json)")
        if _island_apply(log, once, data_p, False):
            done = load_done(done_p)
            done[tag] = time.strftime("%Y-%m-%d %H:%M:%S")
            save_done(done_p, done)
            log(f"   🏝 1회 배포 끝 ✔ — 다음 업데이트부터는 건드리지 않습니다 ({oid})")
        else:
            log("   ⚠ 1회 배포를 넣지 못했습니다 — 다음 업데이트에 다시 시도합니다")
    except Exception as e:
        log(f"   ⚠ 섬/던전 1회 배포 실패: {e}")


def sync_island_keys(log):
    # 🎯 1회 배포(once)를 먼저 본다 — 컴퓨터마다 한 번만 (위 _island_once).
    _island_once(log)
    # 🔒🔒 섬/던전 좌표는 **코드가 막는다** (2026-10-14 사용자 최우선 지시).
    #     share_island.json 에 무엇이 적혀 있든 여기서 끝낸다.
    if NEVER_ISLAND:
        try:
            man = os.path.join(REPO, "share_island.json")
            with open(man, encoding="utf-8") as f:
                d = json.load(f) or {}
            asked = [k for k in ("keys", "presets_only", "fill_only")
                     if (d.get(k) or [])]
            if asked:
                log("   🔒 섬/던전 좌표 배포 요청을 **거부**했다 "
                    f"({', '.join(asked)}) — 코드가 막고 있다 (NEVER_ISLAND)")
        except Exception:
            pass
        return

    try:
        man = os.path.join(REPO, "share_island.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            cfgm = json.load(f) or {}
    except Exception as e:
        log(f"   ⚠ 던전 동기화 실패: {e}")
        return
    _island_apply(log, cfgm, os.path.join(REPO, "share_island_data.json"), True)


def _island_apply(log, cfgm, data_p, repo_fallback):
    """island_coords.json 중 '지정한 던전만' 메인 것을 통째로 받는다
    (`cfgm` 의 keys). 좌표·간격·이름·녹화·프리셋까지 그 던전 것만 교체.

    → True  넣었다 (또는 이미 같다)      False  못 넣었다 (잠금·파일 없음·오류)
    `repo_fallback` — 값 파일에 없는 키를 저장소의 island_coords.json 에서 읽을까.
       🚫 1회 배포에서는 **False** 다. 저장소의 그 파일은 08-18 판(491 창 기준)이라
          섞여 들어가면 좌표가 통째로 어긋난다."""
    try:
        keys = cfgm.get("keys") or []
        only_p = cfgm.get("presets_only") or []      # 이 던전은 '프리셋만' 받는다
        fill_o = cfgm.get("fill_only") or []         # 이 던전은 '빈 칸만' 채운다
        _, lock_i = load_coord_lock()                # 🔒 잠근 던전은 제외
        # 🔓 **사용자가 콕 집어 '강제로 넣어라' 했을 때만** 잠금을 뚫는다
        #    (2026-11-04 역산 좌표 배포). 🚫 쓰고 나면 반드시 지울 것.
        if cfgm.get("ignore_lock") and lock_i:
            log(f"   🔓 ignore_lock — 🔒 좌표 잠금을 **뚫고** 넣는다 "
                f"({len(lock_i)}개 던전이 잠겨 있었다)")
            lock_i = set()
        if lock_i:
            # 🔒 잠금은 **좌표 잠금**이다 — `keys`(좌표·녹화·간격)만 막는다.
            #   `presets_only`(프리셋 '정의')는 좌표가 아니라 막지 않는다.
            #   2026-10-03: 잠금 때문에 프리셋이 로컬에 영영 안 가던 것을 고쳤다
            #   (사용자: "프리셋이랑 전부 올려줘. 좌표랑 선택되어 있는 건 그대로").
            _skip = [k for k in keys if k in lock_i]
            if _skip:
                log(f"   🔒 좌표 잠금 — 좌표는 건드리지 않음: "
                    f"{', '.join(sorted(set(_skip)))}")
            keys = [k for k in keys if k not in lock_i]
        with_presets = bool(cfgm.get("presets"))
        if not keys and not only_p and not fill_o:
            return False
        # 값은 **전용 파일에서** 먼저 읽는다 (2026-09-19).
        #   island_coords.json 에는 슬롯 이름이 들어 있고, 그 이름이 곧 '고른 물약'이다
        #   (`_potion_of(name)` 이 '빨갱이/주홍이'를 이름에서 뽑는다).
        #   사용자 지시: "절대 물약 선택 올리면 안 돼, 무조건 좌표만."
        #   그래서 보낼 항목만 담은 share_island_data.json 을 쓰고,
        #   그 파일에는 name 이 아예 들어 있지 않다.
        src_p  = os.path.join(REPO, "island_coords.json")
        dst_p  = os.path.join(DESK, "island_coords.json")
        if not os.path.exists(dst_p):
            log("   던전 동기화: island_coords.json 이 없어 건너뜁니다")
            return False
        src = {}
        if os.path.exists(data_p):
            try:
                with open(data_p, encoding="utf-8") as f:
                    src = json.load(f) or {}
            except Exception:
                src = {}
        if repo_fallback and os.path.exists(src_p):  # 옛 방식 호환 — 전용 파일에 없는 키만
            try:
                with open(src_p, encoding="utf-8") as f:
                    old = json.load(f) or {}
                for k, v in old.items():
                    src.setdefault(k, v)
            except Exception:
                pass
        with open(dst_p, encoding="utf-8") as f:
            dst = json.load(f)
        # 로컬 것을 그대로 두는 항목 — 물약(이름)·ON/OFF·반복 설정은 컴퓨터마다 다르다
        keep = cfgm.get("keep_local") or []
        # 🧪 '지킬 칸' — 좌표는 메인 것으로 바꾸되 **이 칸들은 로컬 것을 그대로** 둔다.
        #    물약 칸(17·18)이 슬롯마다 다르기 때문이다 (2026-10-04 사용자:
        #    "좌표 변경된 것도 같이 바뀔 수 있게 해주고, 내가 슬롯에 물약 주홍이
        #     48%로 되어 있으면 프리셋도 주홍물약 48%로 똑같이 되어 있는 거야").
        #    값은 **0부터** 센 칸 번호 (칸17 → 16).
        # 🧪 던전마다 물약 칸이 다르다 → **dict 로도 받는다** (2026-11-04):
        #      {"토요일_악몽의섬": [16,17], "화요일_에카": [11,12], …}
        #    예전처럼 list 를 주면 모든 던전에 똑같이 적용된다.
        _kc_raw = cfgm.get("keep_cells") or []
        _kc_map = _kc_raw if isinstance(_kc_raw, dict) else None
        keep_cells = ([] if _kc_map else
                      [int(x) for x in _kc_raw])
        # 🏢 `name_keep_floor` — 이 던전은 슬롯 이름의 **'N층' 은 로컬 것**을 지킨다
        #    (2026-11-12). 층 칸(오만의탑 칸23)을 로컬 것으로 지키는데 이름만
        #    메인 것("5층 기본!!")으로 바뀌면 **이름과 실제 누르는 층이 달라져**
        #    '또 전부 5층으로 배포했냐' 로 보인다 (2026-11-05 사고의 기억).
        #    로컬 "7층 주홍이 48%" + 메인 "5층 기본!!" → **"7층 기본!!"**
        _nkf = set(cfgm.get("name_keep_floor") or [])
        import re as _re_nm
        got = []
        # 🏝 '빈 칸만 채우기' — 로컬이 찍어둔 좌표는 그대로 두고 **비어 있는 칸만**.
        #    덮어쓰지 않으므로 🔒 좌표 잠금에도 걸리지 않는다 (잠금의 뜻은
        #    "내 좌표를 덮지 마라" 인데, 이건 빈 자리에만 넣는다 — 2026-10-03).
        for k in fill_o:
            v = src.get(k)
            if not (isinstance(v, list) and all(isinstance(x, dict) for x in v)):
                continue
            cur = dst.get(k) or []
            merged, tc, tr, ns_ = [], 0, 0, 0
            for i, sslot in enumerate(v):
                old_s = cur[i] if (i < len(cur) and isinstance(cur[i], dict)) else {}
                m, nc, nr = fill_empty_slot(old_s, sslot, keep)
                if m != old_s:
                    ns_ += 1
                merged.append(m)
                tc += nc
                tr += nr
            for j in range(len(v), len(cur)):      # 로컬에만 있는 슬롯은 그대로
                merged.append(cur[j])
            if dst.get(k) != merged:
                dst[k] = merged
                got.append(f"{k} 빈 칸 채움(슬롯 {ns_}개 · 좌표 {tc}칸"
                           + (f" · 녹화 {tr}개" if tr else "") + ")")
            else:
                log(f"   {k}: 채울 빈 칸이 없습니다 (로컬이 이미 다 갖고 있음)")
        for k in keys:
            v = src.get(k)
            if v is None:
                continue
            if isinstance(v, list) and all(isinstance(x, dict) for x in v):
                # **로컬 슬롯 위에 보내온 항목만 얹는다.** 통째로 갈아끼우지 않는다 —
                # 그래야 보내지 않은 것(슬롯 이름=물약, ON/OFF, 반복, pasted 등)이
                # 자동으로 로컬 것 그대로 남는다. 새 항목이 생겨도 안전하다.
                cur = dst.get(k) or []
                merged = []
                for i, s in enumerate(v):
                    old_s = cur[i] if (i < len(cur) and isinstance(cur[i], dict)) else {}
                    # 🎯 `exact` — 그 슬롯을 **메인 것 그대로** 만든다 (1회 배포용).
                    #    평소(얹기)에는 메인 슬롯에 **없는 키**가 로컬 것으로 남는다 —
                    #    예: 메인은 악몽의섬인데 로컬 슬롯에 라스타바드 설정(`rasta`)이
                    #    남으면 좌표는 악몽의섬·설정은 라스타바드인 **반쪽 슬롯**이 된다.
                    #    exact 면 `keep_local`·`keep_cells` 로 지키는 것 말고는 전부 메인 것.
                    ns = ({} if cfgm.get("exact")
                          else json.loads(json.dumps(old_s, ensure_ascii=False)))
                    ns.update(json.loads(json.dumps(s, ensure_ascii=False)))
                    for fld in keep:          # 혹시 섞여 와도 로컬 것으로 되돌린다
                        ns.pop(fld, None)
                        if fld in old_s:
                            ns[fld] = old_s[fld]
                    if k in _nkf:
                        try:
                            _mo = _re_nm.match(r"\s*(\d+)\s*층\s*(.*)$",
                                               str(old_s.get("name") or ""))
                            _mn = _re_nm.match(r"\s*(\d+)\s*층\s*(.*)$",
                                               str(ns.get("name") or ""))
                            if _mo and _mn:
                                ns["name"] = (_mo.group(1) + "층 "
                                              + _mn.group(2)).strip()
                        except Exception:
                            pass
                    # 🧪 지킬 칸은 **로컬 값으로 되돌린다** (물약 등 슬롯마다 다른 칸)
                    _cells = ([int(x) for x in (_kc_map.get(k) or [])]
                              if _kc_map else keep_cells)
                    for _c in _cells:
                        for _f in ("coords", "dirs", "gap_list", "click_names"):
                            _nv = ns.get(_f)
                            _ov = old_s.get(_f)
                            if not isinstance(_nv, list):
                                continue
                            while len(_nv) <= _c:
                                _nv.append(None)
                            _nv[_c] = (_ov[_c] if (isinstance(_ov, list)
                                                   and _c < len(_ov)) else None)
                        for _f in ("recs", "rasta"):
                            _nd = ns.get(_f)
                            if not isinstance(_nd, dict):
                                continue
                            _od = old_s.get(_f) or {}
                            if str(_c) in _od:
                                _nd[str(_c)] = _od[str(_c)]
                            else:
                                _nd.pop(str(_c), None)
                    merged.append(ns)
                v = merged
            _klog = ([int(x) for x in (_kc_map.get(k) or [])]
                     if _kc_map else keep_cells)
            if dst.get(k) == v:
                continue
            dst[k] = v
            got.append(f"{k}({_count_in(v)}좌표"
                       + (f", {'·'.join(keep)} 는 로컬 것 유지" if keep else "")
                       + (f", 칸{','.join(str(c+1) for c in _klog)}"
                          f"(물약 등)은 로컬 것 유지" if _klog else "") + ")")
        sp = (src.get("_presets") or {})
        dp = dst.setdefault("_presets", {})
        kpc = cfgm.get("keep_preset_cells") or {}
        for k in (list(keys) if with_presets else []) + list(only_p):
            if k in sp and dp.get(k) != sp[k]:
                # 🔒 **프리셋도 '지킬 칸'을 지킨다** (2026-11-05 사고).
                #    물약·층처럼 컴퓨터마다 다른 칸은 메인 것으로 바꾸면 안 된다.
                #    예전에는 dp[k] = sp[k] 로 프리셋 그룹을 통째로 갈아끼워서
                #    로컬 오만의탑 층 선택이 전부 메인 것(= 5층)으로 바뀌었다.
                _keep = kpc.get(k) or []
                if not _keep:
                    dp[k] = sp[k]
                    got.append(f"{k} 프리셋")
                    continue
                _new, _old = sp[k], (dp.get(k) or [])
                try:
                    _out = json.loads(json.dumps(_new))
                    for _pi in range(len(_out)):
                        if _pi >= len(_old) or not isinstance(_out[_pi], dict):
                            continue
                        _oit = (_old[_pi] or {}).get("items") or {}
                        _nit = _out[_pi].setdefault("items", {})
                        for _c in _keep:
                            _nit.pop(str(_c), None)
                            if str(_c) in _oit:
                                _nit[str(_c)] = _oit[str(_c)]
                    dp[k] = _out
                    got.append(f"{k} 프리셋(칸"
                               + ",".join(str(c + 1) for c in _keep)
                               + "은 로컬 것 유지)")
                except Exception:
                    log(f"   ⚠ {k} 프리셋 — 지킬 칸 처리 실패, 건너뜁니다")
        if not got:
            log("   던전 동기화: 이미 메인과 같습니다")
            return True
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log("   🏝 지정 던전 받음: " + ", ".join(got) + " (다른 던전은 그대로)")
        return True
    except Exception as e:
        log(f"   ⚠ 던전 동기화 실패: {e}")
        return False


def sync_coord_fix(log):
    """📏 **역산된 좌표만** 로컬에 옮긴다 — ON/OFF·이름·물약·층은 건드리지 않는다.

    사용자(2026-11-04): *"온오프 건들지 말고 **역산된 좌표만** 이동할 수 있게 해줘.
    강제로 좌표 변동이 아니잖아. **물약·층 이런 거 건드는 거 아니고** 역산된 좌표만
    건드는 거니까 수정될 수 있게 해줘."*

    ■ `sync_coord_keys` 와 무엇이 다른가
      - 저쪽은 그 항목을 **통째로** 바꾼다 → 슬롯 dict 의 `enabled`(ON/OFF)·`name`·
        물약·층 같은 **설정까지 덮어쓴다.**
      - 여기는 **각 슬롯의 `coords` 만** 갈아끼운다. 나머지 키는 **손도 안 댄다.**
      - 그래서 `NEVER_COORD_KEYS`(인형탐험 등)도 **이 통로로는 통과시킨다** —
        막아둔 이유가 'ON/OFF·설정이 컴퓨터마다 다르다' 였고, 그건 그대로 지켜진다.
      - 이미 찍어둔 좌표가 있어도 **바꾼다** (그게 '역산해서 고쳐준다' 는 뜻이다).

    🔒 **좌표 잠금(`coord_lock.json`)은 그대로 최우선** — 잠근 항목은 건너뛴다.
    🚫 클로드는 여기서 `coords` 말고 다른 키를 쓰지 말 것."""
    try:
        man = os.path.join(REPO, "share_coords_fix.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            _mf = json.load(f) or {}
        keys = _mf.get("keys") or []
        if not keys:
            return
        # 🔓 **잠금을 뚫을 항목** (2026-11-05 사용자: *"로컬에서 여전히 마법인형이
        #    안 맞는데 잠금 뚫어줘야겠는데"*).
        #    `true` 면 전부, 목록이면 **적힌 항목만** 뚫는다.
        #    🚫 쓰고 나면 **반드시 비울 것** — 남겨두면 로컬이 잠가둔 좌표가
        #       업데이트마다 계속 갈아끼워진다 (2026-08-28 restore_order 사고와 같은 뿌리).
        _ig = _mf.get("ignore_lock")
        if _ig is True:
            ig_set = set(keys)
        elif isinstance(_ig, (list, tuple)):
            ig_set = set(str(k) for k in _ig)
        else:
            ig_set = set()
        dat_p = os.path.join(REPO, "share_coords_data.json")
        dst_p = os.path.join(DESK, "coords.json")
        if not (os.path.exists(dat_p) and os.path.exists(dst_p)):
            return
        with open(dat_p, encoding="utf-8") as f:
            src = json.load(f) or {}
        with open(dst_p, encoding="utf-8") as f:
            dst = json.load(f) or {}
        lock_k, _ = load_coord_lock()
        got, locked, skip = [], [], []

        def _only_coords(now, want):
            """want 의 좌표만 now 에 얹는다 → (새 값, 바뀐 슬롯 수) 또는 None"""
            if not isinstance(want, list):
                return None, 0
            if now is None:
                now = []          # 로컬에 그 항목이 아직 없으면 빈 것에서 시작한다
            if not isinstance(now, list):
                return None, 0
            # ① 슬롯 dict 목록 — coords 만 바꾼다
            if want and isinstance(want[0], dict):
                out, n = [], 0
                for i, w in enumerate(want):
                    cur = now[i] if i < len(now) and isinstance(now[i], dict) else {}
                    new = dict(cur)                       # 🛡 로컬 설정을 통째로 보존
                    if isinstance(w, dict) and "coords" in w:
                        if new.get("coords") != w["coords"]:
                            n += 1
                        new["coords"] = w["coords"]       # 🚫 여기 말고 아무것도 안 쓴다
                    out.append(new)
                # 로컬에 슬롯이 더 많으면 남은 것은 그대로 둔다
                out.extend(now[len(want):])
                return out, n
            # ② 그냥 좌표 목록 — 바꿀 설정이 없으니 통째로
            return list(want), (0 if now == want else len(want))

        _broke = sorted(k for k in keys if k in lock_k and k in ig_set)
        if _broke:
            log("   🔓 ignore_lock — 🔒 좌표 잠금을 **뚫고** 좌표만 넣는다: "
                + ", ".join(_broke) + "  (ON/OFF·설정은 그대로)")
        for k in keys:
            if k in lock_k and k not in ig_set:
                locked.append(k); continue
            w = src.get(k)
            if w is None:
                skip.append(f"{k}(보낼 값 없음)"); continue
            new, n = _only_coords(dst.get(k), w)
            if new is None:
                skip.append(f"{k}(모양이 다름)"); continue
            if n == 0:
                continue
            dst[k] = new
            got.append(f"{k}({n}슬롯)")
        if locked:
            log(f"   🔒 잠금 — 건드리지 않음: {', '.join(locked)}")
        if skip:
            log(f"   ⚠ 건너뜀: {', '.join(skip)}")
        if not got:
            log("   📏 역산 좌표: 바꿀 것이 없습니다 (이미 같습니다)")
            return
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log("   📏 역산 좌표만 받음: " + ", ".join(got)
            + "  (ON/OFF·이름·물약·층은 그대로)")
    except Exception as e:
        log(f"   ⚠ 역산 좌표 동기화 실패: {e}")


def sync_coord_keys(log):
    """coords.json 중 '지정한 항목만' 메인 것으로 받는다 (share_coords.json 의 keys).
    나머지 좌표는 로컬 것을 그대로 지킨다 — 컴퓨터마다 위치가 다르기 때문."""
    try:
        man = os.path.join(REPO, "share_coords.json")
        if not os.path.exists(man):
            return
        with open(man, encoding="utf-8") as f:
            keys = (json.load(f) or {}).get("keys") or []
        # 🔒🔒 **코드가 막는 항목은 목록에 적혀 있어도 뺀다** (2026-10-14 사용자 지시:
        #     "인형탐험이랑 이건 다른 컴퓨터들과 다 달라서"). 아래 `force` 에서도 뺀다.
        _blocked = [k for k in keys if k in NEVER_COORD_KEYS]
        if _blocked:
            log(f"   🔒 {', '.join(_blocked)} 배포 요청을 **거부**했다 "
                f"— 코드가 막고 있다 (NEVER_COORD_KEYS)")
        keys = [k for k in keys if k not in NEVER_COORD_KEYS]
        if not keys:
            return
        # ── 보낼 값은 **share_coords_data.json** 에서 읽는다 (2026-09-14) ──────
        # 예전엔 저장소의 coords.json 에서 읽었는데, 그러려면 메인이 coords.json 을
        # push 해야 했다. 그런데 로컬은 그 파일에 skip-worktree 가 걸려 있어서
        # **그 파일이 바뀐 커밋이 오면 `git reset --hard` 자체가 거부**당했다
        # (error: Entry 'coords.json' not uptodate) → 업데이트가 통째로 막혔다.
        # 이제 좌표는 전용 파일로만 보낸다 — 저장소의 coords.json 은 다시 건드리지 않는다.
        dat_p = os.path.join(REPO, "share_coords_data.json")
        src_p = os.path.join(REPO, "coords.json")
        dst_p = os.path.join(DESK, "coords.json")
        if not os.path.exists(dst_p):
            log("   항목 좌표 동기화: 이 컴퓨터 coords.json 이 없어 건너뜁니다")
            return
        src = {}
        if os.path.exists(dat_p):
            with open(dat_p, encoding="utf-8") as f:
                src = {k: v for k, v in (json.load(f) or {}).items()
                       if not k.startswith("_")}
        if os.path.exists(src_p):                 # 예전 방식 — 전용 파일에 없는 키만
            with open(src_p, encoding="utf-8") as f:
                for k, v in (json.load(f) or {}).items():
                    src.setdefault(k, v)
        if not src:
            log("   항목 좌표 동기화: 보낼 좌표가 없어 건너뜁니다")
            return
        with open(dst_p, encoding="utf-8") as f:
            dst = json.load(f)
        # 🚧 이미 이 컴퓨터에 찍어둔 좌표는 **덮어쓰지 않는다** (2026-09-14 사용자 지시)
        #    "로컬에 있는 좌표들을 그대로 기억하고 새로 온 것들만 업데이트해야 하는데,
        #     몇몇 로컬은 다시 입혀버려서 내가 저장한 거랑 달라진다."
        #    → 그 항목에 **등록된 좌표가 하나라도 있으면 손대지 않는다.**
        #      비어 있는 항목(=새로 만든 런처)만 메인 것을 받는다.
        #    일부러 갈아끼우고 싶을 때만 share_coords.json 의 "force" 에 그 항목을 적는다.
        try:
            with open(man, encoding="utf-8") as f:
                force = set((json.load(f) or {}).get("force") or [])
            force -= NEVER_COORD_KEYS      # 🔒🔒 코드가 막는 항목은 갈아끼우지 않는다
        except Exception:
            force = set()
        lock_k, _ = load_coord_lock()
        # 🔓 **사용자가 콕 집어 '강제로 뚫어라' 했을 때만** 잠금을 무시한다
        #    (2026-11-04: *"잠금을 강제로 뚫어서 하게 좀 해주라"*).
        #    🚫 쓰고 나면 share_coords.json 의 ignore_lock 을 **반드시 지울 것.**
        try:
            with open(man, encoding="utf-8") as f:
                _ig = bool((json.load(f) or {}).get("ignore_lock"))
        except Exception:
            _ig = False
        if _ig and lock_k:
            _hit = sorted(set(k for k in keys if k in lock_k))
            if _hit:
                log("   🔓 ignore_lock — 🔒 좌표 잠금을 **뚫고** 넣는다: "
                    + ", ".join(_hit))
            lock_k = set()
        got, locked, kept = [], [], []
        for k in keys:
            if k in lock_k:                 # 🔒 잠근 항목은 건너뛴다
                locked.append(k); continue
            v = src.get(k)
            if v is None:
                continue
            if dst.get(k) == v:
                continue
            have = _count_in(dst.get(k)) if k in dst else 0
            if have > 0 and k not in force:
                kept.append(f"{k}({have}좌표)")     # 이미 찍어둔 것 — 그대로 둔다
                continue
            dst[k] = v
            got.append(f"{k}({_count_in(v)}좌표)"
                       + (" ⟲갈아끼움" if k in force else " ✚새로"))
        if locked:
            log(f"   🔒 잠금 — 건드리지 않음: {', '.join(locked)}")
        if kept:
            log("   🛡 이미 찍어둔 좌표는 그대로 둡니다: " + ", ".join(kept))
        if not got:
            log("   항목 좌표 동기화: 새로 받을 것이 없습니다 (로컬 좌표 그대로)")
            return
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log("   📍 지정 항목 좌표 받음: " + ", ".join(got) + " (나머지 좌표는 그대로)")
    except Exception as e:
        log(f"   ⚠ 항목 좌표 동기화 실패: {e}")


def _count_in(v):
    n = [0]
    def walk(x):
        if isinstance(x, list):
            if len(x) == 2 and all(isinstance(y, (int, float)) for y in x):
                n[0] += 1
            else:
                for y in x: walk(y)
        elif isinstance(x, dict):
            for y in x.values(): walk(y)
    walk(v)
    return n[0]


def _all_code_files():
    """저장소에 있는 코드 파일 전부 — 목록(CODE_FILES)에 안 적혀서 빠지는 일 방지.
    새 .py/.pyw 파일이 추가돼도 업데이트가 자동으로 같이 받아온다."""
    files = list(CODE_FILES)
    try:
        for f in sorted(os.listdir(REPO)):
            if f in files:
                continue
            if f.lower().endswith((".py", ".pyw")):
                files.append(f)
    except Exception:
        pass
    return files

root = tk.Tk(); root.title("🔄 리니지M 업데이트")
root.geometry("470x320+420+320")
root.attributes("-topmost", True)
txt = tk.Text(root, font=("맑은 고딕", 9))
txt.pack(fill="both", expand=True, padx=6, pady=6)


def _ulog_path():
    """업데이트 기록 파일 — LOCALAPPDATA/MoonAI/update_log.txt"""
    d = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, "update_log.txt")


def log(m):
    """업데이트 창에 쓰고 **파일에도 남긴다**.

    ⚠ 예전에는 창에만 남아서 창을 닫으면 **로컬에서 원인을 짚을 수 없었다**
      (2026-10-27 "재시작을 또 해야 먹힌다" 를 진단할 자료가 0이었다).
      클로드는 이 파일 기록을 지우지 말 것 — 로컬 진단의 유일한 통로다.
      보는 법: LOCALAPPDATA/MoonAI/update_log.txt (최근 것이 맨 아래)"""
    try:
        txt.insert("end", m + "\n"); txt.see("end"); root.update()
    except Exception:
        pass
    try:
        with open(_ulog_path(), "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S ") + str(m) + chr(10))
    except Exception:
        pass


def sh(args, cwd=None):
    # 🔑 깃허브 로그인 창을 띄우지 않는다 (2026-12-01) — 묻지 않고 실패하게
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    if args and args[0] == "git":
        args = ["git", "-c", "credential.interactive=never"] + list(args[1:])
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env,
                          creationflags=0x08000000)  # CREATE_NO_WINDOW


REPO_URL = "https://github.com/anseorbs1985/Moon-AI.git"


# ── 🔧 업데이트는 스스로 끝낸다 — 클로드에게 넘기지 않는다 (2026-09-14 사용자 지시) ──
# 사용자: "업데이트 버튼 마련한 게 무의미하잖아. 무조건 업데이트가 될 수 있게 해줘야지."
# 그래서 git 이 막히면 아래 단계로 **스스로** 뚫는다. 사람 손은 필요 없다.

def _skip_worktree(on):
    """로컬 저장소의 좌표 파일을 git 이 건드리지 않게 걸거나(on) 잠깐 풀어준다(off).

    ⚠ 이것이 2026-09-13 로컬 업데이트가 통째로 막힌 원인이었다 —
    skip-worktree 가 걸린 파일이 **새 커밋에서 바뀌면** `git reset --hard` 가
    `error: Entry 'coords.json' not uptodate. Cannot merge.` 로 거부한다.
    그래서 reset 직전에 풀고, reset 뒤에 다시 건다.
    저장소 안의 coords.json 은 **로컬 좌표가 아니다**(로컬 좌표는 바탕화면 파일).
    업데이트는 좌표를 통째로 복사하지 않으므로(아래 MERGE_FILES 분기) 안전하다."""
    flag = "--skip-worktree" if on else "--no-skip-worktree"
    ok = True
    for f in ("coords.json", "island_coords.json"):
        if not os.path.exists(os.path.join(REPO, f)):
            continue
        if sh(["git", "update-index", flag, f], REPO).returncode != 0:
            ok = False
    return ok


def _git_unlock():
    """멈춘 git 이 남긴 잠금 파일을 치운다 (업데이트가 여기서 막히는 흔한 원인)."""
    for p in ("index.lock", "HEAD.lock", "ORIG_HEAD.lock",
              os.path.join("refs", "heads", "main.lock")):
        try:
            f = os.path.join(REPO, ".git", p)
            if os.path.exists(f):
                os.remove(f)
        except Exception:
            pass


def _repo_ok(p):
    """저장소가 쓸 만한지 — .git 과 런처 코드가 둘 다 있어야 한다."""
    return (_is_repo(p) and os.path.exists(os.path.join(p, "lineagem_launcher.py")))


def clone_repo(dest, log, tries=3):
    """저장소를 새로 받는다 — 실패해도 몇 번 더 해본다."""
    for i in range(1, tries + 1):
        if os.path.isdir(dest):
            try:
                shutil.rmtree(dest, ignore_errors=True)
            except Exception:
                pass
        r = sh(["git", "clone", REPO_URL, dest])
        if r.returncode == 0 and _repo_ok(dest):
            return True
        log(f"   clone {i}/{tries} 실패 — 다시 시도합니다")
        time.sleep(2)
    return False


def reclone_in_place(log):
    """어떤 수를 써도 저장소가 안 될 때 — 옆에 새로 받아 **통째로 바꿔 끼운다**.

    좌표는 바탕화면 파일이 원본이라 저장소를 갈아끼워도 로컬 좌표는 그대로다."""
    global REPO
    tmp = REPO.rstrip("\\/") + "_new"
    log("   저장소를 새로 받아 바꿔 끼웁니다 (좌표는 바탕화면 것이라 영향 없음)...")
    if not clone_repo(tmp, log):
        log("   ⚠ 새로 받기 실패 — 인터넷 연결을 확인해주세요")
        return False
    old = REPO.rstrip("\\/") + "_old_" + time.strftime("%Y%m%d_%H%M%S")
    try:
        os.rename(REPO, old)
        os.rename(tmp, REPO)
    except Exception as e:
        log(f"   ⚠ 폴더 교체 실패: {e}")
        return False
    log(f"   ✔ 저장소 교체 완료 (이전 것은 {os.path.basename(old)} 에 남겨둠)")
    return True


def sync_repo(log, is_main):
    """저장소를 최신으로 맞춘다. **끝까지 스스로 해결한다** (클로드에게 넘기지 않음).

    로컬: 원격과 100% 일치 / 메인: ff-only pull → stash → 강제 동기화.
    단계마다 막히면 잠금 해제 → 다시 시도 → 마지막엔 저장소를 새로 받아 바꿔 낀다."""
    _git_unlock()
    if is_main:
        r = sh(["git", "pull", "--ff-only", "origin", "main"], REPO)
        log("   " + (r.stdout.strip().splitlines()[-1] if r.stdout.strip()
                     else r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ""))
        if r.returncode == 0:
            return True
        log("⚠ git pull 실패 — 로컬 변경을 백업(stash)하고 재시도...")
        sh(["git", "stash", "push", "--include-untracked", "-m", "업데이트 자동백업"], REPO)
        if sh(["git", "pull", "--ff-only", "origin", "main"], REPO).returncode == 0:
            log("   ✔ 로컬 변경은 stash로 백업했고 최신 버전을 받았습니다")
            return True
        stamp = time.strftime("%Y%m%d_%H%M%S")
        log(f"⚠ 재시도도 실패 — 원격 기준 강제 동기화 (이전 상태는 backup_{stamp} 브랜치 보관)")
        sh(["git", "branch", f"backup_{stamp}"], REPO)

    # ── 로컬(그리고 메인의 마지막 수단): 원격과 100% 일치시킨다 ──────────────
    for i in range(1, 4):
        sh(["git", "fetch", "origin", "main"], REPO)
        if not is_main:
            # 좌표 보호를 **잠깐 풀고** reset 한다 — 안 풀면 좌표가 바뀐 커밋에서 reset 이 거부된다
            _skip_worktree(False)
        r = sh(["git", "reset", "--hard", "origin/main"], REPO)
        if not is_main:
            _skip_worktree(True)      # 다시 걸어둔다 (로컬 좌표 보호는 그대로)
        if r.returncode == 0:
            if not is_main:
                log("   ✔ 저장소를 원격(메인)과 100% 일치시켰습니다 "
                    "(좌표 보호는 다시 걸어둠)")
            else:
                log("   ✔ 강제 동기화 완료")
            return True
        err = (r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "git 동기화 실패")
        log(f"   동기화 {i}/3 실패: {err}")
        _git_unlock()
        sh(["git", "checkout", "--", "."], REPO)      # 건드려진 파일 되돌리기
        sh(["git", "clean", "-fd"], REPO)             # 방해되는 새 파일 치우기
        time.sleep(1.5)

    # ── 마지막 수단: 저장소를 새로 받아 바꿔 낀다 ────────────────────────────
    if reclone_in_place(log):
        if not is_main:
            _skip_worktree(True)
        return True
    log("⚠ 저장소 동기화에 실패했지만, 지금 있는 파일로 배포와 재시작은 계속합니다")
    return False


def backup_coords():
    """pull 전에 좌표 파일을 LOCALAPPDATA\\MoonAI\\backups 에 백업 — 날아가도 복구 가능."""
    try:
        import datetime as dt
        bdir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "backups")
        os.makedirs(bdir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        n = 0
        for src_dir, tag in ((DESK, "desk"), (REPO, "repo")):
            if not src_dir:
                continue
            for f in ("coords.json", "island_coords.json", "local_config.json"):
                s = os.path.join(src_dir, f)
                if os.path.exists(s):
                    shutil.copy2(s, os.path.join(bdir, f"{stamp}_{tag}_{f}"))
                    n += 1
        fns = sorted(os.listdir(bdir))
        for fn in fns[:-120]:                  # 오래된 백업 정리
            try: os.remove(os.path.join(bdir, fn))
            except Exception: pass
        return n
    except Exception:
        return 0


def _launcher_running():
    """메인런처 창이 떠 있는지 확인 (최소화 상태도 True)."""
    import ctypes
    u = ctypes.windll.user32
    found = []
    def cb(h, _):
        if u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, b, 256)
            if "리니지M 자동 실행" in b.value:
                found.append(h)
        return True
    WN = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    u.EnumWindows(WN(cb), 0)
    return bool(found)


def log_trouble(reason):
    """막혔던 것을 **기록만** 한다 — 클로드를 부르지 않는다 (2026-09-14 사용자 지시).

    예전엔 여기서 클로드 앱을 열고 'git pull' 을 자동으로 쳐 넣었다.
    사용자: "업데이트 버튼 하나로 다 되게 만들어놨는데 왜 자꾸 클로드를 부르냐."
    그래서 **부르는 코드를 통째로 없앴다. 클로드는 이 함수를 되살리지 말 것.**"""
    log(f"   막혔던 것: {reason}")
    try:
        for s in sh(["git", "status", "--short"], REPO).stdout.strip().splitlines()[:6]:
            log("   " + s)
    except Exception:
        pass


# 🚫 **업데이트는 런처를 껐다 켜지 않는다** (2026-11-05 사용자 지시:
#    *"업데이트 버튼 누르면 재시작까지 하잖아. 내가 저번에 넣어달라고 했잖아.
#    **그거 때문에 엄청나게 재시작이 느려졌는데 그거 빼주라. 필요하면 내가 재시작할게**"*).
#
#    실측으로 왜 느린지: `_any_py_running()` 한 번이 **1.68초**(PowerShell
#    Get-CimInstance)인데 종료 확인을 10번 돌고, 그 뒤 지문 확인을 20초까지
#    기다린다 → **한 바퀴 최악 52초 · 두 바퀴면 104초.**
#
#    그래서 이제 **끄지도 띄우지도 않는다.** 파일만 바꿔놓고 끝낸다
#    (파이썬은 .py 파일을 붙잡고 있지 않아 **돌고 있어도 덮어쓸 수 있다**).
#    ⚠ 다만 런처가 **꺼져 있으면** 띄운다 — '메인런처를 꺼진 채로 두지 않는다'
#      (CLAUDE.md 절대 규칙). 그 확인은 창 목록이라 즉시 끝난다.
#    ⚠ **새 코드는 런처를 다시 켜야 적용된다.** 업데이트 창이 그렇게 알려준다.
#    🚫 클로드는 사용자가 다시 요청하기 전까지 True 로 되돌리지 말 것.
UPDATE_RESTART = True       # 업데이트 끝에 런처를 다시 띄운다 (사용자 지시로 유지)

# ⚡ **빠른 재시작** (2026-11-05 사용자: *"5초에 다시 업데이트하고 재시작해주잖아,
#    그건 해줘야지"* — 재시작은 **그대로 두고** 느린 확인만 뺀다).
#    뺀 것 두 가지 (correctness 와 무관한 '겹겹이 확인'):
#      · 종료 확인 10회 폴링 — `_any_py_running()` 한 번이 **1.68초**였다 (최악 26.8초)
#      · 지문 확인 20초 대기 — 새 런처가 기록을 남길 때까지 기다렸다
#    남긴 것 (이게 '두 번 재시작해야 먹힌다' 를 막는 핵심):
#      · **무조건 종료** → **무조건 새로 띄운다** (`ensure_launcher` 처럼
#        '떠 있으면 그대로' 가 아니다)
#      · `__pycache__` 삭제 (옛 .pyc 가 살아남는 것 방지)
#    🚫 클로드는 느린 폴링을 다시 넣지 말 것 — 그게 100초를 만들었다.
RESTART_FAST   = True
RESTART_WAIT   = 1.6        # 종료 뒤 **최소** 이만큼은 쉰다 (초)
# 🔁 **빠른 재시작도 확인은 한다** (2026-11-09 사용자: *"재시작을 인식을 못해
#    그래서 따로 재시작을 눌러야 하는 현상"*).
#    📏 실측 — 비싼 것은 `_any_py_running`(3.1초) 하나였다.
#       `_launcher_running`(창 목록)은 **16ms** 이고 지문 확인은 파일 tail 이라 싸다.
#    🚫 지문 확인을 다시 빼지 말 것 — 그것이 '두 번 눌러야 한다' 의 원인이다.
KILL_WAIT_MAX   = 6.0       # 창이 사라질 때까지 이만큼까지 기다린다 (초)
FAST_VERIFY_SEC = 12        # 새 런처가 지문을 남길 때까지 이만큼까지 기다린다


def _any_py_running():
    """런처·섬실행기·OCR 이 **하나라도** 남았나 — 창이 아니라 **프로세스**로 본다.

    ⚠ `_launcher_running()` 은 **런처 창**만 본다. 섬/던전 실행기는 `--run` 으로
      켜지면 창을 숨기므로(withdraw) 창으로는 안 보인다 → 옛 코드의 섬 실행기가
      남아 있는데 "전부 죽었다" 로 판단했다 (2026-10-27 사용자 신고의 원인 ②)."""
    r = sh(["powershell", "-NoProfile", "-Command",
            "(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine "
            "-match 'lineagem_launcher|lineagem_island|lineagem_ocr"
            "|lineagem_dungeon' -or ($_.Name -eq 'MoonAI.exe' -and $_.CommandLine -notmatch '[.]py') } | Measure-Object).Count"])
    try:
        return int((r.stdout or "0").strip().split()[0]) > 0
    except Exception:
        return _launcher_running()      # 못 세면 옛 방식으로


def _code_md5(name="lineagem_launcher.py"):
    """바탕화면 코드 파일의 지문 — 런처가 `click_log` 에 남기는 것과 **같은 계산**
    (`code_stamp()` = md5 앞 8자리)."""
    import hashlib
    try:
        with open(os.path.join(DESK, name), "rb") as f:
            return hashlib.md5(f.read()).hexdigest()[:8]
    except Exception:
        return ""


def _clear_pycache(log=None):
    """파이썬 캐시를 지운다 (2026-10-27).

    `shutil.copy2` 는 **mtime 을 보존**하므로, 크기와 mtime 이 옛것과 같으면
    파이썬이 **옛 `.pyc` 를 그대로 쓴다.** 런처는 `lineagem_island`·
    `precise_click` 을 import 하므로 그 모듈이 옛 코드로 돌 수 있다.
    지우는 비용은 0 이고, 다음 실행에서 새로 만들어진다."""
    import shutil
    n = 0
    for d in (os.path.join(DESK, "__pycache__"),
              os.path.join(REPO, "__pycache__") if REPO else None):
        if not d:
            continue
        try:
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except Exception:
            pass
    if n and log:
        log("   파이썬 캐시(__pycache__) %d곳을 지웠습니다" % n)


def _spawn_launcher(log=None):
    """**무조건 새로 띄운다** — 떠 있는지 묻지 않는다 (워치독 → 직접 실행)."""
    sh(["schtasks", "/Run", "/TN", "LineageM_Watchdog"])
    for _ in range(15):
        time.sleep(1)
        if _launcher_running():
            return True
    if log:
        log("   워치독으로 안 떴습니다 → 런처 직접 실행")
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    _moon = os.path.join(os.path.dirname(sys.executable), "MoonAI.exe")
    if os.path.isfile(_moon):
        exe = _moon
    try:
        subprocess.Popen([exe, os.path.join(DESK, "lineagem_launcher.py")],
                         creationflags=0x00000008 | 0x00000200)   # DETACHED
    except Exception as e:
        if log:
            log("   ⚠ 직접 실행도 실패: %r" % (e,))
    for _ in range(15):
        time.sleep(1)
        if _launcher_running():
            return True
    return False


def _launcher_code_ok(since, log=None, wait=20):
    """새로 뜬 런처가 **새 코드**인가 — `click_log` 의 `[재시작] 켜짐` 줄을 읽는다.

    런처는 켜질 때 `code_stamp()`(크기·시각·md5 앞 8자리)를 남긴다. 그 지문이
    바탕화면 파일과 다르면 **옛 프로세스가 살아남은 것**이다 — 사용자가 말한
    *"재시작을 안 하면 안 먹혀, 예전 버전 그대로라서"* 가 바로 이것이다.

    `since` = 띄우기 **전** click_log 의 크기 → 그 뒤에 추가된 줄만 본다
    (옛 줄을 읽으면 지난 번 지문을 보고 통과시켜 버린다).
    ⚠ 판단할 수 없으면 **True**(막지 않는다) — 모를 때 재시작을 반복하면 더 나쁘다."""
    want = _code_md5()
    if not want:
        return True
    p = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI",
                     "click_log.txt")
    for _ in range(int(wait)):          # 런처가 그 줄을 쓸 때까지
        time.sleep(1)
        try:
            with open(p, "rb") as f:
                f.seek(since)
                tail = f.read().decode("utf-8", "replace")
        except Exception:
            return True
        for ln in reversed(tail.split(chr(10))):
            if "[재시작] 켜짐" not in ln or "지문 " not in ln:
                continue
            got = ln.split("지문 ", 1)[1][:8]
            if got == want:
                if log:
                    log("   ✔ 새 코드로 떴습니다 (지문 %s)" % got)
                return True
            if log:
                log("   ⚠ **옛 코드로 떴습니다** — 지문 %s (새 코드는 %s)"
                    % (got, want))
            return False
    if log:
        log("   (새 런처가 기록을 안 남겨 코드 확인은 건너뜁니다)")
    return True


def kill_launchers(log=None):
    """런처·섬실행기·OCR 을 **전부** 종료하고, 하나도 안 남을 때까지 확인한다.
    돌려주는 값: 전부 죽었으면 True.
    ⚠ 확인은 **프로세스**(`_any_py_running`)로 한다 — 런처 '창' 만 보면
      창을 숨긴 섬/던전 실행기가 남아 있는데 '다 죽었다' 가 된다 (2026-10-27)."""
    _ps = ("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR "
           "Name='python.exe' OR Name='MoonAI.exe'\" | Where-Object { $_.CommandLine -match "
           "'lineagem_launcher|lineagem_island|lineagem_ocr|lineagem_dungeon' -or ($_.Name -eq 'MoonAI.exe' -and $_.CommandLine -notmatch '[.]py') } | "
           "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    # ⚡ 빠른 길 — **한 번 보내고 잠깐만 쉰다.** 확인하지 않는다.
    #    `_any_py_running()` 은 한 번에 1.68초라 10번 돌면 그것만 26.8초다.
    #    Stop-Process 는 바로 먹으므로 확인은 값에 비해 너무 비쌌다.
    if RESTART_FAST:
        sh(["powershell", "-NoProfile", "-Command", _ps])
        # 🔁 **창이 사라질 때까지** 기다린다 (2026-11-09) — `_launcher_running`
        #    은 창 목록이라 **16ms** 다. 사라지면 즉시 넘어가므로 보통 더 빠르다.
        #    🚫 여기서 `_any_py_running()` 을 쓰지 말 것 — 한 번에 3.1초다.
        #    ⚠ 섬 실행기는 `--run` 이면 창을 숨긴다 → `RESTART_WAIT` 를
        #       **최소 대기**로 지켜 그것도 죽을 시간을 준다.
        _t0 = time.time()
        time.sleep(RESTART_WAIT)
        while time.time() - _t0 < KILL_WAIT_MAX:
            try:
                if not _launcher_running():
                    break
            except Exception:
                break
            time.sleep(0.25)
        else:
            if log:
                log("   ⚠ 런처 창이 %.0f초 안에 안 닫혔습니다 — 그래도 새로 띄웁니다"
                    % KILL_WAIT_MAX)
        return True
    for _try in range(2):
        sh(["powershell", "-NoProfile", "-Command", _ps])
        for _ in range(10):
            time.sleep(1)
            if not _any_py_running():
                return True
        if log and _try == 0:
            log("   ⚠ 런처가 안 죽었습니다 — 한 번 더 종료합니다")
    return not _any_py_running()


def force_restart_launcher(log=None):
    """🔁 **옛 런처를 반드시 죽이고, 새 코드로 떴는지 확인한다** (2026-10-27).

    사용자: *"업데이트하면 자동 재시작을 하는데 **다시 또 재시작을 해야지만
    먹히는 것들이 있어.** 재시작을 안 하면 안 먹혀, 예전 버전 그대로라서."*

    예전 구멍 — 종료가 실패하면 **그냥 넘어갔다**:
        if not kill_launchers(log): log("아직 남아 있습니다")
        return ensure_launcher()     # "떠 있으면 그대로" → 옛 런처가 그대로 산다
    옛 프로세스가 살아 있으면 `ensure_launcher` 는 **아무것도 띄우지 않고** True
    를 돌려줬다. 그래서 새 코드가 안 올라가고, 사용자가 손으로 한 번 더 재시작해야
    먹혔다. (낡은 프로세스가 **옛 좌표를 저장**하는 사고도 같은 뿌리다.)

    지금 하는 일 — 최대 2바퀴:
      ① 프로세스 단위로 **전부 종료**(`_any_py_running` 으로 확인)
      ② `__pycache__` 삭제 (copy2 가 mtime 을 보존해 옛 .pyc 가 살 수 있다)
      ③ **무조건 새로 띄운다** (`_spawn_launcher` — 떠 있는지 묻지 않는다)
      ④ **지문으로 새 코드인지 확인** → 다르면 한 바퀴 더

    ⚠ 클로드는 이것을 `ensure_launcher()` 한 줄로 되돌리지 말 것 — 그러면
      "두 번 재시작해야 먹힌다" 가 그대로 돌아온다.
      (`ensure_launcher` 자체는 4:50·로그온 자동 시작처럼 **켜두기만 하면 되는**
       곳에서 쓰므로 그대로 남겨둔다.)"""
    p = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI",
                     "click_log.txt")
    # ⚡ 빠른 길 — 끄고 · 캐시 지우고 · 띄운다. 지문 확인은 **안 기다린다.**
    #    ('무조건 끄고 무조건 띄운다' 는 그대로라 "두 번 재시작" 은 안 돌아온다)
    if RESTART_FAST:
        # 🔁 **지문까지 확인한다** (2026-11-09) — 예전엔 띄우고 바로 끝내서,
        #    옛 런처가 안 죽으면 **두 개가 떠 있고** 사용자가 보는 것은 옛 것이었다
        #    (*"따로 재시작을 눌러야 하는 현상"*). 다르면 **한 번 더** 끄고 띄운다.
        for _ft in (1, 2):
            if log:
                log("   옛 런처를 내리고 새로 띄웁니다 (빠른 재시작%s)"
                    % ("" if _ft == 1 else " — 2번째"))
            try:
                since = os.path.getsize(p)
            except Exception:
                since = 0
            kill_launchers(log)
            _clear_pycache(log)
            ok = _spawn_launcher(log)
            if not ok:
                if log:
                    log("   ⚠ 런처가 안 떴습니다")
                continue
            if _launcher_code_ok(since, log, wait=FAST_VERIFY_SEC):
                return True
            if _ft == 1 and log:
                log("   → 옛 런처가 살아남았습니다. **한 번 더** 확실히 내리고 띄웁니다")
        return _launcher_running()
    for _try in (1, 2):
        if log:
            log("   옛 런처를 종료합니다 (%d/2 — 전부 내려갈 때까지 확인)" % _try)
        if not kill_launchers(log) and log:
            log("   ⚠ 아직 남아 있습니다 — 그래도 새로 띄워봅니다")
        _clear_pycache(log)
        try:
            since = os.path.getsize(p)
        except Exception:
            since = 0
        if not _spawn_launcher(log):
            if log:
                log("   ⚠ 런처가 안 떴습니다")
            continue
        if _launcher_code_ok(since, log):
            return True
        if _try == 1 and log:
            log("   → 옛 프로세스가 남아 있었습니다. "
                "한 번 더 확실히 내리고 띄웁니다")
    return _launcher_running()


def ensure_launcher():
    """메인런처가 꺼져 있으면 반드시 다시 띄운다 (워치독 → 직접 실행 순). 떠 있으면 그대로."""
    if _launcher_running():
        return True
    sh(["schtasks", "/Run", "/TN", "LineageM_Watchdog"])
    for _ in range(15):
        time.sleep(1)
        if _launcher_running():
            return True
    log("   워치독 재시작 실패 → 런처 직접 실행")
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    _moon = os.path.join(os.path.dirname(sys.executable), "MoonAI.exe")
    if os.path.isfile(_moon):
        exe = _moon
    subprocess.Popen([exe, os.path.join(DESK, "lineagem_launcher.py")],
                     creationflags=0x00000008 | 0x00000200)  # DETACHED
    for _ in range(15):
        time.sleep(1)
        if _launcher_running():
            return True
    return False


def _show_launcher():
    """메인런처 창을 **뒤에서** 되살린다 — 앞으로 올리지 않는다 (2026-10-06).

    사용자: "업데이트 완료가 되어도 뒤에 있어라. 완료가 되었더라도."
    예전엔 `SW_RESTORE` + `SetForegroundWindow` 로 **일부러 앞으로** 올려서,
    업데이트가 끝나는 순간 런처가 리니지M 클라를 덮었다.
    지금은 `SW_SHOWNOACTIVATE`(최소화만 풀고 활성화 안 함) + `HWND_BOTTOM`.
    ⚠ 클로드는 여기를 `SetForegroundWindow` 로 되돌리지 말 것."""
    import ctypes
    u = ctypes.windll.user32
    found = []
    def cb(h, _):
        if u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, b, 256)
            if "리니지M 자동 실행" in b.value:
                found.append(h)
        return True
    WN = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    u.EnumWindows(WN(cb), 0)
    for h in found:
        u.ShowWindow(h, 4)          # SW_SHOWNOACTIVATE — 보이게만, 앞으로는 안 올린다
        try:
            # 🔓 2026-12-02 사용자: *"퍼플 위에 메인런처를 켜달라니까 왜 로컬들은 계속 뒤로 가냐고 · 업데이트를 햇자나"*
            #    — 업데이트가 끝날 때 여기서 **맨 뒤(HWND_BOTTOM)** 로 밀어 퍼플(전체 화면) 뒤에 숨었다.
            #    '작업 끝나면 맨 뒤' 규칙을 없앤 것과 같이 → **보이게만**: HWND_TOP(0) + NOSIZE|NOMOVE|NOACTIVATE (포커스는 안 뺏는다)
            #    세로바(x 2408~)는 클라 격자(~x 2352)와 안 겹친다.
            u.SetWindowPos(h, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        except Exception:
            pass


def ensure_keepalive():
    """(2026-08-09 사용자 지시) 10분마다 상시감시는 사용하지 않는다.
    이미 등록돼 있으면 삭제하고, 새로 만들지 않는다. 자동 실행은 새벽 4:50만."""
    try:
        q = sh(["schtasks", "/Query", "/TN", "LineageM_KeepAlive"])
        if q.returncode == 0:
            r = sh(["schtasks", "/Delete", "/F", "/TN", "LineageM_KeepAlive"])
            if r.returncode == 0:
                log("   ✔ 10분마다 상시감시(KeepAlive) 예약 작업 삭제 — 새벽 4:50만 사용")
    except Exception:
        pass


def _task_points_elsewhere(name, wd):
    """예약 작업 `name` 이 있는데 **바탕화면 워치독(wd)이 아닌 것**을 켜면 True (없거나 못 보면 False).
    2026-12-01 — 재부팅 때 저장소 폴더 쪽이 켜져 로컬이 메인 좌표로 돈 사고 뒤 넣었다."""
    try:
        q = sh(["schtasks", "/Query", "/TN", name, "/V", "/FO", "LIST"])
        if q.returncode != 0:
            return False
        out = (q.stdout or "").lower()
        return wd.lower() not in out
    except Exception:
        return False


def ensure_autostart_0450():
    """새벽 4시 50분 자동 시작 예약 작업 — 그 시각에 런처가 꺼져 있으면 워치독이 되살린다.
    (워치독은 이미 켜져 있으면 아무것도 하지 않으므로 중복 실행 걱정 없음)"""
    try:
        exe = sys.executable.replace("python.exe", "pythonw.exe")
        wd = os.path.join(DESK, "lineagem_watchdog.py")
        q = sh(["schtasks", "/Query", "/TN", "LineageM_AutoStart_0450"])
        if q.returncode == 0 and not _task_points_elsewhere("LineageM_AutoStart_0450", wd):
            return
        if q.returncode == 0:
            log("   🚨 새벽 4:50 예약이 바탕화면 워치독이 아닌 것을 켜고 있었다 — 바탕화면 것으로 다시 만든다")
        r = sh(["schtasks", "/Create", "/F", "/TN", "LineageM_AutoStart_0450",
                "/SC", "DAILY", "/ST", "04:50",
                "/TR", f'"{exe}" "{wd}"'])
        if r.returncode == 0:
            log("   ✔ 새벽 4:50 자동 시작 예약 작업 등록 (꺼져 있으면 자동 실행)")
        else:
            log(f"   ⚠ 4:50 자동 시작 등록 실패: {(r.stderr or r.stdout or '').strip()[:60]}")
    except Exception:
        pass


def ensure_logon_start():
    """🔁 **재부팅(로그온) 하면 메인런처와 클로드를 자동으로 켠다** (2026-10-14 사용자 요청).

    `LineageM_AutoStart_0450` 은 새벽 4:50 **그 시각에만** 돈다. 낮에 재부팅하면
    다음 날 새벽까지 꺼진 채로 남는다 → **로그온 트리거**를 따로 둔다.

    · 런처: 예약 작업 `LineageM_Logon` (로그온 40초 뒤 워치독 실행).
      워치독은 **이미 켜져 있으면 아무것도 하지 않으므로** 중복 걱정이 없다.
    · 🚫 **클로드는 자동으로 켜지 않는다** (2026-10-21 사용자 지시). 예전에 만들던
      시작프로그램 바로가기가 **로그온 때마다 문서 폴더를 열어** 지웠다 (아래 ② 참조).
      클로드 앱은 사용자가 직접 켠다.

    ⚠ 이건 '실행은 사용자가 시킬 때만'(2026-08-10)의 **런처를 켜두는 예약** 쪽이다 —
      창을 살려둘 뿐 **클릭 작업을 시작하지 않는다.** 클로드는 여기에
      게임 작업 자동 시작을 붙이지 말 것."""
    # ① 런처 — 로그온 예약 작업
    try:
        exe = sys.executable.replace("python.exe", "pythonw.exe")
        wd = os.path.join(DESK, "lineagem_watchdog.py")
        q = sh(["schtasks", "/Query", "/TN", "LineageM_Logon"])
        if q.returncode == 0 and _task_points_elsewhere("LineageM_Logon", wd):
            log("   🚨 재부팅 자동 시작이 바탕화면 워치독이 아닌 것을 켜고 있었다 — 바탕화면 것으로 다시 만든다")
            q = sh(["schtasks", "/Query", "/TN", "LineageM_Logon_없음"])   # 아래에서 다시 만들게
        if q.returncode != 0:
            r = sh(["schtasks", "/Create", "/F", "/TN", "LineageM_Logon",
                    "/SC", "ONLOGON", "/DELAY", "0000:40",
                    "/TR", f'"{exe}" "{wd}"'])
            if r.returncode == 0:
                log("   ✔ 재부팅(로그온) 자동 시작 예약 작업 등록 — 40초 뒤 런처")
            else:
                log("   ⚠ 로그온 자동 시작 등록 실패: "
                    + (r.stderr or r.stdout or "").strip()[:60])
    except Exception:
        pass
    # ② 🚫🚫 **클로드 시작프로그램 바로가기는 만들지 않는다 — 지운다**
    #    (2026-10-21 사용자 지시 — 절대 규칙)
    #
    #    사용자: *"너 왜 재시작 하거나 중간에 수시로 문서를 여는 거야?
    #    **문서폴더 절대 열지 말아라 — 내가 열지 않는 한 너가 자동으로 열지 마!!!!"*
    #
    #    🚨 원인 — 2026-10-14 에 내가 만든 그 바로가기가 **깨져 있었다**:
    #        만들어진 것   Args : shell:AppsFolderClaude_pzs8sxrjxfjjc!Claude
    #        올바른 것     Args : shell:AppsFolder\Claude_pzs8sxrjxfjjc!Claude
    #                                            ↑ 백슬래시가 사라졌다
    #    PowerShell 명령을 Python 문자열로 적을 때
    #        "$s.Arguments = 'shell:AppsFolder' + $a.AppID; "
    #    의 `'` 를 **Python 이 `'` 로 읽어** 백슬래시가 없어진 것이다.
    #    그래서 explorer 가 그 인수를 못 알아듣고 **로그온할 때마다
    #    기본 폴더(문서·내 PC) 창을 열었다.**
    #
    #    ⚠ 고쳐서 다시 만들지 말 것. 사용자가 "자동으로 열지 마" 라고 했고,
    #      `explorer.exe` 로 앱을 띄우는 방식은 **인수가 조금만 틀어져도 폴더가 열린다.**
    #      클로드 앱은 **사용자가 직접** 켠다.
    #    ⚠ 런처 자동 시작(① `LineageM_Logon`)은 **그대로 둔다** —
    #      그것은 `pythonw lineagem_watchdog.py` 라 explorer 와 아무 관계가 없다.
    try:
        _sp = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows",
                           "Start Menu", "Programs", "Startup", "Claude.lnk")
        if os.path.exists(_sp):
            os.remove(_sp)
            log("   🚫 로그온 때 문서 폴더를 열던 'Claude.lnk' 바로가기를 지웠습니다")
    except Exception:
        pass


def ensure_shortcut_icon():
    """바탕화면 메인런처 바로가기 아이콘을 moon.ico로 통일 (모든 컴퓨터 공통)."""
    try:
        ico = os.path.join(DESK, "moon.ico")
        if not os.path.exists(ico):
            return
        ps = (
            "$sh = New-Object -ComObject WScript.Shell; "
            "$dt = [Environment]::GetFolderPath('Desktop'); "
            "Get-ChildItem \"$dt\\*.lnk\" | ForEach-Object { "
            "$s = $sh.CreateShortcut($_.FullName); "
            "if (($s.Arguments -match 'open_launcher|lineagem_launcher') -or "
            "($s.TargetPath -match 'open_launcher|lineagem_launcher')) { "
            "if ($s.IconLocation -notmatch 'moon') { "
            "$s.IconLocation = '" + ico.replace("\\", "\\\\") + ",0'; $s.Save() } } }"
        )
        sh(["powershell", "-NoProfile", "-Command", ps])
    except Exception:
        pass


# ── 🔐 좌표 잠금 — '허락한 것만' 받는다 (2026-09-09 사용자 지시) ──────────
# 사용자: "내가 올리라는 것만 올리면 되는데, 로컬이 여기 좌표를 받아들이는 경우가 있다.
#          여기에 명령한 것 딱 그것만 받아들여야 한다."
#
# 업데이트 안에서 coords.json 을 건드리는 길이 여러 개다 (항목 동기화·프리셋 동기화·
# 되돌리기 지시서·유실 복구…). 하나씩 막으면 새 코드가 생길 때마다 또 샌다.
# 그래서 **길목을 하나로** 잡는다:
#   ① 업데이트 시작 전에 로컬 coords.json 을 통째로 찍어둔다
#   ② 끝날 때 다시 읽어, **허락 목록에 없는 키는 전부 찍어둔 값으로 되돌린다**
# 허락 목록 = share_coords.json 의 keys (메인이 "이것만 받아라"라고 적은 것)
#            + 로컬 자기 데이터라 되돌리면 안 되는 것 (메모 자리)
_GUARD_ALWAYS_OK = ("float_memo_positions",)   # 로컬 자기 백업에서 되살린 것


def _coords_guard_path():
    d = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, "_update_coords_guard.json")


def coords_guard_snapshot(log):
    """업데이트 시작 전 로컬 좌표를 찍어둔다 (로컬 컴퓨터에서만)."""
    try:
        p = os.path.join(DESK, "coords.json")
        # 파일이 없거나 망가졌으면 잠그지 않는다 — 유실 복구가 동작해야 하므로
        if not os.path.exists(p) or os.path.getsize(p) <= 2000:
            log("   🔐 좌표 잠금: 로컬 좌표가 없거나 작아 잠그지 않음 (복구 우선)")
            return
        with open(p, encoding="utf-8") as f:
            cur = json.load(f)
        allow = []
        try:
            m = os.path.join(REPO, "share_coords.json")
            if os.path.exists(m):
                with open(m, encoding="utf-8") as f:
                    allow = [str(k) for k in ((json.load(f) or {}).get("keys") or [])]
        except Exception:
            allow = []
        # 📏 역산 좌표 통로도 허락 목록에 넣는다 — 안 넣으면 `coords_guard_restore`
        #    가 업데이트 끝에 **방금 고친 좌표를 도로 되돌린다** (2026-09-09 잠금).
        try:
            m2 = os.path.join(REPO, "share_coords_fix.json")
            if os.path.exists(m2):
                with open(m2, encoding="utf-8") as f:
                    for k in ((json.load(f) or {}).get("keys") or []):
                        if str(k) not in allow:
                            allow.append(str(k))
        except Exception:
            pass
        with open(_coords_guard_path(), "w", encoding="utf-8") as f:
            json.dump({"snap": cur, "allow": allow}, f, ensure_ascii=False)
        log(f"   🔐 좌표 잠금: 이번에 받을 항목만 허용 — "
            + (", ".join(allow) if allow else "없음(좌표는 하나도 안 받음)"))
        # 📦 **덮어쓰기 직전 좌표를 파일로도 남긴다** (2026-09-30).
        # `restore_coords.py` 는 예전부터 `*_before_update_coords.json` 을 찾는데,
        # **그 파일을 만드는 코드가 아예 없었다** — 그래서 사고가 났을 때
        # '업데이트 직전' 시점으로 되돌릴 수가 없고 하루 1회 백업에 의존해야 했다.
        # 잠금 스냅샷(json 한 덩어리)만으로는 사용자가 손으로 꺼낼 수 없으므로
        # 복구 도구들이 바로 쓸 수 있는 이름으로 함께 남긴다.
        try:
            import shutil as _sh
            _bd = os.path.join(os.environ.get("LOCALAPPDATA", DESK),
                               "MoonAI", "backups")
            os.makedirs(_bd, exist_ok=True)
            _now = time.strftime("%Y%m%d_%H%M%S")
            _kept = []
            for _f in ("coords.json", "island_coords.json"):
                _src = os.path.join(DESK, _f)
                if os.path.exists(_src) and os.path.getsize(_src) > 2000:
                    _sh.copy2(_src, os.path.join(_bd, f"{_now}_before_update_{_f}"))
                    _kept.append(_f)
            if _kept:
                log(f"   📦 업데이트 직전 좌표 백업: backups\\{_now}_before_update_* "
                    f"({', '.join(_kept)}) — 되돌리려면 py restore_coords.py")
        except Exception as _e:
            log(f"   ⚠ 업데이트 직전 좌표 백업 실패: {_e}")
    except Exception as e:
        log(f"   ⚠ 좌표 잠금 준비 실패: {e}")


def coords_guard_restore(log):
    """끝날 때 — 허락 목록에 없는 키는 전부 원래대로 되돌린다."""
    p = _coords_guard_path()
    try:
        if not os.path.exists(p):
            return
        with open(p, encoding="utf-8") as f:
            g = json.load(f) or {}
        snap = g.get("snap") or {}
        allow = set(g.get("allow") or []) | set(_GUARD_ALWAYS_OK)
        # 🔓 **지금(pull 뒤) 저장소의 허락 목록도 합친다** (2026-11-04).
        #    snapshot 은 업데이트 **시작 전**에 찍히므로 그때 저장소는 옛 판이다 →
        #    이번에 새로 허락된 항목이 목록에 없어 **받자마자 되돌려졌다.**
        #    🚫 이 합치기를 없애지 말 것 — 없애면 좌표 배포가 영원히 한 판 늦는다.
        try:
            _m = os.path.join(REPO, "share_coords.json")
            if os.path.exists(_m):
                with open(_m, encoding="utf-8") as _f:
                    _d = json.load(_f) or {}
                _now_ok = set(str(k) for k in (_d.get("keys") or []))
                _now_ok |= set(str(k) for k in (_d.get("force") or []))
                _add = _now_ok - allow
                if _add:
                    log("   🔓 이번에 새로 허락된 항목도 지킨다: "
                        + ", ".join(sorted(_add)))
                allow |= _now_ok
        except Exception:
            pass
        if not snap:
            return
        dst = os.path.join(DESK, "coords.json")
        with open(dst, encoding="utf-8") as f:
            now = json.load(f)
        changed = []
        for k in set(snap) | set(now):
            if k in allow:
                continue
            if snap.get(k) != now.get(k):
                changed.append(k)
                if k in snap:
                    now[k] = snap[k]        # 원래 값으로 되돌린다
                else:
                    now.pop(k, None)        # 원래 없던 키는 없앤다
        if changed:
            _atomic_json(dst, now)
            log(f"   🔐 좌표 잠금: 허락하지 않은 {len(changed)}개를 되돌림 — "
                + ", ".join(sorted(changed)[:8])
                + (" …" if len(changed) > 8 else ""))
        else:
            log("   🔐 좌표 잠금: 허락한 것 외에는 바뀐 게 없음 ✔")
    except Exception as e:
        log(f"   ⚠ 좌표 잠금 복원 실패: {e}")
    finally:
        try:
            os.remove(p)
        except Exception:
            pass


def _coords_guard_resnap(new_cfg):
    """좌표를 정당하게 되돌린 뒤엔 잠금의 '원본 사진'도 그 값으로 바꿔야 한다.
    안 그러면 finish() 의 잠금이 방금 되돌린 것을 다시 원위치시킨다."""
    p = _coords_guard_path()
    try:
        if not os.path.exists(p):
            return
        with open(p, encoding="utf-8") as f:
            g = json.load(f) or {}
        g["snap"] = new_cfg
        with open(p, "w", encoding="utf-8") as f:
            json.dump(g, f, ensure_ascii=False)
    except Exception:
        pass


# 이 표시를 바꾸면 **각 컴퓨터에서 딱 한 번** 좌표 되돌리기가 다시 실행된다.
# (사용자가 "업데이트 받을 때 좌표 전부 되돌려줘" 라고 할 때마다 날짜를 새로 적는다)
#
# ⚠ 비워두는 것이 기본이다 (2026-09-14). 이것이 켜져 있으면 **아직 한 번도 안 돌린
#   로컬**이 업데이트할 때 자기 coords.json 을 옛 백업으로 통째로 갈아끼운다 —
#   사용자 신고 "몇몇 로컬은 다시 입혀버려서 내가 저장한 거랑 달라진다" 의 범인이었다.
#   CLAUDE.md 규칙: **되돌리기 지시서는 쓰고 나면 반드시 비운다.**
#   (20260910_restore_local_coords 는 할 일을 마쳐서 껐다)
COORDS_ROLLBACK_ID = ""


# 🏢 **오만의탑 '층'(칸23) 자동 되살리기** — 컴퓨터당 한 번만 (2026-11-05).
#   사고: 11-04 17:15 `68a6522` 가 share_island.json 에
#     keys=[수금_오만의탑, …] · presets=true 로 배포했는데,
#     keep_cells 에 **물약 칸(12·13)만** 적고 **층 칸(23)을 빼먹었다.**
#     → 로컬 16슬롯의 칸23 좌표와 프리셋이 메인 것으로 통째로 갈렸고,
#       실측하니 **15개가 5층** 이라 6·7·8층 프리셋을 골라도 5층이 눌렸다.
#   🚫 **지금 값이 배포된 값과 같을 때만** 되살린다 = 갈아끼워진 증거가 있을 때만.
#      사용자가 이미 고쳤으면 값이 달라서 건너뛴다 → 또 돌아도 무해하다.
#   🚫 칸24(정화 고르는 자리)·물약·이름·ON/OFF·반복은 **건드리지 않는다.**
#      칸24 는 16슬롯 전부 창안 (328~332,157~159) = 3번째 줄 고정이라 층과 무관하다.
#   🔚 2026-11-12 — **껐다.** 일주일 동안 할 일을 마쳤고, CLAUDE.md 규칙이
#      *"되돌리기 지시서는 쓰고 나면 반드시 비운다"* 다. 켜둔 채 섬/던전 값을
#      다시 뿌리면, 아직 표시가 안 남은 컴퓨터가 '지금 값 = 배포 값' 으로 보고
#      **옛 백업(491 창 시절일 수 있다)의 칸23 을 되살린다.**
#      🚫 다시 켜지 말 것. 층은 슬롯 칸의 [🏢 ▾] 로 고른다.
FLOOR_FIX_ID = ""
FLOOR_FIX_KEY = "수금_오만의탑"
FLOOR_FIX_IDX = 22                      # 칸23 (0부터)


def fix_omanst_floor_once(log):
    """🏢 갈아끼워진 오만의탑 칸23(층)·프리셋을 **자기 백업**으로 되살린다 — 한 번만."""
    if not FLOOR_FIX_ID:
        return
    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
    done_p = os.path.join(ldir, "restore_done.json")
    done = load_done(done_p)
    if done.get(FLOOR_FIX_ID):
        return                                   # 이 컴퓨터에서 이미 했다

    def _mark():
        done[FLOOR_FIX_ID] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_done(done_p, done)

    K, FI = FLOOR_FIX_KEY, FLOOR_FIX_IDX
    try:
        dst_p = os.path.join(DESK, "island_coords.json")
        if not os.path.exists(dst_p) or os.path.getsize(dst_p) < 2000:
            return                               # 좌표가 없으면 유실복구 쪽 일이다
        with open(dst_p, encoding="utf-8-sig") as f:
            dst = json.load(f)
        sent_p = os.path.join(REPO, "share_island_data.json")
        if not os.path.exists(sent_p):
            return
        with open(sent_p, encoding="utf-8-sig") as f:
            sent = json.load(f) or {}
        cur_sl = dst.get(K) or []
        sent_sl = sent.get(K) or []
        if not cur_sl or not sent_sl:
            return

        def _c23(sl, i):
            cs = ((sl[i] if i < len(sl) else None) or {}).get("coords") or []
            return cs[FI] if len(cs) > FI else None

        # ① 갈아끼워진 슬롯 = 지금 값이 배포된 값과 **똑같은** 것
        same = [i for i in range(min(16, len(cur_sl)))
                if _c23(cur_sl, i) and _c23(sent_sl, i)
                and list(_c23(cur_sl, i)) == list(_c23(sent_sl, i))]
        sp_now = (dst.get("_presets") or {}).get(K) or []
        sp_sent = (sent.get("_presets") or {}).get(K) or []
        pres_same = bool(sp_now and sp_sent and json.dumps(
            sp_now, sort_keys=True) == json.dumps(sp_sent, sort_keys=True))
        if not same and not pres_same:
            log("   🏢 오만의탑 층 — 이미 이 컴퓨터 것입니다 (되살릴 것 없음)")
            _mark()
            return

        # ② 백업에서 '배포 값과 다른' 칸23 을 찾는다 (최신부터)
        bk = os.path.join(ldir, "backups")
        cands = []
        if os.path.isdir(bk):
            for nm in sorted(os.listdir(bk), reverse=True):
                if "island_coords" in nm and nm.endswith(".json"):
                    cands.append(os.path.join(bk, nm))
        found, pres = {}, None
        for p in cands:
            try:
                with open(p, encoding="utf-8-sig") as f:
                    b = json.load(f)
            except Exception:
                continue
            if not isinstance(b, dict):
                continue
            bsl = b.get(K) or []
            for i in same:
                if i in found:
                    continue
                bc = _c23(bsl, i)
                sc = _c23(sent_sl, i)
                if bc and (not sc or list(bc) != list(sc)):
                    found[i] = list(bc)
            if pres is None and pres_same:
                bp = (b.get("_presets") or {}).get(K) or []
                if bp and json.dumps(bp, sort_keys=True) != json.dumps(
                        sp_sent, sort_keys=True):
                    pres = bp
            if len(found) >= len(same) and (pres is not None or not pres_same):
                break

        if not found and pres is None:
            _what = []
            if same:
                _what.append("칸23 %d슬롯" % len(same))
            if pres_same:
                _what.append("프리셋")
            log("   🏢 오만의탑 층 — %s 가 메인 것으로 갈려 있는데 "
                "**이 컴퓨터 백업에 옛 값이 없습니다**" % (" · ".join(_what) or "설정"))
            log("      → 오만의탑 창에서 슬롯 칸의 [🏢 ▾] 로 갈 층을 골라주세요. "
                "그러면 칸23 좌표와 무관하게 그 층 줄을 누릅니다 (정화 인식은 그대로)")
            return                               # 표시하지 않는다 — 다음에 다시 시도
        # ③ 되살린다 (직전 상태 백업)
        try:
            os.makedirs(bk, exist_ok=True)
            with open(os.path.join(bk, time.strftime("%Y%m%d_%H%M%S")
                                   + "_before_floorfix_island_coords.json"),
                      "w", encoding="utf-8") as f:
                json.dump(dst, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        for i in sorted(found):
            cs = (dst[K][i] or {}).setdefault("coords", [])
            while len(cs) <= FI:
                cs.append(None)
            cs[FI] = found[i]
        if pres is not None:
            dst.setdefault("_presets", {})[K] = pres
        tmp = dst_p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dst, f, ensure_ascii=False, indent=2)
        os.replace(tmp, dst_p)
        log("   🏢 오만의탑 층 되살림 ✔ 칸23 %d개%s — "
            "슬롯 %s (칸24 정화·물약·이름·ON/OFF 는 그대로)"
            % (len(found), " + 프리셋" if pres is not None else "",
               [i + 1 for i in sorted(found)]))
        _mark()
    except Exception as e:
        log("   ⚠ 오만의탑 층 되살리기 실패: %s" % e)


def restore_local_coords_once(log):
    """🔁 이 컴퓨터가 **자기 백업**으로 좌표를 통째로 되돌린다 — 한 번만.

    2026-09-10 사용자 지시: "업데이트 받을 때 다시 좌표 전부 되돌려줘."
    (save_cfg 가 파일을 통째로 덮어써서 낡은 런처가 좌표를 되돌려놓던 사고 뒤처리)

    가져오는 곳은 **그 컴퓨터 자기 것뿐이다** — 메인 좌표는 절대 쓰지 않는다:
      1순위 usersave/coords.json ([💾 좌표저장] 로 직접 저장해둔 것)
      2순위 usersave/history/*coords.json
      3순위 backups/*coords.json
    좌표 개수가 가장 많은 정상본을 고른다."""
    if not COORDS_ROLLBACK_ID:
        return          # 지시서가 비어 있으면 아무것도 하지 않는다 (기본값)
    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
    done_p = os.path.join(ldir, "restore_done.json")
    done = load_done(done_p)
    if done.get(COORDS_ROLLBACK_ID):
        return                                   # 이 컴퓨터에서 이미 했다
    dst = os.path.join(DESK, "coords.json")
    cands = []
    try:
        us = os.path.join(ldir, "usersave", "coords.json")
        if os.path.exists(us):
            cands.append(("💾 좌표저장", us))
        hd = os.path.join(ldir, "usersave", "history")
        if os.path.isdir(hd):
            for fn in sorted(os.listdir(hd), reverse=True):
                if fn.endswith("coords.json") and "island" not in fn and "local" not in fn:
                    cands.append(("저장 이력", os.path.join(hd, fn)))
        bd = os.path.join(ldir, "backups")
        if os.path.isdir(bd):
            for fn in sorted(os.listdir(bd), reverse=True):
                if fn.endswith("coords.json") and "island" not in fn:
                    cands.append(("자동 백업", os.path.join(bd, fn)))
    except Exception as e:
        log(f"   ⚠ 좌표 되돌리기: 백업을 찾지 못했습니다 ({e})")
        return
    # 순서대로 보고 **처음 만나는 정상본**을 쓴다 (CLAUDE.md 규칙):
    #   usersave([💾 좌표저장] — 사용자가 직접 저장한 것) → 저장 이력 → 자동 백업
    # '개수가 제일 많은 것'을 고르면 오래되고 엉뚱한 백업이 뽑힐 수 있다.
    best = None                                   # (좌표개수, 이름, 경로, 내용)
    for tag, p in cands[:40]:
        try:
            if os.path.getsize(p) <= 2000:
                continue
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            c = _count_coords(p)
            if c <= 0:
                continue                          # 비었거나 깨진 것은 건너뛴다
            best = (c, tag, p, d)
            break
        except Exception:
            continue
    if not best:
        log("   🔁 좌표 되돌리기: 쓸 만한 백업이 없어 건너뜁니다 (좌표는 그대로)")
        return
    cnt, tag, path, data = best
    try:
        now_cnt = _count_coords(dst) if os.path.exists(dst) else 0
        # 되돌리기 직전 현재 상태도 남긴다
        if os.path.exists(dst):
            st = time.strftime("%Y%m%d_%H%M%S")
            shutil.copy2(dst, os.path.join(ldir, "backups",
                                           f"{st}_before_rollback_coords.json"))
        _atomic_json(dst, data)
        _coords_guard_resnap(data)               # 잠금이 이걸 되돌리지 않게
        done[COORDS_ROLLBACK_ID] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_done(done_p, done)
        log(f"   🔁 좌표 되돌리기 ✔ {tag} 에서 복원 — 좌표 {now_cnt}개 → {cnt}개 "
            f"({os.path.basename(path)}) · 직전 상태는 backups 에 보관")
    except Exception as e:
        log(f"   ⚠ 좌표 되돌리기 실패: {e}")


def finish(msg=""):
    """모든 종료 경로 공통: 런처 재시작 확인 → 창 띄워서 보여줌 → '5초 후 꺼짐' 알림 → 종료."""
    # 🔐 런처를 되살리기 **전에** 되돌린다 — 런처가 시작하면서 좌표를 읽기 때문
    coords_guard_restore(log)
    ensure_keepalive()               # 상시감시 예약 작업 보장 (없으면 등록)
    ensure_autostart_0450()          # 새벽 4:50 자동 시작 보장 (없으면 등록)
    ensure_logon_start()             # 🔁 재부팅(로그온) 하면 런처·클로드 자동 시작
    ensure_shortcut_icon()           # 바로가기 아이콘 통일 (moon.ico)
    ok = ensure_launcher()
    if ok:
        time.sleep(2)               # 워치독의 시작 최소화가 지나간 뒤
        _show_launcher()            # 런처를 **뒤에서** 되살린다 (앞으로 올리지 않음)
    if msg:
        log(""); log(msg)
    log("✔ 메인런처 실행 확인 (뒤에서 띄움 — 작업표시줄에서 꺼내세요)"
        if ok else "⚠ 메인런처 재시작 실패 — 클로드 확인 필요")
    log("이 창은 5초 후에 꺼집니다")
    root.after(5000, root.destroy)


def main():
    global REPO
    try:
        if not REPO:
            # 자동복구: 저장소가 없으면 바로 새로 받는다
            dest = os.path.join(HERE, "Moon-AI")
            log("⚠ Moon-AI 저장소가 없습니다 — git clone으로 새로 받는 중...")
            if clone_repo(dest, log):
                REPO = dest
                log(f"   ✔ clone 완료: {dest}")
            else:
                log_trouble("저장소 없음 + clone 실패 (인터넷/깃 확인)")
                log("⚠ 저장소를 받지 못했습니다 — 런처만 다시 띄웁니다")
                finish("⚠ 저장소를 못 받았습니다 (런처는 살려둠)")
                return
        log(f"저장소: {REPO}")
        _bn = backup_coords()
        log(f"0) 좌표 자동 백업 {_bn}개 (LOCALAPPDATA\\MoonAI\\backups)")
        MERGE_FILES = ("coords.json", "island_coords.json")   # 동기화 대상 좌표 (메인이 원본)
        # 좌표 동기화 정책: 좌표는 모든 컴퓨터가 동일하고 메인이 유일한 원본.
        # 메인이 아닌 컴퓨터는 병합 없이 '통째로' 원격(메인) 버전으로 맞춘다.
        is_main = False
        try:
            with open(os.path.join(DESK, "local_config.json"), encoding="utf-8") as fp:
                is_main = bool(json.load(fp).get("is_main"))
        except Exception:
            pass
        # 🔐 로컬 컴퓨터는 여기서 좌표를 통째로 찍어둔다 —
        #    업데이트가 끝날 때(finish) '허락한 항목' 외에는 전부 되돌린다.
        #    (메인은 좌표 원본이라 잠그지 않는다)
        if not is_main:
            coords_guard_snapshot(log)
        log("1) GitHub에서 최신 버전 받는 중...")
        old = sh(["git", "rev-parse", "HEAD"], REPO).stdout.strip()
        # 저장소 맞추기는 sync_repo 가 **끝까지 스스로** 한다 (잠금 해제 → 재시도 →
        # 마지막엔 새로 받아 바꿔 끼움). 실패해도 멈추지 않고 배포·재시작까지 간다.
        git_ok = sync_repo(log, is_main)
        if not git_ok:
            log_trouble("저장소 동기화 실패 — 지금 있는 파일로 계속 진행")
        new = sh(["git", "rev-parse", "HEAD"], REPO).stdout.strip()
        changed = []
        if old != new:
            changed = sh(["git", "diff", "--name-only", old, new], REPO).stdout.split()
            log(f"2) 새 버전 반영: {old[:7]} → {new[:7]} (변경 {len(changed)}개 파일)")
        else:
            log("2) 이미 최신입니다 — 코드 파일만 동기화합니다")

        # 2-1) 업데이터 자신이 새 버전이면 — 새 업데이터로 갈아타고 이어서 진행한다.
        #      (예전엔 다음 번 업데이트에야 새 로직이 적용돼 두 번 눌러야 했음)
        try:
            _me_repo = os.path.join(REPO, "lineagem_update.py")
            _me_desk = os.path.join(DESK, "lineagem_update.py")
            _relaunched = "--relaunched" in sys.argv
            _differs = False
            if os.path.exists(_me_repo) and os.path.exists(_me_desk):
                with open(_me_repo, "rb") as _fa, open(_me_desk, "rb") as _fb:
                    _differs = _fa.read() != _fb.read()
            if _differs and not _relaunched:
                log("2-1) 업데이트 프로그램이 새 버전 — 새 버전으로 갈아타고 계속합니다")
                shutil.copy2(_me_repo, _me_desk)
                _exe = sys.executable.replace("python.exe", "pythonw.exe")
                subprocess.Popen([_exe, _me_desk, "--relaunched"],
                                 creationflags=0x08000000)
                root.after(300, root.destroy)
                return
        except Exception as _e:
            log(f"   ⚠ 업데이터 자체 갱신 확인 실패: {_e}")

        log("3) 런처·실행기·OCR 전부 종료... (좌표를 되돌려 쓰는 프로세스 차단)")
        sh(["powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe' OR Name='MoonAI.exe'\" | "
            "Where-Object { $_.CommandLine -match 'lineagem_launcher|lineagem_island|lineagem_ocr|lineagem_dungeon' -or ($_.Name -eq 'MoonAI.exe' -and $_.CommandLine -notmatch '[.]py') } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"])
        time.sleep(1.2)

        # 복사가 실패해도 런처는 반드시 다시 띄운다(꺼진 채로 방치 금지) → 오류는 잡아두고 뒤에서 보고
        copy_err = None
        for _copy_try in (1, 2):
          try:
            log("4) 파일 복사..." if _copy_try == 1 else "4) 파일 복사 재시도...")
            n = 0
            code_fail = []
            for f in _all_code_files():               # 코드는 항상 동기화 (저장소 전체)
                s = os.path.join(REPO, f)
                if not os.path.exists(s):
                    continue
                dst = os.path.join(DESK, f)
                okc = False
                for _t in (1, 2, 3):                  # 파일이 잠겨 있을 수 있어 3회까지 재시도
                    try:
                        shutil.copy2(s, dst)
                        with open(s, "rb") as fa, open(dst, "rb") as fb:
                            okc = fa.read() == fb.read()   # 바이트 단위 검증
                    except Exception:
                        okc = False
                    if okc:
                        break
                    time.sleep(0.6)
                if okc:
                    n += 1
                else:
                    code_fail.append(f)
            if code_fail:
                log("   ⚠ 코드 복사 실패: " + ", ".join(code_fail))
                raise RuntimeError("코드 복사 실패: " + ", ".join(code_fail))
            # 데이터(좌표): 병합 없음 — 메인이 아니면 원격(메인) 버전으로 통째로 동기화.
            # 메인 컴퓨터는 자기(바탕화면) 좌표가 원본이므로 절대 덮어쓰지 않음.
            for f in DATA_FILES:
                s = os.path.join(REPO, f)
                if not os.path.exists(s):
                    continue
                dst = os.path.join(DESK, f)
                if f in MERGE_FILES:
                    # (2026-08-17) 좌표는 어떤 컴퓨터에서도 통째로 덮어쓰지 않는다.
                    # 로컬 좌표가 그 컴퓨터의 원본 — 공유가 필요하면 share_*.json 으로만.
                    log(f"   {f}: 좌표는 그대로 둡니다 (덮어쓰기 안 함)")
                    continue
                try:
                    with open(s, "rb") as fa, open(dst, "rb") as fb:
                        if fa.read() == fb.read():
                            log(f"   {f}: 이미 메인과 동일")
                            continue
                except Exception:
                    pass                       # 로컬에 없거나 비교 실패 → 반영 진행
                # 덮어쓰기 직전 현재 좌표를 따로 백업 (되돌리고 싶을 때 대비)
                if f in MERGE_FILES and os.path.exists(dst):
                    try:
                        import datetime as _dt
                        _bd = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "backups")
                        os.makedirs(_bd, exist_ok=True)
                        _st = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
                        shutil.copy2(dst, os.path.join(_bd, f"{_st}_before_update_{f}"))
                    except Exception:
                        pass
                shutil.copy2(s, dst); n += 1
                # 복사 검증 — 메인과 바이트 단위로 일치하는지 확인
                try:
                    with open(s, "rb") as fa, open(dst, "rb") as fb:
                        ok = fa.read() == fb.read()
                except Exception:
                    ok = False
                if ok:
                    log(f"   좌표 동기화: {f} — 메인과 100% 일치 확인 ✔ (좌표 {_count_coords(dst)}개)")
                    if f in MERGE_FILES:
                        log(f"      (이전 좌표는 백업됨 — 되돌리려면 런처 [♻ 좌표복구])")
                else:
                    log(f"   ⚠ {f} 복사 검증 실패 — 업데이트를 한 번 더 실행해주세요")
            if not is_main:
                # ⚠ 동기화 하나가 터져도 **파일복사를 멈추지 않는다** (2026-11-08).
                #   `fix_omanst_floor_once` 가 예외를 흘려서, 뒤에 있는
                #   `click_templates` 배포가 통째로 건너뛰어지는 사고가 있었다
                #   (막혀 있던 파일 92개 — 수호성·복구 그림이 안 넘어왔다).
                #   🚫 이 감싸기를 없애지 말 것 — 하나가 실패해도 나머지는 받아야 한다.
                # 🔁 먼저 이 컴퓨터 자기 백업으로 좌표를 되돌린다 (한 번만).
                #    그 위에 아래 동기화(허락한 항목)가 얹힌다.
                # 🏢 오만의탑 층은 동기화가 **얹힌 뒤에** 되살린다 (한 번만) —
                #    순서가 중요하다. 앞에 두면 sync_island_keys 가 또 덮는다.
                for _syn, _nm in ((restore_local_coords_once, "좌표 되돌리기"),
                                  (sync_times,       "시간 동기화"),
                                  (sync_coord_keys,  "항목 좌표 동기화"),
                                  (sync_coord_fix,   "역산 좌표 동기화"),
                                  (sync_island_keys, "던전 동기화"),
                                  (sync_recs,        "녹화 동기화"),
                                  (fix_omanst_floor_once, "오만의탑 층 복구"),
                                  (apply_restore_order,   "되돌리기 지시")):
                    try:
                        _syn(log)
                    except Exception as _se:
                        log(f"   ⚠ {_nm} 실패(건너뜀): {_se}")
            # 섬/던전 창 위치(island_win_pos.json)도 메인 것을 받는다
            try:
                src_w = os.path.join(REPO, "island_win_pos.json")
                if os.path.exists(src_w) and not is_main:
                    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
                    os.makedirs(ldir, exist_ok=True)
                    dst_w = os.path.join(ldir, "island_win_pos.json")
                    same_w = False
                    try:
                        with open(src_w, "rb") as fa, open(dst_w, "rb") as fb:
                            same_w = fa.read() == fb.read()
                    except Exception:
                        pass
                    if not same_w:
                        shutil.copy2(src_w, dst_w); n += 1
                        log("   🪟 섬/던전 창 위치 동기화: island_win_pos.json ✔")
            except Exception as e:
                log(f"   ⚠ 창 위치 동기화 실패: {e}")
            # F11 경고 확인의 '기준 그림'(check_ref.png)도 메인 것을 받는다
            # (영역 위치는 coords.json 의 check_area_rel 로 함께 옴)
            try:
                src_c = os.path.join(REPO, "check_ref.png")
                if os.path.exists(src_c) and not is_main:
                    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
                    os.makedirs(ldir, exist_ok=True)
                    dst_c = os.path.join(ldir, "check_ref.png")
                    same_c = False
                    try:
                        with open(src_c, "rb") as fa, open(dst_c, "rb") as fb:
                            same_c = fa.read() == fb.read()
                    except Exception:
                        pass
                    if not same_c:
                        shutil.copy2(src_c, dst_c); n += 1
                        log("   ⚠ 경고 확인 기준 그림 동기화: check_ref.png ✔")
            except Exception as e:
                log(f"   ⚠ 경고 기준 그림 동기화 실패: {e}")
            # 다야 OCR 캡처영역(daya_regions.json)도 메인과 동일하게 동기화
            # (측정값 daya_counts/history는 머신별 데이터라 절대 건드리지 않음)
            try:
                src_r = os.path.join(REPO, "daya_regions.json")
                if os.path.exists(src_r) and not is_main:
                    ldir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI")
                    os.makedirs(ldir, exist_ok=True)
                    dst_r = os.path.join(ldir, "daya_regions.json")
                    same_r = False
                    try:
                        with open(src_r, "rb") as fa, open(dst_r, "rb") as fb:
                            same_r = fa.read() == fb.read()
                    except Exception:
                        pass
                    if not same_r:
                        shutil.copy2(src_r, dst_r); n += 1
                        log("   다야 OCR 영역 동기화: daya_regions.json — 메인과 동일하게 반영 ✔")
            except Exception as e:
                log(f"   ⚠ 다야 영역 동기화 실패: {e}")
            # 📝 클라 위 메모 자리를 **마지막으로 옮겨둔 배치**로 되돌린다
            # (2026-09-07 사용자 지시: "업데이트 버튼 누르면 내가 마지막에
            #  움직였던 걸로 위치를 이동시켜달라").
            # 백업은 그 컴퓨터의 `%LOCALAPPDATA%\MoonAI\memo_positions_backup.json`
            # 이고 GitHub 와 무관하다 — 메인·로컬 각자 자기 배치로 돌아간다.
            try:
                _mb = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI",
                                   "memo_positions_backup.json")
                _cj = os.path.join(DESK, "coords.json")
                if os.path.exists(_mb) and os.path.exists(_cj):
                    with open(_mb, encoding="utf-8") as _f:
                        _bak = json.load(_f) or {}

                    def _ok(_p):
                        try:
                            if not _p:
                                return False
                            for _q in _p:
                                if not _q or len(_q) < 2:
                                    return False
                                if int(_q[0]) <= 1 and int(_q[1]) <= 1:
                                    return False    # (0,0)·(1,1) = 뭉개진 자리
                            return True
                        except Exception:
                            return False

                    _cand = [_bak.get("float_memo_positions")] + \
                            [h.get("float_memo_positions")
                             for h in (_bak.get("history") or [])]
                    _use = next((p for p in _cand if _ok(p)), None)
                    if _use:
                        # 쓰기 직전에 다시 읽어 **메모 자리만** 고쳐 쓴다
                        # (다른 좌표를 통째로 덮으면 남의 수정이 사라진다)
                        with open(_cj, encoding="utf-8") as _f:
                            _cfg = json.load(_f)
                        if _cfg.get("float_memo_positions") != _use:
                            _cfg["float_memo_positions"] = _use
                            _atomic_json(_cj, _cfg)
                            log(f"   📝 메모 자리 복구: 마지막으로 옮겨둔 배치로 되돌림 "
                                f"({_bak.get('saved')}) ✔")
                        else:
                            log("   📝 메모 자리 — 이미 마지막 배치와 같음")
                    else:
                        log("   📝 메모 자리 — 되돌릴 백업이 없습니다 "
                            "(메모를 한 번 옮기면 그때 저장됩니다)")
            except Exception as e:
                log(f"   ⚠ 메모 자리 복구 실패: {e}")
            # 배포 제외 목록 — 여기 걸리는 파일은 로컬에 **복사하지 않는다.**
            # 로컬에서 이미 잘 돌고 있는 설정을 메인 것으로 덮어쓰지 않으려고 쓴다
            # (2026-08-29 사용자 지시: 용던고고는 로컬에서 잘 되니 배포에서 빼라).
            _skip = []
            try:
                _sp = os.path.join(REPO, "share_skip.json")
                if os.path.exists(_sp):
                    with open(_sp, encoding="utf-8") as _f:
                        _skip = [str(x).replace("\\", "/")
                                 for x in ((json.load(_f) or {}).get("files") or [])]
            except Exception as e:
                log(f"   ⚠ 배포 제외 목록 읽기 실패: {e}")
            # 🚫 별명을 `_fn` 으로 되돌리지 말 것 — 아래 키설정교체 배포의
            #    `for _fn in os.listdir(...)` 가 이 모듈을 **문자열로 덮어써서**,
            #    share_skip.json 에 한 줄만 들어가면 `_fn.fnmatch` 가
            #    'str' object has no attribute 'fnmatch' 로 터지고
            #    **파일복사가 통째로 멈춘다** (2026-11-08 — 같은 종류의 사고를
            #    restore_done.json 형식에서 이미 한 번 당했다).
            import fnmatch as _fnm
            # 십자가 기준 그림 — %LOCALAPPDATA%\MoonAI\check_ref.png 로 받는다
            # (경고영역 check_area_rel 은 share_coords 로 함께 온다, 2026-08-29)
            try:
                _cs = os.path.join(REPO, "check_ref.png")
                if os.path.exists(_cs):
                    _cd = os.path.join(os.environ.get("LOCALAPPDATA", DESK),
                                       "MoonAI", "check_ref.png")
                    os.makedirs(os.path.dirname(_cd), exist_ok=True)
                    _same = False
                    if os.path.exists(_cd):
                        with open(_cs, "rb") as fa, open(_cd, "rb") as fb:
                            _same = fa.read() == fb.read()
                    if not _same:
                        shutil.copy2(_cs, _cd); n += 1
                        log("   십자가 기준 그림 동기화: check_ref.png ✔")
                    # 런처 폴더에도 하나 둔다 — 런처가 스스로 회수할 수 있게
                    try:
                        shutil.copy2(_cs, os.path.join(DESK, "check_ref.png"))
                    except Exception:
                        pass
            except Exception as e:
                log(f"   ⚠ 십자가 기준 그림 동기화 실패: {e}")
            # 🎹 **마우스/키 녹화 + ⌨ 키보드 설정** — 하위 폴더째 배포
            #    (2026-11-04 사용자: *"내가 이걸 배포하면 저 파일까지
            #      전부 배포가 될 수 있도록 해줘"*)
            #    저장소 `키설정교체\{키보드,1..6}\` → 로컬 런처 폴더의 같은 자리.
            #    ⚠ `_` 로 시작하는 폴더(`_백업`)는 **머신별**이라 보내지 않는다
            #      (메인 백업만 23MB 다).
            #    ⚠ 한 칸에는 **파일 하나**다 → 메인에 없는 파일은 로컬에서도
            #      치운다(`_받기전` 으로 옮긴다. 지우지 않는다). 안 그러면
            #      옛 파일이 남아 어느 것이 쓰이는지 헷갈린다.
            try:
                _ks = os.path.join(REPO, "키설정교체")
                _kd = os.path.join(DESK, "키설정교체")
                if os.path.isdir(_ks):
                    _kn = _km = 0
                    for _sub in sorted(os.listdir(_ks)):
                        if _sub.startswith("_"):
                            continue
                        _ss = os.path.join(_ks, _sub)
                        if not os.path.isdir(_ss):
                            continue
                        _sd = os.path.join(_kd, _sub)
                        os.makedirs(_sd, exist_ok=True)
                        _want = set()
                        for _fn in os.listdir(_ss):
                            _sp = os.path.join(_ss, _fn)
                            if not os.path.isfile(_sp):
                                continue
                            _want.add(_fn)
                            _dp = os.path.join(_sd, _fn)
                            _nd = not os.path.exists(_dp)
                            if not _nd:
                                try:
                                    if os.path.getsize(_sp) != os.path.getsize(_dp):
                                        _nd = True
                                    else:
                                        with open(_sp, "rb") as _a, open(_dp, "rb") as _b:
                                            _nd = _a.read() != _b.read()
                                except Exception:
                                    _nd = True
                            if _nd:
                                shutil.copy2(_sp, _dp); _kn += 1
                        # 메인에 없는 것은 치운다 (지우지 않고 옮긴다)
                        for _fn in os.listdir(_sd):
                            if _fn in _want:
                                continue
                            _op = os.path.join(_sd, _fn)
                            if not os.path.isfile(_op):
                                continue
                            _bk = os.path.join(_kd, "_받기전")
                            os.makedirs(_bk, exist_ok=True)
                            try:
                                shutil.move(_op, os.path.join(_bk, _sub + "_" + _fn))
                                _km += 1
                            except Exception:
                                pass
                    # ⭐ 루트의 `즐겨찾기.json` 도 보낸다 (칸마다 켠 별표)
                    for _rf in ("즐겨찾기.json",):
                        _rs2 = os.path.join(_ks, _rf)
                        if not os.path.isfile(_rs2):
                            continue
                        _rd2 = os.path.join(_kd, _rf)
                        _nd = not os.path.exists(_rd2)
                        if not _nd:
                            try:
                                with open(_rs2, "rb") as _a, open(_rd2, "rb") as _b:
                                    _nd = _a.read() != _b.read()
                            except Exception:
                                _nd = True
                        if _nd:
                            os.makedirs(_kd, exist_ok=True)
                            shutil.copy2(_rs2, _rd2); _kn += 1
                    if _kn or _km:
                        log(f"   🎹 녹화/키보드 설정 {_kn}개 배포"
                            + (f" · 옛 파일 {_km}개는 _받기전 으로" if _km else "")
                            + " ✔")
            except Exception as e:
                log(f"   ⚠ 녹화/키보드 설정 배포 실패: {e}")
            for d in DATA_DIRS:
                sdir, ddir = os.path.join(REPO, d), os.path.join(DESK, d)
                if not os.path.isdir(sdir):
                    continue
                os.makedirs(ddir, exist_ok=True)
                _sk = 0
                for fn in os.listdir(sdir):
                    if any(_fnm.fnmatch(f"{d}/{fn}", pat) for pat in _skip):
                        _sk += 1
                        continue                      # 제외 목록 — 로컬 것 그대로
                    pass
                if _sk:
                    log(f"   배포 제외 — {d}: {_sk}개 (로컬 것 그대로 둠)")
                for fn in os.listdir(sdir):
                    if any(_fnm.fnmatch(f"{d}/{fn}", pat) for pat in _skip):
                        continue
                    sp_, dp_ = os.path.join(sdir, fn), os.path.join(ddir, fn)
                    # 크기만 비교하면 '내용은 바뀌었는데 크기가 같은' 파일을 놓친다 —
                    # 예: {"thr": 0.72} 와 {"thr": 0.55} 는 둘 다 13바이트라
                    # 로컬이 예전 인식 기준을 계속 쓰는 사고가 있었다 (2026-08-27).
                    # 그래서 크기가 같으면 **내용까지 비교**한다.
                    _need = not os.path.exists(dp_)
                    if not _need:
                        try:
                            if os.path.getsize(sp_) != os.path.getsize(dp_):
                                _need = True
                            else:
                                with open(sp_, "rb") as _fa, open(dp_, "rb") as _fb:
                                    _need = _fa.read() != _fb.read()
                        except Exception:
                            _need = True
                    if _need:
                        shutil.copy2(sp_, dp_); n += 1
                        log(f"   데이터 갱신: {d}/{fn}")
            # 저장소에서 지운 파일은 로컬에도 지워준다 — `share_delete.json` 에 적은 것만.
            # 업데이트가 '복사만' 하고 지우지 않아서, 메인에서 지운 잘못된 설정이
            # 로컬에 영원히 남는 사고가 있었다 (dragon_05_area.json, 2026-08-28).
            try:
                _dl = os.path.join(REPO, "share_delete.json")
                if os.path.exists(_dl):
                    with open(_dl, encoding="utf-8") as _f:
                        _items = (json.load(_f) or {}).get("files") or []
                    for _rel in _items:
                        _rel = str(_rel).replace("\\", "/").strip("/")
                        # 안전장치: click_templates / reroll_templates 아래만 지운다
                        if not _rel.startswith(("click_templates/", "reroll_templates/")):
                            log(f"   ⚠ 지우기 건너뜀(허용 폴더 밖): {_rel}")
                            continue
                        if ".." in _rel:
                            continue
                        _t = os.path.join(DESK, *_rel.split("/"))
                        if os.path.exists(_t):
                            os.remove(_t); n += 1
                            log(f"   지움: {_rel} (메인에서 없앤 설정)")
            except Exception as e:
                log(f"   ⚠ 지우기 목록 처리 실패: {e}")
            # 프리셋만 키 단위로 동기화 — coords.json 전체는 건드리지 않고
            # 프리셋 정의(_doll_presets 등)만 메인 것으로 맞춘다 (좌표는 로컬 유지)
            try:
                _src = os.path.join(REPO, "coords.json")
                _dst = os.path.join(DESK, "coords.json")
                if os.path.exists(_src) and os.path.exists(_dst):
                    with open(_src, encoding="utf-8") as _f:
                        _rem = json.load(_f)
                    with open(_dst, encoding="utf-8") as _f:
                        _loc = json.load(_f)
                    # 프리셋(_doll_presets 등)도 **허락 목록에 적힌 것만** 받는다.
                    # 프리셋 안에는 좌표가 들어 있어서, 무조건 받으면 로컬 좌표가 바뀐다
                    # (2026-09-09 에 확인된 누수 통로 — 2026-09-14 여기서 막는다).
                    try:
                        with open(os.path.join(REPO, "share_coords.json"),
                                  encoding="utf-8") as _mf:
                            _allow = set((json.load(_mf) or {}).get("keys") or [])
                    except Exception:
                        _allow = set()
                    _keys = [k for k in _rem if k.startswith("_") and k in _allow]
                    _ch = [k for k in _keys if _loc.get(k) != _rem[k]]
                    if _ch:
                        for k in _ch:
                            _loc[k] = _rem[k]
                        _atomic_json(_dst, _loc)
                        log(f"   프리셋 동기화: {', '.join(_ch)} — 메인 것으로 반영 ✔")
                    else:
                        log("   프리셋: 받을 것 없음 (허락 목록에 적힌 것만 받습니다)")
            except Exception as _e:
                log(f"   ⚠ 프리셋 동기화 실패: {_e}")

            # 🛟 좌표 파일이 없거나 비어 있으면 자동 복구
            #    1순위: 이 컴퓨터의 자동 백업  2순위: 저장소(메인) 좌표
            #    좌표가 멀쩡한 컴퓨터는 절대 건드리지 않는다 (머신별 원본 유지)
            try:
                bdir = os.path.join(os.environ.get("LOCALAPPDATA", DESK), "MoonAI", "backups")
                bfns = sorted(os.listdir(bdir), reverse=True) if os.path.isdir(bdir) else []
                for f in ("coords.json", "island_coords.json"):
                    dst = os.path.join(DESK, f)
                    # 🚨 2026-12-01: 키 123개 → 2개(15KB) 로 깨졌는데 2000바이트보다 커서
                    #    '정상' 으로 넘어갔다. 최근 이 컴퓨터 백업 중 키가 가장 많은 것의
                    #    절반도 안 되면 깨진 것으로 보고 **그 수준의 가장 최근 백업**으로 되살린다.
                    _shrunk = None
                    if os.path.exists(dst) and os.path.getsize(dst) > 2000:
                        try:
                            _nk = _top_keys(dst)
                            _cands = [os.path.join(bdir, fn) for fn in bfns
                                      if fn.endswith(f"_desk_{f}") or fn.endswith(f"_before_update_{f}")][:20]
                            _ks = [(_top_keys(c), c) for c in _cands]
                            _mx = max([k for k, _ in _ks] + [0])
                            if _mx >= 30 and 0 <= _nk < _mx * 0.5:
                                _shrunk = next((c for k, c in _ks if k >= _mx * 0.9), None)
                                if _shrunk:
                                    log(f"   🚨 {f}: 키가 {_nk}개뿐 — 최근 백업은 {_mx}개였다 → 깨진 것으로 본다")
                        except Exception as _e:
                            log(f"   ⚠ {f} 키 개수 비교 실패: {_e}")
                    if _shrunk:
                        try:
                            shutil.copy2(dst, os.path.join(bdir, time.strftime("%Y%m%d_%H%M%S")
                                                           + f"_shrunk_{f}"))
                        except Exception:
                            pass
                        shutil.copy2(_shrunk, dst); n += 1
                        if f == "coords.json":      # 잠금이 깨진 사진으로 도로 되돌리지 않게
                            with open(dst, encoding="utf-8") as _rf:
                                _coords_guard_resnap(json.load(_rf))
                        log(f"   🛟 {f} 깨짐 → 이 컴퓨터 백업에서 복구 ✔ ({os.path.basename(_shrunk)} · "
                            f"깨진 것은 backups 에 _shrunk_ 로 보관)")
                        continue
                    if os.path.exists(dst) and os.path.getsize(dst) > 2000:
                        log(f"   {f}: 로컬 좌표 정상 — 그대로 유지")
                        continue
                    picked = None
                    for tag in ("_desk_", "_repo_"):   # 이 컴퓨터(desk) 백업 우선
                        for fn in bfns:
                            if fn.endswith(f"{tag}{f}"):
                                p_ = os.path.join(bdir, fn)
                                if os.path.getsize(p_) > 2000:
                                    picked = p_; break
                        if picked: break
                    src_repo = os.path.join(REPO, f)
                    if picked:
                        shutil.copy2(picked, dst); n += 1
                        log(f"   🛟 {f} 유실 → 이 컴퓨터 백업에서 복구 ✔ ({os.path.basename(picked)})")
                    elif os.path.exists(src_repo) and os.path.getsize(src_repo) > 2000:
                        shutil.copy2(src_repo, dst); n += 1
                        log(f"   🛟 {f} 유실 → 메인 좌표로 복구 ✔ (좌표 {_count_coords(dst)}개)")
                    else:
                        log(f"   ⚠ {f} 유실 — 복구본을 못 찾음, 클로드에게 '좌표 복구해줘'라고 요청하세요")
            except Exception as e:
                log(f"   ⚠ 좌표 자동복구 확인 실패: {e}")
            log(f"   복사 {n}개 완료")
            # 업데이트 횟수 누적 (머신별 — local_config.json)
            try:
                _lp = os.path.join(DESK, "local_config.json")
                try:
                    with open(_lp, encoding="utf-8") as _f:
                        _lc = json.load(_f)
                except Exception:
                    _lc = {}
                _lc["update_count"] = int(_lc.get("update_count", 0)) + 1
                import datetime as _dt2
                _lc["update_last"] = _dt2.datetime.now().strftime("%m-%d %H:%M")
                with open(_lp, "w", encoding="utf-8") as _f:
                    json.dump(_lc, _f, ensure_ascii=False, indent=2)
                log(f"   업데이트 누적 {_lc['update_count']}회")
            except Exception as _e:
                log(f"   ⚠ 업데이트 횟수 기록 실패: {_e}")
            copy_err = None
            break
          except Exception as e:
            copy_err = e
            log(f"⚠ 파일 복사 중 오류: {e}")
            if _copy_try == 1:
                # 자동복구: 파일 점유가 흔한 원인 — 런처를 다시 종료하고 한 번 더
                log("   → 런처를 다시 종료하고 복사를 재시도합니다...")
                sh(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe' OR Name='MoonAI.exe'\" | "
                    "Where-Object { $_.CommandLine -match 'lineagem_launcher|lineagem_island|lineagem_ocr|lineagem_dungeon' -or ($_.Name -eq 'MoonAI.exe' -and $_.CommandLine -notmatch '[.]py') } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"])
                time.sleep(2)
            else:
                log("   → 메인런처부터 다시 띄운 뒤 보고합니다")

        # 🔁 **옛 런처를 반드시 죽이고 새로 띄운다** (2026-10-14 사용자 지시:
        #    "업데이트를 하면 한 번 더 재시작을 해주든지 아니면 고쳐주든지").
        #    예전엔 '떠 있으면 그대로' 라 새 코드가 안 올라가고, 낡은 프로세스가
        #    옛 좌표를 저장해 **좌표가 돌아갔다.**
        if not UPDATE_RESTART:
            # 🚫 끄지도 띄우지도 않는다 — 꺼져 있을 때만 살려둔다 (즉시 끝난다)
            if _launcher_running():
                log("5) 런처는 그대로 둡니다 (재시작 안 함)")
                log("   ⚠ **새 코드는 런처를 다시 켜야 적용됩니다** — "
                    "메인런처의 [🔄 런처 재시작] 을 눌러주세요")
                ok = True
            else:
                log("5) 런처가 꺼져 있어 띄웁니다")
                ok = ensure_launcher()
        else:
            log("5) 런처 재시작...")
            ok = force_restart_launcher(log)
        # UPDATE_RESTART 가 꺼져 있을 때만 '직접 재시작하세요' 안내를 붙인다
        _tail = "" if UPDATE_RESTART else " — [🔄 런처 재시작] 을 눌러야 적용됩니다"
        if ok and copy_err is None and git_ok:
            finish("✔ 업데이트 완료!" + _tail)
        elif ok and copy_err is None:
            finish("✔ 배포·재시작 완료 (저장소만 못 맞춤 — 다시 눌러보세요)")
        elif ok:
            log_trouble(f"파일 복사 실패: {copy_err}")
            log("⚠ 일부 파일을 복사하지 못했습니다 — 🔄 를 한 번 더 눌러주세요")
            finish("⚠ 일부 파일 복사 실패 (런처는 정상 — 🔄 한 번 더)")
        else:
            log_trouble("메인런처가 재시작되지 않음")
            finish("⚠ 런처 재시작 실패 — 워치독을 다시 실행해주세요")
    except Exception as e:
        log(f"오류: {e}")
        try:
            ensure_launcher()
        except Exception:
            pass
        finish("⚠ 오류가 있었지만 메인런처는 다시 띄웁니다")


root.after(200, main)
root.mainloop()
