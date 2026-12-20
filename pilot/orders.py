"""Plans are JSON steps. Stop at the first changed precondition or unproven effect."""
import importlib
import inspect
import math
import operator
import time
from pathlib import Path
from core import Stop, load, require, save

MODULES = ('opening', 'surface', 'world', 'controls', 'districts', 'energy', 'politics', 'wilds', 'decisions', 'views')
COMPARE = {'==':operator.eq, '!=':operator.ne, '<':operator.lt, '>':operator.gt,
           '<=':operator.le, '>=':operator.ge, 'contains':operator.contains}


def at(obj, path):
    """Dot-separated fields, zero-based indices and field=value unique list filters."""
    for part in path.split('.') if path else []:
        if isinstance(obj, list):
            if '=' in part:
                field, value = part.split('=', 1)
                rows = [v for v in obj if isinstance(v, dict) and field in v and str(v[field])==value]
                require(len(rows)==1, f'{part}: expected one row, got {len(rows)}')
                obj = rows[0]
            else:
                obj = obj[int(part)]
        else:
            require(isinstance(obj, dict) and part in obj, f'Missing field {path}')
            obj = obj[part]
    return obj


def read(p, name, path='', **args):
    return at(p.read(name, **args), path)


def status(p):
    p.monitor.sample(full=True)
    return p.monitor.summary()


def attach(p):
    """Explicitly take over monitoring after a manual load or interrupted startup."""
    from surface import find
    ui = p.ui()
    require(find(ui,name="WeekNumberText") and not find(ui,name="ChoristerMessageContentText")
            and not any(find(ui, **{'class':name}) for name in (
                'WBP_GameplayLoadingScreen_C','WBP_InitializationLoadingScreen_C','WBP_FadeWidget_C')),
            'Wait for the visible city HUD after loading and the introduction')
    p.arrived()
    return status(p)


def until(p, **args):
    return p.monitor.until(**args)


def supply(p, resource, city=None, job=None, arrive=None, margin=0, clear=False):
    """Link a planned supply change to an existing construction ref or estimated arrival tick."""
    m = p.monitor
    current = p.read('world')
    ref = city or current['cities'].get('selected')
    require(ref, 'No selected city')
    links = [e for e in m.supply if (e['city'], e['resource']) != (ref,resource)]
    if not clear:
        require(bool(job) != (arrive is not None) and margin>=0, 'Specify one arrival estimate and nonnegative margin')
        require(any(r.get('ref')==ref and resource in r.get('stock',{}) for r in current['resources']),
                'Expected a city ref and a stock resource ID')
        if job:
            require(any(r.get('city')==ref and r.get('ref')==job for r in current.get('construction',[])),
                    'Expected an active job in this city')
        links.append(dict(city=ref,resource=resource,job=job,arrive=arrive,margin=margin))
    m.supply = links
    m.update({},{})
    return m.lead_times(current)


def check(p, conditions, result=None, *, waiting=False, sampled=None):
    if not conditions:
        return True
    sampled = {} if sampled is None else sampled
    for cond in conditions:
        name = cond.get('read', 'world')
        if name == '$result':
            obj = result
        elif name == '$brief':
            from state import brief
            if not waiting and ('world','{}') not in sampled:
                sampled['world','{}'] = p.read('world')
            obj = brief(p.monitor.data if waiting else {'world':sampled['world','{}']})
        else:
            args = cond.get('args', {})
            key = (name, repr(args))
            if key not in sampled:
                sampled[key] = p.read(name, **args)
            obj = sampled[key]
        actual = at(obj, cond['path'])
        op, expected = cond.get('is', '=='), cond['value']
        if not COMPARE[op](actual, expected):
            if waiting:
                return False
            raise Stop(f"{name}.{cond['path']} was {actual!r}, expected {op} {expected!r}")
    return True


def watch(p, when, seconds, severity='urgent', city=None):
    """One bounded wait. Return only when conditions and the world still agree."""
    from monitor import LEVEL
    require(when and seconds > 0 and severity in LEVEL, 'Supply conditions and a positive time limit')
    require(p.mode=='city', 'A live city is required')
    m = p.monitor
    start, cutoff = time.monotonic(), m.cut
    end = start + seconds
    while True:
        p.check()
        m.idle()
        require(not m.last_failure, m.last_failure)
        require(not m.errors.get('world') and not m.errors.get('alerts'), 'Cannot verify the city or alerts')
        world = m.data['world']
        clock = world['time']
        require(not clock['paused'], 'Game paused during wait')
        if city is not None:
            require(world['cities'].get('selected') == city, 'Selected city changed')
        require(m.n==cutoff or (m.changes and m.changes[0]['seq']<=cutoff+1), 'Read earlier changes on disk')
        recent = [e for e in m.changes if e['seq']>cutoff and LEVEL[e['severity']]>=LEVEL[severity]]
        require(not recent, 'New signal during wait; review changes before acting')
        require(time.monotonic() < end, 'Watch window expired')
        cache = {(k,'{}'):v for k,v in m.data.items() if k!='alerts'}
        if check(p, when, waiting=True, sampled=cache):
            m.prompts()
            m.guard('watch')
            require(not p.read('time')['paused'], 'Game paused before dispatch')
            check(p, when)
            require(time.monotonic() <= end, 'Watch window expired during final check')
            if city is not None:
                require(p.read('cities').get('selected') == city, 'Selected city changed before dispatch')
            return dict(seconds=round(time.monotonic()-start,3), seq=m.n, clock=clock)
        p.sleep(.2)


def clock_state(clock):
    reasons = clock.get('pauseReasons', [])
    now = f"tick {clock['gameTimeTicks']}, speed {clock['speedIndex'] + 1}"
    if not clock['paused']:
        return f'{now}, running'
    if reasons == ['UserPaused']:
        return f'{now}, manual pause. Use play only when ready'
    next_step = ('inspect player_build_state before finishing or discarding the preview'
                 if reasons == ['DistrictPainting'] else 'inspect alerts and ui for the active panel')
    return f'{now}, paused by {reasons}. Read without pause, {next_step}, then recheck time'


def clock_button(p, action, level=None, panel=None):
    """Wait only for the HUD. Never retry an input or cross an observed pause."""
    from surface import enabled, find
    deadline = time.monotonic() + 1.25
    while True:
        ui = panel if panel is not None else p.ui()
        clock = p.ui_clock or p.read('time')
        if action == 'pause' and clock['paused']:
            return clock, None
        resume = action == 'play'
        if resume:
            require(clock['paused'] and clock['pauseReasons'] == ['UserPaused'], clock_state(clock))
            level = clock['speedIndex'] + 1
        else:
            require(not clock['paused'], clock_state(clock))
        name = f'Speed{level}Button' if level else 'PauseButton'
        buttons = find(ui, name=name, px=True)
        if len(find(ui, name='PauseButton', checkedPX=resume)) == 1 and len(buttons) == 1:
            b = buttons[0]
            selected = action == 'speed' and level == clock['speedIndex'] + 1
            if b.get('checkedPX') is selected and enabled(ui, b) and not b.get('requiresHold'):
                return clock, b
        blockers = [r['class'] for r in ui['nodes'] if r['id'] in ui.get('blockers', [])]
        require(not blockers and time.monotonic() < deadline and not p.interrupt.exists(),
                f'Clock controls missing, covered or changing ({name}, panels {blockers}). '
                f'{clock_state(clock)}. Inspect ui before proceeding')
        p.sleep(.08)
        panel = None


def pause(p, kind, reason, impact):
    from surface import press
    require(reason and impact, 'Supply reason and impact for the pause record')
    require(p.mode=='city', 'No observed city')
    clock = p.read('time')
    if not clock['paused']:
        clock, b = clock_button(p, 'pause')
        if b:
            p.pausing = 'pause'
            try:
                press(p, b)
            finally:
                p.pausing = None
            clock = p.wait(lambda: (t if (t := p.read('time'))['paused'] else None), label='paused clock')
    require('UserPaused' in clock['pauseReasons'], clock_state(clock))
    data = dict(kind=kind, reason=reason, impact=impact, clock=clock)
    if kind == 'manual':
        require(p.batch_tick in (None, clock['gameTimeTicks']), 'Paused tick changed during orders')
        p.batch_tick = clock['gameTimeTicks']
        # Keep the original handoff kind. Only the notification, not permission
        # to dispatch orders, survives across plans at the same tick.
        if (p.monitor.manual or {}).get('plannedTick') == p.batch_tick:
            return clock
        data = dict(p.monitor.manual or data, plannedTick=p.batch_tick)
    else:
        p.batch_tick = None
    p.monitor.manual = data
    save(p.home / 'break.json', data)
    p.note('pause', **data)
    if kind=='owner':
        p.interrupt.touch()
    return clock if kind == 'manual' else data


def pause_orders(p, targetTicks=None, seconds=60, severity='urgent', play=False):
    """Pause for orders, or end the plan with a bounded pause at targetTicks."""
    require((p.monitor.manual or {}).get('kind') not in ('owner', 'repair'), 'Use the matching handoff')
    if targetTicks is not None:
        return hold_week(p, targetTicks, seconds, severity, play)
    return pause(p, 'manual', 'Planned orders', 'Game clock stopped')


def _validate_week(p, targetTicks, seconds=60, severity='urgent', play=False):
    from monitor import LEVEL
    require(p.mode == 'city' and type(targetTicks) is int and targetTicks >= 0 and type(play) is bool
            and math.isfinite(seconds) and seconds > 0 and severity in LEVEL, 'Invalid week order')


def _week_buttons(p, target, play):
    from surface import enabled, find, one
    # Reuse only the immediately preceding, unobstructed running HUD.
    # The game rechecks the clock and button before the actual click.
    panel, p.choice_panel = p.choice_panel, None
    if (panel and not play and p.batch_tick is None and p.read_clock is p.ui_clock
            and p.ui_clock and not p.ui_clock['paused'] and not panel.get('partialTree')
            and not panel.get('failures') and not panel.get('blockers')):
        buttons = find(panel, name='PauseButton', px=True)
        if not (len(buttons) == 1 and buttons[0].get('checkedPX') is False
                and buttons[0].get('path') and not buttons[0].get('coveredPage')
                and enabled(panel, buttons[0])):
            panel = None
    else:
        panel = None
    panel = panel or p.ui()
    t = p.ui_clock or p.read('time')
    if t['paused'] and not play:
        return t, None
    if play:
        require(target > t['gameTimeTicks'], 'Target already reached. Clock left paused.')
        t, button = clock_button(p, 'play', panel=panel)
        require(p.batch_tick in (None, t['gameTimeTicks']), 'Manual pause changed')
        p.batch_tick = t['gameTimeTicks']
    else:
        require(not t['paused'] and p.batch_tick is None, clock_state(t))
    pause_path = one(panel, name='PauseButton', px=True, checkedPX=play)['path']
    return t, dict(pausePath=pause_path, playPath=button['path'] if play else None,
                   playGuard=button['guard'] if play else None)


def hold_week(p, target, seconds, severity, play):
    """Arm one HUD pause, or collect the one already armed by a modal choice."""
    from monitor import LEVEL
    _validate_week(p, target, seconds, severity, play)
    m = p.monitor
    marker = p.home / 'current.json'
    token = marker.read_text(encoding='utf8')
    try:
        receipt = p.choice_week
        if receipt is None:
            clock, buttons = _week_buttons(p, target, play)
            if buttons is None:
                return dict(reason='paused', clock=clock)
            p.pausing = 'resume' if play else 'pause'
            receipt = p.write('week_start', marker=token, targetTicks=target, seconds=seconds, **buttons)
            p.pausing = p.batch_tick = None
        start = time.monotonic()
        while True:
            p.check()
            result = p.read('week_status', marker=token)
            if result['reason'] != 'waiting':
                break
            require(time.monotonic() - start < seconds + 3, 'No timed pause receipt')
            m.sample()
            require(not m.errors.get('world') and not m.errors.get('alerts'), 'Cannot verify city or alerts')
            if any(e['seq'] > m.cut and e['id'] != 'manual' and LEVEL[e['severity']] >= LEVEL[severity]
                   for e in m.changes):
                # An event sample can finish after the game already stopped.
                result = p.read('week_status', marker=token)
                if result['reason'] == 'waiting':
                    p.pausing = 'pause'
                    result = p.write('week_end', marker=token)
                break
            p.sleep(.15)
    finally:
        p.pausing = None
        # Revoke the in-game order even on a lost receipt or service exception.
        save(marker, dict(load(marker), ended=True))
        p.choice_week = None
    p.note('week-hold', targetTicks=target, result=result)
    if result['reason'] == 'heartbeat':
        # Lua lost the heartbeat before dispatch and revoked its order. Only
        # the live service can request a fresh, ordinary HUD pause now.
        p.check()
        p.last_action = None
        try:
            clock = p.read('time')
            if not clock['paused']:
                clock = pause(p, 'manual', 'Timed pause interrupted', 'Game clock stopped')
        except Stop as exc:
            raise Stop(f"{result['error']}. Ordinary pause unconfirmed: {exc}") from exc
        return dict(reason='heartbeat', start=receipt, clock=clock, press=p.last_action,
                    interruption=result['error'])
    require(not result.get('error'), result.get('error'))
    clock = p.read('time')
    if result.get('press') and not clock['paused']:
        clock = p.wait(lambda: (t if (t := p.read('time'))['paused'] else None), label='paused clock')
    if result.get('press'):
        require('UserPaused' in clock['pauseReasons'], clock_state(clock))
        m.manual = dict(kind='manual', reason='Week order', impact='Game clock stopped',
                        clock=clock, plannedTick=clock['gameTimeTicks'])
        save(p.home / 'break.json', m.manual)
        p.note('pause', **m.manual)
    return dict(result, start=receipt, triggerClock=result.get('clock'), clock=clock)


def play(p):
    """Resume ordinary play without clearing a stop, conversation or repair."""
    require(p.mode == 'city', 'No observed city')
    kind = (p.monitor.manual or {}).get('kind', 'manual')
    require(kind in ('manual', 'initial'), 'Use the matching handoff')
    panel = p.ui()
    clock = p.ui_clock or p.read('time')
    require(clock['paused'] and clock['pauseReasons'] == ['UserPaused'], clock_state(clock))
    return _resume_clock(p, clock, panel, kind, 'Explicit play')


def owner_pause(p, reason='Owner conversation', impact='Stop all orders'):
    # Only this explicit owner request may ask the game to pause after an AI-only stop.
    p.interrupt.unlink(missing_ok=True)
    try:
        return pause(p, 'owner', reason, impact)
    finally:
        p.interrupt.touch()


def repair(p, reason, impact):
    return pause(p, 'repair', reason, impact)


def leave_panel(p, path):
    """Exit one inspected panel by its exact live close icon. Never accept or advance a choice."""
    from surface import find, one, press
    ui = p.ui()
    row = one(ui, name='CloseButton', path=path, px=True, **{'class':'WBP_SmallIconButton_C'})
    press(p, row, full=True)
    p.wait(lambda: not find(p.ui(), path=path), label='panel close icon disappeared')
    return dict(closed=path, clock=p.read('time'))


def resume(p, resolution, kind='owner', play=True):
    """Return control. Use play=False to clear a stop without sending input or advancing a paused clock."""
    require(resolution and kind in ('owner', 'repair', 'initial'), 'Supply kind and resolution')
    require(type(play) is bool, 'play must be a boolean')
    # Consume only the stop present on entry. A stop during the UI read
    # belongs to the next handoff, even when the player asked to stay paused.
    try:
        p.interrupt.unlink()
        stopped = True
    except FileNotFoundError:
        stopped = False
    try:
        p.check()
        result = _handoff(p, resolution, kind, play, stopped)
        p.check()
        return result
    except Exception:
        if stopped and not p.interrupt.exists():
            p.interrupt.touch()
        raise


def _handoff(p, resolution, kind, play, stopped):
    from surface import find
    pause_file = p.home / 'break.json'
    previous = load(pause_file, {})
    require(not previous or previous['kind']==kind or (previous['kind']=='manual' and kind=='owner'),
            'Resume kind differs from recorded pause')
    if not play:
        require(stopped or previous, 'No stop or handoff to clear')
        panel = p.ui()
        clock = (p.ui_clock or p.read('time')) if p.mode == 'city' else None
        p.check()
        require(panel.get('roots'), 'Wait for a visible screen')
        if clock and 'UserPaused' in clock.get('pauseReasons', []):
            p.monitor.manual = dict(kind='manual', clock=clock, reason=resolution, impact='Clock left paused')
            save(pause_file, p.monitor.manual)
        else:
            p.monitor.manual = None
            pause_file.unlink(missing_ok=True)
        p.handoff_ticks = None
        p.note('handoff', kind=kind, resolution=resolution, mode=p.mode, clock=clock, play=False)
        return dict(mode=p.mode, clock=clock, replayed=False, inputSent=False, blockers=panel.get('blockers'))
    if p.mode in ('menu','loading'):
        require(kind=='owner' and not previous and (stopped or p.mode=='menu'),
                'Expected owner handoff in a menu or loading screen')
        ui = p.ui()
        p.check()
        loading = any(find(ui, **{'class':cls}) for cls in (
            'WBP_GameplayLoadingScreen_C','WBP_InitializationLoadingScreen_C'))
        intro = bool(find(ui,name='ChoristerMessageContentText'))
        if loading or intro or find(ui,name='WeekNumberText'):
            p.mode = 'loading'
            next_step = 'continue_load' if loading else 'inspect introduction' if intro else 'attach'
            p.note('handoff', kind=kind, resolution=resolution, mode=p.mode, next=next_step)
            return dict(mode=p.mode, resumed=False, replayed=False, next=next_step)
        require(stopped, 'No stopped menu to resume')
        require(find(ui, **{'class':'WBP_KBM_MainMenuScreen_C'}) and not find(ui,name='WeekNumberText'),
                'Main menu not observed. Reconnect at the current scene.')
        p.mode = 'menu'
        p.note('resume', kind=kind, resolution=resolution, mode='menu')
        return dict(mode='menu', resumed=True, replayed=False,
                    canStart=bool(find(ui, name='UtopiaBuilderButton')))
    panel = p.ui()
    clock = p.ui_clock or p.read('time')
    p.check()
    others = set(clock['pauseReasons']) - {'UserPaused'}
    if others or (panel and 'UserPaused' in clock['pauseReasons'] and not find(panel, name='PauseButton')):
        # The game owns the modal pause. The explicit handoff permits its choices only.
        require(stopped or previous or 'UserPaused' in clock['pauseReasons'],
                'Automatic pause; answer the current prompt')
        if 'UserPaused' in clock['pauseReasons']:
            p.handoff_ticks = clock['gameTimeTicks']
            p.handoff_reasons = set(clock['pauseReasons'])
        p.note('handoff', kind=kind, resolution=resolution, clock=clock)
        return dict(clock=clock, resumed=False, panelPending=True, manualResumeNeeded='UserPaused' in clock['pauseReasons'],
                    next='Inspect the prompt, exit the panel or discard its preview. Then recheck time.',
                    closePaths=[r['path'] for r in find(panel,name='CloseButton',px=True,
                                **{'class':'WBP_SmallIconButton_C'})])
    return _resume_clock(p, clock, panel, kind, resolution)


def _resume_clock(p, clock, panel, kind, resolution):
    from surface import press
    if clock['paused']:
        clock, b = clock_button(p, 'play', panel=panel)
        if p.batch_tick is None:
            p.batch_tick = clock['gameTimeTicks']
        p.pausing = 'resume'
        try:
            press(p, b)
        finally:
            p.pausing = None
        base = clock['gameTimeTicks']
        def resumed():
            t = p.read('time')
            require(not t['paused'] or t['pauseReasons'] == ['UserPaused'], clock_state(t))
            if not t['paused'] and t['gameTimeTicks']>base:
                require(t['speedIndex'] == clock['speedIndex'], 'Clock resumed at a different speed')
                return t
        clock = p.wait(resumed, timeout=4, label='resumed game time')
    p.batch_tick = None
    p.note('resume', kind=kind, resolution=resolution, clock=clock)
    p.handoff_ticks = None
    (p.home / 'break.json').unlink(missing_ok=True)
    p.monitor.manual = None
    if p.op == 'play':
        p.monitor.observe(['world'])
    else:
        p.monitor.sample(full=True)
    return clock


def operations():
    result = dict(read=read, status=status, attach=attach, until=until, watch=watch, supply=supply,
                  pause=pause_orders, play=play, owner_pause=owner_pause, repair=repair,
                  resume=resume, leave_panel=leave_panel)
    for module in MODULES:
        ops = importlib.import_module(module).OPS
        require(result.keys().isdisjoint(ops), f'Duplicate operation in {module}')
        result.update(ops)
    return result


def run(p, job, plan, ops):
    mon = p.monitor
    p.job = job
    index = 0
    done = []
    start = time.monotonic()
    p.last_action = None
    p.note('begin', plan=plan)
    marker = p.home / 'current.json'
    seq = mon.n
    try:
        require(isinstance(plan,list) and plan, 'Expected nonempty array of operations')
        steps = []
        for index, row in enumerate(plan):
            kw = dict(row)
            verb = kw.pop('op')
            fn = ops[verb]
            predicates = [kw.pop(k, None) for k in ('_if','_expect','_byTicks')]
            if verb == 'pause' and 'targetTicks' in kw:
                require(index == len(plan)-1, 'A timed pause must end the plan')
            inspect.signature(fn).bind(p, **kw)
            steps.append((verb, fn, kw, *predicates))
        mon.cut = mon.n
        for index, (p.op, fn, kwargs, before, after, p.until) in enumerate(steps):
            p.last_action = None
            if not (p.op == 'pause' and 'targetTicks' in kwargs and not before and done
                    and done[-1]['op'] == 'choose'
                    and done[-1]['result'].get('transition') == 'prompt no longer visible'):
                p.choice_panel = None
            if p.op not in ('read','status','resume','owner_pause','alerts','ui','options') or (
                    index and p.op == 'resume'):
                p.check()
            # A one-click modal can restart the clock immediately. Keep the same
            # step marker live through confirmation and collection of its pause.
            joined = p.op == 'pause' and p.choice_week is not None
            if not joined:
                save(marker, dict(job=job, step=index, op=p.op, ts=time.time()))
            if not joined and p.mode=='city' and p.op not in ('read','status','resume','owner_pause','repair','watch'):
                # Both operations immediately read the current UI themselves.
                mon.sample(ui_next=not before and p.op in ('ui','alerts'))
            check(p,before)
            p.note('step', index=index)
            if (p.op == 'choose' and index == len(steps)-2 and not after
                    and not kwargs.get('hint') and not kwargs.get('expect') and p.batch_tick is None
                    and (mon.manual or {}).get('kind') not in ('owner', 'repair')):
                op, _, pause_args, condition, _, expiry = steps[-1]
                if (op == 'pause' and pause_args.get('targetTicks') is not None and not pause_args.get('play')
                        and not condition and expiry is None):
                    _validate_week(p, **pause_args)
                    p.choice_week = dict(marker=marker.read_text(encoding='utf8'),
                                         targetTicks=pause_args['targetTicks'], seconds=pause_args.get('seconds',60))
            value = fn(p, **kwargs)
            if p.op == 'choose':
                p.choice_week = value.get('receipt', {}).get('weekStart')
            check(p, after, value)
            if p.op in ('play', 'speed'):
                # The operator has reviewed the old prompt and set the clock.
                # Keep any new alert raised during this plan eligible to slow it.
                mon.slow_checked = max(mon.slow_checked, min(mon.cut, mon.last_urgent))
            item = dict(op=p.op, result=value, elapsed=round(time.monotonic()-start,3))
            done.append(item)
            p.note('observed', index=index, elapsed=item['elapsed'])
            if p.op=='until':
                require(index == len(steps)-1 or not (value.get('events') or value.get('error')
                        or value['clock'].get('paused')), 'Decision point reached')
        result = dict(ok=True)
    except Exception as exc:
        result = dict(ok=False, step=index, error=f'{type(exc).__name__}: {exc}',
                      unresolved=p.last_action, pending=plan[len(done):] if isinstance(plan,list) else [])
        if (p.op == 'choose' and (p.last_action or {}).get('args', {}).get('choiceWeek')
                and p.last_action.get('status') != 'not-dispatched'):
            result['checkTimedPause'] = True
        if p.op is None:
            result['preflight'] = True
        if p.op in ('pause', 'speed', 'play', 'resume') and p.mode == 'city' and p.last_action:
            try:
                result['clock'] = p.read('time')
                state = clock_state(result['clock'])
                if state not in result['error']:
                    result['error'] += '. Readback: ' + state
                result['error'] += '. Check the effect before new input'
            except Exception:
                result['error'] += '. Clock unknown. Check status before new input'
        p.note('stopped', **result)
    finally:
        if p.choice_week:
            save(marker, dict(load(marker), ended=True))
        p.choice_week = None
        p.job = p.op = p.until = p.batch_tick = None
        p.read_clock = p.last_ui = p.choice_panel = None
    result.update(job=job, done=done, mode=p.mode, seq=mon.n, changes=[e for e in mon.changes if e['seq']>seq])
    return result

