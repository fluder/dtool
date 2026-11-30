"""Run tasks in parallel and display their output in a switchable curses TUI."""
import curses
import re
import sys
import traceback
from typing import Callable
import threading
import time

_ANSI_RE = re.compile(r'\033\[([0-9;]*)m')

_ANSI_TO_CURSES_COLOR = {
    0: curses.COLOR_BLACK,
    1: curses.COLOR_RED,
    2: curses.COLOR_GREEN,
    3: curses.COLOR_YELLOW,
    4: curses.COLOR_BLUE,
    5: curses.COLOR_MAGENTA,
    6: curses.COLOR_CYAN,
    7: curses.COLOR_WHITE,
}

_pair_cache = {}
_next_pair = [1]


def _get_pair(fg, bg):
    key = (fg, bg)
    if key not in _pair_cache:
        curses.init_pair(_next_pair[0], fg, bg)
        _pair_cache[key] = _next_pair[0]
        _next_pair[0] += 1
    return _pair_cache[key]


def _parse_ansi(text):
    """Split text into [(str, curses_attr)] segments."""
    segments = []
    pos = 0
    attr = curses.A_NORMAL
    fg = -1
    bg = -1

    for m in _ANSI_RE.finditer(text):
        if m.start() > pos:
            segments.append((text[pos:m.start()], attr))
        codes = [int(c) for c in m.group(1).split(';') if c] if m.group(1) else [0]
        new_attr = 0
        new_fg = fg
        new_bg = bg
        for code in codes:
            if code == 0:
                new_attr = curses.A_NORMAL
                new_fg = -1
                new_bg = -1
            elif code == 1:
                new_attr |= curses.A_BOLD
            elif 30 <= code <= 37:
                new_fg = _ANSI_TO_CURSES_COLOR[code - 30]
            elif 40 <= code <= 47:
                new_bg = _ANSI_TO_CURSES_COLOR[code - 40]
        fg, bg = new_fg, new_bg
        attr = new_attr | curses.color_pair(_get_pair(fg, bg)) if (fg != -1 or bg != -1) else new_attr
        pos = m.end()

    if pos < len(text):
        segments.append((text[pos:], attr))

    return segments


def _addstr_ansi(win, y, x, text, max_width):
    """Write text with ANSI color to curses window, clipping at max_width."""
    col = x
    for segment, attr in _parse_ansi(text):
        if col >= max_width:
            break
        chunk = segment[:max_width - col]
        try:
            win.addstr(y, col, chunk, attr)
        except curses.error:
            pass
        col += len(chunk)


# --- stdout capture ---

_buffers = {}
_thread_map = {}
_map_lock = threading.Lock()
_orig_thread_init = threading.Thread.__init__


def _patched_thread_init(self, *args, target=None, **kwargs):
    parent_key = _thread_map.get(threading.current_thread().ident)
    if parent_key is not None and target is not None:
        key = parent_key
        orig = target
        def _wrapped(*a, **kw):
            with _map_lock:
                _thread_map[threading.current_thread().ident] = key
            try:
                orig(*a, **kw)
            finally:
                with _map_lock:
                    _thread_map.pop(threading.current_thread().ident, None)
        target = _wrapped
    _orig_thread_init(self, *args, target=target, **kwargs)


class _MultiplexWriter:
    def __init__(self, real):
        self._real = real

    def write(self, text):
        with _map_lock:
            key = _thread_map.get(threading.current_thread().ident)
        if key is not None:
            _buffers[key].append(text)
        else:
            self._real.write(text)

    def flush(self):
        self._real.flush()


# --- TUI ---

def run_parallel_tui(tasks: list[tuple[str, Callable[[], None]]]):
    """
    Run callables in parallel and show their stdout in a switchable TUI.

    Args:
        tasks: list of (name, callable) pairs — callable takes no arguments.

    Keys:
        Left/Right or 1-9: switch between tasks
        q: quit (only after all tasks finish)
    """
    names = [name for name, _ in tasks]
    for name in names:
        _buffers[name] = []
    done = {name: False for name in names}

    real_stdout = sys.stdout
    threading.Thread.__init__ = _patched_thread_init
    sys.stdout = _MultiplexWriter(real_stdout)

    threads = []
    for name, fn in tasks:
        def _run(name=name, fn=fn):
            with _map_lock:
                _thread_map[threading.current_thread().ident] = name
            try:
                fn()
            except Exception:
                _buffers[name].append(traceback.format_exc())
            finally:
                with _map_lock:
                    _thread_map.pop(threading.current_thread().ident, None)
                done[name] = True
        t = threading.Thread(target=_run)
        threads.append(t)

    for t in threads:
        t.start()

    def _tui(stdscr):
        curses.start_color()
        curses.use_default_colors()
        curses.curs_set(0)
        stdscr.nodelay(True)
        curses.mousemask(
            curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION
        )
        selected = 0
        # scroll_tops per tab: None = follow tail, int = absolute top line index
        scroll_tops: dict[str, int | None] = {name: None for name in names}

        while True:
            height, width = stdscr.getmaxyx()
            stdscr.erase()

            all_done = all(done.values())
            with _map_lock:
                snapshot = {n: ''.join(_buffers[n]) for n in names}

            # Tab bar
            x = 0
            for i, name in enumerate(names):
                label = " %s%s " % (name, " ✓" if done[name] else "")
                attr = curses.A_REVERSE if i == selected else curses.A_NORMAL
                if x + len(label) < width:
                    try:
                        stdscr.addstr(0, x, label, attr)
                    except curses.error:
                        pass
                x += len(label) + 1

            status = "DONE — press q to exit" if all_done else "RUNNING"
            try:
                stdscr.addstr(0, max(0, width - len(status) - 1), status)
            except curses.error:
                pass

            try:
                stdscr.addstr(1, 0, "─" * (width - 1))
            except curses.error:
                pass

            # Log area with ANSI color
            log_lines = snapshot[names[selected]].splitlines()
            log_height = height - 3
            total = len(log_lines)
            max_top = max(0, total - log_height)
            cur_name = names[selected]

            top = scroll_tops[cur_name]
            if top is None:
                start = max_top  # follow tail
            else:
                start = max(0, min(top, max_top))
                scroll_tops[cur_name] = start

            visible = log_lines[start:start + log_height]
            for i, line in enumerate(visible):
                _addstr_ansi(stdscr, i + 2, 0, line, width - 1)

            # Scroll indicator when not at tail
            if top is not None and max_top > 0:
                indicator = " [scroll: %d/%d] " % (start, max_top)
                try:
                    stdscr.addstr(height - 1, max(0, width - len(indicator) - 1), indicator)
                except curses.error:
                    pass

            stdscr.refresh()

            key = stdscr.getch()

            def _scroll(delta):
                cur = scroll_tops[cur_name]
                base = max_top if cur is None else cur
                new = max(0, min(max_top, base + delta))
                scroll_tops[cur_name] = None if new >= max_top else new

            if key == curses.KEY_LEFT:
                selected = max(0, selected - 1)
            elif key == curses.KEY_RIGHT:
                selected = min(len(names) - 1, selected + 1)
            elif ord('1') <= key <= ord('9'):
                idx = key - ord('1')
                if idx < len(names):
                    selected = idx
            elif key == curses.KEY_UP:
                _scroll(-1)
            elif key == curses.KEY_DOWN:
                _scroll(1)
            elif key == curses.KEY_PPAGE:
                _scroll(-log_height)
            elif key == curses.KEY_NPAGE:
                _scroll(log_height)
            elif key == curses.KEY_HOME:
                scroll_tops[cur_name] = 0
            elif key == curses.KEY_END:
                scroll_tops[cur_name] = None
            elif key == curses.KEY_MOUSE:
                try:
                    _, _, _, _, bstate = curses.getmouse()
                    scroll_step = 3
                    if bstate & curses.BUTTON4_PRESSED:  # scroll up
                        _scroll(-scroll_step)
                    elif bstate & getattr(curses, 'BUTTON5_PRESSED', 0x200000):  # scroll down
                        _scroll(scroll_step)
                except curses.error:
                    pass
            elif key == ord('q') and all_done:
                break

            time.sleep(0.05)

    try:
        curses.wrapper(_tui)
    finally:
        sys.stdout = real_stdout
        threading.Thread.__init__ = _orig_thread_init
        for t in threads:
            t.join()
        _buffers.clear()
        _thread_map.clear()
        _pair_cache.clear()
        _next_pair[0] = 1
