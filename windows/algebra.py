"""Shared arithmetic frontend for the Windows experiment."""
import ast, functools, re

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
    m = re.fullmatch(r'\s*pub fn score\s*\(\s*x:\s*u32,\s*y:\s*u32\s*\)\s*->\s*u32\s*\{\s*([xy.a-z_()\s]+)\s*\}\s*',src)
    if not m: raise ValueError('unsupported score function')
    expr=re.sub(r'\s+(?=\.)','',m[1].strip())
    if not re.fullmatch(r'(?:x|y|[()]|\.wrapping_(?:add|sub|mul))+',expr):
        raise ValueError('unexpected token')
    if expr.count('.')>120: raise ValueError('expression too large')
    tree=ast.parse(expr,mode='eval').body
    poly=check(expr)
    # Check the selected replacement independently in the same ring.
    replacement=expr
    for candidate in candidates(poly,len(expr)):
        if check(candidate)==poly:
            replacement=candidate
            break
    def render(t):
        if isinstance(t,ast.Name): return t.id
        op={'wrapping_mul':'*','wrapping_add':'+','wrapping_sub':'-'}[t.func.attr]
        return '('+render(t.func.value)+op+render(t.args[0])+')'
    return expr,render(tree),render(ast.parse(replacement,mode='eval').body)


def candidates(poly, limit):
    '''Search products of x, y, x+y and x-y by exact polynomial division.
    Polynomial coefficients are residues modulo 2^32. The binomials are
    monic in x, so long division requires no coefficient inverses.
    '''
    if not poly:
        yield 'x.wrapping_sub(x)'
        return
    factors=[]
    p=poly.copy()
    for v in 'xy':
        while p and all(v in k for k in p):
            p={k.replace(v,'',1):c for k,c in p.items()}
            factors.append(v)
    for sign,op in ((1,'add'),(-1,'sub')):
        while p and any('x' in k for k in p):
            rem=p.copy()
            quotient={}
            # A newly introduced term can be absent from the input.
            for degree in sorted({len(k) for k in p}):
                for i in range(degree,0,-1):
                    key='x'*i+'y'*(degree-i)
                    c=rem.pop(key,0)
                    if not c: continue
                    q=key[1:]
                    quotient[q]=c
                    rem[q+'y']=(rem.get(q+'y',0)-sign*c)&mask
            if any(rem.values()): break
            factors.append(f'x.wrapping_{op}(y)')
            p=quotient
    if p!={'':1} or not factors: return
    # Group repeated factors into a balanced product for common subexpressions.
    def product(items):
        if len(items)==1: return items[0]
        mid=len(items)//2
        return f'{product(items[:mid])}.wrapping_mul({product(items[mid:])})'
    expr=product(factors)
    if len(expr)<limit: yield expr
