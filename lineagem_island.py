import ctypes
try: ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
except: pass

# 기존 인스턴스 종료 후 단일 실행
import subprocess, sys, os as _os
_my_pid = str(_os.getpid())

def _island_cmd_arg(cmdline):
    """명령줄에서 lineagem_island.py 바로 뒤 인자(컬럼 번호) 추출 — 없으면 None."""
    toks = cmdline.split()
    for i, t in enumerate(toks):
        if t.lower().rstrip('"').endswith("lineagem_island.py"):
            if i + 1 < len(toks) and not toks[i + 1].startswith("--"):
                return toks[i + 1].strip('"')
            return None
    return None

try:
    # 🖥 **창을 띄우지 않는다** (2026-11-08) — 섬 실행기는 `pythonw` 로 뜨므로
    #    `shell=True` 면 켤 때마다 **검은 cmd 창이 번쩍인다.**
    #    🚫 `creationflags` 를 빼지 말 것.
    out = subprocess.check_output(
        'wmic process where "name=\'pythonw.exe\'" get processid,commandline /format:csv',
        shell=True, stderr=subprocess.DEVNULL,
        creationflags=0x08000000).decode(errors="ignore")
    _my_arg = sys.argv[1] if len(sys.argv) > 1 else None
    for line in out.splitlines():
        if "lineagem_island" not in line.lower():
            continue
        parts = line.strip().split(",")
        pid = parts[-1].strip()
        if not pid or pid == _my_pid:
            continue
        if _my_arg is None:
            # 전체 실행기: 기존 전부 종료 (기존 동작)
            subprocess.call(f"taskkill /F /PID {pid}", shell=True,
                                stderr=subprocess.DEVNULL,
                                creationflags=0x08000000)   # 창 없이
        else:
            # 단독 컬럼 모드: '같은 컬럼'으로 떠 있는 창만 종료 → 중복 방지, 다른 컬럼은 공존
            cl = ",".join(parts[1:-1])
            if _island_cmd_arg(cl) == _my_arg:
                subprocess.call(f"taskkill /F /PID {pid}", shell=True,
                                stderr=subprocess.DEVNULL,
                                creationflags=0x08000000)   # 창 없이
except Exception:
    pass
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try: ctypes.windll.user32.SetProcessDPIAware()
    except Exception: pass

import tkinter as tk
import time, threading, json, os, random, math
import pyautogui

try:
    from precise_click import install as _install_precise_click
    _install_precise_click(pyautogui)   # 마우스가 움직여도 지정 좌표에 정확히 클릭
    _PRECISE_OK = True
except Exception:
    _PRECISE_OK = False


_EXT_SCANS = {0x48, 0x50, 0x4B, 0x4D}   # 방향키 스캔코드 (확장키 플래그 필요)

def _send_scan_key(scan_codes, down):
    """SendInput 스캔코드 방식 키 입력 — 게임(DirectInput)도 인식한다.
    WASD 등 일반키는 확장 플래그 없이, 방향키는 확장 플래그로 보낸다."""
    import ctypes
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP       = 0x0002
    KEYEVENTF_SCANCODE    = 0x0008
    ULONG_PTR = ctypes.POINTER(ctypes.c_ulong)

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                    ("dwExtraInfo", ULONG_PTR)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong), ("dwExtraInfo", ULONG_PTR)]

    class _IU(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", ctypes.c_ulong), ("u", _IU)]

    arr = (INPUT * len(scan_codes))()
    for i, sc in enumerate(scan_codes):
        flags = KEYEVENTF_SCANCODE
        if sc in _EXT_SCANS:
            flags |= KEYEVENTF_EXTENDEDKEY
        if not down:
            flags |= KEYEVENTF_KEYUP
        arr[i].type = 1  # INPUT_KEYBOARD
        arr[i].ki = KEYBDINPUT(0, sc, flags, 0, None)
    ctypes.windll.user32.SendInput(len(arr), arr, ctypes.sizeof(INPUT))

MOUSE_IDLE_SEC = 5.0  # 마우스 정지 후 재개까지 대기 시간

MOUSE_WAIT_MAX = 25.0      # 사람이 계속 마우스를 써도 이만큼 지나면 그냥 진행한다


def wait_mouse_idle(stop_fn, status_fn, idle_sec=MOUSE_IDLE_SEC):
    """마우스가 움직이는 중일 때만 대기. 안 움직이면 즉시 True 반환.
    (2026-08-22) 계속 마우스를 쓰면 예전엔 '무한정' 기다려서 반복 실행이
    통째로 멈췄다 — 이제 최대 MOUSE_WAIT_MAX 초까지만 기다리고 진행한다."""
    prev = pyautogui.position()
    time.sleep(0.1)
    cur = pyautogui.position()
    if cur == prev:
        return not stop_fn()
    status_fn(f"⏸ 마우스 움직임 감지 — 멈추면 재개 (최대 {int(MOUSE_WAIT_MAX)}초)")
    t0 = time.time()
    last_move = time.time()
    prev = cur
    while True:
        if stop_fn(): return False
        time.sleep(0.1)
        cur = pyautogui.position()
        if cur != prev:
            last_move = time.time()
            prev = cur
        elif time.time() - last_move >= idle_sec:
            return True
        if time.time() - t0 >= MOUSE_WAIT_MAX:      # 너무 오래 붙잡지 않는다
            status_fn("▶ 마우스 사용 중이지만 예정된 클릭을 진행합니다")
            return True

import datetime
BASE        = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE, "island_coords.json")
# 🖼 그림은 메인런처와 **같은 폴더**를 쓴다 — 업데이트가 함께 배포하고,
#    메인런처의 그림 도구(🖼·🔍·🎯)와 파일 이름 규칙이 같아 서로 통한다.
IMG_DIR     = os.path.join(BASE, "click_templates")
COUNT_FILE  = os.path.join(BASE, "island_counts.json")
pyautogui.FAILSAFE = True
pyautogui.PAUSE    = 0.05

SLOTS        = 16
CLICKS       = 6
HOVER_WAIT   = 2.0
CLICK_INTERVAL = 2.0  # 클릭 간격(초) — 현재 2초

# ── 클라가 못 버티고 팅기는 문제 (2026-09-19 사용자 지시) ─────────────────────
# "너무 빠르게 클릭들을 하니까 웨이브로 이게 못버티고 팅긴다.
#  각 슬롯별로 완벽하게 끝나면 1분 주고, 웨이브는 2개씩만."
# 클릭 '간격' 자체는 원래 등록한 값 그대로다(_calc_pace 의 최소 배속이 1.0 이라
# 빠르게는 절대 안 된다). 부하를 만드는 건 **동시에 도는 슬롯 수**와
# **한 슬롯이 끝나자마자 다음이 바로 들어오는 것** 두 가지다.
WAVE_LANES     = 2            # 동시에 돌릴 슬롯 수 (전 3개) ← 부하의 주원인
# 슬롯 하나가 끝난 뒤 다음 슬롯을 넣기까지(초) — 2026-09-19 사용자 지시로 14초.
# 팅기는 진짜 이유가 **절전이 풀리는 순간의 부하**라서, 다음 클라를 깨우기 전에
# 앞 클라가 가라앉을 시간을 준다. 값 하나로 굳히지 않고 범위 랜덤(사람처럼 규칙).
# 슬롯 사이 쉼(초). **2026-10-17 사용자 지시로 12.5~15.5 → 22~30 으로 늘렸다**:
#   "전체적으로 슬롯간 간격을 주고 웨이브를 조금 여유있게 해주라. 이게 계속
#    웨이브로 넣어버리니까 계속 다른 게 팅기고 그런다. 순간적인 부하가 컴퓨터에
#    걸리니까 팅겨버린다."
# ⚠ 줄이지 말 것 — 팅김의 직접 원인이다. 오만의탑·잊혀진섬에도 그대로 적용된다.
SLOT_GAP_AFTER = (22.0, 30.0)
# 클릭 간격을 전체적으로 이만큼 늘린다 (2026-09-19 사용자 지시: 클릭 간격 +20%).
# 칸마다 적어둔 gap_list 값과 기본값(CLICK_INTERVAL) 둘 다에 곱해지고,
# 예상시간 계산(_sim_total)도 같은 값을 쓰므로 목표 시간이 어긋나지 않는다.
CLICK_SLOW     = 1.20
# 한 슬롯씩 도는 ⏰ 반복에서는 쉼을 길게 준다 (2026-09-19 사용자 설명):
#   팅기는 진짜 이유는 클릭이 빨라서가 아니라 **절전이 풀리는 순간의 부하**다.
#   여러 클라가 동시에 깨어 있으면 컴퓨터가 못 버틴다.
#   그래서 다음 클라를 깨우기 전에 **앞 클라가 다시 가라앉을 시간**을 준다.
# 동시 1슬롯일 때의 슬롯 쉼(초). 악몽의섬 ⏰ 재진입이 이 길로 돈다
# (2026-10-17 — 하나씩 돌리므로 앞 클라가 완전히 가라앉을 시간을 넉넉히 준다).
SLOT_GAP_SOLO  = (30.0, 45.0)
# 시간 계산 (16슬롯 × 좌표 22개 = 클릭 작업 합계 1312초, 2026-09-19 실측):
#   2슬롯이면 클릭 작업만 1312÷2 = 656초(10.9분) — **이게 하한이다.**
#   여기에 (16-2)÷2 = 7번의 슬롯 쉼이 더해진다.
#     쉼  6초 → 11.6분   쉼 10초 → 12.1분   쉼 60초 → 18.2분
#   사용자가 "약 11분에 맞추자" 고 해서 6초로 잡았다. 팅김이 남으면 이 값을 올린다
#   (쉼을 늘리는 것보다 WAVE_LANES 를 줄이는 쪽이 부하에 더 효과가 크다).
# 🚫 웨이브는 **등록한 간격보다 빠르게 누르지 않는다** (2026-10-10 실측).
#    예전 값은 (0.55, 1.5) 였다 → 최소 0.73배로, 등록한 간격보다 **빨랐다.**
#    그래서 화면이 뜨기 전에 다음 칸이 눌리고 빡빡한 칸에서 그 슬롯이 멈췄다
#    ("개별은 되는데 전체실행은 한 군데서 멈춘다" 의 원인).
#    개별(_run)은 최소 1.29배라 늘 느렸다 — 이제 웨이브도 1.0배 밑으로 안 간다.
#    ⚠ 하한을 1.0 밑으로 내리지 말 것. 랜덤 폭은 없애지 말고 범위만 좁힌다.
#    2026-10-17 사용자: "시간이 좀 단축했으면 좋겠지만… 너가 확인해서 조정해주고"
#    → (1.0, 1.5) → (1.0, 1.25). **하한 1.0 은 그대로** 두고 위만 좁혔다.
#    실측: 전체 배수 1.32~2.16(평균 1.72) → 1.26~1.72(평균 1.49),
#          악몽의섬 16슬롯 전체실행 27.1분 → 23.7분.
WAVE_GAP_MULT  = (1.0, 1.25)
# 🧱 이 칸부터는 그 슬롯을 '쭉' 끝낸다 — 사이에 다른 슬롯이 끼지 못하게 한다.
#    런처의 WAVE_UNTIL/_wave_tail 과 같은 방식 (2026-08-27 에 용던고고에서 검증).
#    이유: 확인창·그림이 이어지는 구간에서 다른 클라를 클릭하면 포커스가 넘어가
#    확인창이 닫히거나 클릭이 씹힌다. 악몽의섬 19~ 는 창고·상인·라스타바드 구간이다.
#    사용자 지시(2026-10-10): "간격에 문제가 생길 것 같으면 그쪽은 쭉 클릭을 해버리고
#    다시 문제가 안 될 것 같으면 다음 걸 클릭하면 되지 않냐"
WAVE_TAIL_FROM = {"토요일_악몽의섬": 19}

# ── 🧘 차분한 웨이브 — **무거운 칸이 겹치지 않게** (2026-11-11 사용자 지시) ──────
# 사용자: "오만의탑 순간 부하가 많이 걸리나봐 좀 팅긴다. 2클라씩으로 줄여주고 시간을
#          좀 여유롭게 줘도 된다. **동시에 눌리는 속도가 많으면 팅기더라**"
# 📏 실측 11-11 10:41 (16슬롯 · 33분) — **이미 2클라씩**이었다. 문제는 두 클라가
#    4~17초 차이로 **나란히** 움직인 것이다:
#        #07 시작 0초  · #08 시작 10초   → 91% 의 시간 동안 둘이 같이 돌았다
#        귀환(칸2) · 입장(칸7) · 마지막 순간이동이 **10~20초 안에 두 클라에서 연달아**
#    맵을 불러오는 순간이 겹치는 것이 순간 부하다 (절전이 풀리는 순간도 같다).
# 고친 것 셋 — 🚫 셋 다 **기다림만 늘린다. 클릭이 빨라지는 일은 없다.**
#   ① 출발을 엇갈린다 — 둘째 클라는 첫째보다 **30~45초 늦게** 출발한다
#   ② 무거운 칸(슬롯 첫 클릭 · 등록 간격 하한이 `WAVE_HEAVY_GAP` 이상인 칸 · 슬롯 마지막 좌표)을
#      한 클라가 누르면, **다른 클라의 무거운 칸은 `WAVE_HEAVY_HOLD` 동안**,
#      **다른 클라의 어떤 클릭도 `WAVE_HEAVY_QUIET` 동안** 미룬다
#   ③ 클릭 사이 텀을 늘린다 (서로 다른 클라 클릭 사이 최소 약 2초 → 약 3초)
# 대상은 흐름이 같은 세 던전이다 (칸2 귀환 10~17초 · 칸7 입장 12~20초).
# 🚫 악몽의섬은 넣지 않았다 — 칸19 부터 '쭉' 끝내는 길(`_wave_tail`)이 따로 있고
#    ⏰ 재진입은 원래 하나씩 돈다. 넣으려면 그 길까지 같이 봐야 한다.
# 끄려면 `WAVE_CALM_KEYS = ()`.
WAVE_CALM_KEYS   = ("수금_오만의탑", "월요일_잊혀진섬", "화요일_에카", "토요일_악몽의섬")
# 🧘 악몽의섬(해적섬 포함)도 (2026-11-17 사용자: "2개 웨이브가 너무 부하가 많이 걸리는 건가 팅기는데").
#    📏 11-17 07:32 해적섬 15슬롯 — 맵을 불러오는 칸이 다른 클라와 12초 안에 **16번** 겹쳤다
#       (#08 칸2·#05 칸2 4초 · #08 칸7·#05 칸7 3초 — 둘이 같이 귀환·같이 입장).
#    악몽의섬은 귀환(칸2 6~9초)·입장(칸7 7~10초)의 간격 하한이 8초보다 짧아 따로 정한다.
WAVE_HEAVY_GAP_BY = {"토요일_악몽의섬": 6.0}
WAVE_HEAVY_GAP   = 8.0            # 등록 간격 **하한**이 이 이상이면 '맵을 불러오는 칸'
WAVE_HEAVY_HOLD  = (16.0, 22.0)   # 그 뒤 다른 클라의 **무거운 칸**을 미루는 시간(초)
WAVE_HEAVY_QUIET = (5.0, 8.0)     # 그 뒤 다른 클라의 **모든 클릭**을 미루는 시간(초)
WAVE_CALM_TERM   = (0.9, 1.7)     # 클릭 사이 텀 (평소 0.35~0.7)
WAVE_STAGGER     = (0.15, 0.22)   # 둘째 클라 출발 = 한 슬롯 예상시간 × 이 비율 (약 30~45초)
# 🧘 **부하가 걸리는 자리는 5~15% 더** (2026-11-21 사용자: *"부하가 걸리는 부분이 있으면 충분히 시간을
#    5~15프로까지 줘 팅기지 않는 게 정말 중요하다"* · *"동시에 클릭했을 때 특히 조심해"*)
#    맵을 불러오는 칸 · 슬롯 첫 클릭 · 다른 클라로 넘어가는 클릭 · 슬롯 사이 — 매번 새로 뽑는다.
LOAD_EXTRA       = (1.05, 1.15)
WAVE_SWITCH_GAP  = (2.2, 3.0)     # 다른 클라로 넘어갈 때 **앞 클릭과** 최소 이만큼 띄운다 (× LOAD_EXTRA)


def load_x():
    """부하 자리 여유 배수 — 1.05~1.15 (매번 다르다 · 사람처럼)."""
    return random.uniform(*LOAD_EXTRA)
#   📏 흉내(가짜 시계 · 실제 등록 간격 · 16슬롯 8판) — 옛 코드 32.2분이 실측 33.3분과 맞는다:
#        무거운 칸이 12초 안에 겹친 횟수   옛 21.8회(최대 34) → 새 **0회**
#        무거운 칸 사이 최소 간격          옛 1.7초          → 새 **16.4초**
#        서로 다른 클라 클릭 최소 간격      옛 1.6초          → 새 2.1초
#        전체 시간  오만 32.2 → 37.4분 · 잊섬 27.0 → 31.9분 · 에카 25.0 → 29.9분
#   ⚠ 겹침을 없애는 것은 ②(잠금)다. ①(엇갈림)은 처음부터 줄줄이 미뤄지는 것을
#     줄일 뿐이라 **크게 잡을 이유가 없다** — 절반(0.42~0.58)으로 두면 16슬롯은
#     같은데 2슬롯짜리 실행이 6.8분 → 8.8분으로 늘어난다 (0.15~0.22 면 7.2분).


def gap_low(g):
    """gap_list 값의 **하한**(초) — '10.8~17.2' → 10.8 · 숫자면 그 값 · 비면 0."""
    try:
        if g is None or g == "":
            return 0.0
        if isinstance(g, (int, float)):
            return float(g)
        t = str(g).strip()
        return float(t.split("~")[0]) if "~" in t else float(t)
    except Exception:
        return 0.0


def gap_mid(g):
    """gap_list 값의 가운데(초) — 예상시간 계산용."""
    try:
        if g is None or g == "":
            return CLICK_INTERVAL
        if isinstance(g, (int, float)):
            return float(g)
        t = str(g).strip()
        if "~" in t:
            a, b = t.split("~")
            return (float(a) + float(b)) / 2.0
        return float(t)
    except Exception:
        return CLICK_INTERVAL


# ── 📅 던전 완료 기록 · '지금 보여줄 던전' (2026-11-11 사용자 지시) ──────────────
# 사용자: "오만의탑을 돌려서 완료가 됐으면 미니는 당연히 **다음 잊혀진섬**으로 바꿔줘야 해.
#          내가 실행이 되면 **그 던전은 더 이상 돌리질 않거든.** 수~금이 오만의탑인데
#          수요일에 들어가서 완료시켰으면 다음이 잊섬이면 잊섬으로"
# 📏 실행 기록(repeat_log) 9주치로 확인한 실제 흐름 — **수요일에 시작하는 한 주**에
#    오만의탑 · 잊혀진섬 · 에카를 **한 번씩** 돈다. 악몽의섬은 주말·남는 날에 여러 번.
#        10-15 목 오만 → 10-16 금 잊섬 → 10-17 토 악몽 → 10-19 월 에카 → 10-20 화 악몽
#        10-22 목 오만 → 10-23 금 잊섬 → 10-24 토 악몽 → 10-26 월 에카
#        10-29 목 오만 → 10-31 토 악몽 → 11-02 월 잊섬 → 11-03 화 에카
# 규칙 (`dun_today`):
#   ① 그 요일의 던전이 아직 안 끝났으면 → 그 던전 (예전 그대로)
#   ② 끝났으면 → `DUN_CYCLE` 순서로 **아직 안 끝난 첫 던전**
#   ③ 셋 다 끝났으면 → 악몽의섬
# 📅 **하루에 하나씩** (2026-11-11 사용자 정정) — "오만의탑을 **오늘 하면 내일부터**
#    다른 던전을 해달라고. 오늘 바로 말고. **하루에 하나씩만** 한다"
#    → 위 ①②③ 의 '끝났다' 는 **오늘이 시작되기 전에** 끝난 것만 센다.
#      오늘 끝낸 던전은 오늘 하루 그대로 보이고, 다음 날 `DUN_DAY_HOUR`(05시)에 넘어간다.
#    🚫 '끝나자마자 다음 던전' 으로 되돌리지 말 것.
#   악몽의섬 요일(토·일)은 늘 악몽의섬 (여러 번 도는 던전이라 '완료' 가 없다)
# '완료' = 그 던전의 **ON 이고 좌표가 있는 슬롯 전부**가 이번 주에 끝까지 돌았다.
#   🚫 중간에 멈춘 슬롯(카드·그림을 못 찾음, 클라 없음, 멈춤)은 세지 않는다 —
#      그 슬롯을 다시 돌릴 수 있게 탭이 그대로 남는다.
# 기록은 머신별 파일이다 (`%LOCALAPPDATA%\MoonAI\island_done.json`) — GitHub 와 무관.
# ⚠ 런처·요약런처는 **이 함수들을 부른다.** 판정을 베껴 두지 말 것.
DONE_FILE = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                         "island_done.json")
# 📅 **순서와 '완료' 를 다시 정했다** (2026-11-13 사용자 지시)
#    *"요일에 대한 배치는 **오만의탑, 잊섬, 에카, 해적섬 순**이고 **토요일은 악몽의섬**이야.
#      내가 그날에 돌린 던전이 있으면 그 다음 던전을 설정해주면 된다. **전체 실행**에
#      해당하는 거야 — 전체 실행을 했을 때 그건 완료를 한 거기 때문에 **다음 날** 넘겨주면 된다"*
#    · 토요일           → 늘 악몽의섬 (`DUN_FIXED`)
#    · 그 밖의 요일      → 오만 → 잊섬 → 에카 → 해적섬 중 **이번 주에 아직 안 돌린 첫 던전**
#                         (요일표 `DUN_DAY` 는 더 보지 않는다. 일요일도 이 순서를 따른다)
#    · 넷 다 돌렸으면    → 악몽의섬
#    '돌렸다' = 돌려야 하는 슬롯(ON · 좌표 있음) **전부를 이번 주에 한 번씩 실행했다**
#       — 한 번에 전체 실행했든 나눠서 했든 같다. 슬롯이 중간에 멈췄어도(카드를 못 찾음 등)
#         **실행한 것으로 센다** (`ran_mark`). [■ 멈춤] 으로 끊은 실행·물약 재실행은 세지 않는다.
#    · 오늘 돌린 던전은 **오늘 하루 그대로** 보이고 다음 날 05시에 넘어간다 (2026-11-11 그대로).
#    🏴 해적섬은 던전 키가 악몽의섬이고 **카드만 해적섬**이다 (`--card 해적섬`).
#       라스타바드 프리셋 슬롯(칸26~35)은 해적섬으로 돌릴 수 없어 **뺀다.**
DUN_PIRATE = "해적섬"
DUN_CYCLE = ("수금_오만의탑", "월요일_잊혀진섬", "화요일_에카", DUN_PIRATE)
DUN_FREE  = "토요일_악몽의섬"
DUN_FIXED = {5: "토요일_악몽의섬"}                 # 월=0 … 토=5
DUN_NAME_KEY = {DUN_PIRATE: "토요일_악몽의섬"}     # 이름 → 실제 던전 키
DUN_DAY   = {0: "월요일_잊혀진섬", 1: "화요일_에카",
             2: "수금_오만의탑", 3: "수금_오만의탑", 4: "수금_오만의탑",
             5: "토요일_악몽의섬", 6: "토요일_악몽의섬"}
DUN_WEEK_START = (2, 5)           # 한 주의 시작 — 수요일 05:00
DUN_DAY_HOUR   = 5                # 하루의 시작 — 05:00 (주 시작·게임 일일 초기화와 같은 시각)
#   ⚠ 자정이 아니다 — 밤 11시 50분에 돌려 0시 20분에 끝나도 '어제 한 것' 으로 센다.
#     자정으로 두면 그 던전이 다음 날 하루 종일 그대로 남는다.


def dun_cycle_start(now=None):
    """이번 주가 시작된 시각(가장 최근의 수요일 05:00) → epoch 초."""
    import datetime as _dt
    t = _dt.datetime.fromtimestamp(now if now is not None else time.time())
    wd, hh = DUN_WEEK_START
    d = t.replace(hour=hh, minute=0, second=0, microsecond=0)
    d -= _dt.timedelta(days=(t.weekday() - wd) % 7)
    if d > t:
        d -= _dt.timedelta(days=7)
    return d.timestamp()


def dun_day_start(now=None):
    """오늘이 시작된 시각(가장 최근의 `DUN_DAY_HOUR` 시) → epoch 초."""
    import datetime as _dt
    t = _dt.datetime.fromtimestamp(now if now is not None else time.time())
    d = t.replace(hour=DUN_DAY_HOUR, minute=0, second=0, microsecond=0)
    if d > t:
        d -= _dt.timedelta(days=1)
    return d.timestamp()


def done_load():
    try:
        with open(DONE_FILE, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _done_save(d):
    try:
        os.makedirs(os.path.dirname(DONE_FILE), exist_ok=True)
        tmp = DONE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DONE_FILE)
        return True
    except Exception:
        return False


def dun_key(name):
    """던전 이름(순서표의 이름) → 실제 던전 키. 해적섬 → 악몽의섬 키."""
    return DUN_NAME_KEY.get(name, name)


def slot_is_rasta(slot):
    """그 슬롯이 **라스타바드 프리셋**인가 (칸26~35 에 그림 설정이 있다) — `_slot_ver` 와 같은 판정."""
    try:
        _a, _b = RASTA_RANGE
        for k3 in ((slot or {}).get("rasta") or {}):
            try:
                if _a <= int(k3) + 1 <= _b:
                    return True
            except Exception:
                pass
    except Exception:
        pass
    return False


def rasta_pair_name(slot, key=None):
    """🗡 라바 슬롯이 그 판만 바꿔 탈 **짝 악몽의섬 프리셋 이름**과 되돌아올 **라스타바드 프리셋 이름**
    → (짝, 원래) — 못 정하면 (None, None).

    예전에는 `CARD_SWAP` 에 **슬롯 이름이 그대로 있을 때만** 바꿔 탔다. 손으로 고친 이름이나
    다른 이름이면 '바꿔 탈 짝이 없다' 로 **라바부터** 갔다 (2026-11-28 사용자:
    *"라스타바드 왜 계속 먼저하냐고 … 테베를 먼저 하도록 하라니까"*).
    → 이름에 82 가 있으면 82%, 48 이면 48%, 둘 다 없으면 기본으로 짝을 정한다.
    🚫 물약 종류는 늘 **주홍이** 쪽 프리셋으로 간다 (악몽의섬 물약은 주홍이만 — 2026-11-28)."""
    try:
        _k = key or RASTA_KEY
        m = CARD_SWAP.get(_k) or {}
        nm = ((slot or {}).get("name") or "").strip()
        if nm in m:
            return m[nm], nm
        if not m:
            return None, None
        if "82" in nm:
            home = "라스타바드 주홍이 82%"
        elif "48" in nm:
            home = "라스타바드 주홍이 48%"
        else:
            home = "라스타바드 기본!!"
        return m.get(home), (home if m.get(home) else None)
    except Exception:
        return None, None


def slot_rasta_stuck(slot, key=None):
    """🏴 카드를 집는 실행(해적섬)에서 **정말 못 도는** 슬롯인가 (2026-11-17).

    라스타바드 프리셋 슬롯은 그 판만 짝 악몽의섬 프리셋(`CARD_SWAP`)으로 바꿔 돌린다.
    **짝이 없는 이름**(손으로 고친 이름 등)일 때만 못 돈다 → True."""
    try:
        if not slot_is_rasta(slot):
            return False
        return not rasta_pair_name(slot, key or RASTA_KEY)[0]
    except Exception:
        return False


def card_no(slot):
    """🚫 그 슬롯(캐릭)이 **안 가는 던전 카드** 이름들 (2026-11-14 사용자 요청).

    사용자: *"들어가고 싶지 않은 던전이 있거든 너무 높은 사냥터가 있어서 … 악몽의섬 하나에
    들어가다 보니까 계속 들어가는 상황에서 **죽는 경우**가 있어서 … **클라마다 다르게 뺄 수
    있는** 기능"*
    `slot["card_no"] = ["아틀란티스", …]` — 슬롯 칸의 [🃏] 메뉴에서 켜고 끈다.
    🚫 **뺀 던전에는 어떤 경로로도 들어가지 않는다** (우선순위·슬롯 지정·--card·재실행).
       갈 곳이 없으면 그 슬롯은 **카드 자리에서 멈춘다** (마을에 서 있다 — 죽는 것보다 낫다).
    ⚠ 캐릭터마다 다른 값이다 — 슬롯 [복사]/[붙임]·프리셋이 옮기지 않는다."""
    try:
        return {str(x).strip() for x in ((slot or {}).get("card_no") or [])
                if str(x).strip()}
    except Exception:
        return set()


def ran_mark(name, sis, ts=None):
    """📅 그 던전(이름)의 그 슬롯들(0부터)을 **이번에 실행했다** 고 적는다.

    `done_mark`(끝까지 돈 슬롯)와 달리 **중간에 멈춘 슬롯도** 적는다 — 사용자:
    *"전체 실행을 했을 때 그건 완료를 한 거"*. `island_done.json` 의 `_ran` 아래에 둔다."""
    try:
        d = done_load()
        r = d.get("_ran")
        if not isinstance(r, dict):
            r = d["_ran"] = {}
        m = r.get(name)
        if not isinstance(m, dict):
            m = r[name] = {}
        t = float(ts if ts is not None else time.time())
        for si in sis:
            m[str(int(si))] = t
        return _done_save(d)
    except Exception:
        return False


def done_mark(key, si, ts=None):
    """그 던전의 그 슬롯(0부터)이 **끝까지 돌았다** 고 적는다 (쓰기 직전에 다시 읽는다)."""
    try:
        d = done_load()
        m = d.get(key)
        if not isinstance(m, dict):
            m = d[key] = {}
        m[str(int(si))] = float(ts if ts is not None else time.time())
        return _done_save(d)
    except Exception:
        return False


# 🧭 **슬롯마다 '마지막으로 실행한 던전'** (2026-11-12 사용자 지시)
#    사용자: *"그냥 내가 실행했던 던전으로만 다시 실행해주면 되는데 … 잊혀진섬을
#    실행했으면 그냥 잊섬으로 가고 오만의탑으로 했으면 오만의탑으로"*
#    물약이 떨어져 다시 돌릴 때 **화면을 읽어 던전을 짐작하지 않는다.** 그 슬롯을
#    마지막으로 실행한 던전을 여기 적어두고 그것을 그대로 쓴다 (런처 `_p0_last_dun`).
#    머신별 파일이다 (`%LOCALAPPDATA%\MoonAI\island_slotdun.json`) — GitHub 와 무관.
#    🚫 물약·마을 재실행(`--rerun`)은 **적지 않는다** — 그건 사용자가 고른 것이 아니다.
SLOTDUN_FILE = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                            "island_slotdun.json")


def slot_dun_load():
    try:
        with open(SLOTDUN_FILE, encoding="utf-8-sig") as f:
            d = json.load(f)
        m = d.get("slots") if isinstance(d, dict) else None
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}


def slot_dun_mark(key, sis, ts=None, card=None):
    """그 슬롯들(0부터)을 **이 던전으로 실행했다** 고 적는다 (쓰기 직전에 다시 읽는다).

    `card` = 🏴 카드를 콕 집어 돌린 실행(`--card 해적섬`)이면 그 카드 — 물약이 떨어져
    다시 돌릴 때 **같은 카드로** 보낸다 (안 적으면 그날 열린 첫 카드로 가버린다)."""
    try:
        m = slot_dun_load()
        t = float(ts if ts is not None else time.time())
        for si in sis:
            m[str(int(si))] = ({"key": key, "at": t, "card": card} if card
                               else {"key": key, "at": t})
        os.makedirs(os.path.dirname(SLOTDUN_FILE), exist_ok=True)
        tmp = SLOTDUN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"slots": m}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, SLOTDUN_FILE)
        return True
    except Exception:
        return False


def slot_dun_get(si, fresh=None, now=None):
    """그 슬롯(0부터)을 마지막으로 실행한 던전 → (던전키, 지난 초) | None.

    `fresh`(초)를 주면 그보다 오래된 기록은 없는 것으로 본다."""
    try:
        e = slot_dun_load().get(str(int(si)))
        if not isinstance(e, dict) or not e.get("key"):
            return None
        age = float(now if now is not None else time.time()) - float(e.get("at") or 0)
        if age < 0:
            age = 0.0
        if fresh is not None and age > float(fresh):
            return None
        return e["key"], age
    except Exception:
        return None


def slot_dun_card(si, fresh=None, now=None):
    """그 슬롯(0부터)을 마지막으로 실행했을 때의 (던전키, 카드) — 카드를 안 집었으면 카드는 ''."""
    try:
        e = slot_dun_load().get(str(int(si)))
        if not isinstance(e, dict) or not e.get("key"):
            return None
        age = float(now if now is not None else time.time()) - float(e.get("at") or 0)
        if fresh is not None and age > float(fresh):
            return None
        return e["key"], (e.get("card") or "")
    except Exception:
        return None


def dun_need(key, cfg):
    """그 던전에서 **돌려야 하는 슬롯**(0부터) — ON 이고 좌표나 방향이 있는 것.

    🏴 `해적섬` 이면 악몽의섬 슬롯 중 **라스타바드 프리셋이 아닌 것**."""
    out = []
    for si, s_ in enumerate((cfg or {}).get(dun_key(key)) or []):
        if si >= 16:
            break
        if (isinstance(s_, dict) and s_.get("enabled", True)
                and (any(s_.get("coords") or []) or any(s_.get("dirs") or []))):
            if key == DUN_PIRATE and slot_rasta_stuck(s_):
                continue                 # 🗡 라바 슬롯은 짝 악몽의섬으로 바꿔 돈다 — 짝이 없을 때만 뺀다
            if key == DUN_PIRATE and DUN_PIRATE in card_no(s_):
                continue                 # 🚫 그 캐릭은 해적섬에 안 간다 — 돌릴 대상이 아니다
            out.append(si)
    return out


def dun_done(key, cfg=None, done=None, now=None, before=None):
    """그 던전이 **이번 주에 다 끝났나** — 돌려야 하는 슬롯 전부가 끝까지 돌았나.

    `before`(epoch 초)를 주면 **그 시각 전에** 다 끝난 것만 True — 마지막 슬롯이
    그 뒤에 끝났으면(= 오늘 끝냈으면) False 다 (`dun_today` 가 '하루에 하나씩' 에 쓴다)."""
    try:
        if key not in DUN_CYCLE:
            return False                 # 악몽의섬 등은 '완료' 가 없다
        cfg = cfg if cfg is not None else load_cfg()
        done = done if done is not None else done_load()
        need = dun_need(key, cfg)
        if not need:
            return False
        t0 = dun_cycle_start(now)
        m = done.get(key) or {}
        r = (done.get("_ran") or {}).get(key) or {}     # 📅 실행한 것도 센다 (2026-11-13)
        ts_ = [max(float(m.get(str(si)) or 0), float(r.get(str(si)) or 0)) for si in need]
        if not all(x >= t0 for x in ts_):
            return False
        return before is None or max(ts_) < float(before)
    except Exception:
        return False


# 📌 **오늘 직접 실행한 던전은 오늘 하루 그대로** (2026-11-30 사용자 지시)
#    *"요일별로 돌아가는 건 그대로 유지해주고, 내가 메인런처에 아침에 실행을 누르면 예를 들어
#      에카를 실행을 누르면 요일이 달라도 에카로 유지해줄 수 있을까?"*
#    → 메인런처 던전 상자의 [▶실행] 을 누르면 그 던전을 **오늘(05시 기준)** 의 던전으로 적는다.
#      `dun_today` 가 이것을 **맨 먼저** 본다 (토요일 규칙보다도). 다음 날 05시에 저절로 풀린다.
#    🚫 순서 규칙(오만 → 잊섬 → 에카 → 해적섬 · 토 악몽)은 건드리지 않는다 — 고정이 없는 날은 그대로.
PIN_FILE = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI", "dun_pin.json")
PIN_NAMES = DUN_CYCLE + (DUN_FREE,)


def dun_pin_set(name, now=None):
    """📌 오늘의 던전을 `name` 으로 고정한다 → True/False."""
    if name not in PIN_NAMES:
        return False
    ts = now if now is not None else time.time()
    try:
        os.makedirs(os.path.dirname(PIN_FILE), exist_ok=True)
        tmp = PIN_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"name": name, "day0": dun_day_start(ts), "at": ts}, f, ensure_ascii=False)
        os.replace(tmp, PIN_FILE)
        return True
    except Exception:
        return False


def dun_pin_get(now=None):
    """📌 오늘 고정한 던전 이름 (없거나 어제 것이면 None)."""
    try:
        with open(PIN_FILE, encoding="utf-8-sig") as f:
            d = json.load(f)
        ts = now if now is not None else time.time()
        if (isinstance(d, dict) and d.get("name") in PIN_NAMES
                and abs(float(d.get("day0", 0)) - dun_day_start(ts)) < 1):
            return d["name"]
    except Exception:
        pass
    return None


def dun_today(cfg=None, now=None, day_map=None, done=None):
    """📅 **지금 슬롯판에 보여줄 던전** 키 (위 규칙 ①②③).  모르면 그 요일 던전.
    📌 오늘 메인런처에서 직접 실행한 던전이 있으면 그것이 먼저다 (`dun_pin_get`)."""
    import datetime as _dt
    ts = now if now is not None else time.time()
    _pin = dun_pin_get(ts)
    if _pin:
        return _pin
    _wd = _dt.datetime.fromtimestamp(ts).weekday()
    base = DUN_FIXED.get(_wd) or (day_map or DUN_DAY).get(_wd)
    try:
        if DUN_FIXED.get(_wd):
            return DUN_FIXED[_wd]        # 토요일은 늘 악몽의섬
        cfg = cfg if cfg is not None else load_cfg()
        done = done if done is not None else done_load()
        d0 = dun_day_start(ts)           # 📅 **오늘 돌린 것은 세지 않는다** (하루에 하나씩)
        #    요일표는 보지 않는다 — 순서대로 **아직 안 돌린 첫 던전** (2026-11-13)
        for k in DUN_CYCLE:
            if not dun_done(k, cfg, done, ts, before=d0):
                return k
        return DUN_FREE
    except Exception:
        return base


def done_seed(now=None):
    """기록 파일이 **없을 때 한 번** — 이번 주 실행 기록(repeat_log)에서 채운다.

    이 기능을 받기 전에 이미 돌린 던전을 '안 돌렸다' 로 보지 않으려는 것이다.
    ⚠ 어림이다 — 이번 주에 그 슬롯의 클릭이 `10`번 넘게 찍혔으면 돌린 것으로 본다.
      그 뒤로는 섬 실행기가 슬롯이 끝날 때마다 정확히 적는다."""
    if os.path.exists(DONE_FILE):
        return False
    d = {}
    try:
        import re as _re, datetime as _dt
        ts = now if now is not None else time.time()
        t0 = dun_cycle_start(ts)
        yr = _dt.datetime.fromtimestamp(ts).year
        p = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                         "repeat_log.txt")
        pat = _re.compile(r"\[(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\] \[클릭\] (\S+) #(\d+) ")
        cnt, last = {}, {}
        with open(p, encoding="utf-8", errors="replace") as f:
            for ln in f:
                if "[클릭]" not in ln:
                    continue
                m = pat.match(ln)
                if not m:
                    continue
                mo, dd, hh, mi, ss = (int(x) for x in m.groups()[:5])
                try:
                    t = _dt.datetime(yr, mo, dd, hh, mi, ss).timestamp()
                except Exception:
                    continue
                if t > ts + 86400:           # 해가 넘어간 기록
                    continue
                if t < t0:
                    continue
                k = (m.group(6), int(m.group(7)) - 1)
                cnt[k] = cnt.get(k, 0) + 1
                last[k] = t
        for (key, si), n in cnt.items():
            if key in DUN_CYCLE and n > 10:
                d.setdefault(key, {})[str(si)] = last[(key, si)]
    except Exception:
        pass
    _done_save(d)
    return True


def anchor_slots(cfg, n=16):
    """🧭 슬롯마다 **어느 클라인지 알려줄 슬롯 하나** — 네 던전 중 좌표가 있는 첫 것.

    한 던전 것만 쓰면 그 던전에서 좌표가 없는 슬롯(에카는 5개만 쓴다)은 볼 수 없다."""
    out = []
    for si in range(n):
        pick = None
        for d in DUNGEONS[:4]:
            sl = (cfg or {}).get(d["key"]) or []
            if (si < len(sl) and isinstance(sl[si], dict)
                    and IslandApp._slot_anchor(sl[si])):
                pick = sl[si]
                break
        out.append(pick)
    return out

CLICK_LABELS = ["클릭1", "클릭2", "추가", "클릭3", "클릭4", "클릭5"]

# 던전별 좌표 개수 (기본 6개, 예외만 지정)
CLICKS_BY_KEY = {"월요일_잊혀진섬": 27, "수금_오만의탑": 30,   # 오만 30 · 잊섬 27 · 에카 27
                 # 악몽의섬 35 — 19~23 은 2026-09-19 에 끼워 넣은 창고 동선 자리.
                 # 🗡 **26~35 는 라스타바드 구간** (2026-10-03 사용자 요청:
                 #    "프리셋에 라스타바드 클릭 26번부터 이후에 10개를 만들어주라.
                 #     이미지도 들어가고 클릭도 들어가고 이동도 들어가 녹화도 들어가").
                 #    31 → 35 로 늘렸다. 악몽의섬(평소)은 1~27 까지만 쓰므로
                 #    늘려도 그 버전 동작은 그대로다 (빈 칸은 건너뛴다).
                 # ⚠ 줄이지 말 것 — 줄이면 그 칸에 등록한 좌표가 화면에서 사라진다.
                 "토요일_악몽의섬": 35, "화요일_에카": 27}

# ⏰ 반복에서만 누르는 좌표 **구간** (던전키: (시작, 끝), 1부터·양끝 포함).
# 2026-09-19 사용자: "첫 번째는 상관없는데 두 번째 반복부터는 창고에 들려야 한다."
# 이 구간의 좌표는 **사용자가 직접 실행할 때는 건너뛰고**, ⏰ 반복이 자동으로 돌 때만 누른다.
# ⚠ '시작 번호부터 끝까지' 가 아니라 **구간**이어야 한다 — 창고 동선이 가운데(19~23)에
#   들어가 있어서, 뒤쪽(24~)에는 원래 좌표가 그대로 있다. 구간을 벗어나면 늘 누른다.
REPEAT_ONLY_RANGE = {"토요일_악몽의섬": (19, 23)}


def repeat_only_range(key):
    return REPEAT_ONLY_RANGE.get(key)


def is_repeat_only(key, n):
    """n번(1부터) 좌표가 '반복에서만 누르는' 자리인가."""
    r = repeat_only_range(key)
    return bool(r) and r[0] <= n <= r[1]


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║ 🗡 라스타바드 버전 (2026-10-03 사용자 요청)                               ║
# ╚══════════════════════════════════════════════════════════════════════════╝
# 사용자: "악몽의섬을 두 가지 버전으로 만들어야 한다. 첫째는 악몽의섬 그대로,
#          둘째는 라스타바드 버전. 들어가는 방법은 악몽의섬을 그대로 쓰고, 그 안에서
#          용던고고처럼 던전 그림을 보고 **둘 중 하나**를 골라 가야 하고, 가면
#          **앞으로 이동**하고, 또 그림을 보고 클릭하고, 또 앞으로 가야 한다."
#
# 왜 '악몽의섬의 버전' 으로 만들었나 (별 던전으로 떼지 않은 이유):
#   ⏰ 4시간1회+2시간5회 와 **금요일 23:50 자동 초기화**가 던전 키
#   `토요일_악몽의섬` 에 묶여 있다. 같은 키를 쓰면 그 둘이 **그대로 따라온다** —
#   사용자가 원한 "라스타바드도 4시간1회 2시간5회, 금요일에 자동 초기화" 가 공짜다.
#   16슬롯·프리셋·OFF·⏰·창고 구간(REPEAT_ONLY_RANGE)도 전부 그대로 쓴다.
#   악몽의섬은 **이미 31칸**이라 칸을 늘릴 필요도 없었다.
#
# 버전은 **던전 전체가 하나** (사용자 선택) — 슬롯마다 다르게 두지 않는다.
RASTA_KEY   = "토요일_악몽의섬"     # 라스타바드 프리셋이 있는 던전
# 🗡 **앞은 공용, 뒤만 갈린다** (2026-10-03 사용자 지시:
#    "기본 베이스가 악몽의섬이랑 같으니까 같이 쓴다. 뒤에는 다르니까 앞에는 다 같이 쓴다")
#      1~25번  = 공용 (두 버전이 같이 쓴다 — 프리셋에서 '그대로' 로 두면 된다)
#      26~35번 = 여기서부터 갈린다 (라스타바드는 그림·클릭·이동·녹화를 넣고,
#                악몽의섬은 ✖삭제로 비운다)
# 그래서 **버전별 좌표 세트를 따로 두지 않는다** — 지금 프리셋 틀
# ('고른 번호만 바꾸고 나머지는 그대로')이 정확히 이 동작이다.
RASTA_RANGE = (26, 35)

# 칸마다 무엇을 할지 — **프리셋**으로 고르고(오만의탑처럼), 프리셋을 적용하면
# 그 슬롯의 `rasta` 에 적힌다 (2026-10-03 사용자 지시).
RASTA_CLICK = "img"    # 그림을 찾아 **그 자리를 누른다** (둘 중 하나 고르기)
RASTA_SEE   = "see"    # 그림이 **보이는지만** 확인 (안 보이면 그 슬롯 중단)

# 🗡 '그림으로 처리하는' 칸 전부 — 편집기·셈·저장이 다 이 묶음을 본다.
CARD_MODE = "card"     # 🃏 슬롯이 '내 카드' 를 찾아 누르는 칸 (월드던전 목록)
# 🃏 [🃏] 버튼을 띄울 던전 — **악몽의섬만**.
#    (2026-10-04 사용자: "오만의탑은 그냥 오만의탑만 가는 거야. 잊혀진섬은
#     잊혀진섬만. 에카는 에스카로스만. 그냥 **악몽의섬만** 고르는 거고.")
#    나머지 셋은 갈 던전이 하나뿐이라 고를 일이 없다 — 좌표로 그냥 간다.
#    ⚠ 여기에 다른 던전을 함부로 넣지 말 것 (한 번 넣었다가 되돌렸다).
# 🃏 [🃏] 버튼을 둘 던전 — **네 던전 전부** (2026-11-05 사용자 지시).
#    (2026-10-04 의 '악몽의섬만' 은 폐지 — 카드 순서가 바뀌어 잊혀진섬·에카가
#     엉뚱한 카드를 누르고 있던 것이 실측으로 확인됐다.)
CARD_KEYS = ("토요일_악몽의섬", "수금_오만의탑", "월요일_잊혀진섬", "화요일_에카")
# 🃏 **그 던전의 '카드 자리' (1부터)** — 여기서는 좌표 대신 카드를 찾아 누른다.
#    🚫 **슬롯에 적지 않고 코드에 둔다** — 프리셋을 적용하면 `rasta` 가 지워져서
#       슬롯에 적어두면 카드 설정이 조용히 날아간다. 코드에 두면 로컬도 그대로다.
# 🧭 장소 겨루기에 쓸 던전 네 개 (place_scores 용)
# 🚪 **던전 입구** 장소 이름 그림의 키 (던전 목록에는 넣지 않는다).
#    입구는 던전 안도 마을도 아니다 — 여기 서 있으면 입장만 하면 된다.
ENTRANCE_KEY = "_입구"

DUN_KEYS = ["수금_오만의탑", "토요일_악몽의섬",
            "월요일_잊혀진섬", "화요일_에카"]

CARD_CELL = {"토요일_악몽의섬": 6, "수금_오만의탑": 6,
             "월요일_잊혀진섬": 6, "화요일_에카": 6}
# 🃏 **갈 카드가 하나뿐인 던전의 기본값** — 슬롯에 따로 안 적어도 된다.
#    악몽의섬은 갈 곳이 여럿이라 기본값이 없다 (슬롯마다 [🃏] 로 고른다).
CARD_DEFAULT = {"수금_오만의탑": "오만과신념의탑",
                "월요일_잊혀진섬": "잊혀진섬",
                "화요일_에카": "에스카로스"}
# 🗡 **프리셋이 카드를 정한다** (2026-11-05 사용자 지시).
#    사용자: *"라스타바드랑 악몽의섬이랑 **같은 조건**이야 — 주말에 열리는데
#    이 둘 중에 어떤 건 라스타바드를 가야 하고 어떤 건 악몽의섬을 가야 한다."*
#    둘 다 같이 열리므로 '열린 것 고르기' 로는 못 가린다. 그런데 그 슬롯이
#    어느 쪽인지는 **프리셋이 이미 정하고 있다**(`_slot_ver` — 칸26~35 의 `rasta`).
#    🚫 라스타바드 슬롯이 다른 카드로 들어가면 칸26~35 가 통째로 어긋난다 —
#       그래서 이것은 슬롯 지정([🃏])보다 **먼저**다.
PIRATE_VERS   = ("해적섬",)   # 🏴 이 카드면 '해적섬 프리셋' 으로 본다
REPEAT_NONE_VER = ("해적섬",)   # 🚫 이 버전은 **⏰ 반복을 걸지 않는다**
#    사용자 2026-11-07: *"시간이 남으면 해적섬만 따로 돌릴 거라서.
#    이건 **반복 없어 넣지 마**"* — 실행해도 예약이 안 걸린다.
CARD_BY_VER = {"토요일_악몽의섬": {"라스타바드": "라스타바드",
                                   "해적섬": "해적섬"}}
# 🃏 **우선순위** — 슬롯에 따로 안 적었을 때, 이 순서로 보고 **안 잠긴 첫 카드**.
CARD_ORDER = {"토요일_악몽의섬": ["테베라스사막", "아틀란티스", "티칼사원",
                                  "악몽의섬", "해적섬"]}
# 🏴🚫 **악몽의섬 실행은 해적섬으로 가지 않는다** (2026-12-05 사용자: *"지금 악몽의섬을 돌렷는데 왜 악몽의섬/라스타바드를
#    안돌고 해적섬을 가는거야 ? … 난 악몽의섬 클릭하는건 악몽의섬이나 라스타바드를 가야하는건데"*).
#    해적섬은 **[🏴 해적섬 ▶실행](`--card 해적섬`)으로만** 간다. 그 밖의 실행(▶·⏰·물약 재실행)에서는
#    ① 해적섬 프리셋 슬롯 ② [🃏] 로 해적섬을 고른 슬롯 ④ 우선순위 끝(악몽의섬이 잠김) — 셋 다 해적섬을 **고르지 않는다**.
#    해적섬 프리셋은 악몽의섬과 칸6(카드)만 달라서 악몽의섬 우선순위로 돌려도 칸이 어긋나지 않는다.
#    갈 곳이 없으면(악몽의섬도 잠김) 그 슬롯만 멈춘다. ⚠ 11-28 '라바 시간을 다 쓰면 해적섬' 은 이것으로 바뀌었다.
# 🏴⏬ **고침 — 해적섬은 우선순위 맨 끝** (2026-12-05 같은 날 사용자: *"해적섬은 악몽의섬 제일 마지막이야 , 예를들어서
#    테베 티칼 아틀 악몽 또는 라바 그 이후에 해적섬이야"*). ①② (프리셋·[🃏] 가 해적섬)은 그대로 해적섬을 **먼저** 고르지 않고
#    우선순위로 보내며, ④ 우선순위에는 해적섬을 **맨 끝**에 다시 둔다 (라바 슬롯은 라바가 잠겨 악몽의섬 짝으로 바뀐 뒤 같은 길).
#    🚫 단 **바로 앞 카드(악몽의섬)가 🔒 잠긴 것을 그림으로 봤을 때만** 해적섬으로 간다 — 악몽의섬 카드를 **못 본 것**(없음)은
#       잠긴 것이 아니다(카드 목록이 덜 떴거나 가렸다). 그때는 해적섬으로 가지 않고 그 슬롯만 멈춘다 (`CARD_LAST_NEEDS_LOCK`).
CARD_FORCE_ONLY = {"토요일_악몽의섬": ("해적섬",)}
CARD_LAST_NEEDS_LOCK = True
# ☰ **오른쪽 위 ≡ 메뉴를 보고 누른다** (2026-12-12 사용자: *"오른쪽 상단 에 줄바 세개 클릭하고 할때 그걸 안받아 버리니까
#    마을에서 오토를 눌러버리는 사태가 발생함"* · *"1번클라보면 우측 상단에 세줄짜리 잇잖아 그걸 안꺼버리니까 마을에서 전부 오토를 돌려버려"*).
#    예전엔 ≡ 를 좌표로만 눌러 — 안 열려도(안 받음) 다음 칸(메뉴 칸)을 맨땅에 누르고, 메뉴가 열린 채 남으면 다음 ≡ 가 ✕ 가 되어
#    순서가 통째로 어긋난 채 끝의 [AUTO] 까지 갔다 → 마을에서 오토.
#    📏 메뉴 판의 저울(거래소) 아이콘 `xreg_menu` — 메뉴가 열린 화면 0.96~0.98 (17장) · 아닌 화면 2,728장 최고 0.6대.
#    ① ≡ 칸(오른쪽 위 · 바로 다음 칸이 메뉴 판 안)을 누르기 전에 메뉴가 **이미 열려 있으면 안 누른다** (누르면 닫힌다)
#    ② 누른 뒤 메뉴가 열렸나 본다 — 안 열리면 `MENU_RETRY` 번 더 · 그래도 안 열리면 **그 슬롯 중단** (오토까지 가지 않는다)
#    ③ 메뉴 판 밖을 누르려는데 메뉴가 열려 있으면 — 바로 앞이 메뉴 칸이면 그 칸을 한 번 더 · 아니면 ≡(✕)로 닫고 누른다 ·
#       그래도 안 닫히면 그 슬롯 중단.
MENU_GUARD   = False   # 🚫 2026-12-13 끔 — 9번 메뉴 항목이 연 창을 메뉴로 잘못 보고 ✕ 로 닫았다
# 🗡🌀 **라바 28번(큐브) 전에 — 중앙 광장 텔레포트가 덜 됐으면 마저 한다** (2026-12-12 사용자: *"라바 이거 또 계속 멈춘다니까 …
#    제발 던전안에서 제대로 돌아갈수잇게 해줘"*). 📏 로컬 두 대 12-12 28번 '그림 못 찾음' 3번이 **전부** 중앙 광장이 아니었다:
#    침묵의 동굴에서 'NPC 즉시 이동' 창이 열린 채(텔레포터 줄을 안 받음) 2번 · '이동하시겠습니까?' 에서 [확인] 을 안 받음 1번.
#    → 28번을 찾기 전에 ① '이동하시겠습니까?' 가 떠 있으면 [확인] ② 'NPC 즉시 이동' 의 **중앙 광장 텔레포터** 줄이 보이면 그 줄 → [확인].
#    그림 `rasta_tp_row`(그 화면 1.00 · 다른 화면 2,908장 최고 0.62) · `rasta_tp_ask`(1.00 · 다른 포털 확인창 0.91 — 같은 창이다).
RASTA_TP_J     = 27                   # 28번 (0부터)
# 🏘🅰 **악몽의섬·해적섬 — 마을에서 오토를 누르지 않는다** (2026-12-13 사용자: *"해적섬 마을이건 악몽의섬 마을이건
#    여기에서 오토 돌리지마라 · 왜 사냥터까지 클릭을 안하고 마을에서 오토가 돌아가는거냐"*).
#    프리셋은 마을에서 25 NPC → 26 텔레포터 줄 → 27 [확인] → 28 [AUTO] 인데 28 은 **화면을 안 보고** 눌렀다
#    → 26·27 이 씹히면 마을에서 오토 (12-12 라바 28번과 같은 병). 오토 칸(창 안 423,229 · 21번 뒤)을 누르기 전에:
#    ① '이동하시겠습니까?' 가 떠 있으면 [확인] ② 'NPC 즉시 이동' 창이 열려 있으면 26번 줄 → [확인]
#    ③ 아무것도 안 열렸는데 마을이면 25번 NPC 부터 한 번 더 ④ 그래도 마을이면 **오토를 안 누르고 그 슬롯 중단**.
#    마을 = 미니맵 아래 파란 'Safety Zone' **또는** 장소그림 '마을'이 겨루기로 이김 (장소 칸은 왼쪽 위라 텔레포터 창이 덮으면 못 본다).
#    📏 `npc_panel` 그 화면 3장 1.00 · 다른 화면 2,917장 최고 0.44 · `zone_safety` 0.62↑·파랑 0.12↑ 98장 **전부** 진짜 Safety Zone(기린 마을·아지트·침묵의 동굴·서커스 광장 … 눈으로 확인) ·
#       Normal Zone 은 흰 글자라 파란 기운 ≈ 0 이다.
AUTO_GUARD     = True
# 👣 **칸마다 화면을 보고 하나씩** (2026-12-13 사용자: *"각 슬롯별로 너가 화면이 넘어가면은 그걸 인식해서 하나씩 클릭해주는걸로 …
#    시간으로 하니까 렉이 생기거나 그러면 계속 씹혀버리는거같은데 천천히 하나씩 눌러주면 어떠냐"*).
#    좌표 칸을 누를 때마다: ① **화면이 가라앉을 때까지** 기다린다 (0.3~0.4초 간격 두 번 연속 조용 · 로딩(어두움)이면 계속 기다림 · 최대 8초)
#    ② 누른다 ③ **화면이 바뀔 때까지** 본다 (최대 5초 · 기준 = 누르기 직전 그 클라의 흔들림 × 3, 최소 0.006)
#    ④ 안 바뀌면 = 씹힘 → **한 번 더** ⑤ 그래도 안 바뀌면 그 슬롯 중단 (화면 두 장 저장 `_step`).
#    🚫 판단을 안 하는 칸: 1번(절전해제) · ≡ 여는 칸(☰ 메뉴 확인이 따로 본다) · 오토 칸 · 누르기 전 화면이 흔들리는 중(캐릭 이동 등 > 0.08).
#    📏 (반 크기 흑백 · 30 넘게 바뀐 점의 비율) 확인창·NPC 창이 뜨고 닫힘 0.62~0.81 · 던전에서 캐릭이 움직일 때 0.13~0.26 ·
#       아이템정리 녹화 칸 누름 앞뒤 절반이 0.000~0.009 — 그래서 '고정 시간' 대신 **그 클라의 흔들림과 견준다**.
STEP_GUARD     = False  # 🚫 2026-12-13 끔 — 조금만 바뀌는 칸을 씹힘으로 잘못 보고 슬롯을 멈췄다
STEP_KEYS      = ("토요일_악몽의섬",)
STEP_PIX       = 30
STEP_CHG_MIN   = 0.006
STEP_NOISE_X   = 3.0
STEP_NOISE_MAX = 0.08
STEP_CALM      = 0.03
STEP_SETTLE_MAX = 8.0
STEP_WAIT      = 5.0
AUTO_REL       = (423, 229)           # 악몽의섬 프리셋 28번 [AUTO] (546x307)
AUTO_NPC_REL   = (437, 102)           # 25번 NPC 버튼
AUTO_SAFE_V    = 0.62
AUTO_SAFE_BLUE = 0.12
RASTA_TP_MATCH = 0.85
RASTA_TP_OK    = (320, 252)           # '이동하시겠습니까?' [확인] (546x307)
MENU_TPL     = "xreg_menu"

# 🧍 **'NPC 즉시 이동' 목록에 이벤트 줄이 끼면 아래 줄이 밀린다** (2026-12-30 사용자: *"이벤트 하는 게 두 개여서
#    잡화상점이 밀렸네"*). 맨 위에 '이벤트 버프 동상 A·B' 가 생겨 오만 10번(4번째 줄)이 잡화상인 대신 버프 상인을
#    눌렀고, 지배석 창까지 못 갔다. 좌표는 그대로 두고 **'이벤트' 줄 수만큼 내려서** 누른다 — 이벤트가 끝나면 저절로 0.
NPC_EV_FIX   = True
NPC_EV_TPLS  = ("npc_event", "npc_event2")   # 줄의 '이벤트' 글자 (546x307) — 줄마다 흐림이 달라 두 장
NPC_EV_MATCH = 0.85
NPC_ROW_H    = 24.75                    # 줄 간격
NPC_LIST     = (10, 60, 165, 258)       # 줄을 누르는 자리
NPC_BTN      = (415, 88, 460, 122)      # 오른쪽 'NPC' 버튼 (이 뒤 칸이면 창이 뜨기를 기다린다)


def npc_event_rows(big):
    """'NPC 즉시 이동' 목록의 '이벤트 …' 줄 가운데 y 들(546x307) · 목록 창이 없으면 None."""
    try:
        if big is None or rasta_tp_score(big, "npc_panel", (0, 30, 120, 70))[0] < RASTA_TP_MATCH:
            return None
        import cv2, numpy as np
        b = big if big.shape[:2] == (307, 546) else cv2.resize(big, (546, 307))
        res = None
        for nm in NPC_EV_TPLS:
            t = cv2.imdecode(np.fromfile(os.path.join(IMG_DIR, nm + ".png"), np.uint8), cv2.IMREAD_COLOR)
            r = cv2.matchTemplate(b[55:265, 25:110], t, cv2.TM_CCOEFF_NORMED).max(axis=1)
            res = r if res is None else np.maximum(res, r)
        rows = []
        for i in np.argsort(-res):
            if res[i] < NPC_EV_MATCH:
                break
            y = 55 + int(i) + t.shape[0] / 2.0
            if all(abs(y - r) > 12 for r in rows):
                rows.append(y)
        return sorted(rows)
    except Exception:
        return None


def npc_shifted_y(ry, rows):
    """목록에 끼어든 줄(rows)을 건너뛴 y — 그 자리나 위에 있는 줄만 센다."""
    y = ry
    for ey in sorted(rows or []):
        if ey <= y + 12:
            y += NPC_ROW_H
    return y
MENU_BOX     = (394, 16, 462, 82)     # 546x307 창 안 — 저울 아이콘 둘레
MENU_BTN     = (525, 18)              # ≡ (메뉴가 열리면 같은 자리가 ✕)
MENU_MATCH   = 0.85
MENU_PANEL_X = 370                    # 메뉴 판 왼쪽 끝 (이보다 오른쪽 = 메뉴 판 안)
MENU_OPEN_WAIT = 2.5
MENU_RETRY   = 2
# 🔒🌫 **잠긴 카드는 흐려져 제목 점수가 기준(0.80) 밑으로 떨어진다** (2026-12-12 사용자: *"테베 아틀 티칼 악몽/라바 돌면
#    해적섬으로 가서 바로 돌아줘야지 왜 끝내버리냐 ?"*). 📏 토요일 #01·#11·#13·#16: 다 돈 뒤 악몽의섬 **0.74~0.76** (21번) ·
#    열린 악몽의섬 0.97~0.98 (136번) · 화면에 없는 카드(테베·아틀·티칼) 0.49~0.62 → '없음' 이라 해적섬으로 안 갔다.
#    → 이 점수대(`CARD_DIM_MIN` 이상 · 기준 미만)면 **그 자리의 자물쇠 그림**까지 본다 — 자물쇠가 보이면 🔒(잠김).
#    자물쇠가 안 보이면 0.75초 뒤 다시 찍어 같은 흐린 점수면 🔒 · 아니면 예전처럼 '없음' · 그 화면은 `_card` 에 남긴다.
CARD_DIM_MIN = 0.70
CARD_DIM_SAME = 0.05   # 자물쇠가 안 보이면 0.75초 뒤 다시 찍어 **같은 흐린 점수**(±0.05)면 잠김 — 덜 뜬 목록은 점수가 바뀐다
# 🔁 **라스타바드가 잠겼을 때 바꿔 탈 짝** (2026-11-05 사용자 요청).
#    `{던전: {라스타바드 프리셋 이름: 악몽의섬 프리셋 이름}}` — 슬롯 이름으로 찾는다.
#    🚫 이름을 짐작하지 않는다. 여기 없는 이름이면 바꾸지 않고 그 슬롯만 중단한다.
CARD_SWAP = {"토요일_악몽의섬": {
    "라스타바드 기본!!":     "악몽의섬 주홍이 기본!",
    "라스타바드 주홍이 48%": "악몽의섬 주홍이 48%",
    "라스타바드 주홍이 82%": "악몽의섬 주홍이 82%",
}}
# 🔁 바꿔 끼울 칸 — 두 프리셋이 **갈리는 구간**만 (앞은 공용이라 안 건드린다).
#    📏 실측 2026-11-05: 악몽의섬은 27·28 좌표 · 라스타바드는 27~34.
CARD_SWAP_CELLS = (27, 34)
# 🗡 **라바 슬롯도 테베 → 아틀 → 티칼을 먼저 돌고 마지막에 라바** (2026-11-21 사용자:
#    *"라바 왜 라바부터 도냐고 테베부터 돌고 마지막에 라바 돌아야지"* ·
#    *"악몽의섬처럼 테베 아틀 티칼 돌고 라바 돌아야지"*)
#    이 중 **열린 카드가 하나라도 있으면** 그 판은 짝 악몽의섬 프리셋으로 바꿔 타고(`auto_home`)
#    그 카드로 간다(2시간). 셋 다 없거나 끝났으면 라스타바드로 되돌아간다(4시간).
#    🚫 악몽의섬·해적섬은 넣지 않는다 — 사용자가 말한 것은 테베·아틀·티칼이다.
RASTA_BEFORE = ("테베라스사막", "아틀란티스", "티칼사원")
# 💊 **악몽의섬 물약은 늘 주홍이** (2026-11-28 사용자: *"왜 자꾸 악몽의섬 물약이 업데이트만 하면
#    빨갱이로 바뀐다 그렇지 않도록 바꾸고"* · 2026-10-27 *"그냥 주홍이로 바꿔줘"*).
#    실행 직전에 그 슬롯의 물약 칸(칸17)이 상점 목록의 **빨갱이 줄(위쪽)** 을 가리키면
#    주홍이 줄로 내리고, 이름의 '빨갱이' 도 '주홍이' 로 고친다. 48%/82%(칸18)는 건드리지 않는다.
#    📏 546x307 창 안 — 주홍이 줄 y 129~133 · 빨갱이 줄 y 91~93 (메인 프리셋 실측) → 가르는 선 110.
#    `{던전: (칸 0부터, 주홍이 줄 y, 이보다 위면 주홍이가 아니다)}` · 546x307 기준.
POTION_KEEP_JH = {"토요일_악몽의섬": (16, 129, 110)}
# 💊 **캐릭마다 · 던전마다 물약 퍼센트** (2026-12-05 사용자: *"프리셋을 그대로 활용하고 내가 필요한 케릭들만 특정 던전을
#    갈때 물약을 선택할수잇게 해달라는건데 그냥 프리셋대로 되어잇으면 그대로 가는거야"*).
#    슬롯 [🃏] 메뉴 → 💊 던전별 물약 → 던전마다 [프리셋대로 · 48% · 82%]. 슬롯에 `pot_pct` {카드이름: 48|82} 로 적는다.
#    6번 카드 자리에서 **실제로 누른 카드 이름**을 기억했다가(`_card_note`), 물약 퍼센트 칸(칸18)을 누를 때
#    그 던전에 고른 값이 있으면 **x 만** 48%/82% 자리로 바꿔 누른다. 고른 게 없으면 프리셋 좌표 그대로.
#    📏 프리셋 실측(546 창 안 x): 48% 309~311 · 82% 349~350 → 48% 310 · 82% 350 · 가르는 선 330.
#    🚫 슬롯 좌표(coords)는 바꾸지 않는다 — 누를 때만 바꾼다. 카드를 좌표로 누른 슬롯(이름 모름)은 프리셋대로.
POT_PCT_CELL  = {"토요일_악몽의섬": 17}           # 물약 퍼센트 칸 (0부터 · 칸18)
POT_PCT_X     = {48: 310, 82: 350}                 # 546 너비 창 안 x
POT_PCT_W     = 546
POT_PCT_CUT   = 330
POT_PCT_DESTS = {"토요일_악몽의섬": ["악몽의섬", "해적섬", "테베라스사막", "아틀란티스", "티칼사원", "라스타바드"]}
POT_PCT_FRESH = 40 * 60                            # 카드를 누른 뒤 이 시간 안의 물약 칸에만 쓴다
# 💊 **한 번 누르면 묶음으로 바뀌는 물약 버튼** (2027-01-02 사용자: *"일일이 하나씩 전부다 수정할려니까 어렵네 한두번만
#    클릭해서 하는 방법 … 각 슬롯별로 물약을 표기를 해주는거야 한줄로 … 네개나 세개씩 엮어서"*). 슬롯 [붙임] 옆.
#    묶음 둘: 테아티(테베·아틀·티칼 · 해적섬도 여기를 따라간다) / 악라(악몽의섬·라바). 누를 때마다 다음 조합.
POT_GROUP_A = ("테베라스사막", "아틀란티스", "티칼사원", "해적섬")
POT_GROUP_B = ("악몽의섬", "라스타바드")
POT_COMBOS  = ((48, 48), (48, 82), (82, 82))       # (테아티, 악라)
POT_COLORS  = {(48, 48): "#7f8c8d", (48, 82): "#d35400", (82, 82): "#a93226"}


def pot_base(key, slot):
    """그 슬롯 **프리셋**의 물약 % → 48 · 82 · 0(이름에 없어 모름) · None(물약 칸이 없다 = '기본')."""
    j = POT_PCT_CELL.get(key)
    coords = (slot or {}).get("coords") or []
    if j is None or j >= len(coords) or not coords[j]:
        return None
    nm = (slot or {}).get("name") or ""
    return 82 if "82" in nm else (48 if "48" in nm else 0)


def pot_now(key, slot):
    """지금 그 슬롯이 실제로 쓸 물약 → (테아티 %, 악라 %) · '직접'(던전마다 섞임) · '빈칸' · None(안 누름).
    % 가 0 이면 모름(프리셋대로)."""
    if not any((slot or {}).get("coords") or []):
        return u"빈칸"
    base = pot_base(key, slot)
    if base is None:
        return None
    m = (slot or {}).get("pot_pct") or {}
    out = []
    for grp in (POT_GROUP_A, POT_GROUP_B):
        vals = {int(m.get(d) or base) for d in grp}
        if len(vals) != 1:
            return u"직접"
        out.append(vals.pop())
    return (out[0], out[1])


def pot_text(now):
    if now == u"빈칸":
        return u"물약 —"
    if now is None:
        return u"물약 기본(안 누름)"
    if now == u"직접":
        return u"물약 직접 고름"
    a, b = now
    if not a or not b:
        return u"물약 프리셋대로"
    return u"테아티 %d · 악라 %d" % (a, b)


def pot_next(now):
    """다음 조합 — 묶음이 아닌 상태(직접·모름)에서는 첫 조합(전부 48)."""
    if now in POT_COMBOS:
        return POT_COMBOS[(POT_COMBOS.index(now) + 1) % len(POT_COMBOS)]
    return POT_COMBOS[0]


def pot_combo_map(key, slot, combo):
    """그 조합을 `pot_pct` 로 → 프리셋과 똑같으면 빈 것(프리셋대로)."""
    a, b = combo
    base = pot_base(key, slot)
    if a == base and b == base:
        return {}
    m = {d: a for d in POT_GROUP_A}
    m.update({d: b for d in POT_GROUP_B})
    return m


def rasta_before_open(slot, anchor):
    """🗡 라바 전에 먼저 갈 카드 중 **열린 첫 카드** → (이름 또는 None, 설명).
    그 캐릭이 '안 감' 으로 뺀 던전은 빼고 본다. 모르면(None) 라바로 간다 (예전 그대로)."""
    try:
        names = [n for n in RASTA_BEFORE if n not in card_no(slot)]
        if not names or not anchor:
            return None, u"먼저 갈 카드 없음"
        return card_pick_open(names, anchor)
    except Exception as e:
        return None, u"확인 실패 %s" % type(e).__name__


def cell_mode(key, slot, j):
    """그 칸을 어떻게 처리하나 (🖼/👁/🃏). 슬롯 설정이 먼저, 없으면 던전 기본.

    🃏 카드 자리는 **코드(`CARD_CELL`)** 가 정한다 — 프리셋을 적용해도 안 날아간다."""
    m = (((slot or {}).get("rasta") or {}).get(str(j)) or {}).get("mode")
    if m:
        return m
    if CARD_CELL.get(key) == j + 1:
        return CARD_MODE
    return m
RASTA_MODES = (RASTA_CLICK, RASTA_SEE, CARD_MODE)

# ── 🚢 프리셋 배포판 (2026-11-14 사용자 지시) ─────────────────────────
#    사용자: *"내가 원하는 건 **프리셋 수정**이야. 그래야지 **다른 로컬에도 적용**할 수 있잖아.
#    다른 컴퓨터에 라바를 해도 적용이 안 되는 상황이고 개판이야"*
#    🚨 프리셋(어느 칸이 그림/확인/녹화인가 · 녹화 내용)은 `island_coords.json` 의
#       `_presets` 에 있다 = **컴퓨터마다 따로**다. 코드와 그림은 🔄 로 가는데
#       프리셋은 안 간다. 실측(git) — 11-04 에 뿌려진 라스타바드 프리셋은
#       **칸33 ⏺(지도를 여는 녹화) · 칸34 좌표** 인 옛 구성이고, 지금 구성(칸33 🖼 입구 ·
#       칸34 👁 지하 통제실)은 11-09 에 **5분** 열렸을 때만 갔다.
#       → 로컬에서 프리셋을 눌러도 옛 구성이 걸려 라바가 안 됐다.
#    ✅ 그래서 **던전을 가르는 칸(칸6 카드 · 칸27~34)** 만 파일로 배포한다.
#       `click_templates/rasta_preset.json` — 메인이 프리셋을 저장할 때 스스로 만든다.
#       로컬은 `_presets()` 가 그 칸을 이 파일 것으로 맞춘다 (물약 칸 등 나머지는 로컬 것).
#       좌표는 전부 **창 안 상대좌표 + 기준 창 크기**라 어느 클라에 눌러도 맞는다.
#    🚫 메인에서는 덮지 않는다 — 메인 프리셋이 원본이다.
#    🚫 다른 칸(물약 17·18 등)·다른 던전은 건드리지 않는다.
PRESET_SHIP_ON    = True
PRESET_SHIP_FILE  = os.path.join(IMG_DIR, "rasta_preset.json")
PRESET_SHIP_CELLS = (5,) + tuple(range(26, 34))      # 0부터 — 칸6 · 칸27~34
_SHIP_CACHE = {"mt": None, "d": None}
# 🚢 **라바 슬롯은 돌리기 전에 스스로 배포판으로 맞춘다** (2026-11-14 사용자:
#    "여전히 로컬에서 라바가 안 되는데 … 프리셋 설정을 다시 해야 해?").
#    프리셋 '정의' 만 배포판으로 맞춰서는 부족했다 — **이미 옛 프리셋으로 걸어둔 슬롯**은
#    옛 구성 그대로라 프리셋을 슬롯마다 다시 눌러야 했고, 다시 눌러도 칸33 의
#    **옛 녹화(지도를 여는 것)** 가 남아 입구를 누른 뒤 지도가 열렸다.
#    🚫 메인에서는 하지 않는다 (메인 슬롯이 원본이다). 악몽의섬 슬롯은 건드리지 않는다.
RASTA_ALIGN_ON = True
_MAIN_CACHE = {"v": None}


def is_main_pc():
    """이 컴퓨터가 메인인가 (`local_config.json` 의 `is_main`). 못 읽으면 False."""
    if _MAIN_CACHE["v"] is None:
        v = False
        try:
            with open(os.path.join(BASE, "local_config.json"), encoding="utf-8-sig") as f:
                v = bool((json.load(f) or {}).get("is_main"))
        except Exception:
            v = False
        _MAIN_CACHE["v"] = v
    return _MAIN_CACHE["v"]


def preset_ship_load():
    """배포판을 읽는다 (파일 시각이 바뀔 때만 다시). 없거나 깨졌으면 None."""
    try:
        mt = os.path.getmtime(PRESET_SHIP_FILE)
    except Exception:
        return None
    if _SHIP_CACHE["mt"] != mt:
        d = None
        try:
            with open(PRESET_SHIP_FILE, encoding="utf-8-sig") as f:
                d = json.load(f)
            if not (isinstance(d, dict) and isinstance(d.get("floors"), dict)
                    and d.get("key")):
                d = None
        except Exception:
            d = None
        _SHIP_CACHE["mt"] = mt
        _SHIP_CACHE["d"] = d
    return _SHIP_CACHE["d"]


def preset_ship_build(key, presets, rects):
    """메인 프리셋 → 배포판 dict. 못 만들면 (None, 이유).

    층(악몽의섬·라스타바드·해적섬)마다 **그 층의 첫 프리셋**에서 칸6·27~34 를 떠온다.
    🧭 녹화의 마우스 좌표는 **찍힌 클라 창 안 상대좌표**로 바꾼다 (`evrel` = 그 창 크기).
       좌표 칸(`mov`)에는 기준 창 크기(`bw`/`bh`)를 같이 적는다."""
    if not rects:
        return None, u"리니지M 창 16개를 못 찾았다"
    floors = {}
    for pr in (presets or []):
        fl = (pr.get("floor") or "").strip()
        if not fl or fl in floors:
            continue
        its = pr.get("items") or {}
        out = {}
        for j in PRESET_SHIP_CELLS:
            it = its.get(str(j))
            if not it:
                continue
            act = it.get("act")
            if act == "rec":
                ev = [list(e) for e in (it.get("ev") or [])]
                if it.get("evrel"):
                    out[str(j)] = {"act": "rec", "ev": ev, "evrel": list(it["evrel"])}
                    continue
                m0 = next((e for e in ev if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm")), None)
                r = None
                if m0 is not None:
                    r = next((q for q in rects if q[0] <= int(m0[2]) < q[2]
                              and q[1] <= int(m0[3]) < q[3]), None)
                    if r is None:
                        return None, u"'%s %s' 칸%d 녹화가 어느 클라 것인지 모른다" % (
                            fl, pr.get("name"), j + 1)
                    for e in ev:
                        if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm"):
                            e[2] = int(e[2]) - r[0]
                            e[3] = int(e[3]) - r[1]
                _w = (r[2] - r[0]) if r else (rects[0][2] - rects[0][0])
                _h = (r[3] - r[1]) if r else (rects[0][3] - rects[0][1])
                out[str(j)] = {"act": "rec", "ev": ev, "evrel": [int(_w), int(_h)]}
            elif act in RASTA_MODES:
                o = {"act": act, "pick": it.get("pick") or "top"}
                if it.get("off"):
                    o["off"] = list(it["off"])
                if act == CARD_MODE and (it.get("card") or "").strip():
                    o["card"] = it["card"].strip()
                out[str(j)] = o
            elif act == "del":
                out[str(j)] = {"act": "del"}
            else:
                if pr.get("abs"):
                    return None, u"'%s %s' 는 절대좌표 프리셋이라 못 옮긴다" % (fl, pr.get("name"))
                _si = max(0, int(pr.get("src", 1)) - 1)
                _r = rects[_si] if _si < len(rects) else rects[0]
                out[str(j)] = {"act": "mov", "rel": list(it.get("rel") or [0, 0]),
                               "bw": int(it.get("bw") or pr.get("bw") or (_r[2] - _r[0])),
                               "bh": int(it.get("bh") or pr.get("bh") or (_r[3] - _r[1]))}
        if out:
            floors[fl] = out
    if not floors:
        return None, u"떠올 칸이 없다"
    return {"key": key, "cells": list(PRESET_SHIP_CELLS), "floors": floors}, ""


def preset_ship_write(d):
    """배포판을 쓴다 — 내용이 같으면 안 쓴다. 저장소 폴더(Moon-AI)가 있으면 거기도.
    (메인에서 🔄 를 누르면 저장소 것이 바탕화면을 덮으므로 둘을 같이 맞춘다.)"""
    body = dict(d)
    wrote = []
    for p in (PRESET_SHIP_FILE,
              os.path.join(BASE, "Moon-AI", "click_templates", "rasta_preset.json")):
        try:
            if not os.path.isdir(os.path.dirname(p)):
                continue
            old = None
            try:
                with open(p, encoding="utf-8-sig") as f:
                    old = json.load(f)
            except Exception:
                old = None
            if isinstance(old, dict) and {k: v for k, v in old.items() if k != "ver"} == \
                    {k: v for k, v in body.items() if k != "ver"}:
                continue
            body["ver"] = time.strftime("%Y%m%d_%H%M%S")
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(body, f, ensure_ascii=False, indent=1)
            os.replace(tmp, p)
            wrote.append(p)
        except Exception:
            pass
    return wrote
# 좌표 **대신 먼저** 처리하는 모드 (지금은 그림 자리가 전부 여기에 든다)
RASTA_FIRST = RASTA_MODES      # 전부 좌표 **대신** 처리한다

RASTA_MATCH   = 0.60   # 그림 기준 (칸마다 `rasta_<번호>_thr.json` 으로 덮어쓸 수 있다)
RASTA_TRIES   = 3      # 못 찾으면 몇 번까지 다시 보나
RASTA_GAP     = (0.9, 1.4)   # 다시 볼 때까지
RASTA_AFTER   = (0.45, 0.80)  # 그림을 누른 뒤 화면이 바뀌기를 기다리는 시간
# 👁 **'확인만' 은 보일 때까지 기다린다** (2026-11-14).
#    칸33(입구) 을 누른 뒤 캐릭터가 **걸어 들어가는 데 10초쯤** 걸린다. 예전에는 그
#    기다림이 **슬롯의 간격(gap_list)** 에만 있어서, 슬롯을 붙여넣거나 프리셋을 새로
#    걸면 사라졌다 → 도착하기 전에 3번 보고 '못 찾음' 으로 끝났다.
#    확인만은 **아무것도 누르지 않으므로** 오래 봐도 안전하다. 보이면 즉시 넘어간다.
RASTA_SEE_MAX = 25.0
# 🅰 **라스타바드의 마지막 [AUTO]** — 슬롯에 그 칸 좌표가 없으면 이 자리를 누른다 (2026-11-14).
#    사용자: *"라바로 해놨을 때 라바로 하면 라바에 들어가서 **아무것도 안 해버리고**"*
#    🔎 프리셋(칸27~34)에는 **오토 칸(35)이 없다.** 그 좌표는 슬롯에만 있었는데
#       슬롯을 악몽의섬 것으로 붙여넣으면서 16슬롯 전부 사라졌다 → 지하 통제실까지
#       들어가도 **오토를 안 눌러 서 있기만** 했다.
#    📏 자리 = 창 안 (423,229) @546x307 — 악몽의섬 칸28(오토)와 같은 HUD 버튼이다
#       (2026-11-07 지하 통제실 화면 `p04_auto.png` 로 확인 · 16슬롯 칸28 이 전부 이 자리).
#    🚫 **라스타바드 슬롯에서만**, 그 칸에 좌표·방향·녹화·그림이 **없을 때만** 쓴다.
#       슬롯에 좌표를 적어 넣지 않는다 — 적어두면 악몽의섬으로 바꿨을 때 오토를
#       **한 번 더 눌러 꺼버린다** (오토는 토글이다).
#    🚫 앞 칸(👁 지하 통제실 확인)을 통과해야만 여기까지 온다 — 못 보면 슬롯이 멈춘다.
RASTA_AUTO_CELL = 35
# 🗡 **라스타바드는 두 버전이다** (2026-11-14 사용자: *"끝까지 가서 오토를 누르는 것과
#    첫번째 포털만 한번 해서 오토 누르는 거 두가지 버전으로 … 고를 수 있게"*).
#      끝까지      칸28·29(첫 포털) → 칸30~33 → 👁 지하 통제실 → AUTO      (기본)
#      첫 포털만   칸28·29(첫 포털) → 👁 **지하 결투장** → AUTO
#    슬롯마다 `slot["rasta_to"] = 1` 이면 '첫 포털만' 이다 ([🃏] 메뉴에서 고른다).
#    🚫 클로드가 어느 캐릭이 어느 버전인지 정하지 않는다.
RASTA_SHORT_SKIP = (30, 33)   # '첫 포털만' 이면 이 칸들은 건너뛴다 (1부터 · 녹화도 안 튼다)
RASTA_SHORT_SEE  = 34         # 이 칸의 👁 는 지하 통제실 대신 '지하 결투장' 을 본다
RASTA_DUEL_IMG   = 36         # click_templates/rasta_36.png = '지하 결투장' 이름
#    📏 2026-11-14 실측(#04·#12 · 이틀치 화면): 지하 결투장 0.974~0.988 ·
#       지하 통제실 0.59~0.60 · 그 밖 ≤0.49 → 기준 0.78 (rasta_36_thr.json)
# 🧭 **녹화 — '확인 클릭 → 방향키' 는 도착한 것을 보고 방향키를 시작한다** (2026-11-14).
#    칸27 녹화 = [확인] 클릭(이동) 0.55초 뒤부터 A·W·D·W. 그런데 이동(로딩)이 그보다
#    오래 걸리면 **앞쪽 방향키가 통째로 먹힌다** → 포털에서 164px 떨어진 곳에 서서
#    포털이 왼쪽 퀘스트 판 뒤에 가려졌다 (11:13 #04 — 칸28 '포털이 없다' 0.47).
#    → 미니맵이 **바뀌고 멈춘 것**을 본 뒤에 방향키를 시작한다 (키 사이 간격은 그대로).
#    📏 미니맵 칸은 서 있으면 연속 차이 **0.00**, 자리가 바뀌면 **32~45** (실측).
#    🚫 고정 대기로 바꾸지 말 것 — 로딩 시간은 그때그때 다르다.
REC_SETTLE_ON     = True
REC_SETTLE_BOX    = (458 / 546.0, 78 / 307.0, 530 / 546.0, 118 / 307.0)   # 미니맵
REC_HUD_BOX       = (30 / 546.0, 14 / 307.0, 145 / 546.0, 32 / 307.0)     # HP 막대
REC_HUD_RED       = 30       # HP 막대의 빨간 점이 이만큼 있으면 'HUD 가 보인다'
#    📏 게임 화면 147~347 · 확인창이 떠 어두울 때 0 (로딩 화면에도 HUD 가 없다)
REC_SETTLE_DIFF   = 6.0      # 미니맵이 이만큼 다르면 '자리가 바뀌었다'
REC_SETTLE_SAME   = 1.0      # 연속 두 장이 이 안이면 '멈췄다'
REC_SETTLE_CHANGE = 3.5      # 바뀌기를 이만큼 기다린다 (안 바뀌면 그대로 진행)
REC_SETTLE_MAX    = 10.0     # 다 합쳐 이만큼까지만
REC_SETTLE_POLL   = (0.12, 0.18)
REC_SETTLE_AFTER  = (0.35, 0.60)   # 멈춘 것을 본 뒤 방향키까지
# 🚶 **그림을 못 찾으면 살짝 걸어가 다시 본다** — `rasta_NN_meta.json` 의
#    `"nudge": [방향, 최소초, 최대초, 횟수]`.
#    칸33(지하 통제실 입구 마름모): 도착 자리에 따라 마름모가 **버프 아이콘 줄 뒤**
#    (창 안 y≈43)에 가려 0.43~0.45 로 못 봤다 (11:17 #04). 위(북)로 조금 걸으면
#    화면에서 아래로 내려와 보인다.
RASTA_NUDGE_GAP   = (0.45, 0.75)   # 걸은 뒤 다시 보기까지
RASTA_AUTO_REL  = (423, 229)
RASTA_AUTO_BASE = (546, 307)

# ⌨ **'앞으로 이동' 은 새로 만들지 않는다** — 섬 실행기에 이미 있는 **방향 기능**을 쓴다.
#    `_hold_arrow` 가 **WASD 스캔코드를 SendInput** 으로 꾹 누른다 (대각선도 두 키 동시).
#    사용자가 알려준 `wd` = **↗** 가 정확히 그것이다.
#    ⚠ `pyautogui` 로 키를 보내는 길을 새로 만들지 말 것 — 이 게임은 DirectInput 이라
#      스캔코드가 아니면 씹힌다 (아이템등록에서 이미 데인 교훈).



# ╔══════════════════════════════════════════════════════════════════════════╗
# ║ 💧 '체력 회복제가 0개 남았습니다' → 그 슬롯만 다시 한 번 (2026-10-13)      ║
# ╚══════════════════════════════════════════════════════════════════════════╝
# 물약이 0개면 그 슬롯은 **사실 실패한 것**이다 (물약 칸이 씹혔다) → 다시 돌린다.
POTION0_MATCH = 0.70           # 기본 기준 (칸마다 `potion0_thr.json` 으로 조절)
POTION0_WAIT  = (25.0, 40.0)   # 실행이 끝난 뒤 문구가 뜰 때까지 기다리는 시간(초)
POTION0_TRIES = 3              # 그 사이 몇 번 나눠 볼까
POTION0_GAP   = (6.0, 10.0)    # 다시 보기 간격(초)
POTION0_MAX   = 1              # 🚫 슬롯당 다시 돌리는 횟수 — 무한 고리 방지


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║ 🏢 오만의탑 — 정화 Ⅱ·Ⅲ 을 그림으로 보고 고른다 (2026-10-15)              ║
# ╚══════════════════════════════════════════════════════════════════════════╝
OMANST_KEY      = "수금_오만의탑"
OMANST_PICK_IDX = 23            # 클릭24 자리(0부터 세서 23)에서 고른다
OMANST_WANT     = (2, 3)        # 기본 우선순위 (슬롯마다 바꿀 수 있다)
# 🎚 슬롯마다 고를 수 있는 우선순위 (2026-10-15 사용자: "어떤 건 Ⅱ가 우선이고
#    어떤 건 Ⅲ이 우선이고 그러거든. 이걸 선택하게 해줄 수 있어?")
#    앞에 올수록 먼저 고른다. 빈 목록 = 숫자를 안 보고 정화면 바로 고른다.
OMANST_PREFS = [
    ("정화 Ⅱ>Ⅲ",     [2, 3]),
    ("정화 Ⅲ>Ⅱ",     [3, 2]),
    ("정화 Ⅱ만",      [2]),
    ("정화 Ⅲ만",      [3]),
    ("정화 Ⅰ>Ⅱ>Ⅲ",   [1, 2, 3]),
    ("정화 Ⅲ>Ⅱ>Ⅰ",   [3, 2, 1]),
    ("아무거나",       []),
]
OMANST_PREF_NAMES = [n for n, _ in OMANST_PREFS]


def omanst_pref_of(slot):
    """그 슬롯이 고른 우선순위 (숫자 목록). 안 정했으면 기본 Ⅱ>Ⅲ."""
    v = (slot or {}).get("omanst_pref")
    if isinstance(v, list):
        return [int(x) for x in v if str(x).isdigit()]
    return list(OMANST_WANT)


def omanst_pref_name(slot):
    """그 슬롯의 우선순위를 목록에 보이는 이름으로."""
    cur = omanst_pref_of(slot)
    for n, v in OMANST_PREFS:
        if v == cur:
            return n
    return OMANST_PREF_NAMES[0]
# 🔄 **처음 한 번 보고 + 새로고침 3번** = 모두 네 번 본다 (2026-10-15 사용자:
#    "새로고침 세 번 하고 안 되면 무조건 정화에서만 선택").
#    게임이 주는 새로고침이 3번(버튼에 (3) 으로 표시)이라 그걸 다 쓴다.
#    ⚠ 예전엔 3 이라 **새로고침을 두 번밖에 안 썼다.**
OMANST_TRIES    = 4             # 보는 횟수 (= 새로고침 3번 + 처음 1번)
# 🏢 **판마다 무엇을 고르나** — 2026-11-04 사용자 지시 (이것이 약속이다):
#   1판  **무조건 새로고침** (보지도 않고 넘긴다)
#   2판  **Ⅱ 만** 고른다            (1순위)
#   3판  **Ⅰ·Ⅱ·Ⅲ** 아무거나        (2순위 Ⅰ · 3순위 Ⅲ — 셋 중 뭐든 받는다)
#   4판  **뭐가 나오든** 고른다      (Ⅳ·Ⅴ 여도)
#   무료 새로고침이 **세 번**이라 딱 맞는다.
#   🚫 **다야로는 절대 새로고침하지 않는다** — 아데나가 아니면 지금 것을 고른다.
#   🚫 1판에서 고르게 바꾸지 말 것 — 사용자: *"무조건 1번은 하고"*.
OMANST_PLAN = (None, (2,), (1, 2, 3), "any")
OMANST_MATCH    = 0.85          # '정화' 글자 일치 기준
# 🚨 **정화·정복·생존 세 장을 겨룬다** (2026-10-22 사고 — 정복Ⅱ 를 눌렀다)
#   옛 그림은 **12x12** 로 너무 작아 세 줄에 전부 걸렸다 (실측 #09:
#   정복 0.776 · 생존 0.713 · 정화 0.703 → **1등이 정복**이라 정복을 눌렀다).
#   이제 '정복'·'생존' 도 그림으로 두고 **정화가 1등일 때만** 고른다.
#   실측(#01, 아무것도 선택 안 된 평소 화면 · 새 16x14 그림):
#     정복 줄  정복 1.000 > 생존 0.722 > 정화 0.718
#     생존 줄  생존 1.000 > 정화 0.731 > 정복 0.722
#     정화 줄  **정화 1.000** > 정복 0.750 > 생존 0.646   → 1.33배
#   ⚠ 이미 한 줄이 선택돼 밝기가 다른 화면에서는 0.781 vs 0.769 = 1.02배 →
#     배수에 걸려 1~3판에서는 넘어간다. **마지막 판에는 그래도 누른다**
#     (`force` — 사용자 2026-10-22: "아무것도 누르지 않고 넘어가는 건 없어").
OMANST_RATIO    = 1.15          # 정화가 정복·생존보다 이 배수 이상이어야 고른다
# 실측 자리 (창 491×276 기준 비율) — 창 크기가 달라도 맞는다
OMANST_PANEL  = (240 / 491, 65 / 276, 170 / 491, 90 / 276)   # 퀘스트 세 줄이 있는 곳
OMANST_REFRESH = (304 / 491, 184 / 276)                       # 새로고침 버튼 가운데
# 💰 새로고침 값 옆 **동전 아이콘** 자리 — 아데나인지 확인하는 데 쓴다.
#    사용자 2026-10-15: "**다야는 절대 쓰지 말고.**"
#    실측: 아데나 동전은 금색이라 **R-B ≈ +66** (세 화면 모두). 다야는 파란색이라 갈린다.
OMANST_COIN    = (277 / 491, 178 / 276, 14 / 491, 12 / 276)
OMANST_COIN_RB = 10            # R-B 가 이보다 작으면 아데나가 아니다 → 안 누른다
# 💎 칸 안에 **파란 픽셀(B>R)** 이 이만큼 있으면 다야다 (실측 다야 39 · 아데나 0)
OMANST_COIN_BLUE = 10
# 🔢 **숫자 견본** — `click_templates/omanst_dig1.png` … `dig5.png` (22x14).
#    🚫 막대 개수로는 못 가린다 (2026-11-04 실측): Ⅲ 는 막대가 **붙고**,
#       Ⅴ 는 두 획이 **갈라져** 막대 2개로 보인다. 폭도 둘 다 13px 로 같다.
#    → 견본과 겨뤄 **1등이 2등보다 뚜렷할 때만** 인정한다.
OMANST_DIG_MATCH = 0.55       # 1등이 이보다 높아야
OMANST_DIG_RATIO = 1.06       # 그리고 2등의 이 배수 이상이어야


def omanst_dig_path(n):
    """숫자 견본 파일 경로."""
    return os.path.join(BASE, "click_templates", "omanst_dig%d.png" % n)


def omanst_dig_read(band):
    """🔢 숫자 띠를 **견본과 겨뤄** 읽는다 → (숫자, 점수, 배수).

    견본이 두 장 미만이면 `(0, 0, 0)` — 부르는 쪽이 옛 방식으로 내려간다.
    못 가리면 `0` (= 못 읽음) → 새로고침으로 넘어간다."""
    import cv2 as _cv
    import numpy as _np
    got = []
    for v in (1, 2, 3, 4, 5):
        p = omanst_dig_path(v)
        if not os.path.exists(p):
            continue
        try:
            t = _cv.imdecode(_np.fromfile(p, _np.uint8), _cv.IMREAD_GRAYSCALE)
            if t is None or band.shape[0] < t.shape[0] or band.shape[1] < t.shape[1]:
                continue
            r = _cv.matchTemplate(band, t, _cv.TM_CCOEFF_NORMED)
            got.append((float(r.max()), v))
        except Exception:
            pass
    if len(got) < 2:
        return 0, 0.0, 0.0
    got.sort(reverse=True)
    sc1, v1 = got[0]
    sc2 = got[1][0]
    ratio = sc1 / max(1e-6, abs(sc2)) if sc2 > 0 else 9.9
    if sc1 < OMANST_DIG_MATCH or ratio < OMANST_DIG_RATIO:
        return 0, sc1, ratio
    return v1, sc1, ratio
# ⚠ 30 이었는데 **실측 아데나가 +21~+25** 라 새로고침이 거의 항상 막혔다
#   (기록 10-15: `⚠ 새로고침이 아데나가 아니다 (동전 R-B +21/+24/+25)`).
#   다야는 파란 동전이라 R-B 가 **음수**다 → 10 이면 아데나는 통과하고 다야는 막힌다.
#   🚫 **다시 30 으로 올리지 말 것** — 올리면 새로고침을 못 해 Ⅰ·Ⅳ·Ⅴ 를 그냥 고른다.
OMANST_WIDE   = 3               # 덩어리 폭이 이보다 넓으면 V 가 섞인 것 (Ⅳ·Ⅴ)
OMANST_INK    = 3               # 세로로 이만큼 안 찬 열은 **잡음**으로 버린다
# 📏 실측 2026-10-22 — 진짜 숫자 막대는 **6픽셀**, 위아래 줄에서 번진 잡음은 **1픽셀**.
#   그림을 12x12 → 16x14 로 키우면서 밴드 세로가 늘어나 잡음이 섞였고,
#   **정화Ⅰ 을 '5' 로** 세었다. 1~2픽셀을 버리면 그 전처럼 깨끗해진다.
#   🚫 **6 이상으로 올리지 말 것** — 진짜 막대(6)까지 버린다.

# 🏢 **어느 퀘스트를 고를 것인가** — `jh` 정화 · `sj` 생존 · `jb` 정복
#   화면에 세 줄이 뜨고 그 중 하나만 고른다. 세 글자가 서로 닮아서
#   **반드시 세 장을 겨뤄야** 한다 (한 장만 대면 엉뚱한 줄을 고른다 — 2026-10-22 사고).
#   종류를 바꾸려면 이 한 줄만 고치면 된다. 그림 세 장은 이미 다 있다.
OMANST_KIND   = "jh"
OMANST_NAMES  = {"jh": "정화", "jb": "정복", "sj": "생존"}
OMANST_LOOSE  = 0.70            # **마지막 판** 기준 (겨루기 배수는 1.0 로 푼다)
OMANST_NUM_SPAN  = 40         # 숫자 띠 밝기 폭이 이보다 좁으면 안 읽는다
# 🚨 **어두운 줄에서는 숫자를 믿지 않는다** (2026-11-04 사고 — Ⅴ 를 Ⅱ 로 읽어
#    새로고침이 남았는데 골랐다). 실측: 아무것도 안 고른 **밝은 줄 0.98~1.00** ·
#    이미 한 줄이 선택된 **어두운 줄 0.69~0.79**.
#    🚨 **이 관문은 뺐다** (2026-11-04 실측) — 사용자가 띄워준 **정상 화면**
#       (아무것도 선택 안 된 1층 퀘스트 창)이 **0.688** 이었다. 0.85 로 막으면
#       정상 화면까지 '못 읽음' 이 되어 Ⅱ·Ⅲ 우선이 통째로 무효가 된다.
#       CLAUDE.md 의 "평소 1.00" 은 그림을 자른 그 화면에서만 나오는 값이었다.
#       → Ⅴ 오독은 **다른 방법**으로 막는다 (아래 새로고침 대기 + 숫자 판정).
OMANST_NUM_MIN_SC = 0.85      # (쓰지 않는다 — 아래 실측 참조)
# 🔄 새로고침을 누른 뒤 **화면이 실제로 바뀔 때까지** 기다린다 (고정 대기 ✘ —
#    2초만 쉬고 넘어가 **같은 화면을 다시 읽는** 사고가 났다).
OMANST_WAIT_MAX  = 3.0        # 최대 이만큼 기다린다
#    ⏱ 2026-11-04 사용자: *"시간을 좀 빠르게 당겨줘"* — 9초는 슬롯당 20초를
#       버린다(16슬롯이면 5분). 변화를 **못 봐도 3초 뒤 넘어간다** —
#       '누르기 직전에 한 번 더 읽어 같은지 확인' 이 안전망이라 괜찮다.
OMANST_WAIT_TICK = 0.22       # 이 간격으로 다시 본다
# 🔄 **화면이 바뀌었나**는 새로고침 버튼 둘레 픽셀로 본다 — 누르면 남은 횟수
#    `(5)→(4)` 와 값 `100,000→200,000` 이 바뀐다.
#    🚫 '정화 점수가 밝아졌나' 로 보지 말 것 — 아무것도 선택 안 된 **정상 화면이
#       0.688** 이라(2026-11-04 실측) 영영 안 밝아진다.
#    📏 실측 2026-11-04 — 같은 화면 12회: **평균차이 0.000 · 큰변화 픽셀 0**
#       (잡음이 아예 없다). 숫자 한 덩어리가 바뀌면 평균 8.5 · 픽셀 396.
#       → 아주 민감하게 둬도 **오판이 없다.** 둘 중 하나만 넘으면 바뀐 것으로 본다.
OMANST_REF_DIFF  = 0.5        # 평균 픽셀 차이
OMANST_REF_PIX   = 30         # 또는 '30 이상 바뀐 픽셀' 개수


def _ref_band(big):
    """🔄 새로고침 버튼 둘레(횟수·값 글자가 있는 자리)를 떠낸다."""
    h, w = big.shape[0], big.shape[1]
    cx = int(w * OMANST_REFRESH[0])
    cy = int(h * OMANST_REFRESH[1])
    return big[max(0, cy - 12):cy + 12, max(0, cx - 65):cx + 65].astype(float)
OMANST_NUM_CUT   = 0.45       # 어두운 줄에서 쓰는 적응형 기준 (min + 폭×이값)
OMANST_ROW_BAND  = 13 / 276   # 📏 **세 번째 줄 띠** 반폭 (창 높이 비율)
OMANST_ROW_OFF   = 6          # _take 가 글자 좌상단 +6 을 누른다 (그만큼 되돌린다)
OMANST_FLOOR  = 0.55            # **무조건 고를 때**의 바닥 — 이것도 못 넘으면 창이 안 뜬 것
# 📏 실측 2026-11-04 — 퀘스트 창 **없음 0.430** · **있음 0.603~0.688**.
#    🚫 0.62 로 두면 **5층 화면(0.603)을 못 읽는다** — 사용자가 띄워준 화면에
#       분명히 '오만의 탑 5층 정화 Ⅰ' 이 있는데 '퀘스트 창이 안 뜬 것 같다' 가 떴다.
# 📏 실측 2026-10-22 (16클라) — 퀘스트 창이 **없는** 화면 0.469~0.520 ·
#   창이 **있으면** 0.73(이미 한 줄 선택됨)~1.00(평소) → 0.62 면 양쪽 여유 0.10.
#   🚫 바닥을 없애지 말 것 — 퀘스트 창이 안 떴을 때 엉뚱한 곳을 누른다.


def omanst_img_path(which="jh"):
    """퀘스트 종류 글자 그림 — `jh` 정화 · `jb` 정복 · `sj` 생존.

    **정화만 보면 안 된다** — 세 줄 글자가 서로 0.7 대까지 닮아서, 정화가 없을 때
    정복을 정화로 착각한다 (2026-10-22 사고). 세 장을 겨뤄 1등을 가린다."""
    return os.path.join(IMG_DIR, "omanst_%s.png" % which)


def _row_only(res, band):
    """세 번째 줄 띠 **밖을 버린다** — 그 밖에서는 절대 고르지 않는다."""
    import numpy as np
    m = np.full(res.shape, -1.0, np.float32)
    m[band[0]:band[1], :] = res[band[0]:band[1], :]
    return m


def omanst_read(big, kind=None, loose=False, force=False, row_y=None):
    """퀘스트 화면에서 **원하는 종류 줄의 자리와 로마숫자**를 읽는다.

    돌려주는 값: `(창안 x, 창안 y, 숫자, 점수)` — 못 읽으면 `(None, None, 0, 0.0)`.
    숫자는 Ⅰ~Ⅲ 이면 1~3, **Ⅳ·Ⅴ 처럼 V 가 섞이면 9**.

    · `kind`  원하는 종류 (`OMANST_KIND` 기본) — `jh` 정화 · `sj` 생존 · `jb` 정복
    · `loose` **마지막 판** — 기준을 `OMANST_LOOSE` 로 낮추고 겨루기 배수를 1.0 으로
      (그 종류가 **1등이기만 하면** 고른다)
    · `force` **무조건** — 겨루기를 안 본다. 바닥(`OMANST_FLOOR`)만 넘으면 그 종류
      그림의 **최고점 자리**를 돌려준다.
      사용자 2026-10-22: *"마지막에 새로고침을 다 했어도 안 되면 그냥 선택하라고.
      **아무것도 누르지 않고 넘어가는 건 없어.**"*

    그 종류 글자를 그림으로 찾고 **그 오른쪽 잉크 덩어리**만 세어 로마숫자를 읽는다 —
    숫자 견본이 없어도 되고, 줄 위치가 흔들려도 따라간다."""
    kind = kind or OMANST_KIND
    q = omanst_img_path(kind)
    if not os.path.exists(q) or big is None:
        return None, None, 0, 0.0
    try:
        import cv2, numpy as np
        h, w = big.shape[0], big.shape[1]
        px, py = int(w * OMANST_PANEL[0]), int(h * OMANST_PANEL[1])
        pw, ph = int(w * OMANST_PANEL[2]), int(h * OMANST_PANEL[3])
        panel = big[py:py + ph, px:px + pw]
        tpl = cv2.imdecode(np.fromfile(q, np.uint8), cv2.IMREAD_COLOR)
        if tpl is None or panel.shape[0] < tpl.shape[0] or panel.shape[1] < tpl.shape[1]:
            return None, None, 0, 0.0
        res = cv2.matchTemplate(panel, tpl, cv2.TM_CCOEFF_NORMED)
        # 📏 **세 번째 줄 띠만 본다** (2026-10-29 사용자 지시).
        #   정화는 **항상 위에서 세 번째**다. 등록된 클릭24 자리가 그 줄이고
        #   16슬롯 전부 **창안 (298,143)** 으로 같다(실측).
        #   띠 밖을 아예 버리므로 **겨루기도 force 도 다른 줄로 갈 수 없다.**
        #   🚫 이 띠를 없애지 말 것 — 없애면 다시 다른 줄·다른 층을 누른다.
        # 🏆 **띠 안에서는 겨루기를 하지 않는다** (2026-10-29 실측).
        #   세 번째 줄은 **항상 정화**라 종류를 가릴 이유가 없고, 가리려 하면
        #   오히려 틀린다 — 선택된 줄은 밝아서 정복 글자가 정화 템플릿에
        #   0.78~0.84 로 끌린다(#06·#09 실측). 바닥(OMANST_FLOOR)만 본다.
        _band = None
        if row_y is not None:
            _b = max(4, int(h * OMANST_ROW_BAND))
            _ty = int(row_y) - OMANST_ROW_OFF - py        # 패널 안 글자 좌상단 y
            _band = (max(0, _ty - _b), min(res.shape[0], _ty + _b + 1))
            if _band[0] >= _band[1]:
                return None, None, 0, 0.0
            res = _row_only(res, _band)
        best = float(res.max())
        if force or _band is not None:
            # 🎯 **무조건 고른다** — 겨루기를 안 본다. 바닥만 넘으면 1등 자리.
            #   📏 실측 2026-10-22: 퀘스트 창이 **없는** 16클라 0.469~0.520 ·
            #      창이 **있으면** 0.73~1.00 → 바닥 0.62 면 양쪽 여유 0.10.
            #   🚫 바닥을 없애지 말 것 — 퀘스트 창이 안 떴을 때 엉뚱한 곳을 누른다.
            if best < OMANST_FLOOR:
                return None, None, 0, best
            _loc = np.unravel_index(res.argmax(), res.shape)
        else:
            # 🏆 **세 장을 겨룬다** — 그 종류가 1등일 때만 인정한다 (2026-10-22 사고).
            #   글자가 서로 닮아서 한 장만 대면, 그 글자가 없을 때 **가장 닮은 다른
            #   글자를 고른다** (실측 #09: 정화 그림이 정복 줄에서 1등이었다).
            thr = OMANST_LOOSE if loose else OMANST_MATCH
            ratio = 1.0 if loose else OMANST_RATIO
            other = None
            for k2 in ("jh", "jb", "sj"):
                if k2 == kind:
                    continue
                p2 = omanst_img_path(k2)
                if not os.path.exists(p2):
                    continue
                t2 = cv2.imdecode(np.fromfile(p2, np.uint8), cv2.IMREAD_COLOR)
                if (t2 is None or panel.shape[0] < t2.shape[0]
                        or panel.shape[1] < t2.shape[1]):
                    continue
                r2 = cv2.matchTemplate(panel, t2, cv2.TM_CCOEFF_NORMED)
                if r2.shape != res.shape:
                    continue
                if _band is not None:
                    r2 = _row_only(r2, _band)   # ⚠ 겨루기 상대도 **같은 띠**로 잘라야 맞다
                other = r2 if other is None else np.maximum(other, r2)
            if other is None:
                # 다른 두 장이 없는 컴퓨터 — 예전처럼 한 장만 본다
                if best < thr:
                    return None, None, 0, best
                _loc = np.unravel_index(res.argmax(), res.shape)
            else:
                ok = (res >= thr) & (res >= other * ratio)
                if not bool(ok.any()):
                    return None, None, 0, best
                rr = np.where(ok, res, -1.0)
                _loc = np.unravel_index(rr.argmax(), rr.shape)
        jx, jy = int(_loc[1]) + px, int(_loc[0]) + py
        sc = float(res[_loc[0], _loc[1]])
        # 🔢 글자 오른쪽의 잉크 덩어리를 센다
        g = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)
        band = g[jy:jy + tpl.shape[0], jx + tpl.shape[1]:jx + tpl.shape[1] + 22]

        def _runs(thr):
            c2 = (band > thr).sum(axis=0)
            c2 = np.where(c2 >= OMANST_INK, c2, 0)    # 1~2픽셀 잡음은 버린다
            out, st2 = [], None
            for i2, v2 in enumerate(c2):
                if v2 and st2 is None:
                    st2 = i2
                elif not v2 and st2 is not None:
                    out.append((st2, i2)); st2 = None
            if st2 is not None:
                out.append((st2, len(c2)))
            return out

        # 🔢 **견본 겨루기를 먼저** (막대 세기는 견본이 없을 때만)
        _dv, _ds, _dr = omanst_dig_read(band)
        if _ds > 0:                       # 견본이 두 장 이상 있다
            return jx, jy, _dv, sc
        runs = _runs(120)
        if not runs:
            # 🔢 **선택 안 된 줄은 글자가 어두워 120 을 못 넘는다** (2026-10-29).
            #   그 띠 안의 밝기 폭으로 기준을 잡아 한 번 더 본다.
            #   ⚠ 폭이 좁으면(창이 안 떴거나 캄캄) 읽지 않는다 — 잡음을 세게 된다.
            try:
                _mn, _mx = int(band.min()), int(band.max())
            except Exception:
                _mn = _mx = 0
            if _mx - _mn >= OMANST_NUM_SPAN:
                runs = _runs(_mn + (_mx - _mn) * OMANST_NUM_CUT)
        # 🚨 **어두운 줄에서는 숫자를 믿지 않는다** (2026-11-04 사고).
        #    이미 한 줄이 선택돼 있으면 글자가 어두워 `Ⅴ` 의 기울어진 두 획이
        #    끊겨 **`Ⅱ` 와 똑같이 좁은 막대 둘**로 보인다 (2026-10-29 실측).
        #    → 0 으로 돌려주면 `want` 가 False 가 되어 **새로고침으로 넘어가고**,
        #      새로고침하면 밝아져서 다음 판에 제대로 읽는다.
        #    🚫 이 관문을 없애지 말 것 — 없애면 고르면 안 되는 Ⅴ·Ⅳ 를 고른다.
        if not runs:
            return jx, jy, 0, sc
        if any((r[1] - r[0]) >= OMANST_WIDE for r in runs):
            return jx, jy, 9, sc            # V 가 섞였다 (Ⅳ·Ⅴ)
        return jx, jy, len(runs), sc        # 좁은 막대 개수 = Ⅰ·Ⅱ·Ⅲ
    except Exception:
        return None, None, 0, 0.0


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║ 🏢 오만의탑 **갈 층** — 칸23('퀘스트')이 누르는 층 목록 (2026-11-05)      ║
# ╚══════════════════════════════════════════════════════════════════════════╝
# 사용자 2026-11-05: *"왜 전부 5층만 선택을 하는거야? 층이 다 달라."*
#
# 🔎 원인 — **칸23 이 층을 고르는 자리**다 (슬롯 이름표도 '퀘스트').
#    프리셋은 멀쩡했다 — 층마다 **칸23 좌표만** 다르다. 그런데 16슬롯 중
#    **15개가 '5층' 프리셋**이라 전부 5층 줄을 눌렀다 (실측 11-05 08:07
#    `#10 (1383,569)` · `#12 (1384,1265)` → 둘 다 창안 (180,184) = 5층).
#
# 📏 층 목록은 **줄 간격이 일정한 고정 목록**이다 (프리셋 15개 실측 · 창 546x307):
#      3층 y229 · 5층 y184.0 · 6층 y162.0 · 7층 y138.7 · 8층 y116.3  (x≈184)
#    한 층 = **22.54px**, 직선에서 벗어난 값이 **0.6px 뿐** → 층 번호로 계산 가능.
#
# 그래서 슬롯마다 **드롭다운으로 층을 고르면** 칸23 을 그 줄로 누른다.
# 🚫 '안함' 이면 예전처럼 **등록된 칸23 좌표**를 누른다 — 안 쓰는 컴퓨터는 영향 0.
# 🚫 계산보다 **사용자가 프리셋에 직접 찍어둔 값이 먼저다** (`omanst_floor_rel`).
OMANST_FLOOR_IDX = 22          # 칸23 (0부터) — 층 목록을 누르는 자리
OMANST_FLOOR_W   = 546.0       # 재던 창 크기 (이 비율로 환산한다)
OMANST_FLOOR_H   = 307.0
OMANST_FLOOR_X   = 184.0       # 층 줄 가운데 x (창안)
OMANST_FLOOR_Y3  = 229.0       # 3층 y (창안)
OMANST_FLOOR_DY  = 22.54       # 한 층 올라갈 때마다 위로
OMANST_FLOOR_LIST = (0, 3, 4, 5, 6, 7, 8)   # 0 = 안함(등록된 좌표를 그대로)
# 🚨 **라벨과 어긋난 프리셋 값은 버린다** (2026-11-05 — 로컬 '7층 골라도 5층' 의 원인).
#    `_presets()` 가 저장된 프리셋을 **번호로만** 라벨에 맞추기 때문에, 개수가
#    달라진 적이 있으면 `7층` 라벨에 **5·6층 좌표**가 붙어 있을 수 있다.
#    줄 간격이 22.54px 이므로 **반 줄(11px)** 보다 더 어긋나면 그 값은 믿지 않고
#    직선식으로 계산한다. 메인은 전부 0.62px 안이라 그대로 쓰인다 (실측 15/15).
OMANST_FLOOR_TOL = 11.0


# 🏢🔎 **고르기 전에 '지금 골라진 층' 이 슬롯에 정한 층인지 본다** (2026-12-21 사용자: *"지배석 고르는데 어떤케릭이 각 층에
#    맞지않은것들을 고르는 문제가 있고"* · *"오만의탑 < 여기에 몇층 전부 지정해놧자나 그층에 맞게 고르면된다"*).
#    예전엔 칸23 에서 층 줄을 **좌표로만** 누르고 확인 없이 칸24(정화 고르기)로 갔다 — 층 클릭이 씹히면 원래 떠 있던 층의 정화를 골랐다.
#    📏 골라진 줄은 **오른쪽 테두리(창안 x 251~255)가 밝다** — 메인 `_omanst` 24장(5층 22 · 6층 2) 전부 맞음:
#       골라진 줄 103~145 · 나머지 줄 최고 44 (배수 2.34~3.27). 층 목록 10줄은 스크롤 없이 늘 같은 자리(3층 y229 · 한 층 22.54).
#    → 1등 ≥ `OMANST_HL_MIN` · 1등÷2등 ≥ `OMANST_HL_RATIO` 일 때만 '그 층' 으로 읽는다.
#    · 정한 층이면 그대로 고른다 · 다른 층이면 칸23(층 줄)을 **한 번 더** 누르고 다시 본다 · 그래도 다르면 **고르지 않는다**(그 슬롯은 수락 안 됨).
#    · 못 읽으면(창이 덜 떴다 등) 0.4~0.6초 간격으로 3번까지 보고, 그래도 모르면 예전처럼 고른다 (로컬에서 기능이 통째로 죽지 않게).
OMANST_FLOOR_CHECK = True
OMANST_HL_X     = (251, 256)
OMANST_HL_HALF  = 7
OMANST_HL_MIN   = 75.0
OMANST_HL_RATIO = 1.6
#    📏 화면 확인 — '퀘스트 선택' 글자(`omanst_qhead` 72x18 · 범위 (250,45)-(360,90)): 오만 24장 0.88↑ · 다른 화면 470장 최고 0.55.
#       (테두리 밝기만으로는 필드·가방 화면 85/463장이 '층' 으로 읽혔다 — 이 글자가 보일 때만 층을 읽는다)
OMANST_QHEAD     = "omanst_qhead"
OMANST_QHEAD_BOX = (250, 45, 360, 90)
OMANST_QHEAD_MATCH = 0.75


def omanst_floor_seen(big):
    """🏢🔎 층 목록에서 **지금 골라진 층** → (층 또는 None, 1등 밝기, 2등 밝기)."""
    try:
        import cv2, numpy as np
        if big is None:
            return None, 0.0, 0.0
        _qh = _box_score(big, OMANST_QHEAD, OMANST_QHEAD_BOX)
        if _qh is None or _qh < OMANST_QHEAD_MATCH:
            return None, 0.0, 0.0                  # 지배석 '퀘스트 선택' 화면이 아니다 (또는 그림 없음)
        b = big
        if b.shape[1] != int(OMANST_FLOOR_W) or b.shape[0] != int(OMANST_FLOOR_H):
            b = cv2.resize(b, (int(OMANST_FLOOR_W), int(OMANST_FLOOR_H)))
        g = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype("float32")
        x0, x1 = OMANST_HL_X
        v = []
        for f in range(1, 11):
            y = int(round(OMANST_FLOOR_Y3 - (f - 3) * OMANST_FLOOR_DY))
            v.append(float(g[max(0, y - OMANST_HL_HALF):y + OMANST_HL_HALF + 1, x0:x1].mean()))
        o = sorted(range(10), key=lambda i: -v[i])
        a, b2 = v[o[0]], v[o[1]]
        if a >= OMANST_HL_MIN and a / max(1.0, b2) >= OMANST_HL_RATIO:
            return o[0] + 1, a, b2
        return None, a, b2
    except Exception:
        return None, 0.0, 0.0


def omanst_floor_of(slot):
    """그 슬롯이 갈 층 (0 = 안함). 값, 어디서 읽었는지는 `omanst_floor_why`."""
    return omanst_floor_src(slot)[0]


def omanst_floor_src(slot):
    """(층, 어디서 읽었나). **이름에서도 읽는다** — 2026-11-05.

    🔎 로컬은 프리셋을 **예전에** 적용해둬서 `omanst_floor` 가 없다. 그런데
       `_apply_preset` 이 슬롯 **이름**에 `7층 주홍이 48%` 처럼 층을 적어둔다.
       그 이름은 **코드(`PRESET_LAYOUT`)의 라벨**에서 온 것이라 어느 컴퓨터든 같다.
       → 이름에서 읽으면 **로컬이 아무것도 안 눌러도** 바로 맞는 층을 누른다.
       (프리셋 번호가 밀려 저장된 좌표가 5층을 가리켜도 상관없다.)
    ⚠ 드롭다운으로 직접 고른 값(`omanst_floor`)이 **이름보다 먼저**다."""
    try:
        v = int((slot or {}).get("omanst_floor") or 0)
        if v in OMANST_FLOOR_LIST and v:
            return v, u"설정"
    except Exception:
        pass
    try:
        import re as _re
        m = _re.match(r"\s*(\d+)\s*층", str((slot or {}).get("name") or ""))
        if m:
            v = int(m.group(1))
            if v in OMANST_FLOOR_LIST and v:
                return v, u"슬롯 이름"
    except Exception:
        pass
    return 0, u""


def omanst_floor_name(n):
    """드롭다운에 보일 글자. ⚠ 숫자+'층' 모양을 지킬 것 — 저장할 때 숫자만 뽑는다."""
    return u"🏢 안함" if not n else u"🏢 %d층" % n


def omanst_floor_rel(floor, presets=None):
    """그 층 줄의 **창안 좌표** (x, y, 출처). 창 546x307 기준.

    되도록 **사용자가 프리셋에 직접 찍어둔 값**을 쓴다 (`_presets` 칸23 의 `rel`).
    같은 층 프리셋이 여럿이면 평균. 없는 층(4층)만 직선식으로 계산한다.
    🚫 '계산' 이 '사용자가 찍은 값' 을 이기게 바꾸지 말 것."""
    calc = OMANST_FLOOR_Y3 - (int(floor) - 3) * OMANST_FLOOR_DY
    xs, ys, drop = [], [], 0
    for p in (presets or []):
        try:
            if str((p or {}).get("floor") or "") != u"%d층" % int(floor):
                continue
            rel = (((p.get("items") or {}).get(str(OMANST_FLOOR_IDX)) or {}).get("rel"))
            if not (rel and len(rel) >= 2):
                continue
            if abs(float(rel[1]) - calc) > OMANST_FLOOR_TOL:
                drop += 1             # 🚨 라벨과 어긋난다 — 번호가 밀린 프리셋
                continue
            xs.append(float(rel[0]))
            ys.append(float(rel[1]))
        except Exception:
            pass
    if xs:
        return (sum(xs) / len(xs), sum(ys) / len(ys),
                u"프리셋 실측 %d개%s" % (len(xs),
                                        u" (어긋난 %d개 버림)" % drop if drop else u""))
    return (OMANST_FLOOR_X, calc,
            u"직선 계산" + (u" (프리셋 %d개가 라벨과 어긋나 버렸다)" % drop if drop else u""))


def omanst_floor_point(anchor, floor, presets=None):
    """그 클라 창에서 **그 층 줄**의 화면 좌표 (x, y, 설명). 못 구하면 (None, None, 이유).

    창 크기 비율로 환산하므로 창이 커지거나 작아져도 맞는다."""
    try:
        import ctypes, ctypes.wintypes
        from precise_click import game_window_at
        h = game_window_at(int(anchor[0]), int(anchor[1]))
        if not h:
            return None, None, u"리니지M 창을 못 찾았다"
        r = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(h, ctypes.byref(r))
        w, ht = r.right - r.left, r.bottom - r.top
        if w <= 0 or ht <= 0:
            return None, None, u"창 크기를 못 쟀다"
        rx, ry, how = omanst_floor_rel(floor, presets)
        x = r.left + rx * (w / OMANST_FLOOR_W)
        y = r.top + ry * (ht / OMANST_FLOOR_H)
        if not (r.left <= x <= r.right and r.top <= y <= r.bottom):
            return None, None, u"계산한 자리가 창 밖이다"
        return int(round(x)), int(round(y)), u"창안 (%d,%d) · %s" % (rx, ry, how)
    except Exception as e:
        return None, None, u"오류 %s" % e


def omanst_pick(app, anchor, slot, log=None):
    """🏢 **원하는 종류 줄을 골라 누른다** — 세 번까지 새로고침하며.

    돌려주는 값: 골랐으면 True, 그 글자를 화면에서 아예 못 봤으면 False.

    **그 종류만 고른다. 다른 종류는 어떤 경우에도 누르지 않는다.**

    · 그 슬롯이 고른 우선순위(`omanst_pref`, 기본 Ⅱ→Ⅲ)에 맞으면 **바로 고른다**
    · 아니면 **새로고침**(아데나만) — 처음 1번 + 새로고침 3번 = `OMANST_TRIES`(4)번
    · 🎯 **마지막 판에는 뭐가 나오든 고른다** — Ⅰ 이어도, Ⅳ·Ⅴ 여도, 숫자를 못 읽어도.
      겨루기로 못 가리면 그 종류 그림의 **1등 자리를 그대로** 고른다.
      사용자 2026-10-22: *"새로고침 3번 하고 안 나오면 그냥 무조건 클릭한다.
      뭐가 나오든. **아무것도 누르지 않고 넘어가는 건 없어.**"*
      🚫 클로드는 여기에 '애매하면 안 누른다' 를 다시 넣지 말 것.
    ⚠ 고르기만 한다 — **수락은 다음 좌표(클릭25)가 누른다.**
      새로고침을 누르면 고른 줄이 풀리므로 **고른 뒤에 수락**해야 한다."""
    import time, random
    pref = omanst_pref_of(slot)
    _L = log or (lambda m: None)
    kname = OMANST_NAMES.get(OMANST_KIND, OMANST_KIND)
    NM = {0: "못읽음", 1: "Ⅰ", 2: "Ⅱ", 3: "Ⅲ", 4: "Ⅳ", 5: "Ⅴ", 9: "Ⅳ·Ⅴ"}

    def _take(ox, oy, x, y, n, sc, why):
        try:
            app._focus_client_at(anchor) if hasattr(app, "_focus_client_at") else None
        except Exception:
            pass
        _click(ox + x + 6, oy + y + 6)   # 글자 자리를 누르면 그 줄이 골라진다
        time.sleep(random.uniform(0.5, 0.9))
        _L("[오만의탑] %s %s 선택 ✔ (%.2f%s) — 수락은 다음 좌표가 누른다"
           % (kname, NM.get(n, n), sc, why))
        return True

    for t in range(1, OMANST_TRIES + 1):
        got = grab_window(anchor)
        if not got:
            _L("[오만의탑] 창을 못 찍어 중단")
            return False
        big, (ox, oy) = got
        # 📏 등록된 **클릭24 = 세 번째 줄**. 그 창안 y 를 띠 중심으로 쓴다.
        _ry = None
        try:
            _c = (slot or {}).get("coords") or []
            if len(_c) > OMANST_PICK_IDX and _c[OMANST_PICK_IDX]:
                _ry = int(_c[OMANST_PICK_IDX][1]) - oy
        except Exception:
            _ry = None
        # 🏢 **그 판의 계획** (OMANST_PLAN). 마지막 판만 '뭐가 나오든'.
        _plan = OMANST_PLAN[t - 1] if t - 1 < len(OMANST_PLAN) else "any"
        last = (_plan == "any")
        x, y, n, sc = omanst_read(big, loose=last, row_y=_ry)
        why = ""
        if x is None and last:
            # 🎯 겨루기로 못 가렸다 → **무조건** 그 종류 1등 자리를 고른다
            x, y, n, sc = omanst_read(big, force=True, row_y=_ry)
            why = " · 겨루기로 못 가려 1등 자리"
        if _plan is None:
            want = False                 # 1️⃣ 첫 판은 **보지 않고 무조건 새로고침**
        elif last:
            want = True                  # 🎯 마지막 판은 **뭐가 나오든**
        else:
            want = (n in _plan)
        _pn = ("무조건 새로고침" if _plan is None
               else ("아무거나" if last
                     else "·".join(NM.get(v, str(v)) for v in _plan)))
        _L("[오만의탑] %d/%d판 — %s %s (%.2f)%s · 이 판에 받는 것: %s → %s"
           % (t, OMANST_TRIES, kname, NM.get(n, n), sc,
              (" · 세번째줄 창안y %d" % _ry) if _ry is not None else " · ⚠ 줄 고정 안 됨",
              _pn,
              "고른다" if (want and x is not None)
              else ("새로고침" if not last else "못 찾음")))
        if want and x is not None:
            # 🔁 **누르기 직전에 한 번 더 읽어 같은지 확인한다** (2026-11-04 사고).
            #    새로고침 직후에는 화면이 **바뀌는 중**이라 글자가 겹쳐
            #    **Ⅴ 를 Ⅱ 로** 읽을 수 있다. 같은 숫자가 두 번 나와야 누른다.
            #    (마지막 판은 '뭐가 나오든' 이므로 확인하지 않는다.)
            #    🚫 이 확인을 빼지 말 것 — 고르면 안 되는 것을 고른다.
            if not last:
                time.sleep(random.uniform(0.25, 0.45))
                _g3 = grab_window(anchor)
                if _g3:
                    _x3, _y3, _n3, _sc3 = omanst_read(_g3[0], row_y=_ry)
                    if _n3 != n:
                        _L("[오만의탑] 🔁 다시 보니 %s → %s 로 달라졌다 "
                           "— 화면이 바뀌는 중이라 누르지 않는다"
                           % (NM.get(n, n), NM.get(_n3, _n3)))
                        if _n3 in (_plan or ()):
                            n, x, y, sc = _n3, _x3, _y3, _sc3
                            return _take(ox, oy, x, y, n, sc, why + " · 다시 확인")
                        time.sleep(random.uniform(0.6, 1.0))
                        continue
            return _take(ox, oy, x, y, n, sc, why)
        if last:
            # 여기는 그 글자를 **화면에서 아예 못 본 것** (퀘스트 창이 안 떴거나 가려짐).
            # 바닥(OMANST_FLOOR)도 못 넘었다는 뜻이라, 누르면 엉뚱한 곳을 찍는다.
            _L("[오만의탑] ⚠ %s 글자를 화면에서 못 찾았다 (최고 %.2f · 바닥 %s) "
               "— 퀘스트 창이 안 뜬 것 같다" % (kname, sc, OMANST_FLOOR))
            return False
        # 💰 **아데나인지 확인하고** 새로고침한다 (다야면 절대 안 누른다).
        #    사용자 2026-10-15: "다야는 절대 쓰지 말고."
        try:
            _h, _w = big.shape[0], big.shape[1]
            _cx, _cy = int(_w * OMANST_COIN[0]), int(_h * OMANST_COIN[1])
            _cw, _ch = max(4, int(_w * OMANST_COIN[2])), max(4, int(_h * OMANST_COIN[3]))
            _coin = big[_cy:_cy + _ch, _cx:_cx + _cw].astype(int)
            _rb = float(_coin[:, :, 2].mean() - _coin[:, :, 0].mean())
            # 💎 **다야(파란 보석)는 '파란 픽셀 개수'로 센다** — 평균 R-B 로는
            #    칸의 **갈색 배경**이 평균을 지배해 다야인데도 +28 이 나온다
            #    (2026-11-04 실측). 📏 다야 **39개** · 아데나 **0개** (195칸 중).
            _blue = int((_coin[:, :, 0] > _coin[:, :, 2]).sum())
        except Exception:
            _rb, _blue = 0.0, 0
        if _blue >= OMANST_COIN_BLUE or _rb < OMANST_COIN_RB:
            # 🚫 **다야로는 절대 새로고침하지 않는다** (사용자 지시).
            #    더 돌릴 수 없으니 **지금 것을 그대로** 고른다 — 1판이어도.
            _L("[오만의탑] 💎 새로고침이 **다야**다 (파란 픽셀 %d · R-B %+.0f) "
               "— 절대 누르지 않는다. 지금 것을 그대로 고른다" % (_blue, _rb))
            if x is None:
                x, y, n, sc = omanst_read(big, force=True, row_y=_ry)
                why = " · 아데나가 없어 1등 자리"
            if x is not None:
                return _take(ox, oy, x, y, n, sc, why)
            _L("[오만의탑] ⚠ %s 글자를 못 찾았다 (최고 %.2f)" % (kname, sc))
            return False
        # 🔄 새로고침 (아데나). 누르면 고른 줄이 풀리므로 다시 읽고 고른다.
        rx = ox + int(big.shape[1] * OMANST_REFRESH[0])
        ry = oy + int(big.shape[0] * OMANST_REFRESH[1])
        _b0 = _ref_band(big)        # 🔄 누르기 **전** 새로고침 둘레를 떠둔다
        _click(rx, ry)
        # ⏳ **화면이 바뀔 때까지** 기다린다 — 새로고침을 누르면 고른 줄이 풀려
        #    **밝아진다.** 밝아져야 숫자를 제대로 읽는다.
        #    🚫 고정 대기(2초)로 되돌리지 말 것 — 화면이 안 바뀐 채 같은 줄을
        #       다시 읽어 **Ⅴ 를 Ⅱ 로 보고 골랐다** (2026-11-04 사고).
        time.sleep(random.uniform(0.35, 0.55))
        _t0 = time.time()
        _ok = False
        while time.time() - _t0 < OMANST_WAIT_MAX:
            _g2 = grab_window(anchor)
            if _g2 is not None:
                try:
                    import numpy as _np
                    _dd = _np.abs(_ref_band(_g2[0]) - _b0)
                    _d = float(_dd.mean())
                    _np_ = int((_dd.max(axis=2) > 30).sum())
                except Exception:
                    _d, _np_ = 999.0, 999
                if _d >= OMANST_REF_DIFF or _np_ >= OMANST_REF_PIX:
                    _ok = True
                    break
            time.sleep(OMANST_WAIT_TICK)
        if not _ok:
            _L("[오만의탑] ⏳ 새로고침을 눌렀는데 %.1f초 동안 화면이 그대로다 "
               "— 다음 판에서 다시 본다 (남은 횟수가 없거나 클릭이 씹혔을 수 있다)"
               % (time.time() - _t0))
    return False



def _click(x, y):
    """창을 앞으로 올린 뒤 누른다 (퀘스트 창은 앞에 있어야 먹는다)."""
    import time, random
    try:
        import win32gui
        from precise_click import game_window_at
        h = game_window_at(int(x), int(y))
        if h:
            if win32gui.IsIconic(h):
                import win32con
                win32gui.ShowWindow(h, win32con.SW_RESTORE)
                time.sleep(0.4)
            win32gui.SetForegroundWindow(h)
            time.sleep(random.uniform(0.25, 0.45))
    except Exception:
        pass
    try:
        import pyautogui
        pyautogui.click(int(x), int(y))
    except Exception:
        pass


def potion0_img_list():
    """물약 0개 견본 — `potion0.png` + `potion0_2.png` … **하나라도 맞으면 찾은 것.**

    ⚠ **같은 문구인데 클라마다 다르게 그려진다** (실측 2026-10-20: #16 이 0.754 로
      기준 0.80 에 못 미쳐 놓쳤다). 장소그림에서 다섯 번 겪은 것과 같은 성질이다.
      → 기준을 내리지 말고 **그 클라에서 한 장 더 받는다.** 기준을 내리면
        상점 글자 '체력 회복제 (각인)'(실측 0.683)을 오인한다."""
    out = []
    for n in range(1, 9):
        q = os.path.join(IMG_DIR, "potion0.png" if n == 1 else f"potion0_{n}.png")
        if os.path.exists(q):
            out.append(q)
    return out


def potion0_img_path():
    return os.path.join(IMG_DIR, "potion0.png")


def potion0_flag_path():
    """켬/끔은 **머신별 파일**에 둔다 — `island_coords.json`(좌표)을 건드리지 않는다.
    좌표 파일은 가장 중요한 자료라 설정 하나 때문에 쓰기를 더하지 않는다."""
    d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
    return os.path.join(d, "potion0.json")


def potion0_on():
    try:
        with open(potion0_flag_path(), encoding="utf-8-sig") as f:
            return bool((json.load(f) or {}).get("on", True))
    except Exception:
        return True                 # 기본 켬 (사용자가 요청한 기능이다)


def potion0_on_set(v):
    try:
        p = potion0_flag_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"on": bool(v)}, f, ensure_ascii=False)
    except Exception:
        pass


def potion0_thr():
    try:
        with open(os.path.join(IMG_DIR, "potion0_thr.json"),
                  encoding="utf-8") as f:
            return float((json.load(f) or {}).get("thr") or POTION0_MATCH)
    except Exception:
        return POTION0_MATCH


POTION0_BASE_W = 494           # 그림을 자른 창의 가로 (meta 가 없을 때 쓰는 기본)


# 📍 **장소 이름**이 뜨는 자리 — 창 크기 대비 **비율** (창이 달라도 맞는다).
#    실측 494×278 창: 사람 아이콘 + 이름이 x 13~90 · y 58~76.
#    아이콘을 빼고 **글자만** 넉넉히 잡는다 (x 26~98 · y 57~77).
#    ⚠ 세로를 넉넉히 잡으면 **아랫줄(돈/Exp)까지 들어와** 흰 글자가 섞인다 →
#      초록 시계를 빼도 테두리가 안 줄어든다 (2026-10-13 실측).
#      이름 글자는 창 기준 **y 62~68** 뿐이다. y 60~72 만 본다.
#    실측(2026-10-13): 사람 아이콘 x13~21 · 이름은 **x25 부터** 시작한다
#    (해적섬 = x25~41). x26 으로 잡으면 **첫 글자가 1px 잘린다** → x23 부터.
PLACE_BOX   = (23 / 494, 60 / 278, 75 / 494, 12 / 278)
# 기준 — 실측(2026-10-13, 16클라 교차 비교):
#   같은 장소 0.72~1.00  ·  다른 장소 0.34~0.45  ·  마을(기린 마을) 0.36
#   (2026-10-13 메인 16클라 · 에카 그림 4장). 5번 클라만 글자가 조금 다르게
#   그려져 0.72 에 딱 걸쳐서, 가운데인 **0.60** 으로 내렸다 (여유 위 0.12 · 아래 0.15).
#   ⚠ 더 내리기 전에 반드시 '다른 장소'·'마을' 점수를 16클라로 재볼 것.
PLACE_MATCH = 0.75
# 던전마다 이름 그림 최대 장수. **8 → 24 로 늘렸다** (2026-10-17).
#   악몽의섬 하나에 들어가는 장소 이름이 **여섯**이다 — 라스타바드 · 테베 피라미드 내부 ·
#   아틀란티스 · 티칼사원 · 악몽의섬 · 해적섬. 그런데 이름 하나를 제대로 잡으려면
#   클라마다 글자가 조금씩 달라 **3장쯤** 필요하다 (실측 2026-10-17, 테베 16클라:
#   1장 최저 0.616 **미달** · 2장 0.767 · 3장 0.873 · 5장 0.917).
#   6이름 × 3장 = 18장이라 **8장으로는 두 이름도 못 넣는다.**
#   비용은 무시해도 된다 — 겨루기 한 번이 그림 20장에 **52ms**, 2분마다 16클라면
#   1분당 0.4초다 (75×12 짜리 작은 칸에 대는 것이라 장수에 거의 안 눌린다).
# 이름 하나당 **3~4장**이 필요해서 넉넉히 둔다 — 같은 글자도 클라마다
# 조금씩 다르게 그려져 한 장으로는 몇 슬롯을 반드시 놓친다 (실측 반복 확인).
# 악몽의섬만 이름이 여섯이 넘는다 (테베 피라미드 내부 · 티칼 사원 ·
# 아틀란티스 · 악몽의 섬 · 해적섬 · 라스타바드 …), 마을도 다섯이다.
# 2026-10-17 에 24 로는 라스타바드를 받을 자리가 없어 40 으로 올렸다.
# ⚠ 늘릴 때는 **겨루기 비용**을 같이 잴 것 (그림 수에 비례한다).
PLACE_MAX   = 40


def place_img_path(key, n):
    """던전 이름 그림 — 던전마다 여러 장(하나라도 맞으면 그 던전 안)."""
    safe = "".join(c for c in str(key) if c.isalnum() or c in "_가-힣")
    return os.path.join(IMG_DIR, f"place_{safe}_{n+1}.png")


def place_list(key):
    return [p for p in (place_img_path(key, n) for n in range(PLACE_MAX))
            if os.path.exists(p)]


PLACE_CW, PLACE_CH = 75, 12    # 494x278 창 기준 칸 크기 — 여기에 **맞춰 놓고** 본다
# 이름 **뒤 여백**을 이만큼 그림에 포함한다 — 이름 길이·끝나는 자리가
# 비교에 들어가 **앞부분이 같은 이름**을 가른다.
# 2026-10-17 실측으로 10 → 16 (「해적섬」 ↔ 「해적섬 마을」):
#   여백 10px → 마을 화면에서 사냥터 그림 0.783 · 배수 1.28 (기준 1.25, 여유 0.03)
#   여백 16px → 0.732(기준 0.75 **미달**) · 배수 1.37              ← 채택
#   여백 22~34px → 0.739~0.754 로 다시 올라간다 (너무 넓히면 손해)
# ⚠ 줄이지 말 것. 늘리지도 말 것 — 16 이 실측 최적이다.
PLACE_PAD = 16


def place_crop(big):
    """창 캡처에서 **장소 이름 칸**만 잘라 **항상 같은 크기(72×12)로 맞춘다.**

    ⚠ 창을 크게 띄우면(확대) 칸도 같이 커져서 그림이 안 맞는다 — 실측 2026-10-13:
      2번 클라를 확대했더니 칸이 72×12 → **364×58** 이 됐다.
      그래서 자른 뒤 **한 크기로 맞춰** 비교한다. 등록할 때도 같은 크기를 쓰므로
      **창이 크든 작든 같은 그림**이 된다 (로컬 21대에도 그대로 맞는다).
    """
    h, w = big.shape[0], big.shape[1]
    x = int(w * PLACE_BOX[0]); y = int(h * PLACE_BOX[1])
    cw = max(8, int(w * PLACE_BOX[2])); ch = max(6, int(h * PLACE_BOX[3]))
    cut = big[y:y + ch, x:x + cw]
    if cut.shape[0] < 3 or cut.shape[1] < 6:
        return cut
    try:
        import cv2
        if (cut.shape[1], cut.shape[0]) != (PLACE_CW, PLACE_CH):
            cut = cv2.resize(cut, (PLACE_CW, PLACE_CH),
                             interpolation=(cv2.INTER_AREA
                                            if cut.shape[1] > PLACE_CW
                                            else cv2.INTER_CUBIC))
    except Exception:
        pass
    return cut


# 🟩 초록 시계를 가리는 기준 — **색으로만** 본다.
#   🚨 밝기(`ink`)로 가리면 **줄인 칸에서 통째로 놓친다** (2026-11-07 실측).
#      `place_crop` 이 546 창의 82x13 칸을 75x12 로 줄이는데(INTER_AREA),
#      그때 초록이 주변 검은 픽셀과 섞여 어두워진다:
#        줄이기 전  R0 G197 B96  합 **293** → ink(>240) ✔ → 지워진다
#        줄인 뒤    R2 G151 B74  합 **227** → ink(>240) ✘ → **하나도 안 지워진다**
#      실측 #01 — 줄이기 전 31개 지워짐 · 줄인 뒤 **0개**.
#      그래서 546 창에서는 **시계가 그림에 그대로 박혔다.** 시간은 매번 바뀌므로
#      그대로 두면 다시는 안 맞는다.
#   📏 실측(16클라 · 줄인 칸): 초록 121~272 · **흰 이름글자 151~674** · 배경 11~150
#      → 밝기로는 초록과 흰 글자를 **못 가른다**(겹친다). 색으로 갈라야 한다:
#        이름 글자 G-R **+11**  ·  초록 시계 G-R **+132~+197**
#   🧱 `GREEN_MIN` 은 '배경이 아닌가' 만 본다 — 배경 중간 36 · 95% 92 · 최대 150,
#      초록 최소 121. 90 이면 배경을 거의 안 건드리고 초록은 다 잡는다.
#      (배경을 조금 검게 칠해도 해가 없다 — 어차피 거의 검다.)
#   📏 효과(시계가 서로 다른 16슬롯 교차, #01 티칼 그림):
#        지금    티칼 최저 0.976 · 아틀란티스 0.645
#        고친 뒤 티칼 최저 **0.993** · 아틀란티스 0.693 (여유 0.300)
#   🚫 다시 `ink` 문턱으로 되돌리지 말 것.
GREEN_MIN = 90
# 🟩 초록으로 잡힌 자리의 **둘레 1px 까지** 같이 지운다.
#   축소 보간 때문에 숫자 가장자리에 '초록기 섞인 회색' 이 남는데, 그것도
#   시간을 따라 바뀌므로 지워야 한다. 실측(16클라, 시계가 전부 다름):
#     색만 지움          남은 초록 30개 · 티칼 최저 0.993 · 아틀란티스 여유 0.300
#     색만 + **둘레 1px**  남은 초록  **1개** · 티칼 최저 **0.999** · 여유 0.289
#   ⚠ 이름 글자는 안 건드린다 — 이름과 시계 사이에 여백이 있다
#     (침범했다면 티칼 점수가 떨어졌을 텐데 오히려 올라갔다).
#   🚫 0 으로 되돌리지 말 것 — 시간 자릿수가 바뀌면 그 잔상이 점수를 흔든다.
GREEN_GROW = 1


def green_mask(cut):
    """🟩 **초록 시계 자리**를 True 로 — 색으로만 가리고 둘레까지 넓힌다."""
    import numpy as np
    c = cut.astype(np.int16)
    B, G, R = c[:, :, 0], c[:, :, 1], c[:, :, 2]
    m = (((G - R) > 40) & ((G - B) > 30) & ((R + G + B) > GREEN_MIN))
    if GREEN_GROW:
        try:
            import cv2
            m = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8),
                           iterations=GREEN_GROW).astype(bool)
        except Exception:
            pass
    return m


def place_nogreen(cut):
    """칸에서 **초록 시계만 지운다**(검게). 이름·여백은 그대로.

    시계는 매번 바뀌므로 지워야 하지만, **이름 뒤 여백은 남겨야** 구분이 잘 된다.
    실측 2026-10-13: `잊혀진 섬` ↔ `무너진 설벽` 이 0.73 까지 붙었는데,
    초록만 지우고 뒤 여백 10px 를 넣으니 **밖 최고 0.66** 으로 떨어졌다
    (여유 0.02 → 0.34)."""
    try:
        import numpy as np
        c = cut.astype(np.int16)
        B, G, R = c[:, :, 0], c[:, :, 1], c[:, :, 2]
        c[green_mask(cut)] = 0
        return c.astype(cut.dtype)
    except Exception:
        return cut


def place_trim(cut, drop_tail=False):
    """잘라낸 장소 칸에서 **이름 글자만** 남긴다 → 더 작은 그림.

    ⚠ 이름 오른쪽에 **초록 시계**(`03:21`)가 붙는 슬롯이 있다 (실측 2026-10-13).
      시간은 매번 바뀌므로 그림에 들어가면 **다시는 안 맞는다.**
      그래서 **초록 픽셀을 뺀 흰 글자**의 테두리만 남긴다.
      칸(비교할 범위)은 넓게 두고 **그림만 작게** 만드는 것이라,
      이름이 짧든(에스카로스) 길든(무너져버린 봉인지대) 둘 다 맞는다."""
    try:
        import numpy as np
        B = cut[:, :, 0].astype(int)
        G = cut[:, :, 1].astype(int)
        R = cut[:, :, 2].astype(int)
        ink = (R + G + B) > 240
        # 실측(2026-10-13): 이름 R164 G175 B169 (G-R +11) · 시계 R70 G153 B99 (G-R +82)
        #   🟩 여기서도 같은 기준 — 안 그러면 시계가 `white` 에 섞여
        #      이름 테두리가 시계까지 늘어난다
        green = green_mask(cut)
        white = ink & ~green
        cut = place_nogreen(cut)        # 그림에서 시계를 지운다 (이름·여백은 그대로)
        ys, xs = np.where(white)
        if len(xs) < 8:
            return None
        # 이름 **뒤 여백**까지 넣는다 — 이름 길이가 달라 구분이 훨씬 잘 된다
        x0 = max(0, int(xs.min()) - 1)
        x1 = min(cut.shape[1], int(xs.max()) + 2 + PLACE_PAD)
        y0, y1 = max(0, int(ys.min()) - 1), min(cut.shape[0], int(ys.max()) + 2)
        if drop_tail:
            # 🏢 **뒤 한 덩어리를 뺀다** — `오만의탑 5층` 처럼 층수가 붙는 곳용
            #    (2026-10-13 사용자: "오만의탑은 오만의탑 몇 층 이렇게 되는데
            #     그냥 오만의탑으로 인식하면 좋을 것 같아").
            #    글자가 없는 **가장 넓은 틈**에서 끊고 **왼쪽만** 남긴다.
            col = white[:, x0:x1].sum(axis=0)
            runs, st = [], None
            for i, v in enumerate(col):
                if v == 0 and st is None:
                    st = i
                elif v != 0 and st is not None:
                    runs.append((i - st, st, i)); st = None
            runs = [r for r in runs if r[1] > 6 and r[2] < (x1 - x0) - 2]
            if runs:
                g = max(runs)              # 가장 넓은 틈
                x1 = x0 + g[1] + 1
        if x1 - x0 < 8 or y1 - y0 < 5:
            return None
        return cut[y0:y1, x0:x1]
    except Exception:
        return None


def place_in_dungeon(key, anchor):
    """그 캐릭이 **지금 그 던전 안에 있나** → (안에 있나, 최고점수, 설명).

    이름 그림이 **한 장도 없으면 (True, -1, '등록 안 됨')** — 막지 않는다
    (등록 안 한 컴퓨터에서 갑자기 아무것도 안 되면 안 된다).
    ⚠ 그림이 있는데 **안 맞으면 마을에 있는 것** → 그 슬롯은 건너뛴다."""
    ps = place_list(key)
    if not ps:
        return True, -1.0, "던전 이름 그림이 없어 확인 안 함"
    if not anchor:
        return False, -1.0, "기준 좌표 없음"
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return False, 0.0, "창 캡처 실패"
        cut = place_nogreen(place_crop(got[0]))   # 비교할 때도 시계를 지운다
        best = -1.0
        for p in ps:
            t = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            if t is None or cut.shape[0] < t.shape[0] or cut.shape[1] < t.shape[1]:
                continue
            v = float(cv2.matchTemplate(cut, t, cv2.TM_CCOEFF_NORMED).max())
            best = max(best, v)
            if best >= PLACE_MATCH:
                return True, best, "던전 안"
        return False, best, "던전 밖(마을 등)"
    except Exception as e:
        return False, 0.0, f"확인 실패 {e}"


# 마을도 장소 그림 틀을 그대로 쓴다 (2026-10-17). 던전이 아니라 '마을' 이라는
#   가짜 던전키 하나를 둘 뿐이라 등록·비교·배포가 전부 똑같이 돌아간다.
#   주의: '시계가 없다' 로 마을을 판정하면 **창이 HUD 를 가린 것과 구분이 안 된다**
#   (실측 2026-10-17 #04: 소지품 창이 덮여 장소 0.21 · 초록 0 — 마을과 똑같았다).
#   그래서 **마을을 그림으로 등록해 '있을 때' 잡는다.** 창이 가리면 마을 그림도
#   안 맞으므로 저절로 걸러진다.
TOWN_KEY = "_마을"
PLACE_RATIO = 1.25     # 1등이 2등보다 이만큼은 높아야 그 던전으로 인정한다

# 🏘 **마을마다 '어느 던전의 마을인가'** (2026-11-12 사용자: *"절반은 잊혀진섬이고
#    절반은 잊혀진섬 대기 마을이야 — 이거 저장해"*).
#    마을에서는 장소 이름이 마을 이름이라 **어느 던전에서 나왔는지 알 길이 없었다.**
#    그래서 물약 재실행이 화면 점수·다수결·탭으로 짐작했고, 짐작이 틀리면
#    엉뚱한 던전(악몽의섬 → 그날 열린 카드 = 해적섬)으로 갔다.
#    `click_templates/place_town.json` = {"dun": {"<마을 그림 번호>": "<던전 키>"}}
#    그림과 함께 배포된다. 표에 없는 마을은 '모른다' (예전처럼 다수결·탭으로 간다).
TOWN_MAP_FILE = "place_town.json"
_TOWN_MAP = {"m": None, "d": {}}


def town_dun_map():
    """🏘 {마을 그림 번호(1부터): 던전 키} — 파일이 바뀌었을 때만 다시 읽는다."""
    p = os.path.join(IMG_DIR, TOWN_MAP_FILE)
    try:
        m = os.path.getmtime(p)
    except Exception:
        return {}
    if _TOWN_MAP["m"] != m:
        d = {}
        try:
            with open(p, encoding="utf-8-sig") as f:
                raw = (json.load(f) or {}).get("dun") or {}
            for k, v in raw.items():
                if str(k).isdigit() and v:
                    d[int(k)] = str(v)
        except Exception:
            d = {}
        _TOWN_MAP["d"] = d
        _TOWN_MAP["m"] = m
    return _TOWN_MAP["d"]


def town_dun_set(n, dun):
    """🏘 마을 그림 `n`(1부터)이 `dun` 던전의 마을이라고 적는다 (dun 이 없으면 지운다)."""
    p = os.path.join(IMG_DIR, TOWN_MAP_FILE)
    try:
        try:
            with open(p, encoding="utf-8-sig") as f:
                d = json.load(f) or {}
        except Exception:
            d = {}
        m = d.get("dun") or {}
        if dun:
            m[str(int(n))] = str(dun)
        else:
            m.pop(str(int(n)), None)
        d["dun"] = m
        os.makedirs(IMG_DIR, exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)
        return True
    except Exception:
        return False


# 🟩 **이름 옆 초록 시계** — 시간제 던전 안에서만 붙는다 (2026-10-17 사용자:
#    *"옆에 시간 있으니까 사냥터야"*). 물약 재실행이 '던전 안이 또렷하다' 고 믿으려면
#    이것이 있어야 한다 (런처 `P0_CLOCK_MIN`).
#    📏 실측 2026-11-12 (저장해둔 화면 150여 장):
#       던전 안(점수 0.8~1.0)  초록 **117~151**   ·  마을(기린·대기 마을 등)  **0**
#       → 점수가 높은데 시계가 없는 '던전' 은 한 장도 없었다.
#    ⚠ 긴 이름(테베 피라미드 내부 62px) 뒤에도 붙으므로 **이름칸(75px)보다 넓게** 본다.
#    🚫 '시계가 없으니 마을이다' 로 쓰지 말 것 — 창이 HUD 를 가려도 0 이다 (2026-10-17).
#       쓰는 방향은 하나뿐이다: **시계가 없으면 '던전 안' 이라고 믿지 않는다.**
PLACE_CLOCK_W = 150 / 494


def place_clock(big):
    """🟩 이름 줄의 **초록 픽셀 수** (못 재면 -1). 창 캡처(BGR)를 그대로 받는다."""
    try:
        import numpy as np
        h, w = big.shape[0], big.shape[1]
        x = int(w * PLACE_BOX[0]); y = int(h * PLACE_BOX[1])
        cw = max(8, int(w * PLACE_CLOCK_W)); ch = max(6, int(h * PLACE_BOX[3]))
        cut = big[y:y + ch, x:x + cw]
        if cut.shape[0] < 3 or cut.shape[1] < 6:
            return -1
        return int(np.count_nonzero(green_mask(cut) | orange_mask(cut)))
    except Exception:
        return -1


# 🟧 **주황 시계도 시계다** (2026-11-28 사용자: *"13번 슬롯이 아틀란티스에 있는데 실행으로 뜬다"*).
#    같은 던전 안이어도 시계가 **주황**(00:51 · 04:20)으로 뜨는 캐릭이 있다 — 초록만 세서
#    '시계 없음 = 던전 밖' 으로 빠졌다.
#    📏 13·15번 주황 R 217~223 · G 110~113 · B 0 (점 38~39 · 넓히면 129) · 마을 화면 0.
#    ⚠ 복구·결과 창처럼 이름칸을 덮는 주황 UI 도 걸리지만, 그때는 이름 점수가 기준을 못 넘어 상관없다.
def orange_mask(cut):
    """🟧 주황 시계 자리 (초록과 같이 둘레까지 넓힌다)."""
    import numpy as np
    c = cut.astype(np.int16)
    B, G, R = c[:, :, 0], c[:, :, 1], c[:, :, 2]
    m = (R >= 150) & ((R - G) >= 45) & (G >= 60) & ((R - B) >= 110)
    if GREEN_GROW:
        try:
            import cv2
            m = cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8),
                           iterations=GREEN_GROW).astype(bool)
        except Exception:
            pass
    return m


# 🧭 '실행중' 으로 볼 기준 — **평소(PLACE_MATCH 0.75)보다 엄격하다** (2026-11-10).
#    등록하지 않은 장소(기린 마을 등)가 같은 길이의 던전 이름 그림에 **0.857** 까지
#    걸리기 때문이다 (실측). 진짜 던전 안은 0.917~1.000 이라 0.90 이면 갈린다.
#    🚫 내리지 말 것 — 내리면 **마을에 있는 캐릭이 '실행중' 으로 보여 전체선택에서
#       빠진다** (= 안 돌린다). 못 잡는 쪽은 '실행' 으로 보여 안전하다.
INSIDE_MATCH = 0.90


# 🟩 '실행중' 은 이름 옆 **초록 시계**가 있을 때만 (2026-11-17).
#    사냥터에 들어가면 시계가 붙고 마을에는 없다 (2026-10-17 사용자 규칙).
#    등록 안 된 마을(기린 마을 등)이 비슷한 길이의 던전 그림에 붙어 '실행중' 으로
#    보이는 것을 막는다. 📏 11-17 해적섬 15클라 시계 128~152 · 마을 0.
#    ⚠ 못 재면(-1) 막지 않는다.
INSIDE_CLOCK_MIN = 30


def slots_in_dungeon(slots, keys=None, only=None, match=None):
    """🧭 지금 **어느 슬롯이 던전 안인가** → {슬롯(0부터): (던전키, 점수, 배수)}.

    2026-11-10 사용자: *"던전 안에 있으면 **'실행중'** 처럼 다른 색깔로 해두면 안 돼?
    그러면 전체를 누르면 **실행중인 건 빼고** 선택되고"*

    `slots` 는 **anchor 를 얻을 슬롯 목록** — 어느 던전 것이든 같은 클라를 가리킨다.
    `only` 를 주면 **그 던전이 1등일 때만** 담는다 (2026-11-10 사용자 지시:
    *"항상 던전 안에 있는 것들만, 예를 들어 **오만의탑 이런 것들만 안**이고
    나머진 밖"*). 슬롯판은 **지금 보고 있는 탭의 던전**을 넘긴다 — 그래야
    "에카를 돌리려는데 에카 안인 슬롯만 빠진다" 가 된다.
    🚫 **마을은 담지 않는다** — 마을은 '돌고 있는 중' 이 아니다.
    🚫 판정은 **겨루기**다 (1등 ≥ PLACE_MATCH 이고 1등 ÷ 2등 ≥ PLACE_RATIO).
       절대 점수 하나로 바꾸지 말 것 — 이 저장소가 여러 번 당한 함정이다.
    ⚠ 16클라를 찍으므로 **약 1초** 걸린다 — 버튼을 누를 때만 부를 것.
       `self.after` 틱에서 부르지 말 것 (창이 멈춘다)."""
    out = {}
    try:
        from concurrent.futures import ThreadPoolExecutor
        if keys is None:
            keys = [d["key"] for d in DUNGEONS[:4]] + [TOWN_KEY]
        thr = INSIDE_MATCH if match is None else match
        def one(item):
            si, slot = item
            if not isinstance(slot, dict):
                return None
            anc = IslandApp._slot_anchor(slot)
            if not anc:
                return None
            _inf = {}
            sv = place_scores(keys, anc, _inf)
            if not sv:
                return None
            _g = _inf.get("green", -1)
            r = sorted(sv.items(), key=lambda kv: -kv[1])
            t, v = r[0]
            v2 = r[1][1] if len(r) > 1 else 0.0
            rat = (v / v2) if v2 > 0 else 99.0
            _town = (t == TOWN_KEY and v >= thr and rat >= PLACE_RATIO)
            if ((_g is not None and 0 <= _g < INSIDE_CLOCK_MIN)       # 🟩 이름칸에 시계가 없다 (마을·가림·깨어 있음)
                    or t == TOWN_KEY or v < thr or rat < PLACE_RATIO):
                # 🟢 깨어 있는 사냥 화면 — 미니맵 아래 흰 Zone + 남은 시간 → 그 슬롯을 마지막으로 돌린 던전 (2026-12-13)
                if INSIDE_AWAKE and not _town and _inf.get("big") is not None:
                    _ok, _zv, _zg = inside_awake(_inf["big"])
                    _rec = slot_dun_get(si, fresh=INSIDE_AWAKE_FRESH) if _ok else None
                    if _rec and _rec[0] in keys and _rec[0] != TOWN_KEY and (not only or _rec[0] == only):
                        return (si, (_rec[0], 0.0, 0.0))
                return None
            if only and t != only:
                return None
            return (si, (t, float(v), float(rat)))

        with ThreadPoolExecutor(max_workers=PLACE_SCAN_THREADS) as ex:
            for got in ex.map(one, list(enumerate(slots or []))):
                if got:
                    out[got[0]] = got[1]
    except Exception:
        pass
    return out


# 🔤 **앞 글자 확인** (2026-12-05 사용자: *"악몽의섬 실행중 안띄운다 … 많은 케릭이 악몽의섬에서 사냥중이야"*).
#    '악몽의 섬' 과 '잊혀진 섬' 은 글자 수·뒤 글자('섬')가 같아 통째 그림끼리 **0.87** 로 붙는다
#    → 악몽의 섬 그림을 새로 받아도 1등 1.00 ÷ 2등(잊섬) 0.87 = 1.15배 (기준 1.25) 라 '실행중' 이 안 됐다.
#    여백 줄이기(아틀↔에카 때 방법)는 안 된다 — 잊섬 그림을 줄이면 '잊혀진 섬 마을' 과 붙는다(앞부분이 같은 짝).
#    그래서 그림이 가장 잘 맞은 그 자리에서 **앞 40%(첫 글자들)** 를 한 번 더 대 본다. 앞이 PLACE_HEAD_MIN 보다
#    낮으면 그 그림 점수를 앞 점수로 내린다 (진짜는 앞도 1.00 이라 그대로).
#    📏 2026-12-05 악몽의 섬 10클라 1.40배 ★ · 수호자의 거점 항구(마을) 1.53배 · 저장 화면 401장 중 판정이 바뀐 것은
#    오늘 화면뿐 (해적섬 1.36 · 잊섬 1.47 · 아틀 1.49 · 대기마을 1.48 — 전부 그대로이거나 더 갈린다).
PLACE_HEAD_FRAC = 0.40
PLACE_HEAD_MIN  = 0.75


def place_tm(cut, t):
    """장소 그림 한 장의 점수 — 통째 맞춤 + 🔤 앞 글자 확인 (위 설명)."""
    import cv2
    r = cv2.matchTemplate(cut, t, cv2.TM_CCOEFF_NORMED)
    _a, v, _b, (x0, y0) = cv2.minMaxLoc(r)
    v = float(v)
    try:
        hw = max(6, int(round(t.shape[1] * PLACE_HEAD_FRAC)))
        if hw < t.shape[1]:
            pt = cut[y0:y0 + t.shape[0], x0:x0 + hw]
            if pt.shape[0] >= t.shape[0] and pt.shape[1] >= hw:
                hv = float(cv2.matchTemplate(pt, t[:, :hw], cv2.TM_CCOEFF_NORMED).max())
                if hv < PLACE_HEAD_MIN:
                    v = min(v, hv)
    except Exception:
        pass
    return v


_PLACE_TPL = {}          # {파일: (고친 시각, 그림)} — 장소 그림을 클라마다 다시 읽지 않는다
PLACE_SCAN_THREADS = 8    # 🧭 16클라를 이만큼씩 같이 본다 (한 줄로 보면 2초)


def place_tpl(p):
    """장소 그림 한 장 (없으면 None). 파일이 바뀌면 다시 읽는다."""
    import cv2, numpy as np
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None
    got = _PLACE_TPL.get(p)
    if got and got[0] == mt:
        return got[1]
    t = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
    _PLACE_TPL[p] = (mt, t)
    return t


def place_scores(keys, anchor, info=None):
    """🧭 **한 캡처로 여러 던전을 겨룬다** → `{던전: 점수}` (못 찍으면 `{}`).

    `info` 에 dict 를 주면 **같은 캡처에서** 덤으로 채운다 (2026-11-12):
      `green`  이름 줄의 초록 시계 픽셀 수 (`place_clock`)
      `town`   가장 닮은 마을 그림의 **던전 키** (`town_dun_map` · 모르면 None)
      `town_n` 그 마을 그림 번호(1부터) · `town_v` 그 점수   (keys 에 TOWN_KEY 가 있을 때)

    물약감시가 '어느 던전 안인가' 를 고를 때 쓴다. `place_in_dungeon` 은
    기준을 넘는 순간 빠져나와 **진짜 최고점을 안 돌려주므로** 비교에 쓸 수 없다.

    ⚠ **창을 한 번만 찍어 모든 던전에 같은 화면을 댄다** — 던전마다 따로 찍으면
      그 사이 화면이 바뀌어 공정하지 않다 (덤으로 캡처가 1번이라 빠르다).
    ⚠ 고르는 쪽은 **1등 ≥ PLACE_MATCH 이고 1등 ≥ 2등 × PLACE_RATIO** 를 둘 다
      확인할 것 — 절대 점수만 보면 '첫 매치가 이기는' 옛 버그로 돌아간다."""
    if not anchor:
        return {}
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return {}
        if info is not None:
            info["green"] = place_clock(got[0])
            info["big"] = got[0]                 # 🟢 깨어 있는 화면 판정(`inside_awake`)이 같은 캡처를 쓴다
        cut = place_nogreen(place_crop(got[0]))
        out = {}
        for key in keys:
            best, bn = -1.0, -1
            for n in range(PLACE_MAX):
                t = place_tpl(place_img_path(key, n))
                if (t is None or cut.shape[0] < t.shape[0]
                        or cut.shape[1] < t.shape[1]):
                    continue
                v = place_tm(cut, t)        # 🔤 앞 글자 확인까지 (악몽의 섬 ↔ 잊혀진 섬)
                if v > best:
                    best, bn = v, n
            out[key] = best
            if info is not None and key == TOWN_KEY:
                info["town_v"] = best
                info["town_n"] = bn + 1
                info["town"] = (town_dun_map().get(bn + 1) if bn >= 0 else None)
        return out
    except Exception:
        return {}


def potion0_meta_w():
    """그림을 **어느 크기의 창**에서 잘랐나 — 크기 보정의 기준."""
    try:
        with open(os.path.join(IMG_DIR, "potion0_meta.json"),
                  encoding="utf-8-sig") as f:
            return int((json.load(f) or {}).get("w") or POTION0_BASE_W)
    except Exception:
        return POTION0_BASE_W


# 😴 **좌표1 은 '절전모드 해제' 버튼이다** (실측 2026-10-20: 16슬롯 전부
#    창 왼쪽위 기준 (450, 94) — 절전 버튼 자리와 일치).
#    깨어 있을 때 그 자리를 누르면 **게임 배경을 눌러 캐릭터가 걸어간다.**
#    사용자(2026-10-20): "절전해제 상태이거나 절전해제 상태에서도 바로 실행될 수
#    있도록 해줘" → **자고 있을 때만 누르고, 깨어 있으면 좌표2부터 간다.**
SLEEP_MATCH  = 0.68      # 런처와 같은 값 (실측 검증됨 — 자는 클라 0.72~0.99)
SLEEP_BASE_W = 494       # 그림을 자른 창 가로


def sleep_img_path():
    return os.path.join(IMG_DIR, "fix_sleep.png")


def sleep_seen(anchor):
    """그 클라가 **절전 화면인가** → (자나?, 점수).

    `grab_window`(PrintWindow)로 그 창을 직접 찍으므로 **가려져 있어도 정확하다.**
    ⚠ 그림이 없거나 못 보면 `(True, -1.0)` — **예전처럼 그냥 누르게** 두는
      안전한 쪽이다 (그림을 등록 안 한 컴퓨터가 갑자기 멈추면 안 된다)."""
    q = sleep_img_path()
    if not os.path.exists(q) or not anchor:
        return True, -1.0
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return True, -1.0
        big, _ = got
        t = cv2.imdecode(np.fromfile(q, np.uint8), cv2.IMREAD_COLOR)
        if t is None:
            return True, -1.0
        k = big.shape[1] / float(SLEEP_BASE_W)
        if abs(k - 1.0) > 0.02:
            t = cv2.resize(t, (max(3, int(t.shape[1] * k)),
                               max(3, int(t.shape[0] * k))))
        if big.shape[0] < t.shape[0] or big.shape[1] < t.shape[1]:
            return True, -1.0
        v = float(cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED).max())
        return (v >= SLEEP_MATCH), v
    except Exception:
        return True, -1.0


# ── 🧪 HUD 물약 개수 — **문구가 뜨기 전에** 안다 (2026-11-16) ─────────────────
#  사용자: *"미리 네가 파악이 가능하면 20~60개일 때 해줄래? 그러면 다른 거 떨어질
#           동안에 알아서 하지 않을까 … 넌 미리 해두면 좋지 뭐"*
#  📏 실측 2026-11-16 #06 (0.35초마다 9분 기록)
#     문구는 **"체력 회복제가 10개 남았습니다"** — 10개가 되는 순간 떠서 **약 20초 뒤 사라진다**
#     (9개일 때는 이미 없었다). 30초마다 보는 감시는 그것을 **3번에 1번은 놓친다.**
#     반면 절전 화면 왼쪽 위 HP 막대 옆 **물약 칸의 남은 개수는 늘 떠 있다.**
#  🔢 숫자 글씨가 **2x5 픽셀**이라 '몇 개' 까지 읽지 않고 **자릿수**만 본다:
#       3 = 100개 이상 · 2 = 10~99개 · 1 = 0~9개 · None = 못 읽음
#     백의 자리는 물약 그림과 겹친다 → **숫자가 없을 때의 그 자리 그림**(potion_hud_ref.png)과
#     달라진 픽셀 수로 본다. 📏 100 이상 7~19 (1xx 가 가장 적어 7) · 99 이하 **0** (기준 4)
#     ⚠ 금색 픽셀 수로 보면 안 된다 — '172' 의 '1' 이 금색 2픽셀뿐이라 '두 자리' 로 읽혔다(실측 #14).
#     십·일의 자리는 검은 바탕이라 밝은 픽셀(>60) 수로 본다 ('11' 의 가는 1 도 5픽셀).
#  ✨ 물약을 먹는 순간 칸이 **번쩍인다** → 아이콘 일치도(0.97)·칸 바탕 밝기(40)로 그 프레임을 버린다.
#     📏 평소 아이콘 0.996~1.000 · 바탕 0~39 / 번쩍 0.82~0.989 · 바탕 83~228 / 깨어 있는 화면 0.09~0.29
#  🚫 창 가로가 546 이 아니면 읽지 않는다(None) — 2픽셀 글씨는 늘이거나 줄이면 깨진다.
#     그때는 예전처럼 문구로만 본다.
POTION_HUD_ON    = True
POTION_HUD_W     = 546
POTION_HUD_XY    = (122, 14)        # 물약 그림 윗부분(14x16)의 자리
POTION_HUD_MATCH = 0.97
POTION_HUD_BG    = (119, 122, 15, 26, 40)   # 칸 바탕 (x0, x1, y0, y1, 이보다 밝으면 번쩍)
POTION_NUM_Y     = (31, 36)         # 숫자 줄
POTION_Z_BIG     = (128, 135)       # 백·천의 자리 (= potion_hud_ref.png 의 자리)
POTION_Z_TEN     = (135, 138)
POTION_Z_ONE     = (138, 141)        # 141 부터는 옆 칸의 빛이 번진다(실측 30~95)
POTION_BIG_DIFF  = 60               # ref 와 이만큼 다르면 '다른 픽셀'
POTION_BIG_MIN   = 4                # 다른 픽셀이 이만큼이면 100개 이상
POTION_INK_V     = 60                # 가는 '1' 은 83~117 로 어둡다 · 바탕은 33 이하 (실측)
POTION_INK_MIN   = 3
_POTION_HUD_TPL  = {}


def potion_hud_tpl():
    """(물약 그림, 숫자 없는 자리 그림) — 한 번만 읽는다. 없으면 (None, None)."""
    try:
        if "t" not in _POTION_HUD_TPL:
            import cv2, numpy as np
            a = b = None
            p1 = os.path.join(IMG_DIR, "potion_hud.png")
            p2 = os.path.join(IMG_DIR, "potion_hud_ref.png")
            if os.path.exists(p1) and os.path.exists(p2):
                a = cv2.imdecode(np.fromfile(p1, np.uint8), cv2.IMREAD_COLOR)
                b = cv2.imdecode(np.fromfile(p2, np.uint8), cv2.IMREAD_COLOR)
            _POTION_HUD_TPL["t"] = (a, b)
        return _POTION_HUD_TPL["t"]
    except Exception:
        return None, None


def potion_digits(big, win_w=None):
    """🧪 물약 칸의 **자릿수** → (3 | 2 | 1 | None, 이유).

    3 = 100개 이상 · 2 = 10~99개 · 1 = 0~9개 · None = 못 읽음(이유에 적는다).
    🚫 모르면 None — '적다' 로 단정하지 않는다."""
    try:
        if not POTION_HUD_ON:
            return None, "꺼짐"
        icon, ref = potion_hud_tpl()
        if icon is None or ref is None:
            return None, "그림 없음"
        w = int(win_w if win_w is not None else big.shape[1])
        if abs(w - POTION_HUD_W) > 2:
            return None, "창 %dpx" % w
        import cv2, numpy as np
        x0, y0 = POTION_HUD_XY
        reg = big[y0 - 3:y0 + icon.shape[0] + 3, x0 - 3:x0 + icon.shape[1] + 3]
        if reg.shape[0] < icon.shape[0] or reg.shape[1] < icon.shape[1]:
            return None, "창이 작다"
        _, mx, _, loc = cv2.minMaxLoc(cv2.matchTemplate(reg, icon, cv2.TM_CCOEFF_NORMED))
        if mx < POTION_HUD_MATCH:
            return None, "물약칸 %.2f" % mx
        dx, dy = loc[0] - 3, loc[1] - 3
        bx0, bx1, by0, by1, bmax = POTION_HUD_BG
        if float(big[by0 + dy:by1 + dy, bx0 + dx:bx1 + dx].max(axis=2).mean()) > bmax:
            return None, "번쩍"
        row = big[POTION_NUM_Y[0] + dy:POTION_NUM_Y[1] + dy]
        zb = row[:, POTION_Z_BIG[0] + dx:POTION_Z_BIG[1] + dx]
        if zb.shape != ref.shape:
            return None, "자리 어긋남"
        nb = int((np.abs(zb.astype(np.int16) - ref.astype(np.int16)).max(axis=2)
                  > POTION_BIG_DIFF).sum())
        v = row.max(axis=2) > POTION_INK_V
        nt = int(v[:, POTION_Z_TEN[0] + dx:POTION_Z_TEN[1] + dx].sum())
        no = int(v[:, POTION_Z_ONE[0] + dx:POTION_Z_ONE[1] + dx].sum())
        tag = "백%d 십%d 일%d" % (nb, nt, no)
        if nb >= POTION_BIG_MIN:
            return 3, tag
        if nb == 0 and nt >= POTION_INK_MIN and no >= POTION_INK_MIN:
            return 2, tag
        if nb == 0 and nt == 0 and no >= POTION_INK_MIN:
            return 1, tag
        return None, tag
    except Exception as e:
        return None, "오류 %s" % type(e).__name__


def potion_look(anchor):
    """💧 한 번 찍어서 **문구와 물약 자릿수를 같이** 본다 → (문구 보임?, 점수, 자릿수, 이유)."""
    try:
        got = grab_window(anchor) if anchor else None
        if not got:
            return False, 0.0, None, "못 찍음"
        big = got[0]
        ok, v = _potion0_score(big)
        d, why = potion_digits(big)
        return ok, v, d, why
    except Exception as e:
        return False, 0.0, None, "오류 %s" % type(e).__name__


def potion0_seen(anchor):
    """그 클라 창에서 '체력 회복제가 0개' 문구를 찾는다 → (보임?, 점수).

    문구는 절전 화면 가운데 위쪽에 뜨고 자리가 조금씩 달라 **창 전체**를 본다.
    `grab_window`(PrintWindow)로 그 창을 직접 찍으므로 **가려져 있어도 정확하다**
    (2026-08-29 교훈: 화면 긁기는 런처가 앞에 있으면 엉뚱한 것을 읽는다).

    ⚠ **크기 보정이 필요하다** (2026-10-13 — 로컬에서 안 잡히던 원인).
      그림은 메인의 494×278 창에서 잘랐다. 로컬 클라가 480×270 이면 글자가
      조금 작게 보여 점수가 뚝 떨어진다. 용던고고가 2026-08-27 에 같은 이유로
      0.80~1.25배 보정을 넣었다 — 여기만 빠져 있었다.
      ① 창 가로 비율로 **한 번** 맞춰보고 ② 그래도 모자라면 작은 범위를 훑는다.
      클로드는 이 보정을 빼지 말 것."""
    if not os.path.exists(potion0_img_path()) or not anchor:
        return False, -1.0
    try:
        got = grab_window(anchor)
        if not got:
            return False, 0.0
        return _potion0_score(got[0])
    except Exception:
        return False, 0.0


def _potion0_score(big):
    """찍어둔 화면 `big` 에서 물약 문구 점수 → (보임?, 점수). (`potion0_seen` 의 몸통)"""
    q = potion0_img_path()
    if not os.path.exists(q):
        return False, -1.0
    try:
        import cv2, numpy as np
        thr = potion0_thr()
        _qs = potion0_img_list() or [q]

        def _try(t):
            if (t is None or big.shape[0] < t.shape[0]
                    or big.shape[1] < t.shape[1] or t.shape[0] < 3):
                return -1.0
            return float(cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED).max())

        def _scaled(t0, k):
            if abs(k - 1.0) < 0.02:
                return t0
            w = max(3, int(round(t0.shape[1] * k)))
            h = max(3, int(round(t0.shape[0] * k)))
            return cv2.resize(t0, (w, h),
                              interpolation=cv2.INTER_CUBIC if k > 1
                              else cv2.INTER_AREA)

        # 📏 **창 가로 비율로 한 번만** 맞춘다.
        #    ⚠ 여러 배율을 훑어 '최고값' 을 쓰면 **잡음까지 올라간다** —
        #      실측(2026-10-13, 문구가 없는 16클라): 보정 없음 0.40~0.45 인데
        #      8단계 훑기를 넣으니 **0.49~0.61** 로 올라가 여유가 깎였다.
        #      용던고고는 마름모가 배경에 묻혀 훑기가 필요했지만, 이 문구는
        #      글자가 또렷해 비율 한 번이면 충분하다.
        #    🚫 클로드는 여기에 배율 훑기를 다시 넣지 말 것.
        k0 = big.shape[1] / float(max(1, potion0_meta_w()))
        mx = -1.0
        for _q in _qs:                      # 🖼 견본을 차례로 — 하나라도 넘으면 끝
            t0 = cv2.imdecode(np.fromfile(_q, np.uint8), cv2.IMREAD_COLOR)
            if t0 is None:
                continue
            v = _try(_scaled(t0, k0))
            if v > mx:
                mx = v
            if mx >= thr:
                break
        return (mx >= thr), mx
    except Exception:
        return False, 0.0


def rasta_img_path(j):
    """그림은 메인런처와 **같은 폴더·같은 이름 규칙**을 쓴다 (click_templates/)."""
    return os.path.join(IMG_DIR, f"rasta_{j+1:02d}.png")


def rasta_thr(j):
    try:
        with open(os.path.join(IMG_DIR, f"rasta_{j+1:02d}_thr.json"),
                  encoding="utf-8") as f:
            return float((json.load(f) or {}).get("thr") or RASTA_MATCH)
    except Exception:
        return RASTA_MATCH


class _DeadSlot(tuple):
    """🪟 그 자리의 리니지M 창이 **없다**(팅겼다).

    튜플처럼 풀리지만 **거짓**이라 `if not rc:` 로 걸러낼 수 있다.
    좌표는 -32000(화면 밖) · 손잡이는 0 이라, 캡처하면 빈 그림이고 창 조작은 실패한다.
    🚫 클로드는 이것을 `None` 으로 되돌리지 말 것 — `None` 이면 튜플을 푸는
       사용처 33군데가 전부 터진다 (2026-11-07 실측).
    """
    __slots__ = ()

    def __bool__(self):
        return False


def _grid_fit(wins, xi=0, yi=1):
    """창 목록 → **16칸 자리표** (세로 열우선 01~16). 빈 칸은 `_DeadSlot`.

    ① x 를 묶어 열, y 를 묶어 줄을 만든다 (각각 200px·150px 넘게 떨어지면 다른 묶음)
    ② 창이 많은 순으로 **4열·4줄** 만 남긴다 (여분을 아래/옆에 세워둬도 안 섞인다)
    ③ 창마다 **가장 가까운 열·줄**을 찾아 그 칸에 넣는다 → 빈 칸은 그대로 비어 있다
    ⚠ 16개가 다 있으면 예전과 **똑같은 결과**가 나온다.
    ⚠ 한 열이나 한 줄이 통째로 비면(4개가 같이 팅기면) 격자를 못 세워 None 이다."""
    try:
        if not wins:
            return None
        def _clump(vals, gap):
            out, cur = [], [vals[0]]
            for v in vals[1:]:
                if v - cur[-1] > gap:
                    out.append(cur); cur = [v]
                else:
                    cur.append(v)
            out.append(cur)
            return out
        cols = _clump(sorted(w[xi] for w in wins), 200)
        rows = _clump(sorted(w[yi] for w in wins), 150)
        if len(cols) < 4 or len(rows) < 4:
            return None
        cols = sorted(sorted(cols, key=lambda c: -len(c))[:4], key=min)
        rows = sorted(sorted(rows, key=lambda r: -len(r))[:4], key=min)
        cx = [sum(c) / len(c) for c in cols]
        ry = [sum(r) / len(r) for r in rows]
        wide = len(wins[0])
        hole = _DeadSlot(tuple(-32000 if i in (xi, yi) else 0 for i in range(wide)))
        out = [hole] * 16
        for w in wins:
            ci = min(range(4), key=lambda i: abs(w[xi] - cx[i]))
            ri = min(range(4), key=lambda i: abs(w[yi] - ry[i]))
            if abs(w[xi] - cx[ci]) > 200 or abs(w[yi] - ry[ri]) > 150:
                continue                      # 격자 밖에 세워둔 여분
            k = ci * 4 + ri
            if out[k] is hole:
                out[k] = w
        return out
    except Exception:
        return None


def grid16(wins, xi=0, yi=1):
    """🪟 **자리로** 슬롯을 정한다 — 팅겨서 빈 칸이 생겨도 번호가 안 밀린다."""
    return _grid_fit(wins, xi, yi)


def grid16_old(wins, xi=0, yi=1):
    """창 목록에서 **격자 16개만** 골라 슬롯 순서(01~16, 세로 열우선)로 돌려준다.

    (2026-10-13 사용자 지시: "16개를 초과해도 돌려주고 좌표상으로만 돌려줘.
     아직 정리를 못 해서 **아래에 냅뒀으니까** 아래에 있는 건 신경 안 썼으면.")

    `xi`·`yi` 는 각 항목에서 **x·y 가 몇 번째 칸인지** (자료 모양이 함수마다 다르다).
    ① x 로 묶어 열을 만든다 (200px 넘게 떨어지면 다른 열)
    ② 4개 이상인 열만, 많은 순으로 4열 → 왼→오른쪽 정렬
    ③ 각 열에서 **y 가 작은 것부터 4개** → 아래에 세워둔 여분은 버린다

    ⚠ 16개가 정확히 맞으면 예전과 **같은 결과**다.
    ⚠ 여분을 **오른쪽 5번째 열**로 세우면 그 열이 뽑힐 수 있다 (지금은 '아래' 전제).
    ⚠ 메인런처에 같은 규칙(`_grid16`)이 있다 — **고칠 때 양쪽을 같이 볼 것.**"""
    try:
        if not wins or len(wins) < 16:
            return None
        ws = sorted(wins, key=lambda w: w[xi])
        cols, cur = [], [ws[0]]
        for w in ws[1:]:
            if w[xi] - cur[-1][xi] > 200:
                cols.append(cur); cur = [w]
            else:
                cur.append(w)
        cols.append(cur)
        cols = [c for c in cols if len(c) >= 4]
        if len(cols) < 4:
            return None
        if len(cols) > 4:
            cols = sorted(cols, key=lambda c: -len(c))[:4]
        cols.sort(key=lambda c: min(x[xi] for x in c))
        out = []
        for c in cols:
            out += sorted(c, key=lambda w: w[yi])[:4]
        return out if len(out) == 16 else None
    except Exception:
        return None


def grab_window(coord):
    """그 좌표가 있는 클라 창을 **직접** 캡처한다 (PrintWindow).

    화면을 긁으면(`ImageGrab`) 런처나 다른 창이 앞에 있을 때 그 창이 찍혀
    잘못 판단한다 (2026-08-29 교훈). 이 방식은 가려져 있어도 정확하다.
    ⚠ 메인런처에 같은 함수가 있다 — **고칠 때 양쪽을 같이 볼 것.**"""
    try:
        import win32gui, win32ui, cv2, numpy as np
        from ctypes import windll
        from PIL import Image
        from precise_click import game_window_at
        h = game_window_at(int(coord[0]), int(coord[1]))
        if not h:
            return None
        import ctypes.wintypes
        r = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(h, ctypes.byref(r))
        w, ht = r.right - r.left, r.bottom - r.top
        hdc = win32gui.GetWindowDC(h)
        mfc = win32ui.CreateDCFromHandle(hdc)
        sv = mfc.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(mfc, w, ht)
        sv.SelectObject(bmp)
        windll.user32.PrintWindow(h, sv.GetSafeHdc(), 2)
        info = bmp.GetInfo()
        bits = bmp.GetBitmapBits(True)
        im = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                              bits, "raw", "BGRX", 0, 1)
        try:
            win32gui.DeleteObject(bmp.GetHandle()); sv.DeleteDC()
            mfc.DeleteDC(); win32gui.ReleaseDC(h, hdc)
        except Exception:
            pass
        return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR), (r.left, r.top)
    except Exception:
        return None


# ── 🚪 슬롯 시작 전 '열려 있는 창' 을 ESC 로 닫는다 ──────────────────────
#    2026-10-17 사용자: "처음에 Z 를 실행하고 들어가잖아. 그런데 화면이 인벤토리가
#    열려 있으면 **ESC 를 한 번 누르고** 다음 걸 진행해야 하거든. 지금 버튼이나
#    시간 때문에 저런 상태가 발생하거나 **상점에 들어가 있는 상태**가 발생하고 있어서."
#
#    🚫 **무조건 ESC 를 누르지 않는다** — 창이 없을 때 누르면 시스템 메뉴가 열린다.
#       등록한 그림이 **보일 때만** 누른다.
#    ⚠ 창 종류마다 그림이 한 장씩 필요하다. 소지품 탭줄은 인벤토리에서는 y37,
#      상점 안에서는 y52 라 **같은 그림으로 둘 다 못 잡는다** (실측 0.66).
ESC_MATCH   = 0.70     # 기준 (esc_meta.json 의 thr 가 있으면 그 값)
ESC_BASE_W  = 494      # 그림을 자른 창 가로 — 창 크기가 다르면 이 비율로 맞춘다
ESC_MAX     = 8        # 창 그림 최대 장수
ESC_WAIT    = (0.30, 0.55)   # ESC 를 누른 뒤 창이 닫히기를 기다리는 시간
ESC_TRIES   = 2        # 안 닫히면 한 번 더 (그래도 안 닫히면 그냥 진행한다)
# 🚪 **첫 좌표(절전해제)를 누른 뒤** 화면이 돌아올 때까지 이만큼 기다렸다 본다.
#    절전 화면이 인벤토리를 덮고 있어서 **깨우기 전에는 창이 안 보인다.**
ESC_AFTER_WAKE = (0.9, 1.4)


def esc_meta():
    """{기준, 기준 창 가로} — 없으면 코드 기본값."""
    try:
        with open(os.path.join(IMG_DIR, "esc_meta.json"), encoding="utf-8-sig") as f:
            d = json.load(f) or {}
        return float(d.get("thr") or ESC_MATCH), int(d.get("w") or ESC_BASE_W)
    except Exception:
        return ESC_MATCH, ESC_BASE_W


def esc_img_path(n):
    return os.path.join(IMG_DIR, "esc_%02d.png" % (n + 1))


# 🃏🌫 **다 쓴 카드는 흐려지는 게 아니라 목록 뒤로 밀려 첫 화면에서 사라진다** (2026-12-21 사용자:
#    *"악몽의섬 누르면 라바면 라바 가야하고 전부 다 끝나면 해적섬도 가야하는데 그냥 라바는 생략하고 그때부터 멈춰있어"*).
#    📏 로컬 12-19·12-20 기록: 다 쓴 악몽의섬 '흐림' 0.65·0.69 · 다 쓴 라스타바드 0.63·0.66 — 그런데 그 화면(메인 `_card` 14장)에는
#       그 카드가 **아예 없다** (해적섬부터 시작 · 섬던전.md: *"이용 시간이 끝난 카드는 뒤로 밀린다"*). 점수는 다른 카드에 헛걸린 값이다.
#       → 기준(0.70)을 낮추는 대신: **목록은 떠 있는데(다른 카드가 기준 이상) 그 카드만 첫 화면에 없고, 0.6~0.9초 뒤 다시 찍어도 같으면
#       = 다 쓴 카드**로 본다. 목록이 안 떠 있으면 예전처럼 '모름'.
#    🔓 2026-12-26 — **라스타바드는 여기서 뺀다** (`CARD_SCROLL`). 로컬 화면에 악몽의섬 시간이 1시간 43분 넘게 남았는데
#       (라바·악몽의섬은 시간 공유) 라바 카드만 첫 화면에 없어 '다 씀' 으로 보고 악몽의섬으로 바꿔 갔다 → 목록을 옆으로 밀어 찾는다.
CARD_GONE_ON  = True
CARD_GONE_GAP = (0.6, 0.9)
# 🃏↔ **첫 화면에 없으면 목록을 옆으로 밀어 그림으로 찾는 카드** (2026-12-26 사용자: *"별이 꺼져있어도 그림으로 찾을순없어?"* ·
#    *"카드만해"*). ⭐ 는 상관없다 (그림은 카드 제목 글자만 본다). 끝까지 밀어도 없으면 **그 슬롯만 중단** — 바꿔 타지 않는다.
#    자물쇠까지 보이는 잠긴 카드는 예전처럼 '잠김'.  좌표는 전부 546x307 창 기준.
#    🏴 2027-01-02 — **악몽의섬도 밀어 찾는다** (사용자: *"해적섬은 맨 나중에 해달라고 했는데 계속 악몽의섬이나 라바 앞에서
#       실행된다"*). 📏 로컬 화면: 첫 화면이 오만·라스타바드·해적섬…이라 악몽의섬은 **둘째 화면**이었는데
#       '첫 화면에 없다 = 다 쓴 카드' 로 보고 해적섬으로 갔다.
CARD_SCROLL      = ("라스타바드", "악몽의섬")
CARD_TIME_ROW    = (199, 214)      # 카드 밑 남은 시간 줄 (546x307 · '이용 시간 완료' 를 본다)
CARD_SCROLL_MAX  = 5
CARD_SCROLL_FROM = (452, 505)      # 미는 시작 x
CARD_SCROLL_DIST = (245, 285)      # 미는 길이
CARD_SCROLL_Y    = (128, 168)      # 카드 그림 높이 (아래 시간 줄의 ⊕ 는 안 닿는다)
CARD_SCROLL_WAIT = (0.9, 1.3)      # 민 뒤 멈출 때까지
CARD_SCROLL_SAME = 0.02            # 제목 줄에서 바뀐 점이 이 비율 밑 = 끝까지 밀었다
CARD_SCROLL_DARK = 0.75            # 왼쪽 탭 줄이 이 비율 밑으로 어두워지면 = 누르기로 먹어 확인창이 떴다
# 🚪🖥 **악몽의섬 — 화면을 덮은 창이 있으면 ESC 로 닫고 시작한다** (2026-12-21 사용자: *"악몽의섬할때 화면에 뭔가 켜져 잇거나
#    다른거 클릭되어있으면은 너가 취소하고 처음부터 눌러줘야하는데 … 상점이나 그러면 악몽의섬을 들어갈수가없어서 못들어가는 경우가 태반"*).
#    예전 창 닫기(`esc_01·02`)는 가방 탭줄·상점 한 줄 두 장뿐이라 창고·다른 창은 그대로 두고 진행했다.
#    덮었나 = ① 오른쪽 위 단추 줄(`dcs_hud` · 런처와 같은 그림) < 0.60 **또는** ② 던전 창 왼쪽 탭(`dgwin_tabs`) ≥ 0.80
#             **또는** ③ ≡ 메뉴 판(`xreg_menu`) ≥ 0.85 → ESC (최대 3번 · 0.35~0.6초 뒤 다시 찍어 같을 때만).
#    📏 `dcs_hud` — 필드 131장 0.81↑ · 월드던전 창 0.41~0.81 · 상점 0.43 · 창고 0.34 · 가방 0.28~0.34 · 보석 창 0.26.
#       `dgwin_tabs`(546 창에서 자른 '시련/파티/시즌 던전' 탭 76x84) — 월드던전 14장 0.99~1.00 · 특수던전 20장 0.99 ·
#       그 밖의 화면 410장 최고 0.34.
#    🚫 어두우면(로딩·절전) · 절전 그림이 보이면 누르지 않는다. 3번에도 안 닫히면 예전처럼 그대로 진행한다.
HUD_CLEAN_ON   = True
HUD_CLEAN_KEYS = ("토요일_악몽의섬",)
HUD_MATCH      = 0.60
HUD_BOX        = (420, 0, 546, 42)      # 546x307 창 기준
HUD_ESC_MAX    = 3
HUD_DARK       = 22                     # 화면 평균 밝기가 이보다 낮으면 로딩·절전 — 누르지 않는다
DGWIN_TPL      = "dgwin_tabs"
DGWIN_BOX      = (0, 70, 110, 190)
DGWIN_MATCH    = 0.80
# 🔁 **카드 목록이 안 떠 있으면 한 번만 처음(칸2)부터 다시** (같은 날 같은 말씀 — *"취소하고 처음부터 눌러줘야"*).
#    칸6(카드)에서 갈 카드를 못 정했는데 **월드던전 카드가 하나도 안 보이면** = 앞 칸(≡·던전·월드 탭)이 씹혔다:
#    · 던전 창은 떠 있다(특수던전 탭 등) → 칸5(월드 탭)만 다시
#    · 아니면 덮은 창을 ESC 로 정리하고 칸2~5 를 다시 → 칸6 을 한 번 더.  같은 슬롯은 `CARD_REDO_COOL` 초 안에 한 번만.
CARD_REDO_ON   = True
CARD_REDO_COOL = 600
_GRAY_T = {}


def _gray_tpl(name):
    """click_templates 의 그림을 흑백으로 (바뀌면 다시 읽는다) — 없으면 None."""
    try:
        import cv2, numpy as np
        p = os.path.join(IMG_DIR, name + ".png")
        if not os.path.exists(p):
            return None
        mt = os.path.getmtime(p)
        c = _GRAY_T.get(name)
        if c and c[1] == mt:
            return c[0]
        t = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        if t is None:
            return None
        g = cv2.cvtColor(t, cv2.COLOR_BGR2GRAY)
        _GRAY_T[name] = (g, mt)
        return g
    except Exception:
        return None


def _box_score(big, name, box):
    """546 창으로 맞춘 뒤 box 안에서 그 그림의 최고 점수 (흑백) — 못 재면 None."""
    try:
        import cv2
        tg = _gray_tpl(name)
        if tg is None or big is None:
            return None
        b = big
        if b.shape[1] != 546:
            b = cv2.resize(b, (546, max(1, int(round(b.shape[0] * 546.0 / b.shape[1])))))
        x0, y0, x1, y1 = box
        r = cv2.cvtColor(b[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
        if r.shape[0] < tg.shape[0] or r.shape[1] < tg.shape[1]:
            return None
        return float(cv2.matchTemplate(r, tg, cv2.TM_CCOEFF_NORMED).max())
    except Exception:
        return None


def screen_cover(big):
    """🚪 화면을 덮은 창이 있나 → (덮였나 True/False · 모르면 None, 설명)."""
    h = _box_score(big, "dcs_hud", HUD_BOX)
    if h is None:
        return None, u"오른쪽 위 단추 그림 없음"
    d = _box_score(big, DGWIN_TPL, DGWIN_BOX)
    m = menu_open_score(big)
    why = []
    if h < HUD_MATCH:
        why.append(u"오른쪽 위 단추 %.2f" % h)
    if d is not None and d >= DGWIN_MATCH:
        why.append(u"던전 창 %.2f" % d)
    if m >= MENU_MATCH:
        why.append(u"≡ 메뉴 %.2f" % m)
    if why:
        return True, u" · ".join(why)
    return False, u"단추 %.2f" % h


def _card_band(big):
    """카드 제목 줄 띠 → (띠, 띠 x 시작, 세로 배율, 기준)."""
    area, thr, _c, base = card_meta()
    H, W = big.shape[:2]
    kx = (W / base[0]) if (base and base[0] > 0) else 1.0
    ky = (H / base[1]) if (base and base[1] > 0) else 1.0
    bx0 = 0
    band = big
    if area:
        dx, dy, w, h = area
        bx0, by0 = max(0, int(dx * kx)), max(0, int(dy * ky))
        bx1, by1 = min(W, int((dx + w) * kx)), min(H, int((dy + h) * ky))
        if bx1 - bx0 > 8 and by1 - by0 > 8:
            band = big[by0:by1, bx0:bx1]
    return band, bx0, ky, thr


def _card_score(band, ky, name):
    """띠 안에서 그 카드(덧판 포함)의 최고 점수."""
    import cv2, numpy as np
    best = -1.0
    for _p in card_img_all(name):
        t0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
        if t0 is None:
            continue
        for k in (ky, ky * 0.97, ky * 1.03, 1.0):
            th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
            if th < 4 or tw < 4 or th > band.shape[0] or tw > band.shape[1]:
                continue
            t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
            best = max(best, float(cv2.matchTemplate(band, t2, cv2.TM_CCOEFF_NORMED).max()))
    return best


def card_list_seen(big):
    """🃏 월드던전 카드 목록이 떠 있나 → (떴나, 가장 잘 맞은 카드, 점수). 등록된 카드 중 하나라도 기준 이상이면 떴다."""
    try:
        band, _bx, ky, thr = _card_band(big)
        top = (u"", -1.0)
        for nm in card_list():
            v = _card_score(band, ky, nm)
            if v > top[1]:
                top = (nm, v)
            if v >= thr:
                return True, nm, v
        return False, top[0], top[1]
    except Exception:
        return None, u"", -1.0


def card_here(big, name):
    """🃏 그 카드가 **지금 화면에** 있나 → (있나, 점수). 흐려도 자물쇠까지 보이면 '있다'(잠긴 카드)."""
    try:
        import cv2, numpy as np
        band, bx0, ky, thr = _card_band(big)
        best = (-1.0, 0)
        for _p in card_img_all(name):
            t0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
            if t0 is None:
                continue
            for k in (ky, ky * 0.97, ky * 1.03, 1.0):
                th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
                if th < 4 or tw < 4 or th > band.shape[0] or tw > band.shape[1]:
                    continue
                t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
                _mn, mx, _ml, ml = cv2.minMaxLoc(cv2.matchTemplate(band, t2, cv2.TM_CCOEFF_NORMED))
                if mx > best[0]:
                    best = (float(mx), bx0 + ml[0] + tw // 2)
        if best[0] >= thr:
            return True, best[0]
        if best[0] >= CARD_DIM_MIN and card_is_locked(big, best[1])[0]:
            return True, best[0]
        return False, best[0]
    except Exception:
        return False, -1.0


def card_left_light(big):
    """🃏 안 밀리는 왼쪽 탭 줄의 밝기 — 확인창이 뜨면 화면이 어두워진다."""
    H, W = big.shape[:2]
    return float(big[int(55 * H / 307.0):int(290 * H / 307.0), :int(85 * W / 546.0)].mean())


def card_strip_same(a, b):
    """🃏 밀기 앞뒤의 카드 제목 줄이 그대로인가 (= 끝까지 밀었다)."""
    try:
        import cv2
        x, y = _card_band(a)[0], _card_band(b)[0]
        if x.shape != y.shape:
            return False
        d = cv2.absdiff(cv2.cvtColor(x, cv2.COLOR_BGR2GRAY), cv2.cvtColor(y, cv2.COLOR_BGR2GRAY))
        return float((d > 30).mean()) < CARD_SCROLL_SAME
    except Exception:
        return False


def card_gone(name, anchor, big=None):
    """🃏🌫 목록은 떠 있는데 **그 카드만 첫 화면에 없다** → 다 쓴 카드(뒤로 밀림)면 설명 · 아니면 ''.
    두 번(0.6~0.9초 간격) 찍어 둘 다 같을 때만."""
    if not CARD_GONE_ON or not anchor:
        return u""
    try:
        if big is None:
            got = grab_window(anchor)
            if not got:
                return u""
            big = got[0]
        seen, who, sv = card_list_seen(big)
        if not seen:
            return u""
        band, _bx, ky, thr = _card_band(big)
        s1 = _card_score(band, ky, name)
        if s1 >= thr:
            return u""
        time.sleep(random.uniform(*CARD_GONE_GAP))
        got2 = grab_window(anchor)
        if not got2:
            return u""
        b2 = got2[0]
        seen2, who2, sv2 = card_list_seen(b2)
        band2, _bx2, ky2, thr2 = _card_band(b2)
        s2 = _card_score(band2, ky2, name)
        if not seen2 or s2 >= thr2:
            return u""
        _card_save(b2, u"gone_%s" % name)
        return (u"첫 화면에 없다 — 목록은 떠 있다(%s %.2f) · '%s' %.2f→%.2f → 다 쓴 카드(뒤로 밀림)"
                % (who2, sv2, name, max(s1, 0), max(s2, 0)))
    except Exception:
        return u""


def esc_list():
    return [p for p in (esc_img_path(n) for n in range(ESC_MAX)) if os.path.exists(p)]


def esc_win_open(anchor):
    """그 클라에 **ESC 로 닫을 창**이 열려 있나 → (열림?, 점수, 어느 그림).

    `grab_window`(PrintWindow)로 그 창을 직접 찍으므로 가려져 있어도 정확하다."""
    ps = esc_list()
    if not ps or not anchor:
        return False, -1.0, ""
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return False, 0.0, ""
        big = got[0]
        thr, bw = esc_meta()
        k = big.shape[1] / float(bw or ESC_BASE_W)
        best, who = 0.0, ""
        for p in ps:
            t = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            if t is None:
                continue
            if abs(k - 1.0) > 0.01:
                t = cv2.resize(t, (max(3, int(t.shape[1] * k)),
                                   max(3, int(t.shape[0] * k))))
            if big.shape[0] < t.shape[0] or big.shape[1] < t.shape[1]:
                continue
            s = float(cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED).max())
            if s > best:
                best, who = s, os.path.basename(p)
        return (best >= thr), best, who
    except Exception:
        return False, 0.0, ""


def card_meta():
    """🃏 카드 공통 설정 — 찾을 범위(제목 줄)와 기준값."""
    try:
        with open(os.path.join(IMG_DIR, "card_meta.json"), encoding="utf-8") as f:
            d = json.load(f) or {}
        a = d.get("area") or {}
        return ((int(a["dx"]), int(a["dy"]), int(a["w"]), int(a["h"])),
                float(d.get("thr") or 0.80), list(d.get("cards") or []),
                (float(d.get("w") or 0), float(d.get("h") or 0)))
    except Exception:
        return None, 0.80, [], (0.0, 0.0)


def card_img_path(name):
    return os.path.join(IMG_DIR, f"card_{name}.png")


def card_list():
    """등록된 카드 이름들."""
    import glob
    out = []
    for p in glob.glob(os.path.join(IMG_DIR, "card_*.png")):
        n = os.path.basename(p)[5:-4]
        # 🃏 `card_<이름>_2.png` 같은 **덧판**은 같은 카드의 다른 판이라 따로 세지 않는다
        if n and not (len(n) > 2 and n[-2] == "_" and n[-1].isdigit()):
            out.append(n)
    return sorted(out)


def card_img_all(name):
    """🃏 그 카드의 그림 **전부** — 기본 + 덧판(`card_<이름>_2.png` …).

    📏 **클라마다 카드 글자가 조금씩 다르게 그려진다** (2026-11-05 실측:
       #01 에서 자른 그림이 다른 클라에서 **0.84** 까지 떨어졌다).
       여러 클라에서 한 장씩 잘라두면 **하나라도 맞으면 찾은 것**이라 여유가 커진다.
       (용던고고가 그림을 여러 장 두는 것과 같은 방식)"""
    import glob
    ps = [card_img_path(name)]
    ps += sorted(glob.glob(os.path.join(IMG_DIR, "card_%s_[0-9].png" % name)))
    return [p for p in ps if os.path.exists(p)]


def card_find(name, anchor):
    """🃏 그 클라 창에서 **이름이 맞는 카드**를 찾는다 → (화면x, 화면y, 점수).

    월드던전 목록은 **순서도 내용도 통째로 바뀐다** (2026-10-04 실측: 하루 만에
    6장이 전부 다른 던전으로 바뀌었다). 그래서 좌표로 누르면 엉뚱한 데 들어간다.
    제목 줄(`card_meta.json` 의 area)만 훑으므로 빠르고 헛걸림이 적다.
    실측: 진짜 0.997~1.000 · 헛걸림(다른 카드·다른 클라) 0.76 → 기준 0.80."""
    q = card_img_path(name)
    if not name or not os.path.exists(q) or not anchor:
        return None, None, -1.0
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return None, None, 0.0
        big, (ox, oy) = got
        H, W = big.shape[:2]
        area, thr, _c, base = card_meta()
        # 📏 **창 크기가 달라도 맞게** — 그림·범위를 그 비율로 늘린다 (2026-11-05).
        #    옛 메타는 491x276 기준이었는데 창이 546x307 로 커져 **범위 왼쪽이 잘려**
        #    `오만과 신념의 탑` 이 0.619 로 안 잡혔다. 로컬 창 크기가 달라도 같은 문제다.
        kx = ky = 1.0
        if base and base[0] > 0 and base[1] > 0:
            kx, ky = W / base[0], H / base[1]
        if area:
            dx, dy, w, h = area
            x0, y0 = max(0, int(dx * kx)), max(0, int(dy * ky))
            x1 = min(W, int((dx + w) * kx)); y1 = min(H, int((dy + h) * ky))
            if x1 - x0 > 8 and y1 - y0 > 8:
                big = big[y0:y1, x0:x1]
                ox += x0; oy += y0
        best = (-1.0, None, None)
        for _p in card_img_all(name):          # 기본 + 덧판 — 하나라도 맞으면 된다
            tpl0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
            if tpl0 is None:
                continue
            for k in (ky, ky * 0.97, ky * 1.03, 1.0):  # 창 비율 둘레로 조금 훑는다
                th, tw = int(round(tpl0.shape[0] * k)), int(round(tpl0.shape[1] * k))
                if th < 4 or tw < 4 or th > big.shape[0] or tw > big.shape[1]:
                    continue
                tpl = tpl0 if abs(k - 1.0) < 1e-6 else cv2.resize(tpl0, (tw, th))
                res = cv2.matchTemplate(big, tpl, cv2.TM_CCOEFF_NORMED)
                _mn, mx, _ml, ml = cv2.minMaxLoc(res)
                if mx > best[0]:
                    best = (float(mx), ml, (tw, th))
        if best[1] is None:
            return None, None, 0.0
        mx, ml, (tw, th) = best
        if mx < thr:
            return None, None, float(mx)
        return (ox + ml[0] + tw // 2, oy + ml[1] + th // 2, float(mx))
    except Exception:
        return None, None, 0.0


def card_lock_meta():
    """🔒 자물쇠를 찾을 자리와 기준 — `card_meta.json` 의 `lock`."""
    try:
        with open(os.path.join(IMG_DIR, "card_meta.json"), encoding="utf-8") as f:
            d = json.load(f) or {}
        a = d.get("lock") or {}
        return (int(a.get("dy") or 100), int(a.get("h") or 60),
                int(a.get("halfw") or 40), float(a.get("thr") or 0.60),
                (float(d.get("w") or 0), float(d.get("h") or 0)))
    except Exception:
        return 100, 60, 40, 0.60, (0.0, 0.0)


def card_is_locked(big, cx):
    """🔒 그 카드가 **잠겨 있나** (카드 가운데 x 를 받는다) → (잠김, 점수).

    📏 실측 2026-11-05 — 잠김 **0.812~1.000**(29건) · 열림 **0.180~0.345**(5건).
       기준 0.60 이면 여유 0.47. 🚫 색(빨강 픽셀)으로 재지 말 것 —
       불타는 카드 그림(오만과신념의탑)이 잠긴 카드보다 빨간 픽셀이 더 많았다.
    판단이 불가능하면 **(False, -1)** — 막지 않는다 (안전한 쪽)."""
    try:
        import cv2, numpy as np
        q = os.path.join(IMG_DIR, "card_lock.png")
        if not os.path.exists(q):
            return False, -1.0
        dy, hh, hw, thr, base = card_lock_meta()
        H, W = big.shape[:2]
        ky = (H / base[1]) if (base and base[1] > 0) else 1.0
        kx = (W / base[0]) if (base and base[0] > 0) else 1.0
        y0, y1 = int(dy * ky), int((dy + hh) * ky)
        x0, x1 = int(cx - hw * kx), int(cx + hw * kx)
        band = big[max(0, y0):min(H, y1), max(0, x0):min(W, x1)]
        t0 = cv2.imdecode(np.fromfile(q, np.uint8), cv2.IMREAD_COLOR)
        if t0 is None or band.size == 0:
            return False, -1.0
        best = -1.0
        for k in (ky, ky * 0.97, ky * 1.03, 1.0):
            th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
            if th < 6 or tw < 6 or th > band.shape[0] or tw > band.shape[1]:
                continue
            t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
            best = max(best, float(cv2.matchTemplate(
                band, t2, cv2.TM_CCOEFF_NORMED).max()))
        return (best >= thr), best
    except Exception:
        return False, -1.0


def card_used_up(big, cx):
    """⌛ 그 카드 밑 글이 빨간 **'이용 시간 완료'** 인가 (카드 가운데 x).
    📏 저장된 카드 183장 — 완료 33장: 빨강 84↑·흰 32↓ / 남은 150장: 흰 58↑. (자물쇠로는 안 잡힌다)"""
    try:
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        a = big[int(CARD_TIME_ROW[0] * ky):int(CARD_TIME_ROW[1] * ky),
                max(0, int(cx - 34 * kx)):min(W, int(cx + 34 * kx))].astype(int)
        B, G, R = a[..., 0], a[..., 1], a[..., 2]
        red = int(((R >= 110) & (G <= 60) & (B <= 60)).sum())
        white = int(((B >= 150) & (G >= 150) & (R >= 150)).sum())
        return red >= 60 * kx * ky and white < 45 * kx * ky
    except Exception:
        return False


def card_open_one(name, anchor):
    """🔒 그 카드가 **지금 들어갈 수 있나** → (열림, 설명).

    돌려주는 값: `True` 열림 · `False` 잠김 · `None` **판단 못 함**(화면에 없음 등).
    🚫 `None` 일 때는 막지 않는다 — 모를 때는 예전처럼 간다 (안전한 쪽)."""
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return None, u"창을 못 찍었다"
        big, (ox, oy) = got
        H, W = big.shape[:2]
        area, thr, _c, base = card_meta()
        kx = (W / base[0]) if (base and base[0] > 0) else 1.0
        ky = (H / base[1]) if (base and base[1] > 0) else 1.0
        bx0 = 0
        band = big
        if area:
            dx, dy, w, h = area
            bx0, by0 = max(0, int(dx * kx)), max(0, int(dy * ky))
            bx1, by1 = min(W, int((dx + w) * kx)), min(H, int((dy + h) * ky))
            if bx1 - bx0 > 8 and by1 - by0 > 8:
                band = big[by0:by1, bx0:bx1]
        best = (-1.0, None, None)
        for _p in card_img_all(name):
            t0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
            if t0 is None:
                continue
            for k in (ky, ky * 0.97, ky * 1.03, 1.0):
                th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
                if th < 4 or tw < 4 or th > band.shape[0] or tw > band.shape[1]:
                    continue
                t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
                _mn, mx, _ml, ml = cv2.minMaxLoc(
                    cv2.matchTemplate(band, t2, cv2.TM_CCOEFF_NORMED))
                if mx > best[0]:
                    best = (float(mx), ml, (tw, th))
        if best[1] is None or best[0] < thr:
            if name in CARD_SCROLL:
                # 🃏↔ 안 보인다고 '다 씀' 이 아니다 (부르기 전에 목록을 밀어 찾는다) — 흐리고 자물쇠가 보일 때만 잠김
                if best[1] is not None and best[0] >= CARD_DIM_MIN:
                    lk, lv = card_is_locked(big, bx0 + best[1][0] + best[2][0] // 2)
                    if lk:
                        return False, u"흐림 %.2f·자물쇠 %.2f" % (best[0], lv)
                return None, u"화면에서 못 찾음 (최고 %.2f)" % max(best[0], 0)
            _gn = card_gone(name, anchor, big)       # 🃏🌫 목록은 떴는데 이 카드만 없다 = 다 쓴 카드 (2026-12-21)
            if _gn:
                return False, _gn
            return None, u"화면에서 못 찾음 (최고 %.2f)" % max(best[0], 0)
        cx = bx0 + best[1][0] + best[2][0] // 2
        if card_used_up(big, cx):
            return False, u"이용 시간 완료"
        lk, lv = card_is_locked(big, cx)
        if lv < 0:
            return None, u"자물쇠를 못 쟀다"
        return (not lk), u"자물쇠 %.2f" % lv
    except Exception as e:
        return None, u"오류 %s" % e


def _card_save(big, tag):
    """🃏 판단이 애매했던 카드 화면을 남긴다 (`%LOCALAPPDATA%\\MoonAI\\click_templates\\_card` · 최근 40장)."""
    try:
        import cv2, glob
        d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI", "click_templates", "_card")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, time.strftime("%m%d_%H%M%S") + "_" + tag + ".png")
        ok, buf = cv2.imencode(".png", big)
        if ok:
            buf.tofile(p)
        for q in sorted(glob.glob(os.path.join(d, "*.png")), key=os.path.getmtime)[:-40]:
            try:
                os.remove(q)
            except Exception:
                pass
    except Exception:
        pass


_MENU_T = {}
_TP_T = {}


def step_small(big):
    """👣 화면 변화 비교용 — 반 크기(273x153) 흑백 · 살짝 흐림."""
    try:
        import cv2
        g = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(cv2.resize(g, (273, 153), interpolation=cv2.INTER_AREA), (3, 3), 0)
    except Exception:
        return None


def step_diff(a, b):
    """👣 두 화면에서 STEP_PIX 넘게 바뀐 점의 비율 (0~1)."""
    try:
        import cv2
        return float((cv2.absdiff(a, b) > STEP_PIX).mean())
    except Exception:
        return 1.0


def step_loading(g):
    """👣 로딩·검은 화면 같다 (어둡거나 밋밋하다)."""
    try:
        return float(g.mean()) < 22 or float(g.std()) < 10
    except Exception:
        return False


# 🟢 **깨어 있는 사냥 화면도 '실행중'** (2026-12-13 사용자: *"지금 해적섬 사냥중이니까 이것도 사냥중일때에는
#    절전이 해제된상태일때는 실행중으로 해줘"*). 슬롯판 '실행중' 은 왼쪽 위 장소 이름 칸으로 보는데 그 칸은
#    **절전 화면에서만** 보이고 깨어 있으면 퀘스트 창 등에 가려 '실행' 으로 돌아갔다.
#    깨어 있을 때: 미니맵 아래 **흰 'Zone' 글자가 제자리**(창에 안 가림 · Safety 의 파란 글자는 안 맞는다) +
#    그 왼쪽에 **초록/주황 남은 시간**(03:59) = 시간제 던전 안 → 어느 던전인지는 **그 슬롯을 마지막으로 돌린 던전**
#    (`slot_dun_get` · `INSIDE_AWAKE_FRESH` 안 · 슬롯판 탭과 같을 때만).
#    📏 저장 화면 2,920장 중 흰 Zone 보임 211장: 시계 점 100↑ 115장(전부 시간제 던전) · 0 95장
#       (흑기사 전투기지처럼 시계 없는 곳 · 확인창이 떠 화면이 어두워진 때) · Safety Zone 은 0장(흰 Zone 이 안 맞는다).
INSIDE_AWAKE       = True
INSIDE_AWAKE_ZONE  = 0.75
INSIDE_AWAKE_CLOCK = 30
INSIDE_AWAKE_FRESH = 6 * 3600


def inside_awake(big):
    """🟢 깨어 있는 화면에서 시간제 던전 안인가 → (True/False, Zone 점수, 시계 점)."""
    try:
        import numpy as np
        v, cx, cy = rasta_tp_score(big, "zone_word", (440, 118, 546, 152))
        if v < INSIDE_AWAKE_ZONE or cx is None:
            return False, v, 0
        sv, sb = zone_safety(big)
        if sv >= AUTO_SAFE_V and sb >= AUTO_SAFE_BLUE:
            return False, v, 0
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        left, top = cx - 11.5, cy - 5.5
        x0, x1 = 408, left - 38
        if x1 <= x0 + 5:
            return False, v, 0
        cut = big[int((top - 4) * ky):int((top + 14) * ky), int(x0 * kx):int(x1 * kx)]
        if cut.size == 0:
            return False, v, 0
        g = int(np.count_nonzero(green_mask(cut) | orange_mask(cut)) / max(1e-6, kx * ky))
        return g >= INSIDE_AWAKE_CLOCK, v, g
    except Exception:
        return False, -1.0, 0


def zone_safety(big):
    """🏘 미니맵 아래 'Safety Zone'(파란 글자) → (점수, 파란 기운). 못 보면 (-1, 0)."""
    try:
        import cv2, numpy as np
        v, x, y = rasta_tp_score(big, "zone_safety", (430, 115, 546, 155))
        if v < 0 or x is None:
            return -1.0, 0.0
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        p = big[int((y - 5.5) * ky):int((y + 5.5) * ky), int((x - 13.5) * kx):int((x + 13.5) * kx)].astype(float)
        if p.size == 0:
            return v, 0.0
        g = p.sum(2)
        m = g >= np.percentile(g, 75)
        B, G, R = p[..., 0][m], p[..., 1][m], p[..., 2][m]
        return v, float(np.mean((B - R) / (B + G + R + 1)))
    except Exception:
        return -1.0, 0.0


def rasta_tp_score(big, name, box):
    """🗡🌀 (점수, 546 기준 가운데 x, y) — 못 보면 (-1, None, None)."""
    try:
        import cv2, numpy as np
        p = os.path.join(IMG_DIR, name + ".png")
        mt = os.path.getmtime(p)
        if _TP_T.get(name, (None,))[0] != mt:
            _TP_T[name] = (mt, cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR))
        t = _TP_T[name][1]
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        x0, y0, x1, y1 = box
        a = big[int(y0 * ky):int(y1 * ky), int(x0 * kx):int(x1 * kx)]
        if abs(kx - 1) > 0.02:
            t = cv2.resize(t, (max(4, int(t.shape[1] * kx)), max(4, int(t.shape[0] * ky))))
        if a.shape[0] < t.shape[0] or a.shape[1] < t.shape[1]:
            return -1.0, None, None
        r = cv2.matchTemplate(a, t, cv2.TM_CCOEFF_NORMED)
        _, v, _, ml = cv2.minMaxLoc(r)
        return float(v), x0 + (ml[0] + t.shape[1] / 2.0) / kx, y0 + (ml[1] + t.shape[0] / 2.0) / ky
    except Exception:
        return -1.0, None, None


def menu_open_score(big):
    """☰ ≡ 메뉴 판이 열려 있나 — 저울 아이콘 점수 (못 보면 -1)."""
    try:
        import cv2, numpy as np
        p = os.path.join(IMG_DIR, MENU_TPL + ".png")
        mt = os.path.getmtime(p)
        if _MENU_T.get("mt") != mt:
            _MENU_T["t"] = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            _MENU_T["mt"] = mt
        t = _MENU_T.get("t")
        if t is None or big is None:
            return -1.0
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        x0, y0, x1, y1 = MENU_BOX
        a = big[int(y0 * ky):int(y1 * ky), int(x0 * kx):int(x1 * kx)]
        if abs(kx - 1) > 0.02:
            t = cv2.resize(t, (max(4, int(t.shape[1] * kx)), max(4, int(t.shape[0] * ky))))
        if a.shape[0] < t.shape[0] or a.shape[1] < t.shape[1]:
            return -1.0
        return float(cv2.matchTemplate(a, t, cv2.TM_CCOEFF_NORMED).max())
    except Exception:
        return -1.0


def card_pick_open(names, anchor):
    """🃏 우선순위대로 보고 **잠기지 않은 첫 카드** → (이름, 설명).

    창을 **한 번만** 찍어 전부 본다 (카드마다 다시 찍으면 느리다).
    전부 잠겼으면 (None, 이유) — 부르는 쪽이 그 슬롯을 중단한다."""
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return None, u"창을 못 찍었다"
        big, (ox, oy) = got
        H, W = big.shape[:2]
        area, thr, _c, base = card_meta()
        kx = (W / base[0]) if (base and base[0] > 0) else 1.0
        ky = (H / base[1]) if (base and base[1] > 0) else 1.0
        bx0 = by0 = 0
        band = big
        if area:
            dx, dy, w, h = area
            bx0, by0 = max(0, int(dx * kx)), max(0, int(dy * ky))
            bx1, by1 = min(W, int((dx + w) * kx)), min(H, int((dy + h) * ky))
            if bx1 - bx0 > 8 and by1 - by0 > 8:
                band = big[by0:by1, bx0:bx1]
        seen = []
        for nm in names:
            best = (-1.0, None, None)
            for _p in card_img_all(nm):
                t0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
                if t0 is None:
                    continue
                for k in (ky, ky * 0.97, ky * 1.03, 1.0):
                    th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
                    if th < 4 or tw < 4 or th > band.shape[0] or tw > band.shape[1]:
                        continue
                    t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
                    _mn, mx, _ml, ml = cv2.minMaxLoc(
                        cv2.matchTemplate(band, t2, cv2.TM_CCOEFF_NORMED))
                    if mx > best[0]:
                        best = (float(mx), ml, (tw, th))
            if best[1] is not None and CARD_DIM_MIN <= best[0] < thr:
                # 🔒🌫 흐린 카드 — 자물쇠가 보이면 잠긴 것 (2026-12-12)
                cx = bx0 + best[1][0] + best[2][0] // 2
                lk, lv = card_is_locked(big, cx)
                if lk:
                    seen.append(u"%s 🔒(흐림 %.2f·자물쇠 %.2f)" % (nm, best[0], lv))
                    continue
                # 자물쇠가 안 보이면 잠깐 뒤 다시 찍어 본다 — 덜 뜬 목록이면 점수가 바뀌고, 잠겨 흐린 카드면 그대로다
                _card_save(big, u"dim_%s" % nm)
                time.sleep(0.75)
                s2 = -1.0
                try:
                    got2 = grab_window(anchor)
                    if got2:
                        b2 = got2[0]
                        band2 = b2[by0:by0 + band.shape[0], bx0:bx0 + band.shape[1]] if band is not big else b2
                        if band2.shape[:2] == band.shape[:2]:
                            for _p in card_img_all(nm):
                                t0 = cv2.imdecode(np.fromfile(_p, np.uint8), cv2.IMREAD_COLOR)
                                if t0 is None:
                                    continue
                                for k in (ky, ky * 0.97, ky * 1.03, 1.0):
                                    th, tw = int(round(t0.shape[0] * k)), int(round(t0.shape[1] * k))
                                    if th < 4 or tw < 4 or th > band2.shape[0] or tw > band2.shape[1]:
                                        continue
                                    t2 = t0 if abs(k - 1.0) < 1e-6 else cv2.resize(t0, (tw, th))
                                    s2 = max(s2, float(cv2.matchTemplate(band2, t2, cv2.TM_CCOEFF_NORMED).max()))
                except Exception:
                    s2 = -1.0
                if CARD_DIM_MIN <= s2 < thr and abs(s2 - best[0]) <= CARD_DIM_SAME:
                    seen.append(u"%s 🔒(흐림 두 번 %.2f→%.2f·자물쇠 %.2f)" % (nm, best[0], s2, lv))
                    continue
                seen.append(u"%s 없음(흐림 %.2f→%.2f·자물쇠 %.2f)" % (nm, best[0], s2, lv))
                continue
            if best[1] is None or best[0] < thr:
                seen.append(u"%s 없음(%.2f)" % (nm, max(best[0], 0)))
                continue
            cx = bx0 + best[1][0] + best[2][0] // 2
            if card_used_up(big, cx):
                seen.append(u"%s 🔒(이용 시간 완료)" % nm)
                continue
            lk, lv = card_is_locked(big, cx)
            if lk:
                seen.append(u"%s 🔒(%.2f)" % (nm, lv))
                continue
            return nm, u"우선순위 — %s 열림(%.2f·자물쇠 %.2f)%s" % (
                nm, best[0], lv, (u" · 앞의 것: " + u" ".join(seen)) if seen else u"")
        return None, u"쓸 수 있는 카드가 없다 — " + u" ".join(seen)
    except Exception as e:
        return None, u"오류 %s" % e


# 🗡 **라스타바드 그림·📐 범위를 자른 그때의 창 가로** (2026-11-07).
#   창을 491 → 546 으로 키우면서(11-03) 좌표는 역산했는데 **그림·범위는 그대로**
#   둬서 1.112배 어긋나 있었다. 섬 실행기에는 `img_k` 같은 보정이 한 줄도 없었다.
#   👉 이 값만 두면 **그림을 다시 안 자르고도** 어느 창 크기에서나 맞는다
#      (런처의 `IMG_BASE_W` 와 같은 방식).
#   ⚠ 그림을 **546 창에서 다시 받으면** 이 값을 546 으로 바꿔야 한다.
RASTA_BASE_W = 491
#   창 크기 비율은 딱 맞지 않을 수 있다(테두리·HUD 가 비례하지 않는다) →
#   그 둘레로 조금 흔들어 보고 **가장 잘 맞는 것**을 쓴다.
#   🚫 용던고고처럼 0.80~1.25 를 넓게 훑지 말 것 — 라스타바드는 '똑같이 생긴 큐브
#      둘 중 하나' 를 고르는 일이라 넓게 훑으면 헛걸림이 올라간다.
RASTA_K_STEPS = (1.00, 0.94, 1.06)


def rasta_base_w(j):
    """칸 j 의 그림·📐 범위를 **어느 창 가로에서** 잘랐나.

    🧭 `rasta_NN_meta.json` 의 `w` — 없으면 `RASTA_BASE_W`(491, 옛 판).
       칸마다 다를 수 있다 (칸28·31 은 546 에서 다시 잘랐고 나머지는 491 판).
    🚫 이 파일을 지우면 그 칸이 491 로 되돌아가 배율이 1.112 배 어긋난다."""
    try:
        p = os.path.join(IMG_DIR, f"rasta_{j+1:02d}_meta.json")
        with open(p, encoding="utf-8") as f:
            w = int((json.load(f) or {}).get("w") or 0)
        if w > 0:
            return w
    except Exception:
        pass
    return RASTA_BASE_W


def rasta_k(win_w, j=None):
    """창 가로 → 그림·범위에 곱할 배율 (기준 창과 같으면 1.0)."""
    try:
        base = rasta_base_w(j) if j is not None else RASTA_BASE_W
        return max(0.5, min(2.5, float(win_w) / float(base)))
    except Exception:
        return 1.0


def rasta_tpl(j, k=1.0):
    """칸 j 의 그림을 읽어 배율 k 로 맞춘다 (한글 경로 → `imdecode`)."""
    import cv2, numpy as np
    q = rasta_img_path(j)
    t = cv2.imdecode(np.fromfile(q, np.uint8), cv2.IMREAD_COLOR)
    if t is None:
        return None
    if abs(k - 1.0) > 0.01:
        w2 = max(2, int(round(t.shape[1] * k)))
        h2 = max(2, int(round(t.shape[0] * k)))
        t = cv2.resize(t, (w2, h2),
                       interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    return t


def rasta_best_res(j, big, k0):
    """배율을 몇 개 흔들어 보고 **최고점이 가장 높은 것**을 돌려준다.

    → (res, 그림) · 못 읽으면 (None, None).
    ⚠ 배율마다 `res` 크기가 다르므로 **고른 배율의 res 로만** 후보를 뽑아야 한다."""
    import cv2
    best = None
    for f in RASTA_K_STEPS:
        t = rasta_tpl(j, k0 * f)
        if t is None:
            continue
        if big.shape[0] < t.shape[0] or big.shape[1] < t.shape[1]:
            continue
        r = cv2.matchTemplate(big, t, cv2.TM_CCOEFF_NORMED)
        m = float(r.max())
        if best is None or m > best[0]:
            best = (m, r, t)
    if best is None:
        return None, None
    return best[1], best[2]


def rasta_area_path(j):
    """📐 칸 j 의 '그림을 찾을 범위' 파일 — 클라 창 왼쪽위 기준 {dx,dy,w,h}."""
    return os.path.join(IMG_DIR, f"rasta_{j+1:02d}_area.json")


def rasta_area(j):
    """정해둔 범위 (dx, dy, w, h) — 없으면 None (창 전체에서 찾는다)."""
    try:
        with open(rasta_area_path(j), encoding="utf-8") as f:
            a = json.load(f) or {}
        if int(a.get("w") or 0) > 0 and int(a.get("h") or 0) > 0:
            return (int(a.get("dx") or 0), int(a.get("dy") or 0),
                    int(a["w"]), int(a["h"]))
    except Exception:
        pass
    return None


def rasta_crop(j, big):
    """📐 범위가 정해져 있으면 **그 안만** 잘라 돌려준다 → (그림, 왼쪽, 위).

    🚫 범위를 쓰는 이유 — 작은 글자는 **창 전체를 훑으면 헛걸림이 진짜만큼 높다.**
       실측(2026-10-04, 16클라): '암살군왕의 큐브' 진짜 0.53 · 헛걸림 0.40~0.58
       → 범위를 130x70 으로 좁히니 헛걸림 0.19 (여유 0.34).
       용던고고가 18x17 마름모를 0.55 로 쓰는 비결이 이것이다.
    ⚠ 범위 **밖으로 넓히지 않는다** — 용던고고는 못 찾으면 창 전체로 넓히는데,
       라스타바드는 '똑같이 생긴 큐브 둘 중 하나 고르기' 라서 넓히면 틀린 것을
       누른다. 못 찾으면 그냥 못 찾은 것으로 두고 그 슬롯을 멈춘다."""
    a = rasta_area(j)
    if not a:
        return big, 0, 0
    #   🗡 **창 크기 비율로 늘린다** (2026-11-07) — 범위는 `RASTA_BASE_W` 창에서
    #      잡은 것이다. 창이 커지면 게임 UI 도 비례해 커지므로 범위도 같이 늘려야
    #      한다. 실측: 546 창에서 `(150,40) 240x170` → `(167,44) 267x189`.
    #      🚫 이 보정을 빼지 말 것 — 빼면 대상이 범위 밖으로 나가 못 찾는다.
    _k = rasta_k(big.shape[1], j)
    dx, dy, w, h = [int(round(v * _k)) for v in a]
    H, W = big.shape[:2]
    x0, y0 = max(0, dx), max(0, dy)
    x1, y1 = min(W, dx + w), min(H, dy + h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return big, 0, 0          # 범위가 망가졌으면 창 전체로 (안전)
    return big[y0:y1, x0:x1], x0, y0


def rasta_find_all(j, anchor):
    """칸 j 의 그림 후보를 **전부** 돌려준다 → ([(x, y, 점수), …], 최고점수).

    🔍 확인 버튼이 "몇 개 잡혔고 어느 것이 맨 위인가"를 보여주는 데 쓴다.
    암살군왕/마수군왕 큐브처럼 **비슷한 그림이 둘** 있을 때 꼭 필요하다."""
    q = rasta_img_path(j)
    if not os.path.exists(q) or not anchor:
        return [], -1.0
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return [], 0.0
        big, (ox, oy) = got
        _k = rasta_k(big.shape[1], j)           # 🗡 창 크기 보정 (크롭 **전**에 잰다)
        big, _cx, _cy = rasta_crop(j, big)      # 📐 정해둔 범위 안만 본다
        ox += _cx; oy += _cy
        res, tpl = rasta_best_res(j, big, _k)
        if res is None:
            return [], 0.0
        thr = rasta_thr(j)
        mx = float(res.max())
        th, tw = tpl.shape[0], tpl.shape[1]
        out, used = [], []
        ys, xs = np.where(res >= thr)
        for x, y in sorted(zip(xs, ys), key=lambda c: -float(res[c[1], c[0]])):
            # 같은 것을 여러 번 세지 않게, 이미 담은 것 주변은 건너뛴다
            if any(abs(int(x) - u[0]) < tw and abs(int(y) - u[1]) < th for u in used):
                continue
            used.append((int(x), int(y)))
            out.append((ox + int(x) + tw // 2, oy + int(y) + th // 2,
                        float(res[y, x])))
        out.sort(key=lambda c: (c[1], c[0]))      # 위에서 아래로
        return out, mx
    except Exception:
        return [], 0.0


# 🗡 **똑같이 생긴 포털 둘 — '짝의 위치' 로 위쪽(암살군왕)을 가린다** (2026-11-14 사고).
#    사용자: *"너 처음부터 암살군왕 포털을 안 찍었어 … **포털 두 개 중에 아래 걸 찍었어**"*
#    예전에는 기준을 넘는 것 중 '맨 위' 를 골랐다. 그런데 위쪽(암살군왕)이 이펙트에
#    가려 **하나만** 잡히면 그 하나(= 아래 마수군왕)를 눌렀다 → 야수 조련실로 들어갔다.
#    📏 두 포털의 간격은 늘 같다 — 546 창에서 마수군왕 = 암살군왕 + **(+49, +24)**
#       (11-07 화면 둘: (174,72)↔(223,96) · (354,145)↔(403,170)).
#    그래서 강하게 잡힌 것 C 의 **왼쪽위 짝 자리**와 **오른쪽아래 짝 자리**를 본다:
#       오른쪽아래에 짝이 있다 → C 가 위(암살군왕)        → C 를 누른다
#       왼쪽위에 짝이 있다     → C 가 아래(마수군왕)      → **왼쪽위 짝**을 누른다
#       어느 쪽도 안 보인다    → 모른다 → 누르지 않고 다시 본다 (끝내 모르면 슬롯 중단)
#    짝은 자리를 알고 보므로 낮은 점수(`RASTA_PAIR_SOFT`)로도 알아본다 — 가려져 흐려도 잡힌다.
#    설정은 `rasta_NN_meta.json` 의 `"pair": [49, 24]` (그 그림을 자른 창 기준).
#    🚫 '하나만 보이면 그것을 누른다' 로 되돌리지 말 것 — 엉뚱한 사냥터로 들어간다.
RASTA_PAIR_SOFT   = 0.45     # 짝 자리의 점수가 이보다 높으면 '짝이 있다'
RASTA_PAIR_MARGIN = 0.08     # 한쪽이 다른 쪽보다 이만큼 높아야 인정
RASTA_PAIR_TOL    = 7        # 짝 자리 둘레 몇 px 을 보나 (546 창 기준)
RASTA_PAIR_TRIES  = 8        # 모르겠으면 이만큼까지 다시 본다 (이펙트가 걷히기를)


# 🚶 **포털이 멀면 눌러도 바로 안 들어간다 — 걸어간 뒤에 확인창이 뜬다** (2026-11-14 실측).
#    #04: 위쪽 포털(암살군왕)을 **맞게 눌렀는데** 캐릭터가 걸어가는 중이었고(8초 뒤 화면에서
#    포털이 228px 가까워져 있었다), 다음 칸(확인창)이 4초만 보고 '못 찾음' 으로 끝났다.
#    그래서 `rasta_NN_meta.json` 에 `"next": true` 가 있는 칸은, 누른 뒤
#       **다음 칸의 그림(확인창)이 보일 때까지** 기다리고 (`RASTA_NEXT_WAIT` 초씩)
#       안 보이면 **포털을 다시 찾아 다시 누른다** (가까워졌으니 이번엔 먹는다 · `RASTA_NEXT_CLICKS` 번)
#    확인창이 보이면 즉시 넘어간다. 다음 칸은 평소대로 그 확인창을 찾아 누른다.
#    🚫 다시 누를 때도 **짝 판정을 다시 한다** — 못 가리면 누르지 않고 더 기다린다.
RASTA_NEXT_WAIT   = (4.5, 6.0)
RASTA_NEXT_CLICKS = 4
RASTA_NEXT_POLL   = (0.5, 0.8)
# 🚪 다음 칸이 **👁 확인(지하 통제실)** 이면 맵을 불러오는 시간까지 기다린다 (2026-11-28 사용자:
#    *"33번이야 그 앞에서 멈췄어 통제실을 들어가지 못했어"*). 입구를 눌렀는데 못 들어가면
#    예전엔 다시 누르지 않고 34번이 25초 기다리다 멈췄다 → 이제 입구를 다시 찾아 다시 누른다.
#    맵을 불러오는 동안은 입구가 안 보이므로 누르지 않는다.
RASTA_NEXT_WAIT_SEE = (8.0, 10.0)
# 👥 **입구 앞에 다른 캐릭터가 서 있으면 다시 누를 때 자리를 바꾼다** (2026-12-05 · 19번 컴퓨터 2번 클라 —
#    통제실 입구(33번) 앞 누를 자리에 다른 캐릭터("윈다7")가 서 있어 그 캐릭터를 눌렀고, 다시 누를 때도
#    **같은 자리만** 눌러 끝까지 못 들어갔다 · 사용자: *"그 앞을 찍어도 된다 한번에 안되면 두어번 더 찍으면 되자나"*).
#    다시 누를 때마다 `RASTA_RE_SPOTS` 의 다음 자리(처음 누른 자리에서 떨어짐 · 546 창 기준) + 작은 흔들림.
#    입구 그림이 캐릭터·이름표에 가려 **안 보이면** 그 칸의 '걸어가기'(meta.nudge · 33번은 ↑)로 조금 걸어가
#    다시 찾는다 (`RASTA_RE_NUDGE` 번까지) — 예전엔 그냥 기다리다 '포털도 확인창도 안 보인다' 로 끝났다.
RASTA_RE_SPOTS = [(0, 0), (-20, 6), (20, 6), (0, 15), (-13, 13), (13, 13)]
RASTA_RE_JIT   = 3
RASTA_RE_NUDGE = 2
# 👥🚶 **눌러도 못 들어가면 방향키로 걸어 들어간다** (2026-12-26 · 걸어 들어가는 입구 = 다음 칸이 👁 인 33번)
#    📏 로컬 화면: 실패는 전부 누를 자리(입구 표시 +0,+29)에 **남의 캐릭터·이름**이 있었다 → 그 사람만 선택되고
#       캐릭터는 안 움직였다. 모든 컴퓨터 기록: 처음 자리 22번 중 14번 · (-20,+6) 6번 중 2번 ·
#       (+20,+6)·(0,+15) 는 3번씩 **0번**. 키로 걸으면 아무도 안 누른다.
RASTA_WALK_STEPS   = 10             # 한 번에 최대 몇 걸음
RASTA_WALK_STEP    = (0.22, 0.38)   # 한 걸음(초)
RASTA_WALK_SETTLE  = (0.60, 0.90)   # 걸은 뒤 화면이 따라오기까지
RASTA_CHAR_AT      = (0.50, 0.48)   # 내 캐릭터 자리 (창 안 비율 — 화면 가운데)
RASTA_WALK_NEAR    = 14             # 546 창 기준 — 이 안이면 문 앞이다 → ↑ 로 밀고 들어간다
#    걸어 들어가는 입구를 다시 누를 때의 자리 — 아래쪽(0번 성공) 대신 사람 머리 위·옆
RASTA_RE_SPOTS_SEE = [(0, 0), (-20, 6), (0, -10), (22, -6)]


def rasta_dir(dx, dy):
    """화면에서 (dx, dy) 쪽 → 8방향 글자 (y 는 아래가 +)."""
    a = math.atan2(-dy, dx)
    return ["→", "↗", "↑", "↖", "←", "↙", "↓", "↘"][int(round(a / (math.pi / 4))) % 8]


def rasta_short(key, slot, j):
    """🗡 '첫 포털만' 버전에서 그 칸을 어떻게 하나 → "" | "skip" | "see" (j 는 0부터).

    라스타바드 슬롯(칸26~35 에 그림 설정)이고 `rasta_to == 1` 일 때만 값이 있다."""
    try:
        if key != RASTA_KEY or int((slot or {}).get("rasta_to") or 0) != 1:
            return ""
        a, b = RASTA_RANGE
        if not any(a <= int(k) + 1 <= b
                   for k in ((slot or {}).get("rasta") or {}) if str(k).isdigit()):
            return ""
        n = j + 1
        if RASTA_SHORT_SKIP[0] <= n <= RASTA_SHORT_SKIP[1]:
            return "skip"
        if n == RASTA_SHORT_SEE:
            return "see"
    except Exception:
        pass
    return ""


def rasta_nudge(j):
    """그 칸의 '못 찾으면 걸어가기' (방향, 최소초, 최대초, 횟수) — 없으면 None."""
    try:
        p = os.path.join(IMG_DIR, f"rasta_{j+1:02d}_meta.json")
        with open(p, encoding="utf-8") as f:
            ng = (json.load(f) or {}).get("nudge")
        if ng and len(ng) >= 4 and ng[0] in ("↑", "↓", "←", "→", "↖", "↗", "↙", "↘"):
            lo, hi, n = float(ng[1]), float(ng[2]), int(ng[3])
            if 0 < lo <= hi <= 1.5 and 0 < n <= 6:
                return ng[0], lo, hi, n
    except Exception:
        pass
    return None


def rasta_next_wait(j):
    """그 칸을 누른 뒤 **다음 칸 그림이 뜰 때까지 기다리나** (`meta.next`)."""
    try:
        p = os.path.join(IMG_DIR, f"rasta_{j+1:02d}_meta.json")
        with open(p, encoding="utf-8") as f:
            return bool((json.load(f) or {}).get("next"))
    except Exception:
        return False


def rasta_pair(j):
    """그 칸의 '짝 간격' (dx, dy) — 없으면 None."""
    try:
        p = os.path.join(IMG_DIR, f"rasta_{j+1:02d}_meta.json")
        with open(p, encoding="utf-8") as f:
            pr = (json.load(f) or {}).get("pair")
        if pr and len(pr) >= 2 and (pr[0] or pr[1]):
            return float(pr[0]), float(pr[1])
    except Exception:
        pass
    return None


def rasta_find_pair(j, anchor, pair):
    """🗡 짝 간격으로 **위쪽 포털**을 찾는다 → (화면x, 화면y, 점수, 설명).

    못 가리면 (None, None, 최고점수, 이유). 누를지 말지는 부르는 쪽이 정한다."""
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return None, None, 0.0, u"창을 못 찍었다"
        big, (ox, oy) = got
        _w0 = big.shape[1]
        _k = rasta_k(_w0, j)
        big, _cx, _cy = rasta_crop(j, big)
        ox += _cx; oy += _cy
        res, tpl = rasta_best_res(j, big, _k)
        if res is None:
            return None, None, 0.0, u"그림을 못 댔다"
        thr = rasta_thr(j)
        mx = float(res.max())
        th, tw = tpl.shape[0], tpl.shape[1]
        ks = _w0 / float(rasta_base_w(j) or _w0)
        px, py = pair[0] * ks, pair[1] * ks
        tol = max(3, int(round(RASTA_PAIR_TOL * ks)))
        H, W = res.shape[:2]

        def peak(cx, cy):
            x0, x1 = int(round(cx)) - tol, int(round(cx)) + tol + 1
            y0, y1 = int(round(cy)) - tol, int(round(cy)) + tol + 1
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(W, x1), min(H, y1)
            if x1 <= x0 or y1 <= y0:
                return -1.0, None
            sub = res[y0:y1, x0:x1]
            _i = int(sub.argmax())
            yy, xx = divmod(_i, sub.shape[1])
            return float(sub[yy, xx]), (x0 + xx, y0 + yy)

        ys, xs = np.where(res >= thr)
        if len(xs) == 0:
            return None, None, mx, u"기준을 넘는 포털이 없다"
        cand, _used = [], []
        for _x, _y in sorted(zip(xs, ys), key=lambda c: -float(res[c[1], c[0]])):
            _x, _y = int(_x), int(_y)
            if any(abs(_x - u[0]) < tw and abs(_y - u[1]) < th for u in _used):
                continue
            _used.append((_x, _y))
            cand.append((_x, _y, float(res[_y, _x])))
        notes = []
        for (cx, cy, cv) in cand:
            uv, up = peak(cx - px, cy - py)          # 왼쪽위 짝 자리
            dv, dp = peak(cx + px, cy + py)          # 오른쪽아래 짝 자리
            notes.append(u"(%d,%d) %.2f ↖%.2f ↘%.2f" % (cx, cy, cv, uv, dv))
            if dv >= RASTA_PAIR_SOFT and dv >= uv + RASTA_PAIR_MARGIN:
                return (ox + cx + tw // 2, oy + cy + th // 2, cv,
                        u"위쪽이다 — 오른쪽아래에 짝이 있다 · " + notes[-1])
            if uv >= RASTA_PAIR_SOFT and uv >= dv + RASTA_PAIR_MARGIN:
                #   C 는 아래쪽이다 → 위쪽 짝을 누른다. 짝이 또렷하면 그 자리,
                #   흐리면(가려짐) 간격으로 계산한 자리.
                if uv >= thr and up:
                    tx, ty = up
                else:
                    tx, ty = int(round(cx - px)), int(round(cy - py))
                return (ox + tx + tw // 2, oy + ty + th // 2, uv,
                        u"아래쪽이 잡혔다 → **왼쪽위 짝(위쪽 포털)** 을 누른다 · " + notes[-1])
        return None, None, mx, u"짝을 못 봤다(어느 쪽인지 모른다) · " + u" / ".join(notes[:3])
    except Exception as e:
        return None, None, 0.0, u"오류 %s" % e


def rasta_find(j, anchor, pick="top"):
    """칸 j 의 그림을 그 클라 창 안에서 찾는다 → (화면x, 화면y, 점수).

    **둘 중 하나 고르기**: 기준을 넘는 후보를 다 모아 `pick` 으로 고른다
    (사용자 선택: "항상 위(또는 왼쪽) 것").
      top  = 맨 위 · left = 맨 왼쪽 · best = 점수 1등
    ⚠ `cv2.imread` 는 한글 경로를 조용히 못 읽는다 → `imdecode` 를 쓴다 (2026-08-27).
    """
    q = rasta_img_path(j)
    if not os.path.exists(q) or not anchor:
        return None, None, -1.0
    try:
        import cv2, numpy as np
        got = grab_window(anchor)
        if not got:
            return None, None, 0.0
        big, (ox, oy) = got
        _k = rasta_k(big.shape[1], j)           # 🗡 창 크기 보정 (크롭 **전**에 잰다)
        big, _cx, _cy = rasta_crop(j, big)      # 📐 정해둔 범위 안만 본다
        ox += _cx; oy += _cy
        res, tpl = rasta_best_res(j, big, _k)
        if res is None:
            return None, None, 0.0
        thr = rasta_thr(j)
        mx = float(res.max())
        ys, xs = np.where(res >= thr)
        if len(xs) == 0:
            return None, None, mx
        th, tw = tpl.shape[0], tpl.shape[1]
        # 🔎 **덩어리로 묶는다** — 글자 하나에 픽셀 수십 개가 걸리는데, 예전엔 그
        #    픽셀을 전부 후보로 놓고 (y,x) 로 정렬해 **가장자리**를 집었다.
        #    그래서 점수가 낮게 나오고(실측 0.582 → 0.430) 누르는 자리도 어긋났다.
        #    점수가 높은 것부터 보면서, 이미 담은 것 주변(그림 크기 안)은 건너뛴다.
        cand, _used = [], []
        for _x, _y in sorted(zip(xs, ys), key=lambda c: -float(res[c[1], c[0]])):
            _x, _y = int(_x), int(_y)
            if any(abs(_x - u[0]) < tw and abs(_y - u[1]) < th for u in _used):
                continue
            _used.append((_x, _y))
            cand.append((_x, _y, float(res[_y, _x])))
        if pick == "left":
            cand.sort(key=lambda c: (c[0], c[1]))
        elif pick == "best":
            cand.sort(key=lambda c: -c[2])
        else:                                  # top (기본)
            cand.sort(key=lambda c: (c[1], c[0]))
        x, y, v = cand[0]
        return ox + x + tw // 2, oy + y + th // 2, v
    except Exception:
        return None, None, 0.0




def clicks_for(key):
    return CLICKS_BY_KEY.get(key, CLICKS)

def labels_for(key):
    n = clicks_for(key)
    if n == CLICKS:
        return CLICK_LABELS
    # 반복에서만 누르는 칸은 🏦 를 붙여 좌표 등록 화면에서 바로 구분되게 한다
    return [(f"🏦창고{i+1}" if is_repeat_only(key, i + 1) else f"클릭{i+1}")
            for i in range(n)]

DUNGEONS = [
    {"key": "수금_오만의탑",   "label": "수~금\n오만의탑",   "color": "#e67e22"},
    {"key": "토요일_악몽의섬", "label": "토요일\n악몽의섬",   "color": "#8e44ad"},
    {"key": "월요일_잊혀진섬", "label": "월요일\n잊혀진섬",   "color": "#2980b9"},
    {"key": "화요일_에카",     "label": "화요일\n  에카  ",   "color": "#27ae60"},
    {"key": "귀환주문서",      "label": "귀환\n주문서",       "color": "#c0392b"},
    {"key": "카매사오기",      "label": "카매\n사오기",       "color": "#1a5276"},
]

# 🚫 지금 안 쓰는 던전 — 탭을 만들지 않는다 (2026-09-20 사용자 지시).
# ⚠ DUNGEONS 목록 자체에서 빼면 **번호가 밀려** 런처가 부르는 던전이 달라진다
#   (런처는 던전을 번호로 넘긴다). 그래서 목록은 그대로 두고 '안 그리기'만 한다.
#   던전을 콕 집어 열면(번호 지정) 숨긴 것도 열린다.
HIDE_DUNGEONS = ("귀환주문서", "카매사오기")

# 클릭 대신 마우스 이동만 할 좌표 인덱스 (던전키: {인덱스, ...})
MOVE_ONLY_INDICES = {
    "카매사오기": {1},  # 클릭2는 이동만
}

# (2026-08-09) 좌표 클릭 사이 간격을 전체적으로 12~17% 늦춘다 —
# 초반은 잘 되는데 뒤로 갈수록 클릭이 씹히는 것 같다는 사용자 피드백.
SLOW_MIN, SLOW_MAX = 1.12, 1.17


def slow_factor():
    """클릭 간격에 곱할 배율 (12~17% 랜덤 지연)."""
    return random.uniform(SLOW_MIN, SLOW_MAX)


# 클릭 방식 — 메인런처 [🖱 클릭방식] 버튼과 같은 설정을 따라간다 (coords.json).
#   False(기본) = 커서를 그 좌표로 옮겨 SendInput 으로 한 번에 클릭 (예전 방식, 확실)
#   True        = 창에 메시지만 보냄 (커서 안 씀)
# 클릭은 '마우스 분리'(SendInput) 하나만 쓴다 — 창에 메시지 보내는 방식은 없앴다
NO_CURSOR_CLICK = False


def click_at(x, y):
    """좌표 클릭 — [이동+누름+뗌]을 SendInput 으로 한 번에 (마우스 분리).
    사용자가 마우스를 움직여도 클릭은 지정 좌표에 정확히 찍힌다."""
    pyautogui.click(x, y)
    return "cursor"


def today():
    return datetime.date.today().isoformat()

def load_counts():
    try:
        with open(COUNT_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_counts(data):
    with open(COUNT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# 🛡 창을 열 때의 `_` 키 값 — 저장할 때 '이 창이 바꾼 것' 만 가리는 데 쓴다.
#    (2026-10-04 사고: 창이 열려 있는 동안 밖에서 고친 프리셋이 통째로 되돌아갔다)
_LOADED_UNDER = {}


_LV2_CHECKED = False


def load_cfg():
    global _LOADED_UNDER, _LV2_CHECKED
    # 📐 퍼플 창 모양이 바뀌었으면(상단바 44 · 옆 바 52) **읽기 전에** 좌표를 한 번 옮긴다 (2026-12-22 · `layout_v2.py`).
    #    여러 창이 같이 떠도 잠금 파일로 한 번만 · 파일 안 `_layout_v: 2` 가 있으면 아무것도 안 한다.
    if not _LV2_CHECKED:
        _LV2_CHECKED = True
        try:
            import layout_v2 as _lv2
            _lv2.run_island_file(CONFIG_FILE)    # 🚫 repeat_log 에는 안 쓴다 (런처가 '섬 실행기가 돌았다' 로 본다) — layout_v2_log.txt 에 남는다
        except Exception:
            pass
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}
    try:
        _LOADED_UNDER = json.loads(json.dumps(
            {k: v for k, v in data.items() if k.startswith("_")},
            ensure_ascii=False))
    except Exception:
        _LOADED_UNDER = {}
    for d in DUNGEONS:
        n = clicks_for(d["key"])
        if d["key"] not in data:
            data[d["key"]] = [{"name": "미등록", "coords": [None]*n}
                               for _ in range(SLOTS)]
        else:
            # 기존 좌표 배열이 짧으면 해당 던전의 좌표 수만큼 패딩
            for slot in data[d["key"]]:
                coords = slot.get("coords", [])
                while len(coords) < n:
                    coords.append(None)
                slot["coords"] = coords
    return data

SAVE_KEYS = None  # 이 창이 소유한 던전 키 — 단독 창은 자기 던전만 파일에 반영

def save_cfg(cfg):
    # 여러 창이 동시에 열려 있어도 서로의 데이터를 지우지 않도록,
    # 디스크 최신본을 다시 읽어 이 창이 소유한 키만 덮어쓴다 (전체 덮어쓰기 금지)
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            disk = json.load(f)
    except Exception:
        disk = {}
    # ⚠ `_` 로 시작하는 설정 키는 여기서 쓰지 않는다 — 아래에서 '바꾼 것만' 가린다.
    #    (SAVE_KEYS 가 비면 list(cfg) 에 `_presets` 가 섞여 들어와, 예전엔 여기서
    #     그냥 덮어써버렸다 — 2026-10-04)
    keys = [k for k in (list(SAVE_KEYS) if SAVE_KEYS else list(cfg.keys()))
            if not str(k).startswith("_")]
    for k in keys:
        if k in cfg:
            disk[k] = cfg[k]
    # 🛡 `_presets` 같은 설정 키는 **이 창이 실제로 바꾼 것만** 쓴다.
    #    예전엔 무조건 메모리 값으로 덮어써서, 창이 열려 있는 동안 밖에서
    #    (또는 다른 창에서) 고친 프리셋이 **통째로 옛 값으로 되돌아갔다**
    #    (2026-10-04 사용자: "내가 전부 다 바꿨는데 네가 다시 전부 되돌려버렸는데").
    #    **클로드는 이 보호를 없애지 말 것 — 무조건 덮어쓰기로 되돌리지 말 것.**
    for k in [x for x in cfg if x.startswith("_") and x not in keys]:
        try:
            _same = (json.dumps(cfg[k], ensure_ascii=False, sort_keys=True)
                     == json.dumps(_LOADED_UNDER.get(k), ensure_ascii=False,
                                   sort_keys=True))
        except Exception:
            _same = False
        if _same and k in disk:
            continue          # 이 창은 안 건드렸다 → 디스크 것을 그대로 둔다
        disk[k] = cfg[k]
        try:                  # 이제부터는 이 값이 '연 시점' 이다
            _LOADED_UNDER[k] = json.loads(json.dumps(cfg[k], ensure_ascii=False))
        except Exception:
            pass
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(disk, f, ensure_ascii=False, indent=2)


class CoordOverlay(tk.Toplevel):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.overrideredirect(True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(str(sw) + "x" + str(sh) + "+0+0")
        self.attributes("-alpha", 0.3)
        self.attributes("-topmost", True)
        self.lift()
        self.focus_force()
        self.configure(bg="black")
        c = tk.Canvas(self, bg="black", highlightthickness=0)
        c.pack(fill="both", expand=True)
        # 안내문 — 프리셋 좌표 찍기 모드도 지원하고, 실패해도 오버레이가 죽지 않게
        lbl = "위치를 클릭하세요   (ESC: 취소)"
        try:
            pm = getattr(app, "_preset_pick", None)
            if pm:
                lbl = ("프리셋 — 클릭 " + str(pm.get("jx", 0) + 1) +
                       " 번을 바꿀 위치를 클릭하세요   (ESC: 취소)")
            else:
                si  = app._reg_slot_idx
                ci  = app._reg_click_idx
                key = app._reg_key
                name = app.cfg[key][si].get("name", "#" + str(si + 1))
                lbl = "[" + str(name) + "]  " + labels_for(key)[ci] + " 위치를 클릭하세요   (ESC: 취소)"
        except Exception:
            pass
        c.create_text(sw // 2, 60, text=lbl, fill="white", font=("맑은 고딕", 14))
        c.bind("<ButtonPress-1>", self._on_click)
        self.bind("<ButtonPress-1>", self._on_click)      # 캔버스 밖 클릭도 처리
        for w in (self, c):
            w.bind("<Escape>", self._cancel)

    def _cancel(self, _e=None):
        try: self.destroy()
        except Exception: pass
        app = self.app
        try:
            if getattr(app, "_preset_pick", None):
                app._preset_pick = None
                w = getattr(app, "_preset_win", None)
                if w and w.winfo_exists():
                    w.deiconify(); w.lift()
                app._status.set("좌표 찍기 취소")
        except Exception:
            pass
        try: app.deiconify()
        except Exception: pass

    def _on_click(self, e):
        x, y = e.x_root, e.y_root
        self.destroy(); self.update_idletasks()
        self.app.on_coord(x, y)

class MoveOverlay(tk.Toplevel):
    def __init__(self, app, step):
        super().__init__()
        self.app  = app
        self.step = step
        self.overrideredirect(True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        self.attributes("-alpha", 0.3)
        self.attributes("-topmost", True)
        self.lift(); self.focus_force()
        self.configure(bg="black")
        c = tk.Canvas(self, bg="black", highlightthickness=0)
        c.pack(fill="both", expand=True)
        lbl = ("이전 기준점을 클릭하세요  (ESC: 취소)"
               if step == 1 else "새 위치를 클릭하세요  (ESC: 취소)")
        c.create_text(sw//2, 60, text=lbl, fill="white", font=("맑은 고딕", 14))
        c.bind("<ButtonPress-1>", self._on_click)
        self.bind("<Escape>", lambda e: [self.destroy(), app.deiconify()])

    def _on_click(self, e):
        x, y = e.x, e.y
        self.destroy(); self.update_idletasks()
        self.app.on_move_coord(self.step, x, y)


class BatchOverlay(tk.Toplevel):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.overrideredirect(True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        self.attributes("-alpha", 0.3)
        self.attributes("-topmost", True)
        self.lift(); self.focus_force()
        self.configure(bg="black")
        c = tk.Canvas(self, bg="black", highlightthickness=0)
        c.pack(fill="both", expand=True)
        idx = app._batch_idx
        _bl = labels_for(app._batch_key)
        lbl = f"[{_bl[idx]}] 위치 클릭  ({idx+1}/{len(_bl)})  —  ESC: 취소"
        c.create_text(sw//2, 60, text=lbl, fill="white", font=("맑은 고딕", 14))
        c.bind("<ButtonPress-1>", self._on_click)
        self.bind("<Escape>", lambda e: [self.destroy(), app.deiconify()])

    def _on_click(self, e):
        x, y = e.x, e.y
        self.destroy(); self.update_idletasks()
        self.app.on_batch_coord(x, y)


class RastaGrabOverlay(tk.Toplevel):
    """🖼 화면을 **드래그**해 그 사각형을 돌려준다 (라스타바드 그림 자르기).

    ⚠ 메인런처의 `_PotionAreaOverlay` 와 **똑같은 방식**으로 만들었다 —
    그게 이 환경에서 확실히 동작하는 것이 확인된 구현이다 (2026-10-03).
    내가 처음 만든 것은 아래 셋이 달라서 **드래그해도 아무 일도 안 났다**:
      · `e.x`(위젯 좌표)를 썼다 → **`e.x_root`(화면 좌표)** 를 써야 한다
      · `destroy()` 직후 그 자리에서 콜백을 불렀다 → **`app.after(150, …)`** 로
        창을 닫은 뒤 앱 쪽에서 불러야 한다 (예외가 나면 조용히 묻힌다)
      · 안내 글자가 작아 떴는지도 몰랐다 → **가운데 큰 글자**
    **클로드는 이 구현을 바꾸지 말 것.**"""

    def __init__(self, app, on_done, note=""):
        super().__init__()
        self.app, self.on_done = app, on_done
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.35)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        self.configure(bg="black")
        self._start = None
        self._rect = None
        tk.Label(self,
                 text=((note or "그림으로 쓸 곳") + " — 드래그하세요" + chr(10)
                       + "ESC = 취소"),
                 font=("맑은 고딕", 18, "bold"), fg="white", bg="black",
                 justify="center").place(relx=0.5, rely=0.5, anchor="center")
        self._canvas = tk.Canvas(self, bg="black", highlightthickness=0)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self._canvas.bind("<ButtonPress-1>", self._on_press)
        self._canvas.bind("<B1-Motion>", self._on_drag)
        self._canvas.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Escape>", self._cancel)
        self.focus_force()

    def _on_press(self, e):
        self._start = (e.x_root, e.y_root)
        if self._rect:
            self._canvas.delete(self._rect)

    def _on_drag(self, e):
        if not self._start:
            return
        if self._rect:
            self._canvas.delete(self._rect)
        x0, y0 = self._start
        self._rect = self._canvas.create_rectangle(
            x0, y0, e.x_root, e.y_root, outline="yellow", width=2)

    def _on_release(self, e):
        if not self._start:
            return
        x0, y0 = self._start
        x1, y1 = e.x_root, e.y_root
        self.destroy()
        self.app.after(150, lambda: self.on_done(
            min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))

    def _cancel(self, e=None):
        try:
            self.destroy()
        except Exception:
            pass
        try:
            self.app.deiconify()
        except Exception:
            pass
        w = getattr(self.app, "_preset_win", None)
        if w and w.winfo_exists():
            try: w.deiconify()
            except Exception: pass
        try:
            self.app._pmsg("드래그를 취소했습니다")
        except Exception:
            pass


class IslandApp(tk.Tk):
    # 창 불투명도 — 뒤(게임 화면)가 비쳐 보이게. ◐ 로 바꾸고 파일에 남긴다.
    ALPHAS = [1.0, 0.85, 0.7, 0.55, 0.4]

    @staticmethod
    def _ui_file():
        d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "ui.json")

    @classmethod
    def _ui_load(cls):
        try:
            with open(cls._ui_file(), encoding="utf-8") as f:
                return json.load(f) or {}
        except Exception:
            return {}

    @classmethod
    def _ui_save(cls, d):
        try:
            tmp = cls._ui_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=2)
            os.replace(tmp, cls._ui_file())
        except Exception:
            pass

    def _show_ready(self):
        """🪟 다 만든 창을 **한 번에** 보인다 (2026-12-07) — 투명도·크기를 먼저 맞추고 보인다.
        실행만 하러 켜진 것(`--run`·`--slot`·`--slots`)이면 숨긴 채로 둔다 (2026-08-24 규칙 그대로)."""
        if ("--run" in sys.argv) or ("--slot" in sys.argv) or ("--slots" in sys.argv):
            return
        if getattr(self, "_warm", False):
            return self._warm_prepare()
        # 🫥 숨긴 채 만들어도 **보이는 순간 칸 446개를 그리는 데 2.5초**가 걸려 또 하나씩 보였다 (실측 2차).
        #    → **투명(알파 0)으로 띄워 다 그린 뒤** 저장된 투명도로 한 번에 보인다.
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass
        try:
            self.update_idletasks()
            self.deiconify()
            for _k in range(2):
                self.update()              # 그리기를 보이지 않는 채로 끝낸다
        except Exception:
            pass
        self._beside_apply()               # 🧭 메인런처 바로 옆 (2026-12-08)
        try:
            self._apply_alpha()            # 저장된 투명도로 한 번에 보인다
        except Exception:
            try:
                self.attributes("-alpha", 1.0)
            except Exception:
                pass

    # ── ⚡ 미리 만들어 둔 창 (2026-12-07) ─────────────────────────────────────────
    #    🚫 여기서는 `_rlog` 를 쓰지 않는다 — repeat_log.txt 는 런처 물약감시가 '섬 실행기가 돌았다' 로 본다.
    @staticmethod
    def _warm_dir():
        d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
        return d

    def _warm_paths(self):
        d = self._warm_dir()
        i = int(self._focus_idx)
        return (os.path.join(d, f"island_warm_{i}.json"), os.path.join(d, f"island_show_{i}.json"))

    def _warm_prepare(self):
        """숨긴 채 **화면 밖에서 투명하게 한 번 그려 두고** 다시 숨는다 → 보일 때는 다시 그리기만 (0.4~0.9초)."""
        try:
            self.attributes("-alpha", 0.0)
            try:
                self.attributes("-toolwindow", True)    # 미리 그리는 동안 작업표시줄에 안 뜨게
            except Exception:
                pass
            self.geometry("+-4000+100")                 # 화면 밖
            self.deiconify()
            for _k in range(2):
                self.update()
            self.withdraw()
            try:
                self.attributes("-toolwindow", False)
            except Exception:
                pass
            self._fit_width()                           # 크기·자리를 원래대로 (저장된 자리 포함)
            self.update_idletasks()
        except Exception:
            try:
                self.withdraw()
            except Exception:
                pass
        try:
            self._warm_code = os.path.getmtime(os.path.abspath(__file__))
        except Exception:
            self._warm_code = 0.0
        reg, _sp = self._warm_paths()
        try:
            _cm = os.path.getmtime(CONFIG_FILE)
        except Exception:
            _cm = 0.0
        try:
            with open(reg, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "idx": int(self._focus_idx), "t": time.time(),
                           "code_mtime": self._warm_code,
                           "cfg_mtime": getattr(self, "_warm_cfg_loaded", _cm), "cfg_after": _cm}, f)
        except Exception:
            pass
        self.after(150, self._warm_tick)

    def _warm_tick(self):
        """150ms 마다 — 보이라는 신호가 왔나 · 다른 창이 맡았나 · 코드가 바뀌었나 (파일 시각만 · 캡처 없음)."""
        if not getattr(self, "_warm", False):
            return
        reg, sp = self._warm_paths()
        try:
            with open(reg, encoding="utf-8") as f:
                d = json.load(f) or {}
            if int(d.get("pid") or 0) != os.getpid():
                return self._warm_quit(mine=False)          # 다른 미리 만든 창이 맡았다
        except Exception:
            return self._warm_quit(mine=False)              # 등록이 지워졌다 (런처가 치웠다)
        try:
            if abs(os.path.getmtime(os.path.abspath(__file__)) - float(self._warm_code)) > 0.5:
                return self._warm_quit()                   # 🔄 코드가 바뀌었다 — 새 코드로 다시 만들게
        except Exception:
            pass
        if os.path.exists(sp):
            try:
                with open(sp, encoding="utf-8") as f:
                    sd = json.load(f) or {}
            except Exception:
                sd = {}
            try:
                os.remove(sp)
            except Exception:
                pass
            if int(sd.get("pid") or 0) == os.getpid():
                return self._warm_show(sd)
        self.after(150, self._warm_tick)

    def _warm_quit(self, mine=True):
        if mine:
            try:
                reg, _sp = self._warm_paths()
                with open(reg, encoding="utf-8") as f:
                    if int((json.load(f) or {}).get("pid") or 0) == os.getpid():
                        f.close()
                        os.remove(reg)
            except Exception:
                pass
        try:
            self.destroy()
        except Exception:
            os._exit(0)

    def _warm_show(self, sd):
        """⚡ 신호를 받았다 — **바로** 보인다. 이 뒤로는 보통 창과 똑같다 (닫으면 끝)."""
        self._warm = False
        try:
            reg, _sp = self._warm_paths()
            os.remove(reg)
        except Exception:
            pass
        self._last_active = time.time()
        for _fn in ("_potion_apply", "_scroll_apply", "_refresh_rep_btns"):
            try:
                getattr(self, _fn)()                        # 숨어 있는 동안 쉬던 표시를 한 번 맞춘다
            except Exception:
                pass
        try:
            self.attributes("-alpha", 0.0)              # 다시 그리는 동안(0.4~0.9초)도 하나씩 안 보이게
            self.deiconify()
            self.update()
        except Exception:
            pass
        self._beside_apply()                            # 🧭 메인런처 바로 옆 (2026-12-08)
        try:
            self._apply_alpha()
        except Exception:
            try:
                self.attributes("-alpha", 1.0)
            except Exception:
                pass
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)               # 앞으로 — 0.4초 뒤 바로 푼다 (클라를 덮지 않게)
            self.after(400, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except Exception:
            pass

    def _beside_apply(self):
        """🧭 **메인런처 세로바 바로 왼쪽**에 둔다 (2026-12-08 사용자: *"잊혀진섬이고 뭐고 런처는 메인런처
        바로 옆에 뜨게해줘 섬/던전 미니!! 이것처럼 … 가운대뜨면 내가 불편해"*).
        런처가 버튼을 누를 때 `island_anchor.json`(세로바 왼쪽 x · 누른 높이 · 작업영역 아래)을 적어 준다.
        30초 넘은 것은 안 쓴다 (런처 없이 켠 창·실행용 창은 예전처럼 저장된 자리).
        크기는 그대로 · 자리만 옮긴다. 옮긴 자리는 `_winpos_save` 가 다시 적는다."""
        try:
            p = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI", "island_anchor.json")
            with open(p, encoding="utf-8") as f:
                a = json.load(f) or {}
            if time.time() - float(a.get("t") or 0) > 30:
                return False
            import win32gui
            left = int(a["left"])
            y = int(a.get("y", 60))
            bottom = int(a.get("bottom") or (self.winfo_screenheight() - 40))
            self.update_idletasks()
            hw = int(self.wm_frame(), 16)
            fr = win32gui.GetWindowRect(hw)
            ww, hh = fr[2] - fr[0], fr[3] - fr[1]
            x = max(0, left - ww - 12)
            y = max(0, min(y, bottom - hh - 8))
            self.geometry(f"+{x}+{y}")
            self.update_idletasks()
            f2 = win32gui.GetWindowRect(hw)
            dx, dy = f2[0] - x, f2[1] - y           # Win11 보이지 않는 테두리만큼 어긋난 것을 되돌린다
            if dx or dy:
                self.geometry(f"+{x - dx}+{y - dy}")
            return True
        except Exception:
            return False

    def _apply_alpha(self, a=None):
        if a is None:
            a = float(self._ui_load().get("island_alpha", 1.0))
        try:
            self.attributes("-alpha", max(0.3, min(1.0, float(a))))
        except Exception:
            pass
        return a

    def _cycle_alpha(self):
        cur = float(self._ui_load().get("island_alpha", 1.0))
        nxt = self.ALPHAS[(self.ALPHAS.index(
            min(self.ALPHAS, key=lambda x: abs(x - cur))) + 1) % len(self.ALPHAS)]
        self._apply_alpha(nxt)
        d = self._ui_load(); d["island_alpha"] = nxt; self._ui_save(d)
        try:
            self._alpha_btn.config(text=f"◐ {int(nxt*100)}%")
            self._status.set(f"창 투명도 {int(nxt*100)}% (뒤가 비쳐 보입니다)")
        except Exception:
            pass

    def __init__(self, focus_idx=None):
        super().__init__()
        # 🪟 **숨긴 채로 다 만들고 한 번에 보인다** (2026-12-07 사용자: *"잊혀진섬을 클릭하면 천천히 하나씩
        #    또르르륵 뜨는데 한번에 탁탁 뜨게할순없어 ?"*). 실측(메인 · 잊혀진섬): **빈 흰 창이 2.1초에 먼저 뜨고**
        #    그 위에 칸 446개를 하나씩 만들며 3초 동안 그려졌다(5.3초에 끝 · 5.7초에 크기 맞춤으로 한 번 더 흔들림).
        #    보이는 창 위에 만들면 하나 만들 때마다 다시 그린다. → 여기서 숨기고, 크기까지 맞춘 뒤
        #    `_show_ready` 가 **한 번에** 보인다. 실행만 하러 켜진 것(`--run`·`--slot`·`--slots`)은 예전처럼 끝까지 숨긴 채.
        #    🚫 이 줄을 빼지 말 것 (빼면 또르르륵이 돌아온다).
        self.withdraw()
        self._focus_idx = focus_idx  # None=전체, 0~3=해당 던전만
        # ⚡ **미리 만들어 숨겨 둔 창** (2026-12-07 사용자: *"그냥 좀더 빨리 열순없어 ?"* · *"너무 느려"* →
        #    '미리 만들어 두기' 를 골랐다). 런처가 `--warm` 으로 켜 두면 창을 다 만들고·한 번 그려 둔 채 숨어서
        #    기다리다가, 버튼을 누르면 신호 파일(`island_show_<번호>.json`)을 보고 **바로** 보인다 (약 5초 → 1초 안).
        self._warm = ("--warm" in sys.argv) and focus_idx is not None
        try:
            self._warm_cfg_loaded = os.path.getmtime(CONFIG_FILE)   # 읽기 **전** 시각 — 런처가 이것과 지금을 견준다
        except Exception:
            self._warm_cfg_loaded = 0.0
        dungeons_to_show = ([DUNGEONS[focus_idx]] if focus_idx is not None
                            else [d for d in DUNGEONS
                                  if d["key"] not in HIDE_DUNGEONS])
        self._dungeons_to_show = dungeons_to_show
        if focus_idx is not None:
            global SAVE_KEYS
            SAVE_KEYS = [d["key"] for d in dungeons_to_show]

        if focus_idx is not None:
            d = DUNGEONS[focus_idx]
            self.title(f"🏝 {d['label'].replace(chr(10), ' ')}")
        else:
            self.title("리니지M 섬/던전 실행기")

        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        ox = int(sw * 0.03)
        oy = int(sh * 0.03)
        # 26칸 던전(잊혀진섬·오만의탑·악몽의섬·에카) 단독 창은 확대 + 셀 스트레치
        _is_forgotten = (focus_idx is not None
                         and DUNGEONS[focus_idx]["key"] in CLICKS_BY_KEY)
        if _is_forgotten:
            try:
                cur = float(self.tk.call("tk", "scaling"))
                self.tk.call("tk", "scaling", cur * 1.14)   # 30% 축소 배율
            except Exception:
                pass
            # (2026-08-10) 가로·위치는 고정, 높이는 _fit_width 가 내용에 맞춰 정한다
            _h, _y = self._work_height()
            self._fixed_geometry = f"702x{_h}+550+{_y}"
            self.geometry(self._fixed_geometry)
        elif focus_idx is not None:
            _h, _y = self._work_height()
            self.geometry(f"500x{_h}+{ox}+{_y}")
        else:
            _h, _y = self._work_height()
            self.geometry(f"{int(1380*1.3)}x{_h}+{ox}+{_y}")
        self.resizable(True, True)

        self.after(200, self._apply_alpha)      # 저장해둔 창 투명도
        # 실행만 하러 켜진 것이면 창을 아예 띄우지 않는다 (2026-08-24 사용자 지시)
        #  — 예전엔 띄웠다가 맨 뒤로 보냈는데, 그 순간 부하가 걸려 렉이 생겼다.
        if ("--run" in sys.argv) or ("--slot" in sys.argv) or ("--slots" in sys.argv):
            try:
                self.withdraw()
            except Exception:
                pass
            # '지금 돌고 있다' 표시 — 요약런처가 이 파일 하나만 보고 즉시 판단한다
            # (예전엔 wmic 로 프로세스를 뒤져서 버튼이 1~3초씩 멈췄다)
            try:
                d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "island_run.json"), "w",
                          encoding="utf-8") as f:
                    json.dump({"pid": os.getpid(), "ts": time.time()}, f)
            except Exception:
                pass

            def _clear_run_flag():
                _d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
                # 💧 **마지막 실행 시각을 남긴다** (2026-11-09) — `island_run.json`
                #    은 여기서 지워지므로, 그것만 보면 런처의 물약감시가
                #    **실행이 끝나는 순간 증거를 잃고 영영 쉰다.**
                #    물약은 **사냥 중에** 떨어지니 그때도 봐줘야 한다.
                #    🚫 이 줄을 지우지 말 것.
                try:
                    with open(os.path.join(_d, "island_last.json"), "w",
                              encoding="utf-8") as _f:
                        json.dump({"ts": time.time()}, _f)
                except Exception:
                    pass
                try:
                    os.remove(os.path.join(_d, "island_run.json"))
                except Exception:
                    pass
            import atexit
            atexit.register(_clear_run_flag)
        self.cfg    = load_cfg()
        self.counts = load_counts()
        self._stop_flag     = False
        self._active_key    = None
        self._reg_key       = None
        self._reg_slot_idx  = 0
        self._reg_click_idx = 0

        self._run_btns  = {}
        self._stop_btns = {}
        self._name_vars  = {d["key"]: [] for d in DUNGEONS}
        self._click_vars = {d["key"]: [] for d in DUNGEONS}
        self._click_btns = {d["key"]: [] for d in DUNGEONS}
        self._slot_canvases = []
        self._plus_btns = {d["key"]: [] for d in DUNGEONS}   # 슬롯별 + 선택 버튼
        self._sel_order = {d["key"]: [] for d in DUNGEONS}   # +로 고른 슬롯 (누른 순서)
        self._rep_vars  = {d["key"]: [] for d in DUNGEONS}   # ⏰ 드롭다운 표시 변수
        self._repn_vars = {d["key"]: [] for d in DUNGEONS}   # 반복 '횟수' 드롭다운 변수
        # 🏢 오만의탑 — 슬롯마다 고른 정화 우선순위 드롭다운 변수 (2026-10-15)
        self._omanst_vars = {}
        self._omanst_fvars = {}      # 🏢 슬롯마다 '갈 층' 드롭다운
        self._numsel    = {}                                 # 번호 지정 일괄 입력칸
        self._repeat_left = {}                               # (key,idx) → 남은 반복 횟수
        self._paste_marks = {}                               # 붙여넣기 표시(⭕) 라벨
        self._potion_lbls = {}                               # 🧪 물약색 표시 라벨
        self._card_btns = {}            # 🃏 슬롯별 '내 카드' 버튼
        self._scroll_lbls = {}                               # 📜 주문서 층수 표시 라벨
        self._move_btns = {}                                 # ▶▶/◀◀ 방향 전환 버튼
        self._potion_mtime = 0

        self._auto_run = len(sys.argv) > 2 and sys.argv[2] == "--run"
        # 🧭 물약·마을 감시가 다시 돌린 실행 — '마지막으로 실행한 던전' 에 적지 않는다
        self._rerun = "--rerun" in sys.argv
        # ⏰ **이 실행은 ⏰ 반복을 새로 걸지 않는다** (2026-11-13).
        #    `--norep` = 런처의 예약 실행(토요일 새벽 악몽의섬).
        #    `--rerun` = 물약·마을 감시가 다시 돌린 것 — 사용자가 누른 실행이 아니다.
        #    🚨 예전에는 `--slot N --rerun` 도 `_test` → `_rep_restart(user=True)` 를 타서,
        #       악몽의섬(REPEAT_FIXED)이면 **꺼둔 ⏰ 가 다시 켜지고 `_off` 표시까지 지웠다.**
        #       ⏰ 는 사용자가 실행했을 때만 켜진다 (2026-08-23 절대 규칙).
        #    ✅ 이미 걸려 있던 예약은 그대로다 — 슬롯이 끝나면 `_rep_touch` 가 다음
        #       시각을 뒤로 민다 (없는 예약을 만들지는 않는다).
        self._no_rep = ("--norep" in sys.argv) or self._rerun
        # --lanes N : 웨이브에서 동시에 돌릴 슬롯 수 (반복은 2개씩 = 더 안전)
        self._auto_lanes = None
        if "--lanes" in sys.argv:
            try:
                self._auto_lanes = max(1, int(sys.argv[sys.argv.index("--lanes") + 1]))
            except Exception:
                self._auto_lanes = None
        # --repeat : ⏰ 반복이 자동으로 돌린 실행. 이때만 '반복 전용 좌표'(창고 등)를 누른다.
        #            사용자가 직접 누른 실행에는 이 표시가 없어서 그 좌표를 건너뛴다.
        self._is_repeat_run = "--repeat" in sys.argv
        # --slots 1,7,14 : 그 슬롯들만 웨이브(번갈아)로 한 번에 실행
        self._auto_slots = None
        if "--slots" in sys.argv:
            try:
                raw = sys.argv[sys.argv.index("--slots") + 1]
                self._auto_slots = [int(x) - 1 for x in raw.split(",") if x.strip()]
                self._auto_run = True
            except Exception:
                self._auto_slots = None
        # 🏴 --ver <이름> : 그 **프리셋(버전)인 슬롯만** 골라 실행 (2026-11-07).
        #    해적섬처럼 **던전은 같고 프리셋만 다른** 것을 따로 돌리려고 만들었다.
        #    판정은 `_slot_ver` 하나로만 한다 — 🚫 런처가 그 규칙을 베껴 쓰지 말 것.
        #    ⚠ `--slots` 와 **같은 길**로 흘려보낸다 (새 실행 경로를 만들지 않는다).
        #    🚫 **OFF 슬롯은 고르지 않는다** (2026-08-29 규칙).
        self._auto_ver = None
        if "--ver" in sys.argv and focus_idx is not None:
            try:
                _vn = sys.argv[sys.argv.index("--ver") + 1].strip()
                _vk = DUNGEONS[focus_idx]["key"]
                _vs = self.cfg.get(_vk) or []
                _vp = [i for i, _sl in enumerate(_vs[:16])
                       if _sl and _sl.get("enabled", True)
                       and self._slot_ver(_vk, _sl) == _vn]
                self._auto_ver = _vn
                self._rlog(f"🏴 --ver {_vn} → 고른 슬롯 "
                      + (str([i + 1 for i in _vp]) if _vp else "없음"))
                if _vp:
                    self._auto_slots = _vp
                    self._auto_run = True
                else:
                    # 🚫 그 프리셋인 슬롯이 없으면 **아무것도 하지 않는다** —
                    #    창도 숨겨져 있으니 그대로 끝낸다.
                    self._auto_slots = None
                    self._auto_run = False
                    self._ver_none = _vn
            except Exception as _e:
                self._rlog(f"🏴 --ver 읽기 실패 {_e}")
        # 🏴 --card <이름> : 이번 실행은 **그 카드로** 들어간다 (2026-11-13 — 슬롯판 해적섬 탭).
        #    슬롯에 적어둔 카드·프리셋보다 먼저다. 슬롯 자료는 하나도 고치지 않는다.
        #    🚫 라스타바드 프리셋 슬롯은 이 실행에서 **뺀다** (칸26~35 가 라스타바드 전용이다).
        self._card_force = None
        if "--card" in sys.argv:
            try:
                self._card_force = (sys.argv[sys.argv.index("--card") + 1].strip()
                                    or None)
            except Exception:
                self._card_force = None
        # --slot N : 그 슬롯 하나만 실행 (진단·테스트용)
        self._auto_slot = None
        if "--slot" in sys.argv:
            try:
                self._auto_slot = int(sys.argv[sys.argv.index("--slot") + 1]) - 1
                self._auto_run  = True
            except Exception:
                self._auto_slot = None

        self._build_ui()
        # 🏴 `--ver` 로 골랐는데 그 프리셋인 슬롯이 없으면 바로 끝낸다 (2026-11-07)
        if getattr(self, "_ver_none", None):
            try:
                self.after(400, self.destroy)
            except Exception:
                pass
        # 조작 감지 — 3분 무조작이면 메인런처 앞(클라 뒤)으로 물러남
        self._last_active = time.time()
        def _bump(e=None):
            self._last_active = time.time()
        for _sq in ("<Button>", "<Key>", "<Motion>"):
            self.bind_all(_sq, _bump, add="+")
        self.after(30000, self._idle_back_tick)
        self._repeat_next = {}
        # (2026-08-09) 슬롯 반복(2시간 N회)은 이제 '메인런처'가 관리한다 —
        # 이 창 안에서 돌리면 창을 닫는 순간 반복이 통째로 죽어버려서.
        # 여기서는 타이머를 돌리지 않는다 (⏰ 설정값만 저장하는 역할).
        self.after(1000, self._lock_tick)      # 실행 중 잠금 파일 갱신
        self.after(800, self._potion_tick)     # 🧪 물약색 결과 표시
        self.after(900, self._scroll_apply)    # 📜 주문서 층수 표시
        self.after(1000, self._rep_btn_tick)   # ⏰ 슬롯별 반복 표시
        self.after(300, self._scroll_all_to_bottom)
        self.after(80, self._fit_width)
        self.after(120, self._show_ready)      # 🪟 크기를 맞춘 뒤 한 번에 보인다 (2026-12-07)
        # 창을 옮기거나 크기를 바꾸면 그 자리를 기억한다 (다음에 그 자리에 뜸)
        self._winpos_last = None
        def _on_cfg(e=None):
            if getattr(self, "_winpos_after", None):
                try: self.after_cancel(self._winpos_after)
                except Exception: pass
            self._winpos_after = self.after(600, self._winpos_save)
        self.bind("<Configure>", _on_cfg, add="+")
        if self._auto_run and self._focus_idx is not None:
            # 런처 ▶ 실행: 창을 아예 띄우지 않고 바로 실행 (과거섬처럼)
            # 창을 띄우되 바로 '메인런처 앞(클라 뒤)'으로 보낸다
            try:
                self.after(200, self._send_behind_main)
            except Exception:
                pass
            key = self._dungeons_to_show[0]["key"]
            if self._auto_slots:
                self.after(500, lambda: self._test_sel(key, self._auto_slots))
            elif self._auto_slot is not None:
                self.after(500, lambda: self._test(key, self._auto_slot))
            else:
                self.after(500, lambda: self._start(key))

    @staticmethod
    def _work_height():
        """작업 표시줄을 뺀 화면 높이에 맞춘 창 높이와 위쪽 y — 스크롤을 줄이기 위해.
        (2026-08-10) 예전엔 화면의 2/3만 써서 내용이 길면 계속 내려야 했다."""
        try:
            import ctypes
            from ctypes import wintypes
            rc = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rc), 0)
            top, bot = rc.top, rc.bottom
        except Exception:
            top, bot = 0, 900
        h = max(700, (bot - top) - 40)
        return h, max(0, top + 10)

    def _winpos_key(self):
        """창 종류별 키 — 던전 단독 창은 그 던전, 전체 창은 'all'."""
        fi = getattr(self, "_focus_idx", None)
        return f"col{fi}" if fi is not None else "all"

    @staticmethod
    def _winpos_path():
        d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "island_win_pos.json")

    def _winpos_load(self):
        try:
            with open(self._winpos_path(), encoding="utf-8") as f:
                return (json.load(f) or {}).get(self._winpos_key())
        except Exception:
            return None

    def _winpos_save(self, _e=None):
        """창을 옮기거나 크기를 바꾸면 그 자리를 기억해둔다 (컴퓨터별 저장)."""
        try:
            if self.state() != "normal" or getattr(self, "_warm", False):
                return
            g = self.geometry()          # 'WxH+X+Y'
            if "+-" in g:                # ⚡ 미리 그려 둘 때의 화면 밖 자리는 적지 않는다
                return
            if getattr(self, "_winpos_last", None) == g:
                return
            self._winpos_last = g
            try:
                with open(self._winpos_path(), encoding="utf-8") as f:
                    all_ = json.load(f) or {}
            except Exception:
                all_ = {}
            all_[self._winpos_key()] = g
            with open(self._winpos_path(), "w", encoding="utf-8") as f:
                json.dump(all_, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _winpos_apply(self, min_h=None):
        """저장해둔 자리로 되돌린다 — 없으면 그대로 둔다.
        높이는 '내용에 필요한 높이'보다 작아지지 않게 해서 잘리지 않도록 한다."""
        g = self._winpos_load()
        if not g:
            return False
        try:
            import re as _re
            m = _re.match(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", g)
            if not m:
                self.geometry(g); return True
            w, h = int(m.group(1)), int(m.group(2))
            x, y = int(m.group(3)), int(m.group(4))
            if min_h:
                h = max(h, int(min_h))
            # 모니터가 작은 컴퓨터에서 화면 밖으로 나가지 않게 보정
            try:
                sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
                x = max(0, min(x, max(0, sw - 200)))
                y = max(0, min(y, max(0, sh - 200)))
                h = min(h, sh - y - 10)
            except Exception:
                pass
            self.geometry(f"{w}x{h}+{x}+{y}")
            return True
        except Exception:
            return False

    def _fit_width(self):
        """내용 크기에 딱 맞춘다 — 아래 빈 공간도, 잘려서 스크롤할 일도 없게.
        (2026-08-10) 화면 작업영역을 넘지 않는 선에서 '내용 높이'로 맞춘다."""
        self.update_idletasks()
        max_h, top_y = self._work_height()
        nh = min(self.winfo_reqheight() + 8, max_h)
        fg = getattr(self, "_fixed_geometry", None)
        if fg:                      # 잊혀진섬: 가로·위치는 지정값 유지, 높이만 내용에 맞춤
            wpart, rest = fg.split("x", 1)
            # 칸 내용이 지정폭보다 넓어지면(층수·물약 표시 등) 글씨가 잘리므로 그만큼 넓힌다
            try:
                wpart = str(min(max(int(wpart), self.winfo_reqwidth() + 10),
                                self.winfo_screenwidth() - 40))
            except Exception:
                pass
            pos = rest[rest.index("+"):] if "+" in rest else ""
            if pos:
                _y = int(pos.split("+")[2])
                if _y + nh > top_y + max_h:        # 화면 아래로 넘치면 위로 당김
                    pos = "+" + pos.split("+")[1] + f"+{max(top_y, top_y + max_h - nh)}"
            self.geometry(f"{wpart}x{nh}{pos}")
            self._winpos_apply(nh)   # 저장해둔 자리로 (높이는 내용 우선)
            return
        nw = self.winfo_reqwidth() + 10
        self.geometry(f"{nw}x{nh}")
        self._winpos_apply(nh)    # 저장해둔 자리로 (높이는 내용보다 작아지지 않게)

    def _build_ui(self):
        # 상단 타이틀
        hdr = tk.Frame(self, bg="#2c3e50"); hdr.pack(fill="x")
        tk.Label(hdr, text="🏝  리니지M 섬/던전 실행기",
                 font=("맑은 고딕", 13, "bold"), fg="white", bg="#2c3e50",
                 pady=8).pack(side="left", padx=12)

        # 상태바
        self._status = tk.StringVar(value="버튼을 선택해 실행하세요")
        tk.Label(self, textvariable=self._status, font=("맑은 고딕", 8),
                 fg="#555", anchor="w").pack(fill="x", padx=10, pady=4)
        tk.Frame(self, height=1, bg="#ccc").pack(fill="x", padx=8)

        # 컬럼 패널
        body = tk.Frame(self); body.pack(fill="both", expand=True, padx=6, pady=4)

        _stretch = bool(getattr(self, "_fixed_geometry", None))
        for d in self._dungeons_to_show:
            col = tk.Frame(body, bd=2, relief="groove")
            if _stretch:
                # 단독(잊혀진섬) 모드: 컬럼이 창 폭을 꽉 채움 — 빈 옆공간 제거
                col.pack(side="left", padx=4, pady=2, fill="both", expand=True)
            else:
                col.pack(side="left", padx=4, pady=2, anchor="n")
            self._build_col(col, d)

        # 오른쪽 카운트 패널 (전체 모드에서만)
        if self._focus_idx is None:
            cnt_col = tk.Frame(body, bd=2, relief="groove", width=160)
            cnt_col.pack(side="left", fill="both", padx=4, pady=2)
            cnt_col.pack_propagate(False)
            self._build_count_panel(cnt_col)

    def _build_count_panel(self, parent):
        tk.Label(parent, text="📊 오늘 실행 횟수",
                 font=("맑은 고딕", 9, "bold"), fg="#2c3e50",
                 pady=6).pack(fill="x")
        tk.Frame(parent, height=1, bg="#ccc").pack(fill="x", padx=4)

        self._total_var = tk.StringVar(value="합계: 0")
        tk.Label(parent, textvariable=self._total_var,
                 font=("맑은 고딕", 10, "bold"), fg="#c0392b",
                 pady=4).pack(fill="x")
        tk.Frame(parent, height=1, bg="#ccc").pack(fill="x", padx=4)

        outer = tk.Frame(parent); outer.pack(fill="both", expand=True, padx=2)
        canvas = tk.Canvas(outer, highlightthickness=0)
        sb = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas)
        fid = canvas.create_window((0,0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(fid, width=e.width))
        canvas.bind("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        self._count_vars = []
        for i in range(SLOTS):
            row = tk.Frame(inner); row.pack(fill="x", padx=4, pady=1)
            tk.Label(row, text=f"#{i+1:02d}", font=("맑은 고딕", 7, "bold"),
                     width=3, anchor="w").pack(side="left")
            cv = tk.StringVar(value="0")
            self._count_vars.append(cv)
            tk.Label(row, textvariable=cv, font=("맑은 고딕", 8),
                     fg="#2980b9", anchor="e", width=4).pack(side="right")

        tk.Button(parent, text="초기화", font=("맑은 고딕", 7),
                  fg="red", command=self._reset_counts).pack(pady=4)

        self._refresh_counts()

    def _refresh_counts(self):
        """📊 오늘 실행 횟수 패널 갱신.

        ⚠ 이 패널은 **'전체 모드'(`_focus_idx is None`)에서만** 만들어진다
        (`_build_count_panel`). 던전 하나만 열면 `_count_vars` 가 **아예 없어서**
        `AttributeError` 로 터졌다 — 실행이 끝날 때마다.
        `pythonw` + Tk 예외 무시 때문에 **몇 달간 아무도 몰랐고**,
        2026-10-03 에 오류 팝업을 달자마자 바로 드러났다 (라스타바드와는 무관).
        패널이 없으면 조용히 빠진다."""
        if not hasattr(self, "_count_vars") or not hasattr(self, "_total_var"):
            return
        day = today()
        day_data = self.counts.get(day, {})
        total = 0
        for i in range(SLOTS):
            v = day_data.get(str(i), 0)
            try:
                self._count_vars[i].set(str(v))
            except Exception:
                pass
            total += v
        self._total_var.set(f"합계: {total}")

    def _add_count(self, slot_idx):
        day = today()
        if day not in self.counts:
            self.counts[day] = {}
        key = str(slot_idx)
        self.counts[day][key] = self.counts[day].get(key, 0) + 1
        save_counts(self.counts)
        self.after(0, self._refresh_counts)

    def _reset_counts(self):
        from tkinter import messagebox
        if messagebox.askyesno("초기화", "오늘 카운트를 초기화할까요?"):
            self.counts[today()] = {}
            save_counts(self.counts)
            self._refresh_counts()

    def _scroll_all_to_bottom(self):
        for c in self._slot_canvases:
            c.update_idletasks()
            c.yview_moveto(1.0)

    # 창을 숨기거나 최소화할 때 슬롯 팝업도 같이 숨기고, 복원할 때 같이 되살린다
    # (좌표 등록/테스트 중 팝업이 화면을 가리지 않게)
    def _pop_win(self):
        pop = getattr(self, "_pop", {}) or {}
        w = pop.get("win")
        return w if (w and w.winfo_exists()) else None

    def withdraw(self):
        try:
            w = self._pop_win()
            if w: w.withdraw()
        except Exception:
            pass
        super().withdraw()

    def iconify(self):
        try:
            w = self._pop_win()
            if w: w.withdraw()
        except Exception:
            pass
        super().iconify()

    def deiconify(self):
        super().deiconify()
        try:
            w = self._pop_win()
            if w:
                w.deiconify(); w.lift()
        except Exception:
            pass

    def _build_col(self, parent, d):
        key   = d["key"]
        color = d["color"]

        # 대표 버튼
        tk.Button(parent, text=d["label"],
                  font=("맑은 고딕", 11, "bold"), bg=color, fg="white",
                  activebackground=color, height=3, width=14,
                  command=lambda k=key: self._start(k)
                  ).pack(fill="x", padx=4, pady=(6,2))

        srow = tk.Frame(parent); srow.pack(fill="x", padx=4, pady=(0,2))
        stop_btn = tk.Button(srow, text="■ 멈춤",
                  font=("맑은 고딕", 9, "bold"), bg="#c0392b", fg="white",
                  activebackground="#922b21", height=1,
                  command=self._stop, state="disabled")
        stop_btn.pack(side="left", fill="x", expand=True)
        self._stop_btns[key] = stop_btn
        # 멈춤 절반 실행 버튼 — + 골라놨으면 그것만 순서대로, 아니면 전체 실행
        tk.Button(srow, text="▶ 실행",
                  font=("맑은 고딕", 9, "bold"), bg="#1e8449", fg="white",
                  activebackground="#145a32", height=1,
                  command=lambda k=key: self._start(k)
                  ).pack(side="left", fill="x", expand=True, padx=(2, 0))
        if not _PRECISE_OK:
            self._status.set("⚠ 정밀클릭 미적용 — 마우스를 움직이면 클릭이 어긋날 수 있음 (precise_click.py 확인 필요)")

        tk.Button(parent, text="⭕ 붙임표시 전부 지우기",
                  font=("맑은 고딕", 8), bg="#a04000", fg="white",
                  command=lambda k=key: self._clear_paste_marks(k)
                  ).pack(fill="x", padx=4, pady=(0, 2))
        tk.Button(parent, text="👁 전체 좌표 보기",
                  font=("맑은 고딕", 8), bg="#566573", fg="white",
                  command=lambda k=key: self._preview_all(k)
                  ).pack(fill="x", padx=4, pady=(0,2))

        # ── 전체 일괄 — 여기서 한 번만 정하면 모든 슬롯이 같아진다 ──
        ab = tk.LabelFrame(parent, text="전체 일괄 (한 번에 모든 슬롯)",
                           font=("맑은 고딕", 7, "bold"), fg="#7b241c", padx=3, pady=2)
        ab.pack(fill="x", padx=4, pady=(0, 3))
        # 1줄: ⏰ 반복 시간·횟수
        b1 = tk.Frame(ab); b1.pack(fill="x")
        tk.Label(b1, text="⏰", font=("맑은 고딕", 8)).pack(side="left")
        # 지금 걸려 있는 값이 있으면 그대로, 없으면 고정 던전 기본값
        _cur_h = next((int(x.get("repeat_h") or 0) for x in (self.cfg.get(key) or [])
                       if isinstance(x, dict) and (x.get("repeat_h") or 0)), 0)
        _cur_n = next((int(x.get("repeat_n") or 0) for x in (self.cfg.get(key) or [])
                       if isinstance(x, dict) and (x.get("repeat_n") or 0)), 0)
        _h0, _n0 = self._rep_hn(key)
        hv = tk.StringVar(value=str(_cur_h or _h0))
        nv2 = tk.StringVar(value=str(_cur_n or _n0))
        tk.Label(b1, text=("지금 " + (f"{_cur_h}시간 {_cur_n or _n0}회" if _cur_h else "반복 없음")),
                 font=("맑은 고딕", 7), fg=("#1e8449" if _cur_h else "#7f8c8d")).pack(side="right")
        tk.Spinbox(b1, from_=1, to=12, textvariable=hv, width=2,
                   font=("맑은 고딕", 8)).pack(side="left")
        tk.Label(b1, text="시간", font=("맑은 고딕", 7)).pack(side="left")
        tk.Spinbox(b1, from_=1, to=20, textvariable=nv2, width=2,
                   font=("맑은 고딕", 8)).pack(side="left", padx=(2, 0))
        tk.Label(b1, text="회", font=("맑은 고딕", 7)).pack(side="left")
        tk.Button(b1, text="⏰ 반복 켜기(전체)", font=("맑은 고딕", 7, "bold"),
                  bg="#7b241c", fg="white",
                  command=lambda k=key, a_=hv, b_=nv2: self._bulk_repeat(k, a_, b_)
                  ).pack(side="left", padx=(4, 0))
        _a0 = float(self._ui_load().get("island_alpha", 1.0))
        self._alpha_btn = tk.Button(b1, text=f"◐ {int(_a0*100)}%",
                                    font=("맑은 고딕", 7, "bold"),
                                    bg="#566573", fg="white",
                                    command=self._cycle_alpha)
        self._alpha_btn.pack(side="right", padx=(3, 2))
        if key in self.REPEAT_FIRST:      # 악몽의섬 — 기본값으로 되돌리는 버튼
            tk.Button(b1, text="🔄 초기화 (4h→2h 6회)", font=("맑은 고딕", 7, "bold"),
                      bg="#196f3d", fg="white", activebackground="#145a32",
                      command=lambda k=key: self._night_reset_default(k)
                      ).pack(side="left", padx=(4, 0))
        tk.Button(b1, text="⏰ 반복 끄기(전체)", font=("맑은 고딕", 7, "bold"),
                  bg="#7f8c8d", fg="white",
                  command=lambda k=key: self._bulk_repeat_off(k)).pack(side="left", padx=(3, 0))
        # 2줄: 프리셋(물약) 전체 적용
        b2 = tk.Frame(ab); b2.pack(fill="x", pady=(3, 0))
        tk.Label(b2, text="🧪", font=("맑은 고딕", 8)).pack(side="left")
        names = [self._preset_full(key, q) for q in range(len(self._presets(key)))]
        pv = tk.StringVar(value=(names[0] if names else ""))
        om = tk.OptionMenu(b2, pv, *(names or [""]))
        om.config(font=("맑은 고딕", 7), width=14, pady=0, highlightthickness=0)
        om.pack(side="left")
        tk.Button(b2, text="🧪 물약 전체 적용", font=("맑은 고딕", 7, "bold"),
                  bg="#7b241c", fg="white",
                  command=lambda k=key, v=pv, nm=names: self._bulk_preset(k, v, nm)
                  ).pack(side="left", padx=(4, 0))
        # 3줄: 💧 '체력 회복제가 0개 남았습니다' 가 뜬 슬롯을 **한 번 더** 돌린다
        #      (2026-10-13 사용자 요청). 물약이 0개면 그 슬롯은 사실 실패한 것이다.
        b3 = tk.Frame(ab); b3.pack(fill="x", pady=(3, 0))
        self._p0_btns = getattr(self, "_p0_btns", {})
        _pb = tk.Button(b3, font=("맑은 고딕", 7, "bold"), fg="white",
                        command=self._potion0_grab)
        _pb.pack(side="left")
        _pb.bind("<Button-3>", lambda e: self._potion0_del())
        tk.Button(b3, text="🔍 16클라 확인", font=("맑은 고딕", 7, "bold"),
                  bg="#1a5276", fg="white",
                  command=lambda k=key: self._potion0_test(k)
                  ).pack(side="left", padx=(3, 0))
        # 📍 던전 안에 있을 때만 다시 돌리려면 **그 던전의 이름 그림**이 필요하다.
        #    장소 이름은 창 왼쪽 위 고정 자리라 **드래그 없이** 그 칸만 자른다.
        tk.Label(b3, text=" 슬롯", font=("맑은 고딕", 7)).pack(side="left")
        _psv = tk.StringVar(value="1")
        tk.Spinbox(b3, from_=1, to=SLOTS, textvariable=_psv, width=3,
                   font=("맑은 고딕", 7)).pack(side="left")
        _plb = tk.Button(b3, font=("맑은 고딕", 7, "bold"), fg="white",
                         command=lambda k=key, v=_psv: self._place_grab(k, v))
        _plb.pack(side="left", padx=(2, 0))
        _plb.bind("<Button-3>", lambda e, k=key: self._place_del(k))
        # 🏢 가운데(휠) 클릭 = **뒤 한 덩어리를 빼고** 등록 (`오만의탑 5층` → `오만의탑`)
        _plb.bind("<Button-2>", lambda e, k=key, v=_psv: self._place_grab(k, v, True))
        self._place_btns = getattr(self, "_place_btns", {})
        self._place_btns[key] = _plb
        # 🏘 **마을 등록** — 악몽의섬이 마을에 오래 서 있으면 다시 돌리기 위해
        #    (2026-10-17 사용자: "마을에 13분 동안 서 있으면 자동실행을 하자").
        #    같은 틀을 쓰므로 등록·비교·배포가 던전이름과 똑같다.
        #    ⚠ '시계가 없다' 로 마을을 판정하면 **창이 HUD 를 가린 것과 구분이 안 된다**
        #      (실측 #04). 그래서 마을을 **그림으로 등록해 '있을 때'** 잡는다.
        #    🏘 2026-11-12 — **네 던전 창 전부**에 둔다. 마을을 등록한 그 창의 던전이
        #       곧 '그 마을의 던전' 으로 적힌다 (`place_town.json`). 악몽의섬 창에만 있으면
        #       잊혀진섬 대기 마을을 악몽의섬 마을로 적게 된다.
        if key in [d["key"] for d in DUNGEONS[:4]]:
            _twb = tk.Button(b3, font=("맑은 고딕", 7, "bold"), fg="white",
                             command=lambda v=_psv, k=key: self._place_grab(
                                 TOWN_KEY, v, False, k))
            _twb.pack(side="left", padx=(2, 0))
            _twb.bind("<Button-3>", lambda e: self._place_del(TOWN_KEY))
            self._place_btns[TOWN_KEY] = _twb
            self._place_paint(TOWN_KEY)
        _tb = tk.Button(b3, font=("맑은 고딕", 7, "bold"), fg="white",
                        command=self._potion0_toggle)
        _tb.pack(side="left", padx=(3, 0))
        self._p0_btns[key] = (_pb, _tb)
        self._potion0_paint()
        self._place_paint(key)
        # 4줄: 📋 **전체붙임** — 한 슬롯을 나머지 슬롯 전부에 (2026-11-09)
        #      ⚠ 새로 만들지 않고 `_slot_paste` 를 그대로 돌린다 —
        #        녹화 숨겨 보관·라바설정·카드·창 위치 보정이 전부 따라온다.
        b4 = tk.Frame(ab); b4.pack(fill="x", pady=(3, 0))
        tk.Label(b4, text="📋", font=("맑은 고딕", 8)).pack(side="left")
        tk.Button(b4, text="📋 전체붙임 (복사한 슬롯 → 나머지 전부)",
                  font=("맑은 고딕", 7, "bold"), bg="#8e44ad", fg="white",
                  command=lambda k=key: self._slot_paste_all(k)
                  ).pack(side="left", padx=(4, 0))
        tk.Label(b4, text="먼저 슬롯에서 [복사] · ON/OFF·⏰ 는 그대로",
                 font=("맑은 고딕", 7), fg="#7f8c8d").pack(side="left", padx=(6, 0))

        # ── ⚙ 프리셋 설정 ──
        #    (2026-11-21 사용자: 버튼 지워죠) '번호 지정 일괄' [📋 전 슬롯에 적용] [× 번호 삭제] 는
        #    2026-08-08 에 기능(_nums_apply)을 지운 뒤 버튼만 남아 누르면 오류가 났다 → 칸째 뺐다.
        #    🚫 되살리지 말 것 — 프리셋 편집기가 그 일을 한다.
        nb = tk.LabelFrame(parent, text="프리셋",
                           font=("맑은 고딕", 7), fg="#7d6608", padx=3, pady=2)
        nb.pack(fill="x", padx=4, pady=(0, 3))
        r3 = tk.Frame(nb); r3.pack(fill="x", pady=(3, 0))
        tk.Button(r3, text="⚙ 프리셋 P1~P5 설정 (이름·삭제번호·이동번호)",
                  font=("맑은 고딕", 7, "bold"), bg="#7d6608", fg="white",
                  command=lambda k=key: self._open_preset_win(k)).pack(fill="x")

        tk.Frame(parent, height=1, bg="#ddd").pack(fill="x", padx=4, pady=2)

        # 슬롯 4×4 그리드 (세로 열우선 — 화면 배치와 동일)
        if not hasattr(self, "_cnt_vars"):
            self._cnt_vars = {}
            self._pop = {}
        if not hasattr(self, "_en_btns"):
            self._en_btns = {}
        self._cnt_vars[key] = []
        self._en_btns[key] = []
        self._paste_marks[key] = []
        self._potion_lbls[key] = []
        self._scroll_lbls[key] = []
        if not hasattr(self, "_pot_btns"):
            self._pot_btns = {}
        self._pot_btns[key] = []                  # 💊 슬롯별 물약 묶음 버튼
        if not hasattr(self, "_rep_btns"):
            self._rep_btns = {}
        self._rep_btns[key] = []
        self._move_btns[key] = []
        if not hasattr(self, "_cell_name_vars"):
            self._cell_name_vars = {}
        self._cell_name_vars[key] = []
        if not hasattr(self, "_cell_name_ents"):
            self._cell_name_ents = {}
        self._cell_name_ents[key] = []
        # 🎯 물약색·층수가 슬롯에 고른 것과 맞는지 알려주는 줄
        if True:
            if not hasattr(self, "_match_lbls"):
                self._match_lbls = {}
            ml = tk.Label(parent, text="", font=("맑은 고딕", 13, "bold"),
                          fg="white", bg="#7f8c8d", pady=3, justify="center")
            ml.pack(fill="x", padx=4, pady=(2, 3))
            ml.bind("<Configure>",
                    lambda e, l=ml: l.config(wraplength=max(150, e.width - 12)))
            self._match_lbls[key] = ml
        _stretch = bool(getattr(self, "_fixed_geometry", None))
        wg = tk.Frame(parent)
        if _stretch:
            wg.pack(padx=2, pady=2, fill="both", expand=True)
            for _c in range(4):
                wg.grid_columnconfigure(_c, weight=1, uniform="slotcol")
        else:
            wg.pack(padx=2, pady=2)
        for i in range(SLOTS):
            r, c = i % 4, i // 4
            cell = tk.Frame(wg, bd=1, relief="groove", padx=2, pady=1)
            cell.grid(row=r, column=c, padx=2, pady=2,
                      sticky="nsew" if _stretch else "n")
            # 슬롯 이름 — 직접 입력, 팝업의 이름과 연동
            _nm = (self.cfg.get(key, [{}] * SLOTS)[i].get("name") or "").strip()
            nvv = tk.StringVar(value="" if _nm == "미등록" else _nm)
            self._cell_name_vars[key].append(nvv)
            ne = tk.Entry(cell, textvariable=nvv, font=("맑은 고딕", 8, "bold"), width=4,
                          justify="center", relief="flat", bg="#f2f2f2",
                          fg=self._preset_color(_nm))
            self._cell_name_ents.setdefault(key, []).append(ne)
            ne.pack(pady=(1, 0), fill="x")   # 셀 폭에 맞춤
            def _sv_name(e=None, k=key, x=i, v=nvv):
                # 붙여넣기 직후 늦게 도착한 FocusOut이 새 이름을 옛 값으로 덮어쓰지 않게
                if time.time() - getattr(self, "_paste_ts", 0) < 1.0:
                    return
                self.cfg[k][x]["name"] = v.get().strip() or "미등록"
                save_cfg(self.cfg)
                self._match_now()      # 이름(고른 물약·층)이 바뀌면 바로 다시 맞춰본다
                self._refresh_pot_btns(k)
            ne.bind("<FocusOut>", _sv_name); ne.bind("<Return>", _sv_name)
            # 타이핑할 때마다 즉시 저장 — Enter를 안 눌러도 복사에 반영되게
            nvv.trace_add("write", lambda *_a, f=_sv_name: f())
            # 프리셋 P1~P5 — 이 슬롯에 바로 적용 (이름칸 바로 아래)
            head = tk.Frame(cell); head.pack()
            # 📜 주문서 층수 — 오만의탑만, 물약색 왼쪽에 숫자로 표시
            if "오만" in key:
                sl = tk.Label(head, text="", font=("맑은 고딕", 7, "bold"),
                              fg="white", bg=cell.cget("bg"), padx=2)
                sl.pack(side="left", padx=(0, 1))
                self._scroll_lbls.setdefault(key, []).append(sl)
            # 🧪 물약색 — 메인런처에서 확인한 결과를 슬롯 번호 왼쪽에 그대로 표시
            pl = tk.Label(head, text="", font=("맑은 고딕", 7, "bold"),
                          fg="white", bg=cell.cget("bg"), padx=2)
            pl.pack(side="left", padx=(0, 2))
            self._potion_lbls.setdefault(key, []).append(pl)
            tk.Label(head, text=f"{i+1:02d}", font=("맑은 고딕", 8, "bold"),
                     fg="#555").pack(side="left")
            # 🃏 '내 카드' — 월드던전 목록은 **순서도 내용도 바뀐다** (2026-10-04).
            #    슬롯마다 갈 던전을 적어두면 카드를 그림으로 찾아 누른다.
            # 📏 머리줄은 칸 폭(약 165px)이 전부다 (2026-11-12 실측 — 잊혀진섬):
            #      물약 60 + 번호 18 + 🃏 45 + ◀◀ 28 = 이미 꽉 차서
            #      **ON/OFF 버튼(24px)이 칸 밖으로 밀려 아예 안 보였다.**
            #      (에카는 ◀◀ 가 없어 보였다 → 사용자: "에카처럼 온오프 만들어줘")
            #    → '이동' 버튼이 있는 던전은 🃏 를 **아랫줄(복사·붙임 옆)** 로 내린다.
            #      그 던전은 CARD_DEFAULT 로 갈 카드가 정해져 있어 🃏 를 누를 일이 거의 없다.
            #    🚫 머리줄에 버튼을 더할 때는 **ON/OFF 가 보이는지** 그 던전 창을 띄워 확인할 것.
            _has_mv = any((fl or "").strip() == "이동"
                          for fl, _n in self._preset_layout(key))
            if key in CARD_KEYS and not _has_mv:
                cb2 = tk.Button(head, font=("맑은 고딕", 7, "bold"), width=5,
                                pady=0, command=lambda k=key, x=i: self._pick_card(k, x))
                cb2.pack(side="left", padx=(2, 0))
                self._card_btns.setdefault(key, []).append(cb2)
            # ▶▶/◀◀ 방향 — 눌러서 바로 바꾼다 (프리셋 창을 안 거쳐도 됨)
            if _has_mv:
                mb = tk.Button(head, text="이동?", font=("맑은 고딕", 7, "bold"),
                               width=4, pady=0, bg="#7f8c8d", fg="white",
                               command=lambda k=key, x=i: self._cycle_move(k, x))
                mb.pack(side="left", padx=(3, 0))
                self._move_btns.setdefault(key, []).append(mb)
            eb = tk.Button(head, text="ON", font=("맑은 고딕", 6, "bold"), width=3,
                           bg="#27ae60", fg="white", pady=0,
                           command=lambda k=key, x=i: self._toggle_enable(k, x))
            eb.pack(side="left", padx=(3, 0))
            self._en_btns[key].append(eb)
            # 붙여넣기 표시 — 이 슬롯에 [붙임]을 했으면 ⭕ 가 뜬다 (눌러서 지움)
            pm = tk.Label(head, text="", font=("맑은 고딕", 9, "bold"),
                          fg="#c0392b", cursor="hand2")
            pm.pack(side="left", padx=(2, 0))
            pm.bind("<Button-1>", lambda e, k=key, x=i: self._toggle_paste_mark(k, x))
            self._paste_marks.setdefault(key, []).append(pm)
            sv = tk.StringVar(value=f"0/{clicks_for(key)}")
            self._cnt_vars[key].append(sv)
            tk.Button(cell, textvariable=sv, font=("맑은 고딕", 7, "bold"),
                      bg=color, fg="white", width=7,
                      command=lambda k=key, x=i: self._open_slot_pop(k, x)).pack(pady=(1, 0), fill="x")
            r3 = tk.Frame(cell); r3.pack(pady=(1, 0))
            pb = tk.Button(r3, text="+", font=("맑은 고딕", 7, "bold"), width=2,
                           bg="#dfe3e6", fg="#e67e22",
                           command=lambda k=key, x=i: self._toggle_sel(k, x))
            pb.pack(side="left", padx=(0, 1))
            self._plus_btns[key].append(pb)
            tk.Button(r3, text="▶", font=("맑은 고딕", 7), fg="white", bg=color, width=2,
                      command=lambda k=key, x=i: self._test(k, x)).pack(side="left", padx=(0, 1))
            tk.Button(r3, text="👁", font=("맑은 고딕", 7), width=2,
                      bg="#566573", fg="white",
                      command=lambda k=key, x=i: self._preview(k, x)).pack(side="left", padx=(0, 1))
            tk.Button(r3, text="×", font=("맑은 고딕", 7), fg="red", width=2,
                      command=lambda k=key, x=i: self._del(k, x)).pack(side="left")
            # ⏰ 이 슬롯의 반복만 끄기 (꺼진 것을 누르면 지금부터 다시 시작)
            rb = tk.Button(r3, text="⏰", font=("맑은 고딕", 7, "bold"), width=2,
                           bg="#7f8c8d", fg="white",
                           command=lambda k=key, x=i: self._rep_toggle(k, x))
            rb.pack(side="left", padx=(1, 0))
            self._rep_btns.setdefault(key, []).append(rb)
            r4 = tk.Frame(cell); r4.pack(pady=(1, 0))
            tk.Button(r4, text="복사", font=("맑은 고딕", 7), bg="#2980b9", fg="white", width=2,
                      command=lambda k=key, x=i: self._slot_copy(k, x)).pack(side="left", padx=(0, 1))
            tk.Button(r4, text="붙임", font=("맑은 고딕", 7), bg="#8e44ad", fg="white", width=2,
                      command=lambda k=key, x=i: self._slot_paste(k, x)).pack(side="left")
            if POT_PCT_DESTS.get(key):             # 💊 물약 묶음 — 한 번 누르면 다음 조합
                ptb = tk.Button(r4, font=("맑은 고딕", 7, "bold"), fg="white", pady=0,
                                command=lambda k=key, x=i: self._cycle_pot(k, x))
                ptb.pack(side="left", padx=(3, 0))
                self._pot_btns[key].append(ptb)
            if key in CARD_KEYS and _has_mv:       # 🃏 — 머리줄에서 내려온 것 (위 설명)
                cb2 = tk.Button(r4, font=("맑은 고딕", 7, "bold"), width=5,
                                pady=0, command=lambda k=key, x=i: self._pick_card(k, x))
                cb2.pack(side="left", padx=(3, 0))
                self._card_btns.setdefault(key, []).append(cb2)
            # 반복 타이머 — N시간마다 자동 재실행 + 옆에 반복 횟수(1~8회) 제한
            _rh = self.cfg.get(key, [{}]*SLOTS)[i].get("repeat_h") or 0
            _rn = self.cfg.get(key, [{}]*SLOTS)[i].get("repeat_n") or 8
            r5 = tk.Frame(cell); r5.pack(pady=(1, 0))
            rv = tk.StringVar(value=f"⏰{_rh}h" if _rh else "⏰없음")
            rom = tk.OptionMenu(r5, rv, "⏰없음", "⏰1h", "⏰2h", "⏰3h", "⏰4h",
                                command=lambda val, k=key, x=i: self._set_repeat(k, x, val))
            rom.config(font=("맑은 고딕", 6), width=4, pady=0, highlightthickness=0,
                       bg="#34495e", fg="white", activebackground="#2c3e50")
            rom.pack(side="left")
            self._rep_vars[key].append(rv)
            nv = tk.StringVar(value=f"{_rn}회")
            self._repn_vars.setdefault(key, []).append(nv)
            nom = tk.OptionMenu(r5, nv, *[f"{x}회" for x in range(1, 9)],
                                command=lambda val, k=key, x=i: self._set_repeat_n(k, x, val))
            nom.config(font=("맑은 고딕", 6), width=3, pady=0, highlightthickness=0,
                       bg="#7d6608", fg="white", activebackground="#5c4a06")
            nom.pack(side="left", padx=(1, 0))
            # 이 슬롯만 반복 중지 (2시간 6회 등) — 다른 슬롯·전체 실행에는 영향 없음
            tk.Button(r5, text="■", font=("맑은 고딕", 6, "bold"), width=2, pady=0,
                      bg="#c0392b", fg="white",
                      command=lambda k=key, x=i: self._stop_repeat(k, x)
                      ).pack(side="left", padx=(1, 0))
            # 🏢 오만의탑만 — **이 슬롯이 어떤 정화를 먼저 고를지** (2026-10-15)
            if key == OMANST_KEY:
                r6 = tk.Frame(cell); r6.pack(pady=(1, 0))
                _sl0 = (self.cfg.get(key) or [{}] * SLOTS)[i]
                ov = tk.StringVar(value=omanst_pref_name(_sl0))
                oom = tk.OptionMenu(r6, ov, *OMANST_PREF_NAMES,
                                    command=lambda val, k=key, x=i:
                                    self._set_omanst_pref(k, x, val))
                oom.config(font=("맑은 고딕", 6), width=10, pady=0,
                           highlightthickness=0, bg="#6c3483", fg="white",
                           activebackground="#512e5f")
                oom.pack(side="left")
                self._omanst_vars.setdefault(key, {})[i] = ov
                # 🏢 **이 슬롯이 갈 층** (2026-11-05 사용자 지시) — 칸23 을
                #    그 층 줄로 누른다. '안함' 이면 등록된 좌표를 그대로 쓴다.
                r7 = tk.Frame(cell); r7.pack(pady=(1, 0))
                fv = tk.StringVar(value=omanst_floor_name(omanst_floor_of(_sl0)))
                fom = tk.OptionMenu(r7, fv,
                                    *[omanst_floor_name(n) for n in OMANST_FLOOR_LIST],
                                    command=lambda val, k=key, x=i:
                                    self._set_omanst_floor(k, x, val))
                fom.config(font=("맑은 고딕", 6), width=10, pady=0,
                           highlightthickness=0, bg="#1f618d", fg="white",
                           activebackground="#154360")
                fom.pack(side="left")
                self._omanst_fvars.setdefault(key, {})[i] = fv

        self._refresh(key)

    def _set_omanst_pref(self, key, idx, val):
        """🏢 그 슬롯이 먼저 고를 정화 숫자를 정한다 (2026-10-15 사용자 요청).
        `island_coords.json` 의 그 슬롯에 `omanst_pref` 로 저장한다 —
        그 파일은 코드가 배포를 막고 있어 **컴퓨터마다 따로** 간다."""
        try:
            pref = dict(OMANST_PREFS).get(val)
            if pref is None:
                return
            slots = self.cfg.setdefault(key, [{} for _ in range(SLOTS)])
            while len(slots) <= idx:
                slots.append({})
            slots[idx]["omanst_pref"] = list(pref)
            save_cfg(self.cfg)
            self._status.set(f"🏢 #{idx+1:02d} 정화 우선순위 → {val}"
                             + ("  (숫자 안 보고 정화면 선택)" if not pref else ""))
            self._rlog(f"[오만의탑] #{idx+1:02d} 우선순위 {val} {pref}")
        except Exception as e:
            self._status.set(f"⚠ 우선순위 저장 실패: {e}")

    def _set_omanst_floor(self, key, idx, val):
        """🏢 그 슬롯이 **갈 층** 을 정한다 (2026-11-05 사용자 지시).

        `island_coords.json` 의 그 슬롯에 `omanst_floor` 로 저장한다 —
        그 파일은 코드가 배포를 막고 있어 **컴퓨터마다 따로** 간다
        (캐릭터가 컴퓨터마다 다르므로 그게 맞다).
        ⚠ 이름에서 **숫자만** 뽑는다 — `endswith("층")` 로 읽으면 기호를 붙인
          이름이 0 으로 저장된다 (2026-09-16 에 실제로 그랬다)."""
        try:
            import re as _re
            m = _re.search(r"(\d+)\s*층", str(val))
            fl = int(m.group(1)) if m else 0
            if fl not in OMANST_FLOOR_LIST:
                fl = 0
            slots = self.cfg.setdefault(key, [{} for _ in range(SLOTS)])
            while len(slots) <= idx:
                slots.append({})
            slots[idx]["omanst_floor"] = fl
            save_cfg(self.cfg)
            if not fl:
                self._status.set(f"🏢 #{idx+1:02d} 갈 층 → 안함 "
                                 f"(등록된 칸23 좌표를 그대로 누릅니다)")
                self._rlog(f"[오만의탑] #{idx+1:02d} 갈 층 안함 — 칸23 좌표 그대로")
                return
            anc = self._slot_anchor(slots[idx])
            pres = (self.cfg.get("_presets") or {}).get(key) or []
            if anc:
                x, y, how = omanst_floor_point(anc, fl, pres)
            else:
                x, y, how = None, None, "등록된 좌표가 없어 어느 클라인지 모른다"
            if x is None:
                self._status.set(f"⚠ #{idx+1:02d} {fl}층 으로 저장했지만 "
                                 f"지금 자리를 못 쟀습니다 — {how}")
            else:
                self._status.set(f"🏢 #{idx+1:02d} 갈 층 → {fl}층  "
                                 f"(칸23 을 그 줄로 누릅니다 · {how})")
            self._rlog(f"[오만의탑] #{idx+1:02d} 갈 층 {fl}층 · {how}")
        except Exception as e:
            self._status.set(f"⚠ 갈 층 저장 실패: {e}")

    def _pop_host(self):
        """🧭 커서 아래에 있는 **내 창**(Toplevel) — 팝업을 만들기 **전에** 부른다."""
        try:
            import ctypes.wintypes as _wt
            pt = _wt.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            w = self.winfo_containing(pt.x, pt.y)
            if w is not None:
                t = w.winfo_toplevel()
                if t is not None and t.winfo_exists():
                    return t
        except Exception:
            pass
        return None

    def _pop_rect(self, win):
        """그 창의 **테두리 포함** 자리 (l, t, r, b) — 없으면 None."""
        try:
            import ctypes.wintypes as _wt
            r = _wt.RECT()
            ctypes.windll.user32.GetWindowRect(int(win.wm_frame(), 16),
                                               ctypes.byref(r))
            return (r.left, r.top, r.right, r.bottom)
        except Exception:
            return None

    # 🧭 메인런처 **세로바 폭** (FOLD_W_FIXED 152 + 창 테두리 16)
    #    세로바는 창 **오른쪽에 붙어** 있으므로 `창오른쪽 - 이 폭` 이 세로바 왼쪽이다.
    #    실측 2026-11-10 — 접힘 (2408,0) 168x1392 → 2576-168 = 2408 ✔
    #    🚫 창 **왼쪽**을 쓰면 안 된다 — 펼치면 767 이라 팝업이 화면 밖으로 간다.
    MAIN_BAR_W = 168

    def _main_bar_left(self):
        """메인런처 **세로바 왼쪽** 화면 x. 못 찾으면 화면 오른쪽 끝에서 역산.

        ⚠ 떼어낸 슬롯판도 제목이 `리니지M 자동 실행` 이다 (`wm manage` 가 루트
          제목을 물려준다 — 실측 132x37). 그래서 **높이 500 넘는 본체**만 고른다."""
        try:
            import ctypes.wintypes as _wt
            best = [0]

            def _cb(h, _):
                try:
                    b = ctypes.create_unicode_buffer(220)
                    ctypes.windll.user32.GetWindowTextW(h, b, 220)
                    if "리니지M 자동 실행" in b.value:
                        r = _wt.RECT()
                        ctypes.windll.user32.GetWindowRect(h, ctypes.byref(r))
                        if r.bottom - r.top > 500 and r.right > best[0]:
                            best[0] = int(r.right)
                except Exception:
                    pass
                return True

            _T = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            ctypes.windll.user32.EnumWindows(_T(_cb), 0)
            if best[0] > 300:
                return best[0] - self.MAIN_BAR_W
        except Exception:
            pass
        return self.winfo_screenwidth() - self.MAIN_BAR_W

    def _pop_beside(self, win, host=None):
        """🧭 팝업을 **메인런처 세로바 바로 왼쪽**에 붙인다 — 다야 판과 같은 자리.

        🧭 2026-11-10 사용자: *"모든 화면은 용던고고 등등등등등 전부
           **메인런처 바로 옆**에 열리게 해달라니까 **다야 이것처럼**"*
        🚫 **2026-11-09 의 '부모 창 왼쪽' 은 폐지했다** — 섬/던전 실행기 창이 이미
           세로바 옆에 있으므로 그 왼쪽은 화면 가운데가 되어 **"멀리"** 다.
        ⚠ 크기·자리는 **`GetWindowRect`(테두리 포함)** 로만 잰다 —
          `winfo_reqwidth()`·`winfo_rootx()` 는 **안쪽** 기준이라 섞으면 어긋난다.
        ⚠ 띄운 뒤 **실제 자리를 다시 재서** 보이지 않는 테두리만큼 되돌린다."""
        try:
            win.update_idletasks()
            fr = self._pop_rect(win)
            if fr:
                ww, hh = fr[2] - fr[0], fr[3] - fr[1]
            else:
                ww, hh = win.winfo_reqwidth(), win.winfo_reqheight()
            sw = self.winfo_screenwidth()
            # 🖥 작업표시줄을 뺀 아래 끝 (screenheight 를 쓰면 표시줄을 덮는다)
            try:
                import ctypes.wintypes as _wt
                _r = _wt.RECT()
                ctypes.windll.user32.SystemParametersInfoW(0x0030, 0,
                                                           ctypes.byref(_r), 0)
                bot = int(_r.bottom) if int(_r.bottom) > 200 else self.winfo_screenheight()
            except Exception:
                bot = self.winfo_screenheight()
            # 🧭 가로 — **메인런처 세로바 왼쪽** (창 왼쪽 끝이라 간격 4px)
            _bar = self._main_bar_left()
            x = _bar - ww - 4
            # 🧭 세로 — 부모 창 top, 모르면 커서 높이
            hr_ = self._pop_rect(host) if (host is not None and host is not win) else None
            if hr_:
                y = hr_[1]
            else:
                try:
                    import ctypes.wintypes as _wt
                    pt = _wt.POINT()
                    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                    y = pt.y - 40
                except Exception:
                    y = 60
            x = max(0, min(int(x), sw - ww))
            y = max(0, min(int(y), bot - hh - 8))
            win.geometry("+%d+%d" % (x, y))
            try:
                win.update_idletasks()
                f2 = self._pop_rect(win)
                if f2:
                    dx, dy = f2[0] - x, f2[1] - y
                    if dx or dy:
                        win.geometry("+%d+%d" % (x - dx, y - dy))
                self._rlog("[창자리] 팝업 (%d,%d) %dx%d · 세로바 %d"
                           % (x, y, ww, hh, _bar))
            except Exception:
                pass
        except Exception as _e:
            # 🗒 조용히 실패하지 않는다 — 자리가 엉뚱하면 이 줄로 원인을 짚는다
            try:
                self._rlog("[창자리] ⚠ 팽업 자리잡기 실패: %s" % _e)
            except Exception:
                pass

    def _open_slot_pop(self, key, idx):
        """슬롯 좌표 등록 팝업 — 이름 + 클릭1~6 버튼 + 그룹복사."""
        d = next(x for x in DUNGEONS if x["key"] == key)
        _host = self._pop_host()        # 🧭 팝업을 만들기 **전에** 부모 창을 잡는다
        old = self._pop.get("win")
        if old and old.winfo_exists():
            try: old.destroy()
            except Exception: pass
        win = tk.Toplevel(self)
        self._pop = {"win": win, "key": key, "slot": idx, "vars": [], "btns": [],
                     "dir_vars": []}
        win.title(f"{d['label'].replace(chr(10), ' ')} #{idx+1:02d} 좌표 등록")
        win.attributes("-topmost", True)
        slot = self.cfg[key][idx]
        top = tk.Frame(win); top.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(top, text=f"#{idx+1:02d}  이름", font=("맑은 고딕", 9, "bold")).pack(side="left")
        nv = tk.StringVar(value=slot.get("name", "미등록"))
        self._pop["name_var"] = nv
        ent = tk.Entry(top, textvariable=nv, font=("맑은 고딕", 9), width=14)
        ent.pack(side="left", padx=6)
        def _sv(e=None):
            self.cfg[key][idx]["name"] = nv.get().strip() or "미등록"
            save_cfg(self.cfg)
        ent.bind("<FocusOut>", _sv); ent.bind("<Return>", _sv)
        tk.Button(top, text="⚙ 프리셋 설정", font=("맑은 고딕", 8, "bold"),
                  bg="#7d6608", fg="white", padx=4,
                  command=lambda k=key: self._open_preset_win(k)).pack(side="left", padx=(8, 0))
        # 프리셋 — 층별로 줄을 나눠 배치 (누르면 이 슬롯에 바로 적용)
        self._build_preset_rows(win, key, idx)
        # 🧪 반복 N회차에 물약(프리셋) 바꾸기 — 새 사이클(1회차)엔 원래대로 되돌린다
        sw = tk.Frame(win); sw.pack(fill="x", padx=10, pady=(2, 0))
        tk.Label(sw, text="🧪 물약 바꾸기:", font=("맑은 고딕", 8, "bold"),
                 fg="#8e44ad").pack(side="left")
        av = tk.StringVar(value=str(slot.get("sw_at") or ""))
        tk.Entry(sw, textvariable=av, width=3, justify="center",
                 font=("맑은 고딕", 8)).pack(side="left", padx=(4, 1))
        tk.Label(sw, text="회차에", font=("맑은 고딕", 8)).pack(side="left")
        _names = ["(안 바꿈)"] + [self._preset_full(key, q)
                                 for q in range(len(self._presets(key)))]
        _cur = slot.get("sw_p")
        pv = tk.StringVar(value=(_names[int(_cur) + 1] if _cur is not None
                                 and int(_cur) + 1 < len(_names) else _names[0]))
        om = tk.OptionMenu(sw, pv, *_names)
        om.config(font=("맑은 고딕", 8), pady=0, highlightthickness=0)
        om.pack(side="left", padx=3)
        tk.Label(sw, text="로  (1회차엔 원래대로)", font=("맑은 고딕", 8),
                 fg="#888").pack(side="left")
        def _sv_sw(*_a, k=key, x=idx, a_=av, p_=pv, nm=_names):
            try:
                sl = self.cfg[k][x]
                t_ = a_.get().strip()
                sl["sw_at"] = int(t_) if t_.isdigit() and int(t_) > 0 else None
                v = p_.get()
                sl["sw_p"] = (nm.index(v) - 1) if (v in nm and nm.index(v) > 0) else None
                if sl["sw_p"] is None or not sl["sw_at"]:
                    sl.pop("sw_base", None)          # 안 쓰면 되돌리기 기준도 지운다
                save_cfg(self.cfg)
                self._status.set(f"🧪 #{x+1:02d} — "
                                 + (f"{sl['sw_at']}회차에 {v} 로 바꿈"
                                    if sl.get("sw_at") and sl.get("sw_p") is not None
                                    else "물약 바꾸기 없음"))
            except Exception:
                pass
        av.trace_add("write", _sv_sw); pv.trace_add("write", _sv_sw)
        tk.Label(win, text=f"버튼: [✔등록][×삭제][▶테스트][⏺녹화 — 3초 뒤 녹화, ESC 종료, 저장되면 빨간 ●]  |  [방향]: 이동·⇩끌어내리기  |  'ㅡ'=대기 초(8~10=랜덤, 비우면 {CLICK_INTERVAL})",
                 font=("맑은 고딕", 7), fg="#888").pack()
        grid = tk.Frame(win); grid.pack(padx=10, pady=6)
        _n_clicks = clicks_for(key)
        _labels   = labels_for(key)
        coords = slot.get("coords", [None] * _n_clicks)
        # 클릭별 간격 목록 (gap_list[j] = 클릭 j+1 뒤 대기 초, None=기본)
        gl = list(slot.get("gap_list") or [])
        while len(gl) < _n_clicks - 1:
            gl.append(None)
        gap_vars = []
        def _save_gaps(e=None):
            out = []
            for v in gap_vars:
                s = v.get().strip().replace("초", "")
                out.append(s if s else None)   # 문자열 그대로 저장 (숫자·이동 조합)
            self.cfg[key][idx]["gap_list"] = out
            save_cfg(self.cfg)
        self._pop["save_gaps"] = _save_gaps
        # 클릭칸 이름표 — 캐릭/용도별로 구분할 수 있게 직접 수정 가능 (슬롯마다 저장)
        cn = list(slot.get("click_names") or [])
        while len(cn) < _n_clicks:
            cn.append(None)
        name_vars = []
        def _save_click_names(e=None):
            out = []
            for i2, v in enumerate(name_vars):
                s = v.get().strip()
                out.append(None if (not s or s == _labels[i2]) else s)
            self.cfg[key][idx]["click_names"] = out
            save_cfg(self.cfg)
        self._pop["save_names"] = _save_click_names
        # 클릭 대신 방향키 이동으로 쓸 자리 (dirs[j] = [방향, 초] 또는 None)
        dirs = list(slot.get("dirs") or [])
        while len(dirs) < _n_clicks:
            dirs.append(None)
        DIRS = ["ㅡ", "↑", "↓", "←", "→", "↖", "↗", "↙", "↘", "⇩"]   # ⇩=끌어내리기
        dir_vars, sec_vars = [], []
        def _save_dirs(*a):
            out = []
            for dv, sv2 in zip(dir_vars, sec_vars):
                d_ = dv.get()
                if d_ not in ("↑", "↓", "←", "→", "↖", "↗", "↙", "↘", "⇩"):
                    out.append(None)
                else:
                    try:
                        s_ = float(sv2.get())
                    except Exception:
                        s_ = 1.0
                    out.append([d_, s_])
            self.cfg[key][idx]["dirs"] = out
            save_cfg(self.cfg)
        # 📋 붙여넣은 뒤 화면을 바로 고치려면 칸 위젯을 알고 있어야 한다
        self._pop["name_vars"] = name_vars
        self._pop["gap_vars"] = gap_vars
        for j in range(_n_clicks):
            cc = tk.Frame(grid); cc.grid(row=j // 6, column=(j % 6) * 2, padx=2, pady=4)
            # 이름표: 클릭해서 직접 수정 (예: 물약, 이동문) — 비우면 기본 '클릭N'
            nv2 = tk.StringVar(value=cn[j] or _labels[j])
            name_vars.append(nv2)
            ne = tk.Entry(cc, textvariable=nv2, font=("맑은 고딕", 7), width=7,
                          justify="center", relief="flat", fg="#2c3e50", bg="#f2f2f2")
            ne.pack()
            ne.bind("<FocusOut>", _save_click_names); ne.bind("<Return>", _save_click_names)
            on = j < len(coords) and coords[j]
            cv = tk.StringVar(value="✔" if on else "✗")
            self._pop["vars"].append(cv)
            brow = tk.Frame(cc); brow.pack()
            b = tk.Button(brow, textvariable=cv, font=("맑은 고딕", 8), width=4, pady=2,
                          bg=d["color"] if on else "#7f8c8d", fg="white",
                          command=lambda k=key, x=idx, c=j: self._reg(k, x, c))
            b.pack(side="left"); self._pop["btns"].append(b)
            tk.Button(brow, text="×", font=("맑은 고딕", 7, "bold"), fg="red", width=1, pady=0,
                      command=lambda k=key, x=idx, c=j: self._del_click(k, x, c)
                      ).pack(side="left", padx=(1, 0))
            tk.Button(brow, text="▶", font=("맑은 고딕", 7), fg="white", bg="#1e8449",
                      width=1, pady=0,
                      command=lambda k=key, x=idx, c=j: self._test_click(k, x, c)
                      ).pack(side="left", padx=(1, 0))
            tk.Button(brow, text="👁", font=("맑은 고딕", 7), width=1, pady=0,
                      bg="#566573", fg="white",
                      command=lambda k=key, x=idx, c=j: self._preview_click(k, x, c)
                      ).pack(side="left", padx=(1, 0))
            # 녹화 버튼 — 좌표 버튼과 같은 크기, 녹화가 저장돼 있으면 빨간 ●
            _has_rec = bool((slot.get("recs") or {}).get(str(j)))
            rb = tk.Button(cc, text="●" if _has_rec else "⏺",
                           font=("맑은 고딕", 8), width=4, pady=2,
                           fg="white", bg="#c0392b" if _has_rec else "#7f8c8d",
                           command=lambda k=key, x=idx, c=j: self._start_record(k, x, c))
            rb.pack()
            self._pop.setdefault("rec_btns", []).append(rb)
            # [방향][초] 선택 — 방향을 고르면 이 자리는 클릭 대신 방향키 이동
            drow = tk.Frame(cc); drow.pack()
            cur = dirs[j]
            dv = tk.StringVar(value=(cur[0] if cur else "ㅡ"))
            sv2 = tk.StringVar(value=(f"{cur[1]:g}" if cur else "1"))
            dir_vars.append(dv); sec_vars.append(sv2)
            self._pop["dir_vars"].append(dv)
            om = tk.OptionMenu(drow, dv, *DIRS, command=lambda *_: _save_dirs())
            om.config(font=("맑은 고딕", 7), width=1, pady=0, highlightthickness=0)
            om.pack(side="left")
            om2 = tk.OptionMenu(drow, sv2, *[str(i) for i in range(1, 11)],
                                command=lambda *_: _save_dirs())
            om2.config(font=("맑은 고딕", 7), width=1, pady=0, highlightthickness=0)
            om2.pack(side="left")
            # 📋 **이 칸 하나만** 복사/붙여넣기 (2026-10-04 사용자 지시:
            #    "슬롯별 복사 말고 좌표별 복사… 옆에 복사 붙여넣기 되게")
            #    좌표가 슬롯 안에서 밀렸을 때 칸을 제자리로 옮기는 데 쓴다.
            crow = tk.Frame(cc); crow.pack()
            tk.Button(crow, text="복", font=("맑은 고딕", 7), width=2, pady=0,
                      bg="#2980b9", fg="white",
                      command=lambda k=key, x=idx, c=j: self._click_copy(k, x, c)
                      ).pack(side="left", padx=(0, 1))
            tk.Button(crow, text="붙", font=("맑은 고딕", 7), width=2, pady=0,
                      bg="#8e44ad", fg="white",
                      command=lambda k=key, x=idx, c=j: self._click_paste(k, x, c)
                      ).pack(side="left")
            if j < _n_clicks - 1:
                # 클릭 사이 간격: ㅡ 위에 초 입력 (비우면 기본)
                gc = tk.Frame(grid); gc.grid(row=j // 6, column=(j % 6) * 2 + 1)
                _gv = gl[j]
                v = tk.StringVar(value="" if _gv is None else
                                 (f"{_gv:g}" if isinstance(_gv, (int, float)) else str(_gv)))
                gap_vars.append(v)
                en = tk.Entry(gc, textvariable=v, width=6, justify="center",
                              font=("맑은 고딕", 8))
                en.pack()
                tk.Label(gc, text="ㅡ", font=("맑은 고딕", 8, "bold"), fg="#888").pack()
                en.bind("<FocusOut>", _save_gaps); en.bind("<Return>", _save_gaps)
        # 🧭 다 만든 **뒤**에 그 창 바로 옆으로 (2026-11-09) — 멀리 뜨지 않게
        self._pop_beside(win, _host)
    # ── 프리셋 P1~P5 — 좌표 목록에서 번호별로 [그대로/삭제/위치변경]을 골라 저장 ──
    # 던전별 기본 프리셋 구성 — (층, [이름들])
    PRESET_LAYOUT = {
        "수금_오만의탑": [("3층", ["기본!!"]),
                          ("5층", ["기본!!", "빨갱이 48%", "빨갱이 82%", "주홍이 48%", "주홍이 82%"]),
                          ("6층", ["기본!!", "주홍이 48%", "주홍이 82%"]),
                          ("7층", ["기본!!", "주홍이 48%", "주홍이 82%"]),
                          ("8층", ["기본!!", "주홍이 48%", "주홍이 82%"])],
        # 서쪽·북쪽 좌표가 같아 '기본' 한 줄로 합침 + 방향(이동) 한 줄
        "월요일_잊혀진섬": [("기본", ["기본!!", "빨갱이 48%", "빨갱이 82%",
                                      "주홍이 48%", "주홍이 82%"]),
                             # 북쪽·서쪽 동작이 같아서 방향 두 개만 남김
                             ("이동", ["▶▶", "◀◀"])],
        "화요일_에카":     [("", ["기본!!", "빨갱이 82%",
                                  "주홍이 48%", "주홍이 82%"])],
        # 🗡 악몽의섬은 **두 가지 버전**을 프리셋으로 고른다 (2026-10-03 사용자 지시:
        #    "오만의탑처럼 프리셋처럼 만들어줘. 그리고 좌표도 그대로 또는 변경").
        #    오만의탑의 '층 그룹' 과 같은 모양 — 그룹을 눌러 버전을 고른다.
        # ⚠ **앞 그룹(악몽의섬)의 이름·순서를 바꾸지 말 것.** `_presets()` 는
        #    저장된 프리셋을 **번호(index)로** 맞춘다. 라스타바드를 **뒤에 붙였기**
        #    때문에 기존 6개(0~5)의 설정이 그대로 유지된다. 가운데에 끼우면 전부 밀린다.
        "토요일_악몽의섬": [("악몽의섬", ["주홍이 기본!", "주홍이 48%", "주홍이 82%",
                                          "빨갱이 기본!", "빨갱이 48%", "빨갱이 82%"]),
                             ("라스타바드", ["기본!!", "주홍이 48%", "주홍이 82%"]),
                             # 🏴 해적섬 — 악몽의섬과 **똑같고 카드만 해적섬**.
                             #    시간이 남을 때 따로 돌리는 용도라 **⏰ 반복이 없다.**
                             #    ⚠ 반드시 **맨 뒤**에 둔다 (앞 번호가 밀리면
                             #      저장된 프리셋 설정이 전부 어긋난다).
                             ("해적섬", ["주홍이 48%"])],
    }
    PRESET_DEFAULT = [("", ["주홍이 기본!", "주홍이 48%", "주홍이 82%",
                            "빨갱이 기본!", "빨갱이 48%", "빨갱이 82%"])]

    # 층이 달라도 이름이 같으면 함께 저장할 클릭 번호 (0-based) — 오만의탑 12·13번
    PRESET_SYNC_CLICKS = {"수금_오만의탑": (11, 12)}
    # 이름이 같으면 '모든 클릭 설정'을 함께 저장하는 던전 (잊혀진섬 서쪽↔북쪽)
    PRESET_SYNC_ALL = ("월요일_잊혀진섬",)
    # 🧭 '기본' 프리셋이 그 묶음의 **기본** — 저장하면 같은 층의 나머지 프리셋도
    #    똑같이 맞춘다 (**한 방향**: 기본 → 나머지. 나머지를 고쳐도 기본은 안 바뀐다).
    #    `지킬칸` 은 **그 프리셋 것을 그대로 두는 칸**(0부터) — 물약 좌표가 서로 다르다.
    #    사용자(2026-10-03): "기본에서 수정하면 48/82%에 같이 수정이 되어야 한다.
    #    기본이 기본이 되는 거야" / "**좌표를 제외한** 나머지 수정본은 똑같이".
    #    {던전키: {층: (기본 프리셋 이름, 지킬칸들)}}
    PRESET_BASE_SYNC = {RASTA_KEY: {"라스타바드": ("기본!!", (11, 12))}}

    # 녹화를 공유하는 프리셋 짝 — 한쪽에 녹화하면 다른 쪽에도 그대로 복사된다
    # (북 ▶▶ 와 서 ▶▶ 는 같은 동작이라 한 번만 녹화하면 됨)
    PRESET_REC_MIRROR = {"월요일_잊혀진섬": {"북 ▶▶": ["서 ▶▶"], "서 ▶▶": ["북 ▶▶"]}}

    def _preset_layout(self, key):
        return self.PRESET_LAYOUT.get(key, self.PRESET_DEFAULT)

    def _presets(self, key):
        allp = self.cfg.setdefault("_presets", {})
        lst = allp.setdefault(key, [])
        want = [(fl, nm) for fl, names in self._preset_layout(key) for nm in names]
        # 구성이 바뀌었으면(개수/층 정보 없음) 이름·층만 맞춰서 채운다 (설정값은 유지)
        if len(lst) != len(want) or any("floor" not in x for x in lst):
            new = []
            for i, (fl, nm) in enumerate(want):
                old = lst[i] if i < len(lst) else {}
                new.append({"floor": fl, "name": nm, "src": old.get("src", 1),
                            "abs": old.get("abs", False), "items": old.get("items", {})})
            lst = new
            allp[key] = lst
        for pr in lst:                     # 예전 형식(dels/mods) 자동 변환
            if "items" not in pr:
                items = {}
                for n in self._parse_nums(pr.get("dels", ""), clicks_for(key)):
                    items[str(n)] = {"act": "del"}
                for k2, rel in (pr.get("mods") or {}).items():
                    items[str(k2)] = {"act": "mov", "rel": list(rel)}
                pr["items"] = items
        self._preset_ship_overlay(key, lst)
        return lst

    def _preset_ship_overlay(self, key, lst):
        """🚢 로컬 — 던전을 가르는 칸(칸6·27~34)을 **배포판**으로 맞춘다 (2026-11-14).

        메인에서는 아무것도 하지 않는다 (메인 프리셋이 원본). 파일이 없거나 던전이
        다르면 아무것도 하지 않는다. 물약 칸 등 **다른 칸은 로컬 것 그대로**다."""
        try:
            if not PRESET_SHIP_ON or is_main_pc():
                return 0
            d = preset_ship_load()
            if not d or d.get("key") != key:
                return 0
            n = 0
            for pr in lst:
                fl = (pr.get("floor") or "").strip()
                ship = (d.get("floors") or {}).get(fl)
                if not ship:
                    continue
                its = pr.setdefault("items", {})
                for j in (d.get("cells") or PRESET_SHIP_CELLS):
                    k = str(j)
                    new = ship.get(k)
                    if new is None:
                        if k in its:
                            its.pop(k, None)
                            n += 1
                    elif its.get(k) != new:
                        its[k] = json.loads(json.dumps(new))
                        n += 1
            if n and getattr(self, "_ship_logged", None) != d.get("ver"):
                self._ship_logged = d.get("ver")
                self._rlog(u"[프리셋] 🚢 %s 프리셋의 칸6·27~34 를 **배포판(%s)** 으로 맞췄다 "
                           u"(%d칸 · 물약 칸 등 나머지는 이 컴퓨터 것 그대로)"
                           % (key, d.get("ver"), n))
            return n
        except Exception as e:
            try:
                self._rlog(u"[프리셋] ⚠ 배포판을 못 맞췄다: %s" % str(e)[:80])
            except Exception:
                pass
            return 0

    def _preset_ship_export(self, key):
        """🚢 메인 — 프리셋을 저장하면 배포판 파일을 스스로 다시 만든다."""
        try:
            if not PRESET_SHIP_ON or key != RASTA_KEY or not is_main_pc():
                return ""
            d, why = preset_ship_build(key, self.cfg.get("_presets", {}).get(key) or [],
                                       self._client_rects_by_slot())
            if d is None:
                self._rlog(u"[프리셋] ⚠ 배포판을 못 만들었다 — %s" % why)
                return u"   ⚠ 배포판을 못 만들었다 (%s)" % why
            w = preset_ship_write(d)
            if w:
                self._rlog(u"[프리셋] 🚢 배포판을 새로 썼다 (%d곳) — 로컬은 🔄 업데이트로 받는다 "
                           u"(올려야 간다)" % len(w))
                return u"   🚢 배포판 갱신 (올려야 로컬에 간다)"
            return ""
        except Exception as e:
            try:
                self._rlog(u"[프리셋] ⚠ 배포판 오류: %s" % str(e)[:80])
            except Exception:
                pass
            return ""

    def _rec_item_ev(self, it, pr, rects, idx):
        """프리셋의 ⏺ 녹화를 **그 슬롯 클라 좌표**로 → (이벤트, 됐나).

        `evrel`(창 안 상대좌표 · 배포판)이면 그 클라 창 크기 비율로 옮긴다.
        아니면 예전처럼 기준슬롯(src) 절대좌표에서 옮긴다 (`_rec_to_slot`)."""
        ev = it.get("ev") or []
        wr = it.get("evrel")
        if not wr:
            return self._rec_to_slot(ev, rects, max(0, int(pr.get("src", 1)) - 1), idx), True
        if not rects or not (0 <= idx < len(rects)):
            return None, False
        L, T, R, B = rects[idx][0], rects[idx][1], rects[idx][2], rects[idx][3]
        kx = (R - L) / float(wr[0] or 1)
        ky = (B - T) / float(wr[1] or 1)
        out = []
        for e in ev:
            e = list(e)
            if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm"):
                e[2] = int(round(float(e[2]) * kx)) + L
                e[3] = int(round(float(e[3]) * ky)) + T
            out.append(e)
        return out, True

    def _preset_short(self, key, pi):
        """버튼용 이름 (없으면 P번호)."""
        pr = self._presets(key)[pi]
        nm = (pr.get("name") or "").strip()
        return nm if nm else ("P" + str(pi + 1))

    def _preset_full(self, key, pi):
        """층 + 이름 (슬롯 이름으로 기록할 때 사용)."""
        pr = self._presets(key)[pi]
        fl = (pr.get("floor") or "").strip()
        nm = (pr.get("name") or "").strip() or ("P" + str(pi + 1))
        return (fl + " " + nm).strip()

    @staticmethod
    def _preset_color(name):
        """이름으로 색 배정 — 기본=진회색, 주홍이=보라 계열, 빨갱이=빨강 계열
        (48% < 82% 순으로 점점 밝게)."""
        nm = (name or "").strip()
        if not nm:
            return "#2c3e50"
        if "▶" in nm:
            return "#1a5276"          # ▶▶ — 진한 파랑
        if "◀" in nm:
            return "#117864"          # ◀◀ — 진한 초록
        if "빨갱이" in nm or "빨갱" in nm:
            if "82" in nm: return "#e74c3c"
            if "48" in nm: return "#c0392b"
            return "#7b241c"
        if "주홍" in nm:
            if "82" in nm: return "#9b59b6"
            if "48" in nm: return "#7d3c98"
            return "#5b2c6f"
        return "#2c3e50"            # 기본!! 등

    def _build_preset_rows(self, parent, key, idx):
        """프리셋 버튼을 층별 박스로 묶어 배치 — 층 제목 아래에 버튼들(많으면 2줄)."""
        wrap = tk.Frame(parent)
        wrap.pack(fill="x", padx=10, pady=(4, 2))
        if not hasattr(self, "_preset_btns"):
            self._preset_btns = {}
        self._preset_btns[key] = []
        pi = 0
        for fl, names in self._preset_layout(key):
            box = tk.LabelFrame(wrap, text=(fl or "프리셋"),
                                font=("맑은 고딕", 9, "bold"), fg="#7d6608",
                                padx=4, pady=3, bd=2, relief="groove")
            box.pack(side="left", padx=4, pady=2, anchor="n")
            per = 3 if len(names) > 3 else len(names)   # 3개 넘으면 2줄로
            rows = []
            for r in range((len(names) + per - 1) // max(per, 1)):
                _r = tk.Frame(box); _r.pack(fill="x")
                rows.append(_r)
            for k2, _nm in enumerate(names):
                _b = tk.Button(rows[k2 // per] if rows else box,
                               text=self._preset_short(key, pi),
                               font=("맑은 고딕", 8, "bold"), width=9,
                               bg=self._preset_color(self._preset_short(key, pi)),
                               fg="white", pady=2,
                               command=lambda k=key, x=idx, q=pi: self._apply_preset(k, x, q))
                _b.pack(side="left", padx=2, pady=1)
                self._preset_btns[key].append(_b)
                pi += 1
        return wrap
    def _preset_label(self, key, pi):
        """버튼에 보일 글자 — 라스타바드 그림 자리는 🗡 로 따로 센다 (2026-10-03).

        그냥 '(n개)' 만 보여주면 그림을 넣었는지 알 수 없어 '저장이 안 된다' 고 느낀다."""
        pr = self._presets(key)[pi]
        items = pr.get("items") or {}
        nm = pr.get("name") or ("P" + str(pi + 1))
        n_img = sum(1 for v in items.values()
                    if (v or {}).get("act") in RASTA_MODES)
        n_etc = len(items) - n_img
        if not items:
            return nm
        tail = []
        if n_etc:
            tail.append(str(n_etc) + "개")
        if n_img:
            tail.append("🗡" + str(n_img))
        return nm + chr(10) + "(" + " ".join(tail) + ")"

    def _open_preset_win(self, key):
        """프리셋 편집 — 좌표 1~N번을 전부 보여주고 번호별로 그대로/삭제/위치변경 선택."""
        old = getattr(self, "_preset_win", None)
        if old and old.winfo_exists():
            try: old.destroy()
            except Exception: pass
        d = next(x for x in DUNGEONS if x["key"] == key)
        win = tk.Toplevel(self); self._preset_win = win
        # 🕐 **어느 코드로 도는지** 제목에 박는다 (2026-10-03).
        #    섬 실행기는 런처와 **다른 프로세스**라, 코드를 배포해도 **열려 있던 창은
        #    옛 코드로 계속 돈다.** 그걸 모르고 "안 된다"를 여러 번 헛짚었다.
        #    제목의 시각이 바탕화면 파일 시각과 다르면 **창을 닫았다 다시 열어야 한다.**
        try:
            import datetime as _dt
            _bt = _dt.datetime.fromtimestamp(
                os.path.getmtime(os.path.abspath(__file__))).strftime("%m-%d %H:%M")
        except Exception:
            _bt = "?"
        win.title("프리셋 편집 — " + d["label"].replace(chr(10), " ")
                  + f"   [코드 {_bt}]")
        win.attributes("-topmost", True)
        self._pw = {"key": key, "pi": 0, "items": {}, "cells": [],
                    "name": tk.StringVar(), "src": tk.StringVar(value="1")}
        top = tk.Frame(win); top.pack(fill="x", padx=10, pady=(10, 4))
        self._pw["tabs"] = []
        tabbox = tk.Frame(win); tabbox.pack(fill="x", padx=10)
        _pi = 0
        for fl, names in self._preset_layout(key):
            _box = tk.LabelFrame(tabbox, text=(fl or "프리셋"),
                                 font=("맑은 고딕", 9, "bold"), fg="#7d6608",
                                 padx=4, pady=3, bd=2, relief="groove")
            _box.pack(side="left", padx=4, pady=2, anchor="n")
            _per = 3 if len(names) > 3 else len(names)
            _rows = []
            for _r in range((len(names) + _per - 1) // max(_per, 1)):
                _f = tk.Frame(_box); _f.pack(fill="x")
                _rows.append(_f)
            for _k, _nm in enumerate(names):
                b = tk.Button(_rows[_k // _per] if _rows else _box,
                              text=self._preset_short(key, _pi),
                              font=("맑은 고딕", 8, "bold"), width=9, pady=2,
                              bg=self._preset_color(self._preset_short(key, _pi)), fg="white",
                              command=lambda x=_pi: self._preset_load(x))
                b.pack(side="left", padx=2, pady=1)
                self._pw["tabs"].append(b)
                _pi += 1
        tk.Label(top, text="이름", font=("맑은 고딕", 9, "bold")).pack(side="left", padx=(12, 2))
        tk.Entry(top, textvariable=self._pw["name"], font=("맑은 고딕", 10), width=16).pack(side="left")
        tk.Label(top, text="기준슬롯", font=("맑은 고딕", 9)).pack(side="left", padx=(10, 2))
        tk.Spinbox(top, from_=1, to=SLOTS, textvariable=self._pw["src"], width=3,
                   font=("맑은 고딕", 9)).pack(side="left")
        _h = ("번호칸을 누르면 [그대로 → ✖삭제 → 🖼그림클릭 → 👁확인만] 순서로 바뀝니다. "
              "[위치]는 그 번호를 바꿀 자리를 화면에서 찍습니다." + chr(10)
              + "🗡 라스타바드: 🖼 로 그 화면에만 있는 것을 자르고, 🎯 로 둘 중 "
              "[맨위/왼쪽/1등] 을 고릅니다 (🖼 오른쪽클릭 = 그림 지우기)." + chr(10)
              + "저장 후 슬롯 좌표 팝업에서 그 프리셋 버튼을 누르면 그 번호들만 바뀝니다 (나머지는 그대로)."
              + ((chr(10) + f"🗡 악몽의섬/라스타바드: 1~{RASTA_RANGE[0]-1}번은 "
                  f"**공용**(그대로 두세요) · {RASTA_RANGE[0]}~{RASTA_RANGE[1]}번부터 갈립니다. "
                  f"악몽의섬 프리셋에는 아래 [🗡 {RASTA_RANGE[0]}~{RASTA_RANGE[1]}번 ✖삭제로] 를 "
                  f"눌러 비워두세요.") if key == RASTA_KEY else ""))
        tk.Label(win, text=_h, font=("맑은 고딕", 8), fg="#555",
                 justify="left").pack(anchor="w", padx=10)
        lg = tk.Frame(win); lg.pack(anchor="w", padx=10, pady=(2, 0))
        tk.Label(lg, text=" 그대로 ", font=("맑은 고딕", 8), bg="#dfe3e6").pack(side="left")
        tk.Label(lg, text=" ✖ 삭제 ", font=("맑은 고딕", 8), bg="#c0392b", fg="white").pack(side="left", padx=4)
        tk.Label(lg, text=" 📍 위치변경 ", font=("맑은 고딕", 8), bg="#f39c12", fg="black").pack(side="left")
        tk.Label(lg, text=" ⏺ 녹화 ", font=("맑은 고딕", 8), bg="#8e44ad", fg="white").pack(side="left", padx=4)
        tk.Label(lg, text="  (아래 칸에 찍은 좌표·녹화 길이가 표시됩니다)",
                 font=("맑은 고딕", 8), fg="#888").pack(side="left")
        grid = tk.Frame(win); grid.pack(padx=10, pady=6)
        for jx in range(clicks_for(key)):
            cell = tk.Frame(grid, bd=1, relief="groove", padx=2, pady=1)
            cell.grid(row=jx // 6, column=jx % 6, padx=3, pady=3, sticky="n")
            tk.Label(cell, text=str(jx + 1), font=("맑은 고딕", 8, "bold"), fg="#555").pack()
            srow = tk.Frame(cell); srow.pack(pady=(1, 0))
            sb = tk.Button(srow, text="그대로", font=("맑은 고딕", 8), width=8,
                           bg="#dfe3e6", command=lambda x=jx: self._preset_toggle(x))
            sb.pack(side="left")
            tk.Button(srow, text="👁", font=("맑은 고딕", 8), width=2,
                      bg="#566573", fg="white",
                      command=lambda x=jx: self._preset_preview(x)).pack(side="left", padx=(2, 0))
            pb = tk.Button(cell, text="위치", font=("맑은 고딕", 8), width=8,
                           bg="#2980b9", fg="white",
                           command=lambda x=jx: self._preset_pick_one(x))
            pb.pack(pady=(1, 0))
            rb = tk.Button(cell, text="⏺ 녹화", font=("맑은 고딕", 8), width=8,
                           bg="#7f8c8d", fg="white",
                           command=lambda x=jx: self._preset_record(x))
            rb.pack(pady=(1, 0))
            # 🗡 라스타바드 — 그림 자리일 때만 쓰는 두 버튼 (2026-10-03)
            grow = tk.Frame(cell); grow.pack(pady=(1, 0))
            gb = tk.Button(grow, text="🖼", font=("맑은 고딕", 8), width=3,
                           bg="#95a5a6", fg="white",
                           command=lambda x=jx: self._preset_grab_img(x))
            gb.pack(side="left")
            gb.bind("<Button-3>", lambda e, x=jx: self._rasta_del(self._pw["key"], x))
            tb = tk.Button(grow, text="🎯", font=("맑은 고딕", 8), width=4,
                           bg="#95a5a6", fg="white",
                           command=lambda x=jx: self._preset_pick_mode(x))
            tb.pack(side="left", padx=(2, 0))
            qb = tk.Button(grow, text="🔍", font=("맑은 고딕", 8), width=3,
                           bg="#2471a3", fg="white",
                           command=lambda x=jx: self._preset_probe_img(x))
            qb.pack(side="left", padx=(2, 0))
            ob = tk.Button(grow, text="📍", font=("맑은 고딕", 8), width=3,
                           bg="#95a5a6", fg="white",
                           command=lambda x=jx: self._preset_pick_offset(x))
            ob.pack(side="left", padx=(2, 0))
            ob.bind("<Button-3>", lambda e, x=jx: self._preset_del_offset(x))
            ab = tk.Button(grow, text="📐", font=("맑은 고딕", 8), width=3,
                           bg="#95a5a6", fg="white",
                           command=lambda x=jx: self._preset_grab_area(x))
            ab.pack(side="left", padx=(2, 0))
            ab.bind("<Button-3>", lambda e, x=jx: self._preset_del_area(x))
            self._pw["cells"].append({"area": ab, "state": sb, "pick": pb, "rec": rb,
                                      "img": gb, "tgt": tb, "probe": qb,
                                      "off": ob})
        bot = tk.Frame(win); bot.pack(pady=(2, 10))
        tk.Button(bot, text="저장", font=("맑은 고딕", 10, "bold"), bg="#1e8449", fg="white",
                  width=10, command=self._preset_store).pack(side="left", padx=4)
        tk.Button(bot, text="전부 그대로", font=("맑은 고딕", 9), bg="#7f8c8d", fg="white",
                  command=self._preset_clear).pack(side="left", padx=4)
        if key == RASTA_KEY:
            _a, _b = RASTA_RANGE
            tk.Button(bot, text=f"🗡 {_a}~{_b}번 ✖삭제로",
                      font=("맑은 고딕", 9, "bold"), bg="#c0392b", fg="white",
                      activebackground="#922b21",
                      command=lambda: self._preset_fill_range("del")
                      ).pack(side="left", padx=4)
            tk.Button(bot, text=f"🗡 {_a}~{_b}번 그대로",
                      font=("맑은 고딕", 9), bg="#5d6d7e", fg="white",
                      command=lambda: self._preset_fill_range(None)
                      ).pack(side="left", padx=4)
        tk.Button(bot, text="↻ 쓰던 슬롯 전부 다시 적용", font=("맑은 고딕", 9, "bold"),
                  bg="#b9770e", fg="white",
                  command=self._preset_reapply).pack(side="left", padx=4)
        tk.Button(bot, text="닫기", font=("맑은 고딕", 9), command=win.destroy).pack(side="left", padx=4)
        if key == RASTA_KEY:
            # 🗡 같은 화면(확인창 등)이 여러 번 나올 때 — 칸을 통째로 가져온다
            cp = tk.Frame(win); cp.pack(pady=(0, 4))
            tk.Label(cp, text="🗡 칸 복사 (그림·🎯·📍 전부)",
                     font=("맑은 고딕", 9, "bold"), fg="#5b2c6f").pack(side="left")
            self._pw["cp_from"] = tk.StringVar(value="29")
            self._pw["cp_to"] = tk.StringVar(value="32")
            tk.Spinbox(cp, from_=1, to=clicks_for(key), width=3,
                       textvariable=self._pw["cp_from"],
                       font=("맑은 고딕", 9)).pack(side="left", padx=(6, 2))
            tk.Label(cp, text="번 →", font=("맑은 고딕", 9)).pack(side="left")
            tk.Spinbox(cp, from_=1, to=clicks_for(key), width=3,
                       textvariable=self._pw["cp_to"],
                       font=("맑은 고딕", 9)).pack(side="left", padx=(2, 4))
            tk.Label(cp, text="번", font=("맑은 고딕", 9)).pack(side="left")
            tk.Button(cp, text="복사", font=("맑은 고딕", 9, "bold"),
                      bg="#5b2c6f", fg="white", activebackground="#4a235a",
                      command=self._preset_copy_cell).pack(side="left", padx=(6, 0))
        # 📣 이 창 자신의 상태줄 — 안내가 **섬 실행기 상태줄**로만 가면
        #    이 창이 그 앞에 떠 있어서 사용자가 아무것도 못 본다 (2026-10-03 신고:
        #    "드래그 하라면서 아무것도 안 되는데"). 여기에도 같이 띄운다.
        self._pw["msg"] = tk.Label(win, text="", font=("맑은 고딕", 9, "bold"),
                                   fg="#1a5276", justify="left", anchor="w",
                                   wraplength=720)
        self._pw["msg"].pack(fill="x", padx=10, pady=(0, 8))
        self._preset_load(0)

    def _preset_load(self, pi):
        pw = self._pw; key = pw["key"]
        pr = self._presets(key)[pi]
        pw["pi"] = pi
        pw["items"] = {k2: dict(v) for k2, v in (pr.get("items") or {}).items()}
        pw["name"].set(pr.get("name", ""))
        pw["src"].set(str(pr.get("src", 1)))
        for x, b in enumerate(pw["tabs"]):
            base = self._preset_color(self._preset_short(key, x))
            # 어느 프리셋에 무엇이 들었는지 탭에서 바로 보이게 (2026-10-03)
            b.config(text=self._preset_label(key, x))
            b.config(bg=base, fg="white",
                     relief="sunken" if x == pi else "raised",
                     bd=4 if x == pi else 1,
                     highlightbackground="#f1c40f")
        self._preset_refresh_cells()

    def _preset_refresh_cells(self):
        pw = self._pw
        for jx, c in enumerate(pw["cells"]):
            it = pw["items"].get(str(jx))
            if not it:                                   # 그대로 — 회색
                c["state"].config(text="그대로", bg="#dfe3e6", fg="black")
                c["pick"].config(text="위치찍기", bg="#95a5a6", fg="white",
                                 relief="raised", bd=1)
            elif it.get("act") == "del":                 # 삭제 — 빨강
                c["state"].config(text="✖ 삭제", bg="#c0392b", fg="white")
                c["pick"].config(text="위치찍기", bg="#95a5a6", fg="white",
                                 relief="raised", bd=1)
            elif it.get("act") == "rec":                 # 녹화 — 보라
                ev = it.get("ev") or []
                dur = ev[-1][0] if ev else 0
                c["state"].config(text="⏺ 녹화", bg="#8e44ad", fg="white")
                c["pick"].config(text="녹화 사용", bg="#95a5a6", fg="white",
                                 relief="raised", bd=1)
            elif it.get("act") == CARD_MODE:             # 🃏 내 카드 — 청록
                c["state"].config(text="🃏 내 카드", bg="#117864", fg="white")
                c["pick"].config(text="슬롯마다 다름", bg="#95a5a6", fg="white",
                                 relief="raised", bd=1)
            elif it.get("act") in RASTA_MODES:   # 🗡 그림 자리 — 남보라
                _is_see = it.get("act") == RASTA_SEE
                c["state"].config(text=("👁 확인만" if _is_see else "🖼 그림클릭"),
                                  bg="#5b2c6f", fg="white")
                c["pick"].config(text=("누르지 않음" if _is_see else "그림자리 클릭"),
                                 bg="#95a5a6", fg="white", relief="raised", bd=1)
            else:                                        # 위치 지정 — 노랑/주황 (한눈에 구분)
                rel = it.get("rel") or [0, 0]
                c["state"].config(text="📍 위치변경", bg="#f39c12", fg="black")
                c["pick"].config(text="✔ " + str(rel[0]) + "," + str(rel[1]),
                                 bg="#f1c40f", fg="black", relief="sunken", bd=3)
            _ri = (it or {}).get("act") in RASTA_MODES
            if c.get("img") is not None:
                _have = os.path.exists(rasta_img_path(jx))
                c["img"].config(
                    text=("🖼" if _have else "🖼"),
                    bg=("#7d3c98" if (_ri and _have) else
                        ("#c0392b" if _ri else "#95a5a6")), fg="white")
                _pk = {"top": "맨위", "left": "왼쪽", "best": "1등"}.get(
                    (it or {}).get("pick") or "top", "맨위")
                c["tgt"].config(text=(_pk if _ri else "🎯"),
                                bg=("#2471a3" if _ri else "#95a5a6"), fg="white")
            if c.get("area") is not None:
                _ar = rasta_area(jx)
                c["area"].config(text=("📐" if _ar else "📐"),
                                 bg=("#117864" if (_ri and _ar) else "#95a5a6"),
                                 fg="white")
            if c.get("off") is not None:
                _of = (it or {}).get("off")
                c["off"].config(
                    text=(f"{_of[0]:+d},{_of[1]:+d}" if _of else "📍"),
                    width=(8 if _of else 3),
                    bg=("#d35400" if _of else ("#7f8c8d" if _ri else "#95a5a6")),
                    fg="white")
            rbtn = c.get("rec")
            if rbtn is not None:
                if it and it.get("act") == "rec":
                    ev = it.get("ev") or []
                    dur = ev[-1][0] if ev else 0
                    rbtn.config(text="● " + format(dur, ".1f") + "초", bg="#8e44ad")
                else:
                    rbtn.config(text="⏺ 녹화", bg="#7f8c8d")

    def _preset_record(self, jx):
        """프리셋 칸에 동영상(녹화)을 담는다 — 적용하면 그 슬롯의 그 번호가 녹화로 바뀐다."""
        pw = self._pw
        try:
            base = int(pw["src"].get()) - 1
        except Exception:
            base = 0
        self._status.set("⏺ 프리셋 클릭 " + str(jx + 1) + "번 녹화 — 3초 후 시작, ESC로 종료")
        self._start_record(pw["key"], base, jx,
                           sink=lambda ev, x=jx: self._preset_rec_done(x, ev))

    def _preset_rec_done(self, jx, ev):
        pw = getattr(self, "_pw", None)
        if not pw:
            return
        pw["items"][str(jx)] = {"act": "rec", "ev": ev}
        self._preset_refresh_cells()
        # 같은 동작을 쓰는 짝 프리셋에도 그대로 복사 (북 ▶▶ ↔ 서 ▶▶)
        mirrored = []
        try:
            key = pw["key"]
            pres = self._presets(key)
            me = (pres[pw["pi"]].get("name") or "").strip()
            for tgt in (self.PRESET_REC_MIRROR.get(key, {}).get(me) or []):
                for oi, other in enumerate(pres):
                    if (other.get("name") or "").strip() != tgt or oi == pw["pi"]:
                        continue
                    it2 = other.setdefault("items", {})
                    it2[str(jx)] = {"act": "rec", "ev": list(ev)}
                    mirrored.append(tgt)
            if mirrored:
                save_cfg(self.cfg)
        except Exception:
            pass
        dur = ev[-1][0] if ev else 0
        _mm = (" / " + ", ".join(mirrored) + " 에도 복사됨") if mirrored else ""
        self._status.set("✔ 프리셋 클릭 " + str(jx + 1) + "번에 녹화 저장 (" +
                         format(dur, ".1f") + "초, 동작 " + str(len(ev)) + "개)" + _mm +
                         " — [저장]을 눌러야 반영됩니다")

    def _preset_preview(self, jx):
        """이 번호가 어디를 클릭하는지 점으로 보여준다.
        위치변경이 지정돼 있으면 그 자리, 아니면 기준 슬롯의 현재 좌표."""
        pw = self._pw
        key = pw["key"]
        try:
            base = int(pw["src"].get()) - 1
        except Exception:
            base = 0
        it = pw["items"].get(str(jx))
        rects = self._client_rects_by_slot()
        pos = None
        if it and it.get("act") == "mov":
            rel = it.get("rel") or [0, 0]
            pos = ([rel[0] + rects[base][0], rel[1] + rects[base][1]]
                   if (rects and not pw.get("abs")) else list(rel))
            src_txt = "프리셋 지정 위치"
        else:
            cs = self.cfg[key][base].get("coords", [])
            pos = cs[jx] if jx < len(cs) else None
            src_txt = "기준 슬롯 #" + str(base + 1) + " 현재 좌표"
        if not pos:
            self._status.set("클릭 " + str(jx + 1) + "번: 보여줄 좌표가 없습니다 (" + src_txt + " 없음)")
            return
        self._status.set("👁 클릭 " + str(jx + 1) + "번 — " + src_txt +
                         " (" + str(pos[0]) + "," + str(pos[1]) + ")")
        _PresetDotOverlay(self, jx + 1, pos, src_txt)

    # 번호칸을 누를 때 돌아가는 순서 — 라스타바드용 '그림' 두 가지를 끼웠다
    # (2026-10-03). 📍위치변경·⏺녹화 는 각자 버튼으로 정하므로 이 순환에 없다.
    TOGGLE_CYCLE = [None, "del", RASTA_CLICK, RASTA_SEE, CARD_MODE]
    TOGGLE_NAME = {None: "그대로", "del": "✖ 삭제",
                   RASTA_CLICK: "🖼 그림클릭", RASTA_SEE: "👁 확인만",
                   CARD_MODE: "🃏 내 카드"}

    def _preset_toggle(self, jx):
        """번호칸 클릭 → 그대로 → ✖삭제 → 🖼그림클릭 → 👁확인만 → 그대로 …"""
        pw = self._pw
        cur = pw["items"].get(str(jx)) or {}
        act = cur.get("act")
        if act in ("mov", "rec"):        # 위치·녹화는 한 번에 '그대로'로 푼다
            pw["items"].pop(str(jx), None)
            self._status.set(f"클릭 {jx+1} 번 → 그대로 (지정한 "
                             + ("위치" if act == "mov" else "녹화") + " 해제됨)")
            self._preset_refresh_cells(); return
        i = self.TOGGLE_CYCLE.index(act) if act in self.TOGGLE_CYCLE else 0
        nxt = self.TOGGLE_CYCLE[(i + 1) % len(self.TOGGLE_CYCLE)]
        if nxt is None:
            pw["items"].pop(str(jx), None)
        else:
            it = {"act": nxt}
            if nxt in RASTA_MODES:
                it["pick"] = cur.get("pick") or "top"
            pw["items"][str(jx)] = it
        _n = self.TOGGLE_NAME[nxt]
        self._status.set(f"클릭 {jx+1} 번 → {_n}"
                         + ("  (🖼 로 그림을 잘라 등록하세요)"
                            if nxt in RASTA_MODES else ""))
        self._preset_refresh_cells()

    def _preset_pick_mode(self, jx):
        """🎯 둘 중 어느 것을 고를지 — 맨위 → 맨왼쪽 → 점수1등 순환."""
        pw = self._pw
        it = pw["items"].get(str(jx))
        if not it or it.get("act") not in RASTA_MODES:
            self._status.set(f"클릭 {jx+1} 번은 그림 자리가 아닙니다 "
                             f"(번호칸을 눌러 🖼 그림클릭 으로 바꾸세요)")
            return
        order = ["top", "left", "best"]
        nm = {"top": "맨위", "left": "맨왼쪽", "best": "점수1등"}
        cur = it.get("pick") or "top"
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "top"
        it["pick"] = nxt
        self._status.set(f"클릭 {jx+1} 번 — 둘 중 '{nm[nxt]}' 을 고릅니다")
        self._preset_refresh_cells()

    def _preset_pick_offset(self, jx):
        """📍 '그림에서 얼마나 떨어진 곳을 누를지' 를 화면에서 찍는다.

        쓰는 법: 그 화면을 1번(기준슬롯) 클라에 띄워두고 📍 → **누를 자리를 클릭**.
        그림이 지금 어디서 잡히는지 보고 **그 자리와의 차이**를 저장한다.
        그래서 글자로 찾고 그 위/옆의 네모를 누를 수 있다 —
        똑같이 생긴 큐브가 둘이어도 글자가 다르므로 틀린 것을 누르지 않는다.
        오른쪽 클릭 = 떨어짐 지우기(그림 가운데를 누름)."""
        it = self._pw["items"].get(str(jx)) or {}
        if it.get("act") not in (RASTA_CLICK,):
            it = {"act": RASTA_CLICK, "pick": it.get("pick") or "top"}
            self._pw["items"][str(jx)] = it
            self._preset_refresh_cells()
        if not os.path.exists(rasta_img_path(jx)):
            self._pmsg(f"📍 {jx+1}번 칸에 그림이 없습니다 — 먼저 [🖼] 로 "
                       f"그 화면의 글자를 잘라주세요")
            return
        key = self._pw["key"]
        try:
            si = max(1, min(SLOTS, int(self._pw["src"].get()))) - 1
        except Exception:
            si = 0
        slots = self.cfg.get(key) or []
        anchor = next((c for c in ((slots[si] if si < len(slots) else {})
                                   .get("coords") or []) if c), None)
        if not anchor:
            self._pmsg(f"📍 기준슬롯 #{si+1} 에 좌표가 없어 어느 클라인지 "
                             f"알 수 없습니다")
            return
        gx, gy, gv = rasta_find(jx, anchor, pick=(it.get("pick") or "top"))
        if gx is None:
            self._pmsg(f"📍 지금 그림을 못 찾았습니다 (최고 {gv:.2f}) — "
                             f"그 화면을 기준슬롯 #{si+1} 클라에 띄워두고 다시 누르세요")
            return
        self._off_target = (jx, gx, gy)
        try:
            self._preset_win.withdraw()
        except Exception:
            pass
        self.withdraw()
        self._status.set(f"📍 {jx+1}번 — 실제로 **누를 자리**를 클릭하세요 "
                         f"(그림은 ({gx},{gy}) 에서 찾았습니다)")
        self.after(250, lambda: RastaGrabOverlay(
            self, self._on_offset_pick, f"{jx+1}번 — 누를 자리를 클릭"))

    def _on_offset_pick(self, x, y, w, h):
        self.deiconify()
        jx, gx, gy = getattr(self, "_off_target", (0, 0, 0))
        # 드래그했으면 그 가운데, 그냥 클릭했으면 그 점
        px, py = (x + w // 2, y + h // 2) if (w > 4 and h > 4) else (x, y)
        dx, dy = int(px) - int(gx), int(py) - int(gy)
        it = self._pw["items"].setdefault(str(jx), {"act": RASTA_CLICK,
                                                    "pick": "top"})
        it["off"] = [dx, dy]
        self._status.set(f"📍 {jx+1}번 — 그림에서 ({dx:+d}, {dy:+d}) 떨어진 곳을 "
                         f"누릅니다 — [저장] 을 눌러주세요")
        self._rlog(f"[라스타] {jx+1}번 누를자리 떨어짐 {dx:+d},{dy:+d}")
        self._preset_refresh_cells()
        self._reopen_preset_win(self._pw["key"])

    def _preset_del_offset(self, jx):
        it = self._pw["items"].get(str(jx)) or {}
        if it.pop("off", None) is not None:
            self._status.set(f"📍 {jx+1}번 — 떨어짐을 지웠습니다 "
                             f"(그림 가운데를 누릅니다) — [저장] 하세요")
        else:
            self._status.set(f"📍 {jx+1}번 — 떨어짐이 없습니다 (그림 가운데를 누름)")
        self._preset_refresh_cells()

    def _preset_probe_img(self, jx):
        """🔍 이 칸의 그림이 **지금** 잡히는지 확인한다 (클릭하지 않는다).

        어느 클라에서 볼지는 편집창의 **기준슬롯** 번호를 쓴다.
        후보를 전부 보여주므로, 비슷한 그림이 둘일 때 🎯(맨위/왼쪽)이
        무엇을 고르는지 **누르기 전에** 알 수 있다."""
        key = self._pw["key"]
        it = (self._pw["items"].get(str(jx)) or {})
        if not os.path.exists(rasta_img_path(jx)):
            self._pmsg(f"🔍 {jx+1}번 칸에 그림이 없습니다 — 🖼 로 먼저 잘라주세요")
            return
        try:
            si = max(1, min(SLOTS, int(self._pw["src"].get()))) - 1
        except Exception:
            si = 0
        slot = (self.cfg.get(key) or [{}])[si] if (self.cfg.get(key) or []) else {}
        anchor = next((c for c in (slot.get("coords") or []) if c), None)
        if not anchor:
            self._pmsg(f"🔍 기준슬롯 #{si+1} 에 좌표가 하나도 없어 "
                             f"어느 클라인지 알 수 없습니다")
            return
        pick = it.get("pick") or "top"
        cand, mx = rasta_find_all(jx, anchor)
        _ar = rasta_area(jx)
        lines = [f"{jx+1}번 칸 · 기준슬롯 #{si+1} · 기준 {rasta_thr(jx):.2f}"
                 + (f" · 📐 범위 ({_ar[0]},{_ar[1]}) {_ar[2]}x{_ar[3]}"
                    if _ar else " · 📐 범위 없음 (창 전체)"),
                 f"그림: {os.path.basename(rasta_img_path(jx))}", ""]
        if not cand:
            lines.append(f"✘ 못 찾았습니다 (최고 일치도 {mx:.2f})")
            lines.append("")
            lines.append("· 그 화면이 지금 안 떠 있거나")
            lines.append("· 그림이 그 화면과 다릅니다 (🖼 로 다시 잘라보세요)")
        else:
            lines.append(f"✔ {len(cand)}개 찾았습니다 (위 → 아래 순서)")
            for n, (x, y, v) in enumerate(cand, 1):
                lines.append(f"   {n}. 일치도 {v:.2f}  자리 ({x}, {y})")
            _nm = {"top": "맨위", "left": "맨왼쪽", "best": "점수1등"}.get(pick, "맨위")
            gx, gy, gv = rasta_find(jx, anchor, pick=pick)[0:3] if True else (0, 0, 0)
            lines.append("")
            lines.append(f"🎯 지금 설정({_nm}) 으로는 → ({gx}, {gy}) 일치도 {gv:.2f}")
            _of = it.get("off")
            if _of:
                lines.append(f"📍 실제로 누를 자리 → "
                             f"({gx + _of[0]}, {gy + _of[1]})  "
                             f"(그림에서 {_of[0]:+d},{_of[1]:+d})")
            else:
                lines.append("📍 떨어짐 없음 — 그림 가운데를 누릅니다")
            if len(cand) > 1:
                lines.append("")
                lines.append("※ 비슷한 그림이 여러 개입니다 — 🎯 로 어느 것을 "
                             "고를지 정하세요")
        self._status.set(f"🔍 {jx+1}번 — "
                         + (f"{len(cand)}개 찾음" if cand
                            else f"못 찾음 (최고 {mx:.2f})"))
        self._rlog("[라스타] 🔍 " + " | ".join(x.strip() for x in lines if x.strip()))
        self._show_rasta_probe(chr(10).join(lines))

    def _show_rasta_probe(self, body):
        w = tk.Toplevel(self); w.title("🔍 그림 확인")
        w.attributes("-topmost", True)
        t = tk.Text(w, font=("맑은 고딕", 9), width=46, height=16)
        t.pack(fill="both", expand=True, padx=8, pady=8)
        t.insert("end", str(body)); t.config(state="disabled")
        tk.Button(w, text="닫기", font=("맑은 고딕", 9), width=10,
                  command=w.destroy).pack(pady=(0, 8))

    def _preset_grab_area(self, jx):
        """📐 **그림을 찾을 범위**를 화면에서 드래그해 정한다.

        작은 글자는 창 전체를 훑으면 엉뚱한 곳이 더 높게 나온다 — 범위를 좁히면
        그게 사라진다 (2026-10-04 실측: 헛걸림 0.58 → 0.19).
        **기준슬롯 창 왼쪽위 기준**으로 저장하므로 16슬롯에 전부 적용된다.
        오른쪽 클릭 = 범위 지우기 (창 전체로 되돌림)."""
        self._rasta_area_target = (self._pw["key"], jx)
        self.withdraw()
        self._pmsg(f"📐 {jx+1}번 칸 — 그 그림이 **뜰 수 있는 곳**을 넉넉히 "
                   f"드래그하세요 (캐릭이 움직여도 들어오게)")
        self._rlog(f"[라스타] 📐 {jx+1}번 범위 드래그 시작")

        def _mk():
            try:
                RastaGrabOverlay(self, self._on_rasta_area, f"{jx+1}번 칸 찾을 범위")
            except Exception as e:
                import traceback
                self._rlog("[라스타] 📐 오버레이 실패 "
                           + traceback.format_exc().replace(chr(10), " | ")[:600])
                self.deiconify()
                self._reopen_preset_win(self._pw["key"])
                self._pmsg(f"🚨 드래그 화면을 못 띄웠습니다: {e}")
        self.after(250, _mk)

    def _on_rasta_area(self, x, y, w, h):
        """드래그한 사각형을 **기준슬롯 창 왼쪽위 기준**으로 바꿔 저장한다."""
        self.deiconify()
        key, j = getattr(self, "_rasta_area_target", (RASTA_KEY, 0))
        self._reopen_preset_win(key)
        if w < 12 or h < 12:
            self._pmsg("📐 너무 작습니다 — 다시 드래그해주세요")
            return
        try:
            si = max(0, int(self._pw["src"].get()) - 1)
        except Exception:
            si = 0
        rects = self._client_rects_by_slot()
        if not rects or si >= len(rects):
            self._pmsg(f"📐 클라 16개를 못 찾았습니다 — 기준슬롯 #{si+1} 창을 "
                       f"확인해주세요")
            return
        L, T = rects[si][0], rects[si][1]
        dx, dy = int(x) - L, int(y) - T
        a = {"dx": dx, "dy": dy, "w": int(w), "h": int(h)}
        try:
            with open(rasta_area_path(j), "w", encoding="utf-8") as f:
                json.dump(a, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._pmsg(f"📐 저장 실패: {e}")
            return
        self._preset_refresh_cells()
        self._pmsg(f"📐 {j+1}번 칸 찾을 범위 = 창 왼쪽위에서 ({dx},{dy}) "
                   f"크기 {int(w)}x{int(h)}  — [🔍] 로 확인해보세요 "
                   f"(16슬롯 전부에 적용됩니다)")
        self._rlog(f"[라스타] 📐 {j+1}번 범위 {a} (기준슬롯 #{si+1})")

    def _preset_del_area(self, jx):
        """📐 오른쪽 클릭 — 범위를 지워 창 전체에서 찾게 되돌린다."""
        p = rasta_area_path(jx)
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception as e:
                self._pmsg(f"📐 지우기 실패: {e}"); return
            self._preset_refresh_cells()
            self._pmsg(f"📐 {jx+1}번 칸 범위를 지웠습니다 — 창 전체에서 찾습니다 "
                       f"(글자가 작으면 헛걸림이 늘 수 있습니다)")
        else:
            self._pmsg(f"📐 {jx+1}번 칸에는 정해둔 범위가 없습니다")

    def _preset_grab_img(self, jx):
        """🖼 그 칸의 그림을 드래그해 등록한다 (프리셋 편집창에서)."""
        it = self._pw["items"].get(str(jx)) or {}
        if it.get("act") not in RASTA_MODES:
            # 🖼 를 눌렀다 = '여기에 그림을 쓰겠다' → **알아서 그림클릭으로 바꾼다.**
            #   예전엔 여기서 그냥 돌아가서 "눌러도 아무것도 안 된다" 였다 (2026-10-03).
            it = {"act": RASTA_CLICK, "pick": it.get("pick") or "top"}
            self._pw["items"][str(jx)] = it
            self._preset_refresh_cells()
            self._pmsg(f"클릭 {jx+1} 번을 🖼 그림클릭 으로 바꿨습니다 — "
                       f"이제 그 화면에서 잘라주세요")
        self._rasta_target = (self._pw["key"], jx)
        try:
            self._preset_win.withdraw()
        except Exception:
            pass
        self.withdraw()
        self._pmsg(f"🖼 {jx+1}번 칸 — 그 화면에만 있는 것을 작게 드래그하세요")
        self._rlog(f"[라스타] 🖼 {jx+1}번 드래그 시작 — 창 숨김, 오버레이 띄우는 중")

        def _mk():
            try:
                RastaGrabOverlay(self, self._on_rasta_img, f"{jx+1}번 칸 그림")
                self._rlog(f"[라스타] 🖼 {jx+1}번 오버레이 떴다")
            except Exception as e:
                import traceback
                self._rlog("[라스타] 🖼 오버레이 실패 "
                           + traceback.format_exc().replace(chr(10), " | ")[:600])
                self.deiconify()
                self._reopen_preset_win(self._pw["key"])
                self._pmsg(f"🚨 드래그 화면을 못 띄웠습니다: {e}")
        self.after(250, _mk)

    def _preset_pick_one(self, jx):
        """이 번호를 바꿀 위치를 화면에서 직접 찍는다 (기준 슬롯 클라 기준으로 저장)."""
        pw = self._pw
        try:
            base = int(pw["src"].get()) - 1
        except Exception:
            base = 0
        self._preset_pick = {"jx": jx, "base": base}
        self._status.set("클릭 " + str(jx + 1) + " 번을 바꿀 위치를 3초 후 화면에서 클릭하세요"
                         + " (기준 슬롯 #" + str(base + 1) + ")")
        self.after(1200, self._open_overlay)   # 창은 그대로 두고 바로 찍기

    def _preset_pick_done(self, x, y):
        pm = self._preset_pick or {}
        self._preset_pick = None
        jx, base = pm.get("jx", 0), pm.get("base", 0)
        rects = self._client_rects_by_slot()
        hit = None
        if rects:
            # 찍은 지점이 실제로 어느 클라이언트 안인지 자동 인식 —
            # '기준슬롯' 번호와 다른 창을 찍어도 좌표가 밀리지 않게
            for si, (l, t, r, b_) in enumerate(rects):
                if l <= x <= r and t <= y <= b_:
                    hit = si
                    break
            if hit is not None:
                base = hit
            rel = [x - rects[base][0], y - rects[base][1]]
            self._pw["abs"] = False
            try:
                self._pw["src"].set(str(base + 1))       # 인식된 슬롯을 기준으로 표시
            except Exception:
                pass
        else:
            rel = [x, y]
            self._pw["abs"] = True
        self._pw["items"][str(jx)] = {"act": "mov", "rel": rel}
        self._preset_refresh_cells()
        try:
            w = getattr(self, "_preset_win", None)
            if w and w.winfo_exists():
                w.deiconify(); w.lift(); w.attributes("-topmost", True)
        except Exception:
            pass
        self._status.set("클릭 " + str(jx + 1) + " 번 위치 지정: (" + str(x) + "," + str(y) + ")"
                         + ("  [클라 #" + str(base + 1) + " 자동 인식]" if hit is not None else "")
                         + "  — 이어서 다른 번호도 지정하세요")

    def _match_now(self):
        """지금 바로 다시 맞춰보기 (프리셋 적용·이름 변경 직후)."""
        for f in (self._potion_apply, self._scroll_apply):
            try: f()
            except Exception: pass

    def _preset_reapply(self):
        """프리셋을 고쳐도 '이미 그 프리셋을 쓰던 슬롯'은 자동으로 안 바뀐다.
        이 버튼을 누르면 이름에 그 프리셋이 들어간 슬롯을 찾아 전부 다시 적용한다."""
        pw = self._pw
        key, pi = pw["key"], pw["pi"]
        self._preset_store()                       # 지금 편집 내용을 먼저 저장
        nm = (self._presets(key)[pi].get("name") or "").strip()
        if not nm:
            self._status.set("프리셋 이름이 없어 어느 슬롯에 쓰였는지 찾을 수 없습니다"); return
        hit = [i for i, sl in enumerate(self.cfg.get(key, []))
               if nm and nm in (sl.get("name") or "")]
        if not hit:
            self._status.set("'" + nm + "' 를 쓰는 슬롯이 없습니다"); return
        for i in hit:
            keep = self.cfg[key][i].get("name")    # 이름(방향 표시 등)은 그대로 두고
            self._apply_preset(key, i, pi)
            self.cfg[key][i]["name"] = keep
        save_cfg(self.cfg)
        self._refresh(key)
        self._status.set("↻ '" + nm + "' 다시 적용 — 슬롯 " +
                         ", ".join(str(i + 1) for i in hit))

    def _pmsg(self, text):
        """안내를 **섬 실행기 상태줄과 프리셋 편집창 양쪽**에 띄운다.
        편집창이 앞에 떠 있어 상태줄이 안 보이기 때문 (2026-10-03)."""
        try:
            self._status.set(text)
        except Exception:
            pass
        try:
            lb = (getattr(self, "_pw", {}) or {}).get("msg")
            if lb is not None and lb.winfo_exists():
                lb.config(text=text)
        except Exception:
            pass

    def _preset_copy_cell(self):
        """🗡 한 칸의 **그림·떨어짐·설정**을 다른 칸으로 그대로 복사한다.

        확인창(`이동하시겠습니까?`)처럼 **같은 화면이 여러 번** 나올 때 쓴다.
        가져오는 것: 그림 파일(`rasta_NN.png`) · 기준(`_thr.json`) ·
                     무엇을 할지(그림클릭/확인만) · 🎯 고르기 · 📍 떨어짐
        **덮어쓴다** — 받는 칸에 있던 그림은 사라진다."""
        import shutil
        try:
            a = int(self._pw["cp_from"].get())
            b = int(self._pw["cp_to"].get())
        except Exception:
            self._pmsg("🗡 복사 — 번호를 숫자로 넣어주세요")
            return
        n = clicks_for(self._pw["key"])
        if not (1 <= a <= n and 1 <= b <= n):
            self._pmsg(f"🗡 복사 — 번호는 1~{n} 사이여야 합니다")
            return
        if a == b:
            self._pmsg("🗡 복사 — 보내는 칸과 받는 칸이 같습니다")
            return
        src = rasta_img_path(a - 1)
        if not os.path.exists(src):
            self._pmsg(f"🗡 {a}번 칸에 그림이 없습니다")
            return
        try:
            shutil.copy2(src, rasta_img_path(b - 1))
            # 기준(🔍 임계값)도 같이
            _ts = os.path.join(IMG_DIR, f"rasta_{a:02d}_thr.json")
            if os.path.exists(_ts):
                shutil.copy2(_ts, os.path.join(IMG_DIR, f"rasta_{b:02d}_thr.json"))
            # 설정(무엇을 할지·🎯·📍)도 같이
            it = dict(self._pw["items"].get(str(a - 1)) or {})
            if it.get("act") in RASTA_MODES:
                self._pw["items"][str(b - 1)] = dict(it)
            self._preset_refresh_cells()
            _off = it.get("off")
            self._pmsg(f"🗡 {a}번 → {b}번 복사했습니다 "
                       f"(그림" + (" · 떨어짐 "
                                   f"{_off[0]:+d},{_off[1]:+d}" if _off else "")
                       + f" · {self.TOGGLE_NAME.get(it.get('act'), '')})"
                       + "  — [저장] 을 눌러주세요")
            self._rlog(f"[라스타] 칸 복사 {a} → {b} ({it})")
        except Exception as e:
            self._pmsg(f"🗡 복사 실패: {e}")

    def _preset_fill_range(self, act):
        """🗡 라스타바드 구간(26~35)을 한 번에 채운다.

        · `act="del"` → **✖삭제** : 악몽의섬 프리셋에 쓴다. 그 칸을 비워서
          악몽의섬이 라스타바드 칸까지 누르지 않게 한다. **이게 꼭 필요하다.**
        · `act=None`  → **그대로** : 그 구간 설정을 지운다 (되돌리기).
        앞 1~25 는 건드리지 않는다 — **공용**이다."""
        a, b = RASTA_RANGE
        n = min(b, clicks_for(self._pw["key"]))
        cnt = 0
        for j in range(a - 1, n):
            if act is None:
                if self._pw["items"].pop(str(j), None) is not None:
                    cnt += 1
            else:
                self._pw["items"][str(j)] = {"act": act}
                cnt += 1
        self._preset_refresh_cells()
        self._status.set(
            f"🗡 {a}~{n}번 {cnt}칸을 "
            + ("✖삭제 로 채웠습니다 — [저장] 을 눌러주세요 "
               "(악몽의섬이 라스타바드 칸을 누르지 않게 됩니다)"
               if act == "del" else "그대로 로 되돌렸습니다 — [저장] 을 눌러주세요"))

    def _preset_clear(self):
        self._pw["items"] = {}
        self._preset_refresh_cells()
        self._status.set("전부 그대로로 되돌림 — [저장]을 눌러야 반영됩니다")

    def _preset_base_spread(self, key, pres, pi):
        """🧭 '기본' 프리셋을 저장하면 **같은 층의 나머지 프리셋도 똑같이** 맞춘다.

        사용자: "내가 기본에서 수정하면 48/82%에 같이 수정이 되어야 한다.
        기본이 기본이 되는 거야" — 단 **좌표(물약 칸)는 각자 것을 지킨다.**

        · **한 방향이다** — 기본 → 나머지. 48%/82% 를 고쳐도 기본은 안 바뀐다
          (스케줄 클릭1 거울과 같은 원칙). 그래서 나머지를 저장하면 **알려만 준다**:
          다음에 기본을 저장하면 지킬칸 빼고 덮어쓰인다.
        · `지킬칸` 에 없는 칸은 **기본 것으로 통째 교체**한다 (덧붙이는 게 아니다) —
          기본에서 칸을 '그대로' 로 되돌리면 나머지에서도 사라져야 한다.
        · `src`(기준슬롯)는 **건드리지 않는다** — 좌표를 어느 클라 기준으로 잡았는지는
          프리셋마다 다르다 (기본 1, 48/82% 2).

        돌려주는 값: (맞춘 프리셋 이름들, 알림글 또는 "")"""
        _bs = (self.PRESET_BASE_SYNC.get(key) or {})
        me = pres[pi]
        _floor = me.get("floor") or ""
        pair = _bs.get(_floor)
        if not pair:
            return [], ""
        base_name, keep = pair
        keep_s = {str(c) for c in keep}
        _nm = (me.get("name") or "").strip()
        if _nm != base_name:
            # 기본이 아니다 — 퍼뜨리지 않고, 덮어쓰일 수 있다고 알려준다
            return [], (f"ℹ '{base_name}' 이 이 묶음의 기본입니다 — 다음에 그걸 "
                        f"저장하면 칸 "
                        + ",".join(str(c + 1) for c in sorted(keep))
                        + " (좌표) 빼고 여기도 같이 바뀝니다")
        out = []
        for oi, other in enumerate(pres):
            if oi == pi or (other.get("floor") or "") != _floor:
                continue
            oit = other.get("items") or {}
            # 그 프리셋의 **좌표(물약) 칸은 그대로 지킨다**
            mine = {k: dict(v) for k, v in oit.items() if k in keep_s}
            other["items"] = {k: dict(v) for k, v in (me.get("items") or {}).items()
                              if k not in keep_s}
            other["items"].update(mine)
            other["abs"] = me.get("abs", False)
            out.append(other.get("name") or ("P" + str(oi + 1)))
        if out:
            self._rlog(f"[프리셋] 🧭 기본 '{base_name}' → {out} 에 함께 저장 "
                       f"(칸 " + ",".join(str(c + 1) for c in sorted(keep))
                       + " 좌표는 각자 것 유지)")
        return out, ""

    def _preset_store(self):
        pw = self._pw; key = pw["key"]; pi = pw["pi"]
        try:
            src = int(pw["src"].get())
        except Exception:
            src = 1
        pres = self._presets(key)
        # 📐 **찍을 때의 창 크기를 함께 남긴다** (2026-11-09) — 창 크기가 다른
        #    컴퓨터에서 이 프리셋을 눌러도 `_apply_preset` 이 비율로 맞춘다.
        #    못 재면 넣지 않는다 (그러면 예전처럼 보정 없이 동작한다).
        _bw = _bh = None
        try:
            _rc = self._client_rects_by_slot()
            _si = max(0, src - 1)
            if _rc and _si < len(_rc):
                _bw = int(_rc[_si][2] - _rc[_si][0])
                _bh = int(_rc[_si][3] - _rc[_si][1])
        except Exception:
            pass
        pres[pi] = {"floor": pres[pi].get("floor", ""),
                    "name": pw["name"].get().strip(), "src": src,
                    "abs": bool(pw.get("abs")),
                    "bw": _bw, "bh": _bh,
                    "items": {k2: dict(v) for k2, v in pw["items"].items()}}
        # 같은 이름의 다른 층 프리셋에도 공유 클릭(12·13번)을 함께 저장
        sync = self.PRESET_SYNC_CLICKS.get(key, ())
        sync_all = key in self.PRESET_SYNC_ALL
        synced = []
        me = pres[pi]
        based, base_warn = self._preset_base_spread(key, pres, pi)
        if sync or sync_all:
            for oi, other in enumerate(pres):
                if oi == pi or (other.get("name") or "") != (me.get("name") or ""):
                    continue
                if sync_all:                    # 전체 설정을 그대로 복사
                    other["items"] = {k3: dict(v3) for k3, v3 in me["items"].items()}
                    other["abs"] = me.get("abs", False)
                    other["src"] = me.get("src", 1)
                else:
                    oit = other.setdefault("items", {})
                    for j in sync:
                        if str(j) in me["items"]:
                            oit[str(j)] = dict(me["items"][str(j)])
                        else:
                            oit.pop(str(j), None)
                synced.append(other.get("floor") or ("P" + str(oi + 1)))
        self.cfg["_presets"][key] = pres
        save_cfg(self.cfg)
        self._refresh_preset_btns(key)
        dels = sorted(int(k2) + 1 for k2, v in pw["items"].items() if v.get("act") == "del")
        movs = sorted(int(k2) + 1 for k2, v in pw["items"].items() if v.get("act") == "mov")
        # 🗡 라스타바드 — 그림 자리도 세서 보여준다 (2026-10-03 사용자 신고:
        #    "라스타바드 프리셋이 저장이 안 되는데"). 실제로는 저장되고 있었는데
        #    메시지가 삭제/이동만 세서 **"삭제 없음 / 이동 없음"** 으로 나와
        #    아무것도 저장 안 된 것처럼 보였다. 지우지 말 것.
        imgs = sorted(int(k2) + 1 for k2, v in pw["items"].items()
                      if v.get("act") in RASTA_MODES)
        _nm0 = (pres[pi].get("name") or "") + " "
        msg = ("저장 " + _nm0 + "— 삭제 " + str(dels or "없음")
               + " / 이동 " + str(movs or "없음"))
        if imgs:
            _no = [n for n in imgs if not os.path.exists(rasta_img_path(n - 1))]
            msg += " / 🗡 그림 " + str(imgs)
            if _no:
                msg += "  ⚠ " + str(_no) + "번은 그림이 없습니다 — 🖼 로 잘라주세요"
        if not (dels or movs or imgs):
            msg += "   ⚠ 고른 칸이 없습니다 (번호칸을 눌러 바꾼 뒤 저장하세요)"
        if synced:
            what = "전체 설정" if sync_all else ("클릭 " + ",".join(str(j + 1) for j in sync) + "번")
            msg += ("   [" + what + "을 " + " ".join(synced) + " '" +
                    (pres[pi].get("name") or "") + "'에도 같이 저장]")
        if based:
            # 🧭 기본 → 묶음 전체. 무엇이 같이 바뀌었는지 반드시 보여준다
            _kp = (self.PRESET_BASE_SYNC.get(key) or {}).get(
                pres[pi].get("floor") or "", ("", ()))[1]
            msg += ("   🧭 기본이라 " + ", ".join(based) + " 에도 같이 저장"
                    + ("  (칸 " + ",".join(str(c + 1) for c in sorted(_kp))
                       + " 좌표는 각자 것 그대로)" if _kp else ""))
        elif base_warn:
            msg += "   " + base_warn
        # 🚢 던전을 가르는 칸(칸6·27~34)은 배포판을 따른다 (2026-11-14)
        try:
            if key == RASTA_KEY and PRESET_SHIP_ON:
                if is_main_pc():
                    msg += self._preset_ship_export(key)
                elif preset_ship_load():
                    msg += "   🚢 칸6·27~34 는 **메인 배포판**을 따릅니다 (여기서 고쳐도 되돌아갑니다)"
        except Exception:
            pass
        self._status.set(msg)

    def _refresh_preset_btns(self, key):
        for pi, b in enumerate(getattr(self, "_preset_btns", {}).get(key, [])):
            try:
                if b.winfo_exists():
                    b.config(text=self._preset_label(key, pi))
            except Exception:
                pass
        for row in getattr(self, "_cell_preset_btns", {}).get(key, []):
            for pi, b in enumerate(row):
                try:
                    if b.winfo_exists():
                        b.config(text=self._preset_short(key, pi))
                except Exception:
                    pass

    @staticmethod
    def _rec_to_slot(ev, rects, src, idx):
        """⏺ 녹화의 **마우스 좌표를 그 슬롯 클라로 옮긴다** (2026-11-07).

        🚨 프리셋 녹화는 **기준슬롯(`src`)에서 찍은 절대좌표**다. 보정하지 않으면
           어느 슬롯에 적용해도 **늘 그 기준 클라를 누른다** —
           실측: `src=5` 프리셋을 #04·#12 에 적용했는데 둘 다 `(991,117)` =
           **5번 클라(스크롤)** 를 눌렀다.
        🧭 `mov` 는 `rel + rects[idx]` 로 이미 이렇게 하고 있었다. `rec` 만 빠져 있었다.
        ⚠ 키 입력(`kd`/`ku`)은 좌표가 없으므로 그대로 둔다.
        ⚠ 클라를 못 찾으면(`rects` 없음) **건드리지 않는다** — 모를 때는 그대로.
        """
        out = []
        dx = dy = 0
        try:
            # 🔎 **녹화가 실제로 찍힌 클라를 좌표로 알아낸다** (2026-11-14).
            #    '기본!!' 프리셋은 `src=1` 인데 칸30 녹화는 **5번 클라 좌표**(991,117)다
            #    (기본 → 48%/82% 로 맞추는 동기화가 녹화만 옮기고 src 는 안 옮긴다).
            #    적힌 src 를 믿으면 **옆 클라를 누른다.** 첫 마우스 좌표가 들어 있는
            #    클라가 진짜 기준이다. 못 찾으면 적힌 src 그대로.
            _m0 = next((e for e in (ev or [])
                        if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm")), None)
            if rects and _m0 is not None:
                _mx, _my = int(_m0[2]), int(_m0[3])
                if not (0 <= src < len(rects)
                        and rects[src][0] <= _mx < rects[src][2]
                        and rects[src][1] <= _my < rects[src][3]):
                    for _k, _r in enumerate(rects):
                        if _r[0] <= _mx < _r[2] and _r[1] <= _my < _r[3]:
                            src = _k
                            break
            if rects and 0 <= src < len(rects) and 0 <= idx < len(rects):
                dx = rects[idx][0] - rects[src][0]
                dy = rects[idx][1] - rects[src][1]
        except Exception:
            dx = dy = 0
        for e in (ev or []):
            e = list(e)
            if (dx or dy) and len(e) >= 4:
                try:
                    e[2] = int(e[2]) + dx
                    e[3] = int(e[3]) + dy
                except Exception:
                    pass
            out.append(e)
        return out

    def _apply_preset(self, key, idx, pi):
        """슬롯 팝업의 프리셋 버튼 — 이 슬롯의 해당 번호만 삭제/이동 (나머지는 그대로)."""
        pr = self._presets(key)[pi]
        items = pr.get("items") or {}
        # 🗡 **내용이 비어 있어도 '선택'은 된다** (2026-10-03 사용자 지시:
        #    "프리셋에서 라바를 누르면 선택이 되고 프리셋창은 닫혀야 하잖아").
        #    예전엔 여기서 `return` 해버려 **이름도 안 바뀌고 팝업도 안 닫혀**
        #    눌러도 아무 일도 안 나는 것처럼 보였다.
        #    아래 흐름을 그대로 타면: 좌표는 건드리지 않고(바꿀 것이 없다),
        #    슬롯 이름이 그 프리셋으로 바뀌고, 좌표 팝업이 닫힌다.
        #    **이 early return 을 다시 넣지 말 것.**
        _empty = not items
        nclk = clicks_for(key)
        slot = self.cfg[key][idx]
        _ver0 = self._slot_ver(key, slot)      # 바꾸기 전 버전 (⏰ 간격 맞추기용)
        # 🗡 이 프리셋에서 '그림 자리' 가 아닌 번호는 **묵은 그림 설정을 지운다** —
        #    악몽의섬 프리셋으로 바꿔 끼웠을 때 라스타바드 설정이 남아 있으면
        #    좌표만 바뀌고 그림을 계속 찾아 슬롯이 멈춘다.
        _keep_r = {k3 for k3, v3 in (items or {}).items()
                   if (v3 or {}).get("act") in RASTA_MODES}
        _r_old = dict(slot.get("rasta") or {})
        if _r_old:
            slot["rasta"] = {k3: v3 for k3, v3 in _r_old.items() if k3 in _keep_r}
            if not slot["rasta"]:
                slot.pop("rasta", None)
        cs = slot.setdefault("coords", [])
        while len(cs) < nclk: cs.append(None)
        ds = slot.setdefault("dirs", [])
        rc = slot.setdefault("recs", {})
        rects = self._client_rects_by_slot()
        dels, movs = [], []
        _norect = False
        for k2, it in items.items():
            j = int(k2)
            if j >= nclk: continue
            if it.get("act") == "del":
                cs[j] = None
                if j < len(ds): ds[j] = None
                # (2026-08-10) 녹화는 지우지 않고 '숨김 보관' 한다 —
                # 프리셋 한 번에 녹화가 통째로 날아가던 사고 방지.
                # 그 자리를 다시 쓰게 되면 아래에서 그대로 되살린다.
                _r = rc.pop(str(j), None)
                if _r:
                    slot.setdefault("recs_off", {})[str(j)] = _r
                dels.append(j + 1)
            elif it.get("act") in RASTA_MODES:
                # 🗡 라스타바드 — 이 번호는 **그림으로** 처리한다.
                #   좌표는 **건드리지 않는다** (어느 클라인지 알아야 하므로 그대로 둔다).
                #   실행할 때 읽도록 그 슬롯에 적어둔다.
                _r1 = {"mode": it.get("act"), "pick": it.get("pick") or "top"}
                if it.get("off"):
                    _r1["off"] = list(it["off"])
                slot.setdefault("rasta", {})[str(j)] = _r1
                # ⏺ **그림 칸에 남아 있는 녹화는 숨긴다** (2026-11-14).
                #    옛 라스타바드 프리셋은 칸33 이 ⏺ 녹화(지도를 여는 것)였다. 지금은 🖼 그림이다.
                #    그 슬롯에 새 프리셋을 눌러도 옛 녹화가 **켜진 채** 남아, 입구를 누른 뒤
                #    그 녹화가 재생됐다 (그림 칸은 '누른 뒤 녹화 재생' 을 한다).
                #    🚫 지우지 않는다 — `recs_off` 로 숨긴다 (2026-08-10 규칙).
                if it.get("act") in ("img", "see") and rc.get(str(j)):
                    slot.setdefault("recs_off", {})[str(j)] = rc.pop(str(j))
                # 🃏 프리셋이 **갈 카드**를 적어두면 슬롯에 옮긴다 (2026-11-07).
                #    해적섬 프리셋이 이것으로 '해적섬' 을 적는다.
                #    카드가 안 적힌 프리셋이면 **그 슬롯의 카드를 지운다** —
                #    안 지우면 악몽의섬으로 바꿔도 해적섬 카드로 계속 들어간다.
                if it.get("act") == CARD_MODE:
                    _cn = (it.get("card") or "").strip()
                    if _cn:
                        slot["card"] = _cn
                    elif (slot.get("card") or "").strip() in PIRATE_VERS:
                        slot.pop("card", None)
                movs.append(j + 1)
                continue
            elif it.get("act") == "rec":
                # 이 번호는 좌표 대신 '동영상(녹화)'을 쓴다
                #   🚨 **그 슬롯 클라로 옮긴다** (2026-11-07) — 안 하면 늘
                #      기준슬롯(src) 클라를 누른다. `mov` 와 같은 규칙.
                #   🚢 배포판 녹화(`evrel`)는 창 안 상대좌표라 **클라 창을 알아야** 한다.
                #      못 찾으면 그 칸은 **건드리지 않고** 알린다 (엉뚱한 곳을 누르게 두지 않는다).
                _ev1, _ok1 = self._rec_item_ev(it, pr, rects, idx)
                if not _ok1:
                    _norect = True
                    continue
                cs[j] = None
                if j < len(ds): ds[j] = None
                rc[str(j)] = _ev1
                (slot.get("recs_off") or {}).pop(str(j), None)
                movs.append(j + 1)
            else:
                rel = it.get("rel") or [0, 0]
                if rects and not pr.get("abs"):
                    # 📐 **창 크기가 다르면 비율로 맞춘다** (2026-11-09).
                    #    예전엔 창 **왼쪽위만** 더해서, 프리셋을 찍은 컴퓨터와
                    #    창 크기가 다르면 **눌러도 계속 빗나갔다**
                    #    (사용자: "로컬에 물약 사는 좌표가 바보가 된 상황").
                    #    🚫 `bw`/`bh`(찍을 때의 창 크기) 가 **없으면 보정하지 않는다** —
                    #       옛 프리셋이 몇 기준인지 알 수 없으므로 예전 그대로 둔다.
                    _L, _T, _R, _B = rects[idx][0], rects[idx][1],                         rects[idx][2], rects[idx][3]
                    _bw = it.get("bw") or pr.get("bw")     # 🚢 배포판 칸은 칸마다 기준 창이 적혀 있다
                    _bh = it.get("bh") or pr.get("bh")
                    if _bw and _bh:
                        cs[j] = [int(round(rel[0] * (_R - _L) / float(_bw))) + _L,
                                 int(round(rel[1] * (_B - _T) / float(_bh))) + _T]
                    else:
                        cs[j] = [rel[0] + _L, rel[1] + _T]
                else:
                    cs[j] = [rel[0], rel[1]]
                # ⏺ **이 칸을 '좌표 클릭'으로 쓰겠다는 프리셋**이다.
                #    지금 **켜져 있는 녹화**가 있으면 다른 프리셋이 넣어둔 것이므로
                #    `recs_off` 로 **숨겨둔다** (2026-11-05).
                #    🔎 라스타바드는 칸27 이 ⏺녹화, 악몽의섬은 ↗좌표다. 안 숨기면
                #       악몽의섬으로 바꿔도 **좌표를 누른 뒤 라스타바드 녹화가 재생**된다.
                #    🚫 지우지 않는다 — 2026-08-10 '프리셋은 녹화를 지우지 않는다' 그대로.
                #       숨긴 것은 그 칸을 ⏺ 로 쓰는 프리셋이 다시 넣어준다.
                if rc.get(str(j)):
                    slot.setdefault("recs_off", {})[str(j)] = rc.pop(str(j))
                elif not (key == RASTA_KEY
                          and RASTA_RANGE[0] <= j + 1 <= RASTA_RANGE[1]):
                    _b = (slot.get("recs_off") or {}).pop(str(j), None)
                    if _b:
                        rc[str(j)] = _b        # 숨겨둔 녹화 복원 (예전 그대로)
                #   🚫 악몽의섬 칸26~35 에서는 되살리지 않는다 (2026-11-14) — 거기 숨겨진 것은
                #      **라스타바드 녹화**다. 악몽의섬 프리셋을 두 번 누르면 그것이 되살아나
                #      좌표를 누른 뒤 라스타바드 녹화가 재생됐다.
                movs.append(j + 1)
        # 어떤 프리셋을 적용했는지 슬롯 이름에 남긴다 (미등록 → 프리셋 이름)
        nm = self._preset_full(key, pi)
        # '이동'(방향) 프리셋은 이름을 덮어쓰지 않고 뒤에 방향만 붙인다 —
        # 주홍이 82% 를 고른 뒤 서쪽 ▶▶ 를 골라도 무엇을 쓰는 슬롯인지 남게.
        if (pr.get("floor") or "").strip() == "이동":
            base = (slot.get("name") or "").strip()
            for _tag in ("이동 ▶▶", "이동 ◀◀", "북 ◀◀", "북 ▶▶", "서 ▶▶",
                         "서쪽 ▶▶", "북쪽 ◀◀", "▶▶", "◀◀"):
                base = base.replace(_tag, "")
            base = base.strip()
            if base in ("", "미등록"):
                base = ""
            nm = (base + " " + (pr.get("name") or "").strip()).strip()
        # 🏢 **오만의탑 — 프리셋의 '층' 라벨이 진짜다** (2026-11-05 사용자 신고:
        #    "로컬에서 7층을 골라도 5층을 눌러버린다").
        #    `_presets()` 는 저장된 프리셋을 **번호로만** 라벨에 맞추기 때문에,
        #    개수가 달라진 적이 있으면 `7층` 라벨에 **5·6층 좌표**가 붙어 있다.
        #    라벨은 코드(`PRESET_LAYOUT`)에서 오므로 **어느 컴퓨터든 같다** →
        #    층 번호를 슬롯에 적어두고 실행할 때 그 줄을 누른다 (좌표가 밀려도 안전).
        #    🚫 이 기록을 빼지 말 것 — 빼면 밀린 좌표를 그대로 누른다.
        if key == OMANST_KEY:
            try:
                import re as _re2
                _m2 = _re2.match(r"\s*(\d+)\s*층", str(pr.get("floor") or ""))
                _fl2 = int(_m2.group(1)) if _m2 else 0
                if _fl2 in OMANST_FLOOR_LIST and _fl2:
                    slot["omanst_floor"] = _fl2
                    try:
                        self._omanst_fvars[key][idx].set(omanst_floor_name(_fl2))
                    except Exception:
                        pass
                    _rel2 = ((items.get(str(OMANST_FLOOR_IDX)) or {}).get("rel"))
                    _calc2 = (OMANST_FLOOR_Y3
                              - (_fl2 - 3) * OMANST_FLOOR_DY)
                    if (_rel2 and len(_rel2) >= 2
                            and abs(float(_rel2[1]) - _calc2) > OMANST_FLOOR_TOL):
                        self._rlog(u"[오만의탑] 🚨 #%02d 프리셋 '%s' 의 칸23 이 "
                                   u"라벨과 어긋난다 (저장 y%.0f · %d층 자리는 y%.0f) "
                                   u"— **프리셋 번호가 밀린 것**이다. "
                                   u"라벨(%d층)대로 누른다."
                                   % (idx + 1, nm, float(_rel2[1]), _fl2, _calc2, _fl2))
                    else:
                        self._rlog(u"[오만의탑] 🏢 #%02d 프리셋 '%s' → 갈 층 %d층"
                                   % (idx + 1, nm, _fl2))
            except Exception:
                pass
        if _norect:
            self._rlog(u"[프리셋] ⚠ %s #%02d '%s' — 리니지M 창 16개를 못 찾아 **녹화 칸을 못 넣었다**. "
                       u"클라를 띄운 뒤 프리셋을 다시 눌러주세요" % (key, idx + 1, nm))
        self._paste_ts = time.time()      # 늦게 오는 이름칸 저장이 덮어쓰지 않게
        slot["name"] = nm
        try:
            self._cell_name_vars[key][idx].set(nm)
        except Exception:
            pass
        # ⏰ **버전이 바뀌면 간격도 그 버전 것으로** (2026-11-14).
        #    라바(4시간)로 돌던 슬롯을 악몽의섬 프리셋으로 바꿔도 `repeat_h` 는 4 로
        #    남아, 악몽의섬을 **4시간마다** 돌았다 (던전은 2시간짜리다 — 2시간을 버린다).
        #    반대로 악몽의섬(2시간)에서 라바로 바꾸면 다음 [실행] 전까지 2시간으로 돌았다.
        #    🚫 ⏰ 가 꺼진 슬롯(repeat_h 0)은 건드리지 않는다 — 여기서 켜지 않는다.
        try:
            _ver1 = self._slot_ver(key, slot)
            _fx = self.REPEAT_FIXED.get(key)
            if _ver0 != _ver1 and int(slot.get("repeat_h") or 0):
                _h1 = 0
                if _ver1 == "라스타바드":
                    _h1 = self._rasta_h(slot)
                elif _ver0 == "라스타바드" and _fx:
                    _h1 = int(_fx[0])
                if _h1 and _h1 != int(slot.get("repeat_h") or 0):
                    self._rlog(f"[반복] {key} #{idx+1:02d} 프리셋이 {_ver0} → {_ver1} 로 "
                               f"바뀌어 ⏰ 간격을 {slot.get('repeat_h')}시간 → {_h1}시간 "
                               f"으로 맞췄다 (걸려 있는 예약의 시각·횟수는 그대로)")
                    slot["repeat_h"] = _h1
                    try:
                        self._rep_vars[key][idx].set(f"⏰{_h1}h")
                    except Exception:
                        pass
        except Exception:
            pass
        save_cfg(self.cfg)
        self._refresh(key)
        # (2026-08-10) 적용 후 좌표등록 팝업을 닫는다.
        # 단 '이동'(방향) 그룹이 있는 던전은 기본 + 이동 두 개를 골라야 하므로,
        # '이동'을 골랐을 때만 닫는다 (기본만 고르면 창을 열어둔다).
        _floors = [fl for fl, _n in self._preset_layout(key)]
        _close = ("이동" not in _floors) or (pr.get("floor") or "").strip() == "이동"
        if _close and self._pop.get("win") and self._pop["win"].winfo_exists()            and self._pop.get("slot") == idx and self._pop.get("key") == key:
            try:
                self._pop["win"].destroy()
            except Exception:
                pass
            self._pop = {}
        if _empty:
            self._status.set(
                "#" + str(idx + 1) + " '" + nm + "' 선택 — 아직 내용이 비어 있습니다 "
                "([⚙ 프리셋 설정] 에서 번호칸을 눌러 ✖삭제/📍위치변경/🖼그림클릭 을 "
                "고르고 [저장])")
        else:
            _imgs = sorted(int(k3) + 1 for k3, v3 in items.items()
                           if (v3 or {}).get("act") in RASTA_MODES)
            self._status.set("#" + str(idx + 1) + " " + nm + " 적용 — 삭제 " +
                             str(sorted(dels) or "없음") + " / 이동 " +
                             str(sorted(movs) or "없음")
                             + (" / 🗡 그림 " + str(_imgs) if _imgs else ""))

    def _commit_pending_edits(self, key=None, idx=None):
        """열려 있는 좌표 팝업의 미저장 편집(간격·이름표)을 즉시 반영.
        Entry는 FocusOut 때만 저장돼서, 고치자마자 [복사]를 누르면 옛 값이 복사된다."""
        p = getattr(self, "_pop", {}) or {}
        w = p.get("win")
        if not (w and w.winfo_exists()):
            return
        if key is not None and (p.get("key") != key or p.get("slot") != idx):
            return
        for fn_key in ("save_gaps", "save_names"):
            fn = p.get(fn_key)
            if callable(fn):
                try: fn()
                except Exception: pass

    def _client_rects_by_slot(self):
        """리니지M 클라이언트 창 16개를 화면 배치(세로 열우선 01~16) 순서로 반환.
        16개가 정확히 안 보이면 None (위치 보정 불가)."""
        try:
            import win32gui
            wins = []
            def cb(h, _):
                if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h):
                    t = win32gui.GetWindowText(h)
                    if t.startswith("리니지M l"):
                        l, tp, r, b = win32gui.GetWindowRect(h)
                        if r - l > 100 and b - tp > 100:
                            wins.append((l, tp, r, b))
                return True
            win32gui.EnumWindows(cb, None)
            # 🪟 16개를 넘어도 **격자 16개만** 좌표로 고른다 (2026-10-13)
            return grid16(wins, 0, 1)
        except Exception:
            return None

    @staticmethod
    def _potion_path():
        return os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                            "potion_result.json")

    @staticmethod
    def _potion_of(name):
        """슬롯 이름에 고른 물약 — '빨갱이' / '주홍이' (없으면 빈 값)."""
        t = str(name or "")
        if "빨갱이" in t or "빨강" in t:
            return "빨갱이"
        if "주홍이" in t or "주황" in t:
            return "주홍이"
        return ""

    def _potion_apply(self):
        """메인런처 [🧪 물약색] 결과를 슬롯 번호 왼쪽에 표시하고,
        슬롯에 고른 물약(빨갱이/주홍이)과 같은지 ✔/✖ 로 알려준다."""
        try:
            with open(self._potion_path(), encoding="utf-8") as f:
                res = (json.load(f) or {}).get("slots") or {}
        except Exception:
            res = {}
        COL = {"빨강": ("빨갱이", "#c0392b"), "주황": ("주홍이", "#e67e22")}
        if not hasattr(self, "_match_pot"):
            self._match_pot = {}
        for key, lbls in (self._potion_lbls or {}).items():
            slots = self.cfg.get(key) or []
            hit, miss = 0, []
            for i, lb in enumerate(lbls):
                try:
                    if not lb.winfo_exists():
                        continue
                    txt, col = COL.get(res.get(str(i + 1), ""), ("", None))
                    if not col:
                        lb.config(text="", bg=lb.master.cget("bg")); continue
                    want = self._potion_of(slots[i].get("name") if i < len(slots) else "")
                    mark = ""
                    if want:
                        if want == txt:
                            mark = " \u2714"; hit += 1
                        else:
                            mark = " \u2716"; miss.append((i + 1, want, txt))
                    lb.config(text=f"{txt}{mark}", bg=col, fg="white")
                except Exception:
                    pass
            self._match_pot[key] = (hit, miss)
            self._match_banner(key)

    @staticmethod
    def _scroll_path():
        return os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                            "scroll_result.json")

    # 층수마다 다른 색 — 한눈에 구분되게
    SCROLL_COLORS = {"3": "#c0392b", "4": "#d35400", "5": "#27ae60",
                     "6": "#2471a3", "7": "#8e44ad", "8": "#b7950b",
                     "9": "#16a085", "10": "#7f2ba8"}

    @staticmethod
    def _floor_of(name):
        """'5층 빨갱이 82%' → '5' (층수가 없으면 빈 값)."""
        import re
        m = re.match(r"\s*(\d+)\s*층", str(name or ""))
        return m.group(1) if m else ""

    def _scroll_apply(self):
        """메인런처 [📜 주문서] 결과를 물약색 왼쪽에 'N층'으로 표시하고,
        슬롯에 고른 층(이름의 'N층')과 같은지 맞춰본다 (오만의탑)."""
        try:
            with open(self._scroll_path(), encoding="utf-8") as f:
                res = (json.load(f) or {}).get("slots") or {}
        except Exception:
            res = {}
        for key, lbls in (self._scroll_lbls or {}).items():
            hit, miss, none = 0, [], 0
            slots = self.cfg.get(key) or []
            for i, lb in enumerate(lbls):
                try:
                    if not lb.winfo_exists():
                        continue
                    n = str(res.get(str(i + 1), "") or "").strip()
                    if not n:
                        lb.config(text="", bg=lb.master.cget("bg")); none += 1; continue
                    want = self._floor_of(slots[i].get("name") if i < len(slots) else "")
                    mark = ""
                    if want:
                        if want == n:
                            mark = " \u2714"; hit += 1
                        else:
                            mark = " \u2716"; miss.append((i + 1, want, n))
                    else:
                        none += 1
                    lb.config(text=f"{n}층{mark}", fg="white",
                              bg=self.SCROLL_COLORS.get(n, "#34495e"))
                except Exception:
                    pass
            if not hasattr(self, "_match_scr"):
                self._match_scr = {}
            self._match_scr[key] = (hit, miss)
            self._match_banner(key)

    def _match_banner(self, key):
        """맨 위에 크게 — 물약(빨갱이/주홍이)과 층수가 고른 것과 맞는지."""
        ml = (getattr(self, "_match_lbls", None) or {}).get(key)
        if not (ml and ml.winfo_exists()):
            return
        ph, pm = (getattr(self, "_match_pot", None) or {}).get(key, (0, []))
        sh, sm = (getattr(self, "_match_scr", None) or {}).get(key, (0, []))
        parts, bad = [], False
        if ph or pm:
            if pm:
                bad = True
                t = ", ".join(f"{n}번(고른것 {w}↔실제 {g})" for n, w, g in pm[:3])
                if len(pm) > 3:
                    t += f" 외 {len(pm)-3}개"
                parts.append(f"\u26a0 물약 {len(pm)}칸 다름 — {t}")
            else:
                parts.append(f"\U0001F9EA 물약 {ph}칸 전부 맞음")
        if sh or sm:
            if sm:
                bad = True
                t = ", ".join(f"{n}번({w}층↔{g}층)" for n, w, g in sm[:3])
                if len(sm) > 3:
                    t += f" 외 {len(sm)-3}개"
                parts.append(f"\u26a0 층수 {len(sm)}칸 다름 — {t}")
            else:
                parts.append(f"\U0001F4DC 층수 {sh}칸 전부 맞음")
        if not parts:
            ml.config(text="\U0001F9EA 물약색 확인 전", bg="#7f8c8d"); return
        head = "\u26a0 안 맞음" if bad else "\U0001F3AF 정답!"
        ml.config(text=f"{head}   " + "   /   ".join(parts),
                  bg=("#c0392b" if bad else "#1e8449"))

    def _potion_tick(self):
        """이름·프리셋을 바꾸면 바로 다시 맞춰보도록 1.2초마다 갱신한다."""
        if getattr(self, "_warm", False):                   # ⚡ 미리 만든 창 — 숨어 있는 동안 쉰다
            self.after(1200, self._potion_tick)
            return
        try:
            self._potion_apply()
        except Exception:
            pass
        try:
            self._scroll_apply()
        except Exception:
            pass
        self.after(1200, self._potion_tick)

    def _move_presets(self, key):
        """'이동' 그룹 프리셋들의 (번호, 이름) 목록."""
        out = []
        for pi, pr in enumerate(self._presets(key)):
            if (pr.get("floor") or "").strip() == "이동":
                out.append((pi, (pr.get("name") or "").strip()))
        return out

    def _cycle_move(self, key, idx):
        """슬롯의 방향을 눌러서 바꾼다 — 이동 프리셋을 순서대로 돌려가며 바로 적용."""
        mv = self._move_presets(key)
        if not mv:
            self._status.set("이 던전에는 '이동' 프리셋이 없습니다"); return
        cur = (self.cfg[key][idx].get("name") or "")
        at = -1
        for k, (pi, nm) in enumerate(mv):
            if nm and nm in cur:
                at = k
        nxt = mv[(at + 1) % len(mv)][0]
        self._apply_preset(key, idx, nxt)
        self._refresh_move_btns(key)

    def _refresh_move_btns(self, key):
        """슬롯 이름에 붙은 방향을 버튼에 표시 (▶▶ 파랑 / ◀◀ 초록)."""
        mv = self._move_presets(key)
        for i, b in enumerate(self._move_btns.get(key, [])):
            try:
                if not b.winfo_exists():
                    continue
                nm = (self.cfg[key][i].get("name") or "") if i < len(self.cfg.get(key, [])) else ""
                found = ""
                for _pi, pn in mv:
                    if pn and pn in nm:
                        found = pn
                if found:
                    col = "#1a5276" if "▶" in found else "#117864"
                    b.config(text=found, bg=col)
                else:
                    b.config(text="이동?", bg="#7f8c8d")
            except Exception:
                pass

    def _toggle_paste_mark(self, key, idx):
        """⭕ 를 눌러 표시를 지우거나 다시 켠다 (내가 어디까지 했는지 체크용)."""
        cur = bool(self.cfg[key][idx].get("pasted"))
        self.cfg[key][idx]["pasted"] = not cur
        save_cfg(self.cfg)
        self._refresh(key)
        self._status.set("#" + str(idx + 1) + " 붙여넣기 표시 " + ("지움" if cur else "켬"))

    def _clear_paste_marks(self, key):
        """이 던전의 ⭕ 표시를 전부 지운다."""
        n = 0
        for s_ in self.cfg.get(key, []):
            if s_.get("pasted"):
                s_["pasted"] = False
                n += 1
        save_cfg(self.cfg)
        self._refresh(key)
        self._status.set("⭕ 붙여넣기 표시 " + str(n) + "개 지움")

    def _pick_card(self, key, idx):
        """🃏 이 슬롯이 **갈 던전 카드**를 고른다.

        월드던전 입장 목록은 **순서도 내용도 통째로 바뀐다** (2026-10-04 실측:
        하루 만에 6장이 전부 다른 던전이 됐다). 좌표로 누르면 엉뚱한 데 들어가므로
        슬롯마다 '내 카드' 를 적어두고 그림으로 찾아 누른다.
        카드 그림은 `click_templates/card_<이름>.png` — 16슬롯이 같이 쓴다."""
        names = card_list()
        if not names:
            self._status.set("🃏 등록된 카드 그림이 없습니다 "
                             "(click_templates/card_*.png)")
            return
        cur = (self.cfg[key][idx].get("card") or "").strip()
        _ban = card_no(self.cfg[key][idx])
        _ord = list(CARD_ORDER.get(key) or [])
        mn = tk.Menu(self, tearoff=0)
        mn.add_command(label=("  (없음 — 열려 있는 첫 던전으로)" if _ord
                              else "  (없음 — 좌표로 누름)"),
                       command=lambda: self._set_card(key, idx, ""))
        mn.add_separator()
        for n in names:
            mn.add_command(label=("● " if n == cur else "   ") + n,
                           command=lambda nn=n: self._set_card(key, idx, nn))
        if _ord:
            # 🚫 이 캐릭이 **안 가는 던전** — 누를 때마다 켜고 끈다 (2026-11-14)
            mn.add_separator()
            mn.add_command(label="🚫 이 캐릭이 안 가는 던전 (누르면 켜짐/꺼짐)",
                           state="disabled")
            for n in _ord:
                mn.add_command(
                    label=("🚫 " + n + "  — 안 감" if n in _ban else "      " + n),
                    command=lambda nn=n: self._toggle_card_no(key, idx, nn))
        # 💊 **던전별 물약** (2026-12-05) — 고른 던전만 바꾼다 · 나머지는 프리셋대로
        if POT_PCT_DESTS.get(key):
            mn.add_separator()
            _pm = self.cfg[key][idx].get("pot_pct") or {}
            mn.add_command(label="💊 던전별 물약 — 안 고르면 프리셋대로", state="disabled")
            _now = pot_now(key, self.cfg[key][idx])
            if _now not in (None, u"빈칸"):
                for _c in POT_COMBOS:
                    mn.add_command(label=("● " if _now == _c else "   ") + u"⚡ 한 번에: " + pot_text(_c),
                                   command=lambda c=_c: self._set_pot_combo(key, idx, c))
            for _d in POT_PCT_DESTS[key]:
                _cur = _pm.get(_d)
                sub = tk.Menu(mn, tearoff=0)
                for _v, _lb in ((0, "프리셋대로"), (48, "48%"), (82, "82%")):
                    sub.add_command(label=("● " if (_cur or 0) == _v else "   ") + _lb,
                                    command=lambda dd=_d, vv=_v: self._set_pot_pct(key, idx, dd, vv))
                mn.add_cascade(label="      %s  —  %s" % (_d, ("%d%%" % _cur) if _cur else "프리셋대로"),
                               menu=sub)
        # 🗡 라스타바드 슬롯 — **어디까지 가서 오토를 누를까** (2026-11-14)
        try:
            if key == RASTA_KEY and self._slot_ver(key, self.cfg[key][idx]) == "라스타바드":
                _to = int(self.cfg[key][idx].get("rasta_to") or 0)
                mn.add_separator()
                mn.add_command(label="🗡 라스타바드 — 어디까지 가서 오토를 누를까",
                               state="disabled")
                mn.add_command(label=("● " if _to != 1 else "   ")
                               + "끝까지 (지하 통제실에서 오토)",
                               command=lambda: self._set_rasta_to(key, idx, 0))
                mn.add_command(label=("● " if _to == 1 else "   ")
                               + "첫 포털만 (지하 결투장에서 오토)",
                               command=lambda: self._set_rasta_to(key, idx, 1))
        except Exception:
            pass
        try:
            b = (self._card_btns.get(key) or [None] * 16)[idx]
            mn.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        except Exception:
            mn.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        finally:
            mn.grab_release()

    def _set_rasta_to(self, key, idx, v):
        """🗡 그 라스타바드 슬롯이 **어디까지 가나** — 0 끝까지(지하 통제실) · 1 첫 포털만(지하 결투장)."""
        slot = self.cfg[key][idx]
        if int(v) == 1:
            slot["rasta_to"] = 1
        else:
            slot.pop("rasta_to", None)
        save_cfg(self.cfg)
        self._refresh_card_btns(key)
        _t = ("첫 포털만 — 지하 결투장에서 오토" if int(v) == 1
              else "끝까지 — 지하 통제실에서 오토")
        self._status.set(f"🗡 #{idx+1:02d} 라스타바드: {_t}")
        self._rlog(f"🗡 {key} #{idx+1:02d} 라스타바드 = {_t} (사용자)")

    def _toggle_card_no(self, key, idx, name):
        """🚫 그 슬롯이 **안 가는 던전**을 켜고 끈다 (`card_no`)."""
        slot = self.cfg[key][idx]
        ban = card_no(slot)
        if name in ban:
            ban.discard(name)
        else:
            ban.add(name)
            if (slot.get("card") or "").strip() == name:
                slot.pop("card", None)        # 가기로 골라둔 던전을 뺐다 → 고른 것도 지운다
        _ord = list(CARD_ORDER.get(key) or [])
        keep = [n for n in _ord if n in ban] + sorted(b for b in ban if b not in _ord)
        if keep:
            slot["card_no"] = keep
        else:
            slot.pop("card_no", None)
        save_cfg(self.cfg)
        self._refresh_card_btns(key)
        _left = [n for n in _ord if n not in ban]
        self._status.set(
            f"🚫 #{idx+1:02d} 안 가는 던전: " + (", ".join(keep) if keep else "없음")
            + (f"  →  갈 수 있는 곳: {', '.join(_left)}" if _left
               else "  ⚠ 전부 뺐습니다 — 이 캐릭은 카드 자리에서 멈춥니다"))
        self._rlog(f"🚫 {key} #{idx+1:02d} 안 가는 던전 = {keep or '없음'} (사용자)")

    def _set_card(self, key, idx, name):
        """🃏 그 슬롯의 '내 카드' 를 정한다 (빈 값이면 좌표로 누른다)."""
        if name:
            self.cfg[key][idx]["card"] = name
            #   🚫 '안 감' 으로 빼둔 던전을 **가기로 골랐다** → 뺀 것을 푼다 (고른 것이 나중이다)
            _b = card_no(self.cfg[key][idx])
            if name in _b:
                _b.discard(name)
                if _b:
                    self.cfg[key][idx]["card_no"] = sorted(_b)
                else:
                    self.cfg[key][idx].pop("card_no", None)
        else:
            self.cfg[key][idx].pop("card", None)
        save_cfg(self.cfg)
        self._refresh_card_btns(key)
        self._status.set(f"🃏 #{idx+1:02d} 갈 카드 = "
                         + (f"'{name}' — 목록 순서가 바뀌어도 이걸 찾아 누릅니다"
                            if name else "없음 (좌표로 누릅니다)"))

    def _refresh_card_btns(self, key):
        """🃏 버튼에 지금 고른 카드를 보여준다."""
        for i, b in enumerate((self._card_btns.get(key) or [])):
            try:
                if not b.winfo_exists():
                    continue
                nm = (self.cfg[key][i].get("card") or "").strip()
                _nb = len(card_no(self.cfg[key][i]))
                #   🗡 라스타바드 슬롯은 버전을 보여준다 — 🗡끝 = 지하 통제실까지 · 🗡1 = 첫 포털만
                _rv = ""
                try:
                    if (key == RASTA_KEY
                            and self._slot_ver(key, self.cfg[key][i]) == "라스타바드"):
                        _rv = ("🗡1" if int(self.cfg[key][i].get("rasta_to") or 0) == 1
                               else "🗡끝")
                except Exception:
                    _rv = ""
                if _rv:
                    b.config(text=_rv, bg=("#6c3483" if _rv == "🗡1" else "#1a5276"),
                             fg="white")
                    continue
                #   🚫n = 이 캐릭이 안 가는 던전이 n개 있다 (주황) — 눌러서 확인한다
                b.config(text=(nm[:4] if nm else (f"🚫{_nb}" if _nb else "🃏")),
                         bg=("#117864" if nm else ("#ca6f1e" if _nb else "#95a5a6")),
                         fg="white")
            except Exception:
                pass

    def _slot_paste_all(self, key):
        """📋 **전체붙임** — 복사한 슬롯을 그 던전의 **나머지 슬롯 전부**에.

        🎯 `_slot_paste` 를 그대로 16번 돌린다 — 붙여넣기 규칙이 한 군데뿐이라
           **한쪽만 고치는 사고가 없다.**
        🚫 원본 슬롯은 건드리지 않는다.
        🚫 ON/OFF(`enabled`)·⏰(`repeat_*`)는 `_slot_paste` 가 애초에 안 옮긴다.
        ⚠ 덮어쓰기라 되돌릴 수 없어 **한 번 물어본다** (dgn2 의 전체붙임과 같다).
        """
        from tkinter import messagebox
        clip = getattr(self, "_slot_clip", None)
        if not clip or clip.get("key") != key:
            self._status.set("📋 먼저 이 던전의 슬롯에서 [복사] 를 누르세요")
            return
        src = int(clip.get("src", 0))
        slots = self.cfg.get(key) or []
        n = len(slots)
        if n < 2:
            self._status.set("📋 붙여넣을 슬롯이 없습니다")
            return
        # 🪟 클라 16개를 못 찾으면 **보정 없이** 붙는다 → 그 사실을 먼저 알린다
        _warn = ""
        try:
            if not self._client_rects_by_slot():
                if not messagebox.askyesno(
                        "📋 전체붙임",
                        "리니지M 창 16개를 못 찾았습니다.\n\n"
                        "**클라 위치 보정 없이** 원본 좌표 그대로 붙습니다 "
                        "(모든 슬롯이 같은 클라를 누르게 됩니다).\n\n"
                        "그래도 계속할까요?"):
                    self._status.set("📋 전체붙임 취소")
                    return
                _warn = " ⚠ 보정 없음"
        except Exception:
            pass
        if not messagebox.askyesno(
                "📋 전체붙임",
                "#%02d 을(를) **나머지 %d개 슬롯 전부**에 붙여넣습니다.\n\n"
                "좌표·간격·방향·이름·이름표·녹화·라바설정·카드가 덮어써집니다.\n"
                "(클라 위치는 자동보정됩니다)\n\n"
                "🚫 ON/OFF 와 ⏰ 반복은 그대로 둡니다.\n"
                "🛡 덮이는 녹화는 숨겨 보관합니다.\n\n"
                "되돌릴 수 없습니다. 계속할까요?" % (src + 1, n - 1)):
            self._status.set("📋 전체붙임 취소")
            return
        done, fail = 0, []
        for i in range(n):
            if i == src:
                continue
            try:
                self._slot_paste(key, i)
                done += 1
            except Exception as e:
                fail.append("#%02d(%s)" % (i + 1, e))
        msg = "✔ 📋 전체붙임 — #%02d → %d개 슬롯%s" % (src + 1, done, _warn)
        if fail:
            msg += " · ⚠ 실패 " + " ".join(fail[:3])
        self._status.set(msg)
        self._rlog("[전체붙임] %s #%02d → %d개 슬롯%s%s"
                   % (key, src + 1, done, _warn,
                      (" · 실패 " + " ".join(fail)) if fail else ""))

    def _slot_copy(self, key, idx):
        """슬롯 좌표 복사 — 원하는 슬롯에서 [붙임]으로 붙여넣기 (인형탐험과 동일)."""
        import copy
        self._commit_pending_edits(key, idx)   # 팝업에서 방금 고친 값까지 반영
        slot = self.cfg[key][idx]
        coords = slot.get("coords", [])
        if not (any(coords) or any(d for d in (slot.get("dirs") or []) if d)):
            self._status.set(f"#{idx+1:02d} 복사할 좌표가 없습니다"); return
        # 📋 **그 슬롯이 어떻게 도는지를 통째로** 담는다 (2026-10-04 사용자 지시:
        #    "프리셋 포함해서 녹화 포함, 좌표 포함 전부 다 포함해서 복사 붙여넣기").
        #      좌표 · 사이 시간 · 방향/⇩ · 이름표 · 녹화 · **라바 프리셋 설정(rasta)**
        #      · **숨은 녹화(recs_off)** · **물약 기준(sw_base)**
        #    ⚠ ON/OFF(`enabled`)와 ⏰ 반복(`repeat_*`)은 **담지 않는다** —
        #      그건 '이 슬롯을 오늘 돌릴 것인가' 라서 슬롯 내용이 아니다.
        #      (붙여넣다가 꺼져 있던 슬롯이 켜지거나 반복이 뒤엉키면 안 된다)
        self._slot_clip = {"key": key, "src": idx,
                           "name": slot.get("name", "미등록"),
                           "coords": copy.deepcopy(coords),
                           "gap_list": copy.deepcopy(slot.get("gap_list") or []),
                           "dirs": copy.deepcopy(slot.get("dirs") or []),
                           "click_names": copy.deepcopy(slot.get("click_names") or []),
                           "recs": copy.deepcopy(slot.get("recs") or {}),
                           "recs_off": copy.deepcopy(slot.get("recs_off") or {}),
                           "rasta": copy.deepcopy(slot.get("rasta") or {}),
                           "sw_base": slot.get("sw_base"),
                           "card": slot.get("card")}
        _n_c = sum(1 for c in coords if c)
        _n_d = sum(1 for d in (slot.get("dirs") or []) if d)
        _n_r = len(slot.get("recs") or {})
        _n_g = sum(1 for g in (slot.get("gap_list") or []) if g not in (None, ""))
        _n_p = len(slot.get("rasta") or {})
        self._status.set(
            f"📋 #{idx+1:02d} 통째로 복사됨 — 좌표 {_n_c} · 간격 {_n_g} · 방향 {_n_d}"
            f" · 녹화 {_n_r} · 라바설정 {_n_p}"
            + (f" · 이름 '{slot.get('name')}'" if slot.get("name") else "")
            + "   → 원하는 슬롯의 [붙임] 을 누르세요")

    def _slot_paste(self, key, idx):
        """복사한 좌표 붙여넣기 — 클라이언트 창 위치 자동보정 (인형탐험과 동일)."""
        import copy
        self._commit_pending_edits()      # 열린 팝업의 미저장 편집 먼저 확정
        clip = getattr(self, "_slot_clip", None)
        if not clip or clip.get("key") != key:
            self._status.set("먼저 이 던전의 슬롯에서 [복사]를 누르세요"); return
        shifted = copy.deepcopy(clip["coords"])
        src = clip["src"]; note = ""
        if src != idx:
            rects = self._client_rects_by_slot()
            if rects:
                dx = rects[idx][0] - rects[src][0]
                dy = rects[idx][1] - rects[src][1]
                for c in shifted:
                    if c:
                        c[0] += dx; c[1] += dy
                note = f" — 클라이언트 위치 자동보정 ({dx:+},{dy:+})"
            else:
                note = " — ⚠ 클라이언트 16개 감지 실패, 원본 위치 그대로"
        self._paste_ts = time.time()   # 늦게 오는 이름칸 FocusOut 저장 차단
        self.cfg[key][idx]["coords"] = shifted
        # 슬롯 이름(위에 적은 글씨)도 함께 붙여넣기
        _nm = clip.get("name")
        if _nm and _nm != "미등록":
            self.cfg[key][idx]["name"] = _nm
            try:                       # 화면의 이름칸도 즉시 갱신
                self._cell_name_vars[key][idx].set(_nm)
            except Exception:
                pass
        # 사이 시간·방향·이름표도 그대로 붙여넣기
        self.cfg[key][idx]["gap_list"]    = copy.deepcopy(clip.get("gap_list") or [])
        self.cfg[key][idx]["dirs"]        = copy.deepcopy(clip.get("dirs") or [])
        self.cfg[key][idx]["click_names"] = copy.deepcopy(clip.get("click_names") or [])
        # 녹화도 붙여넣기 — 마우스 이벤트 좌표는 클라 위치 차이만큼 보정
        recs = copy.deepcopy(clip.get("recs") or {})
        if src != idx:
            try:
                rects = self._client_rects_by_slot()
                if rects:
                    rdx = rects[idx][0] - rects[src][0]
                    rdy = rects[idx][1] - rects[src][1]
                    for ev_list in recs.values():
                        for ev in ev_list:
                            if ev[1] in ("md", "mu", "mm"):
                                ev[2] += rdx; ev[3] += rdy
            except Exception:
                pass
        # 🛡 **지워질 녹화는 숨겨 보관한다** — 붙여넣기로 날아가면 되살릴 길이 없다
        #    (2026-10-04 사고: #05 의 녹화 3개가 흔적도 없이 사라졌다).
        #    프리셋의 ✖삭제가 `recs_off` 에 숨기는 것과 같은 보호다 (2026-08-10).
        #    **클로드는 이 보호를 없애지 말 것.**
        _lost = {k: v for k, v in (self.cfg[key][idx].get("recs") or {}).items()
                 if v and not recs.get(k)}
        if _lost:
            _off = dict(self.cfg[key][idx].get("recs_off") or {})
            _off.update(copy.deepcopy(_lost))
            self.cfg[key][idx]["recs_off"] = _off
            self._rlog(f"[붙임] #{idx+1:02d} 녹화 "
                       f"{sorted(int(k)+1 for k in _lost)} 는 덮이지 않게 숨겨 보관")
        self.cfg[key][idx]["recs"] = recs
        # 🗡 라바 프리셋 설정(그림클릭/확인만·🎯·📍·확인짝)도 그대로 — 이게 없으면
        #    붙여넣어도 그 슬롯은 라스타바드로 돌지 않는다 (2026-10-04).
        #    📍 떨어짐은 '그림에서 몇 픽셀' 이라 창 위치와 무관 → 보정하지 않는다.
        _ra = copy.deepcopy(clip.get("rasta") or {})
        if _ra:
            self.cfg[key][idx]["rasta"] = _ra
        else:
            # 🛡 지워질 라바설정도 숨겨 보관 (2026-10-04 사고 — 되살릴 길이 없었다)
            _lr = self.cfg[key][idx].get("rasta") or {}
            if _lr:
                self.cfg[key][idx]["rasta_off"] = copy.deepcopy(_lr)
                self._rlog(f"[붙임] #{idx+1:02d} 라바설정 "
                           f"{sorted(int(k)+1 for k in _lr)} 는 숨겨 보관")
            self.cfg[key][idx].pop("rasta", None)   # 원본이 악몽의섬이면 라바설정을 지운다
        # 프리셋이 ✖삭제로 숨겨둔 녹화도 함께 (그 자리를 되살릴 때 빈 칸이 되지 않게)
        _ro = copy.deepcopy(clip.get("recs_off") or {})
        if src != idx and _ro:
            try:
                rects = self._client_rects_by_slot()
                if rects:
                    rdx = rects[idx][0] - rects[src][0]
                    rdy = rects[idx][1] - rects[src][1]
                    for ev_list in _ro.values():
                        for ev in ev_list:
                            if ev[1] in ("md", "mu", "mm"):
                                ev[2] += rdx; ev[3] += rdy
            except Exception:
                pass
        # ⚠ **덮지 말고 합친다** — 바로 위에서 '지워질 녹화' 를 여기에 숨겨뒀다.
        #    예전엔 그냥 덮어써서 그 보관이 통째로 날아갔다 (2026-10-04).
        _cur_off = dict(self.cfg[key][idx].get("recs_off") or {})
        _cur_off.update(_ro)
        if _cur_off:
            self.cfg[key][idx]["recs_off"] = _cur_off
        else:
            self.cfg[key][idx].pop("recs_off", None)
        if clip.get("card"):                       # 🃏 갈 카드도 함께
            self.cfg[key][idx]["card"] = clip["card"]
        else:
            self.cfg[key][idx].pop("card", None)
        if clip.get("sw_base") is not None:         # 물약 교체의 기준 프리셋
            self.cfg[key][idx]["sw_base"] = clip["sw_base"]
        else:
            self.cfg[key][idx].pop("sw_base", None)
        self.cfg[key][idx]["pasted"] = True     # 붙여넣기 표시(⭕)
        save_cfg(self.cfg)
        self._refresh(key)
        # 늦게 도착하는 FocusOut이 이름을 되돌렸을 수 있으니 잠시 뒤 한 번 더 확정
        def _fix_name(k=key, x=idx, nm=_nm):
            if not nm or nm == "미등록":
                return
            if self.cfg[k][x].get("name") != nm:
                self.cfg[k][x]["name"] = nm
                save_cfg(self.cfg)
            try:
                self._cell_name_vars[k][x].set(nm)
            except Exception:
                pass
        self.after(300, _fix_name)
        self._status.set(
            f"✔ #{idx+1:02d} 통째로 붙여넣음 — 좌표 "
            f"{sum(1 for c in shifted if c)} · 녹화 {len(recs)}"
            f" · 라바설정 {len(_ra)} (간격·방향·이름 포함){note}")

    def _toggle_enable(self, key, idx):
        """슬롯 ON/OFF — OFF 슬롯은 **어떤 경로로도** 실행되지 않는다
        (전체·선택·개별 ▶·⏰ 반복·물약 재실행 — 2026-08-29 사용자 지시).
        이 컴퓨터에만 저장된다 (배포해도 `enabled` 는 로컬 것을 지킨다)."""
        s = self.cfg[key][idx]
        s["enabled"] = not s.get("enabled", True)
        save_cfg(self.cfg)
        self._refresh(key)
        try:
            _off = [i + 1 for i, x in enumerate(self.cfg.get(key) or [])
                    if isinstance(x, dict) and not x.get("enabled", True)]
            if s["enabled"]:
                _m = f"▶ #{idx+1:02d} ON — 다시 돌립니다"
            else:
                _m = (f"⏸ #{idx+1:02d} OFF — 전체·선택·개별·⏰·물약 재실행 "
                      f"전부 건너뜁니다")
            self._status.set(_m + (f"  (지금 OFF {len(_off)}개: "
                                   + " ".join(f"{n:02d}" for n in _off) + ")"
                                   if _off else "  (OFF 없음)"))
            self._rlog(f"🔘 {key} #{idx+1:02d} {'ON' if s['enabled'] else 'OFF'} (사용자)"
                  + (f" · 지금 OFF {_off}" if _off else ""))
        except Exception:
            pass

    def _refresh(self, key):
        slots = self.cfg.get(key, [])
        try:
            self._refresh_card_btns(key)
        except Exception:
            pass
        self._refresh_pot_btns(key)
        # 그리드 셀 (좌표 개수)
        for i, sv in enumerate(self._cnt_vars.get(key, [])):
            if i >= len(slots): break
            coords = slots[i].get("coords", [])
            sv.set(f"{sum(1 for c in coords if c)}/{clicks_for(key)}")
        # 슬롯 이름 표시 동기화 (팝업에서 바꾼 이름 반영)
        for i, v in enumerate(getattr(self, "_cell_name_vars", {}).get(key, [])):
            if i >= len(slots): break
            try:
                nm = (slots[i].get("name") or "").strip()
                nm = "" if nm == "미등록" else nm
                if v.get() != nm:
                    v.set(nm)
                ents = getattr(self, "_cell_name_ents", {}).get(key, [])
                if i < len(ents) and ents[i].winfo_exists():
                    ents[i].config(fg=self._preset_color(nm))
            except Exception:
                pass
        self._refresh_move_btns(key)
        # 붙여넣기 표시(⭕)
        for i, pm in enumerate(getattr(self, "_paste_marks", {}).get(key, [])):
            if i >= len(slots): break
            try:
                if pm.winfo_exists():
                    pm.config(text="⭕" if slots[i].get("pasted") else "")
            except Exception:
                pass
        # ON/OFF 토글 표시
        for i, eb in enumerate(getattr(self, "_en_btns", {}).get(key, [])):
            if i >= len(slots): break
            try:
                en = slots[i].get("enabled", True)
                eb.config(text="ON" if en else "OFF",
                          bg="#27ae60" if en else "#7f8c8d")
            except Exception:
                pass
        # 열린 등록 팝업 갱신
        pop = getattr(self, "_pop", {})
        win = pop.get("win")
        if win and win.winfo_exists() and pop.get("key") == key:
            i = pop["slot"]
            if i < len(slots):
                d = next(x for x in DUNGEONS if x["key"] == key)
                coords = slots[i].get("coords", [])
                for j, cv in enumerate(pop.get("vars", [])):
                    on = j < len(coords) and coords[j]
                    cv.set("✔" if on else "✗")
                    try:
                        pop["btns"][j].config(bg=d["color"] if on else "#7f8c8d")
                    except Exception:
                        pass

    def _reg_scroll(self, key, slot_idx, sc_var):
        self._status.set(f"3초 후 슬롯#{slot_idx+1} 스크롤 위치에 마우스를 올려두세요!")
        def _capture():
            time.sleep(3)
            x, y = pyautogui.position()
            self.cfg[key][slot_idx]["scroll_coord"] = [x, y]
            save_cfg(self.cfg)
            sc_var.set("✔")
            self._status.set(f"✔ #{slot_idx+1} 스크롤 좌표 등록: ({x},{y})")
        threading.Thread(target=_capture, daemon=True).start()

    def _reg(self, key, slot_idx, click_idx):
        self._reg_key       = key
        self._reg_slot_idx  = slot_idx
        self._reg_click_idx = click_idx
        lbl = labels_for(key)[click_idx]
        self._status.set(f"3초 후 슬롯#{slot_idx+1} [{lbl}] 위치 클릭하세요!")
        self.after(3000, self._open_overlay)

    def _open_overlay(self):
        # 프리셋 좌표 찍기 중에는 창을 숨기지 않는다 (편집을 계속 이어서 하도록)
        if getattr(self, "_preset_pick", None):
            CoordOverlay(self)
            return
        self.withdraw()
        self.after(200, lambda: CoordOverlay(self))

    def on_coord(self, x, y):
        # 프리셋 좌표 찍기 모드 — 슬롯 좌표가 아니라 프리셋에 저장
        pm = getattr(self, "_preset_pick", None)
        if pm:
            self._preset_pick_done(x, y)   # 창을 숨기지 않았으므로 복원도 불필요
            return
        try:
            key = self._reg_key
            si  = self._reg_slot_idx
            ci  = self._reg_click_idx
            coords = list(self.cfg[key][si].get("coords", []))
            while len(coords) <= ci:
                coords.append(None)
            coords[ci] = [x, y]
            self.cfg[key][si]["coords"] = coords
            save_cfg(self.cfg)
            self._refresh(key)
            self._status.set(f"✔ #{si+1} [{labels_for(key)[ci]}] 등록: ({x},{y})")
        except Exception as e:
            self._status.set(f"오류: {e}")
        finally:
            self.deiconify()

    def _copy_from_above(self, key, idx):
        if idx == 0: return
        prev = self.cfg[key][idx - 1]
        src = prev.get("coords", [])
        if not any(src):
            self._status.set(f"#{idx:02d} 위에 복사할 좌표가 없습니다")
            return
        import copy
        self.cfg[key][idx]["coords"]      = copy.deepcopy(src)
        _pn = (prev.get("name") or "").strip()
        if _pn and _pn != "미등록":
            self.cfg[key][idx]["name"]    = _pn      # 위 슬롯 이름도 함께 복사
        self.cfg[key][idx]["gap_list"]    = copy.deepcopy(prev.get("gap_list") or [])
        self.cfg[key][idx]["dirs"]        = copy.deepcopy(prev.get("dirs") or [])
        self.cfg[key][idx]["click_names"] = copy.deepcopy(prev.get("click_names") or [])
        self.cfg[key][idx]["recs"]        = copy.deepcopy(prev.get("recs") or {})
        save_cfg(self.cfg)
        self._refresh(key)
        self._status.set(f"✔ #{idx+1} ← #{idx} 좌표·시간·방향·이름 복사 완료")
        coords = self.cfg[key][idx].get("coords", [])
        dots = [(c[0], c[1], n+1, n) for n, c in enumerate(coords) if c and len(c) >= 2]
        if dots:
            self.withdraw()
            self.after(300, lambda: _IslandGroupMoveOverlay(self, key, idx, dots))

    def _copy_to_all(self, key):
        """#01 좌표를 전체 슬롯에 복사 후 순서대로 빠른 클릭 이동 시작"""
        src = self.cfg[key][0].get("coords", [])
        if not any(src):
            self._status.set("#01 슬롯에 복사할 좌표가 없습니다")
            return
        import copy
        for i in range(1, SLOTS):
            self.cfg[key][i]["coords"] = copy.deepcopy(src)
        save_cfg(self.cfg)
        self._refresh(key)
        self._status.set(f"✔ #01 → 전체 복사 완료. 슬롯마다 클릭1 위치를 클릭하세요.")
        ref = src[0]  # 슬롯1 클릭1 기준점
        self._chain_move(key, 1, ref)

    def _chain_move(self, key, idx, ref):
        if idx >= SLOTS:
            self.deiconify()
            self._status.set("✔ 전체 슬롯 이동 완료!")
            return
        coords = self.cfg[key][idx].get("coords", [])
        if not any(coords):
            self._chain_move(key, idx + 1, ref)
            return
        active = sum(1 for s in self.cfg[key] if any(s.get("coords", [])))
        self.withdraw()
        self.after(150, lambda: _QuickPosOverlay(
            self, key, idx, ref, active,
            on_close=lambda: self._chain_move(key, idx + 1, ref)))

    def _batch_move(self, key):
        d = next(x for x in DUNGEONS if x["key"] == key)
        self._move_key = key
        self._status.set(f"3초 후 [{d['label'].replace(chr(10),' ')}] 이전 기준점을 클릭하세요")
        self.after(3000, lambda: self._open_move_overlay(step=1))

    def _open_move_overlay(self, step):
        self.withdraw()
        self.after(200, lambda: MoveOverlay(self, step))

    def on_move_coord(self, step, x, y):
        if step == 1:
            self._move_from = (x, y)
            self._status.set(f"3초 후 새 위치를 클릭하세요")
            self.after(3000, lambda: self._open_move_overlay(step=2))
        else:
            self.deiconify()
            dx = x - self._move_from[0]
            dy = y - self._move_from[1]
            key = self._move_key
            for slot in self.cfg[key]:
                coords = slot.get("coords", [])
                for i, c in enumerate(coords):
                    if c:
                        coords[i] = [c[0] + dx, c[1] + dy]
            save_cfg(self.cfg)
            self._refresh(key)
            self._status.set(f"✔ 전체 좌표 ({dx:+d}, {dy:+d}) 이동 완료!")

    def _batch_edit(self, key):
        from tkinter import messagebox
        d = next(x for x in DUNGEONS if x["key"] == key)
        ok = messagebox.askyesno(
            "전체 좌표 수정",
            f"[{d['label'].replace(chr(10), ' ')}] 전체 {SLOTS}슬롯 좌표를 새로 등록합니다.\n기존 좌표가 모두 덮어씌워집니다. 계속하시겠습니까?",
            icon="warning"
        )
        if not ok: return
        self._batch_key    = key
        self._batch_coords = [None] * clicks_for(key)
        self._batch_idx    = 0
        self._batch_next()

    def _batch_next(self):
        idx = self._batch_idx
        if idx >= clicks_for(self._batch_key):
            key = self._batch_key
            for slot in self.cfg[key]:
                slot["coords"] = [list(c) if c else None for c in self._batch_coords]
            save_cfg(self.cfg)
            self._refresh(key)
            self._status.set(f"✔ [{key}] 전체 {SLOTS}슬롯 좌표 적용 완료!")
            self.deiconify()
            return
        lbl = labels_for(self._batch_key)[idx]
        self._status.set(f"3초 후 [{lbl}] 위치를 클릭하세요! ({idx+1}/{clicks_for(self._batch_key)})")
        self._reg_key       = self._batch_key
        self._reg_slot_idx  = 0
        self._reg_click_idx = idx
        self.after(3000, self._open_batch_overlay)

    def _open_batch_overlay(self):
        self.withdraw()
        self.after(200, lambda: BatchOverlay(self))

    def on_batch_coord(self, x, y):
        self._batch_coords[self._batch_idx] = [x, y]
        self._batch_idx += 1
        self._batch_next()

    def _preview(self, key, idx):
        all_coords = self.cfg[key][idx].get("coords", [])
        valid = [(ci, c) for ci, c in enumerate(all_coords) if c]
        if not valid:
            self._status.set("등록된 좌표가 없습니다")
            return
        # 점 번호 = 실제 클릭 번호 (클릭1, 클릭2 …) — 중간이 비어도 번호가 안 밀림
        dots = [(c[0], c[1], ci + 1, ci) for ci, c in valid]
        self.withdraw()
        self.after(1000, lambda: _IslandPreviewOverlay(self, key, idx, dots))

    def _preview_click(self, key, idx, ci):
        """좌표 하나만 미리보기 — 그 클릭 위치를 점으로 표시, 드래그하면 수정 저장."""
        coords = self.cfg[key][idx].get("coords", [])
        c = coords[ci] if ci < len(coords) else None
        if not c:
            self._status.set(f"클릭{ci+1}: 등록된 좌표가 없습니다")
            return
        dots = [(c[0], c[1], ci + 1, ci)]
        self.withdraw()
        self.after(600, lambda: _IslandPreviewOverlay(self, key, idx, dots))

    def _preview_all(self, key):
        """이 던전의 16슬롯 전체 좌표 미리보기 — 점 드래그로 개별 수정 저장."""
        dots = []
        for si, s in enumerate(self.cfg.get(key, [])):
            for ci, c in enumerate(s.get("coords", [])):
                if c:
                    dots.append((c[0], c[1], f"{si+1}-{ci+1}", (si, ci)))
        if not dots:
            self._status.set("등록된 좌표가 없습니다")
            return
        self.withdraw()
        self.after(1000, lambda: _IslandPreviewOverlay(self, key, None, dots))

    def _test_click(self, key, idx, ci):
        """좌표 하나만 단독 테스트 — 그 자리의 동작(클릭/방향이동/⇩끌기)을 1회 실행."""
        def run():
            try:
                slot = self.cfg[key][idx]
                name = slot.get("name", f"#{idx+1}")
                coords = slot.get("coords", [])
                dirs = slot.get("dirs") or []
                c = coords[ci] if ci < len(coords) else None
                d_ = dirs[ci] if ci < len(dirs) else None
                cn = slot.get("click_names") or []
                lbl = (cn[ci] if ci < len(cn) and cn[ci] else labels_for(key)[ci])
                time.sleep(0.3)
                rec = (slot.get("recs") or {}).get(str(ci))
                if d_ and d_[0] == "⏺":
                    d_ = None
                # 🗡 그림 자리(라스타바드)면 **그림으로** 처리한다 — 실행 때와 같은 길.
                #    (2026-10-04) 예전엔 이걸 안 봐서, 그림 자리를 ▶ 로 눌러도
                #    좌표가 없으면 **아무 일도 안 났다**. 테스트가 불가능했다.
                _rm = cell_mode(key, slot, ci)
                if _rm in RASTA_FIRST:
                    _okr = self._rasta_do(key, ci, idx, slot, coords, name, lbl)
                    if not _okr:
                        return                   # 못 찾았으면 거기서 끝 (실행과 같다)
                    if rec:                      # 그림 누른 뒤 녹화가 있으면 이어서
                        self._focus_client_for_slot(idx)
                        self._play_events(rec, name)
                        self._status.set(f"✔ [{name}] {lbl} 그림 누르고 녹화까지 완료")
                    return
                # 방향 이동/녹화 테스트는 키 입력이라 그 슬롯의 클라를 먼저 포커스
                if (d_ and d_[0] != "⇩") or rec:
                    self._focus_client_for_slot(idx)
                if rec and not (d_ or c):
                    self._play_events(rec, name,
                                      settle=self._rec_settle_anchor(key, slot, ci))
                    self._status.set(f"✔ [{name}] {lbl} 녹화 재생 완료"); return
                if d_ and d_[0] == "⇩":
                    if not c:
                        self._status.set(f"{lbl}: ⇩는 좌표 등록이 필요합니다"); return
                    dist = max(30, int(float(d_[1]) * 30))
                    sx, sy = c
                    self._status.set(f"🖱 [{name}] {lbl} 끌어내리기 {dist}px 테스트...")
                    pyautogui.mouseDown(sx, sy); time.sleep(0.08)
                    for st in range(1, 7):
                        pyautogui.moveTo(sx, sy + int(dist * st / 6)); time.sleep(0.02)
                    pyautogui.mouseUp(sx, sy + dist)
                elif d_:
                    self._hold_arrow(d_[0], float(d_[1]), name)
                elif c:
                    self._status.set(f"🏝 [{name}] {lbl} 클릭 테스트...")
                    click_at(*c)
                else:
                    self._status.set(f"{lbl}: 등록된 좌표/동작이 없습니다"); return
                if rec and not self._stop_flag:
                    self._play_events(rec, name)   # 클릭/이동 후 녹화도 이어서 재생
                self._status.set(f"✔ [{name}] {lbl} 테스트 완료")
            except Exception as e:
                self._status.set(f"테스트 오류: {e}")
        # 단일 좌표 테스트는 금방 끝나므로 창을 최소화하지 않고 그대로 실행
        self._stop_flag = False
        threading.Thread(target=run, daemon=True).start()

    def _click_copy(self, key, idx, ci):
        """📋 **좌표 한 칸**을 통째로 복사한다 (2026-10-04 사용자 지시).

        담는 것: 좌표 · 그 뒤 간격(gap_list) · 방향/⇩(dirs) · 이름표(click_names)
                 · 녹화(recs) · 라바 설정(rasta)
        슬롯별 [복사]/[붙임] 과 **따로 보관**한다 — 둘을 섞으면 헷갈린다."""
        import copy
        self._commit_pending_edits(key, idx)      # 방금 고친 값까지 반영
        slot = self.cfg[key][idx]
        _co = (slot.get("coords") or [])
        _gl = (slot.get("gap_list") or [])
        _di = (slot.get("dirs") or [])
        _cn = (slot.get("click_names") or [])
        self._click_clip = {
            "key": key, "slot": idx, "j": ci,
            "coord": copy.deepcopy(_co[ci]) if ci < len(_co) else None,
            "gap": _gl[ci] if ci < len(_gl) else None,
            "dir": copy.deepcopy(_di[ci]) if ci < len(_di) else None,
            "name": _cn[ci] if ci < len(_cn) else None,
            "rec": copy.deepcopy((slot.get("recs") or {}).get(str(ci))),
            "rasta": copy.deepcopy((slot.get("rasta") or {}).get(str(ci))),
        }
        c = self._click_clip
        _bits = []
        if c["coord"]: _bits.append(f"좌표({c['coord'][0]},{c['coord'][1]})")
        if c["gap"] not in (None, ""): _bits.append(f"간격 {c['gap']}")
        if c["dir"]: _bits.append(f"방향 {c['dir'][0]}{c['dir'][1]:g}초")
        if c["rec"]: _bits.append(f"녹화 {len(c['rec'])}동작")
        if c["rasta"]: _bits.append("라바설정")
        if c["name"]: _bits.append(f"'{c['name']}'")
        self._status.set(
            f"📋 #{idx+1:02d} {labels_for(key)[ci]} 복사 — "
            + (" · ".join(_bits) if _bits else "빈 칸")
            + "   → 옮길 칸의 [붙] 을 누르세요")

    def _click_paste(self, key, idx, ci):
        """📋 복사한 **좌표 한 칸**을 이 칸에 붙여넣는다.

        · 다른 슬롯에 붙이면 **클라 창 위치만큼 좌표를 보정**한다
          (녹화 안의 마우스 좌표도 같이). 📍 떨어짐은 '그림에서 몇 픽셀' 이라
          보정하지 않는다.
        · 빈 칸을 복사해 붙이면 그 칸이 **비워진다** — 그게 '그대로 옮기기' 다.
        · 같은 던전 안에서만 붙일 수 있다 (칸 수·뜻이 달라진다)."""
        import copy
        clip = getattr(self, "_click_clip", None)
        if not clip:
            self._status.set("먼저 옮길 칸의 [복] 을 누르세요"); return
        if clip.get("key") != key:
            self._status.set("다른 던전에서 복사한 칸입니다 — 같은 던전 안에서만 "
                             "붙일 수 있습니다"); return
        if clip.get("slot") == idx and clip.get("j") == ci:
            self._status.set("같은 칸입니다"); return
        self._commit_pending_edits(key, idx)
        slot = self.cfg[key][idx]
        n = clicks_for(key)
        dx = dy = 0
        note = ""
        if clip.get("slot") != idx:
            rects = self._client_rects_by_slot()
            if rects:
                dx = rects[idx][0] - rects[clip["slot"]][0]
                dy = rects[idx][1] - rects[clip["slot"]][1]
                note = f" — 클라 위치 보정 ({dx:+},{dy:+})"
            else:
                note = " — ⚠ 클라 16개를 못 찾아 원본 좌표 그대로"
        # 좌표
        co = list(slot.get("coords") or [])
        while len(co) < n: co.append(None)
        _c = copy.deepcopy(clip.get("coord"))
        co[ci] = ([_c[0] + dx, _c[1] + dy] if _c else None)
        slot["coords"] = co
        # 간격 (그 칸 '뒤' 의 쉬는 시간)
        gl = list(slot.get("gap_list") or [])
        while len(gl) < n: gl.append(None)
        gl[ci] = clip.get("gap")
        slot["gap_list"] = gl
        # 방향/⇩
        di = list(slot.get("dirs") or [])
        while len(di) < n: di.append(None)
        di[ci] = copy.deepcopy(clip.get("dir"))
        slot["dirs"] = di
        # 이름표
        cn = list(slot.get("click_names") or [])
        while len(cn) < n: cn.append(None)
        cn[ci] = clip.get("name")
        slot["click_names"] = cn
        # 녹화 (마우스 좌표도 보정)
        rc = dict(slot.get("recs") or {})
        _r = copy.deepcopy(clip.get("rec"))
        if _r:
            if dx or dy:
                for ev in _r:
                    if ev[1] in ("md", "mu", "mm"):
                        ev[2] += dx; ev[3] += dy
            rc[str(ci)] = _r
        else:
            rc.pop(str(ci), None)
        slot["recs"] = rc
        # 🗡 라바 설정 (📍 떨어짐은 그림 기준이라 보정하지 않는다)
        ra = dict(slot.get("rasta") or {})
        if clip.get("rasta"):
            ra[str(ci)] = copy.deepcopy(clip["rasta"])
        else:
            ra.pop(str(ci), None)
        if ra:
            slot["rasta"] = ra
        else:
            slot.pop("rasta", None)
        save_cfg(self.cfg)
        self._refresh(key)
        self._pop_sync_click(key, idx, ci)
        _bits = []
        if co[ci]: _bits.append(f"좌표({co[ci][0]},{co[ci][1]})")
        if gl[ci] not in (None, ""): _bits.append(f"간격 {gl[ci]}")
        if di[ci]: _bits.append(f"방향 {di[ci][0]}")
        if rc.get(str(ci)): _bits.append("녹화")
        if ra.get(str(ci)): _bits.append("라바설정")
        self._status.set(
            f"✔ #{idx+1:02d} {labels_for(key)[ci]} 에 붙여넣음 — "
            + (" · ".join(_bits) if _bits else "비웠습니다") + note)

    def _pop_sync_click(self, key, idx, ci):
        """열려 있는 좌표 팝업의 **그 칸 하나**를 지금 설정에 맞춘다.
        (붙여넣기 뒤에 화면이 옛 값을 그대로 보여주면 사용자가 헷갈린다)"""
        pop = getattr(self, "_pop", {}) or {}
        if not (pop.get("win") and pop["win"].winfo_exists()
                and pop.get("key") == key and pop.get("slot") == idx):
            return
        slot = self.cfg[key][idx]
        try:
            _co = slot.get("coords") or []
            on = ci < len(_co) and _co[ci]
            vs = pop.get("vars") or []
            if ci < len(vs):
                vs[ci].set("✔" if on else "✗")
            bs = pop.get("btns") or []
            if ci < len(bs):
                _d = next(x for x in DUNGEONS if x["key"] == key)
                bs[ci].config(bg=_d["color"] if on else "#7f8c8d")
        except Exception:
            pass
        try:
            _d = (slot.get("dirs") or [])
            dvs = pop.get("dir_vars") or []
            if ci < len(dvs):
                dvs[ci].set(_d[ci][0] if (ci < len(_d) and _d[ci]) else "ㅡ")
        except Exception:
            pass
        try:
            _has = bool((slot.get("recs") or {}).get(str(ci)))
            rbs = pop.get("rec_btns") or []
            if ci < len(rbs):
                rbs[ci].config(text="●" if _has else "⏺",
                               bg="#c0392b" if _has else "#7f8c8d")
        except Exception:
            pass
        try:
            _g = (slot.get("gap_list") or [])
            gvs = pop.get("gap_vars") or []
            if ci < len(gvs):
                v = _g[ci] if ci < len(_g) else None
                gvs[ci].set("" if v in (None, "") else
                            (f"{v:g}" if isinstance(v, (int, float)) else str(v)))
        except Exception:
            pass
        try:
            _n = (slot.get("click_names") or [])
            nvs = pop.get("name_vars") or []
            if ci < len(nvs):
                nvs[ci].set((_n[ci] if ci < len(_n) and _n[ci]
                             else labels_for(key)[ci]))
        except Exception:
            pass

    def _del_click(self, key, idx, ci):
        """좌표 하나만 삭제 — 실행 때 그 자리는 건너뛰고 다음 좌표부터 진행."""
        slot = self.cfg[key][idx]
        coords = slot.get("coords", [])
        if ci < len(coords):
            coords[ci] = None
            slot["coords"] = coords
        dirs = slot.get("dirs") or []
        if ci < len(dirs) and dirs[ci]:
            dirs[ci] = None
            slot["dirs"] = dirs
        recs = slot.get("recs") or {}
        if str(ci) in recs:
            del recs[str(ci)]
            slot["recs"] = recs
        save_cfg(self.cfg)
        self._refresh(key)
        # 열려 있는 팝업의 방향 드롭다운·녹화 버튼도 초기화 표시
        pop = getattr(self, "_pop", {}) or {}
        if (pop.get("win") and pop["win"].winfo_exists()
                and pop.get("key") == key and pop.get("slot") == idx):
            dvs = pop.get("dir_vars") or []
            if ci < len(dvs):
                dvs[ci].set("ㅡ")
            rbs = pop.get("rec_btns") or []
            if ci < len(rbs):
                try:
                    rbs[ci].config(text="⏺", bg="#7f8c8d")
                except Exception:
                    pass
        self._status.set(f"#{idx+1} {labels_for(key)[ci]} 삭제 — 좌표·방향·녹화 모두 초기화")

    def _del(self, key, idx):
        from tkinter import messagebox
        if not messagebox.askyesno("삭제 확인", f"#{idx+1} 슬롯 좌표를 삭제하시겠습니까?", default="no"):
            return
        self.cfg[key][idx] = {"name": "미등록", "coords": [None]*clicks_for(key)}
        save_cfg(self.cfg); self._refresh(key)

    def _minimize_claude(self):
        # 클로드 창(항상 위)이 클릭을 가리지 않게 최소화
        try:
            import win32gui, win32con
            def _do(hwnd, _):
                title = win32gui.GetWindowText(hwnd)
                if "Claude" in title and win32gui.IsWindowVisible(hwnd):
                    win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            win32gui.EnumWindows(_do, None)
        except Exception:
            pass

    @staticmethod
    def _repeat_delay(h):
        """반복 주기(초) — 매번 랜덤 여유를 더해 실행 시각이 겹치지 않게.
        1h→1:01~1:07, 2h→2:02~2:07, 3h→3:02~3:06, 4h→4:02~4:07 랜덤."""
        extra = {1: (1, 7), 2: (2, 7), 3: (2, 6), 4: (2, 7)}.get(h, (1, 7))
        return h * 3600 + random.uniform(extra[0], extra[1]) * 60

    def _set_repeat(self, key, idx, val):
        """슬롯 반복 타이머 설정 — ⏰없음/1h/2h/3h/4h (매 실행 랜덤 여유분)."""
        h = {"⏰없음": 0, "⏰1h": 1, "⏰2h": 2, "⏰3h": 3, "⏰4h": 4}.get(val, 0)
        self.cfg[key][idx]["repeat_h"] = h
        _rasta_msg = ""
        try:
            if h and self._slot_ver(key, self.cfg[key][idx]) == "라스타바드":
                _rasta_msg = self._rasta_h_set(key, idx, h)
        except Exception as _e:
            self._rlog(f"[반복] ⚠ 라바 간격 저장 실패: {type(_e).__name__}: {_e}")
        save_cfg(self.cfg)
        if _rasta_msg:
            self._status.set(_rasta_msg)
            return
        if not hasattr(self, "_repeat_next"):
            self._repeat_next = {}
        if h:
            self._repeat_next[(key, idx)] = time.time() + self._repeat_delay(h)
            n = self.cfg[key][idx].get("repeat_n") or 8
            self._repeat_left[(key, idx)] = n
            self._status.set(f"⏰ #{idx+1}: 약 {h}시간마다 자동 재실행 × {n}회 — 실행기가 켜져 있는 동안")
        else:
            self._repeat_next.pop((key, idx), None)
            self._repeat_left.pop((key, idx), None)
            self._status.set(f"#{idx+1}: 반복 끔")

    def _rasta_h_set(self, key, idx, h):
        """🗡 라스타바드 슬롯의 ⏰ 간격을 **h 시간**으로 정한다 → 상태줄에 띄울 글.

        · `slot["rasta_h"]` 에 적어둔다 → 다음에 [실행] 해도 이 간격으로 걸린다.
        · ⏰ 가 **이미 걸려 있으면** 그 예약의 간격을 바꾸고, 다음 시각도 그 차이만큼
          옮긴다 (4시간→2시간이면 2시간 당긴다 · 이미 지났으면 2~4분 뒤).
          남은 횟수·회차는 그대로다.
        · 🚫 걸려 있지 않으면 **걸지 않는다** — ⏰ 는 사용자가 실행했을 때만 켜진다."""
        slot = self.cfg[key][idx]
        old = self._rasta_h(slot)
        slot["rasta_h"] = int(h)
        st = self._rep_state()
        k = f"{key}|{idx}"
        e = st.get(k)
        when = ""
        if isinstance(e, dict):
            try:
                _oh = float(e.get("h") or old)
                _nx = float(e.get("next") or 0) + (h - _oh) * 3600
                _nx = max(_nx, time.time() + random.uniform(120, 240))
                e["h"] = int(h)
                e["next"] = _nx
                st[k] = e
                self._rep_write(st)
                when = time.strftime("%H:%M", time.localtime(_nx))
            except Exception:
                pass
        self._rlog(f"[반복] 🗡 {key} #{idx+1:02d} 라스타바드 간격 {old}시간 → **{h}시간** "
                   + (f"(걸려 있던 예약의 다음 실행 {when} · 남은 횟수 그대로)" if when
                      else "(예약은 걸려 있지 않다 — [실행] 하면 이 간격으로 걸린다)")
                   + " (사용자)")
        try:
            self._refresh_rep_btns()
        except Exception:
            pass
        return (f"🗡 #{idx+1:02d} 라스타바드 ⏰ **{h}시간 간격** — "
                + (f"다음 실행 {when} (남은 횟수 그대로)" if when
                   else "[실행] 하면 이 간격으로 걸립니다"))

    def _set_repeat_n(self, key, idx, val):
        """슬롯 반복 횟수 제한 — 1~8회 (다 채우면 반복 자동 종료)."""
        try:
            n = int(str(val).replace("회", ""))
        except Exception:
            n = 8
        self.cfg[key][idx]["repeat_n"] = n
        save_cfg(self.cfg)
        self._repeat_left[(key, idx)] = n   # 남은 횟수도 새로 시작
        self._status.set(f"#{idx+1}: 반복 횟수 {n}회로 설정")

    def report_callback_exception(self, exc, val, tb):
        """🚨 버튼·이벤트에서 난 오류를 **기록하고 화면에 띄운다**.

        섬 실행기는 `pythonw` 로 떠서 **콘솔이 없다.** Tk 는 콜백 예외를 stderr 로만
        흘리므로, 이게 없으면 오류가 나도 **아무 일도 안 난 것처럼** 보인다
        (2026-10-03: 드래그가 안 되는 원인을 세 번 헛짚었다).
        **클로드는 이것을 지우지 말 것 — 로컬 문제를 짚는 유일한 통로다.**"""
        import traceback
        txt = "".join(traceback.format_exception(exc, val, tb))
        try:
            self._rlog("🚨 오류 " + txt.replace(chr(10), " | ")[:900])
        except Exception:
            pass
        try:
            self._pmsg("🚨 오류: " + str(val))
        except Exception:
            pass
        try:
            w = tk.Toplevel(self); w.title("🚨 오류")
            w.attributes("-topmost", True)
            t = tk.Text(w, font=("맑은 고딕", 9), width=86, height=18)
            t.pack(fill="both", expand=True, padx=8, pady=8)
            t.insert("end", txt); t.config(state="disabled")
            tk.Button(w, text="닫기", font=("맑은 고딕", 9), width=10,
                      command=w.destroy).pack(pady=(0, 8))
        except Exception:
            pass

    def _rlog(self, msg):
        """반복 실행 기록 — 나중에 무슨 일이 있었는지 추적용."""
        try:
            import datetime as _dt
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "repeat_log.txt"), "a", encoding="utf-8") as f:
                f.write(f"[{_dt.datetime.now():%m-%d %H:%M:%S}] {msg}" + chr(10))
        except Exception:
            pass

    def _stop_repeat(self, key, idx):
        """이 슬롯의 반복(⏰)만 중지 — 예약된 다음 실행을 취소한다."""
        self.cfg[key][idx]["repeat_h"] = 0
        save_cfg(self.cfg)
        self._repeat_next.pop((key, idx), None)
        self._repeat_left.pop((key, idx), None)
        try:
            self._rep_vars[key][idx].set("⏰없음")
        except Exception:
            pass
        self._status.set("■ #" + str(idx + 1) + " 반복 중지 — 이 슬롯은 더 이상 자동 실행되지 않습니다")
        self._rlog(key + " #" + str(idx + 1) + " 반복 수동 중지")

    def _repeat_tick(self):
        """반복 타이머 — 시간이 된 슬롯을 '한 번에 하나씩' 순서대로 실행한다.
        (예전엔 같은 틱에서 여러 슬롯을 동시에 띄워 클릭이 충돌하고 일부가 누락됐다)"""
        nxt_ms = 15000
        try:
            if not hasattr(self, "_repeat_next"):
                self._repeat_next = {}
            now = time.time()
            due = []                       # 실행할 차례가 된 슬롯들
            for d in DUNGEONS:
                key = d["key"]
                for i, s in enumerate(self.cfg.get(key, [])):
                    h = s.get("repeat_h") or 0
                    if not h:
                        self._repeat_next.pop((key, i), None)
                        self._repeat_left.pop((key, i), None)
                        continue
                    nxt = self._repeat_next.get((key, i))
                    if nxt is None:
                        self._repeat_next[(key, i)] = now + self._repeat_delay(h)
                    elif now >= nxt:
                        due.append((nxt, key, i, h, s))
            if due:
                # 실행 중이면 아무것도 시작하지 않고 짧게 재확인 (차례는 그대로 유지)
                if getattr(self, "_slot_running", False) or getattr(self, "_repeat_busy", False):
                    return
                due.sort()                 # 가장 오래 밀린 것부터
                _, key, i, h, s = due[0]
                left = self._repeat_left.get((key, i))
                if left is None:
                    left = s.get("repeat_n") or 8
                left -= 1
                if left <= 0:
                    self._repeat_left.pop((key, i), None)
                    self._repeat_next.pop((key, i), None)
                    self.cfg[key][i]["repeat_h"] = 0
                    save_cfg(self.cfg)
                    try:
                        self._rep_vars[key][i].set("⏰없음")
                    except Exception:
                        pass
                    self._status.set(f"⏰ #{i+1} 반복 {s.get('repeat_n') or 8}회 완료 — 마지막 실행")
                    self._rlog(f"{key} #{i+1:02d} 마지막 회차 실행 (반복 종료)")
                else:
                    self._repeat_left[(key, i)] = left
                    self._repeat_next[(key, i)] = time.time() + self._repeat_delay(h)
                    self._status.set(f"⏰ #{i+1} {h}시간 반복 자동 실행 (남은 {left}회, "
                                     f"대기 {len(due)-1}개)")
                    self._rlog(f"{key} #{i+1:02d} 실행 (남은 {left}회, 대기 {len(due)-1}개)")
                self._repeat_busy = True          # 스레드 시작 전에 먼저 잠금 (경합 방지)
                self._test(key, i)
                nxt_ms = 5000                      # 남은 대기분을 빨리 이어서
            elif self._repeat_next:
                nxt_ms = 15000
        except Exception as e:
            self._rlog(f"반복 오류: {e!r}")
        self.after(nxt_ms, self._repeat_tick)
    @staticmethod
    def _lock_path():
        d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, "island_running.lock")

    def _lock_tick(self):
        """실행 중인 동안 1초마다 잠금 파일을 갱신 — 런처가 이걸 보고
        '아직 돌고 있다'를 판단한다 (프로세스 핸들만 믿으면 놓치는 경우가 있어서)."""
        try:
            if getattr(self, "_slot_running", False):
                with open(self._lock_path(), "w", encoding="utf-8") as f:
                    f.write(f"{os.getpid()} {time.time():.0f}")
            else:
                try: os.remove(self._lock_path())
                except FileNotFoundError: pass
        except Exception:
            pass
        self.after(1000, self._lock_tick)

    # 런처와 같은 고정 반복 설정 — {던전: (몇시간, 몇회)}
    REPEAT_FIXED = {"토요일_악몽의섬": (2, 6)}
    # 반복을 새로 걸 때 '첫 회차만' 이 시간 (2026-08-22 — 악몽 6회 = 4시간 1회 + 2시간 5회)
    REPEAT_FIRST = {"토요일_악몽의섬": 4}
    # ⏰ 첫 회차만 다른 시간 — **라스타바드만** 4시간이다 (2026-10-03 사용자 지시:
    #    "악몽의섬은 그냥 2시간 6회로 그대로 가주고, 라스타바드만 4시간 1회에 2시간 5회")
    #      악몽의섬   = 2시간 × 6회            (첫 회차도 2시간)
    #      라스타바드 = 4시간 1회 + 2시간 5회 = 6회
    #    `0` = 첫 회차도 평소 주기. 여기 있는 프리셋은 `REPEAT_FIRST`(던전 전체)보다 이긴다.
    REPEAT_FIRST_VER = {"라스타바드": 4, "악몽의섬": 0}
    # ⏰ **프리셋별 주기(시간)** — 2026-11-07 사용자: *"라바는 4시간으로 해줄 수
    #    있냐. **라바 들어가면 시간이 4시간**으로 되고, **악몽의섬은 들어가면
    #    그대로 2시간**씩 가능해?"*
    #    전: 라바 4시간 1회 + 2시간 5회 → 후: **라바 4시간씩 6회**
    #    🚫 악몽의섬은 넣지 않는다 — REPEAT_FIXED(2,6) 그대로 2시간씩이다.
    REPEAT_H_VER = {"라스타바드": 4}
    # 🗡 **라바 간격은 슬롯마다 고른다** (2026-11-14 사용자: *"라바는 선택을 두시간 간격
    #    네시간 간격 선택할수잇게해줄수잇나"*).
    #    슬롯 칸의 ⏰ 드롭다운에서 고른 값을 `slot["rasta_h"]` 에 따로 적어둔다.
    #    🚫 `repeat_h` 로 판단하지 말 것 — 그 값은 악몽의섬으로 돌 때의 2시간이
    #       그대로 남아 있을 수 있어 '사용자가 고른 것' 인지 알 수 없다.
    #    안 골랐으면 `REPEAT_H_VER`(4시간) 그대로다 — 안 쓰는 컴퓨터는 예전과 같다.
    RASTA_H_OK = (1, 2, 3, 4)

    def _rasta_h(self, slot):
        """🗡 그 라스타바드 슬롯의 ⏰ 간격(시간) — 고른 값이 없으면 4시간."""
        try:
            v = int((slot or {}).get("rasta_h") or 0)
        except Exception:
            v = 0
        if v in self.RASTA_H_OK:
            return v
        return int(self.REPEAT_H_VER.get("라스타바드", 4))
    # ⏱ 반복 간격에 **더 주는 여유(분)** — 같은 악몽의섬이라도 프리셋마다 다르다.
    #    (2026-10-03 사용자: "라바는 들어가고 이동하는 시간이 좀 많기 때문에
    #     마무리되고 4분을 좀 더, 악몽의섬도 한 3분만 더 줬으면 좋겠어")
    #      라스타바드 = 2시간 **5분** 간격(사용자 지정) + 4분  → 2시간 9~13분
    #      악몽의섬   = 2시간 + 3분                          → 2시간 5~10분
    #    (원래는 둘 다 2~7분 랜덤이었다 — 런처 `_rep_delay` 와 같은 값을 쓴다)
    #    ⚠ 회차 구조(4시간 1회 + 5회 = 6회)는 **둘이 같다** — 다른 건 분뿐이다.
    # 2026-12-26 악몽의섬 10~16 → 2~4분 (사용자: 마을에 서 있는 시간이 너무 많다 · 실측 섬 시간 = 입장 끝에서 120분)
    REPEAT_EXTRA_MIN = {"라스타바드": (14, 20), "악몽의섬": (2, 4)}

    def _slot_ver(self, key, slot):
        """그 슬롯이 **라스타바드**인지 **악몽의섬**인지.

        프리셋을 적용하면 라스타바드 칸(26~35)은 `slot["rasta"]` 에 그림 설정이
        적히고, 악몽의섬 프리셋은 그 칸을 ✖삭제 해서 `rasta` 를 지운다
        (`_apply_preset` 의 `_keep_r`). 그래서 **`rasta` 가 비어 있지 않으면
        라스타바드**다 — 슬롯 이름으로 보는 것보다 확실하다 (이름은 바뀐다).
        악몽의섬이 아닌 던전은 빈 값 → 기본 여유를 쓴다."""
        if key != RASTA_KEY:
            return ""
        # 🚨 **`rasta` 에 들어 있다고 다 라스타바드가 아니다** (2026-11-05 버그).
        #    칸6 의 🃏 카드 설정도 같은 `rasta` 에 적힌다 — 그걸 세는 바람에
        #    카드만 골라둔 악몽의섬 슬롯이 **라스타바드로 잡혀** ⏰ 간격까지
        #    4시간1회로 걸렸다. **26~35 칸만** 센다.
        _a, _b = RASTA_RANGE
        for k3 in ((slot or {}).get("rasta") or {}):
            try:
                if _a <= int(k3) + 1 <= _b:
                    return "라스타바드"
            except Exception:
                pass
        # 🏴 **해적섬** — 칸26~35 를 안 쓰므로 라스타바드와 구분된다.
        #    프리셋이 `slot["card"]` 에 '해적섬' 을 적어둔다 (2026-11-07).
        if ((slot or {}).get("card") or "").strip() in PIRATE_VERS:
            return "해적섬"
        return "악몽의섬"

    def _ver_h(self, key, slot):
        """⏰ **그 슬롯이 지금 가는 곳의 간격(시간)** — 악몽의섬 던전에서만 (그 밖은 None).
        2026-11-21 사용자: *"악몽의섬은 2시간 6회 반복이야 · **라바 안에서만 4시간**이고
        악몽의섬일 때(테베·아틀·티칼·악몽의섬·해적섬)는 2시간 6회야 · 꼭 기억해"*
          라스타바드  → 슬롯에서 고른 간격(`rasta_h` · 안 고르면 4시간)
          그 밖 전부  → 2시간 (`REPEAT_FIXED`)
        🚫 `repeat_h` 로 판단하지 않는다 — 라바로 돌던 슬롯이 잠겨서/해적섬 실행으로
           악몽의섬 칸을 바꿔 탄 동안 4 가 남아 있어 **악몽의섬을 4시간마다** 돌았다."""
        fx = self.REPEAT_FIXED.get(key)
        if key != RASTA_KEY or not fx:
            return None
        try:
            if self._slot_ver(key, slot or {}) == "라스타바드":
                return int(self._rasta_h(slot or {}))
        except Exception:
            pass
        return int(fx[0])

    def _rep_extra_sec(self, key, slot):
        """반복 간격에 더 주는 여유(초). 랜덤 폭은 없애지 않는다 — 사람처럼."""
        lo, hi = self.REPEAT_EXTRA_MIN.get(self._slot_ver(key, slot), (1, 7))
        return random.uniform(lo, hi) * 60

    def _rep_first_h(self, key, h, idx=None):
        """첫 대기 시간 — **그 슬롯의 프리셋**에 따라 다르다.

        · 라스타바드 → 4시간 (그 다음부터 2시간 × 5회)
        · 악몽의섬   → 없음 (첫 회차도 2시간 — 그냥 2시간 6회)
        (2026-10-03 사용자: "악몽의섬은 그냥 2시간 6회로 그대로 가주고,
         라스타바드만 4시간 1회에 2시간 5회로 해주라니까")

        슬롯을 모르면(`idx=None`) 던전 전체값(`REPEAT_FIRST`)을 쓴다.
        '4h→2h / 2h만' 버튼(`_first`)은 그대로 본다 — 끈 슬롯은 평소 주기."""
        f = int(self.REPEAT_FIRST.get(key, h) or h)
        if idx is not None:
            try:
                _sl = (self.cfg.get(key) or [])[int(idx)]
            except Exception:
                _sl = {}
            _v = self._slot_ver(key, _sl if isinstance(_sl, dict) else {})
            if (_v == "라스타바드" and isinstance(_sl, dict)
                    and int(_sl.get("rasta_h") or 0) in self.RASTA_H_OK):
                return h              # 🗡 간격을 직접 골랐다 → 첫 회차도 그 간격
            if _v in self.REPEAT_FIRST_VER:
                f = int(self.REPEAT_FIRST_VER[_v] or h) or h
        if f == h or idx is None:
            return f
        try:
            if not self._rep_state().get("_first", {}).get(f"{key}|{idx}", True):
                return h
        except Exception:
            pass
        return f

    def _rep_hn(self, key, slot=None):
        """그 던전의 (몇시간, 몇회).
        슬롯에 정해둔 값이 있으면 그것을 쓴다 — 창 위 '전체 일괄'로 바꾼 값이 이긴다.
        비어 있으면 고정 던전 기본값(악몽의섬 2시간 6회)."""
        h = n = 0
        try:
            h = int((slot or {}).get("repeat_h") or 0)
            n = int((slot or {}).get("repeat_n") or 0)
        except Exception:
            pass
        fx = self.REPEAT_FIXED.get(key)
        # ⏰ **프리셋이 주기를 정한다** — 라바 4시간 · 악몽의섬 2시간 (2026-11-07).
        #    슬롯에 저장된 repeat_h 보다 **이것이 먼저**다 — 라바로 바꾼 슬롯에
        #    옛 2시간이 남아 있어도 4시간으로 간다.
        try:
            _v = self._slot_ver(key, slot or {})
            if _v == "라스타바드":
                #   🗡 슬롯에서 고른 간격(2시간/4시간) — 없으면 4시간
                return self._rasta_h(slot), (n or (fx[1] if fx else 8))
            if _v in self.REPEAT_H_VER:
                return int(self.REPEAT_H_VER[_v]), (n or (fx[1] if fx else 8))
        except Exception:
            pass
        _vh = self._ver_h(key, slot)
        if _vh:
            return _vh, (n or (fx[1] if fx else 6))
        if fx:
            return (h or fx[0]), (n or fx[1])
        return (h or 2), (n or 8)

    def _sync_rep_cells(self, key):
        """아래 슬롯 칸의 ⏰(시간)·횟수 드롭다운 표시를 지금 설정과 맞춘다."""
        slots = self.cfg.get(key) or []
        for i, sl in enumerate(slots):
            if not isinstance(sl, dict):
                continue
            try:
                h = int(sl.get("repeat_h") or 0)
                n = int(sl.get("repeat_n") or 8)
                vs = (self._rep_vars.get(key) or [])
                if i < len(vs):
                    vs[i].set(f"⏰{h}h" if h else "⏰없음")
                ns = (getattr(self, "_repn_vars", None) or {}).get(key) or []
                if i < len(ns):
                    ns[i].set(f"{n}회")
            except Exception:
                pass

    def _bulk_repeat(self, key, hv, nv):
        """⏰ 반복을 이 던전의 모든 슬롯에 똑같이 건다 (좌표가 있는 슬롯만)."""
        try:
            h = max(1, int(hv.get())); n = max(1, int(nv.get()))
        except Exception:
            self._status.set("시간·횟수를 숫자로 적어주세요"); return
        slots = self.cfg.get(key) or []
        st = self._rep_state()
        st.pop("_off", None)                       # 사용자가 직접 켰다
        now = time.time()
        cnt = 0
        for i, sl in enumerate(slots):
            if not isinstance(sl, dict) or not any(sl.get("coords") or []):
                continue
            sl["repeat_h"] = h
            sl["repeat_n"] = n
            st[f"{key}|{i}"] = {"h": h, "left": n, "run": 0,
                                "next": (now + self._rep_first_h(key, h, i) * 3600
                                         + self._rep_extra_sec(key, sl))}
            cnt += 1
        save_cfg(self.cfg)
        self._rep_write(st)
        self._sync_rep_cells(key)          # 아래 칸의 ⏰/횟수 표시도 같이 바꾼다
        self._refresh_rep_btns()
        self._rlog(f"{key} 전체 일괄 — {cnt}개 슬롯에 {h}시간 {n}회 반복 켬 (사용자)")
        _fx = self.REPEAT_FIXED.get(key)
        _ff = self.REPEAT_FIRST.get(key)
        _msg = (f"⏰ {key} — {cnt}개 슬롯 전부 {h}시간 {n}회로 맞췄습니다 "
                f"(첫 실행 약 {self._rep_first_h(key, h)}시간 뒤)")
        if _fx and _ff and h == _ff and _fx[0] != _ff:
            # '첫 회차만 4시간'을 원한 것이라면 주기는 2시간으로 켜야 한다
            _msg += (f"  ※ 매번 {h}시간 간격입니다 — 첫 회차만 {_ff}시간이고 그 다음부터"
                     f" {_fx[0]}시간으로 돌리려면 여기서 {_fx[0]}시간 {n}회로 켜세요")
        self._status.set(_msg)

    def _night_reset_default(self, key):
        """악몽의섬을 기본값으로 되돌린다 — 첫 회차 4시간, 그 다음부터 2시간, 6회.
        (메인런처의 [🔄 초기화] 와 같은 동작. 실행은 하지 않는다)"""
        h, n = self.REPEAT_FIXED.get(key, (2, 6))
        slots = self.cfg.get(key) or []
        st = self._rep_state()
        st.pop("_off", None)
        md = st.get("_mode") or {}
        fd = st.get("_first") or {}
        now, cnt = time.time(), 0
        for i, sl in enumerate(slots):
            if not (isinstance(sl, dict) and any(sl.get("coords") or [])):
                continue
            sl["repeat_h"] = h
            sl["repeat_n"] = n
            # 🧭 첫 회차 4시간은 **라스타바드 슬롯만** — 악몽의섬은 그냥 2시간 6회
            _f4 = bool(self.REPEAT_FIRST_VER.get(self._slot_ver(key, sl)))
            md[f"{key}|{i}"] = "first" if _f4 else "h2"
            fd[f"{key}|{i}"] = _f4
            st.pop(f"{key}|{i}", None)      # 걸려 있던 예약은 지운다 (켜지 않는다)
            cnt += 1
        st["_mode"] = md
        st["_first"] = fd
        save_cfg(self.cfg)
        self._rep_write(st)
        self._refresh_rep_btns()
        try:
            self._sync_rep_cells(key)
        except Exception:
            pass
        _f4n = sum(1 for sl in slots if isinstance(sl, dict)
                   and any(sl.get("coords") or [])
                   and self.REPEAT_FIRST_VER.get(self._slot_ver(key, sl)))
        self._status.set(f"🔄 {key} 설정 초기화 — {cnt}개 슬롯 {h}시간 {n}회 "
                         f"(라스타바드 {_f4n}개는 첫 회차만 "
                         f"{self.REPEAT_FIRST_VER.get('라스타바드', 4)}시간). "
                         f"반복은 [실행] 을 눌렀을 때 걸립니다")

    def _bulk_repeat_off(self, key):
        """이 던전의 ⏰ 반복을 전부 끈다."""
        slots = self.cfg.get(key) or []
        st = self._rep_state()
        cnt = 0
        for i, sl in enumerate(slots):
            if isinstance(sl, dict) and sl.get("repeat_h"):
                sl["repeat_h"] = 0
                cnt += 1
            st.pop(f"{key}|{i}", None)
        save_cfg(self.cfg)
        self._rep_write(st)
        self._sync_rep_cells(key)
        self._refresh_rep_btns()
        self._rlog(f"{key} 전체 일괄 — 반복 전부 끔 ({cnt}개 슬롯, 사용자)")
        self._status.set(f"⏰ {key} — 반복 전부 껐습니다 ({cnt}개 슬롯)")

    def _bulk_preset(self, key, pv, names):
        """고른 프리셋(물약 등)을 이 던전의 모든 슬롯에 적용한다."""
        try:
            pi = names.index(pv.get())
        except Exception:
            self._status.set("적용할 프리셋을 골라주세요"); return
        slots = self.cfg.get(key) or []
        cnt = 0
        for i, sl in enumerate(slots):
            if not isinstance(sl, dict) or not any(sl.get("coords") or []):
                continue
            try:
                self._apply_preset(key, i, pi)
                cnt += 1
            except Exception:
                pass
        save_cfg(self.cfg)
        try:
            self._match_now()
        except Exception:
            pass
        self._status.set(f"🧪 {key} — {cnt}개 슬롯 전부 '{names[pi]}' 로 바꿨습니다")

    def _rep_restart(self, key, idxs, user=False):
        """개별로 돌린 슬롯은 '지금부터' 2시간 N회를 다시 센다.

        (사용자가 직접 누른 실행만 해당 — 반복 관리가 돌린 것은 그대로 둔다)

        `user=True` = **사람이 [실행]을 눌렀다** → `_auto_run` 이 켜져 있어도 건다.
        2026-10-03 사용자: "실행을 시키면 반복을 돌려주라니까 안 해주네."
        기록을 보니 16슬롯 웨이브가 끝까지 돌았는데 반복을 건 줄이 **하나도 없었다** —
        어디서 조용히 빠져나갔는지조차 안 남아 있었다. **이제 항상 남긴다.**"""
        if getattr(self, "_no_rep", False):
            self._rlog(f"[반복] {key} — "
                       + ("물약·마을 재실행" if getattr(self, "_rerun", False)
                          else "예약 실행(--norep)")
                       + " 이라 ⏰ 를 **새로 걸지 않는다** (걸려 있던 예약은 그대로)")
            return
        if getattr(self, "_auto_run", False) and not user:
            self._rlog(f"[반복] {key} — 반복 관리가 돌린 실행이라 다시 걸지 않음")
            return
        if not idxs:
            self._rlog(f"[반복] {key} — 걸 슬롯이 없다 (좌표·방향이 있는 ON 슬롯 없음)")
            return
        try:
            import json as _j
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
            os.makedirs(d, exist_ok=True)
            f = os.path.join(d, "island_repeat.json")
            try:
                with open(f, encoding="utf-8") as fp:
                    st = _j.load(fp) or {}
            except Exception:
                st = {}
            now = time.time()
            done = []
            for i in idxs:
                slot = (self.cfg.get(key) or [])[i] if i < len(self.cfg.get(key) or []) else {}
                if key not in self.REPEAT_FIXED and not (slot.get("repeat_h") or 0):
                    continue                      # 반복을 안 켠 슬롯은 그대로
                # 🏴 **해적섬 프리셋은 ⏰ 를 걸지 않는다** (2026-11-07 사용자 지시:
                #    "시간이 남으면 해적섬만 따로 돌릴 거라서. 이건 **반복 없어 넣지 마**")
                #    🚫 클로드는 이 건너뛰기를 없애지 말 것.
                if self._slot_ver(key, slot) in REPEAT_NONE_VER:
                    try:
                        slot["repeat_h"] = 0
                    except Exception:
                        pass
                    st.pop(f"{key}|{i}", None)    # 전에 걸려 있던 예약도 지운다
                    self._rlog(f"[반복] 🏴 {key} #{i+1:02d} 는 **해적섬 프리셋**이라 "
                               f"⏰ 를 걸지 않는다 (시간 남을 때 손으로 돌리는 용도)")
                    continue
                h, n = self._rep_hn(key, slot)    # 고정 던전은 코드값(2시간 6회)
                st.pop("_off", None)      # 직접 실행했으니 '꺼둠' 표시 해제
                st[f"{key}|{i}"] = {"h": h, "left": max(0, n - 1), "run": 1,
                                    # 직접 실행은 항상 평소 주기(2시간)부터 — 사용자 지시
                                    # + 프리셋별 여유 (값은 REPEAT_EXTRA_MIN)
                                    "next": (now + h * 3600
                                             + self._rep_extra_sec(key, slot))}
                # ★ 설정에도 주기를 되살린다 — repeat_h 가 0이면 메인런처의 반복 관리자가
                #   방금 건 예약을 '꺼진 것'으로 보고 지운다 (2026-08-23)
                try:
                    slot["repeat_h"] = h
                    slot["repeat_n"] = n
                    md = st.get("_mode") or {}       # 표시도 '2h마다' 로
                    md[f"{key}|{i}"] = "h2"
                    st["_mode"] = md
                    fd = st.get("_first") or {}
                    fd[f"{key}|{i}"] = False
                    st["_first"] = fd
                except Exception:
                    pass
                done.append((i + 1, h, n))
            if not done:
                self._rlog(f"[반복] {key} — {sorted(x+1 for x in idxs)} 중 "
                           f"걸린 슬롯이 없다 (⏰ 를 켜지 않은 슬롯뿐)")
            if done:
                try:
                    save_cfg(self.cfg)          # repeat_h 되살린 것 저장
                except Exception:
                    pass
                tmp = f + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fp:
                    _j.dump(st, fp, ensure_ascii=False, indent=2)
                os.replace(tmp, f)
                try:
                    with open(os.path.join(d, "repeat_log.txt"), "a", encoding="utf-8") as fp:
                        for i, h, n in done:
                            fp.write(f"[{time.strftime('%m-%d %H:%M:%S')}] {key} #{i:02d} "
                                     f"개별 실행 — 1회차 (남은 {max(0,n-1)}회, "
                                     f"다음 {h}시간 뒤)\n")
                except Exception:
                    pass
        except Exception:
            pass

    def _rep_touch(self, key, si):
        """⏰ **그 슬롯이 방금 끝났으니** 다음 회차를 '끝난 지금' 기준으로 다시 잡는다.

        2026-10-17 사용자 지시로 **시작 기준 → 끝난 기준**으로 바꿨다:
        *"시작점이 전부 다르잖아. 그러면 **끝나는 거에 따라서 맞춰서** 해줘야지.
        예를 들어 5번을 돌리면 **5번이 끝날 시간에 맞춰** 5번을 돌려줘야지.
        던전 시간이 끝나기도 전에 다시 돌아버리고 끝에 3~8분이 계속 남아."*
        한 슬롯이 1~2분 걸리므로 시작 기준으로 잡으면 그만큼 일찍 돌았다.

        사용자(2026-10-17): *"2시간이 안 됐는데 왜 계속 다시 시작하는 거야?"*

        원인 — `_rep_restart` 는 **[실행]을 누른 그 순간** 16슬롯을 **한꺼번에**
        `now + 2시간 + 여유` 로 걸어둔다. 그런데 실제 클릭은 **웨이브로 퍼져서**
        30분 넘게 걸린다. 그래서 늦게 돈 슬롯일수록 다음 회차가 빨리 온다:
        ```
        04:13 [실행] → ⏰ 16슬롯 전부 06:18 로 예약
        #15 04:13 에 돔 → 06:18 = 2시간 05분  OK
        #12 04:45 에 돔 → 06:18 = **1시간 33분**  ← 32분이나 이르다
        ```
        → 그 슬롯의 **첫 클릭이 실제로 나갈 때** `next` 만 다시 잡는다.

        ⚠ **`next` 말고는 아무것도 건드리지 않는다** — `left`·`run`·`_mode`·
          `repeat_h` 는 그대로다. 회차를 더 주거나 빼지 않는다.
        ⚠ **예약이 없는 슬롯에는 아무 것도 만들지 않는다** — '⏰ 는 사용자가
          실행했을 때만 켜진다'(2026-08-23 절대 규칙)를 그대로 지킨다.
        ⚠ 뒤로만 민다 (`next` 를 늘리기만 한다) — 당기는 일은 없다."""
        try:
            import json as _j
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI")
            f = os.path.join(d, "island_repeat.json")
            with open(f, encoding="utf-8") as fp:
                st = _j.load(fp) or {}
            k = f"{key}|{si}"
            cur = st.get(k)
            if not isinstance(cur, dict):
                return                      # 예약이 없으면 만들지 않는다
            slots = self.cfg.get(key) or []
            slot = slots[si] if si < len(slots) else {}
            h = float(cur.get("h") or self._rep_hn(key, slot)[0] or 2)
            _vh = self._ver_h(key, slot)      # ⏰ 라바 4시간 · 악몽의섬(테베·아틀·티칼·해적섬) 2시간
            if _vh and _vh != h:
                self._rlog(f"[반복] {key} #{si+1:02d} 이번에 간 곳({self._slot_ver(key, slot)}) 간격 "
                           f"{h:g}시간 → **{_vh}시간** 으로 다음 회차를 잡는다")
                h = float(_vh)
                cur["h"] = _vh
            nxt = time.time() + h * 3600 + self._rep_extra_sec(key, slot)
            if nxt <= float(cur.get("next") or 0) + 30:
                return                      # 이미 그만큼 뒤면 그대로 둔다
            old = float(cur.get("next") or 0)
            cur["next"] = nxt
            st[k] = cur
            tmp = f + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                _j.dump(st, fp, ensure_ascii=False, indent=2)
            os.replace(tmp, f)
            self._rlog(f"[반복] {key} #{si+1:02d} 지금 돌기 시작 → 다음 회차를 "
                       f"{time.strftime('%H:%M', time.localtime(nxt))} 로 다시 잡음 "
                       f"(원래 {time.strftime('%H:%M', time.localtime(old))} · "
                       f"+{(nxt-old)/60:.0f}분, 웨이브로 늦게 돈 만큼)")
        except Exception:
            pass

    def _rep_touch_once(self, key, si):
        """한 실행 안에서 **슬롯마다 한 번만** `_rep_touch` 를 부른다.

        ⚠ **그 슬롯이 끝났을 때** 부른다 (시작할 때가 아니다 — 2026-10-17)."""
        s = getattr(self, "_rep_touched", None)
        if s is None:
            s = self._rep_touched = set()
        if si in s:
            return
        s.add(si)
        self._rep_touch(key, si)

    def _run_snapshot(self, key):
        """실행 직전 그 던전의 좌표를 따로 남겨둔다 —
        나중에 '마지막 실행 시점으로 되돌리기'를 정확히 할 수 있게.
        (LOCALAPPDATA / MoonAI / runsnap / 던전_시각.json — 던전마다 최근 10개 보관)"""
        try:
            import datetime as _dt, glob as _g
            slots = self.cfg.get(key)
            if not isinstance(slots, list) or not any(
                    any(s.get("coords") or []) for s in slots if isinstance(s, dict)):
                return                                   # 빈 좌표는 남기지 않는다
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI", "runsnap")
            os.makedirs(d, exist_ok=True)
            f = os.path.join(d, f"{key}_{_dt.datetime.now():%Y%m%d_%H%M%S}.json")
            tmp = f + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fp:
                json.dump({key: slots}, fp, ensure_ascii=False, indent=2)
            os.replace(tmp, f)
            old = sorted(_g.glob(os.path.join(d, f"{key}_*.json")))
            for x in old[:-10]:                          # 최근 10개만 보관
                try: os.remove(x)
                except Exception: pass
        except Exception:
            pass

    def _rep_file(self):
        return os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                            "island_repeat.json")

    def _rep_state(self):
        try:
            with open(self._rep_file(), encoding="utf-8") as f:
                return json.load(f) or {}
        except Exception:
            return {}

    def _rep_write(self, st):
        try:
            d = os.path.dirname(self._rep_file())
            os.makedirs(d, exist_ok=True)
            tmp = self._rep_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(st, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self._rep_file())
        except Exception:
            pass

    def _rep_toggle(self, key, idx):
        """⏰ 이 슬롯의 반복만 끈다. 이미 꺼져 있으면 지금부터 다시 시작."""
        st = self._rep_state()
        k = f"{key}|{idx}"
        if k in st:
            st.pop(k, None)
            self._rep_write(st)
            try:                                  # 설정의 ⏰도 함께 끈다
                self.cfg[key][idx]["repeat_h"] = 0
                save_cfg(self.cfg)
            except Exception:
                pass
            self._status.set(f"⏰ {key} #{idx+1:02d} 반복 껐습니다")
        else:
            slot = (self.cfg.get(key) or [])[idx]
            h, n = self._rep_hn(key, slot)           # 고정 던전은 코드값(2시간 6회)
            try:
                slot["repeat_h"] = h; slot["repeat_n"] = n
                save_cfg(self.cfg)
            except Exception:
                pass
            st.pop("_off", None)          # 사용자가 다시 켰으니 '꺼둠' 표시 해제
            st[k] = {"h": h, "left": n,
                     "next": (time.time()
                              + self._rep_first_h(key, h, idx) * 3600
                              + self._rep_extra_sec(
                                  key, (self.cfg.get(key) or [{}])[idx]
                                  if idx < len(self.cfg.get(key) or []) else {}))}
            self._rep_write(st)
            self._status.set(f"⏰ {key} #{idx+1:02d} 반복 다시 시작 — {h}시간 {n}회")
        self._refresh_rep_btns()

    def _refresh_rep_btns(self):
        """반복이 걸린 슬롯은 초록(남은 횟수), 아니면 회색."""
        st = self._rep_state()
        for key, btns in (getattr(self, "_rep_btns", None) or {}).items():
            for i, b in enumerate(btns):
                try:
                    if not b.winfo_exists():
                        continue
                    e = st.get(f"{key}|{i}")
                    if e:
                        b.config(text=str(int(e.get("left", 0))), bg="#1e8449")
                    else:
                        b.config(text="⏰", bg="#7f8c8d")
                except Exception:
                    pass

    def _rep_btn_tick(self):
        if not getattr(self, "_warm", False):               # ⚡ 숨어 있는 동안 쉰다
            self._refresh_rep_btns()
        self.after(20000, self._rep_btn_tick)

    def _run_no(self, key, idx):
        """이번이 몇 회차인지 (반복 예약이 없으면 1회차로 본다)."""
        e = (self._rep_state() or {}).get(f"{key}|{idx}")
        try:
            return int((e or {}).get("run") or 1)
        except Exception:
            return 1

    def _preset_index_of(self, key, name):
        """슬롯 이름과 같은 프리셋 번호 (없으면 None)."""
        nm = str(name or "").strip()
        for pi in range(len(self._presets(key))):
            if self._preset_full(key, pi) == nm:
                return pi
        return None

    def _swap_if_due(self, key, idxs):
        """정해둔 회차가 되면 그 슬롯의 물약(프리셋)을 바꾸고,
        새 사이클(1회차)에는 원래 물약으로 되돌린다."""
        for i in idxs:
            try:
                slot = (self.cfg.get(key) or [])[i]
            except Exception:
                continue
            at = slot.get("sw_at")
            pi = slot.get("sw_p")
            if not at or pi is None:
                continue
            run = self._run_no(key, i)
            if run == int(at):
                base = slot.get("sw_base")
                if base is None:              # 바꾸기 전 물약을 기억해둔다 (되돌리기용)
                    base = self._preset_index_of(key, slot.get("name"))
                    if base is not None:
                        slot["sw_base"] = base
                self._apply_preset(key, i, int(pi))
                self._status.set(f"🧪 #{i+1:02d} {run}회차 — 물약을 "
                                 f"{self._preset_short(key, int(pi))} 로 바꿈")
            elif run <= 1 and slot.get("sw_base") is not None:
                self._apply_preset(key, i, int(slot["sw_base"]))
                self._status.set(f"🧪 #{i+1:02d} 1회차 — 물약을 원래대로 되돌림")
        try:
            save_cfg(self.cfg)
        except Exception:
            pass

    def _test_sel(self, key, sel):
        """고른 슬롯들을 웨이브(번갈아)로 한 번에 — 반복 차례가 여러 개일 때 쓴다."""
        self._slot_running = True
        # (2026-08-09) 최소화하지 않는다 — 메인런처와 함께 '맨 뒤'로만 보낸다
        self._send_behind_main()
        self._minimize_claude()
        self._run_snapshot(key)                # 실행 직전 좌표를 남겨둔다
        self._rep_restart(key, list(sel), user=True)   # 사람이 누른 실행
        self._swap_if_due(key, list(sel))      # 정해둔 회차면 물약(프리셋) 교체
        threading.Thread(target=self._run, args=(key,),
                         kwargs={"sel_list": list(sel)}, daemon=True).start()

    def _test(self, key, idx):
        self._slot_running = True          # 스레드가 뜨기 전에 먼저 잠가 중복 실행 차단
        # (2026-08-09) 최소화하지 않는다 — 이 창도 메인런처도 '맨 뒤'로만 보낸다
        self._send_behind_main()
        self._minimize_claude()
        self._run_snapshot(key)                # 실행 직전 좌표를 남겨둔다
        self._rep_restart(key, [idx], user=True)       # 사람이 누른 실행
        self._swap_if_due(key, [idx])          # 정해둔 회차면 물약(프리셋) 교체
        threading.Thread(target=self._run, args=(key, idx), daemon=True).start()

    def _send_behind_main(self):
        """창을 맨 뒤로. 실행만 하러 켜진 경우(--run)에는 창 자체가 없으므로 아무것도 안 한다.
        (2026-08-24 — 띄웠다 내리는 순간 부하가 걸려 렉이 생겨서 아예 안 띄운다)"""
        try:
            if self.state() == "withdrawn":
                return
        except Exception:
            pass
        try:
            import win32gui, win32con
            main  = win32gui.FindWindow(None, "리니지M 자동 실행")
            flags = (win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
            if main:
                # 메인런처를 먼저 맨 뒤로 (이 창 처리가 실패해도 메인은 확실히 내려간다)
                win32gui.SetWindowPos(main, win32con.HWND_BOTTOM, 0, 0, 0, 0, flags)
            self.update_idletasks()
            me = self.winfo_id()
            try:
                me = win32gui.GetParent(me) or me      # 실제 최상위 창 핸들
            except Exception:
                pass
            if main:
                # 메인런처 바로 위(앞)에 이 창을 놓는다
                win32gui.SetWindowPos(me, main, 0, 0, 0, 0, flags)
            else:
                win32gui.SetWindowPos(me, win32con.HWND_BOTTOM, 0, 0, 0, 0, flags)
        except Exception:
            pass

    def _idle_back_tick(self):
        """3분 넘게 조작이 없으면 스스로 메인런처 앞(=클라 뒤)으로 물러난다."""
        try:
            if (not getattr(self, "_slot_running", False)
                    and time.time() - getattr(self, "_last_active", 0) > 180
                    and self.state() == "normal"):
                self._send_behind_main()
        except Exception:
            pass
        self.after(30000, self._idle_back_tick)

    def _start(self, key):
        self._run_snapshot(key)      # 실행 직전 좌표를 남겨둔다 (되돌리기용)
        # +로 고른 슬롯이 있으면 그것만 누른 순서대로, 없으면 전체 실행
        sel = list(self._sel_order.get(key, []))
        self._stop_flag  = False
        self._active_key = key
        for k, btn in self._stop_btns.items():
            btn.config(state="normal" if k == key else "disabled")
        # ⏰ **[실행]을 누르면 반복도 같이 건다** (2026-10-03 사용자 지시:
        #    "그냥 내가 실행 누르면 반복도 같이 해줘. 이거 영 말을 안 듣네")
        #    예전에는 슬롯별 🧪 버튼(`_test`/`_test_sel`)만 `_rep_restart` 를 불러서,
        #    [실행]으로 돌리면 반복이 안 걸렸다. **이 줄을 빼지 말 것.**
        #    돌릴 슬롯을 고르는 규칙은 아래 `_run` 의 `targets` 와 같게 맞춘다.
        try:
            if sel:
                _tg = [i for i in sel
                       if i < len(self.cfg.get(key) or [])
                       and (self.cfg[key][i] or {}).get("enabled", True)]
            else:
                _tg = [i for i, _s in enumerate(self.cfg.get(key) or [])
                       if isinstance(_s, dict) and _s.get("enabled", True)
                       and (any(c for c in (_s.get("coords") or []))
                            or any(_s.get("dirs") or []))]
            self._rlog(f"[반복] {key} [실행] 누름 — 걸 슬롯 "
                       f"{sorted(x+1 for x in _tg)}")
            if _tg:
                self._rep_restart(key, _tg, user=True)   # 사람이 누른 실행
                self._swap_if_due(key, _tg)   # 정해둔 회차면 물약(프리셋) 교체
        except Exception as _e:
            self._rlog(f"[반복] 실행과 함께 걸기 실패: {_e}")
        # 창은 켜두되 '메인런처 바로 앞(클라 뒤)'으로 물러난다 (최소화 안 함)
        self._send_behind_main()
        self._minimize_claude()
        threading.Thread(target=self._run, args=(key,),
                         kwargs={"sel_list": sel or None}, daemon=True).start()

    # ── + 선택: 누르면 담기(누른 순서 번호 표시), 다시 누르면 빼기 ──
    def _toggle_sel(self, key, idx):
        sel = self._sel_order.setdefault(key, [])
        if idx in sel:
            sel.remove(idx)
        else:
            sel.append(idx)
        self._refresh_sel(key)
        n = len(sel)
        self._status.set(f"＋ {n}개 선택됨 — 실행 누르면 순서대로 실행" if n else "＋ 선택 없음 — 실행 누르면 전체 실행")

    def _refresh_sel(self, key):
        sel = self._sel_order.get(key, [])
        for i, b in enumerate(self._plus_btns.get(key, [])):
            try:
                if i in sel:
                    b.config(text=str(sel.index(i) + 1), bg="#e67e22", fg="white")
                else:
                    b.config(text="+", bg="#dfe3e6", fg="#e67e22")
            except Exception:
                pass

    def _focus_client_for_slot(self, si):
        """슬롯 번호(화면 배치 01~16 열우선)의 클라 창을 포커스 — 키 입력이 게임으로 가게."""
        try:
            import win32gui, ctypes
            wins = []
            def cb(h, _):
                if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h):
                    t = win32gui.GetWindowText(h)
                    if t.startswith("리니지M l"):
                        l, tp, r, b = win32gui.GetWindowRect(h)
                        if r - l > 100 and b - tp > 100:
                            wins.append((h, l, tp))
                return True
            win32gui.EnumWindows(cb, None)
            # 🪟 자료가 (창핸들, x, y) 라 xi=1 · yi=2
            _od = grid16(wins, 1, 2)
            if not _od:
                return False
            hs = [w[0] for w in _od]
            if si >= len(hs):
                return False
            u = ctypes.windll.user32
            u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0)   # ALT 탭핑
            win32gui.SetForegroundWindow(hs[si])
            time.sleep(0.3)
            return True
        except Exception:
            return False

    # ── 녹화/재생 (⏺) — 사용자의 마우스·방향키 입력을 그대로 담았다가 재생 ──
    def _start_record(self, key, idx, ci, sink=None):
        """⏺ 버튼: 3초 뒤부터 마우스(클릭·드래그)와 방향키를 녹화, ESC로 종료.
        녹화 중에는 화면 상단에 빨간 표시줄이 떠서 상태를 보여준다."""
        # 항상 위 녹화 표시줄 — 창을 숨겨도 이건 보임
        ind = tk.Toplevel(self)
        ind.overrideredirect(True)
        ind.attributes("-topmost", True)
        sw = self.winfo_screenwidth()
        ind.geometry(f"440x44+{(sw - 440) // 2}+8")
        ind.configure(bg="#7b241c")
        iv = tk.StringVar(value="⏺ 3초 후 녹화 시작...")
        tk.Label(ind, textvariable=iv, bg="#7b241c", fg="white",
                 font=("맑은 고딕", 12, "bold")).pack(expand=True, fill="both")

        def set_iv(t):
            try:
                self.after(0, iv.set, t)
            except Exception:
                pass

        def close_ind():
            try:
                self.after(0, ind.destroy)
            except Exception:
                pass

        def rec():
            import ctypes
            from ctypes import wintypes
            u = ctypes.windll.user32
            for n in (3, 2, 1):
                set_iv(f"⏺ {n}초 후 녹화 시작 — 준비하세요")
                time.sleep(1)
            set_iv("🔴 녹화 중! (최대 5분) 마우스 클릭·드래그, WASD·방향키 기록 — ESC로 종료")
            events = []
            t0 = time.time()
            # 기록 대상 키: 방향키 + WASD (이 게임 이동키)
            ARROWS = {0x25: 1, 0x26: 1, 0x27: 1, 0x28: 1,
                      0x57: 1, 0x41: 1, 0x53: 1, 0x44: 1}
            prev_btn = False
            prev_keys = {vk: False for vk in ARROWS}
            last_mm = 0.0
            pt = wintypes.POINT()
            while time.time() - t0 < 300:   # 최대 5분 (예전 60초 → 연장)
                if u.GetAsyncKeyState(0x1B) & 0x8000:   # ESC
                    break
                t = round(time.time() - t0, 3)
                u.GetCursorPos(ctypes.byref(pt))
                btn = bool(u.GetAsyncKeyState(0x01) & 0x8000)
                if btn != prev_btn:
                    events.append([t, "md" if btn else "mu", pt.x, pt.y])
                    prev_btn = btn
                elif btn and t - last_mm >= 0.03:
                    events.append([t, "mm", pt.x, pt.y]); last_mm = t
                for vk in ARROWS:
                    k = bool(u.GetAsyncKeyState(vk) & 0x8000)
                    if k != prev_keys[vk]:
                        events.append([t, "kd" if k else "ku", vk])
                        prev_keys[vk] = k
                time.sleep(0.01)
            # 안 떼고 끝난 입력 정리
            tend = round(time.time() - t0, 3)
            if prev_btn:
                u.GetCursorPos(ctypes.byref(pt))
                events.append([tend, "mu", pt.x, pt.y])
            for vk, on in prev_keys.items():
                if on:
                    events.append([tend, "ku", vk])
            close_ind()
            if not events:
                # 빈 녹화는 저장하지 않음 — 헷갈림 방지
                self.after(0, self.deiconify)
                self._status.set("⚠ 녹화된 동작이 없어 저장 안 함 — 녹화 중에 마우스 클릭·드래그나 방향키를 써야 기록됩니다")
                return
            if sink is not None:          # 프리셋 칸에 담기 (슬롯은 건드리지 않음)
                self.after(0, self.deiconify)
                self.after(0, lambda e=events: sink(e))
                return
            slot = self.cfg[key][idx]
            recs = slot.get("recs") or {}
            recs[str(ci)] = events
            slot["recs"] = recs
            save_cfg(self.cfg)
            dur = events[-1][0] if events else 0
            def _upd():
                self.deiconify()
                pop = getattr(self, "_pop", {}) or {}
                if pop.get("key") == key and pop.get("slot") == idx:
                    btns = pop.get("rec_btns") or []
                    if ci < len(btns):
                        try:
                            btns[ci].config(text="●", bg="#c0392b")
                        except Exception:
                            pass
            self.after(0, _upd)
            self._status.set(f"✔ 녹화 저장 ({dur:.1f}초, 동작 {len(events)}개) — 실행 때 이 자리에서 재생됩니다")
        self.withdraw()
        threading.Thread(target=rec, daemon=True).start()

    def _focus_client(self, si, coord=None):
        """그 슬롯의 리니지M 창을 앞으로 가져온다.
        커서 없는 클릭(메시지 전달)은 창을 활성화하지 않아서, 그대로 녹화를 재생하면
        WASD·방향키가 엉뚱한 창으로 간다 → 재생 직전에 이 창을 활성화한다."""
        try:
            import win32gui, win32process, ctypes
            wins = []
            def cb(h, _):
                if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h):
                    t = win32gui.GetWindowText(h)
                    if t.startswith("리니지M l"):
                        l, tp, r, b = win32gui.GetWindowRect(h)
                        if r - l > 100 and b - tp > 100:
                            wins.append((l, tp, r, b, h))
                return True
            win32gui.EnumWindows(cb, None)
            hwnd = None
            # 🪟 16개를 넘어도 격자 16개만 (클릭마다 쓰이는 길이라 특히 중요 —
            #    여기서 실패하면 창을 안 올린 채 눌러 첫 클릭이 통째로 씹힌다)
            order = grid16(wins, 0, 1)
            if order and 0 <= si < 16:
                hwnd = order[si][4]
                # 🚨 **슬롯 번호로 고른 창과 좌표가 가리키는 창이 같은가** (2026-11-03)
                #    사용자 신고: *"섬/던전 실행기에 실행 누르면 **다른 곳으로 가는**
                #    문제점이 좀 있는 것 같다."* 이 둘이 다르면 **그 창을 앞으로
                #    올려놓고 다른 클라를 누르는 것**이라 정확히 그 증상이 된다
                #    (좌표를 다른 컴퓨터 배치에서 찍었거나 클라 순서가 바뀐 경우).
                #    슬롯이 바뀔 때 **한 번만** 본다 — 비용은 WindowFromPoint 1회.
                #    🚫 클로드는 이 검사를 지우지 말 것 — 이것 말고는 짚을 길이 없다.
                try:
                    if coord and getattr(self, "_focus_chk", None) != si:
                        self._focus_chk = si
                        _l, _t, _r, _b = win32gui.GetWindowRect(hwnd)
                        _cx, _cy = int(coord[0]), int(coord[1])
                        if not (_l <= _cx < _r and _t <= _cy < _b):
                            _h3 = win32gui.WindowFromPoint((_cx, _cy))
                            _u3 = ctypes.windll.user32
                            _u3.GetAncestor.restype = ctypes.c_void_p
                            _u3.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                            _r3 = _u3.GetAncestor(ctypes.c_void_p(_h3), 2)
                            _nm = win32gui.GetWindowText(int(_r3)) if _r3 else "?"
                            self._rlog(
                                f"⚠ #{si+1:02d} 좌표가 **다른 창**을 가리킨다 — "
                                f"슬롯 창 [{win32gui.GetWindowText(hwnd)}] "
                                f"({_l},{_t})~({_r},{_b}) 인데 "
                                f"좌표 ({_cx},{_cy}) 는 [{_nm}] 안이다 "
                                f"→ 그 슬롯 좌표를 다시 찍어주세요")
                except Exception:
                    pass
            if hwnd is None and coord:            # 슬롯 감지 실패 → 좌표로 찾는다
                h2 = win32gui.WindowFromPoint((int(coord[0]), int(coord[1])))
                u = ctypes.windll.user32
                u.GetAncestor.restype = ctypes.c_void_p
                u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                r2 = u.GetAncestor(ctypes.c_void_p(h2), 2)
                hwnd = int(r2) if r2 else None
            if not hwnd or win32gui.GetForegroundWindow() == hwnd:
                return bool(hwnd)
            try:                                  # 다른 스레드 창은 입력 큐를 붙였다 뗀다
                cur = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[0]
                tgt = win32process.GetWindowThreadProcessId(hwnd)[0]
                ctypes.windll.user32.AttachThreadInput(cur, tgt, True)
                try:
                    win32gui.SetForegroundWindow(hwnd)
                finally:
                    ctypes.windll.user32.AttachThreadInput(cur, tgt, False)
            except Exception:
                pass
            if win32gui.GetForegroundWindow() != hwnd:
                try:                              # 윈도우가 막으면 ALT 한 번으로 잠금 해제
                    ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
                    ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass
            time.sleep(0.25)
            return win32gui.GetForegroundWindow() == hwnd
        except Exception:
            return False

    def _rec_frame(self, anchor):
        """🧭 그 클라의 (미니맵 조각, HP 막대 빨간 점 수) — 못 찍으면 None."""
        try:
            import numpy as np
            got = grab_window(anchor)
            if not got:
                return None
            big = got[0]
            h, w = big.shape[0], big.shape[1]
            b = REC_SETTLE_BOX
            mini = big[int(h * b[1]):int(h * b[3]), int(w * b[0]):int(w * b[2])].astype("int16")
            hb = REC_HUD_BOX
            r = big[int(h * hb[1]):int(h * hb[3]), int(w * hb[0]):int(w * hb[2])].astype("int16")
            red = int(((r[:, :, 2] > 150) & (r[:, :, 1] < 80) & (r[:, :, 0] < 80)).sum())
            return mini, red
        except Exception:
            return None

    @staticmethod
    def _rec_diff(a, b):
        try:
            import numpy as np
            if a is None or b is None or a.shape != b.shape:
                return 999.0
            return float(np.abs(a - b).mean())
        except Exception:
            return 999.0

    def _rec_here(self, key, si, slot, j, rec):
        """🩹 이 칸의 녹화가 **다른 클라 좌표**면 이 클라로 옮긴다 → 틀 녹화.

        라스타바드 슬롯의 칸26~35 만 본다. 첫 마우스 좌표가 이 슬롯 클라 창 안이면
        그대로다. **다른 클라 창 안**이면 그 차이만큼 옮기고, 슬롯에도 고쳐 적는다.
        🚫 클라 16개를 못 찾거나 어느 클라 것도 아니면 건드리지 않는다."""
        try:
            if not rec or key != RASTA_KEY:
                return rec
            if not (RASTA_RANGE[0] <= j + 1 <= RASTA_RANGE[1]):
                return rec
            if self._slot_ver(key, slot) != "라스타바드":
                return rec
            rects = self._client_rects_by_slot()
            if not rects or not (0 <= si < len(rects)):
                return rec
            fixed = self._rec_to_slot(rec, rects, si, si)
            if [list(e) for e in fixed] == [list(e) for e in rec]:
                return rec
            _m0 = next((e for e in rec if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm")), None)
            _m1 = next((e for e in fixed if len(e) >= 4 and str(e[1]) in ("md", "mu", "mm")), None)
            self._rlog(f"[녹화] 🩹 {key} #{si+1:02d} {j+1}번 녹화가 **다른 클라 좌표**였다 "
                       f"({_m0[2]},{_m0[3]}) → 이 클라로 옮겨서 튼다 ({_m1[2]},{_m1[3]})")
            try:
                slot.setdefault("recs", {})[str(j)] = fixed
                save_cfg(self.cfg)
            except Exception:
                pass
            return fixed
        except Exception:
            return rec

    def _rec_settle_anchor(self, key, slot, j):
        """🧭 이 칸의 녹화는 '도착을 보고 방향키' 로 트나 → 볼 자리(anchor) 또는 None.

        라스타바드 슬롯의 칸26~35 녹화만. 그 밖은 None = 예전 그대로 튼다."""
        try:
            if not REC_SETTLE_ON or key != RASTA_KEY:
                return None
            if not (RASTA_RANGE[0] <= j + 1 <= RASTA_RANGE[1]):
                return None
            if self._slot_ver(key, slot) != "라스타바드":
                return None
            return self._slot_anchor(slot)
        except Exception:
            return None

    def _rec_settle(self, anchor, f0, name, left):
        """🧭 [확인] 클릭 뒤 **도착해서 멈춘 것**을 본다 → 방향키를 더 늦출 초(0 이상).

        f0 = 클릭 **전** 화면 (미니맵, 빨간 점). left = 원래 녹화대로면 첫 키까지 남은 초.
        ① HUD 가 보이는 화면을 기준으로 잡는다 (확인창이 떠 있으면 화면이 어둡다 —
           창이 닫힌 것을 '자리가 바뀌었다' 로 보면 안 된다)
        ② 미니맵이 그 기준과 달라지기를 기다린다 (= 도착) — 안 바뀌면 그대로 진행
        ③ HUD 가 보이고 연속 두 장이 같으면 멈춘 것 → 한 박자 쉬고 방향키
        🚫 모르면(못 찍음·시간 초과) **막지 않고** 진행한다 — 예전보다 나빠지지 않는다."""
        t_s = time.time()
        ref = None            # 기준 미니맵 (HUD 가 보이는, 아직 옛 자리)
        loading = False       # HUD 가 사라진 화면(로딩)을 봤나
        changed = False
        t_ref = None
        prev = None
        same = 0
        why = "시간 초과"
        try:
            m0, r0 = (f0 if f0 else (None, 0))
            if m0 is not None and r0 >= REC_HUD_RED:
                ref = m0; t_ref = t_s                 # 클릭 전부터 HUD 가 보였다
            while time.time() - t_s < REC_SETTLE_MAX and not self._stop_flag:
                f = self._rec_frame(anchor)
                if not f:
                    time.sleep(random.uniform(*REC_SETTLE_POLL)); continue
                mini, red = f
                hud = red >= REC_HUD_RED
                if not changed:
                    if not hud:
                        #   확인창(어두운 옛 화면)과 다르면 로딩 화면이다
                        if m0 is not None and self._rec_diff(mini, m0) > REC_SETTLE_DIFF:
                            loading = True
                    elif ref is None:
                        if loading:
                            changed = True            # 로딩을 지나 HUD 가 돌아왔다 = 도착
                        else:
                            ref = mini; t_ref = time.time()
                    elif loading or self._rec_diff(mini, ref) > REC_SETTLE_DIFF:
                        changed = True
                    elif time.time() - t_ref > REC_SETTLE_CHANGE:
                        why = "자리가 안 바뀌었다"
                        break
                    if changed:
                        prev = mini; same = 0
                elif hud:
                    if self._rec_diff(mini, prev) < REC_SETTLE_SAME:
                        same += 1
                        if same >= 2:
                            why = "도착"
                            break
                    else:
                        same = 0
                    prev = mini
                time.sleep(random.uniform(*REC_SETTLE_POLL))
            if changed:
                time.sleep(random.uniform(*REC_SETTLE_AFTER))
        except Exception as e:
            why = f"오류 {type(e).__name__}"
        spent = time.time() - t_s
        extra = max(0.0, spent - max(0.0, left))
        try:
            self._rlog(f"[녹화] 🧭 [{name}] 클릭 뒤 {spent:.1f}초 봤다 — {why}"
                       + (" (로딩 화면을 지났다)" if loading else "")
                       + f" → 방향키를 {extra:.1f}초 늦춘다")
        except Exception:
            pass
        return extra

    def _play_events(self, events, name, settle=None):
        """녹화 재생 — 저장된 타이밍 그대로 마우스/이동키(WASD·방향키) 입력.

        `settle`(볼 자리)을 주면, '마우스 클릭 → 방향키' 로 이어지는 녹화에서
        **첫 방향키 앞에서 도착한 것을 본다** (`_rec_settle`). 키 사이 간격은 그대로다."""
        SCAN = {0x26: 0x48, 0x28: 0x50, 0x25: 0x4B, 0x27: 0x4D,
                0x57: 0x11, 0x41: 0x1E, 0x53: 0x1F, 0x44: 0x20}
        self._status.set(f"▶ [{name}] 녹화 재생 중... ({(events[-1][0] if events else 0):.1f}초)")
        _hold_i, _f0 = -1, None
        if settle:
            try:
                _ki = next((i for i, e in enumerate(events) if e[1] == "kd"), -1)
                if _ki > 0 and any(e[1] in ("md", "mu") for e in events[:_ki]):
                    _f0 = self._rec_frame(settle)
                    if _f0:
                        _hold_i = _ki
            except Exception:
                _hold_i = -1
        t0 = time.time()
        held = set()
        try:
            for _ei, ev in enumerate(events):
                if self._stop_flag: break
                if _ei == _hold_i:
                    t0 += self._rec_settle(settle, _f0, name, ev[0] - (time.time() - t0))
                while time.time() - t0 < ev[0]:
                    if self._stop_flag: break
                    time.sleep(0.005)
                typ = ev[1]
                if typ == "mm":
                    pyautogui.moveTo(ev[2], ev[3])
                elif typ == "md":
                    pyautogui.mouseDown(ev[2], ev[3])
                elif typ == "mu":
                    pyautogui.mouseUp(ev[2], ev[3])
                elif typ == "kd":
                    _send_scan_key([SCAN[ev[2]]], True); held.add(ev[2])
                elif typ == "ku":
                    _send_scan_key([SCAN[ev[2]]], False); held.discard(ev[2])
        finally:
            for vk in list(held):                       # 중단 시 눌린 키 해제
                _send_scan_key([SCAN[vk]], False)
        time.sleep(0.15)

    # -- 라스타바드: 버전 고르기 / 칸별 설정 창 --------------------------
    def _reopen_preset_win(self, key):
        """그림을 자르거나 지운 뒤 **프리셋 편집창으로 돌아간다**.

        편집 중이던 프리셋 번호(_pw['pi'])와 고치던 내용(items)을 잃지 않으려고,
        창이 살아 있으면 **다시 띄우지 않고 칸 표시만** 새로 그린다."""
        w = getattr(self, "_preset_win", None)
        try:
            if w and w.winfo_exists():
                w.deiconify(); w.lift()
                self._preset_refresh_cells()
                return
        except Exception:
            pass
        self._open_preset_win(key)

    def _rasta_grab(self, key, j):
        """그 칸의 그림을 드래그해 등록한다."""
        self._rasta_target = (key, j)
        try:
            if getattr(self, "_rasta_win", None) is not None:
                self._rasta_win.withdraw()
        except Exception:
            pass
        self.withdraw()
        self._status.set(f"{j+1}번 칸 - 그 화면에만 있는 것을 작게 드래그하세요")
        self.after(250, lambda: RastaGrabOverlay(
            self, self._on_rasta_img, f"{j+1}번 칸 그림"))

    def _on_rasta_img(self, x, y, w, h):
        self.deiconify()
        key, j = getattr(self, "_rasta_target", (RASTA_KEY, 0))
        self._rlog(f"[라스타] 🖼 {j+1}번 드래그 끝 — 받은 값 "
                   f"({x},{y}) {w}x{h}")
        if w < 5 or h < 5:
            self._status.set("너무 작습니다 - 다시 드래그해주세요")
            self._reopen_preset_win(key); return
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab(bbox=(x, y, x + w, y + h),
                                all_screens=True).convert("RGB")
            os.makedirs(IMG_DIR, exist_ok=True)
            im.save(rasta_img_path(j))
            # 단색(무늬 없음)은 **어디서나 1.00** 이 나온다 -> 저장을 거부한다
            # (2026-09-16 층그림 사고와 같은 뿌리)
            import cv2, numpy as np
            chk = cv2.imdecode(np.fromfile(rasta_img_path(j), np.uint8),
                               cv2.IMREAD_COLOR)
            if chk is None or float(chk.std()) < 3.0:
                try: os.remove(rasta_img_path(j))
                except Exception: pass
                self._status.set("무늬가 없는 자리를 잘랐습니다 (저장 안 함) - "
                                 "글자/아이콘이 들어가게 다시 드래그해주세요")
                self._reopen_preset_win(key); return
            self._status.set(f"{j+1}번 칸 그림 저장 ({w}x{h})")
            self._rlog(f"[라스타] {j+1}번 칸 그림 등록 {w}x{h}")
        except Exception as e:
            self._status.set(f"저장 실패: {e}")
        self._reopen_preset_win(key)

    def _rasta_del(self, key, j):
        """오른쪽 클릭 = 그 칸 그림 지우기."""
        try:
            if os.path.exists(rasta_img_path(j)):
                os.remove(rasta_img_path(j))
                self._status.set(f"{j+1}번 칸 그림을 지웠습니다")
                self._rlog(f"[라스타] {j+1}번 칸 그림 삭제")
            else:
                self._status.set(f"{j+1}번 칸에 그림이 없습니다")
        except Exception as e:
            self._status.set(f"지우기 실패: {e}")
        self._reopen_preset_win(key)

    def _rasta_do(self, key, j, si, slot, coords, name, lbl):
        """🗡 라스타바드 — 이 칸을 **그림으로** 처리한다. 돌려주는 값: 계속해도 되나.

        · `img`  = 그림을 찾아 **그 자리를 누른다** (던전 그림 둘 중 하나 고르기).
          고르는 방법은 `pick` — 사용자 선택대로 기본이 **맨 위**다 (맨왼쪽/점수1등도 가능).
        · `see`  = 그림이 **보이는지만** 확인한다 (누르지 않는다).

        🚫 **그림을 못 보면 `False` 를 돌려 그 슬롯을 중단한다** — 다음 칸을 누르지
           않는다. 용던고고에서 검증된 규칙 그대로다 (2026-08-28 절대 규칙:
           "확인창이 안 뜨면 다음 좌표를 절대 누르지 않는다"). 다른 슬롯은 계속 돈다.

        어느 클라인지는 **그 슬롯에 등록된 첫 좌표**로 안다 (용던고고의 `slot_anchor` 와
        같은 방식) — 그림 자리에는 좌표를 등록하지 않아도 된다."""
        st = ((slot.get("rasta") or {}).get(str(j)) or {})
        mode = cell_mode(key, slot, j) or ""
        pick = st.get("pick") or "top"
        if mode == CARD_MODE:
            return self._card_do(key, j, si, slot, coords, name, lbl)
        # 🗡 '첫 포털만' 버전 — 이 칸의 👁 는 **지하 결투장** 을 본다 (그림 번호만 바꾼다)
        ij = j
        _short = rasta_short(key, slot, j) == "see"
        if _short:
            mode = RASTA_SEE
            ij = RASTA_DUEL_IMG - 1
        _nudged = 0
        anchor = coords[j] if (j < len(coords) and coords[j]) else None
        if not anchor:                       # 그 칸에 좌표가 없으면 슬롯의 첫 좌표로
            anchor = next((c for c in coords if c), None)
        if not anchor:
            self._status.set(f"🗡 [{name}] {lbl} — 이 슬롯에 좌표가 하나도 없어 "
                             f"어느 클라인지 알 수 없습니다")
            self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 좌표 없음 → 중단")
            return False
        if not os.path.exists(rasta_img_path(ij)):
            self._status.set(f"🗡 [{name}] {lbl} — 그림이 등록되지 않았습니다")
            self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 그림 없음 "
                       f"({os.path.basename(rasta_img_path(ij))}) → 중단")
            return False
        best = -1.0
        if j == RASTA_TP_J and mode != RASTA_SEE:
            try:
                if self._rasta_tp_fix(key, si, anchor):   # 🗡🌀 중앙 광장에 못 갔으면 마저 (2026-12-12)
                    self._rasta_rewalk(key, si, j, slot, anchor, name)   # 그리고 27번 걸음도 (2026-12-26)
            except Exception:
                pass
        _t_see = time.time()
        t = 0
        while True:
            if self._stop_flag:
                return False
            _pr = rasta_pair(j) if mode != RASTA_SEE else None
            _pw = u""
            if _pr:
                #   🗡 똑같은 포털 둘 — 짝의 위치로 **위쪽**을 가린다 (못 가리면 누르지 않는다)
                x, y, v, _pw = rasta_find_pair(j, anchor, _pr)
            else:
                x, y, v = rasta_find(ij, anchor, pick=pick)
            best = max(best, v)
            if x is not None:
                if mode == RASTA_SEE:
                    self._status.set(f"🗡 [{name}] {lbl} 확인됨 (일치도 {v:.2f}) "
                                     f"— 누르지 않고 통과")
                    self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) "
                               f"확인만 — 보임 {v:.2f} "
                               f"({time.time() - _t_see:.0f}초 기다림)"
                               + (" · 🗡 첫 포털 버전 — **지하 결투장** 도착" if _short else ""))
                    return True
                # 그 클라를 먼저 앞으로 — 비활성 창의 첫 클릭은 '창 띄우기'로만
                # 먹히고 사라진다 (2026-08-24 교훈)
                try:
                    self._focus_client(si, (x, y))
                    time.sleep(random.uniform(0.25, 0.45))
                except Exception:
                    pass
                self._last_focus = si
                # 📍 '그림에서 떨어진 자리' 가 정해져 있으면 거기를 누른다.
                #    글자로 찾고(글자는 서로 다르다) 그 옆/위의 **네모**를 누르는 데 쓴다 —
                #    똑같이 생긴 큐브가 둘 떠 있어도 틀린 것을 누르지 않는다 (2026-10-03).
                _off = st.get("off") or [0, 0]
                _cx, _cy = int(x) + int(_off[0]), int(y) + int(_off[1])
                #   🗂 누르기 **직전** 화면 — 노랑 = 찾은 그림 · 빨강 = 누를 자리
                self._rasta_shot(anchor, si, j, "hit",
                                 [((x, y), (0, 255, 255)), ((_cx, _cy), (0, 0, 255))])
                self._status.set(f"🗡 [{name}] {lbl} 그림 찾음 ({pick}) "
                                 f"일치도 {v:.2f} → 누름"
                                 + (f" (그림에서 {_off[0]:+d},{_off[1]:+d})"
                                    if any(_off) else ""))
                click_at(_cx, _cy)
                self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) "
                           f"그림 눌렀다 ({pick} · {v:.2f}) 그림자리 ({x},{y})"
                           + (f" → 누른자리 ({_cx},{_cy}) 떨어짐 "
                              f"{_off[0]:+d},{_off[1]:+d}" if any(_off) else "")
                           + (f" · 🗡 {_pw}" if _pw else ""))
                time.sleep(random.uniform(*RASTA_AFTER))
                # 🚶 멀면 걸어간 뒤에 확인창이 뜬다 → **뜰 때까지 기다리고, 안 뜨면 다시 누른다**
                _nx_mode = cell_mode(key, slot, j + 1)
                if (rasta_next_wait(j) and os.path.exists(rasta_img_path(j + 1))
                        and _nx_mode in (RASTA_CLICK, RASTA_SEE)
                        and not rasta_short(key, slot, j + 1)):
                    _nc = 1
                    _t_nx = time.time()
                    _re_ng = 0                       # 👥 가려서 걸어간 횟수
                    _walked = False                  # 👥🚶 방향키로 걸어 들어가 봤나
                    _ng_nx = rasta_nudge(j)
                    while not self._stop_flag:
                        _seen_nx = False
                        _t_w = time.time()
                        _w_max = random.uniform(*(RASTA_NEXT_WAIT_SEE if _nx_mode == RASTA_SEE
                                                  else RASTA_NEXT_WAIT))
                        while time.time() - _t_w < _w_max and not self._stop_flag:
                            _nx, _ny, _nv = rasta_find(j + 1, anchor)
                            if _nx is not None:
                                _seen_nx = True
                                break
                            time.sleep(random.uniform(*RASTA_NEXT_POLL))
                        if _seen_nx:
                            self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 — "
                                       + ("다음 화면(👁)이 보인다 — 들어갔다 " if _nx_mode == RASTA_SEE
                                          else "확인창이 떴다 ") +
                                       f"({time.time() - _t_nx:.0f}초 · {_nc}번 눌렀다)")
                            break
                        if _nc >= RASTA_NEXT_CLICKS:
                            self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 — {_nc}번 눌러도 "
                                       f"확인창이 안 떴다 ({time.time() - _t_nx:.0f}초)")
                            break
                        #   👥🚶 걸어 들어가는 입구는 눌러서 안 되면 **한 번은 방향키로** (2026-12-26)
                        if _nx_mode == RASTA_SEE and _ng_nx and not _walked and not self._stop_flag:
                            _walked = True
                            self._status.set(f"🚶 [{name}] {lbl} — 눌러도 안 들어가져 방향키로 걸어 들어갑니다")
                            self._rasta_walk_in(key, j, si, anchor, _off, pick=pick)
                            continue
                        #   다시 찾아 다시 누른다 (걸어가서 가까워졌다). 못 가리면 누르지 않는다.
                        if _pr:
                            _rx, _ry, _rv, _rw = rasta_find_pair(j, anchor, _pr)
                        else:
                            _rx, _ry, _rv = rasta_find(j, anchor, pick=pick)
                            _rw = u""
                        if _rx is None:
                            #   👥 입구가 캐릭터·이름표에 가렸다 → 조금 걸어가 다시 찾는다
                            if _ng_nx and _re_ng < RASTA_RE_NUDGE and not self._stop_flag:
                                _re_ng += 1
                                _sec = random.uniform(_ng_nx[1], _ng_nx[2])
                                self._rasta_shot(anchor, si, j, "renudge")
                                try:
                                    self._focus_client(si, anchor)
                                    time.sleep(random.uniform(0.25, 0.45))
                                except Exception:
                                    pass
                                self._last_focus = si
                                self._status.set(f"🚶 [{name}] {lbl} 입구가 가려 안 보여 {_ng_nx[0]} 로 "
                                                 f"조금 걸어가 다시 봅니다 ({_re_ng}/{RASTA_RE_NUDGE})")
                                self._tap_dir(_ng_nx[0], _sec)
                                self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) 다음 화면도 입구도 "
                                           f"안 보여 👥 🚶 {_ng_nx[0]} {_sec:.2f}초 걸어가 다시 본다 "
                                           f"({_re_ng}/{RASTA_RE_NUDGE})")
                                time.sleep(random.uniform(*RASTA_NUDGE_GAP))
                                continue
                            self._status.set(f"🗡 [{name}] {lbl} — 확인창을 기다리는 중…")
                            _nc += 0          # 못 찾았다 → 누르지 않고 한 번 더 기다린다
                            if time.time() - _t_nx > (RASTA_NEXT_WAIT_SEE[1] if _nx_mode == RASTA_SEE
                                                      else RASTA_NEXT_WAIT[1]) * (RASTA_NEXT_CLICKS + _re_ng
                                                                                  + (2 if _walked else 0)):
                                self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 — 포털도 확인창도 "
                                           f"안 보인다 ({time.time() - _t_nx:.0f}초)")
                                break
                            continue
                        #   👥 다시 누를 때마다 입구 앞의 **다른 자리** (앞에 누가 서 있어도 비껴 누른다)
                        _spots = RASTA_RE_SPOTS_SEE if _nx_mode == RASTA_SEE else RASTA_RE_SPOTS
                        _sp = _spots[_nc % len(_spots)]
                        _cx2 = int(_rx) + int(_off[0]) + _sp[0] + random.randint(-RASTA_RE_JIT, RASTA_RE_JIT)
                        _cy2 = int(_ry) + int(_off[1]) + _sp[1] + random.randint(-RASTA_RE_JIT, RASTA_RE_JIT)
                        self._rasta_shot(anchor, si, j, "re",
                                         [((_rx, _ry), (0, 255, 255)), ((_cx2, _cy2), (0, 0, 255))])
                        try:
                            self._focus_client(si, (_cx2, _cy2))
                        except Exception:
                            pass
                        click_at(_cx2, _cy2)
                        _nc += 1
                        self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) 확인창이 안 떠 "
                                   f"**다시 눌렀다** ({_nc}/{RASTA_NEXT_CLICKS}) ({_cx2},{_cy2}) "
                                   f"👥 자리 바꿈 {_sp[0]:+d},{_sp[1]:+d} "
                                   f"{_rv:.2f}" + (f" · 🗡 {_rw}" if _rw else ""))
                        time.sleep(random.uniform(*RASTA_AFTER))
                return True
            # 👁 확인만은 **보일 때까지** 본다 (누르는 것이 없어 안전하다 — RASTA_SEE_MAX)
            _waited = time.time() - _t_see
            _more = (mode == RASTA_SEE and _waited < RASTA_SEE_MAX)
            if t >= (RASTA_PAIR_TRIES if _pr else RASTA_TRIES) - 1 and not _more:
                if mode == RASTA_CLICK:
                    # ✅ **이미 다음 화면**이면 통과한다 — 다음 칸이 👁 확인이고 그것이 보인다.
                    #    (걸어가다 입구에 닿아 들어간 경우. 그 👁 칸이 어차피 다시 확인한다 —
                    #     여기서 통과시켜도 확인을 건너뛰는 것이 아니다.)
                    try:
                        if (cell_mode(key, slot, j + 1) == RASTA_SEE
                                and not rasta_short(key, slot, j + 1)
                                and os.path.exists(rasta_img_path(j + 1))):
                            _sx, _sy, _sv = rasta_find(j + 1, anchor)
                            if _sx is not None:
                                self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) 그림은 "
                                           f"없지만 **이미 다음 화면**이다 ({j+2}번 👁 {_sv:.2f}) "
                                           f"→ 누르지 않고 통과")
                                return True
                    except Exception:
                        pass
                    # 🚶 살짝 걸어가 다시 본다 (meta.nudge) — HUD 뒤에 가린 것을 꺼낸다
                    _ng = rasta_nudge(j)
                    if _ng and _nudged < _ng[3] and not self._stop_flag:
                        _nudged += 1
                        _sec = random.uniform(_ng[1], _ng[2])
                        self._rasta_shot(anchor, si, j, "nudge")
                        try:
                            self._focus_client(si, anchor)
                            time.sleep(random.uniform(0.25, 0.45))
                        except Exception:
                            pass
                        self._last_focus = si
                        self._status.set(f"🚶 [{name}] {lbl} 그림이 안 보여 {_ng[0]} 로 "
                                         f"조금 걸어가 다시 봅니다 ({_nudged}/{_ng[3]})")
                        self._tap_dir(_ng[0], _sec)
                        self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) 그림이 안 보여 "
                                   f"(최고 {best:.2f}) 🚶 {_ng[0]} {_sec:.2f}초 걸어가 다시 본다 "
                                   f"({_nudged}/{_ng[3]})")
                        time.sleep(random.uniform(*RASTA_NUDGE_GAP))
                        t = 0
                        continue
                break
            self._status.set(f"🗡 [{name}] {lbl} 그림 찾는 중… "
                             + (f"({_waited:.0f}/{RASTA_SEE_MAX:.0f}초"
                                if mode == RASTA_SEE else f"({t+1}/{RASTA_TRIES}")
                             + f" · 최고 {best:.2f})")
            time.sleep(random.uniform(*RASTA_GAP))
            t += 1
        self._rasta_shot(anchor, si, j, "miss")      # 🗂 못 찾은 그 화면
        self._status.set(f"🚫 [{name}] {lbl} 그림을 못 찾아 이 슬롯 중단 "
                         f"(최고 {best:.2f} · 기준 {rasta_thr(ij):.2f})")
        self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번({lbl}) 그림 못 찾음 "
                   f"(최고 {best:.2f} · 기준 {rasta_thr(ij):.2f}"
                   + (" · 🗡 첫 포털 버전 — 지하 결투장 이름" if _short else "")
                   + (f" · 🚶 {_nudged}번 걸어가 봤다" if _nudged else "")
                   + (f" · {time.time() - _t_see:.0f}초 봤다" if mode == RASTA_SEE else "")
                   + (f" · 🗡 {_pw}" if _pw else "")
                   + ") → 이 슬롯 중단")
        return False

    def _tap_dir(self, word, sec):
        """🚶 방향키를 **짧게** 누른다 (WASD 스캔코드). `_hold_arrow` 는 0.4초 단위라
        0.2~0.3초 같은 짧은 걸음에는 못 쓴다."""
        W, A, S, D = 0x11, 0x1E, 0x1F, 0x20
        scs = {"↑": [W], "↓": [S], "←": [A], "→": [D],
               "↖": [W, A], "↗": [W, D], "↙": [S, A], "↘": [S, D]}.get(word)
        if not scs or sec <= 0:
            return False
        _send_scan_key(scs, True)
        try:
            t0 = time.time()
            while time.time() - t0 < sec and not self._stop_flag:
                time.sleep(0.01)
        finally:
            _send_scan_key(scs, False)
        time.sleep(0.12)
        return True

    def _rasta_walk_in(self, key, j, si, anchor, off, pick="top"):
        """👥🚶 입구 바닥에 사람이 서 있어 눌러도 못 들어갈 때 — **방향키로 걸어 들어간다** (2026-12-26).

        누르지 않으니 남을 고를 일이 없다. 한 걸음마다 입구 표시를 다시 찾아 방향을 고치고,
        문 앞에 닿으면 ↑ 로 밀고 들어간다. 안 움직이면 옆으로 한 걸음. 돌려주는 값: 👁 가 보였나."""
        got = grab_window(anchor)
        if not got:
            return False
        big, (ox, oy) = got
        h, w = big.shape[:2]
        cx, cy = ox + w * RASTA_CHAR_AT[0], oy + h * RASTA_CHAR_AT[1]
        near = RASTA_WALK_NEAR * w / 546.0
        try:
            self._focus_client(si, anchor)
            time.sleep(random.uniform(0.25, 0.45))
        except Exception:
            pass
        self._last_focus = si
        self._rasta_shot(anchor, si, j, "walk")
        word, last, first = "↑", None, None
        steps = lost = stuck = side = 0
        inside = False
        while steps < RASTA_WALK_STEPS and not self._stop_flag:
            if rasta_find(j + 1, anchor)[0] is not None:
                inside = True
                break
            x, y, _v = rasta_find(j, anchor, pick=pick)
            if x is None:
                lost += 1                       # 내 캐릭터가 표시를 가렸거나 맵을 불러오는 중
                if lost > 3:
                    break
                move = word
            else:
                lost = 0
                dx, dy = x + int(off[0]) - cx, y + int(off[1]) - cy
                if first is None:
                    first = (int(dx), int(dy))
                at_gate = abs(dx) <= near and abs(dy) <= near
                word = "↑" if at_gate else rasta_dir(dx, dy)
                move = word
                still = last is not None and abs(x - last[0]) + abs(y - last[1]) < 4
                stuck = stuck + 1 if still else 0
                last = (x, y)
                if stuck >= 2:                  # 막혔다 → 옆으로 비켜 본다
                    side += 1
                    stuck = 0
                    if side > 3:
                        break
                    move = "←" if side % 2 else "→"
            self._tap_dir(move, random.uniform(*RASTA_WALK_STEP))
            steps += 1
            time.sleep(random.uniform(*RASTA_WALK_SETTLE))
        if not inside and not self._stop_flag:
            inside = rasta_find(j + 1, anchor)[0] is not None
        self._rasta_shot(anchor, si, j, "walkend")
        self._rlog(f"[라스타] {key} #{si+1:02d} {j+1}번 👥🚶 방향키로 걸어 들어가기 — "
                   + ("**들어갔다**" if inside else "아직 안 보인다")
                   + f" ({steps}걸음 · 처음 문까지 {first} · 옆걸음 {side}번)")
        return inside

    # ── 🩺 라바 '지나온 화면' (2026-12-26 — "처음부터 들어가지도 못한다") ──────────
    #    1~28번은 화면을 안 보고 누른다 → 어디서 어긋났는지 남는 것이 없었다. 누르기 **직전** 화면을
    #    기억만 해 두고(파일 없음), 그림 칸에서 멈춘 슬롯만 한 장으로 묶어 남긴다. 클릭은 그대로다.
    def _rasta_step_note(self, key, si, slot, j, coords):
        try:
            if key != RASTA_KEY or j > RASTA_TP_J:
                return
            if not (self._slot_ver(key, slot) == "라스타바드"
                    or "라스타바드" in str((slot or {}).get("auto_home") or "")):
                return
            import cv2
            anchor = next((c for c in coords if c), None)
            got = grab_window(anchor) if anchor else None
            if not got:
                return
            ok, buf = cv2.imencode(".jpg", got[0], [cv2.IMWRITE_JPEG_QUALITY, 80])
            if not ok:
                return
            box = getattr(self, "_rsteps", None)
            if box is None:
                box = self._rsteps = {}
            if j == 0 or si not in box:
                box[si] = {"anchor": anchor, "f": {}}
            box[si]["f"][j] = buf
        except Exception:
            pass

    def _rasta_steps_save(self, si, j):
        """그림 칸 j 에서 멈췄다 → 기억해 둔 화면 + 지금 화면(END)을 한 장(4칸 격자)으로."""
        try:
            got = (getattr(self, "_rsteps", None) or {}).pop(si, None)
            if not got or not got["f"] or self._stop_flag:
                return
            import cv2, glob, numpy as np
            tiles = []
            frames = [(str(k + 1), cv2.imdecode(v, 1)) for k, v in sorted(got["f"].items())]
            now = grab_window(got["anchor"])
            if now:
                frames.append(("END", now[0]))
            for tag, img in frames:
                if img is None:
                    continue
                t = cv2.resize(img, (546, 307))
                cv2.rectangle(t, (0, 281), (62, 306), (0, 0, 0), -1)
                cv2.putText(t, tag, (6, 302), 0, 0.8, (0, 255, 255), 2)
                cv2.rectangle(t, (0, 0), (545, 306), (0, 200, 255), 1)
                tiles.append(t)
            if not tiles:
                return
            while len(tiles) % 4:
                tiles.append(np.zeros_like(tiles[0]))
            sheet = np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)])
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                             "click_templates", "_rasta")
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, time.strftime("%m%d_%H%M%S") + f"_s{si+1:02d}_c{j+1:02d}_steps.jpg")
            ok, buf = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 62])
            if not ok:
                return
            buf.tofile(p)
            for q in sorted(glob.glob(os.path.join(d, "*_steps.jpg")), key=os.path.getmtime)[:-6]:
                try:
                    os.remove(q)
                except Exception:
                    pass
            self._rlog(f"[라스타] #{si+1:02d} 🩺 {j+1}번에서 멈춤 — 지나온 화면 {len(got['f'])}장을 "
                       f"한 장으로 남겼다 ({os.path.basename(p)})")
        except Exception as e:
            try:
                self._rlog(f"[라스타] #{si+1:02d} 🩺 지나온 화면을 못 남겼다 {e!r}")
            except Exception:
                pass

    def _rasta_shot(self, anchor, si, j, tag, mark=None):
        """🗂 라스타바드 그림 칸의 **그때 화면**을 남긴다 (2026-11-14).

        11-14 실행에서 #04 가 지하 결투장이 아니라 **야수 조련실**로 들어갔는데,
        어느 큐브를 눌렀는지 볼 자료가 없었다. 누르기 **직전** 화면에 누를 자리를 표시해
        `%LOCALAPPDATA%/MoonAI/click_templates/_rasta/` 에 남긴다 (최근 60장).
        🚫 실패해도 조용히 넘어간다 — 기록 때문에 실행이 멈추면 안 된다."""
        try:
            import cv2, glob
            got = grab_window(anchor)
            if not got:
                return
            big, (ox, oy) = got
            img = big.copy()
            if mark:
                for (mx, my), col in mark:
                    cv2.circle(img, (int(mx - ox), int(my - oy)), 9, col, 1)
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "MoonAI",
                             "click_templates", "_rasta")
            os.makedirs(d, exist_ok=True)
            p = os.path.join(d, time.strftime("%m%d_%H%M%S")
                             + f"_s{si+1:02d}_c{j+1:02d}_{tag}.png")
            ok, buf = cv2.imencode(".png", img)
            if ok:
                buf.tofile(p)
            fs = sorted(glob.glob(os.path.join(d, "*.png")), key=os.path.getmtime)
            for q in fs[:-60]:
                try:
                    os.remove(q)
                except Exception:
                    pass
        except Exception:
            pass

    def _rasta_auto_xy(self, key, si, slot, j):
        """🅰 라스타바드 슬롯의 **마지막 [AUTO] 자리** — 슬롯에 그 칸이 비어 있을 때만.

        돌려주는 값: (화면x, 화면y) 또는 None(쓸 일이 아니다).
        🚫 라스타바드 슬롯(`_slot_ver`)이 아니면 None — 악몽의섬·해적섬은 건드리지 않는다.
        🚫 그 칸에 좌표·방향·녹화·그림 설정이 **하나라도 있으면** None (사용자 것이 먼저).
        🧭 자리는 그 슬롯의 **첫 좌표가 있는 클라 창** 기준으로 비율 계산한다
           (창 크기가 달라도 맞는다). 창을 못 찾으면 None — 모르면 누르지 않는다."""
        try:
            if key != RASTA_KEY or j != RASTA_AUTO_CELL - 1:
                return None
            if self._slot_ver(key, slot) != "라스타바드":
                return None
            co = slot.get("coords") or []
            if j < len(co) and co[j]:
                return None
            ds = slot.get("dirs") or []
            if j < len(ds) and ds[j]:
                return None
            if (slot.get("recs") or {}).get(str(j)):
                return None
            if cell_mode(key, slot, j):
                return None
            anc = next((c for c in co if c), None)
            if not anc:
                return None
            got = grab_window(anc)
            if not got:
                self._rlog(f"[라스타] {key} #{si+1:02d} 🅰 오토 — 클라 창을 못 찾아 "
                           f"누르지 않았다")
                return None
            big, (ox, oy) = got
            w, h = big.shape[1], big.shape[0]
            x = int(ox + round(RASTA_AUTO_REL[0] * w / float(RASTA_AUTO_BASE[0])))
            y = int(oy + round(RASTA_AUTO_REL[1] * h / float(RASTA_AUTO_BASE[1])))
            self._rlog(f"[라스타] {key} #{si+1:02d} 🅰 {j+1}번 좌표가 비어 있어 "
                       f"**[AUTO] 기본 자리** ({x},{y}) 를 누른다 "
                       f"(창 {w}x{h} · 창 안 {x-ox},{y-oy})")
            return (x, y)
        except Exception as e:
            try:
                self._rlog(f"[라스타] 🅰 오토 자리 계산 실패: {type(e).__name__}: {e}")
            except Exception:
                pass
            return None

    def _card_do(self, key, j, si, slot, coords, name, lbl):
        """🃏 카드 칸 — 못 정했는데 **카드 목록이 아예 안 떠 있으면** 앞 칸을 한 번 다시 하고 또 본다 (2026-12-21 · `CARD_REDO_ON`)."""
        ok = self._card_do1(key, j, si, slot, coords, name, lbl)
        if ok or self._stop_flag or not CARD_REDO_ON or key not in HUD_CLEAN_KEYS or j < 1:
            return ok
        try:
            anc = coords[j] if (j < len(coords) and coords[j]) else next((c for c in coords if c), None)
            if not anc:
                return ok
            got = grab_window(anc)
            if not got:
                return ok
            big = got[0]
            _ls, _lw, _lv = card_list_seen(big)
            if _ls is not False:
                return ok                    # 목록은 떠 있었다(또는 모름) — 정말 갈 데가 없거나 잠긴 것
            _rd = getattr(self, "_card_redo_t", None)
            if _rd is None:
                self._card_redo_t = _rd = {}
            if time.time() - _rd.get((key, si), 0) < CARD_REDO_COOL:
                self._rlog(u"[다시] %s #%02d 카드 목록이 또 안 떴다 — 이미 한 번 다시 했다 → 이 슬롯 중단" % (key, si + 1))
                return ok
            _rd[(key, si)] = time.time()
            _card_save(big, u"redo_%02d" % (si + 1))
            labels = labels_for(key)
            mv = MOVE_ONLY_INDICES.get(key, set())
            _dg = _box_score(big, DGWIN_TPL, DGWIN_BOX)
            if _dg is not None and _dg >= DGWIN_MATCH:
                jl = [j - 1]
                self._rlog(u"[다시] %s #%02d 던전 창은 떠 있는데 월드던전 카드가 안 보인다 (던전 창 %.2f · 카드 최고 %s %.2f) "
                           u"→ %d번(탭)만 다시 누르고 카드를 다시 본다" % (key, si + 1, _dg, _lw, max(_lv, 0), j))
            else:
                jl = list(range(1, j))
                self._rlog(u"[다시] %s #%02d 카드 목록이 안 떴다 (카드 최고 %s %.2f) → 덮은 창을 닫고 "
                           u"**2번부터 %d번까지 다시** 누른 뒤 카드를 다시 본다" % (key, si + 1, _lw, max(_lv, 0), j))
                self._hud_clean(si, anc, name, key)
            for jj in jl:
                if self._stop_flag:
                    return False
                did = self._do_one_click(key, si, slot, jj, labels[jj], mv,
                                         tag=f"  (#{si+1:02d} 다시 {jj+1})")
                if did is None:
                    self._rlog(u"[다시] %s #%02d %d번에서 멈췄다 → 이 슬롯 중단" % (key, si + 1, jj + 1))
                    return False
                if did:
                    gl = slot.get("gap_list") or []
                    g = gl[jj] if jj < len(gl) else None
                    time.sleep(self._gap_seconds(g) * random.uniform(1.05, 1.25) * load_x())
            if self._stop_flag:
                return False
            ok = self._card_do1(key, j, si, slot, coords, name, lbl)
            self._rlog(u"[다시] %s #%02d 다시 한 결과: %s" % (key, si + 1, u"카드를 눌렀다 ✔" if ok else u"또 실패 → 이 슬롯 중단"))
            return ok
        except Exception as e:
            try:
                self._rlog(u"[다시] %s #%02d 오류 %r" % (key, si + 1, e))
            except Exception:
                pass
            return ok

    def _card_drag(self, key, si, anchor, forward=True):
        """🃏↔ 월드던전 카드 목록을 한 번 옆으로 민다 → 민 뒤 화면. 확인창이 떴거나 목록이 사라졌으면 None (그 슬롯 중단)."""
        got = grab_window(anchor)
        if not got:
            return None
        big, (ox, oy) = got
        H, W = big.shape[:2]
        kx, ky = W / 546.0, H / 307.0
        a = random.uniform(*CARD_SCROLL_FROM)
        b = a - random.uniform(*CARD_SCROLL_DIST)
        if not forward:
            a, b = b, a
        y = random.uniform(*CARD_SCROLL_Y)
        x0, y0 = int(ox + a * kx), int(oy + y * ky)
        x1, y1 = int(ox + b * kx), int(oy + (y + random.uniform(-4, 4)) * ky)
        try:
            self._focus_client(si, (x0, y0))
            time.sleep(random.uniform(0.25, 0.45))
        except Exception:
            pass
        self._last_focus = si
        if self._stop_flag:
            return None
        pyautogui.mouseDown(x0, y0)
        try:
            time.sleep(random.uniform(0.09, 0.16))
            n = random.randint(9, 13)
            for i in range(1, n + 1):
                pyautogui.moveTo(int(x0 + (x1 - x0) * i / n), int(y0 + (y1 - y0) * i / n))
                time.sleep(random.uniform(0.015, 0.035))
            time.sleep(random.uniform(0.2, 0.35))       # 멈췄다 떼야 관성으로 날아가지 않는다
        finally:
            pyautogui.mouseUp(x1, y1)
        time.sleep(random.uniform(*CARD_SCROLL_WAIT) * load_x())
        got2 = grab_window(anchor)
        if not got2:
            return None
        b2 = got2[0]
        if card_left_light(b2) < card_left_light(big) * CARD_SCROLL_DARK or card_list_seen(b2)[0] is not True:
            _card_save(b2, u"dragfail_%02d" % (si + 1))
            self._rlog(u"[카드] %s #%02d ↔ 밀었더니 카드 목록이 아닌 화면이 됐다 → 아무것도 안 누르고 이 슬롯 중단"
                       % (key, si + 1))
            return None
        return b2

    def _card_seek(self, key, si, anchor, name):
        """🃏↔ 카드가 첫 화면에 없으면 목록을 옆으로 밀어 찾는다 → (찾았나, 민 횟수). 찾았나 None = 밀다가 이상해짐."""
        got = grab_window(anchor)
        if not got:
            return False, 0
        big = got[0]
        ok, v = card_here(big, name)
        if ok or card_list_seen(big)[0] is not True:
            return ok, 0
        self._rlog(u"[카드] %s #%02d ↔ '%s' 카드가 첫 화면에 없다 (%.2f) → 목록을 옆으로 밀어 찾는다"
                   % (key, si + 1, name, max(v, 0)))
        n = 0
        while n < CARD_SCROLL_MAX and not self._stop_flag:
            big2 = self._card_drag(key, si, anchor, True)
            if big2 is None:
                return None, n + 1
            n += 1
            same = card_strip_same(big, big2)
            big = big2
            ok, v2 = card_here(big, name)
            v = max(v, v2)
            if ok:
                _card_save(big, u"page_%s" % name)
                self._rlog(u"[카드] %s #%02d ↔ %d번 밀어 '%s' 를 찾았다 (%.2f)" % (key, si + 1, n, name, v2))
                return True, n
            if same:
                break
        _card_save(big, u"nopage_%s" % name)
        self._rlog(u"[카드] %s #%02d ↔ %d번 밀어도 '%s' 카드가 없다 (최고 %.2f)" % (key, si + 1, n, name, max(v, 0)))
        return False, n

    def _card_back(self, key, si, anchor, n):
        """🃏↔ 밀었던 목록을 첫 화면으로 되돌린다 (한 번 더 밀어 끝에 붙인다). False = 이상해져 그 슬롯 중단."""
        for _ in range(n + 1 if n else 0):
            if self._stop_flag or self._card_drag(key, si, anchor, False) is None:
                return False
        return True

    def _card_do1(self, key, j, si, slot, coords, name, lbl):
        """🃏 이 슬롯이 갈 **카드**를 찾아 누른다. 돌려주는 값: 계속해도 되나.

        카드 이름은 **슬롯**에 적어둔다 (`slot["card"]`) — 슬롯마다 갈 던전이
        다르기 때문이다. 그림은 `click_templates/card_<이름>.png` 하나로
        16슬롯이 같이 쓴다.

        🚫 이름이 비어 있으면 **좌표로** 누른다 (예전 그대로) — 설정 안 한 슬롯이
           갑자기 멈추면 안 된다.
        🚫 카드를 못 찾으면 **이 슬롯 중단** — 엉뚱한 던전에 들어가는 것보다 낫다."""
        # 🚨 **`st` 를 반드시 먼저 정의한다** (2026-11-05 버그).
        #    아래에서 `st.get("off")` 를 쓰는데 정의가 없어 **카드를 찾고도**
        #    `NameError` 로 죽었다 — 그 예외가 `_run` 의 except 에 묻혀
        #    슬롯이 **조용히 멈춘 것처럼** 보였다 (사용자: "왜 저 상태에서
        #    계속 멈추냐"). `_rasta_do` 에는 있고 여기만 빠져 있었다.
        st = ((slot.get("rasta") or {}).get(str(j)) or {})
        anchor0 = coords[j] if (j < len(coords) and coords[j]) else None
        if not anchor0:
            anchor0 = next((c for c in coords if c), None)
        _sought = False        # 🃏↔ 이 판에서 목록을 이미 밀어 찾았나
        # 🔁 **자동으로 바뀌어 있던 슬롯은, 원래 카드가 열렸으면 되돌린다** (2026-11-05).
        _home = (slot.get("auto_home") or "").strip()
        if _home and anchor0 and not getattr(self, "_card_force", None):
            _hc = (CARD_BY_VER.get(key) or {}).get(
                "라스타바드" if _home.startswith("라스타바드") else "") or ""
            _pre = None
            if _hc == "라스타바드":
                # 🗡 테베·아틀·티칼이 아직 열려 있으면 라바로 돌아가지 않는다 (2026-11-21)
                _pre, _pw = rasta_before_open(slot, anchor0)
                if _pre:
                    self._rlog(u"[카드] %s #%02d 🗡 아직 '%s' 가 열려 있어 라바로 안 돌아간다 "
                               u"(테베→아틀→티칼 먼저 · %s)" % (key, si + 1, _pre, _pw))
            if _hc and not _pre:
                _n8 = 0
                if _hc in CARD_SCROLL:
                    _s8, _n8 = self._card_seek(key, si, anchor0, _hc)
                    if _s8 is None:
                        return False
                _ho, _hw = card_open_one(_hc, anchor0)
                if _ho is True:
                    _lo, _hi = CARD_SWAP_CELLS
                    if self._swap_cells(key, si, slot, _home, _lo, _hi):
                        slot.pop("auto_home", None)
                        save_cfg(self.cfg)
                        self._rlog(u"[전환] 🔁 %s #%02d '%s' 가 다시 열려 "
                                   u"**'%s' 로 되돌렸다** (%s)"
                                   % (key, si + 1, _hc, _home, _hw))
                if not self._card_back(key, si, anchor0, _n8):     # 다음 판단은 첫 화면에서
                    return False
        # 🃏 **카드를 정하는 순서** (2026-11-05) — ①프리셋 ②슬롯지정 ③던전기본 ④우선순위
        cname = ""
        _why_c = u""
        _ver = self._slot_ver(key, slot)
        # 🏴 **카드를 콕 집은 실행(--card)** 이면 그 카드가 먼저다 (프리셋·슬롯 지정보다)
        _cf = (getattr(self, "_card_force", None) or "").strip()
        _ban = card_no(slot)                 # 🚫 이 캐릭이 안 가는 던전 (2026-11-14)
        if _cf and _cf in _ban:
            self._status.set(f"🚫 [{name}] {lbl} — '{_cf}' 는 이 캐릭이 안 가는 던전입니다")
            self._rlog(u"[카드] %s #%02d 🚫 '%s' 는 **이 캐릭이 안 가는 던전**이다 "
                       u"→ 들어가지 않고 이 슬롯만 중단" % (key, si + 1, _cf))
            return False
        if _cf:
            cname, _why_c = _cf, u"실행 지정(--card)"
        _byver = "" if _cf else ((CARD_BY_VER.get(key) or {}).get(_ver) or "")
        _fonly = () if _cf else tuple(CARD_FORCE_ONLY.get(key) or ())
        if _byver and _byver in _fonly:
            self._rlog(u"[카드] %s #%02d 🏴 '%s' 프리셋이지만 해적섬은 우선순위 **맨 끝** "
                       u"→ 테베·아틀·티칼·악몽의섬을 먼저 본다" % (key, si + 1, _ver))
            _byver = ""
        if _byver:
            # ① 🗡 라스타바드 프리셋이면 라스타바드 —
            #    칸26~35 가 라스타바드 전용이라 다른 카드로 들어가면 그 뒤가 어긋난다.
            cname, _why_c = _byver, u"프리셋 %s" % _ver
            _pick = (slot.get("card") or "").strip()
            if _pick and _pick != cname:
                self._rlog(u"[카드] %s #%02d 슬롯에 '%s' 가 적혀 있지만 "
                           u"**라스타바드 프리셋**이라 '%s' 로 간다"
                           % (key, si + 1, _pick, cname))
            # 🔒 **라스타바드가 잠겼으면 (= 그 시간을 다 썼으면)** 그 판만 악몽의섬으로.
            #    사용자 2026-11-05: *"그 시간을 다 쓰면 자동으로 해적섬 프리셋으로
            #    바꿔서 해주면 제일 좋은데."* — 프리셋을 **바꿔 끼우지 않고**
            #    26~35 만 건너뛰면 된다 (1~25 는 공용 · 악몽의섬 = 26~35 를 비운 것).
            #    🚫 슬롯 자료는 하나도 건드리지 않는다 — 다음에 열리면 저절로 돌아온다.
            # 🔁 **잠겼으면 악몽의섬 프리셋으로 바꿔 끼운다** (2026-11-05 사용자 요청).
            #    칸27~34 만 바꾼다 — 앞 칸·이름·⏰·ON/OFF 는 그대로.
            #    원래 프리셋 이름을 `auto_home` 에 적어두고, 다시 열리면 되돌린다.
            # 🗡 **테베 → 아틀 → 티칼이 열려 있으면 그쪽 먼저** — 라바는 마지막 (2026-11-21)
            _pre2, _pw2 = (rasta_before_open(slot, anchor0) if (anchor0 and cname == "라스타바드")
                           else (None, u""))
            if _pre2:
                _pair, _hm = rasta_pair_name(slot, key)
                _lo, _hi = CARD_SWAP_CELLS
                if _pair and self._swap_cells(key, si, slot, _pair, _lo, _hi):
                    slot["auto_home"] = _hm
                    save_cfg(self.cfg)
                    self._rlog(u"[전환] 🗡 %s #%02d 라바 전에 **'%s' 먼저** → '%s' 로 바꿔 돈다 "
                               u"(%s · 테베·아틀·티칼이 끝나면 라바로 돌아온다)"
                               % (key, si + 1, _pre2, _pair, _pw2))
                    cname, _why_c = _pre2, u"라바 전에 먼저"
                else:
                    self._rlog(u"[카드] %s #%02d 🗡 '%s' 가 열려 있지만 바꿔 탈 짝이 없어 "
                               u"라바로 간다 (슬롯 이름 '%s')"
                               % (key, si + 1, _pre2, (slot.get("name") or "").strip()))
            if anchor0 and _why_c != u"라바 전에 먼저":    # 먼저 갈 카드는 방금 열린 것을 봤다
                _n9 = 0
                if cname in CARD_SCROLL:
                    _sought = True
                    _s9, _n9 = self._card_seek(key, si, anchor0, cname)
                    if _s9 is None:
                        return False
                _ok2, _why2 = card_open_one(cname, anchor0)
                if _ok2 is False:
                    _pair, _hm = rasta_pair_name(slot, key)
                    _lo, _hi = CARD_SWAP_CELLS
                    if _pair and self._swap_cells(key, si, slot, _pair, _lo, _hi):
                        slot["auto_home"] = _hm
                        save_cfg(self.cfg)
                        self._rlog(u"[전환] 🔁 %s #%02d '%s' 가 잠겨 **'%s' 로 바꿔 돈다** "
                                   u"(%s · 칸%d~%d 만 바뀜 · 다시 열리면 되돌아온다)"
                                   % (key, si + 1, cname, _pair, _why2, _lo, _hi))
                        cname, _why_c = "", u""      # 카드는 아래에서 다시 고른다
                        if not self._card_back(key, si, anchor0, _n9):
                            return False
                    else:
                        self._rlog(u"[카드] %s #%02d 🔒 '%s' 가 잠겼다 (%s) → 이 슬롯만 중단 "
                                   u"(바꿔 탈 짝이 없다: 슬롯 이름 '%s')"
                                   % (key, si + 1, cname, _why2,
                                      (slot.get("name") or "").strip()))
                        self._status.set(f"🃏 [{name}] {lbl} — '{cname}' 가 잠겨 "
                                         f"이 슬롯은 건너뜁니다")
                        return False
        if cname and cname in _ban:
            #   ① 프리셋이 정한 카드(해적섬 프리셋 등)가 '안 감' 이다 → 들어가지 않는다
            self._status.set(f"🚫 [{name}] {lbl} — '{cname}' 는 이 캐릭이 안 가는 던전입니다")
            self._rlog(u"[카드] %s #%02d 🚫 '%s'(%s) 는 **이 캐릭이 안 가는 던전**이다 "
                       u"→ 들어가지 않고 이 슬롯만 중단" % (key, si + 1, cname, _why_c))
            return False
        if not cname:
            cname = (slot.get("card") or "").strip()          # ② [🃏] 로 콕 집은 것
            if cname and cname in _ban:
                self._rlog(u"[카드] %s #%02d 슬롯에 적힌 '%s' 는 🚫 안 가는 던전이라 "
                           u"쓰지 않는다 (붙여넣기로 들어온 값일 수 있다)"
                           % (key, si + 1, cname))
                cname = ""
            if cname and cname in _fonly:
                self._rlog(u"[카드] %s #%02d 🏴 [🃏] 는 '%s' 지만 해적섬은 우선순위 **맨 끝** "
                           u"→ 테베·아틀·티칼·악몽의섬을 먼저 본다" % (key, si + 1, cname))
                cname = ""
            if cname:
                _why_c = u"슬롯 지정"
            # 🗡 **[🃏] 로 '라스타바드' 를 골라도 테베 → 아틀 → 티칼이 먼저** (2026-11-28 사용자:
            #    *"라바로 선택해도 테베를 먼저 하도록 하라니까"*). 예전엔 이 길(슬롯 지정)이
            #    '먼저 갈 카드' 확인을 안 거쳐 **곧장 라바**로 갔다. 이 슬롯은 악몽의섬 칸이라
            #    그 카드로 그냥 들어가면 된다 (바꿔 탈 필요가 없다).
            if (cname == "라스타바드" and anchor0 and key in CARD_ORDER
                    and not getattr(self, "_card_force", None)):
                _pre5, _pw5 = rasta_before_open(slot, anchor0)
                if _pre5:
                    self._rlog(u"[카드] %s #%02d 🗡 [🃏] 는 '라스타바드' 지만 **'%s' 가 열려 있어 그쪽 먼저** "
                               u"(%s · 테베·아틀·티칼이 끝나면 라바로 간다)"
                               % (key, si + 1, _pre5, _pw5))
                    cname, _why_c = _pre5, u"라바 전에 먼저"
        if not cname:
            cname = (CARD_DEFAULT.get(key) or "").strip()      # ③ 갈 곳이 하나뿐인 던전
            if cname:
                _why_c = u"던전 기본"
        if not cname and (CARD_ORDER.get(key) and anchor0):
            # ④ 🃏 우선순위 — 잠기지 않은 첫 카드
            #   🚫 이 캐릭이 '안 감' 으로 뺀 던전은 **후보에서 뺀다** (2026-11-14)
            _ord4 = [n4 for n4 in CARD_ORDER[key] if n4 not in _ban]
            _bn4 = [n4 for n4 in CARD_ORDER[key] if n4 in _ban]
            _bt4 = (u" · 🚫 뺀 던전: " + u" ".join(_bn4)) if _bn4 else u""
            if not _ord4:
                self._status.set(f"🚫 [{name}] {lbl} — 갈 던전을 전부 빼두었습니다")
                self._rlog(u"[카드] %s #%02d 🚫 갈 던전을 **전부 빼두었다** (%s) → 중단"
                           % (key, si + 1, u" ".join(_bn4)))
                return False
            cname, _w4 = card_pick_open(_ord4, anchor0)
            _why_c = _w4
            # 🃏↔ **해적섬(맨 끝)으로 가기 전에, 첫 화면에 없는 악몽의섬은 목록을 옆으로 밀어 찾는다** (2027-01-02)
            if _fonly and (not cname or cname in _fonly):
                #   첫 화면 판정의 '흐림 → 🔒' 은 믿지 않는다 — 없는 자리의 헛점수(0.70)도 그렇게 나온다
                for n6 in [n for n in _ord4 if n in CARD_SCROLL]:
                    _s6, _n6 = self._card_seek(key, si, anchor0, n6)
                    if _s6 is None:
                        return False
                    if _s6:
                        _o6, _h6 = card_open_one(n6, anchor0)
                    elif _n6:
                        _o6, _h6 = False, u"%d번 밀어 끝까지 봐도 없다" % _n6
                    else:
                        _o6, _h6 = None, u"카드 목록을 못 봤다"
                    if _o6 is None:
                        _w4 = (_w4 or u"").replace(u"%s 🔒" % n6, u"%s 모름" % n6)
                        _why_c = _w4
                    if _o6 is True:
                        cname, _w4 = n6, u"목록을 밀어 찾음 — %s 열림(%s)" % (n6, _h6)
                        _why_c = _w4
                        _sought = True
                        break
                    if not self._card_back(key, si, anchor0, _n6):     # 해적섬은 첫 화면에 있다
                        return False
                    if _o6 is False:
                        _w4 = (_w4 or u"") + u" · %s 🔒(%s)" % (n6, _h6)
                        _why_c = _w4
                        self._rlog(u"[카드] %s #%02d 🏴 '%s' 는 %s → 이제 해적섬 차례" % (key, si + 1, n6, _h6))
            # 🏴⏬ 해적섬(맨 끝)은 **앞 카드가 🔒 잠긴 것을 봤을 때만** (못 봤으면 잠긴 줄 모른다)
            if cname and cname in _fonly and CARD_LAST_NEEDS_LOCK:
                _prev = [n5 for n5 in _ord4 if n5 not in _fonly]
                _nolk = [n5 for n5 in _prev[-1:] if (u"%s 🔒" % n5) not in (_w4 or u"")]
                # 🃏🌫 '없음' = 다 쓴 카드가 목록 뒤로 밀린 것일 수 있다 → 그 카드만 다시 본다 (2026-12-21)
                if _nolk and CARD_GONE_ON:
                    _o5, _w5 = card_open_one(_nolk[0], anchor0)
                    if _o5 is False:
                        self._rlog(u"[카드] %s #%02d 🏴 '%s' 는 %s → **해적섬으로 간다**"
                                   % (key, si + 1, _nolk[0], _w5))
                        _nolk = []
                    elif _o5 is True:
                        self._rlog(u"[카드] %s #%02d 🏴 다시 보니 '%s' 가 열려 있다 (%s) → 그쪽으로 간다"
                                   % (key, si + 1, _nolk[0], _w5))
                        cname, _w4 = _nolk[0], u"다시 봄 — %s 열림(%s)" % (_nolk[0], _w5)
                        _why_c = _w4
                        _nolk = []
                if _nolk:
                    self._status.set(f"🏴 [{name}] {lbl} — {_nolk[0]} 카드가 안 보여 해적섬으로 가지 않습니다")
                    self._rlog(u"[카드] %s #%02d 🏴 해적섬은 맨 끝인데 **'%s' 카드가 잠긴 것을 못 봤다** "
                               u"(안 보임 · %s) → 해적섬으로 가지 않고 이 슬롯만 중단"
                               % (key, si + 1, _nolk[0], _w4))
                    return False
            if not cname:
                self._status.set(f"🃏 [{name}] {lbl} — 갈 수 있는 카드가 없습니다"
                                 + (" (뺀 던전은 안 갑니다)" if _bn4 else ""))
                self._rlog(f"[카드] {key} #{si+1:02d} {_w4}{_bt4} → 중단")
                return False
            self._rlog(u"[카드] %s #%02d %s%s" % (key, si + 1, _w4, _bt4))
        anchor = anchor0
        if not cname:
            if anchor and j < len(coords) and coords[j]:
                self._status.set(f"🃏 [{name}] {lbl} — 갈 카드가 안 정해져 "
                                 f"좌표로 누릅니다")
                try:
                    self._focus_client(si, coords[j])
                    time.sleep(random.uniform(0.25, 0.45))
                except Exception:
                    pass
                self._last_focus = si
                click_at(*coords[j])
                time.sleep(random.uniform(*RASTA_AFTER))
                return True
            self._status.set(f"🃏 [{name}] {lbl} — 갈 카드도 좌표도 없습니다")
            self._rlog(f"[카드] {key} #{si+1:02d} {j+1}번 카드·좌표 둘 다 없음 → 중단")
            return False
        if not anchor:
            self._status.set(f"🃏 [{name}] {lbl} — 이 슬롯에 좌표가 하나도 없어 "
                             f"어느 클라인지 알 수 없습니다")
            return False
        if not os.path.exists(card_img_path(cname)):
            self._status.set(f"🃏 [{name}] {lbl} — '{cname}' 카드 그림이 "
                             f"등록되지 않았습니다")
            self._rlog(f"[카드] {key} #{si+1:02d} '{cname}' 그림 없음 → 중단")
            return False
        if cname in CARD_SCROLL and not _sought and self._card_seek(key, si, anchor, cname)[0] is None:
            return False
        best = -1.0
        for t in range(RASTA_TRIES):
            if self._stop_flag:
                return False
            x, y, v = card_find(cname, anchor)
            best = max(best, v)
            if x is not None:
                try:
                    self._focus_client(si, (x, y))
                    time.sleep(random.uniform(0.25, 0.45))
                except Exception:
                    pass
                self._last_focus = si
                _off = st.get("off") or [0, 0]
                click_at(int(x) + int(_off[0]), int(y) + int(_off[1]))
                self._status.set(f"🃏 [{name}] {lbl} '{cname}' 찾음 "
                                 f"(일치도 {v:.2f}) → 누름")
                self._rlog(f"[카드] {key} #{si+1:02d} {j+1}번 '{cname}' "
                           f"눌렀다 ({v:.2f}) ({x},{y})")
                self._card_note(key, si, cname)     # 💊 물약 칸에서 던전별 퍼센트를 고르려고 기억한다
                time.sleep(random.uniform(*RASTA_AFTER))
                return True
            if t < RASTA_TRIES - 1:
                self._status.set(f"🃏 [{name}] {lbl} '{cname}' 찾는 중… "
                                 f"({t+1}/{RASTA_TRIES} · 최고 {best:.2f})")
                time.sleep(random.uniform(*RASTA_GAP))
        _a, _thr, _, _b = card_meta()
        self._status.set(f"🚫 [{name}] {lbl} '{cname}' 카드가 목록에 없습니다 "
                         f"(최고 {best:.2f} · 기준 {_thr:.2f}) — 이 슬롯 중단")
        self._rlog(f"[카드] {key} #{si+1:02d} '{cname}' 못 찾음 "
                   f"(최고 {best:.2f}) → 이 슬롯 중단")
        return False

    def _esc_close(self, si, anc, name="", key=""):
        """🚪 슬롯 시작 전 창 닫기 — 예전 그림(가방·상점) 닫기 + 악몽의섬은 덮은 창 정리(`_hud_clean`, 2026-12-21)."""
        self._esc_close_tpl(si, anc, name)
        try:
            self._hud_clean(si, anc, name, key)
        except Exception:
            pass

    def _hud_clean(self, si, anc, name="", key=""):
        """🚪🖥 화면을 덮은 창(상점·창고·가방·던전 창·≡ 메뉴 …)이 남아 있으면 ESC 로 닫는다 (최대 `HUD_ESC_MAX` 번).
        돌려주는 값: True 깨끗함 · False 안 닫힘(그대로 진행) · None 모름/안 봄."""
        if not HUD_CLEAN_ON or key not in HUD_CLEAN_KEYS or not anc:
            return None
        try:
            import numpy as np
            for t in range(HUD_ESC_MAX + 1):
                if self._stop_flag:
                    return None
                got = grab_window(anc)
                if not got:
                    return None
                cv_, why = screen_cover(got[0])
                if cv_ is None:
                    return None
                if cv_:
                    time.sleep(random.uniform(0.35, 0.6))      # 잠깐 뒤 다시 — 닫히는 중·로딩일 수 있다
                    got = grab_window(anc)
                    if not got:
                        return None
                    cv_, why = screen_cover(got[0])
                    if cv_ is None:
                        return None
                if not cv_:
                    if t:
                        self._rlog(f"🚪 #{si+1:02d} {name} 덮은 창이 닫혔다 ({t}번째 ESC · {why})")
                    return True
                big = got[0]
                if float(np.mean(big)) < HUD_DARK:
                    self._rlog(f"🚪 #{si+1:02d} {name} 화면이 어둡다(로딩·절전) — ESC 를 누르지 않는다 ({why})")
                    return None
                _sl, _sv = sleep_seen(anc)
                if _sl and _sv >= 0:
                    self._rlog(f"🚪 #{si+1:02d} {name} 절전 화면이다 — ESC 를 누르지 않는다 ({why})")
                    return None
                if t >= HUD_ESC_MAX:
                    break
                if t == 0:
                    _card_save(big, u"cover_%02d" % (si + 1))
                self._focus_client(si, anc)
                time.sleep(random.uniform(0.12, 0.22))
                _send_scan_key([0x01], True)
                time.sleep(random.uniform(0.06, 0.11))
                _send_scan_key([0x01], False)
                self._rlog(f"🚪 #{si+1:02d} {name} 화면을 덮은 창이 있다 ({why}) → ESC ({t+1}/{HUD_ESC_MAX})")
                time.sleep(random.uniform(0.5, 0.85))
            self._rlog(f"🚪 #{si+1:02d} {name} ESC {HUD_ESC_MAX}번에도 덮은 창이 안 없어졌다 — 그대로 진행한다")
            return False
        except Exception as e:
            try:
                self._rlog(f"🚪 #{si+1:02d} 덮은 창 정리 오류: {e}")
            except Exception:
                pass
            return None

    def _esc_close_tpl(self, si, anc, name=""):
        """🚪 그 클라에 창이 열려 있으면 **ESC 한 번**으로 닫는다 (슬롯 시작 전).

        2026-10-17 사용자: "인벤토리가 열려 있으면 ESC 를 한 번 누르고 다음 걸
        진행해야 하거든 … 상점에 들어가 있는 상태가 발생하고 있어서."

        🚫 창이 **안 보이면 아무것도 누르지 않는다** — 무조건 누르면 시스템 메뉴가 뜬다.
        ⚠ ESC 는 **지금 앞에 있는 창**이 받는다 → 먼저 그 클라를 앞으로 올린다.
        ⚠ 순차(`_run`)와 웨이브(`_run_wave`) **양쪽에서 부른다** — 한쪽만 걸면
          '개별은 되는데 전체실행은 안 된다' 가 또 생긴다 (2026-10-05·10-10·10-15 교훈)."""
        if not esc_list() or not anc:
            return
        try:
            ESC_SC = 0x01                      # ESC 스캔코드
            for _t in range(ESC_TRIES):
                opened, sc, who = esc_win_open(anc)
                if not opened:
                    if _t:
                        self._rlog(f"🚪 #{si+1:02d} {name} 창이 닫혔다 "
                                   f"({_t}번째 ESC · 지금 {sc:.2f})")
                    return
                self._focus_client(si, anc)
                time.sleep(random.uniform(0.12, 0.22))
                _send_scan_key([ESC_SC], True)
                time.sleep(random.uniform(0.06, 0.11))
                _send_scan_key([ESC_SC], False)
                self._rlog(f"🚪 #{si+1:02d} {name} 창이 열려 있다 "
                           f"({who} {sc:.2f}) → ESC 를 눌렀다 ({_t+1}/{ESC_TRIES})")
                time.sleep(random.uniform(*ESC_WAIT))
            _o, _s, _w = esc_win_open(anc)
            if _o:
                self._rlog(f"🚪 #{si+1:02d} {name} ESC {ESC_TRIES}번에도 창이 "
                           f"안 닫혔다 ({_w} {_s:.2f}) — 그대로 진행한다")
        except Exception as e:
            try:
                self._rlog(f"🚪 #{si+1:02d} ESC 오류: {e}")
            except Exception:
                pass

    def _hold_arrow(self, word, sec, name):
        """방향키를 sec초 동안 눌러 이동 — 대각선(↖↗↙↘)은 두 키 동시 홀드.
        스캔코드 SendInput 방식이라 게임(DirectInput)도 인식. 직전 클릭으로 포커스된 클라가 받는다."""
        # 이 게임은 WASD로만 이동 — 방향 선택을 WASD 스캔코드로 보낸다
        W, A, S, D = 0x11, 0x1E, 0x1F, 0x20
        SCS = {"상": [W], "위": [W], "↑": [W],
               "하": [S], "아": [S], "↓": [S],
               "좌": [A], "왼": [A], "←": [A],
               "우": [D], "오": [D], "→": [D],
               "↖": [W, A], "↗": [W, D],
               "↙": [S, A], "↘": [S, D]}
        scs = SCS.get(word) or SCS.get(word[0])
        if not scs or sec <= 0:
            return
        self._status.set(f"🏃 [{name}] {word} {sec}초 이동...")
        _send_scan_key(scs, True)
        t0 = time.time()
        try:
            # 홀드 유지 — 일부 게임은 반복 입력을 봐야 계속 걷기 때문에 0.4초마다 다시 눌러줌
            while time.time() - t0 < sec:
                if self._stop_flag: break
                time.sleep(0.4)
                if time.time() - t0 < sec and not self._stop_flag:
                    _send_scan_key(scs, True)
        finally:
            _send_scan_key(scs, False)
        time.sleep(0.15)

    def _do_moves(self, spec, name):
        """'하3 우1.5 상2 좌0.5' — 방향키를 순서대로 지정 초만큼 눌러 이동."""
        import re
        for m in re.finditer(r"(상|위|하|아래|좌|왼쪽?|우|오른쪽?)\s*:?\s*([0-9]+(?:\.[0-9]+)?)", spec):
            if self._stop_flag: break
            self._hold_arrow(m.group(1), float(m.group(2)), name)

    def _do_gap_spec(self, spec, name):
        """클릭 사이 'ㅡ' 칸 해석 — 숫자=대기 초, "8~10"=그 사이 랜덤 초,
        방향+숫자=방향키 이동, 적힌 순서대로. 해석할 게 없으면 기본 간격."""
        import re
        acted = False
        pat = (r"(상|위|하|아래|좌|왼쪽?|우|오른쪽?)?\s*:?\s*"
               r"([0-9]+(?:\.[0-9]+)?)(?:\s*[~\-]\s*([0-9]+(?:\.[0-9]+)?))?")
        for m in re.finditer(pat, spec):
            if self._stop_flag: break
            word = m.group(1)
            a = float(m.group(2))
            b = m.group(3)
            sec = a if b is None else random.uniform(min(a, float(b)), max(a, float(b)))
            acted = True
            if word:
                self._hold_arrow(word, sec, name)
            else:
                sec *= random.uniform(1.10, 1.25) * slow_factor()  # 10~25% 랜덤 + 전체 12~17% 지연
                if b is not None:
                    self._status.set(f"⏱ [{name}] {sec:.1f}초 대기 (랜덤 {m.group(2)}~{b} +α)...")
                t0 = time.time()
                while time.time() - t0 < sec:
                    if self._stop_flag: break
                    time.sleep(0.05)
        if not acted:
            time.sleep(CLICK_INTERVAL * random.uniform(1.10, 1.25) * slow_factor())

    def _stop(self):
        self._stop_flag = True
        self._status.set("멈추는 중...")
        for btn in self._stop_btns.values():
            btn.config(state="disabled")

    # ── 웨이브(번갈아) 실행 — 클릭1을 전 슬롯에 쫙 → 클릭2 쫙 … (과거섬식) ──
    WAVE_KEYS = ("수금_오만의탑", "토요일_악몽의섬")

    _last_focus = None      # 마지막으로 앞으로 올린 클라 (같은 창이면 다시 안 올린다)

    @staticmethod
    def _menu_shot(c):
        """☰ (그림, kx, ky, 창 왼쪽위) — 못 찍으면 None."""
        try:
            got = grab_window(c)
            if not got:
                return None
            big, (ox, oy) = got
            H, W = big.shape[:2]
            return big, W / 546.0, H / 307.0, (ox, oy)
        except Exception:
            return None

    def _menu_opener(self, coords, j, kx, ky, org):
        """☰ j 칸이 **≡ 를 여는 칸**인가 — 오른쪽 위이고, 바로 다음 좌표가 메뉴 판 안."""
        try:
            c = coords[j]
            rx, ry = (c[0] - org[0]) / kx, (c[1] - org[1]) / ky
            if not (rx >= 505 and ry <= 32):
                return False
            for j2 in range(j + 1, min(len(coords), j + 3)):
                c2 = coords[j2]
                if c2:
                    r2x, r2y = (c2[0] - org[0]) / kx, (c2[1] - org[1]) / ky
                    return MENU_PANEL_X <= r2x <= 546 and 25 <= r2y <= 240
            return False
        except Exception:
            return False

    def _rasta_tp_fix(self, key, si, anchor):
        """🗡🌀 28번(큐브) 전에 — 텔레포터 줄·[확인] 이 안 먹어 중앙 광장에 못 갔으면 마저 한다."""
        did = []
        for _r in range(4):
            if self._stop_flag:
                return
            sh = self._menu_shot(anchor)
            if not sh:
                return
            big, kx, ky, org = sh
            va, _x, _y = rasta_tp_score(big, "rasta_tp_ask", (200, 150, 350, 210))
            if va >= RASTA_TP_MATCH:
                try:
                    self._focus_client(si, anchor)
                    time.sleep(random.uniform(0.2, 0.35))
                except Exception:
                    pass
                click_at(int(org[0] + RASTA_TP_OK[0] * kx), int(org[1] + RASTA_TP_OK[1] * ky))
                did.append(f"'이동하시겠습니까?' [확인] ({va:.2f})")
                time.sleep(random.uniform(2.6, 3.4))
                continue
            vr, rx, ry = rasta_tp_score(big, "rasta_tp_row", (5, 60, 175, 290))
            if vr >= RASTA_TP_MATCH and rx is not None:
                try:
                    self._focus_client(si, anchor)
                    time.sleep(random.uniform(0.2, 0.35))
                except Exception:
                    pass
                click_at(int(org[0] + (rx + random.uniform(-6, 6)) * kx), int(org[1] + ry * ky))
                did.append(f"'중앙 광장 텔레포터' 줄 ({vr:.2f})")
                t0 = time.time()
                while time.time() - t0 < 3.0 and not self._stop_flag:
                    time.sleep(random.uniform(0.2, 0.3))
                    sh2 = self._menu_shot(anchor)
                    if sh2 and rasta_tp_score(sh2[0], "rasta_tp_ask", (200, 150, 350, 210))[0] >= RASTA_TP_MATCH:
                        break
                continue
            break
        if did:
            self._rlog(f"[라스타] {key} #{si+1:02d} 28번 전 🌀 중앙 광장 텔레포트가 덜 됐었다 → 마저 눌렀다: "
                       + " → ".join(did) + " · 이제 큐브를 찾는다")
        return bool(did)

    def _rasta_rewalk(self, key, si, j, slot, anchor, name):
        """🗡🌀 [확인] 을 뒤늦게 눌렀으면 **27번 녹화의 걸음만** 다시 한다 (2026-12-26).

        27번 녹화는 '[확인] → 큐브 앞까지 걷기' 다. [확인] 이 안 먹으면 걸음은 창에 대고 나가 버리고,
        여기서 [확인] 만 마저 누르면 **도착한 자리에 그대로 서서** 다른 쌍(마령·명법)을 누른다.
        클릭은 다시 하지 않는다 — 키만 처음 키부터 튼다."""
        rec = (slot.get("recs") or {}).get(str(j - 1)) or []
        keys = [e for e in rec if len(e) >= 3 and e[1] in ("kd", "ku")]
        if not keys or self._stop_flag:
            if not keys:
                self._rlog(f"[라스타] {key} #{si+1:02d} 27번 녹화에 걸음이 없다 — 그대로 큐브를 찾는다")
            return
        t0 = float(keys[0][0])
        ev = [[float(e[0]) - t0] + list(e[1:]) for e in keys]
        try:
            self._focus_client(si, anchor)
            time.sleep(random.uniform(0.25, 0.45))
        except Exception:
            pass
        self._last_focus = si
        self._play_events(ev, name)
        self._rlog(f"[라스타] {key} #{si+1:02d} 🚶 27번 걸음을 다시 했다 ({ev[-1][0]:.1f}초 · 키만)")
        time.sleep(random.uniform(1.0, 1.6))

    def _town_now(self, key, c, big):
        """🏘 지금 마을인가 → (True/False, 까닭)."""
        why = []
        try:
            sv = place_scores([TOWN_KEY, key], c)
            if sv:
                rk = sorted(sv.items(), key=lambda kv: -kv[1])
                tv = rk[0][1]
                v2 = rk[1][1] if len(rk) > 1 else 0.0
                ratio = (tv / v2) if v2 > 0 else 99.0
                if rk[0][0] == TOWN_KEY and tv >= PLACE_MATCH and ratio >= PLACE_RATIO:
                    return True, f"장소그림 마을 {tv:.2f}·{ratio:.2f}배"
                why.append(f"장소 {rk[0][0]} {tv:.2f}")
        except Exception:
            pass
        v, bl = zone_safety(big)
        if v >= AUTO_SAFE_V and bl >= AUTO_SAFE_BLUE:
            return True, f"Safety Zone {v:.2f}·파랑 {bl:.2f}"
        why.append(f"Safety {v:.2f}·파랑 {bl:.2f}")
        return False, " · ".join(why)

    def _auto_guard(self, key, si, slot, j, c, coords):
        """🏘🅰 오토 칸을 누르기 전 — 텔레포트를 마저 하고, 그래도 마을이면 'abort'."""
        if not AUTO_GUARD or not c or key != RASTA_KEY or j < 20:
            return "ok"
        sh = self._menu_shot(c)
        if not sh:
            return "ok"
        big, kx, ky, org = sh

        def rel(cc):
            return ((cc[0] - org[0]) / kx, (cc[1] - org[1]) / ky) if cc else None

        def near(cc, p, d=18):
            r = rel(cc)
            return bool(r) and abs(r[0] - p[0]) <= d and abs(r[1] - p[1]) <= d

        if not near(c, AUTO_REL, 15):
            return "ok"
        cs = list(coords or [])
        ok_c = cs[j - 1] if j >= 1 and near(cs[j - 1], RASTA_TP_OK, 20) else None
        row_c = cs[j - 2] if j >= 2 and cs[j - 2] and rel(cs[j - 2])[0] < 175 else None
        npc_c = cs[j - 3] if j >= 3 and near(cs[j - 3], AUTO_NPC_REL, 20) else None
        did, redo = [], False

        def wait_for(name, box, sec):
            t0 = time.time()
            while time.time() - t0 < sec and not self._stop_flag:
                time.sleep(random.uniform(0.2, 0.3))
                s2 = self._menu_shot(c)
                if s2 and rasta_tp_score(s2[0], name, box)[0] >= RASTA_TP_MATCH:
                    return True
            return False

        for _r in range(6):
            if self._stop_flag:
                return "abort"
            sh = self._menu_shot(c)
            if not sh:
                return "ok"
            big, kx, ky, org = sh
            va = rasta_tp_score(big, "rasta_tp_ask", (200, 150, 350, 210))[0]
            if va >= RASTA_TP_MATCH:
                if ok_c:
                    click_at(int(ok_c[0] + random.uniform(-4, 4)), int(ok_c[1] + random.uniform(-2, 2)))
                else:
                    click_at(int(org[0] + RASTA_TP_OK[0] * kx), int(org[1] + RASTA_TP_OK[1] * ky))
                did.append(f"'이동하시겠습니까?' [확인] ({va:.2f})")
                time.sleep(random.uniform(2.6, 3.4))
                continue
            vp = rasta_tp_score(big, "npc_panel", (0, 30, 120, 70))[0]
            if vp >= RASTA_TP_MATCH:
                if not row_c:
                    break
                _rc = self._npc_fix(key, si, j - 1, row_c, coords)     # 🧍 이벤트 줄 보정
                click_at(int(_rc[0] + random.uniform(-5, 5)), int(_rc[1] + random.uniform(-1, 1)))
                did.append(f"'NPC 즉시 이동' {j - 1}번 줄 ({vp:.2f})")
                wait_for("rasta_tp_ask", (200, 150, 350, 210), 3.0)
                continue
            town, _w = self._town_now(key, c, big)
            if town and not redo and npc_c and row_c:
                redo = True
                click_at(int(npc_c[0] + random.uniform(-3, 3)), int(npc_c[1] + random.uniform(-3, 3)))
                did.append(f"아직 마을({_w}) → {j - 2}번 NPC 부터 다시")
                wait_for("npc_panel", (0, 30, 120, 70), 3.0)
                continue
            break
        # 순간이동 직후엔 장소 이름이 늦게 바뀐다 — 세 번 다 마을일 때만 마을로 본다
        town, w = False, ""
        for _k in range(3):
            sh = self._menu_shot(c)
            if not sh:
                break
            town, w = self._town_now(key, c, sh[0])
            if not town:
                break
            time.sleep(random.uniform(1.1, 1.6))
        if town:
            self._rlog(f"[오토] {key} #{si+1:02d} {j+1}번 🏘 **아직 마을이다** ({w}) → 오토를 안 누르고 이 슬롯 중단"
                       + (f" (마저 누른 것: {' → '.join(did)})" if did else " (텔레포터 창이 안 보였다)"))
            return "abort"
        if did:
            self._rlog(f"[오토] {key} #{si+1:02d} {j+1}번 🌀 오토 전에 텔레포트가 덜 됐었다 → 마저 눌렀다: "
                       + " → ".join(did) + f" · 이제 마을이 아니다 ({w}) → 오토")
        return "ok"

    def _step_grab(self, c):
        sh = self._menu_shot(c)
        return step_small(sh[0]) if sh else None

    def _step_settle(self, key, si, j, c):
        """👣 화면이 가라앉을 때까지 → (마지막 화면, 흔들림)."""
        t0 = time.time()
        prev = self._step_grab(c)
        if prev is None:
            return None, 1.0
        calm, noise, last = 0, 1.0, 1.0
        while time.time() - t0 < STEP_SETTLE_MAX and not self._stop_flag:
            time.sleep(random.uniform(0.3, 0.42))
            cur = self._step_grab(c)
            if cur is None:
                return prev, 1.0
            d = step_diff(prev, cur)
            last = d
            prev = cur
            if d < STEP_CALM and not step_loading(cur):
                calm += 1
                noise = d if calm == 1 else max(noise, d)
                if calm >= 2:
                    _w = time.time() - t0
                    if _w > 3.0:
                        self._rlog(f"[화면] {key} #{si+1:02d} {j+1}번 누르기 전 화면이 가라앉기를 {_w:.1f}초 기다렸다 (렉·로딩)")
                    return cur, noise
            else:
                calm = 0
        self._rlog(f"[화면] {key} #{si+1:02d} {j+1}번 {STEP_SETTLE_MAX:.0f}초 기다려도 화면이 계속 바뀐다/로딩 같다 "
                   f"(마지막 {last:.3f}) → 그래도 누른다")
        return prev, max(last, STEP_NOISE_MAX + 0.01)

    def _step_changed(self, c, pre, need, sec):
        t0, best = time.time(), 0.0
        while time.time() - t0 < sec and not self._stop_flag:
            time.sleep(random.uniform(0.22, 0.34))
            cur = self._step_grab(c)
            if cur is None:
                return True, best
            d = step_diff(pre, cur)
            best = max(best, d)
            if d >= need:
                return True, d
        return False, best

    def _npc_fix(self, key, si, j, c, coords):
        """🧍 'NPC 즉시 이동' 줄 클릭이면 이벤트 줄 수만큼 내린 좌표 · 아니면 그대로."""
        try:
            if not NPC_EV_FIX or not c:
                return c
            sh = self._menu_shot(c)
            if not sh:
                return c
            big, kx, ky, org = sh
            rx, ry = (c[0] - org[0]) / kx, (c[1] - org[1]) / ky
            if not (NPC_LIST[0] <= rx <= NPC_LIST[2] and NPC_LIST[1] <= ry <= NPC_LIST[3]):
                return c
            rows = npc_event_rows(big)
            if rows is None:
                prev = next((p for p in reversed(list(coords[:j])) if p), None)
                if prev:
                    px, py = (prev[0] - org[0]) / kx, (prev[1] - org[1]) / ky
                    if NPC_BTN[0] <= px <= NPC_BTN[2] and NPC_BTN[1] <= py <= NPC_BTN[3]:
                        t0 = time.time()
                        while rows is None and time.time() - t0 < 4.0 and not self._stop_flag:
                            time.sleep(random.uniform(0.3, 0.5))
                            sh = self._menu_shot(c)
                            rows = npc_event_rows(sh[0]) if sh else None
            if not rows:
                return c
            ny = npc_shifted_y(ry, rows)
            if ny == ry:
                return c
            nc = (c[0], int(round(org[1] + ny * ky + random.uniform(-2, 2))))
            self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번 🧍 NPC 목록에 이벤트 줄 {len(rows)}개 → "
                       f"{c[1]} 대신 {nc[1]} 을 누른다")
            return nc
        except Exception as e:
            self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번 🧍 NPC 줄 보정 오류 — {e} · 등록 좌표 그대로")
            return c

    def _step_click(self, key, si, slot, j, c, coords):
        """👣 좌표 칸 하나 — 가라앉기 기다림 → 누름 → 바뀌었나. False = 그 슬롯 중단."""
        if not hasattr(self, "_step_note"):
            self._step_note = {}
        self._step_note.pop(si, None)
        if not c:
            return True
        c = self._npc_fix(key, si, j, c, coords)      # 🧍 이벤트 줄만큼 내려 누른다 (2026-12-30)
        if not STEP_GUARD or key not in STEP_KEYS or j < 1:
            click_at(*c)
            return True
        sh = self._menu_shot(c)
        judge = bool(sh)
        if sh:
            big, kx, ky, org = sh
            r = ((c[0] - org[0]) / kx, (c[1] - org[1]) / ky)
            if self._menu_opener(coords, j, kx, ky, org) or (
                    abs(r[0] - AUTO_REL[0]) <= 15 and abs(r[1] - AUTO_REL[1]) <= 15):
                judge = False
        pre, noise = self._step_settle(key, si, j, c)
        click_at(*c)
        if not judge or pre is None or noise > STEP_NOISE_MAX:
            if pre is not None and noise > STEP_NOISE_MAX:
                self._step_note[si] = f" · 👣 흔들려서 안 봄({noise:.2f})"
            return True
        need = max(STEP_CHG_MIN, noise * STEP_NOISE_X)
        ok, d = self._step_changed(c, pre, need, STEP_WAIT)
        if ok:
            self._step_note[si] = f" · 👣 바뀜 {d:.3f}"
            return True
        if self._stop_flag:
            return False
        self._rlog(f"[화면] {key} #{si+1:02d} {j+1}번 👣 눌렀는데 화면이 안 바뀐다 ({d:.3f} < {need:.3f}) → 씹혔다 · 한 번 더 누른다")
        try:
            self._focus_client(si, c)
            time.sleep(random.uniform(0.25, 0.45))
        except Exception:
            pass
        click_at(int(c[0] + random.uniform(-2, 2)), int(c[1] + random.uniform(-2, 2)))
        ok, d2 = self._step_changed(c, pre, need, STEP_WAIT)
        if ok:
            self._step_note[si] = f" · 👣 씹혀서 두 번 만에 바뀜 {d2:.3f}"
            return True
        try:
            import cv2
            sh2 = self._menu_shot(c)
            dd = os.path.join(IMG_DIR, "_step")
            os.makedirs(dd, exist_ok=True)
            stamp = time.strftime("%m%d_%H%M%S")
            if sh2:
                cv2.imencode(".png", sh2[0])[1].tofile(os.path.join(dd, f"{stamp}_s{si+1:02d}_c{j+1:02d}_after.png"))
            fs = sorted(os.listdir(dd))
            for f in fs[:-40]:
                os.remove(os.path.join(dd, f))
        except Exception:
            pass
        self._rlog(f"[화면] {key} #{si+1:02d} {j+1}번 👣 두 번 눌러도 화면이 안 바뀐다 ({d2:.3f} < {need:.3f}) "
                   f"→ 이 슬롯 중단 (이어서 누르면 순서가 어긋난다 · 화면 `_step` 에 저장)")
        return False

    def _menu_wait(self, c, want_open, sec):
        t0 = time.time()
        v = -1.0
        while time.time() - t0 < sec and not self._stop_flag:
            sh = self._menu_shot(c)
            if sh:
                v = menu_open_score(sh[0])
                if (v >= MENU_MATCH) == want_open:
                    return True, v
            time.sleep(random.uniform(0.15, 0.25))
        return False, v

    def _menu_pre(self, key, si, slot, j, c, coords):
        """☰ 이 칸을 누르기 전 — 'ok'(누른다) · 'skip'(안 누르고 지나간다) · 'abort'(그 슬롯 중단)."""
        try:
            if self._auto_guard(key, si, slot, j, c, coords) == "abort":   # 🏘🅰 마을에서 오토 안 누름 (2026-12-13)
                return "abort"
        except Exception:
            pass
        if not MENU_GUARD or not c:
            return "ok"
        sh = self._menu_shot(c)
        if not sh:
            return "ok"
        big, kx, ky, org = sh
        v = menu_open_score(big)
        if v < 0:
            return "ok"
        if self._menu_opener(coords, j, kx, ky, org):
            if v >= MENU_MATCH:
                self._rlog(f"[메뉴] {key} #{si+1:02d} {j+1}번 ☰ ≡ 메뉴가 **이미 열려 있다** ({v:.2f}) "
                           f"→ 누르면 닫히므로 안 누르고 다음 칸으로")
                return "skip"
            return "ok"
        if v < MENU_MATCH:
            return "ok"
        rx = (c[0] - org[0]) / kx
        if rx >= MENU_PANEL_X:
            return "ok"                      # 메뉴 판 안(또는 오른쪽 위)을 누른다 — 그대로
        # 메뉴가 열린 채로 메뉴 판 밖을 누르려 한다 → 순서가 어긋났다
        prev = None
        for jp in range(j - 1, max(-1, j - 3), -1):
            cp = coords[jp] if jp < len(coords) else None
            if cp:
                prx, pry = (cp[0] - org[0]) / kx, (cp[1] - org[1]) / ky
                if MENU_PANEL_X <= prx and not (prx >= 505 and pry <= 32):
                    prev = (jp, cp)
                break
        for tries in range(2):
            if prev and tries == 0:
                click_at(*prev[1])
                why = f"바로 앞 {prev[0]+1}번 메뉴 칸이 안 먹었다 → 그 칸을 한 번 더 눌렀다"
            else:
                click_at(int(org[0] + MENU_BTN[0] * kx), int(org[1] + MENU_BTN[1] * ky))
                why = "≡ 메뉴가 열린 채 남아 있다 → ✕ 로 닫았다"
            ok, v2 = self._menu_wait(c, False, MENU_OPEN_WAIT)
            if ok:
                self._rlog(f"[메뉴] {key} #{si+1:02d} {j+1}번 ☰ 누르기 전 메뉴가 열려 있었다 ({v:.2f}) — {why} "
                           f"({v2:.2f}) → 이어서 누른다")
                time.sleep(random.uniform(0.3, 0.6))
                return "ok"
        self._rlog(f"[메뉴] {key} #{si+1:02d} {j+1}번 ☰ ≡ 메뉴가 **안 닫힌다** ({v:.2f}) → 이 슬롯 중단 "
                   f"(이어서 누르면 순서가 어긋나 마을에서 오토를 누른다)")
        return "abort"

    def _menu_post(self, key, si, slot, j, c, coords):
        """☰ ≡ 를 여는 칸을 누른 뒤 — 메뉴가 열렸나. 안 열리면 다시 · 끝내 안 열리면 False (그 슬롯 중단)."""
        if not MENU_GUARD or not c:
            return True
        sh = self._menu_shot(c)
        if not sh or not self._menu_opener(coords, j, sh[1], sh[2], sh[3]):
            return True
        if menu_open_score(sh[0]) < 0:
            return True
        for tries in range(MENU_RETRY + 1):
            ok, v = self._menu_wait(c, True, MENU_OPEN_WAIT)
            if ok:
                if tries:
                    self._rlog(f"[메뉴] {key} #{si+1:02d} {j+1}번 ☰ ≡ 가 안 먹어 {tries}번 더 눌러 열렸다 ({v:.2f})")
                return True
            if tries < MENU_RETRY and not self._stop_flag:
                click_at(*c)
        self._rlog(f"[메뉴] {key} #{si+1:02d} {j+1}번 ☰ ≡ 를 {MENU_RETRY + 1}번 눌렀는데 **메뉴가 안 열린다** ({v:.2f}) "
                   f"→ 이 슬롯 중단 (이어서 누르면 마을에서 오토를 누른다)")
        return False

    @staticmethod
    def _slot_anchor(slot):
        """그 슬롯이 어느 클라인지 알려주는 기준 좌표 — 등록된 첫 좌표."""
        for c in ((slot or {}).get("coords") or []):
            if c:
                return c
        return None

    def _client_alive(self, slot):
        """그 슬롯의 리니지M 창이 아직 살아 있나 (2026-09-19 사용자 요청).

        클라가 팅기면 그 자리가 비는데, 그대로 좌표를 누르면 **뒤에 있던 다른 창**이
        눌려서 엉뚱한 일이 벌어진다. 그래서 누르기 전에 창이 있는지 보고,
        없으면 그 슬롯만 건너뛴다 (다른 슬롯은 그대로 계속).

        확인이 불가능하면 True — 막지 않는다 (기존 안전 규칙과 같다)."""
        c = self._slot_anchor(slot)
        if not c:
            return True
        try:
            from precise_click import game_window_at
            return game_window_at(int(c[0]), int(c[1])) is not None
        except Exception:
            return True

    def _omanst_try(self, key, si, slot, j):
        """🏢 **오만의탑 그 자리면 그림을 보고 정화를 고른다.** 골랐으면 True.

        골랐으면 부르는 쪽은 **좌표를 누르지 않는다** (이미 그 줄을 눌러 골라놨다).
        그림이 없거나 못 고르면 False → 예전처럼 좌표를 누른다.

        ⚠ **웨이브(`_do_one_click`)와 순차(`_run`) 양쪽에서 부른다.**
          한쪽만 걸면 슬롯을 여러 개 고를 때 그냥 좌표로 눌러버린다
          (2026-10-15 실제로 그랬다: 1·5·9·13번을 돌렸는데 전부 그냥 클릭)."""
        try:
            if key != OMANST_KEY or j != OMANST_PICK_IDX:
                return False
            if not os.path.exists(omanst_img_path()):
                return False
            anc = self._slot_anchor(slot)
            if not anc:
                return False
            try:
                self._focus_client(si, anc)
                time.sleep(random.uniform(0.25, 0.45))
                self._last_focus = si
            except Exception:
                pass
            # 📷 **층을 고른 직후의 화면을 남긴다** (2026-11-05).
            #    왼쪽 '층 목록' 과 오른쪽 '퀘스트 세 줄' 이 같이 찍힌다 —
            #    "왜 5층만 고르냐" 를 눈으로 짚는 유일한 통로다.
            #    `%LOCALAPPDATA%\MoonAI\click_templates\_omanst\`
            self._omanst_shot(si, anc, slot)
            if not self._omanst_floor_verify(key, si, slot, anc):
                self._rlog(u"[오만의탑] 🚫 #%02d 정한 층이 아니라 **정화를 고르지 않는다** (엉뚱한 층을 받느니 안 받는다)" % (si + 1))
                return True
            ok = bool(omanst_pick(self, anc, slot, log=self._rlog))
            if not ok:
                # 🚫 **그 자리에서는 좌표를 절대 누르지 않는다.**
                #    등록된 클릭24 는 '3번째 줄' 고정이라, 그 줄이 정복이면
                #    **정복이 선택된다** (2026-10-15 사용자: "왜 정복을 선택하는 거야").
                #    못 골랐으면 그냥 지나간다 — 수락이 회색이라 아무 일도 안 난다.
                self._rlog("[오만의탑] ⚠ 못 골랐다 — 좌표는 누르지 않고 지나간다 "
                           "(정복·생존을 누르느니 아무것도 안 누른다)")
            return True
        except Exception as e:
            try:
                self._rlog(f"[오만의탑] 고르기 오류 — {e} · 좌표는 누르지 않는다")
            except Exception:
                pass
            return True

    def _omanst_floor_verify(self, key, si, slot, anc):
        """🏢🔎 골라진 층이 슬롯에 정한 층인가 → True(맞음·모름=예전처럼 고른다) / False(다시 눌러도 다른 층)."""
        try:
            fl, _fw = omanst_floor_src(slot)
            if not OMANST_FLOOR_CHECK or not fl:
                return True
            redo = False
            for t in range(6):
                if self._stop_flag:
                    return False
                got = grab_window(anc)
                seen, a, b2 = omanst_floor_seen(got[0] if got else None)
                if seen is None:
                    if t < 2 or (redo and t < 5):
                        time.sleep(random.uniform(0.4, 0.6))
                        continue
                    self._rlog(u"[오만의탑] 🔎 #%02d 골라진 층을 못 읽었다 (밝기 %.0f/%.0f) → 예전처럼 고른다 (%d층 · %s)"
                               % (si + 1, a, b2, fl, _fw))
                    return True
                if seen == fl:
                    self._rlog(u"[오만의탑] 🔎 #%02d **%d층** 골라진 것 확인 (밝기 %.0f/%.0f)%s"
                               % (si + 1, fl, a, b2, u" · 다시 눌러서 맞췄다" if redo else u""))
                    return True
                if redo:
                    self._rlog(u"[오만의탑] 🔎 #%02d 층 줄을 다시 눌렀는데도 **%d층** 이 골라져 있다 (정한 층 %d층 · %s)"
                               % (si + 1, seen, fl, _fw))
                    return False
                self._rlog(u"[오만의탑] 🔎 #%02d 골라진 층이 **%d층** 이다 — 정한 층은 %d층 (%s) → 층 줄을 한 번 더 누른다"
                           % (si + 1, seen, fl, _fw))
                if not self._omanst_floor_click(key, si, slot, OMANST_FLOOR_IDX):
                    return False
                redo = True
                time.sleep(random.uniform(0.9, 1.4))
            return False
        except Exception as e:
            try:
                self._rlog(u"[오만의탑] 🔎 층 확인 오류 — %s · 예전처럼 고른다" % e)
            except Exception:
                pass
            return True

    def _omanst_shot(self, si, anc, slot, keep=24):
        """📷 지배석 창을 통째로 저장한다 (칸24 직전 = 층을 고른 직후).

        **아무것도 클릭하지 않는다.** PrintWindow 라 가려져 있어도 정확하다.
        최근 `keep` 장만 남긴다."""
        try:
            import os, time as _t, cv2, numpy as _np
            got = grab_window(anc)
            if not got:
                return
            big = got[0]
            d = os.path.join(os.environ.get("LOCALAPPDATA", BASE),
                             "MoonAI", "click_templates", "_omanst")
            os.makedirs(d, exist_ok=True)
            nm = "%s_%02d_%s.png" % (_t.strftime("%m%d_%H%M%S"), si + 1,
                                     (slot.get("name") or "").replace(" ", "")[:12])
            p = os.path.join(d, nm)
            ok, buf = cv2.imencode(".png", big)      # 한글 경로 대비
            if ok:
                buf.tofile(p)
            old = sorted(os.path.join(d, f) for f in os.listdir(d)
                         if f.endswith(".png"))
            for q in old[:-keep]:
                try:
                    os.remove(q)
                except Exception:
                    pass
        except Exception:
            pass

    def _preset_by_name(self, key, pname):
        """프리셋 전체 이름('악몽의섬 주홍이 48%')으로 찾기 → (번호, 프리셋)."""
        for pi in range(len(self._presets(key))):
            if self._preset_full(key, pi) == pname:
                return pi, self._presets(key)[pi]
        return None, None

    def _swap_cells(self, key, si, slot, pname, lo, hi):
        """🔁 그 프리셋의 **칸 lo~hi 설정만** 이 슬롯에 적용한다 → 됐으면 True.

        **이름·다른 칸·⏰·ON/OFF 는 건드리지 않는다.**
        🚫 Tk 를 부르지 않는다 — 실행은 다른 스레드라 위젯을 만지면 멈춘다.
        🚫 녹화는 지우지 않고 `recs_off` 로 숨긴다 (2026-08-10 절대 규칙)."""
        pi, pr = self._preset_by_name(key, pname)
        if pr is None:
            self._rlog(u"[전환] %s #%02d 프리셋 '%s' 를 못 찾았다" % (key, si + 1, pname))
            return False
        items = pr.get("items") or {}
        rects = self._client_rects_by_slot()
        if not rects and not pr.get("abs"):
            self._rlog(u"[전환] %s #%02d 리니지M 창을 못 찾아 좌표를 못 맞춘다" % (key, si + 1))
            return False
        nclk = clicks_for(key)
        cs = slot.setdefault("coords", [])
        while len(cs) < nclk:
            cs.append(None)
        ds = slot.setdefault("dirs", [])
        while len(ds) < nclk:
            ds.append(None)
        rc = slot.setdefault("recs", {})
        ra = slot.setdefault("rasta", {})
        done = []
        for j in range(lo - 1, hi):
            it = items.get(str(j))
            if not it:
                continue                      # 그 프리셋이 안 건드리는 칸 — 그대로 둔다
            act = it.get("act")
            if act in RASTA_MODES:            # 🖼 그림 · 👁 확인 · 🃏 카드
                _r1 = {"mode": act, "pick": it.get("pick") or "top"}
                if it.get("off"):
                    _r1["off"] = list(it["off"])
                ra[str(j)] = _r1
                if act in ("img", "see") and rc.get(str(j)):     # ⏺ 옛 녹화는 숨긴다 (2026-11-14)
                    slot.setdefault("recs_off", {})[str(j)] = rc.pop(str(j))
                    done.append(u"%d🖼(옛 녹화 숨김)" % (j + 1))
                    continue
                done.append(u"%d%s" % (j + 1, u"🖼"))
                continue
            ra.pop(str(j), None)              # 좌표/녹화 칸이면 그림 설정은 지운다
            if act == "rec":
                cs[j] = None
                ds[j] = None
                # 🚨 **그 슬롯 클라로 옮긴다** (2026-11-14). 프리셋 녹화는 기준슬롯(src)에서
                #    찍은 절대좌표다. 그대로 넣으면 **늘 그 기준 클라를 누른다** —
                #    라스타바드가 잠겨 악몽의섬으로 바뀌었다가 **되돌아온 슬롯**은
                #    칸27 의 [확인] 을 다른 클라에 눌러 그 뒤가 전부 어긋났다
                #    (라스타바드는 토 07시에 열린다 → 그 전에 돈 라바 슬롯이 전부 이 길을 탔다).
                #    `_apply_preset` 은 11-07 에 고쳤는데 여기만 빠져 있었다.
                _ev1, _ok1 = self._rec_item_ev(it, pr, rects, si)
                if not _ok1:
                    self._rlog(u"[전환] %s #%02d 칸%d 녹화를 못 옮겼다 (창을 못 찾음)"
                               % (key, si + 1, j + 1))
                    return False
                rc[str(j)] = _ev1
                (slot.get("recs_off") or {}).pop(str(j), None)
                done.append(u"%d⏺%d" % (j + 1, len(rc[str(j)])))
            elif act == "del":
                cs[j] = None
                ds[j] = None
                if rc.get(str(j)):
                    slot.setdefault("recs_off", {})[str(j)] = rc.pop(str(j))
                done.append(u"%d✖" % (j + 1))
            else:                             # mov — 좌표 클릭
                rel = it.get("rel") or [0, 0]
                if rects and not pr.get("abs"):
                    # 📐 기준 창 크기가 적혀 있으면 비율로 맞춘다 (`_apply_preset` 과 같은 규칙)
                    _L, _T, _R, _B = rects[si][0], rects[si][1], rects[si][2], rects[si][3]
                    _bw = it.get("bw") or pr.get("bw")
                    _bh = it.get("bh") or pr.get("bh")
                    if _bw and _bh:
                        cs[j] = [int(round(rel[0] * (_R - _L) / float(_bw))) + _L,
                                 int(round(rel[1] * (_B - _T) / float(_bh))) + _T]
                    else:
                        cs[j] = [rel[0] + _L, rel[1] + _T]
                else:
                    cs[j] = [rel[0], rel[1]]
                ds[j] = None
                if rc.get(str(j)):            # 다른 프리셋이 넣어둔 녹화는 숨긴다
                    slot.setdefault("recs_off", {})[str(j)] = rc.pop(str(j))
                done.append(u"%d↗" % (j + 1))
        if not ra:
            slot.pop("rasta", None)
        # ⏰ 바꿔 탄 곳의 간격으로 (라바 4시간 ↔ 악몽의섬 2시간 · 2026-11-21 사용자 — 꼭 기억)
        #    🚫 ⏰ 가 꺼진 슬롯(repeat_h 0)은 켜지 않는다
        try:
            _vh = self._ver_h(key, slot)
            if _vh and int(slot.get("repeat_h") or 0) and int(slot.get("repeat_h") or 0) != _vh:
                self._rlog(u"[반복] %s #%02d 칸을 바꿔 타서 ⏰ 간격 %s시간 → %d시간"
                           % (key, si + 1, slot.get("repeat_h"), _vh))
                slot["repeat_h"] = _vh
        except Exception:
            pass
        save_cfg(self.cfg)
        self._rlog(u"[전환] %s #%02d → '%s' 의 칸%d~%d 적용: %s"
                   % (key, si + 1, pname, lo, hi, u" ".join(done) or u"바뀐 칸 없음"))
        return True

    @staticmethod
    def _rec_sig(ev):
        """녹화의 '모양' — 시각·종류·키 (마우스 좌표는 클라마다 달라서 뺀다)."""
        out = []
        for e in (ev or []):
            try:
                t = str(e[1])
                out.append((round(float(e[0]), 2), t,
                            e[2] if t in ("kd", "ku") else None))
            except Exception:
                out.append(None)
        return out

    def _rasta_diff(self, slot, ship):
        """🚢 이 슬롯의 칸27~34 가 배포판(라스타바드)과 **다른 곳** — 같으면 빈 목록."""
        out = []
        ra = slot.get("rasta") or {}
        rc = slot.get("recs") or {}
        cs = slot.get("coords") or []
        lo, hi = CARD_SWAP_CELLS
        for j in range(lo - 1, hi):
            k = str(j)
            it = (ship or {}).get(k)
            if not it:
                continue
            act = it.get("act")
            if act in ("img", "see"):
                r = ra.get(k) or {}
                if r.get("mode") != act:
                    out.append(u"칸%d(%s 아님)" % (j + 1, u"그림" if act == "img" else u"확인"))
                elif ((r.get("pick") or "top") != (it.get("pick") or "top")
                      or [int(x) for x in (r.get("off") or [0, 0])]
                      != [int(x) for x in (it.get("off") or [0, 0])]):
                    out.append(u"칸%d(📍 다름)" % (j + 1))
                elif rc.get(k):
                    out.append(u"칸%d(옛 녹화)" % (j + 1))
            elif act == "rec":
                if ra.get(k):
                    out.append(u"칸%d(그림 설정이 남음)" % (j + 1))
                elif not rc.get(k):
                    out.append(u"칸%d(녹화 없음)" % (j + 1))
                elif self._rec_sig(rc.get(k)) != self._rec_sig(it.get("ev")):
                    out.append(u"칸%d(녹화 다름)" % (j + 1))
            elif act == "del":
                if ra.get(k) or rc.get(k) or (j < len(cs) and cs[j]):
                    out.append(u"칸%d(비어야 한다)" % (j + 1))
        return out

    def _card_note(self, key, si, cname):
        """💊 이 슬롯이 방금 누른 카드(=갈 던전)를 기억한다."""
        try:
            if not hasattr(self, "_card_now"):
                self._card_now = {}
            self._card_now[(key, si)] = (str(cname or ""), time.time())
        except Exception:
            pass

    def _pot_xy(self, key, si, slot, j, c):
        """💊 물약 퍼센트 칸이면 — 이 캐릭이 지금 가는 던전에 고른 퍼센트 자리로 (x 만) → 누를 좌표.
        고른 것이 없거나 던전을 모르거나 창을 못 찾으면 **c 그대로** (프리셋대로)."""
        try:
            if POT_PCT_CELL.get(key) != j or not c:
                return c
            m = slot.get("pot_pct") or {}
            if not m:
                return c
            cn, t0 = (getattr(self, "_card_now", {}) or {}).get((key, si), ("", 0.0))
            if not cn or time.time() - t0 > POT_PCT_FRESH:
                if m:
                    self._rlog(u"[물약] 💊 %s #%02d 던전별 물약이 있지만 이번에 간 던전을 모른다 → 프리셋대로"
                               % (key, si + 1))
                return c
            pct = m.get(cn)
            if pct not in POT_PCT_X:
                return c
            import win32gui
            box = []

            def cb(h, _):
                try:
                    if win32gui.IsWindowVisible(h) and not win32gui.IsIconic(h) \
                            and win32gui.GetWindowText(h).startswith("리니지M l"):
                        l_, t_, r_, b_ = win32gui.GetClientRect(h)
                        x0, y0 = win32gui.ClientToScreen(h, (0, 0))
                        if r_ > 100 and x0 <= c[0] < x0 + r_ and y0 <= c[1] < y0 + b_:
                            box.append((x0, y0, r_, b_))
                except Exception:
                    pass
                return True
            win32gui.EnumWindows(cb, None)
            if not box:
                self._rlog(u"[물약] 💊 %s #%02d '%s' %d%% 를 골랐지만 그 클라 창을 못 찾았다 → 프리셋대로"
                           % (key, si + 1, cn, pct))
                return c
            x0, y0, w, h = box[0]
            rx = (c[0] - x0) * float(POT_PCT_W) / w
            cur = 82 if rx >= POT_PCT_CUT else 48
            if cur == pct:
                self._rlog(u"[물약] 💊 %s #%02d '%s' → %d%% (프리셋도 %d%% · 그대로)" % (key, si + 1, cn, pct, cur))
                return c
            nx = int(round(x0 + (POT_PCT_X[pct] + random.uniform(-2, 2)) * w / float(POT_PCT_W)))
            self._rlog(u"[물약] 💊 %s #%02d '%s' 로 간다 → 칸%d 물약 %d%% → **%d%%** (x %d→%d · 프리셋은 그대로)"
                       % (key, si + 1, cn, j + 1, cur, pct, c[0], nx))
            return [nx, c[1]]
        except Exception as e:
            try:
                self._rlog(u"[물약] 💊 %s #%02d 던전별 물약 확인 실패 %r → 프리셋대로" % (key, si + 1, e))
            except Exception:
                pass
            return c

    def _set_pot_pct(self, key, idx, dest, v):
        """💊 그 슬롯이 그 던전에 갈 때 물약 퍼센트 — 0 이면 프리셋대로."""
        slot = self.cfg[key][idx]
        m = dict(slot.get("pot_pct") or {})
        if int(v) in POT_PCT_X:
            m[dest] = int(v)
        else:
            m.pop(dest, None)
        if m:
            slot["pot_pct"] = m
        else:
            slot.pop("pot_pct", None)
        save_cfg(self.cfg)
        self._refresh_pot_btns(key)
        _t = (u"%d%%" % int(v)) if int(v) in POT_PCT_X else u"프리셋대로"
        _all = u", ".join(u"%s %d%%" % (k, m[k]) for k in (POT_PCT_DESTS.get(key) or []) if k in m)
        self._status.set(u"💊 #%02d '%s' 갈 때 물약 = %s  (이 캐릭: %s)" % (idx + 1, dest, _t, _all or u"전부 프리셋대로"))
        self._rlog(u"💊 %s #%02d '%s' 물약 = %s (사용자)" % (key, idx + 1, dest, _t))

    def _refresh_pot_btns(self, key):
        """💊 슬롯마다 지금 쓸 물약을 한 줄로 적는다."""
        slots = self.cfg.get(key, [])
        for i, b in enumerate(getattr(self, "_pot_btns", {}).get(key, [])):
            if i >= len(slots):
                break
            try:
                now = pot_now(key, slots[i])
                b.config(text=pot_text(now),
                         bg=POT_COLORS.get(now, "#6c3483" if now == u"직접" else "#95a5a6"))
            except Exception:
                pass

    def _cycle_pot(self, key, idx):
        """💊 버튼 한 번 = 다음 묶음 (전부 48 → 악라만 82 → 전부 82)."""
        now = pot_now(key, self.cfg[key][idx])
        if now in (None, u"빈칸"):
            self._status.set(u"💊 #%02d 는 물약 칸이 없는 프리셋이라 못 고릅니다 — 주홍이 48%% 프리셋을 먼저 눌러 주세요"
                             % (idx + 1))
            return
        self._set_pot_combo(key, idx, pot_next(now))

    def _set_pot_combo(self, key, idx, combo):
        slot = self.cfg[key][idx]
        m = pot_combo_map(key, slot, combo)
        if m:
            slot["pot_pct"] = m
        else:
            slot.pop("pot_pct", None)
        save_cfg(self.cfg)
        self._refresh_pot_btns(key)
        self._status.set(u"💊 #%02d 물약 = %s  (테아티 = 테베·아틀·티칼·해적섬 · 악라 = 악몽의섬·라바)"
                         % (idx + 1, pot_text(combo)))
        self._rlog(u"💊 %s #%02d 물약 = %s (사용자)" % (key, idx + 1, pot_text(combo)))

    def _potion_keep_jh(self, key, targets):
        """💊 악몽의섬 물약 칸이 주홍이 줄이 아니면 주홍이로 맞춘다 (2026-11-28) → 고친 슬롯 수.
        🚫 그 클라 창 밖을 가리키는 좌표·빈 칸은 건드리지 않는다. 창을 못 찾으면 아무것도 안 한다."""
        spec = POTION_KEEP_JH.get(key)
        if not spec or not targets:
            return 0
        j, yj, ycut = spec
        try:
            rects = self._client_rects_by_slot()
        except Exception:
            rects = None
        if not rects:
            self._rlog(u"[물약] 💊 %s 리니지M 창을 못 찾아 물약 확인을 건너뛴다" % key)
            return 0
        fixed = []
        for si, slot in targets:
            try:
                if si >= len(rects):
                    continue
                L_, T_, R_, B_ = rects[si][0], rects[si][1], rects[si][2], rects[si][3]
                cs = slot.get("coords") or []
                c = cs[j] if j < len(cs) else None
                nm = (slot.get("name") or "")
                why = []
                if c and L_ <= c[0] < R_ and T_ <= c[1] < B_ and B_ > T_:
                    ry = (c[1] - T_) * 307.0 / (B_ - T_)
                    if ry < ycut:
                        ny = int(round(T_ + yj * (B_ - T_) / 307.0))
                        why.append(u"칸%d y %d→%d" % (j + 1, c[1], ny))
                        cs[j] = [c[0], ny]
                if u"빨갱이" in nm:
                    slot["name"] = nm.replace(u"빨갱이", u"주홍이")
                    why.append(u"이름 '%s'→'%s'" % (nm, slot["name"]))
                if why:
                    fixed.append(u"#%02d %s" % (si + 1, u" · ".join(why)))
            except Exception:
                continue
        if fixed:
            try:
                save_cfg(self.cfg)
            except Exception:
                pass
            self._rlog(u"[물약] 💊 %s 물약이 주홍이가 아니어서 **주홍이로 맞췄다** — %s"
                       % (key, u" | ".join(fixed)))
        return len(fixed)

    def _rasta_align(self, key, targets):
        """🚢 로컬 — 이번에 돌 **라스타바드 슬롯**이 배포판과 다르면 돌리기 전에 맞춘다 → 맞춘 수.

        프리셋을 슬롯마다 다시 누를 필요가 없다. 칸27~34 만 바꾼다 (`_swap_cells`) —
        이름·앞 칸·물약·⏰·ON/OFF 는 그대로. 녹화는 지우지 않고 `recs_off` 로 숨긴다.
        🚫 메인에서는 하지 않는다. 🚫 악몽의섬·해적섬 슬롯은 건드리지 않는다.
        🚫 잠겨서 악몽의섬으로 바꿔 타는 중인 슬롯(`auto_home`)은 건드리지 않는다 —
           되돌아올 때 `_swap_cells` 가 배포판 프리셋으로 넣는다."""
        n = 0
        try:
            if not (RASTA_ALIGN_ON and PRESET_SHIP_ON) or key != RASTA_KEY or is_main_pc():
                return 0
            d = preset_ship_load()
            if not d or d.get("key") != key:
                return 0
            ship = (d.get("floors") or {}).get("라스타바드")
            if not ship:
                return 0
            lo, hi = CARD_SWAP_CELLS
            for si, slot in targets:
                try:
                    if not slot_is_rasta(slot) or (slot.get("auto_home") or "").strip():
                        continue
                    df = self._rasta_diff(slot, ship)
                    if not df:
                        continue
                    #   그 슬롯 이름의 프리셋 — 없으면 라스타바드 층의 첫 프리셋 (칸27~34 는 층이 같으면 같다)
                    pname = (slot.get("name") or "").strip()
                    _pi, _pr = self._preset_by_name(key, pname)
                    if _pr is None or (_pr.get("floor") or "").strip() != "라스타바드":
                        pname = ""
                        for _i2, _p2 in enumerate(self._presets(key)):
                            if (_p2.get("floor") or "").strip() == "라스타바드":
                                pname = self._preset_full(key, _i2)
                                break
                    if not pname:
                        self._rlog(u"[프리셋] ⚠ %s #%02d 라스타바드 프리셋을 못 찾아 맞추지 못했다 (%s)"
                                   % (key, si + 1, u" ".join(df)))
                        continue
                    self._rlog(u"[프리셋] 🚢 %s #%02d 라스타바드 슬롯이 **옛 구성**이다 (%s) "
                               u"→ 배포판(%s)으로 맞춘다" % (key, si + 1, u" ".join(df), d.get("ver")))
                    if self._swap_cells(key, si, slot, pname, lo, hi):
                        n += 1
                        left = self._rasta_diff(slot, ship)
                        if left:
                            self._rlog(u"[프리셋] ⚠ %s #%02d 맞춘 뒤에도 다르다: %s"
                                       % (key, si + 1, u" ".join(left)))
                except Exception as e:
                    self._rlog(u"[프리셋] ⚠ %s #%02d 맞추다 오류: %s" % (key, si + 1, str(e)[:80]))
        except Exception as e:
            try:
                self._rlog(u"[프리셋] ⚠ 라스타바드 슬롯 맞추기 오류: %s" % str(e)[:80])
            except Exception:
                pass
        return n

    def _omanst_floor_click(self, key, si, slot, j):
        """🏢 오만의탑 칸23 — 슬롯이 고른 **갈 층** 줄을 눌렀으면 True.

        드롭다운이 '안함' 이면 False → 예전처럼 등록된 좌표를 누른다.
        ⚠ **웨이브(`_do_one_click`)와 순차(`_run`) 양쪽에서 부른다** —
          한쪽만 걸면 '개별은 되는데 전체실행은 안 된다' 가 또 생긴다
          (2026-10-05·10-10·10-15 에 같은 종류로 세 번 당했다)."""
        try:
            if key != OMANST_KEY or j != OMANST_FLOOR_IDX:
                return False
            fl, _why = omanst_floor_src(slot)
            if not fl:
                return False
            anc = self._slot_anchor(slot)
            if not anc:
                self._rlog(u"[오만의탑] ⚠ #%02d 등록된 좌표가 하나도 없어 "
                           u"어느 클라인지 모른다 — %d층 을 누르지 못했다"
                           % (si + 1, fl))
                return False
            pres = (self.cfg.get("_presets") or {}).get(key) or []
            x, y, how = omanst_floor_point(anc, fl, pres)
            # 🎯 **x 는 등록된 칸23 것을 그대로 쓴다 — y(층)만 바꾼다.**
            #    층 목록에서 x 는 '어느 칸' 이 아니라 그냥 줄 안의 가로 위치라
            #    사용자가 찍어둔 x 가 가장 안전하다 (실측: 계산 x 가 등록값과
            #    최대 6px 차이 — 줄 간격 22.5px 에는 영향 없지만 굳이 바꿀 이유가 없다).
            try:
                _c0 = slot.get("coords") or []
                if len(_c0) > j and _c0[j] and x is not None:
                    x = int(_c0[j][0])
                    how += u" · x 는 등록 좌표 그대로"
            except Exception:
                pass
            if x is None:
                self._rlog(u"[오만의탑] ⚠ #%02d %d층 자리를 계산하지 못했다 (%s) "
                           u"— 등록된 좌표를 그대로 누른다" % (si + 1, fl, how))
                return False
            try:
                self._focus_client(si, anc)
                time.sleep(random.uniform(0.25, 0.45))
                self._last_focus = si
            except Exception:
                pass
            click_at(x, y)
            _c = slot.get("coords") or []
            _old = _c[j] if j < len(_c) else None
            # 🗒 등록된 칸23 이 **몇 층 자리였는지** 같이 남긴다 — 이름과 어긋나면
            #    그게 '프리셋 번호가 밀린' 증거다 (2026-11-05 로컬 사고).
            _was = u""
            if _old:
                try:
                    import ctypes, ctypes.wintypes
                    from precise_click import game_window_at
                    _h2 = game_window_at(int(anc[0]), int(anc[1]))
                    _r2 = ctypes.wintypes.RECT()
                    ctypes.windll.user32.GetWindowRect(_h2, ctypes.byref(_r2))
                    _ky = (_r2.bottom - _r2.top) / OMANST_FLOOR_H
                    _yin = (_old[1] - _r2.top) / _ky
                    _fwas = 3 + (OMANST_FLOOR_Y3 - _yin) / OMANST_FLOOR_DY
                    _was = (u" · 등록 좌표 (%d,%d) 는 **%.1f층 자리**였다%s"
                            % (_old[0], _old[1], _fwas,
                               u" 🚨 어긋남" if abs(_fwas - fl) > 0.5 else u""))
                except Exception:
                    _was = u" · 등록 좌표 (%d,%d) 는 쓰지 않았다" % (_old[0], _old[1])
            self._rlog(u"[오만의탑] 🏢 #%02d **%d층** 줄을 눌렀다 (%d,%d) · %s에서 읽음 · %s%s"
                       % (si + 1, fl, x, y, _why, how, _was))
            return True
        except Exception as e:
            try:
                self._rlog(u"[오만의탑] 층 고르기 오류 — %s · 등록된 좌표를 누른다" % e)
            except Exception:
                pass
            return False

    # 🔄 '이미 던전 안' 으로 보고 **그 슬롯을 통째로 건너뛸 때** 쓰는 기준.
    #    평소 장소 판정(PLACE_MATCH 0.75)보다 훨씬 엄격해야 한다 — 실측 2026-11-05:
    #      진짜 던전 안 0.98~1.00  ·  HUD 가 펼쳐져 이름이 안 보일 때 0.75~0.78
    RESYNC_IN_MATCH = 0.90
    RESYNC_IN_RATIO = 1.25

    def _slot_card_name(self, key, slot):
        """그 슬롯이 갈 카드 이름 (없으면 \"\") — `_card_do` 와 같은 순서."""
        try:
            _ver = self._slot_ver(key, slot)
            byv = (CARD_BY_VER.get(key) or {}).get(_ver) or ""
            if byv:
                return byv
            nm = (slot.get("card") or "").strip()
            return nm or (CARD_DEFAULT.get(key) or "").strip()
        except Exception:
            return ""

    def _slot_resync(self, key, si, slot, coords, name=""):
        """🔄 **지금 화면을 보고 시작할 칸을 정한다** → 건너뛸 칸 수.

        돌려주는 값:
            0    평소대로 칸1부터 (기본 · 애매하면 언제나 이것)
            n>0  앞 n칸을 건너뛰고 n+1번 칸부터
            -1   **이미 그 던전 안** — 이 슬롯은 아무것도 하지 않는다

        🚫 **확실할 때만** 건너뛴다. 그림이 없거나 점수가 낮으면 0 을 돌려준다."""
        try:
            cell = CARD_CELL.get(key)          # 카드를 누르는 칸 (1부터)
            anc = self._slot_anchor(slot)
            if not anc:
                return 0
            # ② 이미 그 던전 안인가 — **아주 엄격하게**.
            #    🚨 건너뛰기는 **그 슬롯을 통째로 안 돌리는** 위험한 결정이라
            #       평소 기준(PLACE_MATCH 0.75)으로는 절대 안 된다.
            #       실측 2026-11-05: 진짜 던전 안 **0.98~1.00**,
            #       HUD 가 펼쳐져 장소 이름이 안 보일 때 잡음 **0.75~0.78**
            #       → 0.75 로 보면 15슬롯이 전부 '던전 안' 으로 오판했다.
            #    그래서 ① 점수 ≥ RESYNC_IN_MATCH ② 2등의 RESYNC_IN_RATIO 배 이상
            #    ③ 1등이 그 던전 — 셋을 다 넘어야 인정한다.
            # 🗡 **라스타바드 슬롯은 따로 본다** (2026-11-14 실측).
            #    사용자가 #04 를 라스타바드 프리셋으로 바꿔 실행했는데, 그 캐릭이 **티칼사원**
            #    에서 사냥 중이라 '이미 (악몽의섬) 던전 안' 으로 보고 **통째로 건너뛰었다**
            #    (= "라바로 하면 아무것도 안 해버리고"). 악몽의섬 장소그림(테베·티칼·아틀란티스·
            #    악몽의 섬·해적섬)은 라스타바드 슬롯의 **목적지가 아니다.**
            #    라스타바드 슬롯의 '이미 안' 은 👁 확인 칸(지하 통제실)이 보일 때뿐이다.
            #    못 보면 평소대로 칸1부터 — 흐름이 귀환으로 시작하므로 어디에 있든 안전하다.
            _rv = False
            try:
                _rv = (key == RASTA_KEY
                       and self._slot_ver(key, slot) == "라스타바드")
            except Exception:
                _rv = False
            if _rv:
                try:
                    for _k3, _v3 in sorted((slot.get("rasta") or {}).items(),
                                           key=lambda kv: int(kv[0])):
                        if (_v3 or {}).get("mode") != RASTA_SEE:
                            continue
                        _j3 = int(_k3)
                        _rs3 = rasta_short(key, slot, _j3)
                        if _rs3 == "skip":
                            continue
                        if _rs3 == "see":             # 🗡 첫 포털만 → 지하 결투장 이름
                            _j3 = RASTA_DUEL_IMG - 1
                        if not os.path.exists(rasta_img_path(_j3)):
                            continue
                        _x3, _y3, _s3 = rasta_find(_j3, anc)
                        if _x3 is not None:
                            self._rlog(u"[시작맞춤] %s #%02d 🗡 **이미 라스타바드 안**이다 "
                                       u"(%d번 칸 그림 %.2f) → 이 슬롯은 건너뛴다"
                                       % (key, si + 1, _j3 + 1, _s3))
                            return -1
                except Exception:
                    pass
            try:
                if place_list(key) and not _rv:
                    sc = place_scores(DUN_KEYS, anc) or {}
                    v = sc.get(key, -1.0)
                    others = sorted((x for k2, x in sc.items() if k2 != key),
                                    reverse=True)
                    second = others[0] if others else 0.0
                    ratio = (v / second) if second > 0 else 9.9
                    if (v >= self.RESYNC_IN_MATCH and ratio >= self.RESYNC_IN_RATIO
                            and v >= max(sc.values())):
                        self._rlog(u"[시작맞춤] %s #%02d **이미 던전 안**이다 "
                                   u"(%.2f · 2등 %.2f · %.2f배) → 이 슬롯은 건너뛴다"
                                   % (key, si + 1, v, second, ratio))
                        return -1
            except Exception:
                pass
            # 🚪 **던전 입구에 서 있나** → 칸1~6 은 이미 지난 자리, **입장(칸7)부터**.
            #    실측 2026-11-05 정상 흐름(#01): 칸1~5 월드던전 화면 · 칸6 카드 ·
            #    **칸7 입장**(누르고 53초 로딩) · 칸8~ 던전 안.
            #    입구에서 칸1부터 누르면 월드던전이 안 열려 **엉뚱한 곳을 눌러
            #    더 깊이 들어간다** (11-05 에 실제로 그렇게 됐다).
            if cell and cell < len(coords):
                try:
                    if place_list(ENTRANCE_KEY):
                        _ev = place_in_dungeon(ENTRANCE_KEY, anc)[1]
                        if _ev >= self.RESYNC_IN_MATCH:
                            self._rlog(u"[시작맞춤] %s #%02d **던전 입구**에 있다 "
                                       u"(%.2f) → 앞 %d칸을 건너뛰고 %d번 칸"
                                       u"(입장)부터 간다"
                                       % (key, si + 1, _ev, cell, cell + 1))
                            self._status.set(u"🚪 [%s] 입구에 있어 %d번 칸(입장)"
                                             u"부터 갑니다" % (name, cell + 1))
                            return cell
                except Exception:
                    pass
            # ① 갈 카드가 이미 화면에 보이나 → 그 칸부터 시작
            if cell and 1 < cell <= len(coords):
                cname = self._slot_card_name(key, slot)
                if cname and os.path.exists(card_img_path(cname)):
                    x, y, v = card_find(cname, anc)
                    if x is not None:
                        self._rlog(u"[시작맞춤] %s #%02d '%s' 카드가 **이미 보인다** "
                                   u"(%.2f) → 앞 %d칸을 건너뛰고 %d번 칸부터 간다"
                                   % (key, si + 1, cname, v, cell - 1, cell))
                        self._status.set(u"🔄 [%s] '%s' 가 이미 떠 있어 "
                                         u"%d번 칸부터 갑니다" % (name, cname, cell))
                        return cell - 1
        except Exception as e:
            self._rlog(u"[시작맞춤] %s #%02d 확인 중 오류 %s — 평소대로 칸1부터"
                       % (key, si + 1, e))
        return 0

    def _wake_skip1(self, si, slot, name=""):
        """좌표1 을 **건너뛸까** → 깨어 있으면 True.

        좌표1 은 '절전모드 해제' 버튼이라, 깨어 있을 때 누르면 그 자리는
        게임 배경이다 → **캐릭터가 그쪽으로 걸어간다.**
        ⚠ 그림이 없거나 못 보면 False(= 예전처럼 누른다). 안전한 쪽으로 둔다."""
        try:
            anc = self._slot_anchor(slot)
            if not anc:
                return False
            asleep, v = sleep_seen(anc)
            if asleep:
                return False                      # 자고 있다 → 눌러서 깨운다
            self._rlog(f"😴 {si+1:02d} [{name}] 이미 깨어 있다 (일치도 {v:.2f}) "
                       f"→ 좌표1(절전해제)은 누르지 않고 좌표2부터 간다")
            return True
        except Exception:
            return False

    def _do_one_click(self, key, si, slot, j, lbl, move_set, tag=""):
        """슬롯의 j번째 자리 1개 실행 (드래그/방향키/클릭/녹화). 실행했으면 True."""
        name   = slot.get("name", f"#{si+1}")
        coords = slot.get("coords", [])
        dirs   = slot.get("dirs") or []
        recs   = slot.get("recs") or {}
        self._rasta_step_note(key, si, slot, j, coords)   # 🩺 라바 지나온 화면 (순차와 한 쌍)
        d_ = dirs[j] if j < len(dirs) else None
        if d_ and d_[0] == "⏺":
            d_ = None
        c = coords[j] if j < len(coords) else None
        rec = self._rec_here(key, si, slot, j, recs.get(str(j)))
        did = False
        # 🅰 라스타바드 마지막 [AUTO] — 슬롯에 그 칸이 비어 있으면 코드 기본 자리 (2026-11-14).
        #    ⚠ 순차(`_run`)의 같은 처리와 **한 쌍이다.**
        if not c and not d_ and not rec:
            c = self._rasta_auto_xy(key, si, slot, j)
        c = self._pot_xy(key, si, slot, j, c)      # 💊 던전별 물약 퍼센트 (고른 슬롯만 · 순차와 한 쌍)
        # 😴 **좌표1 은 '절전모드 해제' 버튼** — 깨어 있으면 누르지 않는다.
        #    ⚠ 순차(`_run`)의 같은 자리와 **한 쌍이다** — 한쪽만 고치면
        #      '개별은 되는데 전체실행은 안 된다' 가 또 생긴다.
        # 🔄 **슬롯을 시작할 때 지금 화면에 맞는 칸부터** (2026-11-05).
        #    ⚠ 순차(`_run`)의 같은 처리와 **한 쌍이다.**
        if j == 0:
            if not hasattr(self, "_resync"):
                self._resync = {}
            _sk = self._slot_resync(key, si, slot, coords, name)
            if _sk < 0:                       # 이미 던전 안 → 이 슬롯 끝
                if not hasattr(self, "_in_dun"):
                    self._in_dun = set()
                self._in_dun.add(si)          # 📅 실패가 아니다 — 완료로 센다
                return None
            self._resync[si] = _sk
        if j < getattr(self, "_resync", {}).get(si, 0):
            return True                       # 그 칸은 이미 지난 자리 — 건너뛴다
        # 🗡 '첫 포털만' 버전 — 칸30~33 은 건너뛴다 (녹화도 안 튼다 · 기다리지도 않는다).
        #    ⚠ 순차(`_run`)의 같은 처리와 **한 쌍이다.**
        if rasta_short(key, slot, j) == "skip":
            return False
        if j == 0 and self._wake_skip1(si, slot, name):
            try:
                self._esc_close(si, self._slot_anchor(slot), name, key)
            except Exception:
                pass
            return True
        # 🗡🃏 그림 자리(🖼/👁)와 카드 자리(🃏)는 **개별 실행과 똑같이** 처리한다.
        #    (2026-10-05 사용자: "개별로 하면 다 되는데 전체실행은 똑같은 지점에서
        #     멈춘다" — 전체실행은 이 함수를 타는데 여기에 처리가 없었다)
        #    못 찾으면 `None` 을 돌려 **그 슬롯만** 멈춘다 (엉뚱한 곳을 누르지 않게).
        # 🏢 **오만의탑 그 자리는 무엇보다 먼저** 그림을 보고 고른다 (2026-10-15).
        #    아래 그림(🖼)·카드(🃏) 처리가 먼저 돌면 그걸 타고 나가버려서
        #    고르기가 통째로 건너뛰어진다 (그러면 좌표로 3번째 줄 = 정복을 누른다).
        if self._omanst_try(key, si, slot, j):
            self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번({lbl}) 정화 고름")
            return True
        # 🏢 **칸23 — 슬롯이 고른 '갈 층' 줄을 누른다** (2026-11-05).
        #    ⚠ 순차(`_run`)의 같은 분기와 **한 쌍이다.**
        if self._omanst_floor_click(key, si, slot, j):
            return True
        _rm = cell_mode(key, slot, j)
        if _rm in RASTA_FIRST:
            if not self._rasta_do(key, j, si, slot, coords, name, lbl):
                self._rasta_steps_save(si, j)
                return None            # ← 이 슬롯 중단 (웨이브는 다른 슬롯 계속)
            self._last_focus = si      # 🖼 처리가 그 클라를 앞으로 올려뒀다
            if rec and not self._stop_flag:
                self._focus_client(si, c)
                self._play_events(rec, name, settle=self._rec_settle_anchor(key, slot, j))
            # 🗒 그림·카드 자리도 기록을 남긴다. 여기서 바로 return 하는 바람에
            #    아래 기록 줄을 건너뛰어서, 2026-10-10 에 #01 칸6 을 안 누른 것처럼
            #    보여 한참 헤맸다 (실제로는 카드 이름이 비어 좌표로 눌렸다).
            #    기록이 없으면 원격에서 아무것도 짚을 수 없다 — 지우지 말 것.
            self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번({lbl}) 실행 [{_rm}]")
            return True
        if d_ and d_[0] == "⇩":
            if c:
                dist = max(30, int(float(d_[1]) * 30))
                sx, sy = c
                self._status.set(f"🖱 [{name}] {lbl} 끌어내리기 {dist}px...{tag}")
                pyautogui.mouseDown(sx, sy)
                time.sleep(0.08)
                for _st in range(1, 7):
                    pyautogui.moveTo(sx, sy + int(dist * _st / 6))
                    time.sleep(0.02)
                pyautogui.mouseUp(sx, sy + dist)
                did = True
        elif d_:
            self._hold_arrow(d_[0], float(d_[1]), name)
            did = True
        elif c:
            _cn = slot.get("click_names") or []
            _disp = _cn[j] if (j < len(_cn) and _cn[j]) else lbl
            self._status.set(f"🏝 [{name}] {_disp}{tag}")
            if j in move_set:
                pyautogui.moveTo(*c)
            else:
                # 🌊 그 클라를 먼저 앞으로 — **비활성 창은 첫 클릭이 '창 띄우기'로만
                #    먹히고 사라진다** (2026-08-24 교훈). 웨이브는 슬롯이 번갈아 돌아
                #    클릭마다 창이 바뀌므로 개별 실행보다 훨씬 자주 걸린다.
                #    이게 없어서 **전체실행만 한 지점에서 멈췄다** (2026-10-10).
                #    같은 클라가 이어지면 다시 올리지 않는다 (`_last_focus`).
                if self._last_focus != si:
                    try:
                        self._focus_client(si, c)
                        time.sleep(random.uniform(0.25, 0.45))
                    except Exception:
                        pass
                    self._last_focus = si
                _mg = self._menu_pre(key, si, slot, j, c, coords)     # ☰ ≡ 메뉴를 보고 누른다 (2026-12-12)
                if _mg == "abort":
                    return None
                if _mg == "ok":
                    if not self._step_click(key, si, slot, j, c, coords):     # 👣 칸마다 화면을 보고 (2026-12-13)
                        return None
                    if not self._menu_post(key, si, slot, j, c, coords):
                        return None
            did = True
        if rec and not self._stop_flag:
            # 녹화는 키보드 입력이라 '앞에 있는 창'으로만 들어간다 → 이 클라를 먼저 앞으로
            self._focus_client(si, c)
            self._last_focus = si        # 방금 올렸으니 다음 클릭은 또 올리지 않는다
            self._play_events(rec, name, settle=self._rec_settle_anchor(key, slot, j))
            did = True
        if did:
            # 📍 **누른 좌표를 남긴다** (2026-11-03) — "다른 곳으로 간다" 는 신고를
            #    짚을 유일한 통로다. 좌표만 있으면 어느 클라 창인지 계산할 수 있다.
            #    창 제목을 매번 찾지 않으므로 **비용 0**.
            #    🚫 클로드는 이 좌표 기록을 지우지 말 것.
            _xy = (f" ({c[0]},{c[1]})" if c else "") + (" +녹화" if rec else "")
            self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번({lbl}) 실행{_xy}"
                       + getattr(self, "_step_note", {}).pop(si, ""))
            # 🚪 **첫 좌표(절전해제)를 누른 바로 다음에** 창을 확인한다.
            #    ⚠ 그 전에 보면 절전 화면이 인벤토리를 덮고 있어 **안 보인다.**
            #    ⚠ 순차(`_run`)의 같은 자리와 **한 쌍이다** — 한쪽만 걸면
            #      '개별은 되는데 전체실행은 안 된다' 가 또 생긴다.
            if j == 0:
                try:
                    time.sleep(random.uniform(*ESC_AFTER_WAKE))
                    self._esc_close(si, self._slot_anchor(slot), name, key)
                except Exception:
                    pass
        return did

    @staticmethod
    def _gap_seconds(g):
        """gap_list 값을 초로 — 숫자면 그 값, '8~10'이면 그 범위 랜덤, 비면 기본."""
        if g is None or g == "":
            return CLICK_INTERVAL * CLICK_SLOW
        if isinstance(g, (int, float)):
            return float(g) * CLICK_SLOW
        t = str(g).strip()
        try:
            if "~" in t:
                a, b = t.split("~")
                return random.uniform(float(a), float(b)) * CLICK_SLOW
            return float(t) * CLICK_SLOW
        except Exception:
            return CLICK_INTERVAL * CLICK_SLOW

    def _sim_total(self, state, total, pace, lanes=WAVE_LANES):
        """실제 클릭 없이 스케줄만 돌려 예상 소요시간(초)을 계산 (동시 lanes개 제한 포함)."""
        prog = {si: {"j": 0, "due": st["due"] - min(x["due"] for x in state.values()),
                     "sp": st["sp"], "slot": st["slot"]} for si, st in state.items()}
        order   = list(prog.keys())
        active  = order[:lanes]
        waiting = order[lanes:]
        t = 0.0
        guard = 0
        while guard < 40000:
            guard += 1
            for si in [x for x in active if prog[x]["j"] >= total]:
                active.remove(si)
                if waiting:
                    nx = waiting.pop(0)
                    # 실제 실행과 같은 텀을 넣어야 예상 시간이 맞는다. 여기가 1.2초로
                    # 남아 있으면 '금방 끝난다'고 오판해 클릭 간격을 늘려버린다.
                    prog[nx]["due"] = t + sum(SLOT_GAP_SOLO if lanes <= 1
                                              else SLOT_GAP_AFTER) / 2.0
                    active.append(nx)
            alive = [si for si in active if prog[si]["j"] < total]
            if not alive:
                break
            ready = [si for si in alive if prog[si]["due"] <= t]
            if not ready:
                t = min(prog[si]["due"] for si in alive)
                continue
            si = ready[0]
            p  = prog[si]; j = p["j"]
            cs = p["slot"].get("coords", [])
            did = j < len(cs) and cs[j]
            p["j"] = j + 1
            if did:
                gl = p["slot"].get("gap_list") or []
                # ⚠ 실제 실행과 **같은 평균 배수**를 써야 한다. 여기가 옛 1.05 로
                #    남아 있으면 '금방 끝난다'고 오판해 _calc_pace 가 배속을 틀리게 잡는다.
                p["due"] = (t + self._gap_seconds(gl[j] if j < len(gl) else None)
                            * p["sp"] * pace * (sum(WAVE_GAP_MULT) / 2.0))
                t += 0.525          # 클릭 사이 평균 텀 (0.35~0.7)
            else:
                p["due"] = t
        return t

    def _calc_pace(self, state, total, target_sec, lanes=WAVE_LANES):
        """목표 시간에 맞는 배속을 이분 탐색으로 찾는다 (최소 배속 1.0 = 등록한 간격 그대로)."""
        try:
            lo, hi = 1.0, 8.0
            if self._sim_total(state, total, lo, lanes) >= target_sec:
                return lo                      # 그냥 둬도 목표보다 오래 걸림
            for _ in range(18):
                mid = (lo + hi) / 2
                if self._sim_total(state, total, mid, lanes) < target_sec:
                    lo = mid
                else:
                    hi = mid
            return round((lo + hi) / 2, 2)
        except Exception:
            return 1.0

    def _run_wave(self, key, targets, lanes=None, keep_order=False):
        """랜덤 번갈아 실행 — 슬롯마다 자기 시간표를 따로 돌리고,
        지금 할 차례가 된 슬롯 중에서 무작위로 하나씩 눌러준다.
        (1번을 두어 번 누르다 11번을 한 번 누르는 식 — 정해진 순서 없음)
        각 대기 시간은 슬롯마다 10~20% 랜덤으로 다르게 흐른다."""
        labels    = labels_for(key)
        move_set  = MOVE_ONLY_INDICES.get(key, set())
        stop_fn   = lambda: self._stop_flag
        status_fn = lambda m: self.after(0, lambda m=m: self._status.set(m))
        now = time.time()
        # 슬롯별 진행 상태: [다음에 할 클릭 번호, 언제 할 차례인지, 슬롯 고유 속도]
        state = {}
        for si, slot in targets:
            state[si] = {"slot": slot, "j": 0,
                         "due": now + random.uniform(0, 20.0),     # 시작 시점 넓게 흩뿌림
                         "sp": random.uniform(1.05, 1.15)}         # 이 슬롯 전체 5~15% 완화
                        # (2026-10-17 10~20% 에서 좁혔다 — 랜덤 폭 0.10 은 그대로)
        total = len(labels)
        # 🏦 창고 구간 — 표시(🏦)·기록용으로만 쓴다. **건너뛰지 않는다** (2026-10-10).
        _ronly = repeat_only_range(key)
        if _ronly:
            self._rlog(f"🏦 {key} 창고 칸 {_ronly[0]}~{_ronly[1]} 도 그대로 누릅니다 "
                       f"(건너뛰면 뒤 칸이 깨져서 2026-10-10 에 없앴다)")
        # 목표 소요시간 랜덤 — 실행 전에 내부 시뮬레이션으로 배속을 맞춘다
        target_sec = random.uniform(252, 284) * slow_factor()   # 전체 12~17% 지연 (약 4:42~5:32)
        pace = self._calc_pace(state, total, target_sec,
                               lanes=lanes or WAVE_LANES)
        # 동시에 진행할 슬롯 수 제한 — 하나가 끝나면 다음 슬롯 투입
        # (2026-08-09) 처음 전체 실행은 3개씩, ⏰ 반복 실행은 2개씩(--lanes 2)
        LANES = lanes or WAVE_LANES
        order = [si for si, _s in targets]
        if not keep_order:
            random.shuffle(order)      # 평소(전체 실행)는 순서 랜덤
        active = order[:LANES]
        waiting = order[LANES:]
        self._status.set(f"🎲 랜덤 실행 — 동시 {LANES}슬롯씩 (목표 "
                         f"{int(target_sec//60)}분 {int(target_sec%60)}초, 배속 ×{pace:.2f})")
        # 🧘 차분한 웨이브 — 무거운 칸(맵을 불러오는 칸)이 **겹치지 않게** (2026-11-11)
        _calm = bool(key in WAVE_CALM_KEYS and LANES >= 2 and len(order) >= 2)
        _hv = {"until": 0.0, "quiet": 0.0, "si": None, "n": 0, "w": 0.0}

        def _heavy(_st):
            """그 슬롯이 **다음에 누를 칸**이 무거운가 — 슬롯 첫 클릭(절전 풀림) 이거나
            등록 간격 하한이 `WAVE_HEAVY_GAP` 이상(귀환·입장처럼 맵을 불러온다)."""
            _j = _st["j"]
            if _j == 0:
                return True
            # 슬롯의 **마지막 좌표**(던전 안으로 순간이동)도 무겁다 — 한 번만 구해 둔다
            if "last" not in _st:
                _cs = _st["slot"].get("coords") or []
                _st["last"] = max((_i for _i, _c in enumerate(_cs[:total]) if _c),
                                  default=-1)
            if _j == _st["last"]:
                return True
            _gl = _st["slot"].get("gap_list") or []
            return (gap_low(_gl[_j] if _j < len(_gl) else None)
                    >= WAVE_HEAVY_GAP_BY.get(key, WAVE_HEAVY_GAP))

        def _hold(_si):
            _t = time.time()
            _hv["until"] = _t + random.uniform(*WAVE_HEAVY_HOLD) * load_x()
            _hv["quiet"] = _t + random.uniform(*WAVE_HEAVY_QUIET) * load_x()
            _hv["si"] = _si

        if _calm:
            # ① 출발을 엇갈린다 — 둘째부터는 한 슬롯 예상시간을 레인 수로 나눈 만큼씩 늦게
            try:
                _s0 = state[active[0]]
                _cs0 = _s0["slot"].get("coords") or []
                _gl0 = _s0["slot"].get("gap_list") or []
                _est = sum(gap_mid(_gl0[_j] if _j < len(_gl0) else None) * CLICK_SLOW
                           * 1.10 * (sum(WAVE_GAP_MULT) / 2.0) * pace + 2.0
                           for _j in range(total) if _j < len(_cs0) and _cs0[_j])
            except Exception:
                _est = 200.0
            _est = max(60.0, min(_est, 420.0))
            state[active[0]]["due"] = time.time() + random.uniform(0.0, 3.0)
            for _k, _a in enumerate(active[1:], 1):
                state[_a]["due"] = (time.time() + _est * _k * 2.0 / LANES
                                    * random.uniform(*WAVE_STAGGER) * load_x())
            self._rlog(f"🧘 {key} 차분한 웨이브 — 동시 {LANES}슬롯 · 둘째 클라는 "
                       f"{state[active[1]]['due'] - time.time():.0f}초 뒤 출발 "
                       f"(한 슬롯 예상 {_est:.0f}초) · 무거운 칸은 서로 "
                       f"{WAVE_HEAVY_HOLD[0]:.0f}~{WAVE_HEAVY_HOLD[1]:.0f}초 띄운다")
        done_cnt = 0
        last_si  = None                # 직전에 클릭한 슬롯 (창 전환 여유 판단용)
        _last_t  = 0.0                 # 직전 클릭 시각 (다른 클라로 넘어갈 때 띄우는 기준)
        while not self._stop_flag:
            # 끝난 슬롯 자리에 대기 중인 슬롯을 채워 넣는다
            fin = [si for si in active if state[si]["j"] >= total]
            for si in fin:
                active.remove(si)
                # ⏰ **이 슬롯이 끝났다** → 다음 회차를 '끝난 지금' 기준으로 다시 잡는다
                #    (2026-10-17 사용자: "끝나는 거에 따라서 맞춰서 해줘야지")
                self._rep_touch_once(key, si)
                # 📅 **끝까지 돈 슬롯만** 완료로 적는다 (중간에 멈춘 것은 세지 않는다)
                if not state[si].get("bad"):
                    done_mark(key, si)
                # 🧘 슬롯의 마지막 클릭(던전 안으로 순간이동)도 무거운 순간이다
                if _calm:
                    _hold(si)
                if waiting:
                    nx = (waiting.pop(0) if keep_order
                          else waiting.pop(random.randrange(len(waiting))))
                    # 1슬롯씩 돌 때(⏰ 반복)는 앞 클라가 가라앉을 시간을 길게 준다
                    _sg = random.uniform(*(SLOT_GAP_SOLO if LANES <= 1
                                           else SLOT_GAP_AFTER)) * load_x()
                    state[nx]["due"] = time.time() + _sg
                    active.append(nx)
                    self._status.set(f"➡ #{si+1:02d} 완료 — {_sg:.0f}초 쉬고 "
                                     f"#{nx+1:02d} 투입 "
                                     f"(진행 {done_cnt}회 / 남은 {len(waiting)}슬롯)")
            alive = [si for si in active if state[si]["j"] < total]
            if not alive:
                break
            now = time.time()
            ready = [si for si in alive if state[si]["due"] <= now]
            # 🧘 방금 다른 클라가 무거운 칸을 눌렀으면 — 잠깐은 아무 클릭도,
            #    그 뒤 한동안은 **무거운 칸만** 미룬다 (맵 불러오기가 겹치지 않게)
            if _calm and ready and _hv["si"] is not None:
                _r2 = [si for si in ready
                       if si == _hv["si"]
                       or not (now < _hv["quiet"]
                               or (now < _hv["until"] and _heavy(state[si])))]
                if not _r2:
                    _w = max(0.1, min((_hv["quiet"] if now < _hv["quiet"]
                                       else _hv["until"]) - now, 1.0))
                    _hv["n"] += 1
                    _hv["w"] += _w
                    self._status.set(f"🧘 앞 클라가 맵을 불러오는 중 — 겹치지 않게 "
                                     f"{max(0, _hv['until'] - now):.0f}초 기다립니다 "
                                     f"(진행 {done_cnt}회)")
                    time.sleep(_w)
                    continue
                ready = _r2
            if not ready:
                nxt = min(state[si]["due"] for si in alive)
                w = max(0.05, min(nxt - now, 1.0))
                self._status.set(f"⏱ 다음 차례까지 {max(0, nxt - now):.1f}초  "
                                 f"(진행 {done_cnt}회 / 남은 슬롯 {len(alive)}개)")
                time.sleep(w)
                continue
            si = random.choice(ready)          # 차례가 된 것 중 무작위 선택
            st = state[si]
            j  = st["j"]
            # 🏦 창고 칸(19~23)을 **건너뛰지 않는다** (2026-10-10 — 사용자 신고).
            #    예전에는 직접 실행일 때 이 칸만 건너뛰었는데, 좌표 19~28 이
            #    **같은 창 안의 한 흐름**이라 앞을 건너뛰면 24번(끌어내리기)부터
            #    전부 허공에 들어갔다 → 사용자가 본 '상점에서 멈춤'.
            #    개별 실행(_run)은 원래 건너뛰지 않아서 끝까지 잘 됐다 —
            #    **두 경로를 같게 맞춘 것이다.** 되살리지 말 것.
            # 다른 클라이언트로 넘어가는 클릭이면 창이 앞으로 올라올 시간을 더 준다 —
            # 바로 누르면 첫 클릭이 '창 활성화'로만 먹히고 사라질 수 있다
            if si != last_si:
                # 다른 클라로 넘어가는 첫 클릭은 '창 활성화'로만 먹히고 사라질 수 있다
                # → 그 창을 먼저 앞으로 올려두고 잠깐 뒤에 누른다 (2026-08-22)
                # 🧘 **두 클라가 붙어서 눌리지 않게** — 앞 클릭과 최소 2.2~3.0초(×5~15%) (2026-11-21)
                if last_si is not None and _last_t:
                    _need = random.uniform(*WAVE_SWITCH_GAP) * load_x() - (time.time() - _last_t)
                    if _need > 0:
                        time.sleep(_need)
                time.sleep(random.uniform(0.6, 1.1) * load_x())
                try:
                    _cs = st["slot"].get("coords") or []
                    self._focus_client(si, _cs[j] if j < len(_cs) else None)
                    time.sleep(random.uniform(0.25, 0.45))
                except Exception:
                    pass
                last_si = si
            # 🧱 여기서부터는 **이 슬롯을 쭉 끝낸다** — 확인창·그림이 이어지는 구간이라
            #    중간에 다른 클라를 클릭하면 포커스가 넘어가 창이 닫히고 클릭이 씹힌다.
            #    (런처의 WAVE_UNTIL/_wave_tail 과 같은 방식 — 2026-10-10 사용자 지시)
            _tf = WAVE_TAIL_FROM.get(key, 0)
            if _tf and (j + 1) >= _tf:
                done_cnt += self._wave_tail(key, si, st, j, total, labels,
                                            move_set, _ronly, stop_fn,
                                            status_fn, pace)
                last_si = si
                _last_t = time.time()
                continue
            if not wait_mouse_idle(stop_fn, status_fn): return
            if self._stop_flag: break
            # 🚫 클라가 팅겨서 창이 사라졌으면 **그 자리를 누르지 않는다.**
            #    그대로 누르면 뒤에 있던 다른 창이 눌려 엉뚱한 일이 벌어진다.
            #    이 슬롯만 끝내고 다음 슬롯으로 넘어간다 (2026-09-19 사용자 요청).
            if not self._client_alive(st["slot"]):
                st["j"] = total
                st["bad"] = True
                self._status.set(f"🚫 #{si+1:02d} 클라가 없어졌습니다 — "
                                 f"{j+1}번째에서 중단하고 다음 슬롯으로")
                self._rlog(f"🚫 {key} #{si+1:02d} 클라 창 없음(팅김) → 좌표{j+1} "
                           f"이후를 누르지 않고 이 슬롯 중단")
                continue
            _hvy = _calm and _heavy(st)
            did = self._do_one_click(key, si, st["slot"], j, labels[j], move_set,
                                     tag=f"  (#{si+1:02d} {j+1}/{total})")
            if did is None:
                # 🚫 그림/카드를 못 찾았다 → **이 슬롯만** 끝낸다 (다른 슬롯은 계속)
                st["j"] = total
                # 📅 '이미 그 던전 안' 이라 끝낸 것은 실패가 아니다 (완료로 센다)
                if si not in (getattr(self, "_in_dun", None) or ()):
                    st["bad"] = True
                self._rlog(f"🚫 {key} #{si+1:02d} 좌표{j+1} 에서 그림/카드를 못 찾아 "
                           f"이 슬롯 중단 (다른 슬롯은 계속)")
                continue
            st["j"] = j + 1
            _last_t = time.time()
            if did:
                done_cnt += 1
                if _hvy:
                    _hold(si)          # 🧘 이 클라가 맵을 불러오는 동안 다른 클라를 미룬다
                gl = st["slot"].get("gap_list") or []
                g  = gl[j] if j < len(gl) else None
                # 매 클릭마다 큰 편차(0.7~1.7배) — 슬롯마다 시간이 제각각 흘러
                # 어떤 슬롯은 연달아 두세 번, 어떤 슬롯은 한참 쉬었다 눌린다
                st["due"] = (time.time() + self._gap_seconds(g) * st["sp"] * pace
                             * random.uniform(*WAVE_GAP_MULT)
                             * (load_x() if _hvy or gap_low(g) >= WAVE_HEAVY_GAP_BY.get(key, WAVE_HEAVY_GAP)
                                else 1.0))
            else:
                st["due"] = time.time()        # 빈 자리는 기다리지 않고 바로 다음으로
            # 마우스는 하나 — 클릭끼리 최소 간격을 둬서 씹힘 방지
            #   🧘 차분한 웨이브는 텀을 늘린다 (연달아 눌리는 속도를 낮춘다)
            time.sleep(random.uniform(*(WAVE_CALM_TERM if _calm
                                        else (0.35, 0.7))))
        if _calm and _hv["n"]:
            self._rlog(f"🧘 {key} 무거운 칸이 겹칠 뻔해 미룬 것 — "
                       f"모두 {_hv['w']:.0f}초 ({_hv['n']}번 확인)")
        if not self._stop_flag:
            time.sleep(2)          # (2026-08-09) 마지막 클릭 후 2초 뒤 마무리
        try:                        # 슬롯별로 몇 자리까지 갔는지 기록 (덜 돈 슬롯 찾기용)
            _done = {si: state[si]["j"] for si, _s in targets}
            _short = [f"#{si+1:02d} {v}/{total}" for si, v in sorted(_done.items())
                      if v < total]
            self._rlog(f"[웨이브끝] {key} {len(targets)}슬롯 · 클릭 {done_cnt}회"
                       + (f" · ⚠ 덜 돈 슬롯: {', '.join(_short)}" if _short
                          else " · 전 슬롯 끝까지 완료"))
        except Exception:
            pass
        for si, _s in targets:
            self._add_count(si)

    # ── 💧 그림 등록 · 확인 · 켬/끔 ───────────────────────────────────────
    def _potion0_paint(self):
        """버튼에 '그림이 있나 · 켜져 있나' 를 보여준다
        (2026-09-16 규칙: 등록을 했으면 보여줘야 됐는지 알잖아)."""
        _has = os.path.exists(potion0_img_path())
        _on = potion0_on()
        for _pb, _tb in (getattr(self, "_p0_btns", None) or {}).values():
            try:
                _pb.config(text=("💧 0개그림 있음" if _has else "💧 0개 그림 등록"),
                           bg=("#8e44ad" if _has else "#7f8c8d"))
                _tb.config(text=("💧 자동 ON" if _on else "💧 자동 OFF"),
                           bg=("#1e8449" if _on else "#7f8c8d"))
            except Exception:
                pass

    def _potion0_toggle(self):
        potion0_on_set(not potion0_on())
        self._potion0_paint()
        self._status.set("💧 물약 0개 자동 다시돌리기 — "
                         + ("켰습니다" if potion0_on() else "껐습니다"))
        self._rlog("💧 자동 다시돌리기 " + ("ON" if potion0_on() else "OFF")
                   + " (사용자)")

    def _potion0_grab(self):
        """💧 '체력 회복제가 0개 남았습니다' 문구를 드래그해 등록한다."""
        self._status.set("💧 '체력 회복제가 0개 남았습니다' 글자만 드래그하세요 "
                         "— 숫자가 바뀌는 부분은 빼고 (ESC 취소)")
        self.withdraw()
        self.after(250, lambda: RastaGrabOverlay(
            self, self._on_potion0_img, "💧 '체력 회복제가 0개' 글자를 드래그"))

    def _on_potion0_img(self, x, y, w, h):
        self.deiconify()
        if w < 5 or h < 5:
            self._status.set("💧 너무 작습니다 — 다시 드래그해주세요")
            return
        try:
            from PIL import ImageGrab
            im = ImageGrab.grab(bbox=(x, y, x + w, y + h),
                                all_screens=True).convert("RGB")
            os.makedirs(IMG_DIR, exist_ok=True)
            p = potion0_img_path()
            im.save(p)
            # 🚫 무늬 없는(단색) 그림은 저장하지 않는다 — 어디서나 1.00 이 나온다
            #    (2026-09-16 층그림 사고와 같은 뿌리). 라스타 그림 등록과 같은 검사다.
            import cv2, numpy as np
            _chk = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            if _chk is None or float(_chk.std()) < 3.0:
                try: os.remove(p)
                except Exception: pass
                self._status.set("⚠ 무늬가 없는 자리를 잘랐습니다 (저장 안 함) — "
                                 "글자가 들어가게 다시 드래그해주세요")
                self._potion0_paint()
                return
            # 📏 **어느 크기의 창에서 잘랐는지** 적어둔다 — 창 크기가 다른 컴퓨터에서
            #    이 값으로 크기를 맞춘다 (없으면 POTION0_BASE_W 를 쓴다).
            _bw = POTION0_BASE_W
            try:
                import win32gui
                _hw = win32gui.WindowFromPoint((int(x) + 2, int(y) + 2))
                _rt = win32gui.GetWindowRect(
                    win32gui.GetAncestor(_hw, 2))      # GA_ROOT
                if _rt[2] - _rt[0] > 100:
                    _bw = int(_rt[2] - _rt[0])
                with open(os.path.join(IMG_DIR, "potion0_meta.json"), "w",
                          encoding="utf-8") as f:
                    json.dump({"w": _bw}, f, ensure_ascii=False, indent=2)
            except Exception:
                pass
            self._status.set(f"✔ 💧 0개 그림 저장 ({w}×{h}, 창 가로 {_bw}) — "
                             f"[🔍 16클라 확인] 으로 지금 점수를 보세요")
            self._rlog(f"💧 0개 그림 등록 {w}x{h} · 자른 창 가로 {_bw}")
        except Exception as e:
            self._status.set(f"✘ 💧 그림 저장 실패: {e}")
        self._potion0_paint()

    def _potion0_del(self):
        try: os.remove(potion0_img_path())
        except Exception: pass
        self._status.set("🗑 💧 0개 그림을 지웠습니다 — 자동 다시돌리기가 멈춥니다")
        self._potion0_paint()

    def _place_paint(self, key):
        b = (getattr(self, "_place_btns", None) or {}).get(key)
        if not b:
            return
        n = len(place_list(key))
        try:
            if key == TOWN_KEY:
                b.config(text=(f"🏘 마을 {n}장" if n else "🏘 마을 등록"),
                         bg=("#7d6608" if n else "#7f8c8d"))
            else:
                b.config(text=(f"📍 던전이름 {n}장" if n else "📍 던전이름 등록"),
                         bg=("#196f3d" if n else "#7f8c8d"))
        except Exception:
            pass

    def _place_grab(self, key, var, drop_tail=False, dun=None):
        """📍 **지금 그 슬롯이 보고 있는 장소 이름**을 그대로 잘라 등록한다.

        자리가 고정이라 드래그가 필요 없다 — 그 칸만 잘라 저장한다.
        던전 안에 있는 캐릭의 슬롯 번호를 골라 누르면 된다.
        같은 던전에 이름이 둘이면(악몽의섬 ↔ 라스타바드) 각각 한 번씩 누른다."""
        try:
            si = max(1, min(SLOTS, int(var.get()))) - 1
        except Exception:
            si = 0
        slots = self.cfg.get(key) or []
        anc = self._slot_anchor(slots[si] if si < len(slots) else {})
        if not anc:
            self._status.set(f"📍 #{si+1:02d} 에 좌표가 없어 어느 클라인지 모릅니다")
            return
        got = grab_window(anc)
        if not got:
            self._status.set(f"📍 #{si+1:02d} 창을 못 찍었습니다")
            return
        cut = place_crop(got[0])
        _tr = place_trim(cut, drop_tail)   # 초록 시계를 빼고 **이름 글자만**
        if _tr is not None:
            cut = _tr
        try:
            import cv2, numpy as np
            if float(cut.std()) < 3.0:
                self._status.set("📍 그 자리에 글자가 없습니다 "
                                 "(캐릭이 접속 중이거나 화면이 덜 뜬 상태)")
                return
            n = len(place_list(key))
            if n >= PLACE_MAX:
                self._status.set(f"📍 이름 그림이 {PLACE_MAX}장 다 찼습니다 "
                                 f"(오른쪽 클릭으로 지운 뒤 다시)")
                return
            os.makedirs(IMG_DIR, exist_ok=True)
            p = place_img_path(key, n)
            cv2.imencode(".png", cut)[1].tofile(p)
            # 🏘 마을이면 **어느 던전의 마을인지** 같이 적는다 (그 창의 던전)
            if key == TOWN_KEY and dun:
                town_dun_set(n + 1, dun)
            self._status.set(f"✔ 📍 {key} 던전 이름 {n+1}번째 등록 "
                             f"({cut.shape[1]}×{cut.shape[0]}, #{si+1:02d} 에서) — "
                             f"이제 던전 안일 때만 다시 돌립니다")
            self._rlog(f"📍 {key} 던전 이름 그림 {n+1}장째 등록 (#{si+1:02d})")
        except Exception as e:
            self._status.set(f"📍 저장 실패: {e}")
        self._place_paint(key)

    def _place_del(self, key):
        n = 0
        for i in range(PLACE_MAX):
            try:
                os.remove(place_img_path(key, i)); n += 1
            except Exception:
                pass
        if key == TOWN_KEY:
            try:
                os.remove(os.path.join(IMG_DIR, TOWN_MAP_FILE))
            except Exception:
                pass
        self._status.set(f"🗑 📍 {key} 던전 이름 그림 {n}장을 지웠습니다 — "
                         f"이제 장소를 확인하지 않습니다")
        self._place_paint(key)

    def _potion0_test(self, key):
        """🔍 지금 16클라에 그 문구가 떠 있나 — **아무것도 누르지 않는다.**"""
        if not os.path.exists(potion0_img_path()):
            self._status.set("🔍 그림이 없습니다 — 먼저 [💧 0개 그림 등록]")
            return
        slots = self.cfg.get(key) or []

        def _go():
            out, hit = [], []
            for i in range(SLOTS):
                anc = self._slot_anchor(slots[i] if i < len(slots) else {})
                if not anc:
                    out.append(f"{i+1:02d}:-")
                    continue
                ok, v = potion0_seen(anc)
                _in, _pv, _ = place_in_dungeon(key, anc)
                out.append(f"{i+1:02d}:{v:.2f}{'' if _in else '(밖)'}")
                if ok and _in:
                    hit.append(i + 1)
            m = (" ".join(out) + f"  (기준 {potion0_thr():.2f} · 그림을 자른 창 "
                 f"가로 {potion0_meta_w()}) → 0개 "
                 + (str(hit) if hit else "없음"))
            self._rlog("💧 🔍 " + m)
            self.after(0, lambda: self._status.set("🔍 " + m))

        self._status.set("🔍 16클라를 보는 중…")
        threading.Thread(target=_go, daemon=True).start()

    # ── 💧 '체력 회복제가 0개' → 그 슬롯만 다시 한 번 ─────────────────────
    def _potion0_armed(self, key):
        """지금 '물약 0개' 확인을 시작해도 되나.

        ⚠ **안 하는 이유는 반드시 기록한다** (2026-10-13 — 로컬에서 "왜 자동으로
          실행을 안 누르냐" 를 짚을 수 없었다). 조용히 실패하는 감지를 만들지 말 것."""
        try:
            if self._stop_flag:
                return False               # 멈춤 — 기록할 일이 아니다
            if getattr(self, "_p0_retry", False):
                return False               # 🚫 다시 돌린 실행은 또 확인하지 않는다
            if not potion0_on():
                self._rlog("💧 확인 안 함 — [💧 자동 OFF] 로 꺼져 있습니다")
                return False
            if not os.path.exists(potion0_img_path()):
                self._rlog("💧 확인 안 함 — 그림이 없습니다 "
                           f"({potion0_img_path()}) · 섬/던전 창의 "
                           f"[💧 0개 그림 등록] 으로 한 번 잘라주세요")
                return False
            ran0 = list(getattr(self, "_p0_ran", None) or [])
            ran = [i for i in ran0
                   if getattr(self, "_p0_done", {}).get(f"{key}|{i}", 0) < POTION0_MAX]
            if not ran:
                self._rlog("💧 확인 안 함 — "
                           + ("이번에 돈 슬롯이 없습니다" if not ran0
                              else f"돈 슬롯 {[i+1 for i in ran0]} 은 이미 "
                                   f"{POTION0_MAX}번 다시 돌렸습니다"))
                return False
            return True
        except Exception as e:
            try:
                self._rlog(f"💧 확인 안 함 — 오류 {e}")
            except Exception:
                pass
            return False

    def _potion0_after(self, key):
        """실행이 끝난 뒤 문구가 뜬 슬롯을 찾아 **한 번만** 다시 돌린다.

        물약이 0개인 것은 **사냥을 시작한 뒤** 알 수 있으므로 바로 보지 않고
        `POTION0_WAIT` 기다렸다가 `POTION0_TRIES` 번 나눠 본다."""
        try:
            slots = self.cfg.get(key) or []
            ran = list(getattr(self, "_p0_ran", None) or [])
            self._p0_done = getattr(self, "_p0_done", {})
            w = random.uniform(*POTION0_WAIT)
            self._rlog(f"💧 {key} 물약 0개 확인 — {w:.0f}초 뒤부터 "
                       f"{len(ran)}개 슬롯을 {POTION0_TRIES}번 봅니다")
            self._status.set(f"💧 물약 0개 확인 — {w:.0f}초 뒤…")
            t0 = time.time()
            while time.time() - t0 < w:
                if self._stop_flag:
                    return self._potion0_finish(key)
                time.sleep(0.5)
            bad, scores = [], {}
            for t in range(POTION0_TRIES):
                if self._stop_flag:
                    return self._potion0_finish(key)
                for si in ran:
                    if si in bad:
                        continue
                    if self._p0_done.get(f"{key}|{si}", 0) >= POTION0_MAX:
                        continue
                    # 🚫 **OFF 슬롯은 보지도 않는다** (2026-10-13 사용자 지시:
                    #    "슬롯마다 그 해당 던전에 ON 일 때만. 나머지 OFF 슬롯은
                    #     안 해도 된다"). 도는 사이에 꺼둘 수도 있으니 여기서 다시 본다.
                    if not (slots[si] if si < len(slots) else {}).get("enabled", True):
                        continue
                    anc = self._slot_anchor(slots[si] if si < len(slots) else {})
                    if not anc:
                        continue
                    ok, v = potion0_seen(anc)
                    scores[si] = max(scores.get(si, -1.0), v)
                    if ok:
                        bad.append(si)
                if t < POTION0_TRIES - 1 and len(bad) < len(ran):
                    time.sleep(random.uniform(*POTION0_GAP))
            self._rlog("💧 점수 " + " ".join(
                f"{i+1:02d}:{scores.get(i, -1):.2f}" for i in ran)
                + f"  (기준 {potion0_thr():.2f}) → 0개 [{', '.join(str(i+1) for i in bad)}]")
            if not bad:
                self._status.set("💧 물약 0개인 슬롯 없음 — 다시 돌리지 않습니다")
                return self._potion0_finish(key)
            # 📍 **던전 안에 있는 슬롯만** 다시 돌린다 (2026-10-13 사용자 지시:
            #    "아니 던전 안에 있을 때만 돌려줘"). 마을에 나와 있으면 다시 돌려봐야
            #    엉뚱한 곳이 눌린다. 이름 그림이 없으면 막지 않는다.
            _keep, _out = [], []
            for si in bad:
                _anc = self._slot_anchor(slots[si] if si < len(slots) else {})
                _in, _pv, _pw = place_in_dungeon(key, _anc)
                if _in:
                    _keep.append(si)
                else:
                    _out.append(f"#{si+1:02d}({_pv:.2f} {_pw})")
            if _out:
                self._rlog("📍 던전 밖이라 건너뜀 — " + " ".join(_out))
            if not _keep:
                self._status.set("💧 물약 0개인 슬롯은 있는데 "
                                 "전부 던전 밖입니다 — 다시 돌리지 않습니다")
                return self._potion0_finish(key)
            bad = _keep
            for si in bad:
                self._p0_done[f"{key}|{si}"] = self._p0_done.get(f"{key}|{si}", 0) + 1
            self._rlog(f"💧 {key} 다시 돌림 — 슬롯 "
                       f"{[i+1 for i in bad]} (슬롯당 {POTION0_MAX}번만)")
            self._status.set(f"💧 물약 0개 — #{[i+1 for i in bad]} 를 다시 돌립니다")
            # 😴 깨우기는 넣지 않는다 — **실행을 누르면 알아서 절전에서 깨어나
            #    한 바퀴 다시 돈다** (2026-10-13 사용자 확인). 필요 없는 코드를 두지 않는다.
            #
            # 🧍 **하나씩 순차적으로** 돌린다 (2026-10-13 사용자 지시: "여러 캐릭들이
            #    0개라고 떠 있으면 하나씩 해주는데 순차적으로 실행을 해줬으면 좋겠어").
            #    `sel_list` 로 한 번에 넘기면 악몽의섬·오만의탑은 **웨이브(동시 2슬롯)** 로
            #    가버린다 (`len(targets) > 1` 이면 웨이브). 그래서 `slot_idx` 로 하나씩 부른다.
            # 🚫 다시 돌리는 실행에는 표시를 붙여 **또 확인하지 않게** 한다
            self._p0_retry = True
            self._p0_busy = True        # 끝날 때까지 창을 닫지 않는다 (아래 finally 참조)
            try:
                for n, si in enumerate(bad, 1):
                    if self._stop_flag:
                        break
                    self._status.set(f"💧 #{si+1:02d} 다시 돌리는 중… "
                                     f"({n}/{len(bad)})")
                    self._rlog(f"💧 다시 돌림 {n}/{len(bad)} — #{si+1:02d}")
                    self._run(key, slot_idx=si)
            finally:
                self._p0_busy = False
            self._potion0_finish(key)
        except Exception as e:
            try:
                self._rlog(f"💧 물약 0개 확인 오류: {e}")
            except Exception:
                pass
            self._potion0_finish(key)

    def _potion0_finish(self, key):
        """다시 돌릴 것이 없을 때 — 미뤄둔 종료·창 복원을 여기서 한다
        (`_run` 의 finally 가 `return` 으로 건너뛴 몫)."""
        try:
            if getattr(self, "_auto_run", False):
                self.after(500, self.destroy)
            else:
                self.after(500, lambda: self._done_close(True))
        except Exception:
            pass

    def _done_close(self, ok):
        """🧹 손으로 연 창에서 실행이 끝났다 → 창을 닫아 런처만 남긴다
        (2027-01-02 사용자: *"항상 작업이 완료되면은 런처만 남도록해줘"*).
        ■ 로 멈췄거나 · 오류거나 · 다른 실행·물약 재실행이 남아 있으면 예전처럼 런처 바로 앞에 둔다."""
        try:
            if (ok and not self._stop_flag and not getattr(self, "_run_depth", 0)
                    and not getattr(self, "_p0_busy", False)):
                self.destroy()
                return
        except Exception:
            pass
        try:
            self.deiconify()
            self._send_behind_main()
        except Exception:
            pass

    def _wave_tail(self, key, si, st, j0, total, labels, move_set,
                   ronly, stop_fn, status_fn, pace):
        """좌표 j0 부터 그 슬롯을 **끊김 없이 끝까지** 민다 (웨이브 섞임 방지).

        확인창·그림이 이어지는 구간에 다른 슬롯이 끼어들면 포커스가 넘어가
        창이 닫히거나 클릭이 씹힌다 (런처 `_wave_tail` 과 같은 이유).
        이 슬롯이 끝나면 웨이브가 다시 다른 슬롯을 돌린다.
        """
        slot = st["slot"]
        done = 0
        for j in range(j0, total):
            if self._stop_flag:
                break
            # 🏦 창고 칸도 그대로 누른다 — 건너뛰면 뒤 칸이 깨진다 (2026-10-10)
            if not wait_mouse_idle(stop_fn, status_fn):
                break
            if self._stop_flag:
                break
            # 🚫 클라가 팅겨서 창이 사라졌으면 그 자리를 누르지 않는다
            if not self._client_alive(slot):
                self._status.set(f"🚫 #{si+1:02d} 클라가 없어졌습니다 — "
                                 f"{j+1}번째에서 중단")
                self._rlog(f"🚫 {key} #{si+1:02d} 클라 창 없음(팅김) → 좌표{j+1} "
                           f"이후를 누르지 않고 이 슬롯 중단")
                st["bad"] = True
                break
            did = self._do_one_click(key, si, slot, j, labels[j], move_set,
                                     tag=f"  (#{si+1:02d} {j+1}/{total} 이어서)")
            if did is None:
                st["bad"] = True
                # 🚫 그림/카드를 못 찾았다 → 이 슬롯만 끝낸다 (다른 슬롯은 계속)
                self._rlog(f"🚫 {key} #{si+1:02d} 좌표{j+1} 에서 그림/카드를 못 찾아 "
                           f"이 슬롯 중단 (이어서 구간, 다른 슬롯은 계속)")
                break
            if not did:
                continue          # 빈 칸은 기다리지 않고 통과
            done += 1
            if j + 1 < total:
                gl = slot.get("gap_list") or []
                g = gl[j] if j < len(gl) else None
                time.sleep(self._gap_seconds(g) * st["sp"] * pace
                           * random.uniform(*WAVE_GAP_MULT)
                           * (load_x() if gap_low(g) >= WAVE_HEAVY_GAP_BY.get(key, WAVE_HEAVY_GAP)
                              else 1.0))
        st["j"] = total           # 이 슬롯은 여기서 끝 (웨이브가 다음 슬롯 투입)
        return done

    def _run(self, key, slot_idx=None, sel_list=None):
        self._slot_running = True
        self._run_depth = getattr(self, "_run_depth", 0) + 1     # 🧹 겹쳐 도는 실행 수
        targets = []
        _run_err = False
        try:
            self._status.set("2초 후 실행 시작...")
            time.sleep(2)
            slots = self.cfg.get(key, [])
            if sel_list:
                # +로 고른 슬롯만, 누른 순서 그대로 (셔플 없음)
                # **OFF 슬롯은 골라도 실행하지 않는다** (2026-08-29 사용자 지시).
                # 예전엔 선택실행이 ON/OFF 를 무시해서, 꺼둔 슬롯도 같이 돌았다.
                _sel = [i for i in sel_list if i < len(slots)]
                _skip = [i + 1 for i in _sel
                         if not slots[i].get("enabled", True)]
                targets = [(i, slots[i]) for i in _sel
                           if slots[i].get("enabled", True)]
                if _skip:
                    try:
                        self._status.set(f"⏸ OFF 슬롯 {_skip} 는 건너뜁니다 "
                                         f"({len(targets)}개 실행)")
                    except Exception:
                        pass
            elif slot_idx is not None:
                # **OFF 슬롯은 개별로 눌러도 실행하지 않는다** (2026-08-29 사용자 지시 —
                # 실수로 누를 수 있으므로). 다시 돌리려면 그 던전 창에서 슬롯을 켠다.
                if (slot_idx < len(slots)
                        and not slots[slot_idx].get("enabled", True)):
                    try:
                        self._status.set(f"⏸ #{slot_idx+1:02d} 는 OFF 입니다 — "
                                         f"실행하지 않습니다 (켜려면 이 창에서 슬롯 ON)")
                    except Exception:
                        pass
                    return
                targets = [(slot_idx, slots[slot_idx])] if slot_idx < len(slots) else []
            else:
                targets = [(i, s) for i, s in enumerate(slots)
                           if s.get("enabled", True)
                           and (any(c for c in s.get("coords", [])) or any(s.get("dirs") or []))]
                random.shuffle(targets)   # 슬롯 실행 순서 매번 랜덤
                if key == "카매사오기":
                    # (2026-08-09) 카매사오기는 02~04 슬롯이 항상 마지막에 실행돼야 한다.
                    # (앞 슬롯들이 먼저 끝나야 이 슬롯들이 할 일이 생김)
                    targets.sort(key=lambda t: 1 if t[0] in (1, 2, 3) else 0)
            # 🏴 카드를 콕 집은 실행(해적섬)
            _cf0 = getattr(self, "_card_force", None)
            if _cf0 and key == RASTA_KEY:
                #   🚫 그 던전을 '안 감' 으로 빼둔 캐릭은 뺀다 (2026-11-14)
                _bs = [si for si, _s in targets if _cf0 in card_no(_s)]
                if _bs:
                    targets = [(si, _s) for si, _s in targets if si not in _bs]
                    self._rlog(f"🚫 --card {_cf0} — 그 던전을 안 가는 캐릭 "
                               f"{sorted(x + 1 for x in _bs)} 는 뺀다")
                # 🗡 **라스타바드 프리셋 슬롯도 같이 간다** (2026-11-17 사용자: "라바로 되어
                #    있는 건 해적섬을 안 가는데 어떻게 해결해야 해").
                #    칸27~34 만 짝 악몽의섬 프리셋으로 바꿔 끼우고 `auto_home` 에 원래 이름을
                #    적는다 — 라스타바드가 잠겼을 때 바꿔 타는 것(`_card_do`)과 **같은 길**이다.
                #    다음 평소 실행에서 라스타바드 카드가 열려 있으면 저절로 되돌아온다.
                #    🚫 짝이 없거나(이름) 창을 못 찾으면 예전처럼 뺀다.
                _rs = [(si, _s) for si, _s in targets if slot_is_rasta(_s)]
                if _rs:
                    _lo, _hi = CARD_SWAP_CELLS
                    _sw, _stuck = [], []
                    for si, _s in _rs:
                        _pair, _nm = rasta_pair_name(_s, key)
                        if _pair and self._swap_cells(key, si, _s, _pair, _lo, _hi):
                            _s["auto_home"] = _nm
                            _sw.append(si)
                        else:
                            _stuck.append(si)
                    if _sw:
                        save_cfg(self.cfg)
                        self._rlog(f"🏴 --card {_cf0} — 라스타바드 슬롯 "
                                   f"{sorted(x + 1 for x in _sw)} 는 **이번만 악몽의섬으로 "
                                   f"바꿔** 같이 돈다 (칸{_lo}~{_hi} · 다음 평소 실행에서 "
                                   f"라스타바드가 열려 있으면 되돌아온다)")
                    if _stuck:
                        targets = [(si, _s) for si, _s in targets if si not in _stuck]
                        self._rlog(f"🏴 --card {_cf0} — 라스타바드 슬롯 "
                                   f"{sorted(x + 1 for x in _stuck)} 는 뺀다 (바꿔 탈 짝 "
                                   f"악몽의섬 프리셋이 없다 — 슬롯 이름이 프리셋 이름이 아니다)")
            # 🚢 로컬 — 라스타바드 슬롯이 옛 구성이면 **돌리기 전에** 배포판으로 맞춘다 (2026-11-14)
            self._rasta_align(key, targets)
            try:
                self._potion_keep_jh(key, targets)        # 💊 악몽의섬 물약은 늘 주홍이
            except Exception:
                pass
            # 💧 이번에 실제로 돈 슬롯 — 끝난 뒤 '물약 0개' 를 확인할 대상이다
            self._p0_ran = [si for si, _s in targets]
            # 🧭 이 슬롯들을 **이 던전으로 실행했다** 고 적는다 (2026-11-12).
            #    물약이 떨어지면 런처가 **이 던전으로만** 다시 돌린다.
            #    🚫 물약·마을 재실행(--rerun · _p0_retry)은 적지 않는다.
            try:
                if (targets and not getattr(self, "_rerun", False)
                        and not getattr(self, "_p0_retry", False)
                        and key in [x["key"] for x in DUNGEONS[:4]]):
                    slot_dun_mark(key, [si for si, _s in targets],
                                  card=getattr(self, "_card_force", None))
                    self._rlog(f"🧭 {key} 실행 기록 — 슬롯 "
                               f"{sorted(si + 1 for si, _s in targets)} "
                               f"(물약이 떨어지면 이 던전으로 다시 돌린다)")
            except Exception:
                pass
            self._rep_touched = set()   # ⏰ 슬롯별 '다음 회차 다시 잡기' 표시 초기화
            d = next(x for x in DUNGEONS if x["key"] == key)
            stop_fn   = lambda: self._stop_flag
            status_fn = lambda m: self.after(0, lambda m=m: self._status.set(m))
            # 오만의탑·악몽의섬: 슬롯 하나씩이 아니라 번갈아(웨이브) 실행
            if key in self.WAVE_KEYS and slot_idx is None and len(targets) > 1:
                # 🌊 동시 슬롯 수 — 전체실행도 **WAVE_LANES(2)** 로 간다.
                #    (2026-10-05 사용자: "악몽의섬 실행을 2개씩만 하자. 3~4개씩
                #     하니까 렉이 엄청나게 발생한다. 하나 끝나면 다른 거 하고")
                #    ⚠ 예전 메시지는 '3개씩' 이라고 **거짓말**을 했다 (실제로는 2였다).
                _ln = getattr(self, "_auto_lanes", None) or WAVE_LANES
                self._status.set(f"🌊 번갈아 실행 — {len(targets)}개 슬롯 "
                                 f"(동시 {_ln}개씩)")
                # 반복 실행(--lanes 지정)은 슬롯 번호 순서 그대로 2개씩 —
                # 동시에 도는 창이 적을수록 클릭이 안전하다
                self._run_wave(key, targets, lanes=_ln,
                               keep_order=bool(_ln))
                self._status.set("✔ 실행 완료!" if not self._stop_flag else "멈춤")
                return
            for ti, (si, slot) in enumerate(targets):
                if self._stop_flag: break
                if ti > 0:
                    # 슬롯 사이 간격 — 7~13초 랜덤
                    _sg = random.uniform(7, 13)
                    self._status.set(f"⏱ 다음 슬롯까지 {_sg:.1f}초 (랜덤 7~13)...")
                    _t0 = time.time()
                    while time.time() - _t0 < _sg:
                        if self._stop_flag: break
                        time.sleep(0.1)
                    if self._stop_flag: break
                if not wait_mouse_idle(stop_fn, status_fn): break
                name   = slot.get("name", f"#{si+1}")
                _labels = labels_for(key)
                coords = slot.get("coords", [None]*len(_labels))
                while len(coords) < len(_labels):
                    coords.append(None)
                dirs = slot.get("dirs") or []
                if not any(coords) and not any(dirs) and not (slot.get("recs") or {}):
                    continue
                move_set = MOVE_ONLY_INDICES.get(key, set())
                # 클릭별 간격(gap_list) — 팝업의 'ㅡ' 위 칸에 적은 초, 비우면 기본
                gl = slot.get("gap_list") or []
                recs = slot.get("recs") or {}
                # 간격 10~20% 추가 완화 — 오만의탑·악몽의섬은 항상 적용(사용자 지정),
                # 나머지는 녹화 없는 슬롯만 (녹화가 있으면 재생 시점이 밀려 화면이 어긋남)
                _slow_always = key in ("수금_오만의탑", "토요일_악몽의섬")
                _slow = (random.uniform(1.10, 1.20)
                         if (_slow_always or not any(recs.values())) else 1.0)
                _fin_ok = False       # 📅 이 슬롯이 **끝까지** 돌았나 (for-else 가 켠다)
                for j, lbl in enumerate(_labels):
                    if self._stop_flag: break
                    if key == "카매사오기":
                        # 사용자가 마우스를 쓰는 중이면 클릭이 엉뚱한 곳에 들어가거나 씹힌다 →
                        # 마우스가 멈출 때까지 기다렸다가 누른다 (웨이브 실행과 동일한 보호)
                        if not wait_mouse_idle(stop_fn, status_fn): break
                    self._rasta_step_note(key, si, slot, j, coords)   # 🩺 (웨이브와 한 쌍)
                    # 🚨 **녹화·방향은 칸마다 다시 읽는다** (2027-01-02 사고 · 로컬 라바가 암살군왕에서 멈춤).
                    #    칸6(카드)에서 악몽의섬 → 라스타바드로 되돌리면(`_swap_cells`) 27·30번 녹화가
                    #    슬롯에 들어온다. 루프 앞에서 꺼낸 `slot.get("recs") or {}` 는 비어 있으면
                    #    **딴 사전**이라 그것을 못 본다 → 걸음 없이 31번을 찾다가 멈췄다.
                    #    🚫 루프 앞에서 꺼낸 것만 쓰는 것으로 되돌리지 말 것.
                    recs = slot.get("recs") or {}
                    dirs = slot.get("dirs") or []
                    d_ = dirs[j] if j < len(dirs) else None
                    if d_ and d_[0] == "⏺":   # 구버전 데이터 호환 — 이제 녹화는 별도 버튼
                        d_ = None
                    rec = self._rec_here(key, si, slot, j, recs.get(str(j)))
                    did = False
                    _skip1 = False        # 😴 좌표1(절전해제)을 건너뛰었나 — 로그용
                    # 🅰 라스타바드 마지막 [AUTO] — 슬롯에 그 칸이 비어 있으면 코드
                    #    기본 자리 (2026-11-14). ⚠ 웨이브(`_do_one_click`)와 **한 쌍.**
                    _ax = None
                    if not coords[j] and not d_ and not rec:
                        _ax = self._rasta_auto_xy(key, si, slot, j)
                    # 🔄 **슬롯을 시작할 때 지금 화면에 맞는 칸부터** (2026-11-05).
                    #    ⚠ **칸 루프 맨 앞**이어야 한다 — 아래 `elif coords[j]`
                    #      분기 안에 두면 **카드·그림 칸(RASTA_FIRST)에는 적용되지
                    #      않는다** (한 번 그렇게 넣었다가 칸6 이 그대로 돌았다).
                    #    ⚠ 웨이브(`_do_one_click`)의 같은 처리와 **한 쌍이다.**
                    if j == 0:
                        if not hasattr(self, "_resync"):
                            self._resync = {}
                        _sk = self._slot_resync(key, si, slot, coords, name)
                        if _sk < 0:               # 이미 던전 안 → 이 슬롯 끝
                            _fin_ok = True        # 📅 실패가 아니다 — 완료로 센다
                            break
                        self._resync[si] = _sk
                    if j < getattr(self, "_resync", {}).get(si, 0):
                        continue                  # 이미 지난 자리 — 건너뛴다
                    # 🗡 '첫 포털만' 버전 — 칸30~33 은 건너뛴다 (녹화도 안 튼다).
                    #    ⚠ 웨이브(`_do_one_click`)의 같은 처리와 **한 쌍이다.**
                    if rasta_short(key, slot, j) == "skip":
                        continue
                    # 🗡 라스타바드 — 이 칸이 '그림' 자리면 그림으로 처리한다.
                    #    설정은 **그 슬롯**에 있다 (라스타바드 프리셋을 적용하면 적힌다).
                    #    악몽의섬 프리셋을 적용하면 지워지므로 이 블록을 안 탄다.
                    _rm = cell_mode(key, slot, j)
                    if _rm in RASTA_FIRST:
                        if not self._rasta_do(key, j, si, slot, coords, name, lbl):
                            # 🚫 그림을 못 봤다 → **이 슬롯만 중단**
                            #    ⚠ 왜 멈췄는지 **반드시 남긴다** — 기록이 없으면
                            #      원격에서 아무것도 못 짚는다 (반복된 교훈).
                            self._rlog(u"[중단] %s #%02d %d번(%s) — %s 자리에서 "
                                       u"멈췄다 (그림/카드를 못 봤다)"
                                       % (key, si + 1, j + 1, lbl, _rm))
                            self._rasta_steps_save(si, j)
                            break
                        did = True
                        # ⚠ 그림으로 처리한 칸은 **좌표·방향을 건너뛴다.**
                        #    안 그러면 아래 `elif coords[j]` 가 또 눌러서 **두 번 눌린다**
                        #    (그림 자리에도 좌표를 등록해 두는데, 그건 '어느 클라인지'
                        #     알려주는 용도다). 녹화(⏺)는 아래에서 그대로 재생된다 —
                        #    '그림 누른 뒤 녹화 재생' 은 쓸모가 있어 막지 않았다.
                        d_ = None
                    elif self._omanst_floor_click(key, si, slot, j):
                        # 🏢 오만의탑 칸23 — 슬롯이 고른 **갈 층** 줄을 눌렀다.
                        #    ⚠ 웨이브(`_do_one_click`)와 **한 쌍**. 좌표가 등록돼
                        #      있지 않아도 되도록 `coords[j]` 검사 **앞**에 둔다.
                        did = True
                    elif d_ and d_[0] == "⇩":
                        # 등록한 좌표를 짧게 누르고 아래로 살짝 끌어내리기 (스크롤)
                        if coords[j]:
                            dist = max(30, int(float(d_[1]) * 30))   # 1=30px(살짝) ~ 10=300px
                            sx, sy = coords[j]
                            self._status.set(f"🖱 [{name}] {lbl} 끌어내리기 {dist}px...")
                            pyautogui.mouseDown(sx, sy)
                            time.sleep(0.08)
                            _steps = 6
                            for _st in range(1, _steps + 1):
                                pyautogui.moveTo(sx, sy + int(dist * _st / _steps))
                                time.sleep(0.02)
                            pyautogui.mouseUp(sx, sy + dist)
                            did = True
                    elif d_ and _rm not in RASTA_FIRST:
                        # 이 자리는 클릭 대신 방향키 이동 ([방향, 초] — 대각선 포함)
                        self._hold_arrow(d_[0], float(d_[1]), name)
                        did = True
                    elif coords[j] and _rm not in RASTA_FIRST:
                        _cn = slot.get("click_names") or []
                        _disp = _cn[j] if (j < len(_cn) and _cn[j]) else lbl
                        self._status.set(f"🏝 [{name}] {_disp}...")
                        # 🏢 오만의탑 그 자리면 **그림을 보고 고른다** (웨이브와 같은 함수).
                        #    못 고르면 `_omanst_try` 가 **스스로 True 를 돌려** 좌표를
                        #    안 누르게 한다 — 정복을 누르느니 아무것도 안 누른다.
                        #    ⚠ `continue` 로 빠져나가지 말 것 (뒤 간격·횟수가 건너뛰어진다).
                        _skip1 = (j == 0 and self._wake_skip1(si, slot, name))
                        if _skip1:
                            pass                      # 깨어 있다 — 좌표1 은 안 누른다
                        elif self._omanst_try(key, si, slot, j):
                            pass                      # 이미 골랐다 — 좌표는 안 누른다
                        elif j in move_set:
                            pyautogui.moveTo(*coords[j])
                        else:
                            # 그 클라를 먼저 앞으로 — 비활성 창은 첫 클릭이
                            # '창 띄우기'로만 먹히고 사라진다 (씹힘 방지, 2026-08-24)
                            if j == 0 or self._last_focus != si:
                                try:
                                    self._focus_client(si, coords[j])
                                    time.sleep(random.uniform(0.25, 0.45))
                                except Exception:
                                    pass
                                self._last_focus = si
                            # 💊 던전별 물약 퍼센트 (고른 슬롯만) — 웨이브(`_do_one_click`)와 한 쌍
                            _cxy = self._pot_xy(key, si, slot, j, coords[j])
                            _mg = self._menu_pre(key, si, slot, j, _cxy, coords)   # ☰ 웨이브와 한 쌍 (2026-12-12)
                            if _mg == "abort":
                                self._rlog(u"[중단] %s #%02d %d번(%s) — 누르기 전 확인(≡ 메뉴 · 오토 전 마을)에서 멈췄다" % (key, si + 1, j + 1, lbl))
                                break
                            if _mg == "ok":
                                if not self._step_click(key, si, slot, j, _cxy, coords):   # 👣 웨이브와 한 쌍
                                    self._rlog(u"[중단] %s #%02d %d번(%s) — 눌러도 화면이 안 바뀌어 멈췄다" % (key, si + 1, j + 1, lbl))
                                    break
                                if not self._menu_post(key, si, slot, j, _cxy, coords):
                                    self._rlog(u"[중단] %s #%02d %d번(%s) — ≡ 메뉴가 안 열려 멈췄다" % (key, si + 1, j + 1, lbl))
                                    break
                        did = True
                    elif _ax:
                        # 🅰 라스타바드 [AUTO] 기본 자리 — 그 클라를 먼저 앞으로
                        self._status.set(f"🅰 [{name}] {lbl} — AUTO")
                        if self._last_focus != si:
                            try:
                                self._focus_client(si, _ax)
                                time.sleep(random.uniform(0.25, 0.45))
                            except Exception:
                                pass
                            self._last_focus = si
                        click_at(*_ax)
                        did = True
                    if rec and not self._stop_flag:
                        # 녹화는 클릭과 별개 — 이 자리 동작 후 녹화 재생
                        # (키보드 입력이라 그 클라가 앞에 있어야 들어간다)
                        self._focus_client(si, coords[j] if j < len(coords) else None)
                        self._play_events(rec, name,
                                          settle=self._rec_settle_anchor(key, slot, j))
                        did = True
                    if not did:
                        continue
                    # 📍 누른 좌표를 남긴다 (2026-11-03) — 웨이브와 **한 쌍**이다
                    # ⚠ 그림·카드 자리는 **좌표를 누르지 않는다** — 그런데 여기서
                    #    coords[j] 를 찍어 '좌표도 눌렀다' 로 보였다 (2026-11-07 오해).
                    #    누른 것만 적는다.
                    #    😴 깨어 있어 좌표1 을 건너뛴 때도 좌표를 찍어
                    #       **'눌렀다' 로 보였다** (2026-11-09 — 이 거짓 로그에
                    #       클로드가 속아 엉뚱한 곳을 팠다). 건너뛴 것은 그렇게 적는다.
                    _cj = ((coords[j] if j < len(coords) else None) or _ax)                         if (_rm not in RASTA_FIRST and not _skip1) else None
                    _xy = (f" ({_cj[0]},{_cj[1]})" if _cj else
                           (f" [{_rm}]" if _rm in RASTA_FIRST else "")) + (" +녹화" if rec else "")
                    _act = "😴 깨어있어 좌표1 건너뜀" if _skip1 else f"실행{_xy}"
                    self._rlog(f"[클릭] {key} #{si+1:02d} {j+1}번({lbl}) {_act}"
                               + (f"{_xy}" if (_skip1 and rec) else "")
                               + getattr(self, "_step_note", {}).pop(si, ""))
                    # 🚪 **첫 좌표(절전해제)를 누른 바로 다음에** 창을 확인한다.
                    #    ⚠ 그 전에 보면 **절전 화면이 인벤토리를 덮고 있어 안 보인다**
                    #      (2026-08-29 복구에서 똑같이 겪었다: "순서가 중요하다 —
                    #       깨우기 → 확인"). 사용자 정정(2026-10-17):
                    #      "섬 실행기 첫 번째에 절전해제 좌표가 있어. **그걸 클릭한
                    #       다음에** 확인을 해야 하는 거야."
                    if j == 0:
                        time.sleep(random.uniform(*ESC_AFTER_WAKE))
                        self._esc_close(si, self._slot_anchor(slot), name, key)
                    g = gl[j] if j < len(gl) else None
                    # 좌표 간 간격 10~25% 랜덤 증가 (× 녹화 없는 슬롯은 _slow 추가 완화)
                    _mult = (random.uniform(1.10, 1.25) * _slow * 1.05
                             * slow_factor())      # 전체 12~17% 추가 지연
                    # 🧘 절전이 풀리는 첫 칸 · 맵을 불러오는 칸은 5~15% 더 (2026-11-21)
                    _hvl = (j == 0 or gap_low(g) >= WAVE_HEAVY_GAP_BY.get(key, WAVE_HEAVY_GAP))
                    if _hvl:
                        _mult *= load_x()
                    if g is None or g == "":
                        time.sleep(CLICK_INTERVAL * _mult)
                    elif isinstance(g, (int, float)):
                        time.sleep(float(g) * _mult)
                    else:
                        self._do_gap_spec(str(g), name)   # 대기 토큰에 10~25% 증가 적용됨
                        if _hvl:
                            time.sleep(max(0.0, gap_mid(g)) * (load_x() - 1.0))
                else:
                    _fin_ok = True    # break 없이 마지막 칸까지 갔다
                self._add_count(si)
                # 📅 **끝까지 돈 슬롯만** 완료로 적는다 — 웨이브(`fin`)와 한 쌍이다
                if _fin_ok and not self._stop_flag:
                    done_mark(key, si)
                # ⏰ **이 슬롯이 끝났다** → 다음 회차를 '끝난 지금' 기준으로 다시 잡는다
                #    (2026-10-17 사용자: "5번이 끝날 시간에 맞춰 5번을 돌려줘야지")
                #    ⚠ 웨이브(`_run_wave` 의 `fin`)와 **한 쌍이다** — 한쪽만 걸면
                #      '개별은 되는데 전체는 안 된다' 가 또 생긴다.
                self._rep_touch_once(key, si)
                if self._stop_flag: break
                time.sleep(5 * load_x())
            if not self._stop_flag:
                # (2026-08-09) 마지막 번호를 누르자마자 끝내지 않고 2초 뒤에 마무리
                time.sleep(2)
            self._status.set("✔ 실행 완료!")
        except Exception as e:
            _run_err = True
            # 🚫 **조용히 실패하지 않는다** (2026-11-05).
            #    `--run` 모드는 창을 숨기므로 상태줄은 아무도 못 본다 —
            #    예외가 나면 슬롯이 그냥 멈춘 것처럼 보였다. 기록에 남긴다.
            try:
                import traceback
                _tb = traceback.format_exc().strip().split(chr(10))
                self._rlog("[오류] %s 실행 중 예외 — %s" % (key, e))
                for _l in _tb[-4:]:
                    self._rlog("[오류]   " + _l.strip()[:150])
            except Exception:
                pass
            self._status.set(f"오류: {e}")
        finally:
            # 📅 **이번에 실행한 슬롯을 적는다** — 그 던전의 슬롯을 전부 한 번씩 실행했으면
            #    '이번 주에 돌린 던전' 이 되어 **다음 날** 슬롯판이 다음 던전으로 넘어간다
            #    (2026-11-13 사용자: *"전체 실행을 했을 때 그건 완료를 한 거"*).
            #    🚫 [■ 멈춤] 으로 끊은 실행 · 오류 · 물약/마을 재실행은 적지 않는다.
            try:
                if (targets and not _run_err and not self._stop_flag
                        and not getattr(self, "_rerun", False)
                        and not getattr(self, "_p0_retry", False)):
                    _dn = getattr(self, "_card_force", None) or key
                    if _dn in DUN_CYCLE:
                        ran_mark(_dn, [si for si, _s in targets])
                        if dun_done(_dn, self.cfg):
                            self._rlog(f"📅 {_dn} — 이번 주에 **전부 실행했다** → 내일부터 "
                                       f"슬롯판이 다음 던전으로 넘어간다")
            except Exception as _e3:
                try:
                    self._rlog(f"📅 실행 기록 실패: {_e3!r}")
                except Exception:
                    pass
            self._slot_running = False
            self._repeat_busy = False
            self._run_depth = max(0, getattr(self, "_run_depth", 1) - 1)
            for btn in self._stop_btns.values():
                btn.config(state="disabled")
            if sel_list:
                # 선택 실행 끝 — 담아둔 + 선택 비우고 버튼 원상복구
                self._sel_order[key] = []
                self.after(0, lambda: self._refresh_sel(key))
            # 💧 '체력 회복제가 0개' 가 뜬 슬롯은 **한 번만** 다시 돌린다.
            #    ⚠ `--run` 모드는 아래에서 `destroy()` 로 스스로 종료하므로,
            #      다시 돌릴 것이 있으면 **그 종료를 미룬다** (아래 elif 로 건너뜀).
            #      다시 돌리기가 끝나면 `_potion0_finish` 가 종료를 맡는다.
            #    ⚠ `finally` 안에서 `return` 하지 말 것 — 예외를 삼킨다
            #      (파이썬이 SyntaxWarning 을 낸다). 그래서 elif 로 묶었다.
            _p0_go = self._potion0_armed(key)
            if _p0_go:
                threading.Thread(target=self._potion0_after, args=(key,),
                                 daemon=True).start()
            elif getattr(self, "_p0_busy", False):
                # 💧 다시 돌리는 중 — 종료·창 복원은 **다 끝난 뒤 한 번만** 한다
                #    (`_potion0_after` 가 마지막에 `_potion0_finish` 를 부른다).
                pass
            elif getattr(self, "_auto_run", False):
                # 런처 ▶ 자동 실행 모드: 완료 후 창을 띄우지 않고 스스로 종료 —
                # 런처가 종료를 감지하고 대기열의 다음 던전을 이어서 실행한다
                self.after(500, self.destroy)
            else:
                # 🧹 2027-01-02 — 끝나면 창을 닫아 런처만 남긴다 (■·오류면 예전처럼 둔다)
                self.after(1500, lambda ok=not _run_err: self._done_close(ok))


class _PresetDotOverlay(tk.Toplevel):
    """프리셋 번호 미리보기 — 반투명 화면에 점 하나 표시, 아무 키/클릭으로 닫기."""

    def __init__(self, app, num, pos, note=""):
        super().__init__()
        self.app = app
        self.overrideredirect(True)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(str(sw) + "x" + str(sh) + "+0+0")
        self.attributes("-alpha", 0.35)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        cv = tk.Canvas(self, bg="black", highlightthickness=0)
        cv.pack(fill="both", expand=True)
        cv.create_text(sw // 2, 40,
                       text="클릭 " + str(num) + "번 위치  (" + note + ")  —  아무 곳이나 클릭하면 닫힘",
                       fill="white", font=("맑은 고딕", 13))
        x, y = int(pos[0]), int(pos[1])
        for r, col in ((26, "#f1c40f"), (16, "#e67e22"), (6, "#e74c3c")):
            cv.create_oval(x - r, y - r, x + r, y + r, outline=col, width=2)
        cv.create_line(x - 40, y, x + 40, y, fill="#f1c40f")
        cv.create_line(x, y - 40, x, y + 40, fill="#f1c40f")
        cv.create_text(x, y - 34, text=str(num), fill="white", font=("맑은 고딕", 11, "bold"))
        for w in (self, cv):
            w.bind("<Button-1>", lambda e: self.destroy())
            w.bind("<Escape>", lambda e: self.destroy())
        self.after(6000, lambda: self.winfo_exists() and self.destroy())


class _IslandGroupMoveOverlay(tk.Toplevel):
    """복사한 슬롯 좌표 전체를 그룹 드래그로 이동 후 저장"""
    R = 5

    def __init__(self, app, key, slot_idx, dots, on_close=None):
        super().__init__()
        self.app      = app
        self.key      = key
        self.slot_idx = slot_idx
        self._on_close = on_close
        # [x, y, num, coord_idx]
        self._dots  = [[x, y, num, ci] for x, y, num, ci in dots]
        self._drag  = False
        self._moved = False
        self._last  = (0, 0)

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self._sw, self._sh = sw, sh
        self.geometry(f"{sw}x{sh}+0+0")

        from PIL import ImageGrab as _IG, ImageTk as _ITk
        self._bg_img = _ITk.PhotoImage(_IG.grab(all_screens=False).resize((sw, sh)))

        self._cv = tk.Canvas(self, highlightthickness=0, cursor="fleur")
        self._cv.pack(fill="both", expand=True)
        self._draw()

        self._cv.bind("<ButtonPress-1>",   self._on_press)
        self._cv.bind("<B1-Motion>",       self._on_drag)
        self._cv.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Escape>", lambda e: self._close())
        self.lift(); self.focus_force()

    def _draw(self):
        cv = self._cv; cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=self._bg_img)
        cv.create_rectangle(0, 0, self._sw, 36, fill="#1a252f", outline="")
        cv.create_text(self._sw//2, 18,
            text="드래그로 전체 이동  |  빈 곳 클릭: 저장 후 닫기  |  ESC: 취소",
            fill="#aaa", font=("맑은 고딕", 10))
        r = self.R
        d = next((x for x in DUNGEONS if x["key"] == self.key), None)
        color = d["color"] if d else "red"
        for x, y, num, _ in self._dots:
            cv.create_oval(x-r, y-r, x+r, y+r, fill=color, outline="white", width=2)
            cv.create_text(x, y, text=str(num), fill="white",
                           font=("맑은 고딕", 6, "bold"))

    def _on_press(self, e):
        if e.y < 36: return
        self._drag = True; self._moved = False; self._last = (e.x, e.y)

    def _on_drag(self, e):
        if not self._drag: return
        # 3px 미만 미세 끌림 무시 — 클릭할 때 좌표가 1~2px 밀려 저장되는 사고 방지
        if not self._moved:
            if abs(e.x - self._last[0]) <= 3 and abs(e.y - self._last[1]) <= 3: return
            self._moved = True
        dx = e.x - self._last[0]; dy = e.y - self._last[1]
        self._last = (e.x, e.y)
        for d in self._dots: d[0] += dx; d[1] += dy
        self._draw()

    def _on_release(self, e):
        if self._moved:
            self._drag = False; self._moved = False
        else:
            coords = self.app.cfg[self.key][self.slot_idx].get("coords", [])
            for x, y, num, ci in self._dots:
                if ci < len(coords) and coords[ci]:
                    coords[ci] = [x, y]
            self.app.cfg[self.key][self.slot_idx]["coords"] = coords
            save_cfg(self.app.cfg)
            self.app._refresh(self.key)
            self.app._status.set(f"✔ #{self.slot_idx+1:02d} 그룹 이동 저장 완료")
            self._close()

    def _close(self):
        self.destroy()
        if self._on_close:
            self.app.after(300, self._on_close)
        else:
            self.app.deiconify()


class _QuickPosOverlay(tk.Toplevel):
    """슬롯마다 클릭 한 번으로 좌표 전체를 이동하는 빠른 이동 오버레이"""

    def __init__(self, app, key, slot_idx, ref_coord, total_slots, on_close=None):
        super().__init__()
        self.app         = app
        self.key         = key
        self.slot_idx    = slot_idx   # 현재 처리 중인 슬롯
        self.ref_coord   = ref_coord  # 슬롯1 기준 좌표 (클릭1)
        self.total_slots = total_slots
        self._on_close   = on_close

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        self.attributes("-alpha", 0.01)  # 거의 투명 — 클릭만 잡음

        # 상단 안내 바
        bar = tk.Toplevel(self)
        bar.overrideredirect(True)
        bar.attributes("-topmost", True)
        bar.geometry(f"{sw}x44+0+0")
        bar.configure(bg="#1a252f")
        d = next((x for x in DUNGEONS if x["key"] == key), None)
        color = d["color"] if d else "#e74c3c"
        tk.Label(bar, text=f"슬롯 #{slot_idx+1:02d} / {total_slots}  —  이 슬롯의 클릭1 위치를 클릭하세요   |   ESC: 건너뜀",
                 font=("맑은 고딕", 12, "bold"), fg=color, bg="#1a252f").pack(expand=True)
        self._bar = bar

        cv = tk.Canvas(self, highlightthickness=0, cursor="crosshair",
                       bg="black")
        cv.pack(fill="both", expand=True)
        cv.bind("<ButtonPress-1>", self._on_click)
        self.bind("<Escape>", lambda e: self._skip())
        self.lift(); self.focus_force()

    def _on_click(self, e):
        rx, ry = self.ref_coord
        dx, dy = e.x - rx, e.y - ry
        coords = self.app.cfg[self.key][self.slot_idx].get("coords", [])
        for i, c in enumerate(coords):
            if c:
                coords[i] = [c[0] + dx, c[1] + dy]
        self.app.cfg[self.key][self.slot_idx]["coords"] = coords
        save_cfg(self.app.cfg)
        self.app._refresh(self.key)
        self.app._status.set(f"✔ #{self.slot_idx+1:02d} 이동 완료 ({dx:+d},{dy:+d})")
        self._next()

    def _skip(self):
        self.app._status.set(f"⏭ #{self.slot_idx+1:02d} 건너뜀")
        self._next()

    def _next(self):
        self._bar.destroy()
        self.destroy()
        if self._on_close:
            self.app.after(150, self._on_close)
        else:
            self.app.deiconify()


class _IslandPreviewOverlay(tk.Toplevel):
    """스크린샷 배경 + 개별 드래그 수정 미리보기
    dots: [(x, y, num, coord_idx), ...]
    """
    R = 5

    def __init__(self, app, key, slot_idx, dots):
        super().__init__()
        self.app       = app
        self.key       = key
        self.slot_idx  = slot_idx
        # [x, y, num, coord_idx]
        self._dots  = [[x, y, num, ci] for x, y, num, ci in dots]
        self._drag  = None
        self._moved = False
        self._last  = (0, 0)

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self._sw, self._sh = sw, sh
        self.geometry(f"{sw}x{sh}+0+0")

        from PIL import ImageGrab as _IG, ImageTk as _ITk
        self._bg_img = _ITk.PhotoImage(_IG.grab(all_screens=False).resize((sw, sh)))

        self._cv = tk.Canvas(self, highlightthickness=0, cursor="hand2")
        self._cv.pack(fill="both", expand=True)
        self._draw()

        self._cv.bind("<ButtonPress-1>",   self._on_press)
        self._cv.bind("<B1-Motion>",       self._on_drag)
        self._cv.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Escape>", lambda e: self._close())
        self.lift(); self.focus_force()

    def _draw(self):
        cv = self._cv; cv.delete("all")
        cv.create_image(0, 0, anchor="nw", image=self._bg_img)
        cv.create_rectangle(0, 0, self._sw, 36, fill="#1a252f", outline="")
        cv.create_text(self._sw//2, 18,
            text="점을 드래그해 이동 저장  |  빈 곳 클릭: 닫기  |  ESC: 닫기",
            fill="#aaa", font=("맑은 고딕", 10))
        r = self.R
        for x, y, num, _ in self._dots:
            cv.create_oval(x-r, y-r, x+r, y+r, fill="red", outline="white", width=2)
            cv.create_text(x, y, text=str(num), fill="white",
                           font=("맑은 고딕", 6, "bold"))

    def _hit(self, ex, ey):
        r = self.R + 6
        for i, (x, y, _, __) in enumerate(self._dots):
            if abs(ex - x) < r and abs(ey - y) < r:
                return i
        return None

    def _on_press(self, e):
        hit = self._hit(e.x, e.y)
        self._drag  = hit
        self._moved = False
        self._last  = (e.x, e.y)

    def _on_drag(self, e):
        if self._drag is None: return
        # 3px 미만 미세 끌림 무시 — 클릭할 때 좌표가 1~2px 밀려 저장되는 사고 방지
        if not self._moved:
            if abs(e.x - self._last[0]) <= 3 and abs(e.y - self._last[1]) <= 3: return
            self._moved = True
        dx = e.x - self._last[0]; dy = e.y - self._last[1]
        self._last = (e.x, e.y)
        self._dots[self._drag][0] += dx
        self._dots[self._drag][1] += dy
        self._draw()

    def _on_release(self, e):
        if self._drag is not None and self._moved:
            x, y, num, ci = self._dots[self._drag]
            # 전체보기(slot_idx=None)에서는 ci가 (슬롯, 클릭) 튜플로 들어온다
            si, cj = ci if isinstance(ci, tuple) else (self.slot_idx, ci)
            self.app.cfg[self.key][si]["coords"][cj] = [x, y]
            save_cfg(self.app.cfg)
            self.app._refresh(self.key)
            self.app._status.set(f"✔ 클릭{num} 이동 저장: ({x},{y})")
            self._drag = None; self._moved = False
        elif self._drag is None:
            self._close()
        else:
            self._drag = None

    def _close(self):
        self.destroy()
        self.app.deiconify()


if __name__ == "__main__":
    focus = None
    if len(sys.argv) > 1:
        try:
            focus = int(sys.argv[1])
        except ValueError:
            pass
    app = IslandApp(focus_idx=focus)
    app.mainloop()

