"""
lineagem_watchdog.py
메인런처가 꺼져 있으면 켜고 '맨 뒤'로 보낸다 (최소화하지 않음)
"""
import subprocess, sys, os, time
import win32gui, win32con

# 🚨 **저장소 폴더(Moon-AI)에서 켜지면 좌표를 읽기 전에 바탕화면 쪽으로 넘기고 꺼진다** (2026-12-01 사용자:
#    *"재부팅 하니까 여기랑 좌표를 가져가서 기존 좌표가 없어짐, 재시작해야지 기존 좌표로 돌아왔어"*).
#    런처는 **자기 폴더의** coords.json 을 읽는다. 저장소 폴더에도 런처와 **메인의 옛 좌표**가 있어서,
#    재부팅 때 그쪽이 먼저 켜지면 메인 좌표로 돌고 **뮤텍스를 쥐어** 바탕화면 런처가 못 켜졌다.
#    🚫 이 검사를 없애지 말 것 — 저장소 폴더의 좌표 파일은 그 컴퓨터 것이 아니다.
try:
    import os as _rg_os, sys as _rg_sys, subprocess as _rg_sp, time as _rg_t
    _rg_b = _rg_os.path.dirname(_rg_os.path.abspath(__file__))
    _rg_d = _rg_os.path.dirname(_rg_b)
    _rg_me = _rg_os.path.basename(_rg_os.path.abspath(__file__))
    if (_rg_os.path.isdir(_rg_os.path.join(_rg_b, ".git"))
            and _rg_os.path.exists(_rg_os.path.join(_rg_d, _rg_me))):
        _rg_wd = _rg_os.path.join(_rg_d, "lineagem_watchdog.py")
        _rg_go = _rg_wd if _rg_os.path.exists(_rg_wd) else _rg_os.path.join(_rg_d, _rg_me)
        try:
            _rg_lg = _rg_os.path.join(_rg_os.environ.get("LOCALAPPDATA", _rg_d), "MoonAI", "click_log.txt")
            with open(_rg_lg, "a", encoding="utf-8") as _rg_f:
                _rg_f.write(_rg_t.strftime("%m-%d %H:%M:%S ") + "[시작] 🚨 저장소 폴더에서 " + _rg_me
                            + " 가 켜졌다 (" + _rg_b + ") — 그 폴더 좌표는 이 컴퓨터 것이 아니다 → 바탕화면 "
                            + _rg_os.path.basename(_rg_go) + " 로 넘기고 끈다" + chr(10))
        except Exception:
            pass
        _rg_x = _rg_sys.executable
        if _rg_x.lower().endswith("python.exe"):
            _rg_x = _rg_x[:-10] + "pythonw.exe"
        _rg_sp.Popen([_rg_x, _rg_go], cwd=_rg_d, creationflags=0x08000000)
        _rg_sys.exit(0)
except SystemExit:
    raise
except Exception:
    pass


BASE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.join(BASE, "lineagem_launcher.py")
PYW = sys.executable.replace("python.exe", "pythonw.exe")


def find_launcher_hwnd():
    result = []
    def cb(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            t = win32gui.GetWindowText(hwnd)
            if "리니지M 자동 실행" in t or "리니지M 자동실행" in t or "lineagem" in t.lower():
                result.append(hwnd)
    win32gui.EnumWindows(cb, None)
    return result[0] if result else None


def is_launcher_running():
    # 런처가 켜져 있으면 창이 존재(최소화 상태여도 IsWindowVisible=True)
    return find_launcher_hwnd() is not None


def main():
    if is_launcher_running():
        return  # 이미 실행 중

    # 런처 실행
    subprocess.Popen([PYW, LAUNCHER])

    # 창이 뜨면 최소화하지 않고 '맨 뒤'로만 보낸다 (2026-08-11 사용자 지시)
    # — 최소화하면 작업표시줄에서 다시 꺼내야 해서 불편하다
    for _ in range(30):
        time.sleep(1)
        hwnd = find_launcher_hwnd()
        if hwnd:
            # 🟣 **수요일에는 뒤로 보내지 않는다** (2026-12-02 사용자: *"수요일에 재부팅 하면은 항상 메인런처를 앞으로
            #    나오게 해죠 퍼플보다 위에"*) — 점검 뒤 퍼플이 전체 화면으로 떠서 런처가 그 뒤에 숨었다.
            if time.localtime().tm_wday == 2:
                try:
                    win32gui.SetWindowPos(hwnd, win32con.HWND_TOP, 0, 0, 0, 0,
                                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                                          | win32con.SWP_NOACTIVATE)
                except Exception:
                    pass
                break
            try:
                win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0,
                                      win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                                      | win32con.SWP_NOACTIVATE)
            except Exception:
                pass
            break


if __name__ == "__main__":
    main()
