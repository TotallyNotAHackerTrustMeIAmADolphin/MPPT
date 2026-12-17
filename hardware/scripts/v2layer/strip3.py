import re, sys
t=open(sys.argv[1],encoding='utf-8').read()
out=[]; i=0; depth=0
# drop top-level copper items so the preview shows parts only
pat=re.compile(r'\n\t\((segment|via|arc|zone)\b')
while True:
    m=pat.search(t,i)
    if not m: out.append(t[i:]); break
    out.append(t[i:m.start()]); j=m.start()+2; d=0
    while True:
        c=t[j]
        if c=='"':
            j+=1
            while t[j]!='"': j+=2 if t[j]=='\\' else 1
        elif c=='(': d+=1
        elif c==')':
            d-=1
            if d==0: break
        j+=1
    i=j+1
open(sys.argv[2],'w',encoding='utf-8').write(''.join(out))
