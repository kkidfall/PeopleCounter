"""Complete a local preview on the build Mac. No release or remote operations."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build_installers import VERSION, DIST
import build_retention as retention

ROOT = retention.ROOT
BRANCH = 'local/preview'
PY = [sys.executable, '-B']
GIT_ENV = os.environ.copy()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT,env=GIT_ENV).strip()


def source_state():
    """Require explicit review/staging for new files. No blanket git add."""
    if git('branch','--show-current').decode()!=BRANCH:
        raise ValueError('Switch to '+BRANCH+' for local checkpoints.')
    if git('ls-files','--others','--exclude-standard','-z'):
        raise ValueError('Review untracked files and stage new source explicitly before building.')
    if git('diff','--cached','--name-only','-z','--diff-filter=D'):
        raise ValueError('Commit intentional file removals separately before building.')
    for raw in git('diff','--name-only','-z','HEAD').split(b'\0'):
        if not raw:
            continue
        path = Path(os.fsdecode(raw))
        if (path.parts[0] in ('build','dist','models','references') or path.parts[0].startswith('.')
                or path.suffix not in ('.py','.md','.csv','.js','.cjs','.css','.html','.txt',
                                       '.command','.nsi','.cmd','.m','.json')
                or not (ROOT/path).is_file() or (ROOT/path).is_symlink()):
            raise ValueError('Review and commit separately before building: '+str(path))
    git('diff','--check','HEAD')
    return git('rev-parse','HEAD'),hashlib.sha256(git('diff','--binary','HEAD')).hexdigest()


def build():
    if DIST.exists():
        raise FileExistsError('Use a fresh version before building.')
    stages=[]
    for target in ('windows','mac','linux'):
        result=subprocess.check_output([*PY,'build_installers.py',target],cwd=ROOT,text=True)
        print(result,flush=True)
        stage=Path(result.splitlines()[0].removeprefix('Private staging directory '))
        if stage.parent!=ROOT/'build' or not stage.name.startswith(target+'-'):
            raise ValueError('Unexpected build output')
        stages.append(stage)
    subprocess.run([*PY,'build_windows_check.py',stages[0]/'payload'],cwd=ROOT,check=True)
    return stages


def finish(stages,initial):
    # Every test runs against local resources. Fail before checkpoint or cleanup.
    def run(*args):
        subprocess.run(args,cwd=ROOT,check=True)

    run(*PY,'-m','unittest','discover','-s','tests')
    run('node','--test',*sorted((ROOT/'tests').glob('*.cjs')))
    run(*PY,'verify_installers.py',stages[0]/'payload')
    run('node','desktop/verify_pipe.cjs',sys.executable,stages[0]/'payload')
    run(*PY,'verify_worker_recovery.py')
    run(*PY,'desktop/verify_releases.py')
    run(*PY,'desktop/verify_mac_bundle.py',VERSION)
    app=DIST/retention.APP
    if not app.exists():
        run('/usr/bin/ditto','-x','-k',DIST/retention.MAC,DIST)
    engine=app/'Contents/Resources/engine/bin/python3.12'
    run(engine,'-I','-S','-B','desktop/verify_mac_update.py')
    run(*PY,'desktop/verify_show_upgrade.py')
    run(*PY,'verify_retirement.py',stages[0]/'payload')
    run(*PY,'verify_shift.py')
    run(*PY,'verify_show.py')
    run(engine,'-I','-S','-B','desktop/verify_photo.py')
    run(app/'Contents/MacOS/PeopleCounter','--test-feeds')
    paths=[DIST/n for n in retention.names(VERSION)]
    sums=''.join(retention.package_hash(p)+'  '+p.name+'\n' for p in sorted(paths))
    (DIST/'SHA256SUMS').write_text(sums)
    data=retention.receipt(ROOT,VERSION,paths+[app,*stages],True)
    if initial!=source_state():
        raise ValueError('Source changed during verification. No checkpoint or cleanup.')
    git('commit','-a','--allow-empty','--no-gpg-sign','-m','Verified local preview '+VERSION,
        '-m',sums)
    data['commit']=git('rev-parse','HEAD').decode()
    if (git('branch','--show-current').decode()!=BRANCH or
            git('rev-parse','HEAD^')!=initial[0] or
            hashlib.sha256(git('diff','--binary','HEAD^','HEAD')).hexdigest()!=initial[1] or
            git('status','--porcelain')):
        raise ValueError('Checkpoint differs from the verified source. Inspect it before cleanup.')
    print('Local checkpoint',data['commit'],flush=True)
    retention.register(ROOT,data)
    retention.retire(ROOT,apply=True)


def main():
    if not __debug__:
        raise RuntimeError('Verification requires Python assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',nargs=3,metavar=('WINDOWS','MAC','LINUX'),
                        help='Recheck an interrupted build with its original staging directory names')
    args=parser.parse_args()
    initial=source_state()
    if (retention.directory(ROOT)/(VERSION+'.json')).exists():
        raise FileExistsError('Version already registered')
    if args.resume:
        stages=[]
        for target,name in zip(('windows','mac','linux'),args.resume,strict=True):
            path=retention.output(ROOT,VERSION,'build/'+name)
            if not name.startswith(target+'-') or not path.is_dir():
                raise ValueError('Wrong staging directory')
            stages.append(path)
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as home:
        os.environ.update(HOME=home,TMPDIR=home)
        policy=Path(home)/'intel'
        policy.mkdir()
        (policy/'openvino_telemetry').write_text('0\n')
        if not args.resume:
            stages=build()
        finish(stages,initial)


if __name__=='__main__':
    main()
