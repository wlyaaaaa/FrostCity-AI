"""Rolling samples, retained change events and resumable decision points."""
from __future__ import annotations
import re
import time

from core import Stop, append, changes_newest_first, load, require, save
from decisions import PROMPTS, alerts
from state import assess, brief

LEVEL = {'info': 0, 'act': 1, 'urgent': 2}
GROUPS = ('world', 'energy', 'politics', 'wilds', 'districts', 'abilities')
CADENCE = dict(zip(GROUPS, (1.25, 4, 4, 5, 7, 12)))
CADENCE['alerts'] = 7

HUD_FIELDS = {
    'WBP_WorkforceContainerHUD_C': ('WorkforceAbsentiesText', 'absent'),
    'WBP_ProgressBarTrust_C': ('LockingLawNameText', 'authority'),
    'WBP_ShelterResourceSlotContainer_C': ('FulfilledResourceText', 'housingBalance'),
    'WBP_HeatResourceSlotContainer_C': ('FulfilledResourceText', 'heatBalance'),
    'WBP_ChargeResourceSlotContainer_C': ('FulfilledResourceText', 'powerBalance'),
}
# Request the branches without classifying the HUD itself as a decision.
OBSERVE = dict(PROMPTS, classes=PROMPTS['classes'] | dict.fromkeys(HUD_FIELDS, True)
               | {'WBP_TimeControlButton_C': True})


def hud_values(ui):
    """Read only the text owned by each visible city HUD slot."""
    if ui.get('blockers') or ui.get('frostland'):
        return {}
    owners, values = {}, {}
    for row in ui['nodes']:
        if not row.get('shown') or row.get('obscuredBy') or row.get('coveredPage'):
            continue
        if row['class'] in HUD_FIELDS:
            owners[row['id']] = HUD_FIELDS[row['class']]
        field = owners.get(row.get('owner'))
        if not field or row['name'] != field[0] or not row.get('text'):
            continue
        key = field[1]
        text = re.sub(r'<[^>]*>', '', row['text']).strip()
        if key != 'authority':
            text = text.replace('−', '-').replace(',', '')
            if not re.fullmatch(r'[+-]?\d+', text):
                continue
            text = int(text)
        if text != '':
            values[key] = text if key not in values else None
    return {k:v for k,v in values.items() if v is not None}


def hud_counter(ui):
    """An independent read of the visible label in an already sampled widget tree."""
    rows = ui['nodes']
    boxes = [r for r in rows if r['class']=='WBP_UnnaturalDeathCounterWrapper_C']
    if len(boxes)!=1:
        return
    box = boxes[0]
    if box.get('shown') is False:
        return dict(counterState='hidden', counterVisible=False)
    if box.get('obscuredBy') or ui.get('blockers'):
        ids = set(ui.get('blockers',[]))
        name = next((r['class'] for r in rows if r['id'] in ids), 'overlay')
        return dict(counterState='obscured', counterVisible=False, counterBlockedBy=name)
    inside = {box['id']}
    text = {}
    keys = {'DeathNotificationNumberText':'number', 'DeathNotificationDistrictNameText':'label',
            'DeathNotificationDescriptionText':'description'}
    for row in rows:
        if row.get('parent') in inside and row.get('shown'):
            inside.add(row['id'])
            if row['name'] in keys and row.get('text'):
                text[keys[row['name']]] = row['text']
    value = ''.join(text.get('number','').replace(',','').split())
    if value.isdecimal():
        return dict(counterState='number',counterVisible=True,counterText=text,displayedUnnaturalDeaths=int(value))
    if not value and text.get('label','').strip().casefold() in ('死亡率稳定','mortality is stable'):
        return dict(counterState='stable',counterVisible=True,counterText=text)


def timeline(previous, incoming, ticks):
    """Keep observations separate from the current HUD, including across restarts."""
    history = dict(previous) if ticks >= previous.get('ticks', ticks) else {}
    history['ticks'] = ticks
    world = incoming.get('world', {})
    health = world.get('casualties', {})
    if world.get('quests'):
        history.update(quests=world['quests'], questTicks=ticks)
    if health.get('plague'):
        history.update(plague=health['plague'], plagueTicks=ticks)
    cities = history['cities'] = {k:dict(v) for k,v in history.get('cities', {}).items()}
    for district in incoming.get('districts', []):
        if district.get('contaminated') and district.get('city'):
            cities.setdefault(district['city'], {}).setdefault('pollutionTicks', ticks)
    for city in health.get('cities', []):
        n = city.get('absences', {}).get('DLC1_Contaminated_AbsenceType', {}).get('population')
        if n is None or not city.get('ref'):
            continue
        entry = cities.setdefault(city['ref'], {})
        if n == 0:
            if 'firstTicks' in entry:
                entry.setdefault('clearedTicks', ticks)
            else:
                entry['lastZeroTicks'] = ticks
        elif n > 0 and 'firstTicks' not in entry:
            entry.update(firstTicks=ticks, firstCount=n)
    return history


class Monitor:
    def __init__(self, p):
        p.monitor = self
        self.p = p
        saved = load(p.home / 'snapshot.json', {})
        self.data = saved.get('data', {})
        ticks = self.data.get('world', {}).get('time', {}).get('gameTimeTicks')
        if ticks is not None and 'timeline' not in self.data:
            self.data['timeline'] = timeline({}, {'world':self.data['world']}, ticks)
        self.stamps = saved.get('observed', {})
        self.active = saved.get('active', {})
        # Nested reader errors are derived from the current data, never input guards.
        self.errors = {k:v for k,v in saved.get('errors', {}).items() if '.' not in k}
        self.n = saved.get('seq', 0)
        # A service interruption can leave the change log ahead of the snapshot.
        log = p.home / 'changes.jsonl'
        if log.exists():
            with log.open('rb') as stream:
                last = next(changes_newest_first(stream), None)
                if last:
                    self.n = max(self.n, last['seq'])
        self.cut = self.n
        self.last_urgent = 0
        self.slow_checked = 0
        self.changes = []
        self.last_tick = None
        self.last_failure = None
        self.initial = True
        self.quiet = False
        self.last_pulse = 0
        self.ui_pending = None
        self.supply = saved.get('supply', [])
        self.last_attempt = {}
        self.manual = load(p.home / 'break.json')
        self.meter = saved.get('meter')
        self.last_display = saved.get('lastDisplay')
        self.first_positive = saved.get('firstPositiveDisplay')
        self.first_source = saved.get('firstPositiveSource')
        self.last_source = saved.get('lastSource')

    def death_meter(self, world):
        """Keep the rendered number separate from its source and animation target."""
        game = world.get('time', {})
        section = world.get('casualties', {})
        cities = world.get('cities', {})
        fields = ('counterVisible','counterText','counterScope','counterRef',
               'counterStartTicks','counterArea','displayedUnnaturalDeaths','counterState',
               'meterRef','meterCount','targetUnnaturalDeaths','counterBlockedBy')
        row = {k:section[k] for k in fields if k in section}
        row.setdefault('counterState','unknown')
        if row.get('counterVisible') is not True or row['counterState']!='number':
            row.pop('displayedUnnaturalDeaths',None)
        previous = self.meter or {}
        if not cities and all(previous.get(k)==row.get(k) for k in fields):
            return False
        if cities:
            row.update(selectedCity=cities.get('selected'), view=cities.get('view'))
        else:
            # Keep the last observed context labeled as such. It can change between reads.
            last = self.data.get('world',{}).get('cities',{})
            row.update(lastSelectedCity=last.get('selected'), lastView=last.get('view'))
        if all(previous.get(k)==v for k,v in row.items()) and all(
                k in row or k in ('ts','gameTimeTicks','week') for k in previous):
            return False
        ticks = section.get('gameTimeTicks', game.get('gameTimeTicks'))
        row.update(ts=time.time(), gameTimeTicks=ticks,
                   week=game.get('week', ticks//1680 if ticks is not None else None))
        self.meter = row
        append(self.p.home/'death-hud.jsonl',row)
        count = row.get('displayedUnnaturalDeaths')
        if count is not None and count>=1 and self.first_positive is None:
            self.first_positive = row
        source = row.get('meterCount')
        if source is not None:
            source_changed = any((self.last_source or {}).get(k)!=row.get(k)
                                 for k in ('meterRef','counterStartTicks','meterCount'))
            self.last_source = row
        if source is not None and source>=1:
            if self.first_source is None:
                self.first_source = row
            if source_changed and source!=count:
                self.record(dict(id='death-source', severity='urgent', edge=True, observed=row,
                                 summary=f'Death counter source now {source}. Verify the displayed HUD.'))
        if count is not None or row['counterState']=='stable':
            old = self.last_display or {}
            self.last_display = row
            if count != old.get('displayedUnnaturalDeaths') or row['counterState']!=old.get('counterState'):
                status = str(count) if count is not None else 'stable'
                self.record(dict(id='death-hud', summary='Death HUD now shows '+status,
                                 severity='urgent' if count else 'info', observed=row, edge=True))
        return True

    def lead_times(self, world):
        """Only operator-linked work can be treated as expected replenishment."""
        cities = brief({'world':world}).get('cities', [])
        jobs = {job['ref']:job for job in world.get('construction', []) if 'ref' in job}
        ticks = world['time']['gameTimeTicks']
        signals = []
        for link in self.supply:
            resource, ref = link['resource'], link['city']
            city = next((item for item in cities if item.get('ref')==ref), {})
            stock = city.get('resources', {}).get(resource, {})
            window = stock.get('riskWindowTicks')
            need = link.get('arrive')
            if link.get('job'):
                job = jobs.get(link['job'], {})
                if not job.get('paused') and job.get('city')==ref and 'weeksLeft' in job:
                    need = ticks + job['weeksLeft']*1680
                else:
                    need = None
            severity = 'info'
            if need is None or need <= ticks:
                message, severity = 'Check delivery or queue exit. Supply increase is unconfirmed.', 'act'
            elif not stock or 'stock' not in stock:
                message, severity = 'Unable to compare this city and stock.', 'act'
            elif stock.get('unmetNow'):
                message, severity = f"Nourishment already short by {stock['unmetNow']:g}.", 'act'
            elif not window:
                message = 'No depletion estimate. Check actual need coverage.'
            else:
                slack = round(window[0] - (need - ticks + link['margin']))
                message = f'Estimated spare ticks before supply risk including margin: {slack}.'
                if slack < 0:
                    message += ' The planned supply may be too late.'
                    severity = 'act'
            signals.append(dict(id='supply:'+ref+':'+resource, city=ref, severity=severity,
                                summary=f'{resource}: {message}', estimate=link, coverage=stock))
        return signals

    def record(self, event):
        self.n += 1
        event = dict(event, seq=self.n, ts=time.time())
        append(self.p.home / 'changes.jsonl', event)
        self.changes.append(event)
        if len(self.changes) > 200:
            del self.changes[:100]
        if event['severity'] == 'urgent':
            self.last_urgent = self.n

    def duration(self, event, prior, clock):
        ticks = clock.get("gameTimeTicks")
        if ticks is None or event.get("edge"):
            return False
        previous = prior or {}
        since = previous.get("firstObservedTicks",ticks)
        if ticks < since:
            since, previous = ticks, {}
        event.update(firstObservedTicks=since, elapsedTicks=ticks-since,
                     observedWeeks=round((ticks-since)/1680, 3))
        for key in ("worseSinceTicks","lastWorseTicks","rising"):
            if key in previous:
                event[key]=previous[key]
        value, old = event.get("pressure"), previous.get("pressure")
        if value is None or old is None or value==old:
            return False
        event["rising"] = value>old
        if value < old:
            event.pop("worseSinceTicks",None)
            return False
        event.update(lastWorseTicks=ticks, previousPressure=old)
        event.setdefault("worseSinceTicks",ticks)
        return not (event.get("trendOnly") and previous.get("rising"))

    def guard(self, op):
        if self.p.mode != 'city' or op in ('opening','start_city', 'resume', 'repair', 'owner_pause'):
            return
        require(not self.errors.get('world'), 'City observation unavailable')
        require(not self.errors.get('alerts'), 'Modal state unavailable')
        if op != 'choose':
            # An explicit clock stop remains useful after a new alert. The alert
            # still interrupts subsequent commands, including play.
            require(self.last_urgent <= self.cut or self.p.slow or (op == 'pause' and self.p.pausing == 'pause'),
                    'New urgent change; review before continuing')
            rows = self.ui_pending if self.ui_pending is not None else self.data.get('alerts', [])
            require(not any(a.get('blocking') for a in rows), 'Decision is in front; read alerts first')

    def before_input(self):
        # Keep observing during multi-step gestures. Never delay a release or hold pulse.
        if time.time()-self.stamps.get('world',0) >= CADENCE['world']:
            self.observe(['world'])
        self.quiet = False

    def on_read(self,name,out,clock):
        """Handle each successful player observation before its caller filters the result."""
        if name=='sample':
            sections,issues = out['values'],out['issues']
            values = {k:v for k,v in sections.items() if k in GROUPS}
            errors = {k:v for k,v in issues.items() if k in GROUPS}
            if 'noticeScan' in issues:
                errors['noticeScan'] = issues['noticeScan']
            elif 'world' in values:
                self.errors.pop('noticeScan',None)
            if 'ui_observe' in issues:
                errors['alerts'] = issues['ui_observe']
                self.ui_pending = None
            if values or errors:
                self.update(values,errors)
            for k in ('casualties','mortality','ui_observe'):
                if k in sections:
                    self.on_read(k,sections[k],clock)
        elif name=='world':
            self.update({'world':out},{})
        elif name in ('casualties','mortality'):
            if self.death_meter(dict(time=clock,casualties=out)):
                self.persist()
        elif name=='ui_observe':
            self.p.ui_clock=clock
            if self.p.mode=='city':
                self.on_ui(out)
            elif (shown:=hud_counter(out)) and self.death_meter(dict(time=clock,casualties=shown)):
                self.persist()

    def on_ui(self, ui):
        rows = alerts(ui)
        self.ui_pending = rows
        shown = hud_counter(ui)
        if shown and any((self.meter or {}).get(k)!=v for k,v in shown.items()):
            clock = dict(self.p.ui_clock)
            week = next((r.get('text') for r in ui['nodes'] if r['name']=='WeekNumberText' and r.get('shown')),None)
            if week and week.isdecimal():
                clock.setdefault('week',int(week))
            self.death_meter(dict(time=clock,casualties=shown))
        self.update({'alerts': rows}, {}, hud=hud_values(ui))

    def update(self, incoming, errors, *, hud=None):
        old = self.data
        now = time.time()
        data = old.copy()
        for name in errors:
            data.pop(name, None)
            self.errors[name] = str(errors[name])[:500]
        for name, value in incoming.items():
            self.stamps[name] = now
            self.errors.pop(name, None)
            data[name] = value
        previous = old.get('world', {}).get('time', {})
        clock = data.get('world', {}).get('time', {})
        if 'world' in incoming or 'districts' in incoming:
            ticks = incoming.get('world', {}).get('time', {}).get('gameTimeTicks')
            if ticks is None:
                ticks = (self.p.read_clock or {}).get('gameTimeTicks')
            if ticks is not None:
                data['timeline'] = timeline(old.get('timeline', {}), incoming, ticks)
        # World and UI have independent clocks. Never merge two UI samples or
        # attach a prior city's labels to a new view or to a raw world reply.
        if 'alerts' in errors or 'world' in errors:
            hud = {}
        if 'world' in incoming and hud is None:
            prior = old.get('world', {})
            city = incoming['world'].get('cities', {})
            if (not self.initial and now - self.stamps.get('hud', 0) < CADENCE['alerts']
                    and city.get('view') == 'city' and city.get('selected')
                    and city['selected'] == prior.get('cities', {}).get('selected')
                    and clock.get('pauseReasons') == previous.get('pauseReasons')
                    and clock.get('gameTimeTicks', 0) >= previous.get('gameTimeTicks', 0)
                    and not incoming['world'].get('casualties', {}).get('counterBlockedBy')):
                hud = prior.get('hud')
        if hud is not None and 'world' in data:
            data['world'] = dict(data['world'], hud=hud)
            if 'alerts' in incoming:
                self.stamps['hud'] = now
        if 'world' in incoming or 'world' in errors:
            self.death_meter(data.get('world',{}))
        if 'world' in incoming and clock and previous:
            elapsed = clock['gameTimeTicks']-previous['gameTimeTicks']
            if elapsed > 0:
                past = {r['ref']:r.get('stock',{}) for r in old['world'].get('resources',[]) if 'ref' in r}
                for row in incoming['world'].get('resources', []):
                    prior = past.get(row.get('ref'),{})
                    row['sampleTicks'] = elapsed
                    row['sampleDelta'] = {k:n-prior[k] for k,n in row.get('stock',{}).items() if k in prior}
        labels = ('paused', 'pauseReasons', 'speed')
        if clock and any(previous.get(k) != clock.get(k) for k in labels):
            self.p.note('clock', clock=clock)
        manual = 'UserPaused' in clock.get('pauseReasons', [])
        if 'world' in incoming:
            self.quiet = manual and previous == clock and old.get('world') == data['world']
        if 'world' in incoming and clock and manual and not self.manual:
            self.manual = dict(kind='initial' if not previous else 'manual', reason='Observed manual pause',
                               impact='Clock stopped', clock=clock)
            self.p.note('pause', **self.manual)
            save(self.p.home/'break.json', self.manual)
        elif 'world' in incoming and clock and not manual and self.manual:
            self.p.handoff_ticks = None
            self.p.note('resume', kind=self.manual['kind'], clock=clock, resolution='Observed external resume')
            self.manual = None
            (self.p.home/'break.json').unlink(missing_ok=True)
        # Start timing at the first live city sample, excluding menu, load and pause time.
        if 'world' in incoming and clock and (self.last_tick is None or clock.get('paused')
                or previous.get('paused') or clock.get('gameTimeTicks') != previous.get('gameTimeTicks')):
            self.last_tick = time.monotonic()
        events = assess(data, old)
        if clock and self.supply:
            events.extend(self.lead_times(data['world']))
        if 'UserPaused' in clock.get('pauseReasons', []):
            pause = self.manual or {}
            planned = pause.get('kind') not in ('owner', 'repair') and (
                self.p.op in ('pause', 'play') or pause.get('plannedTick') == clock['gameTimeTicks'])
            events.append(dict(id='manual', severity='info' if planned else 'urgent',
                               summary='Game is manually paused.'))
        if 'world' in incoming and clock and not clock.get('paused') and time.monotonic() - self.last_tick > 9:
            events.append(dict(id='clock-stalled', severity='urgent', summary='Clock reports running but ticks stopped.'))
        if clock and previous and clock.get('gameTimeTicks', 0) < previous.get('gameTimeTicks', 0):
            events.append(dict(id='rollback', severity='urgent', edge=True, summary='Game time moved backwards. Reconcile before orders.'))
            self.p.interrupt.touch()
        for name, error in self.errors.items():
            events.append(dict(id='read:' + name, severity='urgent' if name in ('world','alerts') else 'act',
                               summary=f'{name} unavailable: {error}'))
        active = {}
        for event in events:
            key = event['id']
            prior = self.active.get(key)
            worse = self.duration(event,prior,clock)
            if worse or event.get('edge') or not prior or LEVEL[event['severity']] > LEVEL[prior['severity']]:
                self.record(event)
            if not event.get('edge'):
                active[key] = event
        self.active = active
        self.data = data
        self.persist()

    def persist(self):
        report = self.summary()
        save(self.p.home / 'snapshot.json', dict(ts=time.time(), seq=self.n, observed=self.stamps, supply=self.supply,
             meter=self.meter, lastDisplay=self.last_display, lastSource=self.last_source,
             firstPositiveDisplay=self.first_positive, firstPositiveSource=self.first_source,
             data=self.data, active=self.active, errors=report['errors']))
        save(self.p.home / 'brief.json', report)

    def summary(self):
        state = brief(self.data)
        return dict(ts=time.time(), mode=self.p.mode, seq=self.n, observed=self.stamps,
                    meter=self.meter, lastDisplay=self.last_display, lastSource=self.last_source,
                    firstPositiveDisplay=self.first_positive, firstPositiveSource=self.first_source,
                    active=list(self.active.values()), errors=self.errors | state.get('issues', {}), state=state)

    def observe(self, groups):
        # A notice transition during a world or mortality read can wake the
        # prompt reader in the same game frame. Other ledgers never need it.
        prompts = OBSERVE if 'world' in groups or 'mortality' in groups else None
        return self.p.read('sample', names=groups, prompts=prompts)

    def prompts(self):
        self.p.read('ui_observe', prompts=OBSERVE)

    def sample(self, full=False, *, ui_next=False):
        if self.p.mode != 'city':
            return
        now = time.time()
        old_clock = self.data.get('world', {}).get('time', {})
        # Between orders, a stationary manual pause needs the HUD and notices,
        # not every city ledger. Check the whole scene at the usual UI interval.
        if (self.quiet and not full and not self.initial and self.p.job is None and not self.errors
                and now - min(self.stamps.get('alerts',0), self.stamps.get('world',0)) < CADENCE['alerts']
                and not any(a.get('blocking') or a.get('almostTimeout') or a.get('choicesPending')
                            for a in self.data.get('alerts',[]))):
            if now - max(self.stamps['world'], self.last_pulse) < CADENCE['world']:
                return
            self.last_pulse = now
            meter = self.meter
            pulse = self.observe(['mortality'])
            if (self.p.read_clock == old_clock and meter is self.meter and not pulse['issues']
                    and 'ui_observe' not in pulse['values'] and not pulse['values']['mortality'].get('issues')):
                return
            self.quiet = False
        due = [k for k, seconds in CADENCE.items()
               if full or self.initial or now - max(self.stamps.get(k, 0), self.last_attempt.get(k, 0)) >= seconds]
        if not due:
            return
        initial = self.initial
        self.last_attempt.update({k:now for k in due if k!='alerts' or not ui_next})
        groups = [k for k in GROUPS if k in due]
        if groups:
            self.observe(groups)
        clock = self.data.get('world', {}).get('time', {})
        if not ui_next and self.stamps.get('alerts',0) < now and (
                'alerts' in due or clock.get('pauseReasons') != old_clock.get('pauseReasons')):
            try:
                self.prompts()
            except Stop as exc:
                if self.p.mode != 'city':
                    raise
                self.ui_pending = None
                self.update({}, {'alerts': str(exc)})
        self.initial = False
        if initial and self.p.job is None:
            self.cut = self.n
        self.last_failure = None

    def idle(self):
        if self.p.mode != 'city':
            return
        try:
            self.sample()
            clock = self.data.get('world',{}).get('time',{})
            if (self.last_urgent > self.slow_checked and self.p.slow_on_alert and clock
                    and not clock.get('paused') and not self.p.interrupt.exists()):
                unresolved = any(e['seq'] > self.slow_checked and e['severity']=='urgent'
                                 and e['id'] != 'manual' and (e.get('edge') or e['id'] in self.active)
                                 for e in self.changes)
                self.slow_checked = self.last_urgent
                if not unresolved:
                    return
                try:
                    self.slow_down()
                except Stop as exc:
                    try:
                        current = self.p.read('time')
                    except Stop as err:
                        self.p.note('slowdown-not-confirmed', reason=str(exc), clockError=str(err))
                    else:
                        self.p.note('slowdown-paused' if current['paused'] else 'slowdown-not-confirmed',
                                    reason=str(exc), clock=current)
        except Exception as exc:
            text = str(exc)
            if text != self.last_failure:
                self.record(dict(id='monitor', severity='urgent', summary='Monitoring interrupted: '+text))
                self.last_failure = text
                self.p.note('monitor-error', reason=text)
                self.errors['world'] = text
                self.persist()
            time.sleep(.75)

    def slow_down(self):
        from opening import speed
        clock = self.data.get('world', {}).get('time', {})
        if not clock or clock.get('paused') or clock.get('speed','').endswith('Normal'):
            return
        self.p.slow = True
        try:
            confirmed = speed(self.p, 1)
            self.p.note('automatic-slowdown', reason='urgent change', clock=confirmed)
        finally:
            self.p.slow = False

    def until(self, seconds=30, severity='act', week=None, after=None):
        """Observe until a new signal, a week target, or a bounded wall-clock wait."""
        require(severity in LEVEL, 'severity: info, act or urgent')
        require(self.p.mode=='city', 'Enter a city first')
        seq = self.cut if after is None else after
        if self.n > seq and (not self.changes or self.changes[0]['seq']>seq+1):
            return dict(seq=self.n, events=[], clock=self.data.get('world',{}).get('time',{}),
                        error='Earlier changes are on disk. Fetch status --since before proceeding.')
        end = time.monotonic() + seconds
        while True:
            self.p.check()
            self.idle()
            clock = self.data.get('world',{}).get('time',{})
            signals = [e for e in self.changes if e['seq']>seq and LEVEL[e['severity']]>=LEVEL[severity]]
            if signals or self.last_failure or clock.get('paused') or time.monotonic() >= end or (
                    week is not None and clock.get('week', -1)>=week):
                return dict(seq=self.n, events=signals, clock=clock, error=self.last_failure)
            self.p.sleep(.2)
