#!/usr/bin/env python3
"""
Gomoku (五子棋) — 15×15 board, LAN multiplayer + local 2-player.

Forbidden-move rules for Black only:
  - 三三禁手 (double live-three)
  - 四四禁手 (double four)
  - 长连禁手 (overline: 6+ in a row)
Five-in-a-row always wins.  Ctrl+Z = undo (local only).

LAN:  Host = Black ●    Guest = White ○
      Host listens on port 9527; guest enters host IP to join.
"""

import queue
import socket
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog

# ── constants ─────────────────────────────────────────────────────────

SIZE = 15
CELL = 40
PAD = 40
R = 17
EMPTY = 0
BLACK = 1
WHITE = 2
_DIRS = [(0, 1), (1, 0), (1, 1), (1, -1)]
DEFAULT_PORT = 9527

# ── utility ───────────────────────────────────────────────────────────

def get_lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()

# ── game logic ────────────────────────────────────────────────────────

class Gomoku:

    def __init__(self):
        self.b = [[EMPTY] * SIZE for _ in range(SIZE)]
        self.cur = BLACK
        self.winner = None
        self.hist: list[tuple[int, int]] = []

    @property
    def done(self) -> bool:
        return self.winner is not None

    def play(self, r: int, c: int) -> tuple[bool, str]:
        if self.done:
            return False, "Game over."
        if not (0 <= r < SIZE and 0 <= c < SIZE):
            return False, "Out of bounds."
        if self.b[r][c] != EMPTY:
            return False, "Occupied."
        if self.cur == BLACK:
            why = self._forbidden(r, c)
            if why:
                return False, why
        self.b[r][c] = self.cur
        self.hist.append((r, c))
        if self._is_five(r, c):
            self.winner = self.cur
            nm = "Black" if self.cur == BLACK else "White"
            return True, f"{nm} wins!"
        if self._board_full():
            self.winner = None
            return True, "Draw — board full."
        self.cur = WHITE if self.cur == BLACK else BLACK
        return True, "OK"

    def undo(self) -> bool:
        if not self.hist:
            return False
        r, c = self.hist.pop()
        self.b[r][c] = EMPTY
        self.winner = None
        self.cur = WHITE if self.cur == BLACK else BLACK
        return True

    def _is_five(self, r: int, c: int) -> bool:
        p = self.b[r][c]
        return any(self._count(r, c, dr, dc, p) >= 5 for dr, dc in _DIRS)

    def _count(self, r: int, c: int, dr: int, dc: int, p: int) -> int:
        n = 1
        for s in (-1, 1):
            nr, nc = r + s * dr, c + s * dc
            while 0 <= nr < SIZE and 0 <= nc < SIZE and self.b[nr][nc] == p:
                n += 1
                nr += s * dr
                nc += s * dc
        return n

    def _board_full(self) -> bool:
        return all(cell != EMPTY for row in self.b for cell in row)

    # ── forbidden-move engine (Black only) ────────────────────────

    def _forbidden(self, r: int, c: int) -> str | None:
        self.b[r][c] = BLACK
        if self._is_five(r, c):
            self.b[r][c] = EMPTY
            return None
        if any(self._count(r, c, dr, dc, BLACK) > 5 for dr, dc in _DIRS):
            self.b[r][c] = EMPTY
            return "长连禁手 (Overline: 6+ in a row)"
        fours = threes = 0
        for dr, dc in _DIRS:
            if self._is_four(r, c, dr, dc):   fours += 1
            if self._is_live_three(r, c, dr, dc): threes += 1
        self.b[r][c] = EMPTY
        if fours >= 2:   return "四四禁手 (Double-four)"
        if threes >= 2:  return "三三禁手 (Double live-three)"
        return None

    def _is_four(self, r: int, c: int, dr: int, dc: int) -> bool:
        w = self._window(r, c, dr, dc, 5)
        return self._can_make_n(w, 5, BLACK, 5)

    def _is_live_three(self, r: int, c: int, dr: int, dc: int) -> bool:
        w = self._window(r, c, dr, dc, 6)
        centre = 6
        for i in range(len(w)):
            if i == centre or w[i] != EMPTY:
                continue
            w[i] = BLACK
            if self._has_live_n(w, centre, BLACK, 4):
                w[i] = EMPTY
                return True
            w[i] = EMPTY
        return False

    @staticmethod
    def _can_make_n(w: list[int], centre: int, player: int, n: int) -> bool:
        for i in range(len(w)):
            if w[i] != EMPTY:
                continue
            w[i] = player
            if Gomoku._has_consec(w, centre, player, n):
                w[i] = EMPTY
                return True
            w[i] = EMPTY
        return False

    @staticmethod
    def _has_consec(w: list[int], must_cover: int, player: int, n: int) -> bool:
        for start in range(len(w) - n + 1):
            if not (start <= must_cover < start + n):
                continue
            if all(w[start + j] == player for j in range(n)):
                return True
        return False

    @staticmethod
    def _has_live_n(w: list[int], must_cover: int, player: int, n: int) -> bool:
        for start in range(len(w) - n - 1):
            if not (start <= must_cover < start + n + 2):
                continue
            if w[start] != EMPTY or w[start + n + 1] != EMPTY:
                continue
            if all(w[start + 1 + j] == player for j in range(n)):
                return True
        return False

    def _window(self, r: int, c: int, dr: int, dc: int, span: int) -> list[int]:
        out = []
        for i in range(-span, span + 1):
            nr, nc = r + i * dr, c + i * dc
            if 0 <= nr < SIZE and 0 <= nc < SIZE:
                out.append(self.b[nr][nc])
            else:
                out.append(-1)
        return out


# ── network peer ──────────────────────────────────────────────────────

class NetworkPeer:
    """Runs network I/O in a background thread.
    Pushes received moves onto a thread-safe queue; the UI polls it."""

    def __init__(self, is_host: bool, host_ip: str, port: int):
        self.is_host = is_host
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._conn: socket.socket | None = None
        self._q: queue.Queue = queue.Queue()       # ("move",r,c) | ("connected",) | ("error",msg)
        self._running = True

        if is_host:
            self._sock.bind(("0.0.0.0", port))
            self._sock.listen(1)
            self._sock.settimeout(120)
        else:
            self._sock.settimeout(10)

        t = threading.Thread(target=self._run, args=(host_ip, port), daemon=True)
        t.start()

    # ── public API (called from main thread) ──────────────────────

    def poll(self) -> list[tuple]:
        """Drain all pending events.  Returns list of ("move",r,c) / ("connected",) / ("error",msg)."""
        events = []
        while True:
            try:
                events.append(self._q.get_nowait())
            except queue.Empty:
                break
        return events

    def send(self, r: int, c: int):
        try:
            if self._conn:
                self._conn.sendall(f"{r},{c}\n".encode())
        except Exception:
            pass

    def close(self):
        self._running = False
        try:
            if self._conn:
                self._conn.close()
        except Exception:
            pass
        try:
            self._sock.close()
        except Exception:
            pass

    # ── thread ────────────────────────────────────────────────────

    def _run(self, host_ip: str, port: int):
        try:
            if self.is_host:
                self._conn, _ = self._sock.accept()
            else:
                self._sock.connect((host_ip, port))
                self._conn = self._sock
            self._conn.settimeout(None)
            self._q.put(("connected",))
        except socket.timeout:
            self._q.put(("error", "Connection timed out."))
            return
        except OSError as e:
            self._q.put(("error", f"Connection failed: {e}"))
            return

        buf = b""
        while self._running:
            try:
                chunk = self._conn.recv(1024)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.strip()
                    if line:
                        r, c = map(int, line.split(b","))
                        self._q.put(("move", r, c))
            except Exception:
                break

        if self._running:
            self._q.put(("error", "Connection lost."))


# ── lobby screen ──────────────────────────────────────────────────────

LOBBY_BG = "#2c2c2c"
BTN_BG = "#444"
BTN_FG = "#eee"
BTN_HOVER = "#666"
TITLE_FG = "#f0d080"

class LobbyScreen:

    def __init__(self):
        self.result: tuple[str, str, int] = ("", "", 0)
        self._win = tk.Tk()
        self._win.title("Gomoku 五子棋")
        self._win.resizable(False, False)
        W, H = 480, 420
        self._cv = tk.Canvas(self._win, width=W, height=H, bg=LOBBY_BG,
                             highlightthickness=0)
        self._cv.pack()

        self._cv.create_text(W // 2, 60, text="五 子 棋",
                             font=("Arial", 32, "bold"), fill=TITLE_FG)
        self._cv.create_text(W // 2, 100, text="Gomoku",
                             font=("Arial", 14), fill="#999")

        self._btns: list[tuple[int, int, int, int, str, str]] = []
        y0, bh, gap, bw, cx = 150, 54, 16, 300, W // 2

        def add(label: str, key: str):
            l = cx - bw // 2
            r = cx + bw // 2
            t = y0 + len(self._btns) * (bh + gap)
            b = t + bh
            self._btns.append((l, t, r, b, label, key))
            self._cv.create_rectangle(l, t, r, b, fill=BTN_BG, outline="#555",
                                      width=1, tags=("btn", key))
            self._cv.create_text(cx, t + bh // 2, text=label,
                                 font=("Arial", 15), fill=BTN_FG, tags=("btn", key))

        add("Create Room  (Host · Black ●)", "host")
        add("Join Room  (Guest · White ○)",   "join")
        add("Local 2-Player  (same machine)",  "local")

        self._cv.bind("<Motion>", self._on_motion)
        self._cv.bind("<Button-1>", self._on_click)
        self._win.mainloop()

    def _on_motion(self, ev):
        for l, t, r, b, _label, key in self._btns:
            fill = BTN_HOVER if l <= ev.x <= r and t <= ev.y <= b else BTN_BG
            self._cv.itemconfigure(key, fill=fill)

    def _on_click(self, ev):
        for l, t, r, b, _label, key in self._btns:
            if l <= ev.x <= r and t <= ev.y <= b:
                if key == "join":
                    host = simpledialog.askstring(
                        "Join Room", "Enter host IP address:", parent=self._win)
                    if not host:
                        return
                    port_str = simpledialog.askstring(
                        "Join Room", f"Enter port (default {DEFAULT_PORT}):",
                        initialvalue=str(DEFAULT_PORT), parent=self._win)
                    try:
                        port = int(port_str) if port_str else DEFAULT_PORT
                    except ValueError:
                        port = DEFAULT_PORT
                    self.result = ("join", host, port)
                elif key == "host":
                    self.result = ("host", get_lan_ip(), DEFAULT_PORT)
                else:
                    self.result = ("local", "", 0)
                self._win.quit()
                self._win.destroy()
                return


# ── game board UI ─────────────────────────────────────────────────────

class BoardView:

    def __init__(self, game: Gomoku, my_color: int,
                 peer: NetworkPeer | None, is_local: bool,
                 host_ip: str = "", port: int = 0):
        self.g = game
        self.my_color = my_color
        self.peer = peer
        self.is_local = is_local
        self._connected = (peer is None)       # local play = always "connected"
        self._host_ip = host_ip
        self._port = port

        self._tk = tk.Tk()
        self._tk.title(self._title())
        self._tk.resizable(False, False)

        W = SIZE * CELL + PAD * 2
        H = SIZE * CELL + PAD * 2 + 44
        self._cv = tk.Canvas(self._tk, width=W, height=H, bg="#DEB887")
        self._cv.pack()
        self._cv.bind("<Button-1>", self._on_click)
        if is_local:
            self._tk.bind("<Control-z>", lambda _e: self._undo())
        self._tk.protocol("WM_DELETE_WINDOW", self._on_close)

        self._redraw()
        if peer is not None:
            self._tk.after(100, self._poll_network)
        self._tk.mainloop()

    # ── title ─────────────────────────────────────────────────────

    def _title(self) -> str:
        if self.peer is None:
            return "Gomoku 五子棋  —  Local 2-Player  |  Ctrl+Z = undo"
        if self.my_color == BLACK:
            return f"Gomoku  —  You: Black ● (Host)  |  Listening on :{self._port}"
        return f"Gomoku  —  You: White ○ (Guest)  |  Connected to {self._host_ip}"

    # ── draw ──────────────────────────────────────────────────────

    def _redraw(self):
        self._cv.delete("all")
        self._draw_grid()
        self._draw_stones()
        self._draw_status()

    def _draw_grid(self):
        for i in range(SIZE):
            x1, y1 = PAD + i * CELL, PAD
            x2, y2 = PAD + i * CELL, PAD + (SIZE - 1) * CELL
            self._cv.create_line(x1, y1, x2, y2, fill="#666")
            x1, y1 = PAD, PAD + i * CELL
            x2, y2 = PAD + (SIZE - 1) * CELL, PAD + i * CELL
            self._cv.create_line(x1, y1, x2, y2, fill="#666")
        for r, c in [(3, 3), (3, 7), (3, 11), (7, 3), (7, 7), (7, 11),
                      (11, 3), (11, 7), (11, 11)]:
            x, y = PAD + c * CELL, PAD + r * CELL
            self._cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#333", outline="")

    def _draw_stones(self):
        last = self.g.hist[-1] if self.g.hist else None
        for r in range(SIZE):
            for c in range(SIZE):
                v = self.g.b[r][c]
                if v == EMPTY:
                    continue
                x, y = PAD + c * CELL, PAD + r * CELL
                fill = "#1a1a1a" if v == BLACK else "#f0f0f0"
                ol = "#444" if v == BLACK else "#aaa"
                self._cv.create_oval(x - R, y - R, x + R, y + R,
                                     fill=fill, outline=ol, width=1)
                if (r, c) == last:
                    self._cv.create_oval(x - 5, y - 5, x + 5, y + 5,
                                         fill="#d44", outline="")

    def _draw_status(self):
        W = SIZE * CELL + PAD * 2
        y = SIZE * CELL + PAD * 2 + 22
        if not self._connected:
            txt = "Waiting for opponent to connect…"
        elif self.g.done:
            if self.g.winner is None:
                txt = "Draw — board full."
            else:
                nm = "Black" if self.g.winner == BLACK else "White"
                txt = f"{nm} wins!"
        else:
            if self.peer is not None and self.g.cur != self.my_color:
                side = "(opponent)"
            else:
                side = "(you)"
            nm = "Black ●" if self.g.cur == BLACK else "White ○"
            txt = f"{nm}'s turn  {side}"
        self._cv.create_text(W // 2, y, text=txt,
                             font=("Arial", 13, "bold"), fill="#333")

    # ── local input ────────────────────────────────────────────────

    def _on_click(self, ev):
        if self.g.done:
            return
        if not self._connected:
            return
        if self.g.cur != self.my_color:
            return

        c = round((ev.x - PAD) / CELL)
        r = round((ev.y - PAD) / CELL)
        if not (0 <= r < SIZE and 0 <= c < SIZE):
            return

        ok, msg = self.g.play(r, c)
        if not ok:
            messagebox.showwarning("Invalid move", msg)
            return

        self._redraw()

        if self.peer:
            self.peer.send(r, c)

        if self.g.done:
            messagebox.showinfo("Game Over", msg)

    def _undo(self):
        self.g.undo()
        self._redraw()

    # ── network polling ────────────────────────────────────────────

    def _poll_network(self):
        if self.peer is None:
            return
        for ev in self.peer.poll():
            kind = ev[0]
            if kind == "connected":
                self._connected = True
                self._tk.title(self._title())
                self._redraw()
            elif kind == "move":
                _kind, r, c = ev
                self._apply_remote(r, c)
            elif kind == "error":
                _kind, msg = ev
                if not self.g.done:
                    messagebox.showerror("Connection Error", msg)
                self.peer.close()
                self.peer = None
                self._connected = True  # allow local play to continue
                return
        self._tk.after(100, self._poll_network)

    def _apply_remote(self, r: int, c: int):
        if self.g.done:
            return
        ok, msg = self.g.play(r, c)
        if ok:
            self._redraw()
            if self.g.done:
                messagebox.showinfo("Game Over", msg)
        else:
            messagebox.showwarning("Remote move rejected", msg)

    def _on_close(self):
        if self.peer:
            self.peer.close()
        self._tk.destroy()


# ── entry point ───────────────────────────────────────────────────────

def main():
    lobby = LobbyScreen()
    mode, ip, port = lobby.result
    if not mode:
        return

    is_local = (mode == "local")
    is_host = (mode == "host")
    my_color = BLACK if (is_local or is_host) else WHITE

    peer = None
    if not is_local:
        peer = NetworkPeer(is_host, ip, port)

    g = Gomoku()
    BoardView(g, my_color, peer, is_local,
              host_ip=ip, port=port)


if __name__ == "__main__":
    main()
