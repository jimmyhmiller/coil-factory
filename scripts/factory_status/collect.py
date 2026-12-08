#!/usr/bin/env python3
"""Publish a bounded, read-only view of a factory site for Gatekeeper.

Runs as the factory user; only the explicitly selected status fields reach the
web root. Credentials, briefs, transcripts and environment variables stay private.
"""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import urllib.request

PROPERTIES = ('Id', 'Description', 'LoadState', 'ActiveState', 'SubState', 'UnitFileState',
              'Result', 'ExecMainStatus', 'ExecMainStartTimestamp', 'ExecMainExitTimestamp',
              'NextElapseUSecRealtime', 'LastTriggerUSec', 'MemoryCurrent', 'MemoryPeak',
              'NRestarts', 'Triggers', 'TriggeredBy', 'Type')
RUN_FIELDS = ('id','factory','status','reason','created','started','finished','updated','current','model','harness','alive','recovery','recoveries','recover_after')


def read_json(path):
    return json.loads(Path(path).read_text())


def command(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=12).stdout


def units(patterns):
    # Inventory both loaded and installed units: disabled workflows remain visible.
    names = set()
    for args in [('list-units','--all'), ('list-unit-files',)]:
        text = command(['systemctl','--user',*args,'--no-legend','--plain','--no-pager',*patterns])
        for line in text.splitlines():
            words = line.removeprefix('●').split()
            if words and words[0].endswith(('.service','.timer','.path')):
                names.add(words[0])
    if not names:
        return []
    text = command(['systemctl','--user','show',*sorted(names),'--no-pager',
                    '--property='+','.join(PROPERTIES)])
    timers = {t['unit']: t for t in json.loads(command([
        'systemctl','--user','list-timers','--all','--output=json','--no-pager']))}
    result = []
    for block in text.strip().split('\n\n'):
        item = dict(line.split('=',1) for line in block.splitlines() if '=' in line)
        if item.get('Id'):
            next_us = timers.get(item['Id'],{}).get('next') or 0
            item['next_ms'] = next_us // 1000 if next_us < 2**63 else 0
            result.append(item)
    return sorted(result,key=lambda u:u['Id'])


def flow_summary(state):
    runs=[]
    for run in state['runs']:
        steps=run.get('steps',[])
        index=run.get('step',0)
        current=steps[index] if 0 <= index < len(steps) else {}
        runs.append({**{k:run.get(k) for k in ('id','date','status','created','started','finished','trigger')},
                     'step':current.get('name','Complete'),
                     'error':current.get('last_error',''),
                     'next_try':current.get('next_try',0),
                     'attempt': [{k:a.get(k) for k in ('number','model','run_id','outcome','failure','last_progress')}
                                 for a in current.get('attempts',[])[-1:]],
                     'warnings':[{'step':s['name'],'error':s['last_error']} for s in steps
                                 if s.get('last_error')],
                     'events':run.get('events',[])[-6:]})
    return {'name':state['flow'],'counts':dict(Counter(r['status'] for r in runs)),
            'runs':sorted(runs,key=lambda r:r.get('created') or 0,reverse=True)}


def bugs_summary(status,state):
    latest = state.get('snapshot',{})
    # The caller adds actual current report ids when the snapshot is readable.
    return {'status':status,'halt':state.get('halted'), 'snapshot':latest,
            'triaged_snapshot':state.get('triage',{}).get('snapshot'),
            'needs_triage':latest.get('digest') != state.get('triaged_digest'),
            'queue':[{'id':b['id'],'title':b['title'],'cells':b.get('cells',[])}
                     for b in state['bugs'] if b['status']=='Queued']}


def models_summary(state):
    return {k:state.get(k) for k in ('ranked','discovered','ranking','out','free_pause','active')} | {
        'events':state.get('events',[])[-8:]}


def api(config):
    token=Path(config['token']).expanduser().read_text().strip()
    root=config['api'].rstrip('/')
    def get(endpoint):
        request=urllib.request.Request(root+endpoint,headers={'Authorization':'Bearer '+token})
        with urllib.request.urlopen(request,timeout=12) as reply:
            return json.load(reply)
    overview=get('/v1/overview')
    runs=[{k:r.get(k) for k in RUN_FIELDS} | {
        'agents':[{k:a.get(k) for k in ('name','phase','activity','activity_t','turns','tool_errors')}
                  for a in r.get('agents',[])]} for r in overview['runs']]
    return {'runs':runs,'counts':dict(Counter(r['status'] for r in runs)),
            'factories':get('/v1/factories')}


def resources():
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        key,value = line.split(':',1)
        if key in ('MemTotal','MemAvailable','SwapTotal','SwapFree'):
            memory[key] = int(value.split()[0])*1024
    disk = shutil.disk_usage(Path.home())
    return {'memory':memory,'disk_total':disk.total,'disk_free':disk.free,
            'load':os.getloadavg()}


def collect(config):
    result={'generated':int(time.time()*1000),'host':os.uname().nodename,'errors':[],
            'resources':None,'units':[], 'flows':[], 'bugs':None,'models':None,'site':None}
    def capture(name,fn):
        try: return name,fn(),None
        except Exception as e: return name,None,f'{name}: {type(e).__name__}: {e}'
    jobs={
        'resources':resources,
        'units':lambda:units(config['unit_patterns']),
        'site':lambda:api(config),
        'bugs':lambda:bugs_summary(read_json(config['bugs_status']),read_json(config['bugs_state'])),
        'models':lambda:models_summary(read_json(config['models_state'])),
    }
    for path in config['flow_states']:
        jobs['flow:'+path]=lambda path=path:flow_summary(read_json(path))
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures=[pool.submit(capture,name,fn) for name,fn in jobs.items()]
        for future in futures:
            name,value,error=future.result()
            if error: result['errors'].append(error)
            elif name.startswith('flow:'): result['flows'].append(value)
            else: result[name]=value
    if result['bugs']:
        try:
            snapshot=result['bugs']['snapshot']['id']
            cells=read_json(Path(config['snapshots'])/(snapshot+'.json'))['cells']
            report_ids={c['id'] for c in cells}
            queue=result['bugs']['queue']
            missing=[b for b in queue if not any(c in report_ids for c in b['cells'])]
            result['bugs']['absent_from_latest_pad']=missing
        except Exception as e: result['errors'].append(f'latest bug snapshot: {e}')
    return result


def publish(path,data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.status-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(data,f,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
            os.fchmod(f.fileno(),0o644)
        os.replace(name,path)
        directory=os.open(path.parent,os.O_RDONLY)
        try: os.fsync(directory)
        finally: os.close(directory)
    finally:
        if os.path.exists(name): os.unlink(name)


def main():
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);args=p.parse_args()
    config=read_json(args.config)
    publish(config['output'],collect(config))

if __name__=='__main__': main()
