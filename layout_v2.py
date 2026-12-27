# -*- coding: utf-8 -*-
r"""📐 **퍼플 창 모양이 바뀐 것에 맞춰 좌표를 한 번 옮긴다** (2026-12-22).

사용자: *"리니지m 클라창 크기가 변경되었고 그에따라 그 옆에 바가 나오는게 변경되었어
        이 크게에 맞춰 모든 런처의 좌표의 위치를 역산해줘 모든 좌표라고햇어
        그리고 그 좌표의 바뀐 위치만 배포해줘"*

### 무엇이 바뀌었나 (메인 실측 2026-12-22)
```
                 옛 (11-03 ~ 12-21)            새 (퍼플 업데이트 뒤)
게임창           546x307                         546x307 (그대로)
상단바(ngptop)   높이 40                         높이 44
옆 바(CEF)       폭 56 · 높이 347                폭 52 · 높이 351
1줄 게임창       y 40                            y 44  (상단바가 화면 위로 못 나가 4 내려옴)
2~4줄 게임창     y 387 · 734 · 1081              그대로 (상단바·옆 바 위끝만 4 올라감)
옆 바 ▶          칸 위끝 + (28,165)              바 위끝 + (25,164)  — 16개 그림으로 잼
```
### 어떻게 옮기나 — 슬롯마다 **그 컴퓨터에서 지금 잰 창** 기준
```
게임 화면 안   → 게임창이 움직인 만큼 (1줄 +4 · 나머지 0)
상단바 안      → 상단바 위끝 기준 · 높이 40→44 비율
옆 바 안       → 바 왼쪽 기준 가로 56→52 비율 · 세로는 바 위끝에서 같은 거리 (아이콘 크기는 그대로)
옆 바 목록     → 바로 앞 칸이 옆 바(마우스 올리기)이면 그 다음 칸은 녹화 목록 줄 —
                 목록은 바에 붙어 뜨므로 바 끝·위끝이 움직인 만큼
그 밖          → 그대로 (퍼플 런처 창·메인런처·창 기준 상대좌표 rel 등)
```
🚫 **한 번만** — 끝나면 `LOCAL_DATA/layout_v2.json` 에 적고, 옛 파일은 `backups/…_before_layout_v2_*` 로 남긴다.
🚫 16클라가 다 있고 **옆 바·상단바가 전부 새 모양**일 때만 한다 (옛 퍼플인 컴퓨터는 건드리지 않는다).
"""
import os, io, json, time, shutil

OLD = {"x0": 0, "y0": 40, "gx": 602, "gy": 347, "w": 546, "h": 307, "top": 40, "pw": 56}
NAME = "layout_v2"


def _local_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.dirname(os.path.abspath(__file__))), "MoonAI")


def mark_path():
    return os.path.join(_local_dir(), NAME + ".json")


def load_mark():
    try:
        with io.open(mark_path(), encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def save_mark(d):
    try:
        os.makedirs(_local_dir(), exist_ok=True)
        with io.open(mark_path(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


# ── 지금 창 재기 ─────────────────────────────────────────────────────────────
def measure():
    """슬롯 16개(열 우선)의 지금 자리. 못 재면 None.

    돌려주는 것: [{"g": (L,T), "top": (L,T,H), "bar": (L,T,W,H)}, …16]"""
    try:
        import win32gui
    except Exception:
        return None
    games, tops, bars = [], [], []

    def cb(h, _):
        try:
            if not win32gui.IsWindowVisible(h) or win32gui.IsIconic(h):
                return True
            t = win32gui.GetWindowText(h) or ""
            c = win32gui.GetClassName(h) or ""
            l, tp, r, b = win32gui.GetWindowRect(h)
            if t.startswith("리니지M") and not t.startswith("리니지M 자동 실행"):
                if (r - l, b - tp) == (OLD["w"], OLD["h"]):
                    games.append((l, tp, r, b))
            elif t == "ngptop":
                tops.append((l, tp, r, b))
            elif c == "CEFCLIENT" and "index.html" in t:
                bars.append((l, tp, r, b))
        except Exception:
            pass
        return True
    win32gui.EnumWindows(cb, None)
    if len(games) != 16:
        return None
    games.sort(key=lambda g: (round(g[0] / 100.0), g[1]))
    out = []
    for (l, tp, r, b) in games:
        tb = [x for x in tops if abs(x[0] - l) <= 2 and abs(x[3] - tp) <= 2]
        bb = [x for x in bars if abs(x[0] - r) <= 2 and abs(x[3] - b) <= 2]
        if len(tb) != 1 or len(bb) != 1:
            return None
        t0, b0 = tb[0], bb[0]
        out.append({"g": (l, tp), "top": (t0[0], t0[1], t0[3] - t0[1]),
                    "bar": (b0[0], b0[1], b0[2] - b0[0], b0[3] - b0[1])})
    # 격자 모양 확인 — 열마다 x 가 같고 4줄
    for c in range(4):
        xs = set(out[c * 4 + r]["g"][0] for r in range(4))
        if len(xs) != 1:
            return None
    return out


def is_new(geo):
    """옆 바·상단바가 **전부** 새 모양(옛 56·40 이 아님)인가."""
    if not geo:
        return False
    return all(s["bar"][2] != OLD["pw"] and s["top"][2] != OLD["top"] for s in geo) \
        and len(set(s["bar"][2] for s in geo)) == 1 and len(set(s["top"][2] for s in geo)) == 1


# ── 옛 자리 (11-03 격자 그대로) ──────────────────────────────────────────────
def old_slot(i):
    c, r = i // 4, i % 4
    gl = OLD["x0"] + OLD["gx"] * c
    gt = OLD["y0"] + OLD["gy"] * r
    return {"g": (gl, gt), "top": (gl, gt - OLD["top"], OLD["top"]),
            "bar": (gl + OLD["w"], gt - OLD["top"], OLD["pw"], OLD["top"] + OLD["h"])}


def region(i, x, y):
    """옛 자리 기준으로 (x,y) 가 슬롯 i 의 어디인가 — 'game'·'top'·'bar'·None."""
    o = old_slot(i)
    gl, gt = o["g"]
    if gl <= x < gl + OLD["w"] and gt <= y < gt + OLD["h"]:
        return "game"
    tl, tt, th = o["top"]
    if tl <= x < tl + OLD["w"] and tt <= y < tt + th:
        return "top"
    bl, bt, bw, bh = o["bar"]
    if bl <= x < bl + bw and bt <= y < bt + bh:
        return "bar"
    return None


def owner(x, y):
    """그 점이 들어 있는 슬롯 (옛 격자) — 없으면 None."""
    for i in range(16):
        if region(i, x, y):
            return i
    return None


def move(i, x, y, geo, after_bar=False):
    """슬롯 i 의 점 하나를 새 자리로. (새x, 새y, 종류) — 안 옮기면 종류 None."""
    o, n = old_slot(i), geo[i]
    rg = region(i, x, y)
    if after_bar and rg not in ("bar", "top"):
        rg = None          # 마우스를 옆 바에 올린 바로 다음 칸 = 녹화 목록 줄 (4열은 목록이 게임 화면 위로 뜬다)
    if rg == "game":
        return (x + n["g"][0] - o["g"][0], y + n["g"][1] - o["g"][1], "game")
    if rg == "top":
        th_o, th_n = o["top"][2], n["top"][2]
        return (x + n["top"][0] - o["top"][0],
                n["top"][1] + int(round((y - o["top"][1]) * th_n / float(th_o))), "top")
    if rg == "bar":
        bw_o, bw_n = o["bar"][2], n["bar"][2]
        return (n["bar"][0] + int(round((x - o["bar"][0]) * bw_n / float(bw_o))),
                y + n["bar"][1] - o["bar"][1], "bar")
    if after_bar:
        # 녹화 목록 — 바 오른쪽에 뜨면 바 오른끝, 왼쪽(4열)에 뜨면 바 왼끝을 따라간다
        ob, nb = o["bar"], n["bar"]
        if x >= ob[0] + ob[2]:
            dx = (nb[0] + nb[2]) - (ob[0] + ob[2])
        else:
            dx = nb[0] - ob[0]
        return (x + dx, y + nb[1] - ob[1], "list")
    return (x, y, None)


def _isxy(v):
    return (isinstance(v, (list, tuple)) and len(v) >= 2
            and all(isinstance(a, (int, float)) and not isinstance(a, bool) for a in v[:2]))


def _move_list(i, pts, geo, stat, tag):
    """좌표 목록 (None 섞임) — 앞 칸이 옆 바이면 다음 칸은 목록 줄."""
    prev_bar = False
    for j, p in enumerate(pts):
        if not _isxy(p):
            prev_bar = False
            continue
        x, y = p[0], p[1]
        ii = i
        if not region(i, x, y) and not prev_bar:
            k = owner(x, y)            # 슬롯 순서가 격자와 다른 목록(dc_slots 등) — 점이 있는 칸을 따른다
            if k is not None:
                ii = k
        nx, ny, kind = move(ii, x, y, geo, after_bar=prev_bar)
        prev_bar = (kind == "bar")
        if kind and (nx, ny) != (x, y):
            if isinstance(x, int):
                nx, ny = int(nx), int(ny)
            p[0], p[1] = nx, ny
            stat["moved"] += 1
            stat["kinds"][kind] = stat["kinds"].get(kind, 0) + 1
            stat["log"].append("%s #%02d 칸%d %s%s (%s,%s)→(%s,%s)" % (tag, i + 1, j + 1, kind,
                               "" if ii == i else "(#%02d 칸)" % (ii + 1), x, y, nx, ny))
        elif kind is None:
            stat["kept"] += 1
            stat.setdefault("keptlog", []).append("%s #%02d 칸%d (%s,%s)" % (tag, i + 1, j + 1, x, y))


def _move_recs(i, recs, geo, stat, tag):
    """녹화(마우스 mm·md·mu) — 절대 좌표다."""
    for jk, evs in (recs or {}).items():
        for ev in (evs or []):
            if isinstance(ev, list) and len(ev) >= 4 and ev[1] in ("mm", "md", "mu"):
                x, y = ev[2], ev[3]
                nx, ny, kind = move(i, x, y, geo)
                if kind and (nx, ny) != (x, y):
                    ev[2], ev[3] = int(nx), int(ny)
                    stat["rec"] += 1


# 퍼플 런처 창·메인런처·바탕화면 쪽 — 클라 칸이 아니라 옮기지 않는다
GLOBAL_KEEP = {"lineagem", "game_start", "multiplay", "profile_btn", "google_acc", "confirm_btn",
               "confirm_hover", "purple_popup_checkbox", "purple_popup_close", "purple_popup_detect",
               "purple_popup_color", "claude_win_pos", "main_win_fixed", "main_win_pos",
               "float_memo_positions", "char_btns", "char_enter", "window_positions",
               "profile_id_area", "profile_id_area_win", "name_ocr_area", "reroll_refresh_btn",
               "reroll_confirm_btn", "reroll_item_area"}


def migrate_coords(d, geo):
    """coords.json — `*_slots` 의 슬롯별 좌표만 (전역 좌표·상대좌표 rel 은 그대로)."""
    stat = {"moved": 0, "kept": 0, "rec": 0, "kinds": {}, "log": [], "skip": []}
    for k, v in list(d.items()):
        if k in GLOBAL_KEEP or not isinstance(v, list):
            continue
        if not (k.endswith("_slots") or k == "click_slots_old"):
            continue
        for i, s in enumerate(v[:16]):
            if isinstance(s, dict):
                pts = s.get("coords")
                if isinstance(pts, list):
                    _move_list(i, pts, geo, stat, k)
                if isinstance(s.get("recs"), dict):
                    _move_recs(i, s["recs"], geo, stat, k)
                if isinstance(s.get("recs_off"), dict):
                    _move_recs(i, s["recs_off"], geo, stat, k)
            elif isinstance(s, list):
                if _isxy(s):                         # seq_slots 처럼 슬롯마다 점 하나
                    if owner(s[0], s[1]) is not None:
                        _move_list(i, [s], geo, stat, k)
                    else:
                        stat["skip"].append("%s #%02d %s" % (k, i + 1, s))
                else:                                # click_slots_old 처럼 슬롯마다 목록
                    _move_list(i, s, geo, stat, k)
    return stat


# 🚫 숨긴 던전(HIDE_DUNGEONS) — 좌표가 지금 격자가 아닌 예전 배치라 옮기면 더 틀린다 (11-09 `fix_local_scale.SKIP` 과 같다)
ISLAND_SKIP = ("귀환주문서", "카매사오기")


def migrate_island(d, geo):
    """island_coords.json — 던전마다 슬롯 16개의 coords·녹화. 프리셋 rel(창 기준)은 게임 안이면 그대로."""
    stat = {"moved": 0, "kept": 0, "rec": 0, "kinds": {}, "log": [], "skip": []}
    for k, v in list(d.items()):
        if k.startswith("_") or not isinstance(v, list):
            continue
        if k in ISLAND_SKIP:
            stat["skip"].append("%s — 숨긴 던전 · 예전 배치 좌표라 그대로 (11-09 규칙)" % k)
            continue
        for i, s in enumerate(v[:16]):
            if not isinstance(s, dict):
                continue
            if isinstance(s.get("coords"), list):
                _move_list(i, s["coords"], geo, stat, k)
            for rk in ("recs", "recs_off"):
                if isinstance(s.get(rk), dict):
                    _move_recs(i, s[rk], geo, stat, k)
            sc = s.get("scroll_coord")
            if _isxy(sc):
                _move_list(i, [sc], geo, stat, k + "/scroll")
    # 프리셋 — 창(게임창) 기준 rel. 게임 화면 밖(옆 바·상단바)을 가리키는 것만 옮긴다.
    pr = d.get("_presets") or {}
    for k, lst in pr.items():
        for p in (lst or []):
            if not isinstance(p, dict):
                continue
            if p.get("abs"):
                stat["skip"].append("프리셋 abs %s/%s" % (k, p.get("name")))
                continue
            for jk, it in (p.get("items") or {}).items():
                rel = (it or {}).get("rel")
                if _isxy(rel) and not (0 <= rel[0] < OLD["w"] and 0 <= rel[1] < OLD["h"]):
                    stat["skip"].append("프리셋 rel 게임밖 %s/%s 칸%s %s" % (k, p.get("name"), jk, rel))
    return stat


def backup(path, tag):
    try:
        bk = os.path.join(_local_dir(), "backups")
        os.makedirs(bk, exist_ok=True)
        dst = os.path.join(bk, "%s_before_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), NAME, os.path.basename(path)))
        shutil.copy2(path, dst)
        return dst
    except Exception:
        return None


# ── 파일 안 표시 · 실제로 옮기기 ────────────────────────────────────────────
# 표시를 **좌표 파일 안**에 둔다 — 옛 좌표 사본을 되살리면 표시도 없어져 다시 한 번 옮겨진다.
MARK_KEY = "_layout_v"
MARK_VER = 2


def write_log(lines):
    try:
        os.makedirs(_local_dir(), exist_ok=True)
        with io.open(os.path.join(_local_dir(), NAME + "_log.txt"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%m-%d %H:%M:%S") + "\n")
            for ln in lines:
                f.write("  " + ln + "\n")
    except Exception:
        pass


def apply_cfg_inplace(cfg, geo=None):
    """런처 메모리의 cfg(coords.json) 를 그 자리에서 옮긴다. 옮겼으면 stat, 아니면 None."""
    if not isinstance(cfg, dict) or cfg.get(MARK_KEY) == MARK_VER:
        return None
    geo = geo or measure()
    if not is_new(geo):
        return None
    st = migrate_coords(cfg, geo)
    cfg[MARK_KEY] = MARK_VER
    write_log(["coords.json 옮김 %d · 그대로 %d · %s" % (st["moved"], st["kept"], st["kinds"]),
               "지금 창 #01 %s · #02 %s" % (geo[0], geo[1])]
              + st["log"] + ["그대로 " + x for x in st.get("keptlog", [])]
              + ["건너뜀 " + x for x in st["skip"]])
    return st


def run_island_file(path, wait=12.0):
    """섬 좌표 파일을 옮긴다 (섬 실행기가 켜질 때 — 읽기 **전**). 여러 창이 같이 떠도 한 번만.

    돌려줌: stat · 이미 됨/필요없음이면 None."""
    try:
        with io.open(path, encoding="utf-8") as f:
            d0 = json.load(f)
        if not isinstance(d0, dict) or d0.get(MARK_KEY) == MARK_VER:
            return None
    except Exception:
        return None
    geo = measure()
    if not is_new(geo):
        return None
    lock = os.path.join(_local_dir(), NAME + "_island.lock")
    fd, t0 = None, time.time()
    while fd is None:
        try:
            os.makedirs(_local_dir(), exist_ok=True)
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 60:      # 죽은 잠금
                    os.remove(lock)
                    continue
            except Exception:
                pass
            if time.time() - t0 > wait:
                return None
            time.sleep(0.2)
        except Exception:
            return None
    try:
        with io.open(path, encoding="utf-8") as f:            # 잠근 뒤 다시 읽는다
            d = json.load(f)
        if not isinstance(d, dict) or d.get(MARK_KEY) == MARK_VER:
            return None
        backup(path, "island")
        st = migrate_island(d, geo)
        d[MARK_KEY] = MARK_VER
        tmp = path + ".lv2tmp"
        with io.open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        write_log(["island_coords.json 옮김 %d · 녹화 %d · %s" % (st["moved"], st["rec"], st["kinds"])]
                  + st["log"] + ["건너뜀 " + x for x in st["skip"]])
        return st
    except Exception as e:
        write_log(["island_coords.json 옮기다 오류 %r — 파일은 그대로" % (e,)])
        return None
    finally:
        try:
            os.close(fd)
            os.remove(lock)
        except Exception:
            pass


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = os.path.dirname(os.path.abspath(__file__))
    geo = measure()
    print("지금 창:", "못 잼" if not geo else ("새 모양" if is_new(geo) else "옛 모양"))
    if geo:
        for i, s in enumerate(geo):
            print("  #%02d" % (i + 1), s, "옛", old_slot(i))
    if not geo or not is_new(geo):
        sys.exit(1)
    import copy
    for fn, fx in (("coords.json", migrate_coords), ("island_coords.json", migrate_island)):
        with io.open(os.path.join(base, fn), encoding="utf-8") as f:
            d = json.load(f)
        st = fx(copy.deepcopy(d), geo)
        print("=====", fn, "옮김", st["moved"], "그대로", st["kept"], "녹화", st["rec"], st["kinds"])
        for s in st.get("keptlog", [])[:int(os.environ.get("KEPT", "0"))]:
            print("   그대로", s)
        for s in st["skip"][:40]:
            print("   건너뜀", s)
        for s in st["log"][:int(os.environ.get("SHOW", "0"))]:
            print("   ", s)
