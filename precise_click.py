"""
precise_click.py — 사용자가 마우스를 움직여도 클릭이 항상 지정 좌표에 찍히게 하는 공용 패치.

pyautogui.click / moveTo / mouseDown / mouseUp 을 SendInput 기반으로 교체한다.
SendInput 은 '한 번의 호출에 담긴 이벤트들 사이에 물리 마우스나 다른 프로그램의
입력이 끼어들지 않음'을 Windows 가 보장하므로(문서 명시), [이동+누름+뗌]을 한 번에
보내면 실행 중 사용자가 마우스를 움직여도 클릭은 지정 좌표에 정확히 찍힌다.
(기존 BlockInput 방식은 관리자 권한이 아니면 조용히 실패해 경합이 남아 있었음)
"""
import ctypes
import ctypes.wintypes
import time
import random

_MOVE   = 0x0001
_LDOWN  = 0x0002
_LUP    = 0x0004
_ABS    = 0x8000
_VDESK  = 0x4000


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def _abs_xy(x, y):
    """가상 데스크톱(모니터 전체) 기준 0~65535 정규화 좌표."""
    u = ctypes.windll.user32
    vx = u.GetSystemMetrics(76); vy = u.GetSystemMetrics(77)
    vw = u.GetSystemMetrics(78) or 1; vh = u.GetSystemMetrics(79) or 1
    nx = int(round((x - vx) * 65535 / max(vw - 1, 1)))
    ny = int(round((y - vy) * 65535 / max(vh - 1, 1)))
    return nx, ny


# 우리가 보낸 입력에 찍는 표식 (dwExtraInfo). 'MOON' 의 아스키.
# 원격 데스크톱에서는 **사람의 입력도 injected 로 들어오기 때문에**(2026-09-16 실측:
# 움직임 3577번·클릭 4번이 전부 flags=0x01) injected 표시만으로는 '우리 것'과
# '사람 것'을 구분할 수 없다. 그래서 우리가 보낸 것에만 이 표식을 찍어 구분한다.
# 사람의 입력은 extra=0 으로 들어온다(실측).
_OURS = 0x4D4F4F4E


def _send(x, y, btn_flags):
    """btn_flags 의 각 이벤트를 지정 좌표 고정(이동+절대좌표)으로 한 번에 전송."""
    u = ctypes.windll.user32
    nx, ny = _abs_xy(int(x), int(y))
    n = len(btn_flags)
    arr = (_INPUT * n)()
    for i, fl in enumerate(btn_flags):
        arr[i].type = 0                      # INPUT_MOUSE
        arr[i].mi.dx = nx; arr[i].mi.dy = ny
        arr[i].mi.mouseData = 0
        arr[i].mi.dwFlags = _MOVE | _ABS | _VDESK | fl
        arr[i].mi.time = 0; arr[i].mi.dwExtraInfo = _OURS
    return u.SendInput(n, ctypes.byref(arr), ctypes.sizeof(_INPUT)) == n


def install(pyautogui):
    """pyautogui 의 click/moveTo/mouseDown/mouseUp 을 정밀 버전으로 교체."""
    orig_click = pyautogui.click
    orig_move  = pyautogui.moveTo
    orig_down  = pyautogui.mouseDown
    orig_up    = pyautogui.mouseUp
    last_move  = [None]   # 최근 moveTo 타깃 — 좌표 없는 click() 이 이 지점을 찍음

    def click(x=None, y=None, *a, **kw):
        try:
            if x is None or y is None:
                if last_move[0] is not None:
                    x, y = last_move[0]
                else:
                    pt = ctypes.wintypes.POINT()
                    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                    x, y = pt.x, pt.y
            if _send(x, y, [0, _LDOWN, _LUP]):
                time.sleep(0.02)
                return
        except Exception:
            pass
        return orig_click(x, y, *a, **kw)

    def moveTo(x=None, y=None, *a, **kw):
        try:
            if x is not None and y is not None:
                last_move[0] = (int(x), int(y))
                if not kw.get("duration") and _send(x, y, [0]):
                    return
        except Exception:
            pass
        return orig_move(x, y, *a, **kw)

    def mouseDown(x=None, y=None, *a, **kw):
        try:
            if x is not None and y is not None and _send(x, y, [0, _LDOWN]):
                return
        except Exception:
            pass
        return orig_down(x, y, *a, **kw)

    def mouseUp(x=None, y=None, *a, **kw):
        try:
            if x is not None and y is not None and _send(x, y, [0, _LUP]):
                return
        except Exception:
            pass
        return orig_up(x, y, *a, **kw)

    pyautogui.click = click
    pyautogui.moveTo = moveTo
    pyautogui.mouseDown = mouseDown
    pyautogui.mouseUp = mouseUp

# ── 커서를 전혀 움직이지 않는 클릭 (창에 메시지로 직접 전달) ──────────────
# 사용자가 마우스를 쓰는 동안에도 겹치지 않는다. 다만 게임이 이런 '가짜 입력'을
# 받아주는지는 프로그램마다 달라서, 반드시 먼저 테스트해보고 써야 한다.
# 게임 쪽 창의 클래스 — 클라이언트 본체(GLFW30)뿐 아니라 그 위의 상단바(ngptop)와
# 옆의 이벤트 패널(CEFCLIENT)도 '눌러야 하는 창'이다. 스케줄 클릭1(상단바)·
# 클릭2(옆 패널)가 여기에 해당해서, 이걸 빼면 런처·클로드 창에 가려 클릭이 씹힌다.
GAME_CLASSES = ("GLFW30", "CEFCLIENT")


def _win_class(h):
    try:
        b = ctypes.create_unicode_buffer(256)
        ctypes.windll.user32.GetClassNameW(h, b, 256)
        return b.value
    except Exception:
        return ""


def is_game_window(h):
    """게임(클라이언트·상단바·옆 패널) 창이면 True. 런처·클로드 창은 False."""
    u = ctypes.windll.user32
    cls = _win_class(h)
    if cls in GAME_CLASSES:
        return True
    n = u.GetWindowTextLengthW(h)
    if not n:
        return False
    buf = ctypes.create_unicode_buffer(n + 1)
    u.GetWindowTextW(h, buf, n + 1)
    t = buf.value
    # '리니지M 자동 실행'(런처 Tk 창)은 넓은 영역을 덮고 있어 클릭을 삼킨다 → 제외
    return t.startswith("리니지M") and "자동 실행" not in t


def game_window_at(x, y):
    """그 좌표를 품고 있는 게임 창 핸들 — 다른 창이 위에 덮여 있어도 찾아낸다.
    (WindowFromPoint 는 '맨 위 창'을 주기 때문에, 런처·클로드 창이 가리면
     클릭이 엉뚱한 창으로 가서 게임이 못 받는다 → 씹힘의 주된 원인)"""
    u = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _cb(h, _):
        try:
            if not u.IsWindowVisible(h) or u.IsIconic(h):
                return True
            if not is_game_window(h):
                return True
            r = ctypes.wintypes.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            if r.left <= x < r.right and r.top <= y < r.bottom:
                found.append(h)
        except Exception:
            pass
        return True

    try:
        u.EnumWindows(_cb, 0)          # 위(앞)에서 아래 순서 — 첫 번째가 맨 위 게임 창
    except Exception:
        return None
    return found[0] if found else None


LAST = {}      # 마지막으로 신호를 보낸 창 (진단용 — 런처가 기록에 적는다)


def window_title(h):
    """창 제목 (없으면 빈 문자열)."""
    try:
        u = ctypes.windll.user32
        n = u.GetWindowTextLengthW(h)
        if not n:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def _target_hwnd(x, y):
    """클릭을 보낼 창 — 그 자리의 리니지M 창을 우선한다.
    어느 창으로 갔는지 LAST 에 남긴다 (씹힘 진단용)."""
    u = ctypes.windll.user32
    h = game_window_at(x, y)
    if h:
        LAST.clear()
        LAST.update(hwnd=int(h), title=window_title(h), game=True)
        return h
    pt = ctypes.wintypes.POINT(int(x), int(y))     # 리니지M이 아니면 예전처럼
    h2 = u.WindowFromPoint(pt) or None
    LAST.clear()
    LAST.update(hwnd=int(h2) if h2 else 0,
                title=window_title(h2) if h2 else "", game=False)
    return h2


def post_click(x, y, double=False):
    """화면 좌표 (x, y) 의 리니지M 창에 클릭 메시지를 보낸다. 커서는 그대로 둔다.
    창을 못 찾으면 False (부르는 쪽에서 진짜 클릭으로 넘어간다)."""
    u = ctypes.windll.user32
    hwnd = _target_hwnd(x, y)
    if not hwnd:
        return False
    cpt = ctypes.wintypes.POINT(int(x), int(y))
    u.ScreenToClient(hwnd, ctypes.byref(cpt))
    lp = ((cpt.y & 0xFFFF) << 16) | (cpt.x & 0xFFFF)
    WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP = 0x0200, 0x0201, 0x0202
    MK_LBUTTON = 0x0001
    # 누르는 시간이 너무 짧으면 게임이 무시한다 → 60~110ms 로 사람처럼
    u.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
    time.sleep(0.02)
    u.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
    time.sleep(random.uniform(0.06, 0.11))
    u.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)
    if double:
        time.sleep(0.06)
        u.PostMessageW(hwnd, WM_LBUTTONDOWN, MK_LBUTTON, lp)
        time.sleep(random.uniform(0.06, 0.11))
        u.PostMessageW(hwnd, WM_LBUTTONUP, 0, lp)
    return True


def post_move(x, y):
    """커서를 옮기지 않고 그 자리에 '마우스가 올라갔다'는 신호만 보낸다.
    (스케줄의 '마우스 이동'처럼 올려놓기만 하면 되는 자리에 쓴다)"""
    u = ctypes.windll.user32
    hwnd = _target_hwnd(x, y)
    if not hwnd:
        return False
    cpt = ctypes.wintypes.POINT(int(x), int(y))
    u.ScreenToClient(hwnd, ctypes.byref(cpt))
    lp = ((cpt.y & 0xFFFF) << 16) | (cpt.x & 0xFFFF)
    u.PostMessageW(hwnd, 0x0200, 0, lp)          # WM_MOUSEMOVE
    return True


def post_wheel(x, y, notches):
    """커서를 옮기지 않고 그 자리에 휠을 굴린다 (양수=위로)."""
    u = ctypes.windll.user32
    hwnd = _target_hwnd(x, y)
    if not hwnd:
        return False
    lp = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)   # 휠은 화면 좌표
    wp = (int(notches) * 120) << 16
    u.PostMessageW(hwnd, 0x020A, wp, lp)                  # WM_MOUSEWHEEL
    return True


# ── 사람이 마우스를 쓰고 있는지 감시 (2026-08-21) ─────────────────────────
# 예전에는 '커서 위치가 변했나'만 봐서, 사용자가 **움직이지 않고 클릭만** 하면
# 감지하지 못하고 그 위에 자동 클릭이 겹쳐 들어갔다(= 팅김).
# 저수준 훅으로 물리 마우스 이벤트만 골라 본다 (우리가 보낸 SendInput 은 injected
# 표시가 붙어 있어 제외된다).
_WATCH = {"on": False, "ts": 0.0, "down": False, "keys": set(),
          # 사람이 **직접** 누른 마지막 클릭 (우리가 보낸 클릭은 injected 라 안 센다).
          # 🏷 아이템 등록이 '내가 클릭한 그 자리/그 창'을 알아내는 데 쓴다 (2026-09-16).
          "click_n": 0, "click_xy": (0, 0)}
_LLMHF_INJECTED = 0x00000001
_LLMHF_LOWER_IL_INJECTED = 0x00000002
_LLKHF_INJECTED = 0x00000010          # 키보드 — 우리가 보낸 키에 붙는 표시


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", ctypes.c_ulong), ("scanCode", ctypes.c_ulong),
                ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", ctypes.wintypes.POINT), ("mouseData", ctypes.c_ulong),
                ("flags", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.c_size_t)]


def _watch_thread():
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    try:
        # 🐢 훅 스레드는 늦으면 마우스 전체가 늦는다 — 윈도가 먼저 돌리게 한다 (2026-12-01)
        k.SetThreadPriority(k.GetCurrentThread(), 2)      # THREAD_PRIORITY_HIGHEST
        k.GetTickCount.restype = ctypes.c_ulong
    except Exception:
        pass
    # 64비트에서 포인터가 잘리지 않게 형을 정확히 지정한다 (안 하면 훅 등록 실패)
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                  ctypes.c_size_t, ctypes.POINTER(_MSLLHOOKSTRUCT))
    u.SetWindowsHookExW.restype = ctypes.c_void_p
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, ctypes.c_ulong]
    u.CallNextHookEx.restype = ctypes.c_ssize_t
    u.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                 ctypes.c_size_t, ctypes.POINTER(_MSLLHOOKSTRUCT)]
    k.GetModuleHandleW.restype = ctypes.c_void_p

    def _proc(code, wparam, lparam):
        try:
            if code >= 0:
                fl = lparam.contents.flags
                ours = (int(lparam.contents.dwExtraInfo) == _OURS)
                # 🐢 입력 지연 재기 (2026-12-01) — 그 입력이 생긴 시각과 지금의 차이.
                #    이 훅이 늦게 돌면 **마우스 전체가 그만큼 늦는다** (윈도가 기다린다).
                #    80ms 넘는 것만 적어둔다 → 런처가 기록에 남긴다 (`lag_take`).
                if not ours:
                    _d = (k.GetTickCount() - int(lparam.contents.time)) & 0xFFFFFFFF
                    if 80 <= _d < 60000:
                        _lg = _WATCH.setdefault("lag", [])
                        if len(_lg) < 200:
                            _lg.append((time.time(), _d, int(wparam)))
                # 🏷 아이템 등록 — '사람이 누른 클릭' 은 **우리 표식이 없는 것**으로 본다.
                # injected 로 거르면 원격 데스크톱에서는 사용자의 클릭까지 사라진다
                # (2026-09-16 실측). 자동 클릭이 자기를 다시 부르는 것은 표식으로 막힌다.
                if wparam == 0x0201 and not ours:           # 왼쪽 버튼 누름
                    _WATCH["click_n"] = _WATCH.get("click_n", 0) + 1
                    _WATCH["click_xy"] = (int(lparam.contents.pt.x),
                                          int(lparam.contents.pt.y))
                # 📬 **움직임까지 포함한 '사람이 만진 시각'** — `_OURS` 표식만 제외한다
                #    (2026-10-20 우편 멈춤·재개용). `ts` 는 injected 를 전부 거르므로
                #    **원격 데스크톱에서는 사람의 움직임까지 사라진다**(2026-09-16 실측).
                #    그래서 클릭 세기와 **같은 기준**(표식 없는 것 = 사람)을 쓴다.
                #    우리가 보낸 것은 click·moveTo·mouseDown/Up 전부 `_send` 를 지나
                #    표식이 붙으므로 여기 안 걸린다 → 자동 클릭이 자기를 멈추지 않는다.
                #    ⚠ 마우스만 본다. 키보드는 우리가 보낸 ESC 에 표식이 없어
                #      '사람' 으로 오인돼 영영 멈추므로 쓰지 않는다.
                if not ours:
                    _WATCH["hts"] = time.time()
                # ts·down·keys 는 예전 규칙(injected 제외) 그대로 둔다 —
                # 용던고고의 '사람 손을 기다린다' 동작을 바꾸지 않기 위해서다.
                if not (fl & (_LLMHF_INJECTED | _LLMHF_LOWER_IL_INJECTED)):
                    _WATCH["ts"] = time.time()          # 사람이 만진 시각
                    if wparam in (0x0201, 0x0204, 0x0207):      # L/R/M 버튼 누름
                        _WATCH["down"] = True
                    elif wparam in (0x0202, 0x0205, 0x0208):    # 버튼 뗌
                        _WATCH["down"] = False
        except Exception:
            pass
        return u.CallNextHookEx(None, code, wparam, lparam)

    cb = HOOKPROC(_proc)
    _WATCH["cb"] = cb                      # 콜백이 사라지면 훅이 죽는다 — 참조 유지
    h = u.SetWindowsHookExW(14, cb, k.GetModuleHandleW(None), 0)
    if not h:
        _WATCH["on"] = False
        return

    # 키보드도 같이 본다 — 사용자가 키를 누르는 중에 자동 클릭이 들어가면 팅긴다.
    # 우리가 보낸 키(F11·녹화 재생 등)는 injected 표시가 붙어 걸러진다.
    KBPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int,
                                ctypes.c_size_t, ctypes.POINTER(_KBDLLHOOKSTRUCT))
    _CallNextKb = u.CallNextHookEx

    def _kproc(code, wparam, lparam):
        try:
            # ✋ 사람 키 (2026-12-10) — 실제 자판이거나, injected 라도 우리가 방금 보낸 것이 아니면
            if code >= 0:
                if (not (lparam.contents.flags & _LLKHF_INJECTED)
                        or time.time() - (_WATCH.get("our_kts") or 0.0) > OURS_KEY_WIN):
                    _WATCH["hkts"] = time.time()
            if code >= 0 and not (lparam.contents.flags & _LLKHF_INJECTED):
                _WATCH["ts"] = time.time()
                if wparam in (0x0100, 0x0104):          # 키 누름
                    _WATCH["kts_real"] = time.time()    # ⌨ 진짜 자판만 (2026-12-12 — 사람이 쓰는 클라 표시)
                    _WATCH["keys"].add(int(lparam.contents.vkCode))
                elif wparam in (0x0101, 0x0105):        # 키 뗌
                    _WATCH["keys"].discard(int(lparam.contents.vkCode))
        except Exception:
            pass
        return _CallNextKb(None, code, wparam, ctypes.cast(lparam, ctypes.c_void_p))

    kcb = KBPROC(_kproc)
    _WATCH["kcb"] = kcb
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, KBPROC, ctypes.c_void_p, ctypes.c_ulong]
    u.CallNextHookEx.argtypes = None       # 두 훅이 같이 쓰므로 형 검사는 끈다
    u.SetWindowsHookExW(13, kcb, k.GetModuleHandleW(None), 0)

    _WATCH["ts"] = 0.0
    msg = ctypes.wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))


def lag_take():
    """🐢 80ms 넘게 늦게 처리된 사람 입력 [(시각, 지연ms, 종류)] 을 꺼내고 비운다."""
    try:
        lg = _WATCH.get("lag") or []
        _WATCH["lag"] = []
        return lg
    except Exception:
        return []


def start_input_watch():
    """감시 시작 (여러 번 불러도 한 번만 켜진다). 실패하면 False."""
    if _WATCH["on"]:
        return True
    try:
        import threading
        import sys as _sys
        # 🐢 파이썬은 기본 5ms 마다 스레드를 바꾼다 — 다른 스레드가 일하는 동안
        #    훅이 그만큼 기다려 마우스가 버벅인다. 1ms 로 줄인다 (2026-12-01)
        try:
            if _sys.getswitchinterval() > 0.001:
                _sys.setswitchinterval(0.001)
        except Exception:
            pass
        _WATCH["on"] = True
        _WATCH["ts"] = 0.0
        threading.Thread(target=_watch_thread, daemon=True).start()
        time.sleep(0.05)
        return _WATCH["on"]
    except Exception:
        _WATCH["on"] = False
        return False


def last_click():
    """사람이 **직접** 누른 마지막 왼쪽 클릭 — (횟수, (x, y)).

    횟수가 늘었으면 '새로 눌렀다'는 뜻이다. 우리가 보낸 클릭은 injected 표시가
    붙어 세지 않으므로, 자동 클릭이 자기 자신을 다시 부르는 일이 없다."""
    if not _WATCH["on"]:
        return 0, (0, 0)
    return int(_WATCH.get("click_n", 0)), tuple(_WATCH.get("click_xy", (0, 0)))


def idle_seconds():
    """사람이 마우스를 마지막으로 만지고 지난 시간(초). 감시가 꺼져 있으면 큰 값."""
    if not _WATCH["on"]:
        return 999.0
    return time.time() - (_WATCH["ts"] or 0.0)


def mark_ours_key():
    """런처가 키를 보내기 직전에 부른다 — 바로 뒤에 훅에 오는 injected 키는 '우리 것' 으로 본다."""
    _WATCH["our_kts"] = time.time()


OURS_KEY_WIN = 1.5        # 우리가 키를 보낸 뒤 이 안에 오는 injected 키 = 우리 것


def human_idle_any():
    """✋ 사람이 **마우스 또는 키보드**를 마지막으로 만지고 지난 시간(초) (2026-12-10).

    `human_idle_seconds()` 는 마우스만 본다 → 키만 치고 있으면 '손을 뗐다' 로 보여
    🩹 자동복구가 끼어들어 키가 씹혔다 (사용자: *"그컴퓨터를 조작할려는데 복구가 되어버리니까 키가 씹혀"*).
    키보드: 실제 자판(injected 아님) = 사람 · injected 라도 **우리가 방금 보낸 키가 아니면** 사람
    (원격 조종 프로그램의 키는 injected 로 온다 — 2026-09-16 마우스와 같은 성질).
    🚫 지금은 자동복구만 쓴다 — 다른 기능의 '손 기다리기' 를 바꾸지 않으려고 따로 둔다."""
    if not _WATCH["on"]:
        return 999.0
    _t = max(_WATCH.get("hts") or 0.0, _WATCH.get("hkts") or 0.0)
    return 999.0 if _t <= 0 else time.time() - _t


def human_idle_seconds():
    """사람이 마우스를 마지막으로 만지고 지난 시간(초) — **움직임까지 포함**.

    `idle_seconds()` 와 다른 점: **우리 표식(`_OURS`)만** 제외한다.
    `idle_seconds()` 는 injected 를 전부 걸러서, **원격 데스크톱에서는 사람의
    입력까지 사라져 늘 '유휴'** 로 보인다 (2026-09-16 실측). 그래서 '사람이
    만지는 동안 멈춘다' 같은 판단에는 이쪽을 쓴다.

    감시가 꺼져 있거나 아직 한 번도 안 만졌으면 **큰 값**(= 유휴)을 돌려준다 —
    모를 때는 막지 않는 쪽이 안전하다."""
    if not _WATCH["on"]:
        return 999.0
    _t = _WATCH.get("hts") or 0.0
    return 999.0 if _t <= 0 else time.time() - _t


def button_down():
    """지금 사람이 마우스 버튼이나 키를 누르고 있는가.
    (뗌 신호를 놓쳐 '계속 눌림'으로 남는 것을 막으려고, 5초 넘게 조용하면 비운다)"""
    if not _WATCH["on"]:
        return False
    if idle_seconds() > 5.0:
        _WATCH["keys"].clear()
        _WATCH["down"] = False
        return False
    return bool(_WATCH["down"] or _WATCH["keys"])


# ── ⌨🖱 입력 감시를 **따로 뜬 작은 프로그램**에서 (2026-12-13) ─────────────────────
# 사용자: *"키도 안눌리고 이게 뭐야"* · *"한글로 하면 이상한 글씨만 나와"*.
# 📏 저수준 훅은 컴퓨터 **전체** 입력을 먼저 받는다 — 훅이 늦으면 윈도가 그만큼 기다려 키·마우스가 통째로 멈칫한다.
#    훅이 런처 안(파이썬 한 덩어리)에 있어서 런처가 16클라를 찍는 동안 늦었다:
#    12-13 18:09:45 물약감시 16클라 확인 바로 뒤 **1,109ms** · 10:40 875ms (`[입력지연]`).
# → 훅만 하는 프로그램(`pythonw precise_click.py --hook` · 높은 우선순위 · 다른 일 없음)이 공유 메모리에 시각을 적고,
#   런처는 읽기만 한다. 기능(사람 손·클릭 감지·키 감지·지연 기록)은 그대로다.
#   못 띄우면 예전처럼 런처 안에서 건다 (기능이 죽지 않게).
import mmap as _mmap
import os as _os
import sys as _sys2

HOOK_VER   = 1
_HK_MAGIC  = 0x4D4F4F4E
_HK_TAG    = "MoonAI_InputHook"
_HK_MUTEX  = "MoonAI_InputHook_mx"
_HK_LAGN   = 64


class _HkShm(ctypes.Structure):
    _fields_ = [("magic", ctypes.c_int), ("ver", ctypes.c_int), ("quit", ctypes.c_int), ("pid", ctypes.c_int),
                ("ts", ctypes.c_double), ("hts", ctypes.c_double), ("hkts", ctypes.c_double),
                ("kts_real", ctypes.c_double), ("our_kts", ctypes.c_double),
                ("beat", ctypes.c_double), ("alive", ctypes.c_double),
                ("click_n", ctypes.c_longlong), ("click_x", ctypes.c_int), ("click_y", ctypes.c_int),
                ("down", ctypes.c_int), ("nkeys", ctypes.c_int),
                ("lag_n", ctypes.c_longlong),
                ("lag_t", ctypes.c_double * _HK_LAGN), ("lag_d", ctypes.c_int * _HK_LAGN),
                ("lag_w", ctypes.c_int * _HK_LAGN)]


_HK = {"mm": None, "shm": None, "mode": None, "lag_seen": 0, "retry": 0.0}


def _hk_map():
    if _HK["shm"] is None:
        mm = _mmap.mmap(-1, ctypes.sizeof(_HkShm), tagname=_HK_TAG)
        _HK["mm"] = mm
        _HK["shm"] = _HkShm.from_buffer(mm)
    return _HK["shm"]


def _hk_alive(s, now=None):
    now = time.time() if now is None else now
    return s.magic == _HK_MAGIC and s.ver == HOOK_VER and now - s.alive < 6.0


def _hk_spawn():
    """감시 프로그램을 띄운다 (이미 살아 있으면 그대로) → 살아 있으면 True."""
    try:
        s = _hk_map()
        now = time.time()
        s.beat = now
        if _hk_alive(s, now):
            return True
        if s.magic == _HK_MAGIC and now - s.alive < 6.0:      # 다른 판이 살아 있다 → 끄고 새로
            s.quit = 1
            t0 = time.time()
            while time.time() - t0 < 3.5 and time.time() - s.alive < 6.0 and s.magic == _HK_MAGIC:
                time.sleep(0.1)
                if time.time() - s.alive > 2.5:
                    break
        s.quit = 0
        s.beat = time.time()
        import subprocess
        exe = _sys2.executable or "pythonw"
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        me = _os.path.abspath(__file__)
        subprocess.Popen([exe, me, "--hook"], cwd=_os.path.dirname(me),
                         creationflags=0x08000000, close_fds=True)
        t0 = time.time()
        while time.time() - t0 < 5.0:
            time.sleep(0.1)
            if _hk_alive(s):
                return True
        return False
    except Exception:
        return False


def _sync():
    """공유 메모리 → `_WATCH` (따로 뜬 감시를 쓸 때만)."""
    s = _HK.get("shm")
    if s is None or _HK.get("mode") != "proc":
        return
    try:
        now = time.time()
        s.beat = now
        _WATCH["ts"] = s.ts
        _WATCH["hts"] = s.hts
        _WATCH["hkts"] = s.hkts
        _WATCH["kts_real"] = s.kts_real
        _WATCH["click_n"] = int(s.click_n)
        _WATCH["click_xy"] = (int(s.click_x), int(s.click_y))
        _WATCH["down"] = bool(s.down)
        if s.nkeys > 0:
            _WATCH["keys"].add(-1)
        else:
            _WATCH["keys"].clear()
        n = int(s.lag_n)
        seen = _HK["lag_seen"]
        if n > seen:
            lg = _WATCH.setdefault("lag", [])
            for i in range(max(seen, n - _HK_LAGN), n):
                k = i % _HK_LAGN
                if len(lg) < 200:
                    lg.append((float(s.lag_t[k]), int(s.lag_d[k]), int(s.lag_w[k])))
            _HK["lag_seen"] = n
        # 감시 프로그램이 죽었으면 30초에 한 번 다시 띄운다
        if now - s.alive > 10.0 and now - _HK["retry"] > 30.0:
            _HK["retry"] = now
            import threading
            threading.Thread(target=_hk_spawn, daemon=True).start()
    except Exception:
        pass


def watch_get(k, default=None):
    _sync()
    return _WATCH.get(k, default)


_start_watch_inproc = start_input_watch


def start_input_watch():
    """감시 시작 (여러 번 불러도 한 번만) — 먼저 **따로 뜬 감시 프로그램**, 안 되면 런처 안에서."""
    if _WATCH["on"]:
        return True
    try:
        if _hk_spawn():
            s = _HK["shm"]
            _HK["lag_seen"] = int(s.lag_n)
            _HK["mode"] = "proc"
            _WATCH["on"] = True
            _sync()
            return True
    except Exception:
        pass
    _HK["mode"] = "inproc"
    return _start_watch_inproc()


_mark_ours_key0 = mark_ours_key


def mark_ours_key():
    _mark_ours_key0()
    s = _HK.get("shm")
    if s is not None and _HK.get("mode") == "proc":
        try:
            s.our_kts = _WATCH["our_kts"]
        except Exception:
            pass


def _hk_wrap(f):
    def g(*a, **kw):
        _sync()
        return f(*a, **kw)
    g.__name__, g.__doc__ = f.__name__, f.__doc__
    return g


for _n in ("last_click", "idle_seconds", "human_idle_any", "human_idle_seconds", "button_down", "lag_take"):
    globals()[_n] = _hk_wrap(globals()[_n])


def _hook_main():
    """⌨🖱 따로 뜬 감시 프로그램 — 훅만 건다 (다른 일 없음)."""
    u = ctypes.windll.user32
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    mx = k.CreateMutexW(None, False, _HK_MUTEX)
    if not mx or k.GetLastError() == 183:
        return
    try:
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00000080)   # HIGH_PRIORITY_CLASS
        k.SetThreadPriority(k.GetCurrentThread(), 2)
    except Exception:
        pass
    k.GetTickCount.restype = ctypes.c_ulong
    s = _hk_map()
    s.quit = 0
    s.pid = _os.getpid()
    s.ver = HOOK_VER
    s.alive = 0.0
    if s.beat <= 0:
        s.beat = time.time()
    keys = set()

    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.POINTER(_MSLLHOOKSTRUCT))
    KBPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.POINTER(_KBDLLHOOKSTRUCT))
    u.SetWindowsHookExW.restype = ctypes.c_void_p
    u.SetWindowsHookExW.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    u.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    u.CallNextHookEx.restype = ctypes.c_ssize_t
    u.CallNextHookEx.argtypes = None
    k.GetModuleHandleW.restype = ctypes.c_void_p

    def _mproc(code, wparam, lparam):
        try:
            if code >= 0:
                c = lparam.contents
                fl = c.flags
                ours = (int(c.dwExtraInfo) == _OURS)
                now = time.time()
                if not ours:
                    d = (k.GetTickCount() - int(c.time)) & 0xFFFFFFFF
                    if 80 <= d < 60000:
                        i = int(s.lag_n) % _HK_LAGN
                        s.lag_t[i] = now
                        s.lag_d[i] = d
                        s.lag_w[i] = int(wparam)
                        s.lag_n += 1
                    if wparam == 0x0201:
                        s.click_x, s.click_y = int(c.pt.x), int(c.pt.y)
                        s.click_n += 1
                    s.hts = now
                if not (fl & (_LLMHF_INJECTED | _LLMHF_LOWER_IL_INJECTED)):
                    s.ts = now
                    if wparam in (0x0201, 0x0204, 0x0207):
                        s.down = 1
                    elif wparam in (0x0202, 0x0205, 0x0208):
                        s.down = 0
        except Exception:
            pass
        return u.CallNextHookEx(None, code, wparam, ctypes.cast(lparam, ctypes.c_void_p))

    def _kproc(code, wparam, lparam):
        try:
            if code >= 0:
                c = lparam.contents
                now = time.time()
                inj = c.flags & _LLKHF_INJECTED
                if not inj or now - s.our_kts > OURS_KEY_WIN:
                    s.hkts = now
                if not inj:
                    s.ts = now
                    if wparam in (0x0100, 0x0104):
                        s.kts_real = now
                        keys.add(int(c.vkCode))
                    elif wparam in (0x0101, 0x0105):
                        keys.discard(int(c.vkCode))
                    s.nkeys = len(keys)
        except Exception:
            pass
        return u.CallNextHookEx(None, code, wparam, ctypes.cast(lparam, ctypes.c_void_p))

    mcb, kcb = HOOKPROC(_mproc), KBPROC(_kproc)
    hm = u.SetWindowsHookExW(14, ctypes.cast(mcb, ctypes.c_void_p), k.GetModuleHandleW(None), 0)
    hk = u.SetWindowsHookExW(13, ctypes.cast(kcb, ctypes.c_void_p), k.GetModuleHandleW(None), 0)
    if not hm or not hk:
        return
    s.alive = time.time()
    s.magic = _HK_MAGIC                                   # 훅이 걸린 뒤에야 살아 있다고 적는다
    u.SetTimer(None, 0, 2000, None)
    msg = ctypes.wintypes.MSG()
    while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        if msg.message == 0x0113:                         # WM_TIMER — 살아 있다고 적고, 그만둘지 본다
            now = time.time()
            s.alive = now
            if s.quit or s.ver != HOOK_VER or now - s.beat > 300:   # 런처가 5분 넘게 안 읽으면 끝
                break
            if len(keys) and now - max(s.ts, 0) > 5:
                keys.clear()
                s.nkeys = 0
            continue
        u.TranslateMessage(ctypes.byref(msg))
        u.DispatchMessageW(ctypes.byref(msg))
    try:
        u.UnhookWindowsHookEx(hm)
        u.UnhookWindowsHookEx(hk)
    except Exception:
        pass
    s.alive = 0.0


if __name__ == "__main__" and "--hook" in _sys2.argv:
    _hook_main()
