"""Compile the checked Windows score subset to MASM, COFF and PE32+."""
import argparse
import ast
from pathlib import Path
import subprocess
from algebra import lower

OPS = {ast.Add: ('add', 'vpaddd'), ast.Sub: ('sub', 'vpsubd'), ast.Mult: ('imul', 'vpmulld')}
REGS = ['eax', 'r9d', 'r10d', 'r11d']

def plan(t):
    if isinstance(t, ast.Name) and t.id in ('x','y'):
        return (1, t.id)
    if not isinstance(t, ast.BinOp) or type(t.op) not in OPS:
        raise ValueError('invalid lowered expression')
    left, right = plan(t.left), plan(t.right)
    op = type(t.op)
    if left == right:
        return (left[0], op, left, right)
    # Schedule the larger subtree first. Keep subtraction ordered.
    if op != ast.Sub and left[0] < right[0]:
        left, right = right, left
    return (max(left[0], right[0]+1), op, left, right)

def code(node, vector, offset=0, index=0):
    reg = lambda i: f'ymm{i}' if vector else REGS[i]
    dst = reg(index)
    if len(node)==2:
        base = {'x':'rcx', 'y':'rdx'}[node[1]]
        load = 'vmovdqu' if vector else 'mov'
        width = 'YMMWORD PTR ' if vector else 'DWORD PTR '
        return [f'{load} {dst}, {width}[{base}+{offset}]']
    _, op, left, right = node
    lines = code(left, vector, offset, index)
    rhs = dst
    if vector and len(right)==2 and left!=right:
        base = {'x':'rcx', 'y':'rdx'}[right[1]]
        rhs = f'YMMWORD PTR [{base}+{offset}]'
    elif left != right:
        lines += code(right, vector, offset, index+1)
        rhs = reg(index+1)
    scalar, simd = OPS[op]
    lines.append(f'{simd} {dst}, {dst}, {rhs}' if vector else f'{scalar} {dst}, {rhs}')
    return lines

def emit(expression):
    tree = plan(ast.parse(expression, mode='eval').body)
    if tree[0] > 4:
        raise ValueError('expression requires more than four temporary registers')
    # RCX and RDX point to separate columns, R8 is the element count.
    # Leaf function. Only volatile registers, no stack frame.
    lines=['option casemap:none','.code','PUBLIC score_sum','score_sum PROC',
           'vpxor ymm4, ymm4, ymm4','vpxor ymm5, ymm5, ymm5',
           'cmp r8, 32','jb finish_vectors','ALIGN 16','batch:']
    if tree[0] <= 2:
        # Independent pairs can overlap loads and multiplies without using
        # nonvolatile registers. Interleave only independent instruction lists.
        for i in (0,2):
            a=code(tree,True,32*i,0)
            b=code(tree,True,32*(i+1),2)
            for u,v in zip(a,b,strict=True):
                lines.extend((u,v))
            lines += ['vpaddd ymm4, ymm4, ymm0','vpaddd ymm5, ymm5, ymm2']
    else:
        for i in range(4):
            acc=4+i%2
            lines += code(tree,True,32*i)
            lines.append(f'vpaddd ymm{acc}, ymm{acc}, ymm0')
    lines += ['add rcx, 128','add rdx, 128','sub r8, 32','cmp r8, 32','jae batch',
              'finish_vectors:', 'vpaddd ymm4, ymm4, ymm5',
              'vextracti128 xmm0, ymm4, 1','vpaddd xmm4, xmm4, xmm0',
              'vpshufd xmm0, xmm4, 04eh','vpaddd xmm4, xmm4, xmm0',
              'vpshufd xmm0, xmm4, 0b1h','vpaddd xmm4, xmm4, xmm0',
              'test r8,r8','jz done_sum','tail_loop:']
    lines += code(tree,False)
    lines += ['vmovd xmm0,eax','vpaddd xmm4,xmm4,xmm0','add rcx,4','add rdx,4',
              'dec r8','jnz tail_loop','done_sum:','vmovd eax,xmm4','vzeroupper',
              'ret','score_sum ENDP','END']
    return '\n'.join(lines)+'\n'

def compile_score(source, out):
    out.mkdir(exist_ok=True,parents=True)
    _,original,opt=lower(source.read_text(encoding='utf8'))
    print('Windows x64 AVX2:',opt,flush=True)
    def run(*cmd):
        subprocess.run(cmd,cwd=out,check=True)
    for name,expr in [('direct',original),('optimized',opt)]:
        (out/(name+'.asm')).write_text(emit(expr),encoding='ascii')
        run('ml64','/nologo','/c',name+'.asm')
        run('link','/nologo','/dll','/noentry','/export:score_sum','/out:'+name+'.dll',name+'.obj')
    run('cl','/nologo','/O2','/MT',str(Path(__file__).with_name('driver.c').resolve()),
        'optimized.obj','/Fe:score.exe')
    print((out/'score.exe').resolve())

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',nargs='?',type=Path,default=Path('score.rt'))
    parser.add_argument('--out',type=Path,default=Path('out/native-score'))
    opts=parser.parse_args()
    compile_score(opts.source,opts.out)
