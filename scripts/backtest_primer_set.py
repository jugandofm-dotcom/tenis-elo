"""Backtest del 1er set y partido en 2 sets frente a la probabilidad de partido. Uso: python3 scripts/backtest_primer_set.py"""
import gzip,csv,glob,collections
f=lambda v:float(v) if v not in ('',None) else None
M=collections.defaultdict(dict)
for fn in glob.glob('datos/cuotas/*_GB.csv.gz'):
    for x in csv.DictReader(gzip.open(fn,'rt')):
        k=(x['mercado'],x['ambito'],x['tipo_linea'],x['linea'],x['seleccion'])
        if x['mercado']=='HOME_AWAY' or (x['mercado']=='OVER_UNDER' and x['tipo_linea']=='SETS' and x['ambito']=='FULL_TIME' and x['linea'] in ('2.5','2')):
            M[x['match_id']][k]=(f(x['media_cierre']),f(x['max_cierre']),x['ganador'],x['fecha'],x['tour'])
R={}
for fn in glob.glob('datos/partidos/2026-*.csv'):
    for r in csv.DictReader(open(fn,encoding='utf-8')):R[r['match_id']]=r
rows=[]
for mid,d in M.items():
    r=R.get(mid)
    a=d.get(('HOME_AWAY','FULL_TIME','','','player1'));b=d.get(('HOME_AWAY','FULL_TIME','','','player2'))
    if not r or not a or not b or r['estado']!='completo' or not a[0] or not b[0]:continue
    g1=a[2]=='player1'
    sets=(r['resultado'] or '').split()
    if len(sets)<2:continue
    s1=sets[0].split('(')[0].split('-');w1=int(s1[0])>int(s1[1])  # desde el ganador
    p1_set1=w1 if g1 else (not w1)
    q=(1/a[0])/(1/a[0]+1/b[0])
    row=dict(fecha=a[3],tour=a[4],q=q,set1=p1_set1,tres=len(sets)>=3)
    c=d.get(('HOME_AWAY','FIRST_SET','','','player1'));e=d.get(('HOME_AWAY','FIRST_SET','','','player2'))
    if c and e and c[0] and e[0]:row.update(q1=(1/c[0])/(1/c[0]+1/e[0]),o1=c[1],o2=e[1],m1=c[0],m2=e[0])
    ov=d.get(('OVER_UNDER','FULL_TIME','SETS','2.5','over'));un=d.get(('OVER_UNDER','FULL_TIME','SETS','2.5','under'))
    if ov and un and ov[0] and un[0]:row.update(q3=(1/ov[0])/(1/ov[0]+1/un[0]),oo=ov[1],ou=un[1],mo=ov[0],mu=un[0])
    rows.append(row)
print(len(rows))
B=lambda q:min(9,int(q*10))
for clave,real in (('q1','set1'),('q3','tres')):
    S=[x for x in rows if clave in x]
    print('\n',clave,len(S))
    agg=collections.defaultdict(lambda:[0,0,0.])
    for x in S:
        a=agg[B(x['q'])];a[0]+=1;a[1]+=x[real];a[2]+=x[clave]
    for k in sorted(agg):a=agg[k];print(f" prob partido {k/10:.1f}-{(k+1)/10:.1f}: n={a[0]:5d} real {a[1]/a[0]:.3f} mercado {a[2]/a[0]:.3f} dif {100*(a[1]-a[2])/a[0]:+.1f}pp")
print()
def y(S,sel):
    n=g1=g2=0
    for x in S:
        r=sel(x)
        if not r:continue
        gana,om,ox=r
        if not om or not ox:continue
        n+=1;g1+=(om-1) if gana else -1;g2+=(ox-1) if gana else -1
    return n,(g1/n if n else 0),(g2/n if n else 0)
def fav_set1(lo,hi):
    def s(x):
        if 'q1' not in x:return None
        if lo<=x['q']<hi:return (x['set1'],x['m1'],x['o1'])
        if lo<=1-x['q']<hi:return (not x['set1'],x['m2'],x['o2'])
    return s
def dos_sets(lo):
    def s(x):
        if 'q3' not in x:return None
        if x['q']>=lo or x['q']<=1-lo:return (not x['tres'],x['mu'],x['ou'])
    return s
for nom,sel in [('1er set favorito 0.6-0.7',fav_set1(.6,.7)),('1er set favorito 0.7-0.8',fav_set1(.7,.8)),('1er set favorito 0.8-0.9',fav_set1(.8,.9)),('1er set favorito 0.9+',fav_set1(.9,1.01)),
                ('partido en 2 sets, fav>=0.75',dos_sets(.75)),('partido en 2 sets, fav>=0.85',dos_sets(.85)),('partido en 2 sets, fav>=0.9',dos_sets(.9))]:
    for t in (None,'atp','challenger-men','wta','challenger-women'):
        S=[x for x in rows if t in (None,x['tour'])];S1=[x for x in S if x['fecha']<'2026-06-25'];S2=[x for x in S if x['fecha']>='2026-06-25']
        n,a,b=y(S,sel);n1,_,b1=y(S1,sel);n2,_,b2=y(S2,sel)
        print(f"{nom:30s} {t or 'todos':16s} n={n:5d} yield media {a:+.1%} mejor {b:+.1%} | mitades mejor {b1:+.1%} ({n1}) / {b2:+.1%} ({n2})")
