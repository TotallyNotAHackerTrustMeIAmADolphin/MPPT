import re
def parse(t):
    st=[[]]
    for m in re.finditer(r'"(?:\\.|[^"\\])*"|\(|\)|[^\s()"]+',t):
        s=m[0]
        if s=='(': st.append([])
        elif s==')': x=st.pop(); st[-1].append(x)
        elif s[0]=='"': st[-1].append(re.sub(r'\\(.)',lambda m:'\n' if m[1]=='n' else m[1],s[1:-1]))
        else: st[-1].append(s)
    return st[0][0]
def kids(n,k): return [c for c in n[1:] if isinstance(c,list) and c and c[0]==k]
def val(n,k,d=''):
    c=kids(n,k); return c[0][1] if c and len(c[0])>1 else d
def netlist(path):
    r=parse(open(path,encoding='utf8').read())
    comps={}
    for c in kids(kids(r,'components')[0],'comp'):
        sp=kids(c,'sheetpath')[0]
        fields={f[1][1]:(f[2] if len(f)>2 else '') for fs in kids(c,'fields') for f in kids(fs,'field')}
        sheetfile=[p[2][1] for p in kids(c,'property') if p[1][1]=='Sheetfile']
        comps[val(c,'ref')]=dict(value=val(c,'value'),fp=val(c,'footprint'),path=val(sp,'tstamps')+val(c,'tstamps'),
            sheetname=val(sp,'names'),sheetfile=sheetfile[0] if sheetfile else '',fields=fields,
            flags={p[1][1] for p in kids(c,'property')})
    nets={val(n,'name'):[(val(x,'ref'),val(x,'pin'),val(x,'pinfunction'),val(x,'pintype')) for x in kids(n,'node')] for n in kids(kids(r,'nets')[0],'net')}
    return comps,nets
