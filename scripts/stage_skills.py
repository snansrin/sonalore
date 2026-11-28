"""Explicitly stage canonical repos for human review; never execute third-party hooks."""
import argparse
import json
import subprocess
from pathlib import Path

SOURCES = {'superpowers':'https://github.com/obra/superpowers.git','ponytail':'https://github.com/DietrichGebert/ponytail.git','graphify':'https://github.com/Graphify-Labs/graphify.git','agent-skills':'https://github.com/agentskills/agentskills.git','token-saviour':'https://github.com/vagkaratzas/token-saviour.git'}
p=argparse.ArgumentParser(); p.add_argument('--dest',type=Path,default=Path('.skill-staging')); a=p.parse_args()
a.dest.mkdir(parents=True,exist_ok=True)
lock={}
for name,url in SOURCES.items():
    target=a.dest/name
    if not target.exists():
        subprocess.run(['git','clone','--depth','1','--',url,str(target)],check=True)
    elif subprocess.check_output(['git','-C',str(target),'remote','get-url','origin'],text=True).strip()!=url:
        raise SystemExit(f'Unexpected remote: {target}')
    lock[name]={'url':url,'commit':subprocess.check_output(['git','-C',str(target),'rev-parse','HEAD'],text=True).strip()}
    (a.dest/'skills.lock.json').write_text(json.dumps(lock,indent=2),encoding='utf-8')
print('Staged only. Review SKILL.md, licenses and scripts before copying into active agent skill directories.')
