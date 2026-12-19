"""Build native AnTT with Windows Git's text symlinks resolved in a private copy."""
from pathlib import Path
import subprocess, sys, os
root=Path(__file__).resolve().parents[1]
os.chdir(root)
out=root/'windows/out/native'
paths=['antt/'+x for x in ['Cargo.toml','Cargo.lock','windows_memory.rs','crates','kernels','tools/agda2antt','lib']]
rows=subprocess.check_output(['git','ls-files','-sz','--',*paths]).decode().split('\0')
for row in rows:
    if not row: continue
    meta,name=row.split('\t',1)
    src=root/name
    if meta.startswith('120000') and not src.is_symlink():
        src=(src.parent/src.read_text(encoding='utf8')).resolve()
    if not src.resolve().is_relative_to(root): raise ValueError(name)
    if not src.is_file(): continue
    dst=out/name
    dst.parent.mkdir(exist_ok=True,parents=True)
    b=src.read_bytes()
    if not dst.exists() or dst.read_bytes()!=b: dst.write_bytes(b)
sys.exit(subprocess.call(['cargo','+stable',*sys.argv[1:],'--locked','-p','antt','--message-format','short'],cwd=out/'antt'))
