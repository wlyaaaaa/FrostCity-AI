"""One local Pilot service per run. Only 'serve' contacts a deployed game."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import inspect
import json
import os
import re
from pathlib import Path
import sys
import time
from uuid import uuid4

from core import Bridge, Pilot, Stop, dump, late_receipt, load, require, retry_io, save


@contextmanager
def exclusive(home):
    """Keep the bridge queue single-writer across an operator reconnect."""
    import msvcrt
    with (home / 'service.lock').open('a+b') as f:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        yield


def service_status(home):
    service = load(home / 'service.json')
    if not service:
        return
    age = time.time() - service['ts']
    service.update(ageSeconds=round(age, 2), state='active' if age < 8 else 'unknown')
    # An old heartbeat alone says nothing about ownership of the bridge.
    if age >= 8 and os.name == 'nt':
        import msvcrt
        try:
            with (home / 'service.lock').open('rb') as lock:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBRLCK, 1)
                    service['state'] = 'stopped'
                except PermissionError:
                    service['state'] = 'delayed'
        except OSError:
            pass
    return service


def inflight_status(home):
    q = load(home / 'inflight.json')
    if q:
        q['status'] = 'awaiting-receipt'
        reply = load(home / 'reply')
        if reply and reply.get('id') == q['id']:
            q.update(late_receipt(q, reply))
    return q


def serve(home, mode, slow):
    from monitor import Monitor
    from orders import operations, run
    ops = operations()
    inbox, current, closed = home / 'plan.json', home / 'current.json', home / 'close'
    with exclusive(home):
        p = Pilot(home, Bridge(home), mode)
        p.slow_on_alert = slow
        mon = Monitor(p)
        current_job = load(current)
        if current_job:
            p.note('interrupted', prior=current_job)
            current.rename(home / ('interrupted-' + current_job['job'] + '.json'))
        if inbox.exists():
            old = load(inbox)
            inbox.rename(home / ('unstarted-' + old['id'] + '.json'))
            p.note('unstarted', prior=old['id'])
        closed.unlink(missing_ok=True)
        p.note('service-start', mode=mode, slow=slow)
        beat = recent = 0

        def heartbeat():
            nonlocal beat
            if time.monotonic() >= beat:
                save(home / 'service.json', dict(ts=time.time(), mode=p.mode, pid=os.getpid()))
                beat = time.monotonic() + 1

        p.bridge.heartbeat = heartbeat
        try:
            while not closed.exists():
                heartbeat()
                job = load(inbox)
                if job:
                    ident = job['id']
                    save(current, dict(job=ident, ts=time.time(), step=-1))
                    retry_io(inbox.unlink)
                    if time.time() > job['expires']:
                        result = dict(ok=False, error='Plan expired before start', job=ident)
                    else:
                        result = run(p, ident, job['plan'], ops)
                    if p.bridge.last_late and p.bridge.last_late[0] == ident:
                        result['lateReceipt'] = p.bridge.last_late[1]
                    # The next client may submit as soon as current.json disappears.
                    heartbeat()
                    save(home / (ident + '.result.json'), result)
                    retry_io(current.unlink, missing_ok=True)
                    p.note('finish', id=ident, ok=result['ok'], mode=p.mode)
                    recent = time.monotonic() + 1
                else:
                    started = time.monotonic()
                    if p.mode != 'city' and (home / 'reply').exists():
                        p.bridge.recover(idle=True)
                    mon.idle()
                    # Recheck the inbox immediately after a slow sample.
                    interval = .015 if started < recent else .075
                    time.sleep(max(0, started + interval - time.monotonic()))
        finally:
            retry_io((home / 'service.json').unlink, missing_ok=True)
            p.note('service-stop')


def plan_input(value):
    if value == '-':
        raw = sys.stdin.buffer.read().decode('utf-8-sig')
    elif value.lstrip().startswith(('[','{')):
        raw = value
    else:
        raw = Path(value).read_text(encoding='utf-8-sig')
    parsed = json.loads(raw)
    return [parsed] if isinstance(parsed, dict) else parsed


def submit(home, plan, timeout):
    if current := load(home / 'current.json'):
        raise Stop(f"Plan not submitted. Check result {current['job']} and status before new orders.")
    service = service_status(home)
    require(service, 'Plan not submitted. No service heartbeat. Check the run folder and service.')
    if service['state'] != 'active':
        raise Stop(f"Plan not submitted. Service {service['state']}. Check status and outstanding requests.")
    ident = uuid4().hex[:12]
    tmp = home / ('plan-' + ident + '.tmp')
    save(tmp, dict(id=ident, plan=plan, expires=time.time()+5))
    tmp.rename(home / 'plan.json')
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = load(home / (ident + '.result.json'))
        if result:
            return result
        time.sleep(.015)
    return job_result(home, ident)


def status(home, since, full):
    stamp = time.time()
    report = load(home / ('snapshot.json' if full else 'brief.json'), {})
    report['ageSeconds'] = {k:round(stamp-v,2) for k,v in report.get('observed',{}).items()}
    report['service'] = service_status(home)
    report['current'] = load(home / 'current.json')
    report['interrupted'] = (home / 'stop').exists()
    report['handoff'] = load(home / 'break.json')
    report['inflight'] = inflight_status(home)
    log = home / 'changes.jsonl'
    if since is not None and log.exists():
        with log.open('rb') as f:
            report['changes'] = [e for line in f if line.endswith(b'\n') and (e := json.loads(line))['seq']>since]
    return report


def lookup(query):
    """Search operators and display JSON parameter names without the service argument."""
    from orders import operations
    ops = operations()
    if not query:
        return {name:str(inspect.signature(fn)) for name,fn in ops.items()}
    term = query.casefold()
    found = {}
    for name, fn in ops.items():
        if term not in name and term not in fn.__module__:
            continue
        sig = inspect.signature(fn)
        args = sig.replace(parameters=list(sig.parameters.values())[1:])
        found[name] = dict(args=str(args), source=fn.__module__ + '.py', help=inspect.getdoc(fn))
        if name == 'read':
            scripts = Path(__file__).with_name('Scripts')
            found[name]['readers'] = {f.name: keys for f in sorted(scripts.glob('*.lua'))
                if (keys := sorted(re.findall(r'E\.read\("([^"]+)"', f.read_text(encoding='utf8'))))}
            found[name]['readers']['main.lua'] = ['sample']
            found[name]['help'] = 'Supply name and optional result path. vmouse and shake can move the virtual pointer.'
    require(found, 'No operation or module name contains that text. Run ops to see all names.')
    return found


def job_result(home, ident):
    require(re.fullmatch('[a-f0-9]{12}', ident), 'Expected the job ID returned by run')
    result = load(home / (ident + '.result.json'))
    if result is not None:
        if not result.get('ok'):
            request = inflight_status(home)
            if request and request.get('job') == ident:
                result.update(inflight=request, service=service_status(home))
        return result
    for state in ('interrupted', 'unstarted'):
        prior = load(home / f'{state}-{ident}.json')
        if prior:
            return dict(job=ident, ok=False, state=state, prior=prior,
                        error='Service restarted. Inspect the journal and current state before new orders.')
    service = service_status(home)
    return dict(job=ident, pending=True, current=load(home / 'current.json'),
                service=service, inflight=inflight_status(home),
                message='Inspect result by id. Do not resubmit.' if service and service['state']=='active'
                else 'No fresh heartbeat. Check status and service ownership. Do not resend.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', default=os.environ.get('PILOT_HOME'), type=Path)
    sub = parser.add_subparsers(dest='command', required=True)
    service = sub.add_parser('serve', help='Run separately without launching or focusing the game')
    service.add_argument('--city',action='store_true',help='Already in a stable, fully loaded city')
    service.add_argument('--slow-on-alert',action='store_true',help='Try speed 1 for new urgent signals')
    job = sub.add_parser('run')
    job.add_argument('plan', nargs='?', default='-', help='JSON object/array, file, or - for stdin')
    job.add_argument('--wait', default=40., type=float, help='Seconds to wait for the result; zero returns the id')
    sub.add_parser('result').add_argument('id')
    audit = sub.add_parser('status', help='Last local snapshot; review per-group age')
    audit.add_argument('--since',type=int)
    size = audit.add_mutually_exclusive_group()
    size.add_argument('--full',action='store_true')
    size.add_argument('--short', action='store_true', help='Compact local report')
    audit.add_argument('--sections',nargs='+',default=[],help='Include these original sections in --short')
    audit.add_argument('--limit',type=int,default=8,help='Maximum events per list in --short')
    sub.add_parser('stop', help='Interrupt orders; does not manipulate the game clock')
    sub.add_parser('close', help='Interrupt and stop the local service; does not close the game')
    sub.add_parser('ops', help='Offline command signatures or keyword lookup').add_argument(
        'query', nargs='?', help='Part of an operation or module name, e.g. research or read')
    args = parser.parse_args()
    if args.command == 'ops':
        return lookup(args.query)
    if args.home is None:
        parser.error('Supply --home or set PILOT_HOME')
    home = args.home.resolve()
    if args.command == 'serve':
        serve(home, 'city' if args.city else 'menu', args.slow_on_alert)
    elif args.command == 'run':
        return submit(home, plan_input(args.plan), args.wait)
    elif args.command == 'result':
        return job_result(home, args.id)
    elif args.command == 'status':
        report = status(home, args.since, args.full)
        if args.short:
            from views import compact
            return compact(report,args.sections,args.limit)
        return report
    else:
        (home / 'stop').touch()
        if args.command=='close':
            (home / 'close').touch()
        return dict(requested=args.command, current=load(home / 'current.json'))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        value = main()
    except (Stop, OSError, ValueError, KeyError) as exc:
        value = dict(ok=False, error=str(exc))
    if value is not None:
        print(dump(value))
        if value.get('ok') is False:
            sys.exit(1)
