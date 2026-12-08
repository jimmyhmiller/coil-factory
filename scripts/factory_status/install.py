#!/usr/bin/env python3
"""Install the factory-wide status collector and Gatekeeper page on Linux."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys


def run(*args):
    subprocess.run(args,check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--web-root',default='/srv/factory-status')
    p.add_argument('--api',default='http://127.0.0.1:7788')
    p.add_argument('--flow-state',action='append',help='Repeat for every configured flow state.json')
    args=p.parse_args()
    if sys.platform!='linux': p.error('The collector uses systemd; install on the existing Linux factory host.')
    home=Path.home();source=Path(__file__).resolve().parent
    runtime=home/'.local/share/factory-status';runtime.mkdir(parents=True,exist_ok=True)
    web=Path(args.web_root)
    run('sudo','install','-d','-m','0755','-o',str(__import__('os').getuid()),'-g',str(__import__('os').getgid()),str(web))
    shutil.copyfile(source/'collect.py',runtime/'collect.py')
    shutil.copyfile(source/'index.html',web/'index.html');(web/'index.html').chmod(0o644)
    config={
        'api':args.api,'token':str(home/'.factory/token'),
        'output':str(web/'status.json'),
        'unit_patterns':['factory*','coil-bugs*','paper-*'],
        'bugs_status':str(home/'.local/share/coil-bugs/state/status.json'),
        'bugs_state':str(home/'.local/share/coil-bugs/state/state.json'),
        'snapshots':'/var/lib/coil-bugs/snapshots',
        'models_state':str(home/'.local/share/paper-factory/state/models.json'),
        'flow_states':args.flow_state or [str(home/'.local/share/paper-factory/flow/state.json')],
    }
    config_path=runtime/'config.json';config_path.write_text(json.dumps(config,indent=2)+'\n')
    units=home/'.config/systemd/user';units.mkdir(parents=True,exist_ok=True)
    # JSON quoting is compatible with systemd's double-quoted ExecStart arguments;
    # literal percent signs must additionally be escaped for specifier expansion.
    quote=lambda x:json.dumps(str(x)).replace('%','%%')
    (units/'factory-status.service').write_text(
        '[Unit]\nDescription=Collect status for every factory workflow\nAfter=factory.service\n\n'
        '[Service]\nType=oneshot\nExecStart=/usr/bin/python3 '+quote(runtime/'collect.py')+' --config '+quote(config_path)+'\nTimeoutStartSec=50\n')
    (units/'factory-status.timer').write_text(
        '[Unit]\nDescription=Refresh the factory-wide Gatekeeper status page\n\n'
        '[Timer]\nOnBootSec=15\nOnUnitActiveSec=20\nAccuracySec=1\nUnit=factory-status.service\n\n'
        '[Install]\nWantedBy=timers.target\n')
    run('systemctl','--user','daemon-reload')
    run('systemctl','--user','start','factory-status.service')
    run('systemctl','--user','enable','--now','factory-status.timer')
    print('Status collected. Add this authenticated Gatekeeper route and restart Gatekeeper:')
    print('\n[[route]]\npath = "/factory"\nstatic = '+json.dumps(str(web)))

if __name__=='__main__':main()
