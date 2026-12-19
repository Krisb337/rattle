"""Compare direct MASM output to the same score compiled by native Rust."""
import ctypes as c
import random
import subprocess
import sys
from pathlib import Path
import numpy as np

root=Path(__file__).resolve().parent
out=root/'out/native-score'
power=int(sys.argv[1]) if len(sys.argv)>1 else 2
source={2:'score.rt',4:'quartic.rt'}[power]
src=(root/source).read_text()
from algebra import check,lower
expr,_,_=lower(src)
if check(expr)!=check(('x.wrapping_add(y)'+'.wrapping_mul(x.wrapping_add(y))'*(power-1))):
    raise ValueError('benchmark controls require the supplied square workload')
# Rebuild before timing so results are always for this source.
subprocess.run([str(root/'compile.cmd'),source],cwd=root,check=True)
subprocess.run([str(root/'timer.cmd')],cwd=root,check=True)
measure=c.CDLL(str(out/'timer.dll')).measure
measure.argtypes=[c.c_void_p,c.c_void_p,c.c_void_p,c.c_size_t,c.c_uint,c.c_uint32]
measure.restype=c.c_double
compact="""
#[no_mangle]
pub unsafe extern "C" fn compact(a:*const u32,b:*const u32,n:usize)->u32 {
    let x=std::slice::from_raw_parts(a,n);
    let y=std::slice::from_raw_parts(b,n);
    x.iter().zip(y).fold(0u32,|s,(&a,&b)|{
        let aa=a*a;
        let bb=b*b;
        s+aa*aa+4*aa*a*b+6*aa*bb+4*a*b*bb+bb*bb
    })
}
""" if power==4 else ""
rust=src+compact+'''
#[no_mangle]
pub unsafe extern "C" fn original(a:*const u32,b:*const u32,n:usize)->u32 {
    let x=std::slice::from_raw_parts(a,n);
    let y=std::slice::from_raw_parts(b,n);
    x.iter().zip(y).fold(0u32,|s,(&a,&b)|s.wrapping_add(score(a,b)))
}

#[no_mangle]
pub unsafe extern "C" fn factored(a:*const u32,b:*const u32,n:usize)->u32 {
    let x=std::slice::from_raw_parts(a,n);
    let y=std::slice::from_raw_parts(b,n);
    x.iter().zip(y).fold(0u32,|s,(&a,&b)|{
        let z=a.wrapping_add(b);
        s.wrapping_add(z.wrapping_pow(POWER))
    })
}
'''
(out/'control.rs').write_text(rust.replace('POWER',str(power)))
subprocess.run('rustc control.rs --crate-type cdylib -C overflow-checks=no -C opt-level=3 -C target-cpu=native -o control.dll'.split(),cwd=out,check=True)
fns={}
controls=[('direct','score_sum','direct'),('optimized','score_sum','optimized'),
                     ('control','original','Rust'),('control','factored','Rust factored')]
if power==4: controls.append(('control','compact','Rust compact'))
for lib,sym,name in controls:
    fn=getattr(c.CDLL(str(out/(lib+'.dll'))),sym)
    fn.argtypes=[c.c_void_p,c.c_void_p,c.c_size_t]
    fn.restype=c.c_uint32
    fns[name]=fn

rng=np.random.default_rng(17)
x,y=rng.integers(0,2**32,(2,4194310),dtype=np.uint32)
x=x[1:]
y=y[2:]
x[:4]=[0,1,2**32-1,2**31]
y[:4]=[1,2**32-1,2**32-1,2**31]
a,b=x.ctypes.data,y.ctypes.data
def validate(n):
    expected=int(np.power(x[:n]+y[:n],power,dtype=np.uint32).sum(dtype=np.uint32))
    for name,fn in fns.items():
        value=fn(a,b,n)
        if value!=expected: raise ValueError((name,n,expected,value))
    return expected
for n in range(98): validate(n)
randomizer=random.Random(18)
for n,repeats in [(2048,4000),(65536,150),(4194307,2)]:
    expected=validate(n)
    print('length',n,'checksum',expected)
    # Each function sees the same warmed buffers. Batch to reduce timer overhead.
    cases=list(fns)
    times={k:[] for k in cases}
    for j in range(33):
        randomizer.shuffle(cases)
        for name in cases:
            elapsed=measure(fns[name],a,b,n,repeats,expected)
            if elapsed<0: raise ValueError(name)
            times[name].append(elapsed)
    for name in times:
        print(name,'us p25/50/75',np.round(np.percentile(times[name],[25,50,75]),4))
