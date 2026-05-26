#!/usr/bin/env python3
"""
Gomoku web server — Flask + SocketIO.
Supports:  vs-AI,  create-room / join-room (LAN / internet).
Access via http://<your-ip>:5000 on PC or mobile browser.
"""

import random
import string

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room, leave_room

# ── constants ─────────────────────────────────────────────────────────

SIZE = 15
EMPTY = 0
BLACK = 1
WHITE = 2
_DIRS = [(0, 1), (1, 0), (1, 1), (1, -1)]

# AI weights
W_WIN = 1000000
B_WIN = 500000
W_L4 = 50000
B_L4 = 30000
W_R4 = 10000
B_R4 = 8000
W_L3 = 5000
B_L3 = 4000
W_R3 = 800
B_R3 = 600
W_L2 = 300
B_L2 = 200
W_R2 = 50
B_R2 = 30
C_BIAS = 10

# ── game engine ───────────────────────────────────────────────────────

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
            return True, f"{'Black' if self.cur == BLACK else 'White'} wins!"
        if all(cell != EMPTY for row in self.b for cell in row):
            self.winner = None
            return True, "Draw — board full."
        self.cur = WHITE if self.cur == BLACK else BLACK
        return True, "OK"

    def _is_five(self, r, c):
        p = self.b[r][c]
        return any(self._count(r, c, dr, dc, p) >= 5 for dr, dc in _DIRS)

    def _count(self, r, c, dr, dc, p):
        n = 1
        for s in (-1, 1):
            nr, nc = r + s * dr, c + s * dc
            while 0 <= nr < SIZE and 0 <= nc < SIZE and self.b[nr][nc] == p:
                n += 1
                nr += s * dr
                nc += s * dc
        return n

    def _forbidden(self, r, c):
        self.b[r][c] = BLACK
        if self._is_five(r, c):
            self.b[r][c] = EMPTY
            return None
        if any(self._count(r, c, dr, dc, BLACK) > 5 for dr, dc in _DIRS):
            self.b[r][c] = EMPTY
            return "长连禁手 (Overline)"
        fours = threes = 0
        for dr, dc in _DIRS:
            if self._is_four(r, c, dr, dc):   fours += 1
            if self._is_live_three(r, c, dr, dc): threes += 1
        self.b[r][c] = EMPTY
        if fours >= 2:   return "四四禁手 (Double-four)"
        if threes >= 2:  return "三三禁手 (Double live-three)"
        return None

    def _is_four(self, r, c, dr, dc):
        w = self._window(r, c, dr, dc, 5)
        return self._can_make_n(w, 5, BLACK, 5)

    def _is_live_three(self, r, c, dr, dc):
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
    def _can_make_n(w, centre, player, n):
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
    def _has_consec(w, must_cover, player, n):
        for start in range(len(w) - n + 1):
            if not (start <= must_cover < start + n):
                continue
            if all(w[start + j] == player for j in range(n)):
                return True
        return False

    @staticmethod
    def _has_live_n(w, must_cover, player, n):
        for start in range(len(w) - n - 1):
            if not (start <= must_cover < start + n + 2):
                continue
            if w[start] != EMPTY or w[start + n + 1] != EMPTY:
                continue
            if all(w[start + 1 + j] == player for j in range(n)):
                return True
        return False

    def _window(self, r, c, dr, dc, span):
        out = []
        for i in range(-span, span + 1):
            nr, nc = r + i * dr, c + i * dc
            if 0 <= nr < SIZE and 0 <= nc < SIZE:
                out.append(self.b[nr][nc])
            else:
                out.append(-1)
        return out

    def board_json(self):
        return [[self.b[r][c] for c in range(SIZE)] for r in range(SIZE)]


# ── AI player ─────────────────────────────────────────────────────────

class AIPlayer:

    def __init__(self, game: Gomoku):
        self.g = game

    def pick(self) -> tuple[int, int]:
        best_score = -1
        best: list[tuple[int, int]] = []
        for r, c in self._candidates():
            if self.g.b[r][c] != EMPTY:
                continue
            sc = self._eval(r, c)
            if sc > best_score:
                best_score = sc
                best = [(r, c)]
            elif sc == best_score:
                best.append((r, c))
        return random.choice(best) if best else (SIZE // 2, SIZE // 2)

    def _candidates(self):
        seen = set()
        for r in range(SIZE):
            for c in range(SIZE):
                if self.g.b[r][c] != EMPTY:
                    for dr in range(-2, 3):
                        for dc in range(-2, 3):
                            nr, nc = r + dr, c + dc
                            if 0 <= nr < SIZE and 0 <= nc < SIZE and self.g.b[nr][nc] == EMPTY:
                                seen.add((nr, nc))
        return list(seen) if seen else [(r, c) for r in range(SIZE) for c in range(SIZE)]

    def _eval(self, r, c):
        self.g.b[r][c] = WHITE
        if self.g._is_five(r, c):
            self.g.b[r][c] = EMPTY
            return W_WIN
        sc = self._shape_score(r, c, WHITE, W_L4, W_R4, W_L3, W_R3, W_L2, W_R2)
        self.g.b[r][c] = EMPTY

        self.g.b[r][c] = BLACK
        if self.g._is_five(r, c):
            self.g.b[r][c] = EMPTY
            return B_WIN
        sc += self._shape_score(r, c, BLACK, B_L4, B_R4, B_L3, B_R3, B_L2, B_R2)
        self.g.b[r][c] = EMPTY

        sc += (SIZE // 2 - abs(r - SIZE // 2)) * C_BIAS
        sc += (SIZE // 2 - abs(c - SIZE // 2)) * C_BIAS
        return sc

    def _shape_score(self, r, c, p, w_l4, w_r4, w_l3, w_r3, w_l2, w_r2):
        sc = 0
        for dr, dc in _DIRS:
            cnt, opens, gap_ext = self._analyse(r, c, dr, dc, p)
            total = cnt + gap_ext
            if total >= 5:
                sc += w_l4 * 2
            elif total == 4 and opens == 2:
                sc += w_l4
            elif total == 4 and opens == 1:
                sc += w_r4
            elif total == 3 and opens == 2:
                sc += w_l3
            elif total == 3 and opens == 1:
                sc += w_r3
            elif total == 2 and opens == 2:
                sc += w_l2
            elif total == 2 and opens == 1:
                sc += w_r2
        return sc

    def _analyse(self, r, c, dr, dc, p):
        b = self.g.b
        left = 0
        nr, nc = r - dr, c - dc
        while 0 <= nr < SIZE and 0 <= nc < SIZE and b[nr][nc] == p:
            left += 1
            nr -= dr
            nc -= dc
        right = 0
        nr, nc = r + dr, c + dc
        while 0 <= nr < SIZE and 0 <= nc < SIZE and b[nr][nc] == p:
            right += 1
            nr += dr
            nc += dc
        cnt = left + right + 1
        left_open = (0 <= r - (left + 1) * dr < SIZE and
                     0 <= c - (left + 1) * dc < SIZE and
                     b[r - (left + 1) * dr][c - (left + 1) * dc] == EMPTY)
        right_open = (0 <= r + (right + 1) * dr < SIZE and
                      0 <= c + (right + 1) * dc < SIZE and
                      b[r + (right + 1) * dr][c + (right + 1) * dc] == EMPTY)
        opens = (1 if left_open else 0) + (1 if right_open else 0)
        gap_ext = 0
        if left_open:
            gr, gc = r - (left + 2) * dr, c - (left + 2) * dc
            if 0 <= gr < SIZE and 0 <= gc < SIZE and b[gr][gc] == p:
                gap_ext += 1
                gr -= dr
                gc -= dc
                while 0 <= gr < SIZE and 0 <= gc < SIZE and b[gr][gc] == p:
                    gap_ext += 1
                    gr -= dr
                    gc -= dc
        if right_open:
            gr, gc = r + (right + 2) * dr, c + (right + 2) * dc
            if 0 <= gr < SIZE and 0 <= gc < SIZE and b[gr][gc] == p:
                gap_ext += 1
                gr += dr
                gc += dc
                while 0 <= gr < SIZE and 0 <= gc < SIZE and b[gr][gc] == p:
                    gap_ext += 1
                    gr += dr
                    gc += dc
        return cnt, opens, gap_ext


# ── room manager ──────────────────────────────────────────────────────

class RoomManager:

    def __init__(self):
        self._rooms: dict[str, dict] = {}   # code -> {game, players: {BLACK: sid, WHITE: sid}, ai: bool}

    def create(self) -> str:
        code = ''.join(random.choices(string.ascii_uppercase, k=4))
        while code in self._rooms:
            code = ''.join(random.choices(string.ascii_uppercase, k=4))
        self._rooms[code] = {
            'game': Gomoku(),
            'players': {BLACK: None, WHITE: None},
        }
        return code

    def join(self, code: str, sid: str) -> int | None:
        """Returns color assigned, or None if room full / not found."""
        room = self._rooms.get(code)
        if room is None:
            return None
        if room['players'][BLACK] is None:
            room['players'][BLACK] = sid
            return BLACK
        if room['players'][WHITE] is None:
            room['players'][WHITE] = sid
            return WHITE
        return None

    def get_game(self, code: str) -> Gomoku | None:
        room = self._rooms.get(code)
        return room['game'] if room else None

    def get_opponent_sid(self, code: str, my_sid: str) -> str | None:
        room = self._rooms.get(code)
        if not room:
            return None
        for color, sid in room['players'].items():
            if sid and sid != my_sid:
                return sid
        return None

    def remove_player(self, sid: str):
        for code, room in list(self._rooms.items()):
            for color in (BLACK, WHITE):
                if room['players'][color] == sid:
                    room['players'][color] = None
            if room['players'][BLACK] is None and room['players'][WHITE] is None:
                del self._rooms[code]


# ── Flask app ─────────────────────────────────────────────────────────

app = Flask(__name__)
app.config['SECRET_KEY'] = 'gomoku-secret'
socketio = SocketIO(app, cors_allowed_origins="*")
rooms = RoomManager()

# Track AI games: sid -> Gomoku
ai_games: dict[str, Gomoku] = {}


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/health')
def health():
    return 'OK', 200


# ── SocketIO events ───────────────────────────────────────────────────

@socketio.on('create_room')
def on_create():
    code = rooms.create()
    join_room(code)
    color = rooms.join(code, request.sid)
    emit('room_created', {'code': code, 'color': color})


@socketio.on('join_room')
def on_join(data):
    code = data.get('code', '').upper()
    color = rooms.join(code, request.sid)
    if color is None:
        emit('error', {'message': 'Room not found or full.'})
        return
    join_room(code)
    game = rooms.get_game(code)
    emit('game_start', {
        'color': color,
        'board': game.board_json(),
        'current': game.cur,
        'done': game.done,
        'winner': game.winner,
    })
    # Notify opponent
    opp_sid = rooms.get_opponent_sid(code, request.sid)
    if opp_sid:
        emit('opponent_joined', {
            'board': game.board_json(),
            'current': game.cur,
        }, to=opp_sid)


@socketio.on('ai_game')
def on_ai_game():
    game = Gomoku()
    ai_games[request.sid] = game
    emit('game_start', {
        'color': BLACK,
        'board': game.board_json(),
        'current': game.cur,
        'done': False,
        'winner': None,
        'ai': True,
    })


@socketio.on('make_move')
def on_move(data):
    r = data.get('r')
    c = data.get('c')
    code = data.get('code')          # None for AI games
    is_ai = data.get('ai', False)

    if is_ai or code is None:
        game = ai_games.get(request.sid)
    else:
        game = rooms.get_game(code)

    if game is None:
        emit('error', {'message': 'Game not found.'})
        return

    if game.done or game.cur != data.get('color'):
        emit('error', {'message': 'Not your turn.'})
        return

    ok, msg = game.play(r, c)
    if not ok:
        emit('error', {'message': msg})
        return

    # Broadcast to opponent in room
    if code:
        opp_sid = rooms.get_opponent_sid(code, request.sid)
        board_data = {
            'board': game.board_json(),
            'current': game.cur,
            'done': game.done,
            'winner': game.winner,
            'message': msg if game.done else '',
            'last_move': [r, c],
        }
        emit('move_made', board_data, to=request.sid)
        if opp_sid:
            emit('move_made', board_data, to=opp_sid)
    else:
        # AI game — emit to self, then AI moves
        board_data = {
            'board': game.board_json(),
            'current': game.cur,
            'done': game.done,
            'winner': game.winner,
            'message': msg if game.done else '',
            'last_move': [r, c],
        }
        emit('move_made', board_data)

        # AI response
        if not game.done and game.cur == WHITE:
            ai = AIPlayer(game)
            ar, ac = ai.pick()
            ok2, msg2 = game.play(ar, ac)
            if ok2:
                ai_data = {
                    'board': game.board_json(),
                    'current': game.cur,
                    'done': game.done,
                    'winner': game.winner,
                    'message': msg2 if game.done else '',
                    'last_move': [ar, ac],
                }
                emit('move_made', ai_data)


@socketio.on('rematch')
def on_rematch(data):
    code = data.get('code')
    if not code:
        return
    room = rooms._rooms.get(code)
    if not room:
        return
    room['game'] = Gomoku()
    game = room['game']
    # Notify both players
    for color, sid in room['players'].items():
        if sid:
            emit('game_start', {
                'color': color,
                'board': game.board_json(),
                'current': game.cur,
                'done': False,
                'winner': None,
            }, to=sid)


@socketio.on('chat')
def on_chat(data):
    code = data.get('code')
    msg = (data.get('message') or '').strip()
    if not code or not msg:
        return
    if len(msg) > 200:
        msg = msg[:200]
    # Determine sender color
    room = rooms._rooms.get(code)
    if not room:
        return
    sender_color = None
    for c, sid in room['players'].items():
        if sid == request.sid:
            sender_color = c
            break
    if sender_color is None:
        return
    # Relay to opponent
    opp_sid = rooms.get_opponent_sid(code, request.sid)
    if opp_sid:
        emit('chat', {'message': msg, 'color': sender_color}, to=opp_sid)
    # Echo back to sender
    emit('chat', {'message': msg, 'color': sender_color}, to=request.sid)


@socketio.on('disconnect')
def on_disconnect():
    # Clean up AI games
    ai_games.pop(request.sid, None)
    # Clean up rooms
    for code, room in list(rooms._rooms.items()):
        for color in (BLACK, WHITE):
            if room['players'][color] == request.sid:
                room['players'][color] = None
                # Notify remaining player
                for c2, sid in room['players'].items():
                    if sid:
                        emit('opponent_left', to=sid)
        if room['players'][BLACK] is None and room['players'][WHITE] is None:
            del rooms._rooms[code]


# ── main ──────────────────────────────────────────────────────────────

if __name__ == '__main__':
    import sys, os, re
    import subprocess as _sp
    import threading as _th

    port = int(os.environ.get('PORT', 5000))
    tunnel_provider = None

    i = 1
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg in ('--tunnel', '--tunnel-ngrok'):
            tunnel_provider = 'ngrok'
        elif arg in ('--tunnel-ssh',):
            tunnel_provider = 'ssh'
        elif arg in ('--tunnel-bore',):
            tunnel_provider = 'bore'
        elif arg.startswith('--port='):
            port = int(arg.split('=')[1])
        elif arg.isdigit():
            port = int(arg)
        i += 1

    def get_lan_ip():
        import socket as _s
        s = _s.socket(_s.AF_INET, _s.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"
        finally:
            s.close()

    lan_ip = get_lan_ip()

    # ── start tunnel first (so it's ready when server starts) ─────

    public_url = None
    tunnel_proc = None

    if tunnel_provider == 'ssh':
        # SSH reverse tunnel to localhost.run — NO registration needed
        ssh_bin = None
        for candidate in ['ssh', 'ssh.exe']:
            import shutil as _sh
            if _sh.which(candidate):
                ssh_bin = candidate
                break

        if ssh_bin is None:
            print("  SSH 客户端不可用。")
            print("  请安装 OpenSSH 客户端，或使用: python server.py --tunnel")
            sys.exit(1)

        print("  正在通过 SSH 建立隧道 (无需注册)...")
        tunnel_proc = _sp.Popen(
            [ssh_bin, '-o', 'StrictHostKeyChecking=no',
             '-o', 'ServerAliveInterval=30',
             '-o', 'ConnectTimeout=15',
             '-R', f'80:localhost:{port}', 'nokey@localhost.run'],
            stdout=_sp.PIPE, stderr=_sp.STDOUT,
            stdin=_sp.DEVNULL, text=True
        )

        # Read output in background thread, look for URL
        captured_url = []

        def _read_ssh():
            for line in iter(tunnel_proc.stdout.readline, ''):
                m = re.search(r'https?://\S+\.(?:lhr\.life|localhost\.run)', line)
                if m:
                    url = m.group(0)
                    if 'admin.localhost.run' not in url:
                        captured_url.append(url)

        _th.Thread(target=_read_ssh, daemon=True).start()

        # Wait up to 15 seconds for tunnel to connect
        for _ in range(30):
            if captured_url:
                public_url = captured_url[0]
                break
            if tunnel_proc.poll() is not None:
                print("  SSH 隧道连接失败。")
                print("  请尝试: python server.py --tunnel")
                sys.exit(1)
            import time
            time.sleep(0.5)

        if not public_url:
            print("  SSH 隧道连接超时。")
            print("  请尝试: python server.py --tunnel")
            sys.exit(1)

    elif tunnel_provider == 'bore':
        import shutil as _sh
        if _sh.which('bore') is None:
            print("  bore 未安装。下载: https://github.com/ekzhang/bore")
            print("  或使用: python server.py --tunnel-ssh  (SSH隧道，无需注册)")
            print("  或使用: python server.py --tunnel      (ngrok)")
            sys.exit(1)
        print("  正在启动 bore 隧道...")
        _sp.Popen(['bore', 'local', str(port), '--to', 'bore.pub'],
                  stdout=_sp.DEVNULL, stderr=_sp.DEVNULL)

    elif tunnel_provider == 'ngrok':
        try:
            from pyngrok import ngrok, conf
        except ImportError:
            print("  正在安装 pyngrok...")
            _sp.check_call([sys.executable, '-m', 'pip', 'install', 'pyngrok', '-q'])
            from pyngrok import ngrok, conf

        token = os.environ.get('NGROK_AUTHTOKEN') or os.environ.get('NGROK_AUTH_TOKEN')
        if token:
            conf.get_default().auth_token = token

        try:
            t = ngrok.connect(port, 'http')
            public_url = t.public_url
            if public_url and public_url.startswith('http:'):
                public_url = public_url.replace('http:', 'https:', 1)
        except Exception as e:
            print(f"  ngrok 隧道启动失败: {e}")
            print("  请确认已注册 ngrok 并设置 NGROK_AUTHTOKEN")
            print("  或使用: python server.py --tunnel-ssh  (SSH隧道，无需注册)")
            sys.exit(1)

    # ── startup banner ─────────────────────────────────────────────

    print()
    print("=" * 56)
    print("  五子棋 Gomoku 服务器")
    print("=" * 56)
    print()
    print(f"  本地访问:     http://localhost:{port}")
    print(f"  局域网访问:   http://{lan_ip}:{port}")
    if public_url:
        print()
        print(f"  >>> 公网访问: {public_url} <<<")
        print()
        print("  把这个链接发给任何人，跨网络联机对战！")
    else:
        print()
        print("  同一 WiFi 下的设备可通过局域网地址访问。")
        print()
        print("  跨网络联机 (公网):")
        print("    python server.py --tunnel-ssh     SSH隧道，无需注册，推荐")
        print("    python server.py --tunnel         ngrok隧道，需免费注册")
    print()
    print("=" * 56)

    socketio.run(app, host="0.0.0.0", port=port, debug=False,
                 allow_unsafe_werkzeug=True)
