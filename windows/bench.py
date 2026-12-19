"""Windows experimental Rattle u32 map/sum compiler. Run from this directory."""
import ast, ctypes as c, functools, re, subprocess, random, statistics, time
from pathlib import Path
import numpy as np

build = Path('out')
build.mkdir(exist_ok=True)
mask = 2**32-1

# Independent normal form in (Z/2^32 Z)[x,y]. Each key is a monomial.
@functools.lru_cache(maxsize=4096)
def check(expression):
    return normal(ast.parse(expression,mode='eval').body)

def normal(t):
    if isinstance(t, ast.Name) and t.id in ('x','y'):
        return {t.id:1}
    if not (isinstance(t,ast.Call) and isinstance(t.func,ast.Attribute)
            and len(t.args)==1 and not t.keywords):
        raise ValueError('expected x, y or a wrapping method')
    a,b = check(ast.unparse(t.func.value)),check(ast.unparse(t.args[0]))
    op = t.func.attr
    if op == 'wrapping_mul':
        terms = [(''.join(sorted(i+j)),u*v) for i,u in a.items() for j,v in b.items()]
    elif op in ('wrapping_add','wrapping_sub'):
        terms = list(a.items())+[(i,v if op=='wrapping_add' else -v) for i,v in b.items()]
    else:
        raise ValueError(op)
    out = {}
    for k,v in terms:
        out[k] = (out.get(k,0)+v)&mask
    return {k:v for k,v in out.items() if v}

def lower(src):
    m = re.fullmatch(r'\s*pub fn score\s*\(\s*x:\s*u32,\s*y:\s*u32\s*\)\s*->\s*u32\s*\{\s*([xy.a-z_()]+)\s*\}\s*',src)
    if not m: raise ValueError('unsupported score function')
    expr=m[1]
    tree=ast.parse(expr,mode='eval').body
    poly=check(expr)
    # Check the selected replacement independently in the same ring.
    replacement=expr
    for op in ('add','sub'):
        term=f'x.wrapping_{op}(y)'
        candidate=f'{term}.wrapping_mul({term})'
        if check(candidate)==poly:
            replacement=candidate
            break
    def render(t):
        if isinstance(t,ast.Name): return t.id
        op={'wrapping_mul':'*','wrapping_add':'+','wrapping_sub':'-'}[t.func.attr]
        return '('+render(t.func.value)+op+render(t.args[0])+')'
    return expr,render(tree),render(ast.parse(replacement,mode='eval').body)

src=Path('score.rt').read_text()
expr,plain,opt=lower(src)
print('lowered',opt)
print('initial checks',check.cache_info())
# Simulate an edit to the enclosing expression. Unchanged child proofs survive.
lower(src.replace(expr,expr+'.wrapping_add(y)'))
print('after edit',check.cache_info())
rust=src+'''
#[no_mangle]
pub unsafe extern "C" fn run(p:*const u32,n:usize,packed:bool,threads:usize,mode:u32)->u32 {
    let data=std::slice::from_raw_parts(p,if packed {2*n} else {8*n});
    fn work<const PACK:bool,const MODE:u32>(d:&[u32],n:usize,lo:usize,hi:usize)->u32 {
        let mut sum=0u32;
        for i in lo..hi {
            let (x,y)=if PACK {(d[i],d[n+i])} else {(d[i*8],d[i*8+1])};
            sum=sum.wrapping_add(match MODE {
                0=>score(x,y), 1=>OPT, 2=>PLAIN, _=>{let a=x+y; a*a}
            });
        }
        sum
    }
    let chunk=|i:usize| {
        let a=n*i/threads;
        let b=n*(i+1)/threads;
        match (packed,mode) {
            (true,0)=>work::<true,0>(data,n,a,b),
            (true,1)=>work::<true,1>(data,n,a,b),
            (true,_)=>work::<true,2>(data,n,a,b),
            (false,0)=>work::<false,0>(data,n,a,b),
            (false,1)=>work::<false,1>(data,n,a,b),
            _=>work::<false,2>(data,n,a,b)
        }
    };
    if threads==1 {return chunk(0)}
    std::thread::scope(|s| {
        let jobs:Vec<_>=(1..threads).map(|i|s.spawn(move ||chunk(i))).collect();
        jobs.into_iter().fold(chunk(0),|a,j|a.wrapping_add(j.join().unwrap()))
    })
}
'''.replace('OPT',opt).replace('PLAIN',plain)
(build/'cpu.rs').write_text(rust)
subprocess.run('rustc out/cpu.rs --crate-type cdylib -O -C target-cpu=native -C overflow-checks=no -A unused_parens -o out/cpu.dll'.split(),check=True)
run=c.CDLL(str((build/'cpu.dll').resolve())).run
run.argtypes=[c.c_void_p,c.c_size_t,c.c_bool,c.c_size_t,c.c_uint]
run.restype=c.c_uint
cuda=Path('reduce.cu.in').read_text().replace('EXPR',opt.replace('u32','u'))
(build/'reduce.cu').write_text(cuda)
subprocess.run('nvcc -O3 -arch=native -shared -cudart static reduce.cu -o gpu.dll'.split(),cwd=build,check=True)
gpu=c.CDLL(str((build/'gpu.dll').resolve())).gpu
gpu.argtypes=[c.c_void_p,c.c_uint,c.c_bool]
gpu.restype=c.c_longlong

rng=np.random.default_rng(17)
N=4194307
data=rng.integers(0,2**32,(N,8),dtype=np.uint32)
data[:3,:2]=[[0,0],[mask,mask],[mask,1]]
def pack():
    return data[:,:2].T.copy()
packed=pack()
def measure(fn,expected=None,reps=7):
    samples=[]
    for i in range(reps+1):
        start=time.perf_counter_ns()
        value=fn()
        elapsed=(time.perf_counter_ns()-start)/1e6
        if expected is not None and expected!=value:
            raise RuntimeError((expected,value))
        if i: samples.append(elapsed)
    return statistics.median(samples)
packing=measure(pack)
ref=run(data.ctypes.data,N,False,1,0)
print('N',N,'checksum',ref,'pack ms',packing)
# Include a hand-factored control only for this exact polynomial.
control=check(expr)=={'xx':1,'xy':2,'yy':1}
def cpu(layout,threads,mode):
    return run((packed if layout else data).ctypes.data,N,layout,threads,mode)
# Sequential model-based search. Fit log latency with feature interactions.
pool=[(p,t,m) for p in (0,1) for t in (1,2,4,8,12,16) for m in (0,1)]
def features(k):
    p,t,m=k
    z=np.log2(t)
    return np.array([1,p,m,z,z*z,p*z,m*z,p*m,p*z*z,m*z*z])
scores={}
seeds=[(p,t,m) for p in (0,1) for t in (1,8) for m in (0,1)]
for step in range(16):
    if step<len(seeds): k=seeds[step]
    else:
        X=np.stack(list(map(features,scores)))
        cov=np.linalg.inv(X.T@X+0.05*np.eye(X.shape[1]))
        w=cov@X.T@np.log(list(scores.values()))
        def cost(k):
            a=features(k)
            return a@w-0.35*np.sqrt(a@cov@a)
        k=min((v for v in pool if v not in scores),key=cost)
    scores[k]=measure(lambda:cpu(*k),ref,3)
print('search ms',scores)
best=min(scores,key=scores.get)
p,t,_=best
print('selected layout,threads,mode',best)
# Paired randomized comparison with the same memory and thread policy.
cases={'rust records':(0,1,0),'rewrite records':(0,1,1),'rust packed':(1,1,0),'rewrite packed':(1,1,1),
       'rust matched':(p,t,0),'rewrite matched':(p,t,1),'rust operators matched':(p,t,2)}
if control:
    cases['rust hand matched']=(p,t,3)
    cases['rust hand packed']=(1,1,3)
samples={k:[] for k in cases}
order=list(cases)
shuffle=random.Random(18)
for i in range(21):
    shuffle.shuffle(order)
    for name in order:
        samples[name].append(measure(lambda:cpu(*cases[name]),ref,1))
for name,vals in samples.items():
    print(name,'ms p25/median/p75',np.percentile(vals,[25,50,75]))
for count in (1,32,1024):
    choice=min(scores,key=lambda k:scores[k]+packing*k[0]/count)
    print('CPU policy for',count,'uses',choice)
for upload in (True,False):
    print('GPU upload',upload,'ms',measure(lambda:gpu(packed.ctypes.data,N,upload),ref,15))

