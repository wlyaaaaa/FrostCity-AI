"""Send explicit city orders, then return the clock, prompts and selected evidence."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

from cli import submit
from core import dump, load, require
from decisions import alerts
from orders import at
from politics import add_vote
from surface import economic_entries, enabled


def opening(home, confirmed=False):
    """Use the opening plan, or the Start press followed by loading for a timed run."""
    path, press = home / 'journal.jsonl', None
    if path.exists():
        with path.open('rb') as stream:
            for line in stream:
                if not line.endswith(b'\n'):
                    break
                row = json.loads(line)
                if row['event'] in ('arrived', 'clock'):
                    break
                if not confirmed and row['event'] == 'begin' and any(s.get('op') == 'opening' for s in row['plan']):
                    return row['ts']
                if row.get('op') in ('opening', 'start_city') and confirmed:
                    if row['event'] == 'action' and row['args'].get('path', '').endswith('.StartButton'):
                        press = row
                    if row['event'] == 'loading' and press and press['job'] == row['job']:
                        return press['ts']


def budget(clock, start, excluded=0, goal=500, hours=5, now=None, limitHours=None):
    if start is None:
        return {}
    elapsed = (time.time() if now is None else now) - start - excluded
    remaining = hours * 3600 - elapsed
    weeks = goal - clock['gameTimeTicks'] / 1680
    result = dict(start=start, goal=goal, elapsedSec=round(elapsed), leftSec=round(remaining),
                  secPerWeek=round(remaining / weeks, 2) if weeks > 0 else None)
    if limitHours is not None:
        left = limitHours * 3600 - elapsed
        result.update(limitHours=limitHours, limitLeftSec=round(left),
                      limitSecPerWeek=round(left / weeks, 2) if weeks > 0 else None)
    return result


def crossing(previous, start, goal, excluded, ticks, before, after):
    """Bound the crossing by the last pre-goal read start and the first post-goal read end."""
    record = dict(previous or {})
    if (record.get('start'), record.get('goal')) != (start, goal):
        record = dict(start=start, goal=goal)
    if 'firstReached' not in record:
        reached = ticks >= goal * 1680
        stamp = after if reached else before
        record['firstReached' if reached else 'lastBefore'] = dict(
            ts=stamp, ticks=ticks, excluded=excluded, elapsedSec=stamp - start - excluded)
    return record


def recent(home, since, end):
    """Read back to the caller's cursor, ignoring subsequent or unfinished records."""
    rows = []
    if end > since:
        with (home / 'changes.jsonl').open('rb') as stream:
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
                    event = json.loads(line)
                    if event['seq'] <= since:
                        return rows[::-1]
                    if event['seq'] <= end:
                        rows.append(event)
                pos = start
    return rows[::-1]


def resolve(step, prompts):
    spec = step.copy()
    label, title = spec.pop('label'), spec.pop('summary', None)
    require((spec.get('id') or title) and label and 'choice' not in spec,
            'Use prompt id or summary and exact label, or native id and choice')
    pairs = [(a, c) for a in prompts if a['id'] == spec.get('id', a['id'])
             and (title is None or a['summary'] == title)
             for c in a['choices'] if c['label'] == label]
    require(len(pairs) == 1, f'Expected one choice for {label!r}')
    a, c = pairs[0]
    if c.get('obscured'):
        front = next((p['summary'] for p in prompts if p.get('front')), c.get('coveredBy', 'a panel'))
        require(False, f'Choice {label!r} covered by {front}. Inspect alerts and read fresh choices after handling it.')
    require(c.get('enabled') or spec.get('hint') is True,
            f'Choice unavailable: {label!r}. Read alerts again or inspect this choice with hint:true.')
    return dict(spec, id=a['id'], choice=c['id'])


def panel(ui, names, fields):
    rows = []
    for row in ui['nodes']:
        if row.get('shown') and row['name'] in names:
            item = {k: row[k] for k in fields if k in row}
            if 'candidate' in fields:
                item['candidate'] = enabled(ui, row)
            rows.append(item)
    return dict(failures=ui.get('failures'), rows=rows)


_MENUS = {
    'WBP_IdeaTreeHub_C': 'research',
    'WBP_ResearchNode_C': 'research',
    'WBP_ResearchTopicSelectionPanelForTracker_C': 'research',
    'WBP_ParliamentHub_C': 'council',
    'WBP_CharterLawSelectionModal_C': 'council',
    'WBP_CommunityPanelNew_C': 'community',
    'WBP_BuildingConstructionPanel_C': 'build',
    'WBP_DistrictConstructionPanel_C': 'build',
    'WBP_AreaExpanderConstructionPanel_C': 'build',
    'WBP_WorkforceAllocationProgressbar_C': 'economy',
    'WBP_HeatAllocationProgressbar_C': 'economy',
}
_CONTROL = ('name', 'class', 'researchTopic', 'law', 'policy', 'community', 'communityAction',
            'item', 'offer', 'checkable', 'checkedPX', 'selectedPX', 'activePX', 'requiresHold',
            'duration', 'value', 'min', 'max', 'step', 'locked')
_CARDS = ('WBP_ResearchNode_C', 'WBP_ResearchTopicSelectionPanelForTracker_C',
          'WBP_CommunityActionButton_C', 'WBP_ConstructionElement_C', 'WBP_ParliamentAdditionalPolicy_C')


def menu(ui):
    """Shown menu branches only. A candidate still needs a fresh check when acting."""
    nodes = {r['id']: r for r in ui['nodes'] if r.get('shown') and not r.get('coveredPage')}
    blockers = {nodes[i]['class'] for i in ui.get('blockers', []) if i in nodes}
    result, scope, cards, controls, captions = {}, {}, {}, {}, {}
    for i, r in nodes.items():
        parent, cls = r.get('parent'), r['class']
        section = _MENUS.get(cls, scope.get(parent))
        if not section or (blockers and cls not in blockers and parent not in scope
                           and not (section == 'research' and blockers == {'WBP_IdeaTreeHub_C'})):
            continue
        scope[i] = section
        page = result.setdefault(section, dict(panels=[], text=[], rows=[]))
        if (cls in _MENUS and cls != 'WBP_ResearchNode_C') or (
                cls.startswith('WBP_Parliament_') and cls.endswith(('Panel_C', 'Screen_C'))):
            page['panels'].append(cls if r['name'].startswith('WBP_') else r['name'])
            page.update({k: r[k] for k in ('researchTopic', 'community', 'law', 'policy') if k in r})
        # Some labels and prices are siblings of the hotspot, not its children.
        card = cards[i] = i if cls in _CARDS else cards.get(parent)
        owner = nodes.get(r.get('owner'), {})
        raw = r.get('boundEvent') and not owner.get('px')
        if r.get('px') or raw or 'value' in r:
            if r.get('obscuredBy'):
                continue
            row = {k: r[k] for k in _CONTROL if k in r}
            row.update(candidate=enabled(ui, r), labels=[])
            if cls == 'WBP_CommunityFactionSelectorElement_C' and owner.get('name'):
                row['within'] = owner['name']
            elif r.get('path') and not r['name'].startswith('WBP_') and not r.get('researchTopic'):
                row['within'] = '.'.join(r['path'].split('.')[-3:])
            page['rows'].append(row)
            captions[i] = row
            if card and (i == card or (raw and owner.get('id') == card)
                         or r['name'] in ('ActionButton', 'ConstructionElementButton', 'StartResearchButton')):
                controls[card] = row
            if r['name'] == 'ProposeButtonWidget' and r.get('policy'):
                page['policy'] = r['policy']
        elif parent in captions:
            captions[i] = captions[parent]
    entries = economic_entries(nodes[i] for i in scope)
    for i, section in scope.items():
        page, r = result[section], nodes[i]
        card = cards[i]
        target = captions.get(i)
        if not target and card and nodes[card]['class'] == 'WBP_ResearchNode_C':
            target = controls.get(card)
        if text := r.get('text'):
            (target['labels'] if target else page['text']).append(text)
            if r['name'].endswith('CostText'):
                controls.get(card, page).setdefault('cost', {})[r['name']] = text
        if i in entries and 'Cost' in (layout := entries[i]['layout'] or ''):
            # Building costs in a research preview are not the cost to start research.
            quote = page if section == 'research' else controls.get(card, page)
            quote.setdefault('cost', {}).setdefault(layout, []).append(entries[i]['display'])
    add_vote(ui, scope, result)
    return result


def run(home, request, submit=submit):
    home = Path(home)
    q = request if isinstance(request, dict) and 'op' not in request else dict(plan=request)
    plan = q.get('plan', [])
    plan = list(plan) if isinstance(plan, list) else [plan]
    out = dict(ok=False, jobs=[], changes=[])
    events = []

    def send(steps):
        # The service publishes the result just before removing its busy marker.
        if out['jobs']:
            deadline = time.monotonic() + 1
            while (load(home / 'current.json') or {}).get('job') == out['jobs'][-1] and time.monotonic() < deadline:
                time.sleep(.01)
        seconds = sum(s.get('seconds', 30) for s in steps if s['op'] in ('until', 'watch') or 'targetTicks' in s)
        z = submit(home, steps, q.get('timeout', 120) + seconds)
        out['jobs'].append(z['job'])
        if z.get('pending') is True:
            out['pendingJob'] = z['job']
            raise RuntimeError('Pending. Check the last job by ID. Do not resend.')
        if 'seq' in z:
            out['seq'] = z['seq']
        events.extend(e for e in z.get('changes', []) if e['severity'] != 'info' or e.get('prompt'))
        return z

    def read(*ops):
        z = send(list(ops))
        require(z['ok'], z.get('error', 'Observation failed'))
        return [x['result'] for x in z['done']]

    try:
        wait, hold = 'at' in q, q.get('hold') is True
        require(not hold or wait, 'hold needs at. Use native pause for immediate orders.')
        require(q.get('timeout', 120) > 0, 'Use a positive client timeout')
        if wait:
            ticks = math.ceil(float(q['at']) * 1680)
            seconds, severity = q.get('seconds', 60), q.get('severity', 'urgent')
            require(seconds > 0 and severity in ('info', 'act', 'urgent'), 'Invalid watch duration or severity')
            out['targetTicks'] = ticks
            if hold:
                # Fold only a plain final play. Preserve predicates on native steps.
                play = bool(plan and plan[-1] == {'op':'play'})
                if play:
                    plan.pop()
                plan.append(dict(op='pause', targetTicks=ticks, seconds=seconds, severity=severity, play=play))
            else:
                plan.append(dict(op='watch', seconds=seconds, severity=severity,
                                 when=[{'path':'time.gameTimeTicks', 'is':'>=', 'value':ticks}]))
        choices = [i for i, s in enumerate(plan) if s['op'] == 'choose' and 'label' in s]
        if choices:
            out['unattempted'] = [s['op'] for s in plan]
            out['alerts'], = read(dict(op='alerts'))
            for i in choices:
                plan[i] = resolve(plan[i], out['alerts'])
            del out['alerts'], out['unattempted']
        timer = dict(op='read', name='time')
        z = send(plan) if plan else dict(ok=True, done=[])
        done = z.get('done', [])
        out['done'] = [x['op'] for x in done]
        for index, item in enumerate(done):
            if item['op'] == 'place_building' and (warning := item['result'].get('priceWarning')):
                out.setdefault('priceWarnings', []).append(dict(step=index, message=warning))
        out['planOK'] = z['ok']
        if not z['ok']:
            out.update(step=z.get('step'), error=z.get('error'), unresolved=z.get('unresolved'))
            # The failed step may already have sent input. A stopped until
            # can itself be complete. A rejected plan ran no steps at all.
            if z.get('preflight') or 'step' not in z:
                out['unattempted'] = [s['op'] for s in plan]
            else:
                if z['step'] == len(done):
                    out['stoppedOp'] = plan[z['step']]['op']
                out['unattempted'] = [s['op'] for s in plan[z['step']+1:]]
                if z.get('checkTimedPause'):
                    out.update(unattempted=[], checkTimedPause=True)
        if wait:
            out['watchPassed'] = z['ok']
        if hold:
            out['pause'] = 'unconfirmed'
            if z['ok']:
                result = done[-1]['result']
                out['stopReason'] = result['reason']
                if result['clock']['paused']:
                    # Keep the first confirmed stop even if the subsequent
                    # alerts read fails or the player resumes in between.
                    out['stoppedTicks'] = result['clock']['gameTimeTicks']
                    out['inTargetWeek'] = out['stoppedTicks'] // 1680 == ticks // 1680
                out['pause'] = 'sent' if result.get('press') else 'no input'
                out['watchPassed'] = result['reason'] == 'target'
                if not out['watchPassed']:
                    out.update(planOK=False, error='Timed pause interrupted: ' + result['reason'])
        # A paused order can change several ledgers at the same game tick.
        # Refresh the affected groups with the final clock, before displaying a brief.
        changed = set(out['done'])
        if out.get('stoppedOp'):
            changed.add(out['stoppedOp'])
        groups = []
        if changed & {'expedition','outpost','trail_confirm','trail_cancel','transfer','trade_action'}:
            groups.append('wilds')
        if changed & {'community_action','research_start','council_vote','political_step'}:
            groups.append('politics')
        if changed & {'grid_confirm','mast_finish','heatmap','overdrive','upgrade_grid','district_power','auto_heat'}:
            groups.append('energy')
        if changed & {'workforce','production','fuel','district_enabled','district_power','ability','place_building','build_confirm','paint'}:
            groups.append('districts')
        if 'ability' in changed:
            groups.append('abilities')
        if groups or changed & {'choose','frost','paint'}:
            groups.append('world')
            timer = dict(op='read', name='sample', names=[*groups,'time'], path='values.time')
        before = time.time()
        if q.get('ui'):
            scan, = read(dict(op='read', name='sample', names=['ui_observe', *groups, 'time']))
            require(not scan['issues'], str(scan['issues']))
            ui, clock = scan['values']['ui_observe'], scan['values']['time']
            out['ui'] = panel(ui, q['ui'], q.get('fields', ['name','text','candidate','checkedPX']))
        elif q.get('menu'):
            from monitor import OBSERVE
            branches = dict(OBSERVE, classes=OBSERVE['classes'] | dict.fromkeys(_MENUS, True))
            ui, clock = read(dict(op='read', name='ui_observe', prompts=branches), timer)
        else:
            out['alerts'], clock = read(dict(op='alerts'), timer)
        if groups:
            report = load(home / 'brief.json', {})
            stamps = report.get('observed', {})
            out['refresh'] = dict(observed={k:stamps.get(k) for k in groups},
                                  errors={k:v for k,v in report.get('errors', {}).items()
                                          if k.split('.')[0] in groups})
        if q.get('ui') or q.get('menu'):
            out['alerts'] = alerts(ui)
            if q.get('menu'):
                out['menu'] = menu(ui)
        # If hold=True exited early (e.g. during a SavingGame autosave) while the clock is
        # still running with no blocking decision, wait out SavingGame and pause safely so
        # high game speed does not advance unsupervised between caller turns.
        if hold and not z['ok'] and (not clock['paused'] or clock.get('pauseReasons') == ['SavingGame']):
            if clock.get('pauseReasons') == ['SavingGame']:
                deadline = time.monotonic() + 4.0
                while clock.get('pauseReasons') == ['SavingGame'] and time.monotonic() < deadline:
                    time.sleep(.2)
                    clock, = read(dict(op='read', name='time'))
            if not clock['paused'] and not any(a.get('blocking') for a in out.get('alerts', [])):
                try:
                    pz = send([dict(op='pause')])
                    if pz.get('ok'):
                        clock = pz['done'][-1]['result']
                        out['pause'] = 'safety-paused'
                except Exception:
                    pass
        after = time.time()
        out['clock'] = dict(week=round(clock['gameTimeTicks']/1680, 4), ticks=clock['gameTimeTicks'],
                            paused=clock['paused'], reasons=clock.get('pauseReasons'), speed=clock.get('speed'))
        if wait:
            out['reachedNow'] = clock['gameTimeTicks'] >= ticks
            if hold and clock['paused'] and 'stoppedTicks' not in out:
                out['stoppedTicks'] = clock['gameTimeTicks']
                out['inTargetWeek'] = clock['gameTimeTicks'] // 1680 == ticks // 1680
        limit, goal, excluded = q.get('limitHours'), q.get('goal', 500), q.get('excluded', 0)
        start = q.get('start') or opening(home, limit is not None)
        out.update(budget(clock, start, excluded, goal, q.get('hours', 5), after, limit))
        if limit is not None:
            require(start, 'No confirmed Start press in the journal header. Supply start in Unix seconds.')
            out['crossing'] = crossing(q.get('crossing'), start, goal, excluded, clock['gameTimeTicks'], before, after)
        if q.get('show'):
            rows = [x['result'] for x in done]
            out['show'] = {}
            for path in q['show']:
                try:
                    out['show'][path] = at(rows, path)
                except (IndexError, ValueError, RuntimeError) as exc:
                    out.setdefault('missing', {})[path] = str(exc)
        out['ok'] = z['ok'] and 'missing' not in out and (
            not hold or out['watchPassed'] and out['reachedNow'] and clock['paused']
            and out['inTargetWeek'] and clock['gameTimeTicks'] == out['stoppedTicks']
            and out['pause'] == 'sent' and 'UserPaused' in clock['pauseReasons'])
    except Exception as exc:
        out['issue'] = str(exc)
    # An unsuccessful choice lookup or final read can still advance the cursor.
    if q.get('since') is not None and 'seq' in out:
        try:
            events = recent(home, q['since'], out['seq'])
        except Exception as exc:
            out.update(ok=False, seq=q['since'])
            out['issue'] = (out.get('issue', '') + f' Change replay failed: {exc}').strip()
    summarize(out, events)
    return out


def summarize(out, events):
    """Preserve what the player saw. A counter and a notice can describe the same loss."""
    seen = {(a['id'], tuple(a.get('text', []))) for a in out.get('alerts', [])}
    deaths = set()
    for e in events:
        out['changes'].append([e['seq'], e['severity'], e.get('summary')])
        ticks = e.get('gameTimeTicks', e.get('firstObservedTicks'))
        stamp = {'seq': e['seq']}
        if ticks is not None:
            stamp.update(ticks=ticks, week=round(ticks / 1680, 4))
        row = e.get('observation', {})
        observation = (e['id'], e.get('firstObservedTicks', ticks))
        if row.get('kind') == 'death' and observation not in deaths:
            deaths.add(observation)
            report = {k: row[k] for k in ('source', 'text', 'count', 'districtId', 'districtType', 'districtName', 'cell', 'city') if k in row}
            out.setdefault('deathReports', []).append(dict(stamp, **report, cause=row.get('cause')))
        text = e.get('prompt', {}).get('text')
        key = (e.get('alertId'), tuple(text or ()))
        if text and key not in seen:
            seen.add(key)
            prompt = e['prompt']
            out.setdefault('notices', []).append(dict(stamp, text=text, widget=prompt.get('widget'),
                kind=prompt.get('kind'), remaining=prompt.get('remaining'), id=e.get('alertId')))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('home', type=Path)
    parser.add_argument('request', nargs='?', default='-')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    raw = sys.stdin.buffer.read().decode('utf-8-sig') if args.request == '-' else args.request
    result = run(args.home, json.loads(raw))
    print(dump(result))
    sys.exit(0 if result['ok'] else 1)
