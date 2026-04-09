"""
Mouse Movement Capture & Web Visualizer
Uses Windows Raw Input API to capture relative hardware mouse deltas.
Works in FPS games where the OS locks the cursor to screen center.
"""

import ctypes
import ctypes.wintypes as wintypes
import threading
import time
import math
from flask import Flask, render_template
from flask_socketio import SocketIO

# ── Windows API ───────────────────────────────────────────────────────────────
user32   = ctypes.WinDLL('user32',   use_last_error=True)
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

WM_INPUT        = 0x00FF
WM_DESTROY      = 0x0002
RIM_TYPEMOUSE   = 0
RID_INPUT       = 0x10000003
RIDEV_INPUTSINK = 0x00000100   # receive input even when another window is focused
HWND_MESSAGE    = wintypes.HWND(-3)

# Mouse button flags in RAWMOUSE.usButtonFlags
RI_MOUSE_LEFT_BUTTON_DOWN  = 0x0001
RI_MOUSE_LEFT_BUTTON_UP    = 0x0002
RI_MOUSE_RIGHT_BUTTON_DOWN = 0x0004
RI_MOUSE_RIGHT_BUTTON_UP   = 0x0008
RI_MOUSE_WHEEL             = 0x0400

WNDPROCTYPE = ctypes.WINFUNCTYPE(
    ctypes.c_longlong,
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
)

# ── Win32 Structures ──────────────────────────────────────────────────────────
class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ('cbSize',        wintypes.UINT),
        ('style',         wintypes.UINT),
        ('lpfnWndProc',   WNDPROCTYPE),
        ('cbClsExtra',    ctypes.c_int),
        ('cbWndExtra',    ctypes.c_int),
        ('hInstance',     wintypes.HMODULE),
        ('hIcon',         wintypes.HANDLE),
        ('hCursor',       wintypes.HANDLE),
        ('hbrBackground', wintypes.HANDLE),
        ('lpszMenuName',  wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
        ('hIconSm',       wintypes.HANDLE),
    ]

class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ('usUsagePage', ctypes.c_ushort),
        ('usUsage',     ctypes.c_ushort),
        ('dwFlags',     ctypes.c_ulong),
        ('hwndTarget',  wintypes.HWND),
    ]

class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ('dwType',  ctypes.c_ulong),
        ('dwSize',  ctypes.c_ulong),
        ('hDevice', wintypes.HANDLE),   # 8 bytes on 64-bit
        ('wParam',  wintypes.WPARAM),   # 8 bytes on 64-bit
    ]

class RAWMOUSE(ctypes.Structure):
    # usFlags (2b) + 2b auto-padding + ulButtons (4b) + ulRawButtons (4b)
    # + lLastX (4b) + lLastY (4b) + ulExtraInformation (4b) = 24 bytes
    _fields_ = [
        ('usFlags',            ctypes.c_ushort),
        ('ulButtons',          ctypes.c_ulong),   # union; includes usButtonFlags (lo16)
        ('ulRawButtons',       ctypes.c_ulong),
        ('lLastX',             ctypes.c_long),
        ('lLastY',             ctypes.c_long),
        ('ulExtraInformation', ctypes.c_ulong),
    ]

class _RAWINPUT_DATA(ctypes.Union):
    _fields_ = [('mouse', RAWMOUSE)]

class RAWINPUT(ctypes.Structure):
    _fields_ = [
        ('header', RAWINPUTHEADER),
        ('data',   _RAWINPUT_DATA),
    ]

class MSG(ctypes.Structure):
    _fields_ = [
        ('hwnd',    wintypes.HWND),
        ('message', wintypes.UINT),
        ('wParam',  wintypes.WPARAM),
        ('lParam',  wintypes.LPARAM),
        ('time',    wintypes.DWORD),
        ('pt',      wintypes.POINT),
    ]

# ── Screen Resolution ─────────────────────────────────────────────────────────
def get_screen_size():
    try:
        user32.SetProcessDPIAware()
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080

SCREEN_W, SCREEN_H = get_screen_size()
print(f"🖥  Screen: {SCREEN_W}×{SCREEN_H}")

# ── Shared State ──────────────────────────────────────────────────────────────
state = {
    # Virtual cursor — accumulated from raw deltas, clamped to screen bounds
    'vx': SCREEN_W // 2,
    'vy': SCREEN_H // 2,
    'prev_vx': SCREEN_W // 2,
    'prev_vy': SCREEN_H // 2,
    'speed': 0.0,
    'total_distance': 0.0,
    'clicks': 0,
    'scrolls': 0,
    'last_time': time.time(),
}
lock = threading.Lock()

# ── Flask / SocketIO ──────────────────────────────────────────────────────────
app = Flask(__name__)
app.config['SECRET_KEY'] = 'mouse-viz-secret'
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

# ── Emit helpers (called from Raw Input thread) ───────────────────────────────
def handle_move(dx, dy):
    now = time.time()
    with lock:
        dt = now - state['last_time']
        state['prev_vx'] = state['vx']
        state['prev_vy'] = state['vy']
        # Accumulate delta into virtual position, clamped to screen
        state['vx'] = max(0, min(SCREEN_W - 1, state['vx'] + dx))
        state['vy'] = max(0, min(SCREEN_H - 1, state['vy'] + dy))
        dist  = math.hypot(dx, dy)
        speed = dist / dt if dt > 0.001 else 0
        state['speed'] = speed
        state['total_distance'] += dist
        state['last_time'] = now
        payload = {
            'x': state['vx'],  'y': state['vy'],
            'px': state['prev_vx'], 'py': state['prev_vy'],
            'speed':    round(speed, 1),
            'distance': round(state['total_distance'], 1),
            'clicks':   state['clicks'],
            'scrolls':  state['scrolls'],
        }
    socketio.emit('mouse_move', payload)


def handle_buttons(btn_flags):
    """Decode button flags from RAWMOUSE.ulButtons (lo 16 bits = usButtonFlags)."""
    bf = btn_flags & 0xFFFF   # usButtonFlags is the low 16 bits of ulButtons

    if bf & RI_MOUSE_LEFT_BUTTON_DOWN or bf & RI_MOUSE_RIGHT_BUTTON_DOWN:
        with lock:
            state['clicks'] += 1
            c = state['clicks']
            x, y = state['vx'], state['vy']
        socketio.emit('mouse_click', {'x': x, 'y': y, 'clicks': c})

    if bf & RI_MOUSE_WHEEL:
        with lock:
            state['scrolls'] += 1
            s = state['scrolls']
        socketio.emit('mouse_scroll', {'scrolls': s})


# ── Windows Raw Input Listener ─────────────────────────────────────────────────
@WNDPROCTYPE
def _wnd_proc(hwnd, msg, wparam, lparam):
    if msg == WM_INPUT:
        sz = ctypes.c_uint(0)
        user32.GetRawInputData(
            wintypes.HANDLE(lparam), RID_INPUT,
            None, ctypes.byref(sz),
            ctypes.sizeof(RAWINPUTHEADER),
        )
        if sz.value > 0:
            buf = (ctypes.c_byte * sz.value)()
            if user32.GetRawInputData(
                wintypes.HANDLE(lparam), RID_INPUT,
                buf, ctypes.byref(sz),
                ctypes.sizeof(RAWINPUTHEADER),
            ) == sz.value:
                ri = ctypes.cast(buf, ctypes.POINTER(RAWINPUT)).contents
                if ri.header.dwType == RIM_TYPEMOUSE:
                    dx = ri.data.mouse.lLastX
                    dy = ri.data.mouse.lLastY
                    bf = ri.data.mouse.ulButtons
                    if dx != 0 or dy != 0:
                        handle_move(dx, dy)
                    if bf & 0xFFFF:       # any button event
                        handle_buttons(bf)
        return 0
    elif msg == WM_DESTROY:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def run_raw_input_listener():
    hinstance  = kernel32.GetModuleHandleW(None)
    class_name = "MouseVizRawInput"

    wc = WNDCLASSEXW()
    wc.cbSize       = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc  = _wnd_proc
    wc.hInstance    = hinstance
    wc.lpszClassName = class_name

    if not user32.RegisterClassExW(ctypes.byref(wc)):
        print(f"[!] RegisterClassExW failed (err={ctypes.get_last_error()})")
        return

    hwnd = user32.CreateWindowExW(
        0, class_name, "MouseViz",
        0, 0, 0, 0, 0,
        HWND_MESSAGE, None, hinstance, None,
    )
    if not hwnd:
        print(f"[!] CreateWindowExW failed (err={ctypes.get_last_error()})")
        return

    rid            = RAWINPUTDEVICE()
    rid.usUsagePage = 0x01   # Generic Desktop Controls
    rid.usUsage     = 0x02   # Mouse
    rid.dwFlags     = RIDEV_INPUTSINK  # capture even when game/app has focus
    rid.hwndTarget  = hwnd

    if not user32.RegisterRawInputDevices(
        ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE)
    ):
        print(f"[!] RegisterRawInputDevices failed (err={ctypes.get_last_error()})")
        return

    print("🖱  Raw Input listener ready — works in FPS games!")

    msg = MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


# ── Flask Routes & SocketIO Events ────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@socketio.on('connect')
def on_connect():
    print('[+] Browser connected')
    socketio.emit('screen_info', {'w': SCREEN_W, 'h': SCREEN_H})

@socketio.on('disconnect')
def on_disconnect():
    print('[-] Browser disconnected')

# ── Entry Point ───────────────────────────────────────────────────────────────
if __name__ == '__main__':
    t = threading.Thread(target=run_raw_input_listener, daemon=True)
    t.start()
    time.sleep(0.3)
    print(f"🌐  Open http://localhost:5000 in your browser")
    socketio.run(app, host='0.0.0.0', port=5000, debug=False, allow_unsafe_werkzeug=True)
