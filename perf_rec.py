# -*- coding: utf-8 -*-
"""🐢 버벅임 기록기 (2026-12-08 사용자: *"기록을 켜둬봐 재시작은 하지말고"*)

윈도우 예약작업 `MoonAI_PerfRec` 이 1시간마다 한 번 돌린다 → 한 줄 적고 끝난다 (약 15초).
🚫 게임을 누르지 않는다 · 아무것도 다시 켜지 않는다 · 창을 띄우지 않는다.
🚫 WMI 를 쓰지 않는다 (WMI 가 쌓이는 것이 의심 대상이라 기록기가 보태면 안 된다) —
   프로세스는 psutil, 성능 값은 typeperf(PDH) 로 읽는다.

적는 곳: %LOCALAPPDATA%\\MoonAI\\perf_log.txt (2MB 넘으면 앞 절반을 버린다)
비교 기준(재부팅 8분 뒤 · 2026-12-08 02:10): 클라 CPU 54% · WMI 핸들 1,097 · 클라 메모리 2.0GB ·
커밋 50GB · 페이지 파일 0MB · 그래픽 메모리 5.8GB.
"""
import os, sys, time, ctypes, subprocess, csv, io
import psutil

D = os.path.join(os.environ.get("LOCALAPPDATA", os.path.dirname(os.path.abspath(__file__))), "MoonAI")
os.makedirs(D, exist_ok=True)
LOG = os.path.join(D, "perf_log.txt")
NOWIN = 0x08000000

COUNTERS = [
    r"\Processor(_Total)\% Processor Time",
    r"\Memory\Pages Input/sec",
    r"\Memory\Available MBytes",
    r"\GPU Adapter Memory(*)\Dedicated Usage",
    r"\GPU Adapter Memory(*)\Shared Usage",
    r"\GPU Engine(*engtype_3D)\Utilization Percentage",
    r"\PhysicalDisk(_Total)\Avg. Disk Queue Length",
]


def counters():
    """typeperf 로 3번(2초 간격) 재서 평균 — 같은 종류(GPU 등)는 더한다."""
    out = {}
    try:
        r = subprocess.run(["typeperf"] + COUNTERS + ["-sc", "3", "-si", "2"], capture_output=True,
                           text=True, encoding="mbcs", errors="replace", timeout=40, creationflags=NOWIN)
        rows = [x for x in csv.reader(io.StringIO(r.stdout)) if len(x) > 1]
        head = rows[0]
        data = [x for x in rows[1:] if len(x) == len(head)]
        for ci in range(1, len(head)):
            name = head[ci]
            vals = []
            for x in data:
                try:
                    vals.append(float(x[ci]))
                except Exception:
                    pass
            if not vals:
                continue
            v = sum(vals) / len(vals)
            if "Dedicated Usage" in name:
                k = "gpu_ded"
            elif "Shared Usage" in name:
                k = "gpu_shr"
            elif "Utilization" in name:
                k = "gpu3d"
            elif "Processor Time" in name:
                k = "cpu"
            elif "Pages Input" in name:
                k = "pgin"
            elif "Available" in name:
                k = "avail"
            elif "Disk Queue" in name:
                k = "dq"
            else:
                continue
            out[k] = out.get(k, 0.0) + v
    except Exception as e:
        out["err"] = repr(e)[:60]
    return out


def gdi(pid):
    try:
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))
        if not h:
            return -1, -1
        g = ctypes.windll.user32.GetGuiResources(h, 0)
        u = ctypes.windll.user32.GetGuiResources(h, 1)
        k.CloseHandle(h)
        return g, u
    except Exception:
        return -1, -1


def main():
    t0 = time.time()
    procs = list(psutil.process_iter(["pid", "name", "cmdline"]))
    lm = [p for p in procs if (p.info["name"] or "").lower() == "lineagem.exe"]
    # 클라 CPU — 10초 동안 쓴 시간
    c0 = {}
    for p in lm:
        try:
            c0[p.pid] = sum(p.cpu_times()[:2])
        except Exception:
            pass
    cnt = counters()                       # 약 6초
    time.sleep(max(0.0, 10 - (time.time() - t0)))
    dt = time.time() - t0
    used = 0.0
    for p in lm:
        try:
            used += sum(p.cpu_times()[:2]) - c0.get(p.pid, 0)
        except Exception:
            pass
    ncpu = psutil.cpu_count() or 1
    lm_cpu = used / dt / ncpu * 100

    def mi(p):
        try:
            return p.memory_info()
        except Exception:
            return None
    mems = [m for m in (mi(p) for p in lm) if m]
    priv = [m.private / 2**30 for m in mems]
    ws = [m.rss / 2**30 for m in mems]

    # WMI 서비스 (서비스 관리자로 pid — WMI 를 안 쓴다)
    wmi_h = wmi_mb = -1
    try:
        wp = psutil.win_service_get("Winmgmt").pid()
        w = psutil.Process(wp)
        wmi_h = w.num_handles(); wmi_mb = w.memory_info().private / 2**20
    except Exception:
        pass
    prv_cpu = 0.0
    for p in procs:
        if (p.info["name"] or "").lower() == "wmiprvse.exe":
            try:
                prv_cpu += sum(p.cpu_times()[:2])
            except Exception:
                pass
    # 메모리 압축 · 오버레이
    comp = 0.0
    ovl = 0
    for p in procs:
        n = (p.info["name"] or "")
        if n == "Memory Compression":
            try:
                comp = p.memory_info().rss / 2**30
            except Exception:
                pass
        elif n.lower() == "ncoverlaycefweb32.exe":
            ovl += 1
    # 런처
    ln = ""
    for p in procs:
        cl = " ".join(p.info["cmdline"] or []) if (p.info["name"] or "").lower().startswith("python") else ""
        if "lineagem_launcher" in cl:
            try:
                g, u = gdi(p.pid)
                ln = "런처 %dMB 핸들%d GDI%d USER%d" % (p.memory_info().private / 2**20, p.num_handles(), g, u)
            except Exception:
                pass
    vm = psutil.virtual_memory(); sw = psutil.swap_memory()
    commit = (vm.total - vm.available) / 2**30
    try:
        class MS(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
                        ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
                        ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
                        ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                        ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
                        ("HandleCount", ctypes.c_ulong), ("ProcessCount", ctypes.c_ulong),
                        ("ThreadCount", ctypes.c_ulong)]
        ms = MS(); ms.cb = ctypes.sizeof(MS)
        ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(ms), ms.cb)
        pg = ms.PageSize
        commit = ms.CommitTotal * pg / 2**30
        climit = ms.CommitLimit * pg / 2**30
        knp = ms.KernelNonpaged * pg / 2**20
        htot = ms.HandleCount
    except Exception:
        climit = knp = htot = -1
    up_h = (time.time() - psutil.boot_time()) / 3600
    line = (time.strftime("%m-%d %H:%M") +
            f" | 켜진지 {up_h:.1f}시간"
            f" | CPU {cnt.get('cpu', -1):.0f}% · 클라합 {lm_cpu:.0f}% ({len(lm)}개)"
            f" | 클라메모리 평균 {sum(priv) / max(1, len(priv)):.2f}GB 최대 {max(priv or [0]):.2f}GB · 실제 {sum(ws) / max(1, len(ws)):.2f}GB"
            f" | 커밋 {commit:.0f}/{climit:.0f}GB · 남은RAM {cnt.get('avail', -1) / 1024:.1f}GB · 페이지파일 {sw.used / 2**30:.1f}GB"
            f" · 압축 {comp:.1f}GB · 읽어들임 {cnt.get('pgin', -1):.0f}/초"
            f" | WMI 핸들 {wmi_h} {wmi_mb:.0f}MB · 일꾼CPU누적 {prv_cpu:.0f}초"
            f" | 그래픽 {cnt.get('gpu_ded', -1) / 2**30:.1f}GB+공유 {cnt.get('gpu_shr', -1) / 2**30:.1f}GB · 3D {cnt.get('gpu3d', -1):.0f}%"
            f" | 디스크대기 {cnt.get('dq', -1):.2f}"
            f" | 전체핸들 {htot} · 커널비페이지 {knp:.0f}MB · 오버레이 {ovl}개"
            f" | {ln}" + (f" | 오류 {cnt['err']}" if "err" in cnt else "") + "\n")
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 2 * 2**20:
            with open(LOG, encoding="utf-8") as f:
                ls = f.readlines()
            with open(LOG, "w", encoding="utf-8") as f:
                f.writelines(ls[len(ls) // 2:])
    except Exception:
        pass
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line)
    if "--print" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        print(line, end="")


if __name__ == "__main__":
    main()
