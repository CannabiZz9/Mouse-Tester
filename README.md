# 🖱 MouseViz — Real-time Mouse Movement Visualizer

A Python + web app that captures **system-wide mouse movement** and visualizes it in a beautiful real-time dashboard in your browser.

Built with **Windows Raw Input API** — works even inside FPS games where the cursor is locked to the screen center.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🌊 **Trail Mode** | Draws your mouse path with speed-based color (cyan → indigo → red) |
| 🔥 **Heatmap Mode** | Accumulates hot zones where your mouse dwells most |
| ✨ **Both Mode** | Trail + heatmap overlaid simultaneously |
| 🎮 **FPS Compatible** | Uses Raw Input API — captures relative deltas even when cursor is locked |
| ⚡ **Real-time** | WebSocket streaming via Flask-SocketIO |
| 📊 **Live Stats** | Position, speed bar, total distance, click & scroll counters |
| 🌀 **Click Ripples** | Animated rings appear at every mouse click |
| 🌫 **Fade Toggle** | Old trails fade out over time (toggleable) |
| ⏸ **Pause / Clear** | Pause recording or wipe the canvas at any time |

---

## 🗂 Project Structure

```
HutTewa/
├── app.py                  # Python backend — Raw Input capture + Flask-SocketIO server
├── requirements.txt        # Python dependencies
└── templates/
    └── index.html          # Web visualization frontend (canvas + sidebar)
```

---

## 🚀 Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the server

```bash
python app.py
```

### 3. Open the visualizer

Navigate to **http://localhost:5000** in your browser.

Move your mouse anywhere on the screen — the trail appears in real time!

---

## ⚙️ How It Works

### Backend (`app.py`)

- Registers a **hidden message-only window** using the Win32 API
- Uses **`RegisterRawInputDevices`** with the `RIDEV_INPUTSINK` flag to receive `WM_INPUT` messages even when a game or other app has focus
- Extracts **`lLastX` / `lLastY`** relative deltas from `RAWMOUSE` — these are hardware delta values, unaffected by cursor locking
- Accumulates deltas into a **virtual cursor position** (clamped to screen bounds)
- Streams events to the browser via **Flask-SocketIO** (threading mode)

### Frontend (`templates/index.html`)

- Receives `screen_info` on connect to know the screen resolution
- Scales absolute virtual cursor coords proportionally to canvas size: `cx = (vx / screenW) * canvasW`
- Renders trail segments on a `<canvas>` with **glow effects** and speed-based color
- Renders a heatmap on a second canvas layer using a low-resolution accumulation grid
- Click ripple animations are drawn on a third UI canvas layer

### Why Raw Input instead of pynput?

`pynput` uses `SetWindowsHookEx` which reports **absolute cursor position**. In FPS games, the OS clamps the cursor to the screen center, so `pynput` always sees the same position and reports no movement.

The **Windows Raw Input API** bypasses this — it reads deltas directly from the HID (mouse hardware) before the OS applies any cursor restrictions.

---

## 🖥 Requirements

- **Windows** (Raw Input API is Windows-only)
- **Python 3.8+**
- A modern browser (Chrome / Edge / Firefox)

### Python packages

```
flask
flask-socketio
simple-websocket
```

> `ctypes` and `threading` are part of the Python standard library — no extra install needed.

---

## 🎮 Usage Tips

- **FPS games**: Start the server before launching your game. The visualizer captures all mouse movement even when the game window has exclusive focus.
- **Heatmap**: Switch to 🔥 Heat or ✨ Both mode to see where you've been spending time on screen.
- **Fade OFF**: Turn fade off if you want a permanent map of all movement over a session.
- **Clear**: Use 🗑 Clear Canvas to reset and start a fresh recording.

---

## 📄 License

MIT
