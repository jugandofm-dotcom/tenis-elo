"""Backtest de mercados derivados (1er set, sets, hándicap y totales) según lo favorito que es cada partido. Uso: python3 scripts/backtest_derivados.py"""
import gzip,csv,glob,collections,re
f=lambda v:float(v) if v not in ('',None) else None
M=collections.defaultdict(dict);INFO={}
for fn in glob.glob('datos/cuotas/*_GB.csv.gz'):
    for x in csv.DictReader(gzip.open(fn,'rt')):
        M[x['match_id']][(x['mercado'],x['ambito'],x['tipo_linea'],x['linea'],x['seleccion'])]=(f(x['media_cierre']),f(x['max_cierre']))
        INFO[x['match_id']]=(x['ganador'],x['fecha'],x['tour'])
R={}
for fn in glob.glob('datos/partidos/2026-*.csv'):
    for r in csv.DictReader(open(fn,encoding='utf-8')):R[r['match_id']]=r
def sets_p1(r,g1):
    out=[]
    for s in (r['resultado'] or '').split():
        m=re.match(r'(\d+)-(\d+)',s)
        if m:
            a,b=int(m.group(1)),int(m.group(2));out.append((a,b) if g1 else (b,a))
    return out
OBS=collections.defaultdict(list)  # mercado -> (fecha,tour,qbucket(favorito),gana,media,max,fair)
for mid,d in M.items():
    r=R.get(mid);a=d.get(('HOME_AWAY','FULL_TIME','','','player1'));b=d.get(('HOME_AWAY','FULL_TIME','','','player2'))
    if not r or not a or not b or r['estado']!='completo' or not a[0] or not b[0]:continue
    gan,fecha,tour=INFO[mid];g1=gan=='player1';S=sets_p1(r,g1)
    if len(S)<2:continue
    q=(1/a[0])/(1/a[0]+1/b[0]);fav1=q>=.5;qf=max(q,1-q)
    tot=sum(x+y for x,y in S);set1=S[0][0]+S[0][1]
    gd=sum(x-y for x,y in S)  # juegos p1 - p2
    CAND=collections.defaultdict(list)
    def add(nombre,k1,k2,res1):  # res1: resultado de la seleccion k1 (1 gana,0 pierde,0.5 nulo)
        o1,o2=d.get(k1),d.get(k2)
        if not o1 or not o2 or not o1[0] or not o2[0]:return
        fair1=(1/o1[0])/(1/o1[0]+1/o2[0])
        CAND[nombre].append((abs(fair1-.5),(fecha,tour,qf,res1,o1[0],o1[1],fair1),(fecha,tour,qf,1-res1 if res1!=0.5 else 0.5,o2[0],o2[1],1-fair1)))
    # totales de juegos del partido y 1er set: seleccion over; con etiqueta de si el partido es desigualado
    for (mk,amb,tl,ln,sel) in list(d):
        if mk=='OVER_UNDER' and tl=='GAMES' and sel=='over':
            L=float(ln);val=tot if amb=='FULL_TIME' else set1
            res=1 if val>L else 0 if val<L else 0.5
            add(f"{'total partido' if amb=='FULL_TIME' else 'total 1er set'} MÁS",(mk,amb,tl,ln,'over'),(mk,amb,tl,ln,'under'),res)
        if mk=='ASIAN_HANDICAP' and amb=='FULL_TIME' and tl=='GAMES' and sel=='player1':
            L=float(ln);v=gd+L;res=1 if v>0 else 0 if v<0 else 0.5
            # orientar al favorito
            k1,k2=(mk,amb,tl,ln,'player1'),(mk,amb,tl,str(-L) if -L!=0 else ln,'player2')
            if k2 not in d:
                k2=(mk,amb,tl,f"{-L:g}",'player2')
            if fav1:add('hcp juegos FAVORITO',k1,k2,res)
            else:add('hcp juegos FAVORITO',k2,k1,1-res if res!=0.5 else 0.5)
        if mk=='ASIAN_HANDICAP' and amb=='FULL_TIME' and tl=='SETS' and sel=='player1':
            L=float(ln);sd=sum(1 if x>y else -1 for x,y in S);v=sd+L;res=1 if v>0 else 0 if v<0 else 0.5
            k2=(mk,amb,tl,f"{-L:g}",'player2')
            if k2 not in d:continue
            k1=(mk,amb,tl,ln,'player1')
            if fav1:add(f'hcp sets FAVORITO {L:+g}',k1,k2,res)
            else:add(f'hcp sets FAVORITO {-L:+g}',k2,k1,1-res if res!=0.5 else 0.5)
    for nombre,c in CAND.items():
        _,o1,o2=min(c,key=lambda z:z[0]) if not nombre.startswith('hcp sets') else c[0]
        suf=('FAV/MÁS','DÉBIL/MENOS')
        OBS[nombre+' · '+suf[0]].append(o1);OBS[nombre+' · '+suf[1]].append(o2)
def _x():pass
def show(nombre,filt=lambda o:True):
    L=[o for o in OBS[nombre] if filt(o)]
    bk=collections.defaultdict(list)
    for o in L:bk[min(9,int(o[2]*10))].append(o)
    print('\n==',nombre,len(L))
    for k in sorted(bk):
        S=bk[k];n=len(S)
        if n<200:continue
        real=sum(o[3] for o in S)/n;fair=sum(o[6] for o in S)/n
        ym=sum((o[4]-1)*o[3]-(1-o[3]) if o[3]!=0.5 else 0 for o in S)/n;yx=sum(((o[5] or o[4])-1)*o[3]-(1-o[3]) if o[3]!=0.5 else 0 for o in S)/n
        h1=[o for o in S if o[0]<'2026-06-25'];h2=[o for o in S if o[0]>='2026-06-25']
        yy=lambda T:sum(((o[5] or o[4])-1)*o[3]-(1-o[3]) if o[3]!=0.5 else 0 for o in T)/max(1,len(T))
        print(f"  fav {k/10:.1f}-{(k+1)/10:.1f} n={n:5d} real {real:.3f} justo {fair:.3f} ({100*(real-fair):+.1f}pp) yield media {ym:+.1%} mejor {yx:+.1%} | mitades {yy(h1):+.1%}/{yy(h2):+.1%}")
for k in sorted(OBS):
    if k.startswith('hcp sets') and len(OBS[k])<1000:continue
    show(k)
