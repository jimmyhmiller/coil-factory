#!/usr/bin/env python3
"""Declare recovery ownership for runs migrated from an explicitly named site.

Defaults to a read-only preview. --apply appends a durable policy event, never
rewrites history and never starts or stops a run. The operator supplies the old
site identity; recipe names and age are deliberately not used to guess ownership.
"""
import argparse
import fcntl
import json
from pathlib import Path
import time


def migrate(home, site, policy, apply=False, brief_prefix=None):
    matched=[]
    for path in sorted((Path(home)/'runs').glob('*/events.jsonl')):
        with path.open('r+') as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            created=None
            current='resume'
            for line in stream:
                event=json.loads(line)
                if event.get('kind')=='run.created':
                    created=event
                    current=event.get('recovery','resume')
                elif event.get('kind')=='run.recovery-policy':
                    current=event['recovery']
            matches = created and (created.get('site') == site if site is not None else created.get('brief','').startswith(brief_prefix))
            if not matches or current==policy:
                continue
            matched.append(path.parent.name)
            if apply:
                stream.seek(0,2)
                stream.write(json.dumps({'kind':'run.recovery-policy','t':int(time.time()*1000),
                                         'recovery':policy,'by':'site-ownership-migration',
                                         'source_site':site,'brief_prefix':brief_prefix})+'\n')
                stream.flush()
                __import__('os').fsync(stream.fileno())
    return matched


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--home',type=Path,required=True)
    selector=p.add_mutually_exclusive_group(required=True)
    selector.add_argument('--site')
    selector.add_argument('--brief-prefix',help='Explicit persisted controller tag prefix')
    p.add_argument('--recovery',choices=['resume','controller'],required=True)
    p.add_argument('--apply',action='store_true')
    args=p.parse_args()
    found=migrate(args.home,args.site,args.recovery,args.apply,args.brief_prefix)
    print(json.dumps({'applied':args.apply,'site':args.site,'runs':found}))

if __name__=='__main__':main()
