"""Exercise native AnTT on valid, unchanged, invalid and repaired sources."""
import os, subprocess, tempfile, json
from pathlib import Path
out=Path(__file__).resolve().parent/'out'
exe=out/'native/antt/target/debug/antt.exe'
with tempfile.TemporaryDirectory(dir=out) as tmp:
    folder=Path(tmp)
    env=dict(os.environ, ANTT_CACHE_DIR=str(folder/'cache'))
    (folder/'antt-project.json').write_bytes(b'{"name":"smoke","src":"."}')
    for term,expected in [('x',0),('x',0),('A',1),('x',0)]:
        src=f'identity : (A : Type 0) → A → A\nidentity A x = {term}\n'
        (folder/'Lib.antt').write_bytes(src.encode())
        result=subprocess.run([exe,'check','-j','1','Lib.antt'],cwd=tmp,env=env,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        print(result.stdout.decode('utf8'))
        if result.returncode!=expected or (expected and b'TypeMismatch' not in result.stdout):
            raise RuntimeError('wrong verdict')
    report=json.loads(subprocess.check_output([exe,'report','Lib.antt'],cwd=tmp,env=env))
    if report['reused_declarations']!=1:
        raise RuntimeError('expected one reused declaration')
