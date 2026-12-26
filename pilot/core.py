"""Synchronous player API, atomic single-request transport, and observed action receipts."""
from __future__ import annotations
import json
import math
import os
from pathlib import Path
import time
from uuid import uuid4


class Stop(RuntimeError):
    """The next step is unsafe, unavailable or not proven."""


def require(test, message):
    if not test:
        raise Stop(message)
    return test


def pack(value):
    """Tagged, length-prefixed values for Scripts/wire.lua."""
    if isinstance(value, bool):
        return b'T' if value else b'F'
    if isinstance(value, (str, int, float)):
        string = isinstance(value, str)
        if not string:
            require(math.isfinite(value), "Non-finite number")
        data = str(value).encode()
        return (b'S' if string else b'N') + str(len(data)).encode() + b':' + data
    if isinstance(value, (list, tuple)):
        return b'A%d:' % len(value) + b''.join(map(pack, value))
    if isinstance(value, dict):
        items = [(k, v) for k, v in value.items() if v is not None]
        return b'D%d:' % len(items) + b''.join(pack(k) + pack(v) for k, v in items)
    raise Stop(f"Invalid request value {value!r}")


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def retry_io(operation, *args, **kwargs):
    """Wait briefly for Windows file handles. Never retry a dispatch or a log append."""
    for attempt in range(11):
        try:
            return operation(*args, **kwargs)
        except PermissionError:
            if attempt == 10:
                raise
            time.sleep(.02)


def load(path, default=None):
    try:
        return json.loads(retry_io(path.read_bytes))
    except FileNotFoundError:
        return default


def save(path, obj):
    tmp = path.with_suffix('.tmp-' + uuid4().hex[:8])
    retry_io(tmp.write_text, dump(obj), encoding='utf8')
    retry_io(os.replace, tmp, path)


def append(path, obj):
    with retry_io(path.open, 'a', encoding='utf8') as f:
        f.write(dump(obj) + '\n')


def changes_newest_first(stream):
    """Read complete change records back from the end of a run's log."""
    pos = size = stream.seek(0, 2)
    fragment = b''
    while pos:
        start = max(0, pos - 65536)
        stream.seek(start)
        lines = (stream.read(pos - start) + fragment).split(b'\n')
        if pos == size:
            lines.pop()
        fragment = lines.pop(0) if start else b''
        for line in reversed(lines):
            yield json.loads(line)
        pos = start


def receipt_status(reply):
    if reply.get('ok'):
        return 'dispatched'
    if str(reply.get('error')).endswith('expired, request not dispatched'):
        return 'not-dispatched'
    return 'check'


def late_receipt(q, reply):
    row = dict(id=q['id'], name=q['name'], status=receipt_status(reply))
    if reply.get('error'):
        row['error'] = reply['error']
    if q['name'] in ('vmouse', 'shake') and reply.get('ok'):
        row['result'] = reply['result']
    return row


class Bridge:
    def __init__(self, home):
        self.home = home
        self.session = load(home / 'deployment.json')['session']
        self.inflight = home / 'inflight.json'
        self.on_late_read = None
        self.heartbeat = None
        self.connected = False
        self.last_late = None

    def recover(self, *, idle=False):
        """A late receipt can be inspected, never replayed."""
        q = load(self.inflight)
        if not q:
            return
        result = load(self.home / 'reply')
        if result and result.get('id') == q['id']:
            if not q['write'] and result.get('ok') and self.on_late_read:
                self.on_late_read(q['name'],result['result'],result.get('clock',{}))
            receipt = late_receipt(q, result)
            append(self.home / 'journal.jsonl', dict(event='late', ts=time.time(), request=q,
                                                      result=result if q['write'] else receipt))
            if job := q.get('job'):
                self.last_late = job, receipt
                path = self.home / (job + '.result.json')
                if record := load(path):
                    save(path, dict(record, lateReceipt=receipt))
                elif (path := self.home / f'interrupted-{job}.json').exists():
                    save(path, dict(load(path), lateReceipt=receipt))
            retry_io((self.home / 'reply').unlink)
            retry_io(self.inflight.unlink)
        elif idle:
            return
        elif time.time() > q['expiry'] + 2 and not (self.home / 'request').exists():
            raise Stop('No matching receipt. Inspect the bridge, clock and game before reconnecting.')
        else:
            raise Stop('Awaiting an outstanding receipt; never resend the action')

    def send(self, q):
        self.recover()
        path, reply = self.home / 'request', self.home / 'reply'
        require(not reply.exists() and not path.exists(), 'Unexpected pending bridge files')
        startup = not self.connected and q['mode'] == 'menu' and q['name'] == 'ui_observe'
        loading = q['mode'] == 'loading' and not q['write'] and q['name'] not in ('vmouse', 'shake')
        wait = 105 if startup or loading else 8
        q.update(id=uuid4().hex, session=self.session,
                 expiry=int(time.time()) + (3 if q['write'] else wait))
        data = pack(q)
        tmp = self.home / 'next.tmp'
        retry_io(tmp.write_bytes, data)
        save(self.inflight, q)
        try:
            retry_io(tmp.rename, path)
        except OSError:
            # The request was never published, so there can be no receipt to await.
            retry_io(self.inflight.unlink)
            raise
        deadline = time.monotonic() + wait
        while True:
            if self.heartbeat:
                self.heartbeat()
            if retry_io(reply.exists):
                break
            require(time.monotonic() < deadline, 'Bridge timeout; effect unknown, do not repeat')
            time.sleep(.004)
        result = load(reply)
        require(result and result.get('id') == q['id'], 'Mismatched bridge reply')
        self.connected = True
        retry_io(reply.unlink)
        retry_io(self.inflight.unlink)
        return result


class Pilot:
    def __init__(self, home: Path, bridge, mode='menu'):
        self.home, self.bridge, self.mode = home, bridge, mode
        self.job = self.op = self.until = self.monitor = None
        self.slow_on_alert = False
        self.interrupt = home / 'stop'
        self.seen_pause = []
        self.ui_clock = {}
        self.choice_panel = None
        self.choice_week = None
        self.read_clock = self.last_ui = None
        self.pausing = None
        self.batch_tick = None
        self.handoff_ticks = None
        self.handoff_reasons = set()
        self.slow = False
        self.last_action = None
        if isinstance(bridge,Bridge):
            bridge.on_late_read = self._observe

    def note(self, label, **details):
        line = dict(ts=time.time(), event=label, job=self.job, op=self.op)
        line.update(details)
        append(self.home / 'journal.jsonl', line)

    def loading(self):
        self.mode = 'loading'
        self.note('loading')

    def arrived(self):
        previous, self.mode = self.mode, 'city'
        try:
            clock = self.read('time')
            require(clock.get('gameplayBegan', True), 'Gameplay not ready')
        except Exception:
            self.mode = previous
            raise
        self.note('arrived', clock=clock)

    def check(self):
        if self.interrupt.exists() or (self.home / 'close').exists():
            raise Stop('Operator stop; inspect before resuming')

    def sleep(self, seconds):
        self.read_clock = self.last_ui = None
        end = time.monotonic() + seconds
        while True:
            self.check()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, .15))

    def wait(self, fn, timeout=2.0, interval=.08, label='condition'):
        end = time.monotonic() + timeout
        while True:
            self.check()
            value = fn()
            if value:
                return value
            require(time.monotonic() < end, f'No proof of {label} within {timeout:g}s')
            self.sleep(interval)

    def _call(self, name, args, write):
        # A plain vmouse read enables the pointer. Only the UI probe may wait
        # through startup. Never leave a delayed activation for a new operator.
        pointer = name == 'vmouse' and self.op == 'read'
        if pointer:
            self.last_action = dict(name=name, args=args, status='not-dispatched')
        if name == 'vmouse' and not args.get('off'):
            self.check()
            if not args and self.mode == 'menu' and not getattr(self.bridge, 'connected', True):
                started = time.monotonic()
                self.ui()
                self.check()
                require(time.monotonic() - started < 8,
                        'Startup probe finished. vmouse not dispatched. Check the screen and operator control.')
        release = name == 'player_key' and args.get('release') is True
        if write and not release:
            self.check()
            if self.mode != 'city':
                require(name == 'probe_press' and self.op in ('opening','opening_next','load_copy','start_city','continue_load','click','select','scroll'),
                        'Not attached to a city')
            if self.monitor:
                if self.mode == 'city' and self.op not in ('opening','start_city','resume','repair','owner_pause') and not args.get('continuation'):
                    self.monitor.before_input()
                    if self.batch_tick is not None or self.op in ('frost','paint','build_confirm','build_cancel','place_building',
                                   'grid_line','grid_confirm','grid_undo','grid_exit','mast_preview','mast_finish',
                                   'trail_preview','trail_confirm','trail_discard'):
                        # Every city read includes a clock. The game thread checks
                        # the pause set, tick and deadline again at dispatch.
                        t = self.read_clock
                        if not t or t.get('pauseReasons') != self.seen_pause:
                            t = self.read('time')
                        if t['paused'] and self.ui_clock.get('pauseReasons') != self.seen_pause:
                            self.ui()
                self.monitor.guard(self.op)
                # Refreshing the world or HUD above can take several seconds.
                self.check()
        q = dict(name=name, args=args, mode=self.mode, write=write, job=self.job,
                 allowed={k:True for k in self.seen_pause if k != 'UserPaused'},
                 untilTicks=self.until)
        discard = self.op in ('build_cancel','trail_discard','grid_undo','grid_exit') or (
            self.op=='mast_finish' and args.get('gridUndo'))
        if (self.op in ('choose','leave_panel') or discard) and self.handoff_ticks is not None and (
                set(self.seen_pause) == self.handoff_reasons):
            q['allowed']['UserPaused'] = True
            q['handoffTicks'] = self.handoff_ticks
            q['handoffCount'] = len(self.handoff_reasons)
        if self.pausing:
            if self.pausing == 'resume':
                q['allowed']['UserPaused'] = True
                q['requirePause'] = True
            else:
                q['requirePlay'] = True
        if write and not release and self.batch_tick is not None:
            # The game thread requires the exact observed set and the original paused tick.
            require('UserPaused' in self.seen_pause, 'Manual pause ended during orders')
            if self.pausing == 'resume':
                require(self.seen_pause == ['UserPaused'], 'Exit the active panel before playing')
            q['allowed']['UserPaused'] = True
            q.update(handoffTicks=self.batch_tick, handoffCount=len(q['allowed']))
        if write:
            target = args.get('path', '')
            if any(tag in target for tag in ('.PauseButton', '.Speed1Button', '.Speed2Button', '.Speed3Button')):
                require(self.pausing or self.op == 'speed' or self.slow, 'Use the speed or pause commands')
            self.note('action', name=name, args=args)
        track = (write and not release) or pointer
        if track:
            self.last_action = dict(name=name, args=args, status='unknown')
        self.read_clock = self.last_ui = None
        try:
            r = self.bridge.send(q)
        finally:
            if track and 'id' in q:
                self.last_action['id'] = q['id']
        if write:
            self.note('receipt', name=name, reply=r)
        if track:
            self.last_action.update(status=receipt_status(r), detail=r.get('error'))
        if r.get('detached'):
            self.mode = 'menu'
            self.note('city-detached', reason=r['error'])
            if self.monitor:
                self.monitor.initial = True
                self.monitor.errors['world'] = r['error']
                self.monitor.persist()
        require(r.get('ok'), f"{name}: {r.get('error', 'no receipt')}")
        has_ui = not write and name=='sample' and 'ui_observe' in r['result']['values']
        if not write and (name in ('ui_observe', 'time') or has_ui) and self.mode == 'city':
            clock = r.get('clock') or (r['result'] if name=='time' else {})
            self.seen_pause = clock.get('pauseReasons', [])
            if self.handoff_ticks is not None and (
                    clock.get('gameTimeTicks') != self.handoff_ticks or set(self.seen_pause) != self.handoff_reasons):
                self.handoff_ticks = None
            if name=='ui_observe' or has_ui:
                self.ui_clock = clock
                # A choice's transition read includes the clock controls.
                # A newer monitor observation replaces it before a timed pause.
                if self.op == 'choose' or (self.op == 'pause' and self.choice_panel is not None):
                    self.choice_panel = r['result']['values']['ui_observe'] if has_ui else r['result']
        if not write:
            self.read_clock = r.get('clock')
            self._observe(name,r['result'],r.get('clock',{}))
        elif self.batch_tick is not None and name == 'paint_cell' and 'point' in r['result']:
            # Aim only. The following press rechecks hover and the exact pause.
            self.read_clock = r.get('clock')
        return r['result']

    def _observe(self,name,out,clock):
        if self.monitor:
            self.monitor.on_read(name,out,clock)

    def read(self, name, **args):
        return self._call(name, args, False)

    def ui(self, *, reuse=False):
        # Only the immediately preceding observation in this paused plan.
        if reuse and self.last_ui and self.batch_tick is not None:
            stamp, ui = self.last_ui
            self.last_ui = None
            if (time.monotonic() - stamp < .1 and 'UserPaused' in self.seen_pause
                    and self.ui_clock.get('gameTimeTicks') == self.batch_tick):
                return ui
        ui = self.read('ui_observe')
        if self.batch_tick is not None:
            self.last_ui = time.monotonic(), ui
        return ui

    def write(self, name, **args):
        return self._call(name, args, True)
