/* Tennis Tipping (MensTennisForums y TennisForum): del orden de juego a los picks.
   Ganador: el favorito de las cuotas; si no hay, el del nivel (Elo) en esa pista.
   Marcadores: 21.810 partidos de dic-2025 a dic-2026 a 3 sets y 1.025 a 5. El 2-0 (3-0) del favorito sale más que el 2-1 en todos los tramos, también al 50%.
   Pero las normas de los dos foros desempatan por: ganadores > sets acertados > sets dados al ganador (fallar con 2-1 vale más que fallar con 2-0) > marcador.
   Simulado contra 8 tipos de rival (analisis/tipping.py): lo mejor de media es 2-1 en el más igualado si no llega al 70%, otro 2-1 en el segundo si no llega al 60% y 2-0 en el resto. */
const Tip=(()=>{
const norm=t=>String(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ø/gi,'o').replace(/ł/gi,'l').replace(/đ/gi,'d').replace(/ß/g,'ss').toLowerCase().replace(/[-'’.]/g,' ').replace(/\s+/g,' ').trim();
const COD=/[\s\-–—:(\[]*\b(PTS|PTB|TB|SR)\s*(\d*)\s*([a-z]?)\b[)\]]*\s*$/i;
const limpia=s=>s.replace(/\[[^\]]*\]|\([^)]*\)/g,' ').replace(/^.*\b(?:court|pista|arena|stadium)\b[^:\d]*\d*\s*:\s*/i,'').replace(/^\s*(?:not before|nb|no antes de)?\s*\d{1,2}[:.h]\d{2}\s*(?:am|pm)?\s*[-–:]?/i,' ').replace(/^\s*(?:\d{1,2}[.)]|[•*·\-–]+)\s+/,' ').replace(/[,;:*_]+/g,' ').replace(/\s+/g,' ').trim();
function lee(txt){const L=txt.replace(/\r/g,'').replace(/\u00a0/g,' ').split('\n').map(x=>x.trim()).filter(Boolean),J=[],out=[],raras=[];let dob=0;
 for(let i=0;i<L.length;i++){if(/^(vs?\.?|def\.?)$/i.test(L[i])&&J.length&&L[i+1]){J[J.length-1]+=' vs '+L[++i];continue}
  if(/^[\s\-–(]*(PTS|PTB|TB|SR)\s*\d*\s*[a-z]?\)?$/i.test(L[i])&&J.length&&/\svs?\.?\s/i.test(J[J.length-1])){J[J.length-1]+=' '+L[i];continue}J.push(L[i])}
 for(let l of J){const c=l.match(COD),cod=c?c[1].toUpperCase()==='SR'?'SR':'PTS':'',n=c?+c[2]||0:0;if(c)l=l.slice(0,c.index);
  let p=l.split(/\s+(?:vs?\.?|def\.?)\s+/i);if(p.length!==2&&cod)p=l.split(/\s+[-–—]\s+/);if(p.length!==2){if(cod&&!/=/.test(l))raras.push(l);continue}const a=limpia(p[0]),b=limpia(p[1]);if(!/[a-zà-ÿ]/i.test(a)||!/[a-zà-ÿ]/i.test(b))continue;
  if(/\/|&/.test(a)||/\/|&/.test(b)){dob++;continue}out.push({a,b,cod,n})}
 return {P:out,dob,raras}}
// «Grabher J.» → apellido y primera inicial
const parte=n=>{const t=String(n).trim().split(/\s+/),k=[];while(t.length>1&&/^[^\s.]{1,3}\.$/.test(t[t.length-1]))k.unshift(t.pop());return {ape:t.join(' '),ini:norm(k[0]||'')[0]||''}};
// ¿el texto del orden de juego es este jugador? 0 no, 1 apellido, 2 apellido e inicial
function es(txt,nom){const T=norm(txt).split(' '),{ape,ini}=parte(nom),A=norm(ape).split(' ');
 for(let i=0;i+A.length<=T.length;i++)if(A.every((x,k)=>T[i+k]===x)){const R=[...T.slice(0,i),...T.slice(i+A.length)];if(!R.length)return 1;return !ini||R.some(x=>x[0]===ini)?2:0}
 return 0}
function apellido(txt,nom){const t=txt.split(' '),M=t.filter(x=>x.length>1&&/[A-ZÀ-Ý]/.test(x)&&x===x.toUpperCase()&&!/\.$/.test(x));const may=M.length&&M.length<t.length?M.join(' '):'',ap=nom?parte(nom).ape.toUpperCase():'';if(may)return ap&&norm(ap).endsWith(' '+norm(may))?ap:may;
 if(ap)return ap;return (t.length===1||M.length===t.length&&t.length<3?t[t.length-1]:t.slice(1).join(' ')).toUpperCase()}
const part=(s,n)=>n===3?s*s*(3-2*s):s**3*(10-15*s+6*s*s),set=(p,n)=>{let a=0,b=1;for(let i=0;i<50;i++){const m=(a+b)/2;part(m,n)<p?a=m:b=m}return (a+b)/2};
const SL=/australian open|french open|roland|wimbledon|us open/i;
function busca(x,M,I,sup){let mej=null;for(const [m,p] of Object.entries(M)){for(const v of [0,1]){const r=v?[p.b[1],p.a[1]]:[p.a[1],p.b[1]],s=es(x.a,r[0]),t=es(x.b,r[1]);if(s&&t&&(!mej||s+t>mej.s))mej={s:s+t,m,p,v,r}}}
 if(mej){const g=mej.p.o.reduce((o,z)=>(o[z[0]]=o[z[0]]||z[2],o),{}),q=g.g0/(g.g0+g.g1);if(q>0)return {q:mej.v?1-q:q,de:'cuotas',na:mej.r[0],nb:mej.r[1],c:mej.p.c,t:mej.p.t,cinco:mej.p.c==='ATP'&&SL.test(mej.p.t)&&!/qual|previa/i.test(mej.p.t)}}
 const C=t=>I.map(j=>[es(t,j[1]),j]).filter(z=>z[0]),A=C(x.a),B=C(x.b);let w=null;
 for(const [s,a] of A)for(const [t,b] of B)if(a[3]===b[3]&&a[0]!==b[0]){const k=(s+t)*1e5+a[4]+b[4];if(!w||k>w.k)w={k,a,b}}
 return w?{q:1/(1+10**((w.b[sup]-w.a[sup])/400)),de:'nivel',na:w.a[1],nb:w.b[1],c:w.a[3]==='mujeres'?'WTA':'ATP',pocos:!!(w.a[15]||w.b[15])}:null}
// marcador más corriente cuando gana el favorito, según su probabilidad
function juegos(q,c,n,s3){const f=/WTA|W\d|muj/i.test(c);if(n===5)return s3?'63 46 64 63':q<.8?'63 64 64':q<.9?'63 62 64':'62 63 62';if(s3)return q<.75?'64 36 63':'64 36 62';
 return f?(q<.6?'63 64':q<.75?'63 63':q<.86?'62 63':q<.93?'62 62':'62 61'):(q<.78?'63 64':q<.86?'64 62':q<.93?'62 62':'61 62')}
return {norm,lee,es,parte,apellido,busca,juegos,part,set}})();
if(typeof module!=='undefined')module.exports=Tip;
if(typeof document!=='undefined'&&document.getElementById('m'))(()=>{
const M=document.getElementById('m'),K='tipping',esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let HORA=false,G={foro:'mtf',txt:'',sup:10,cinco:'auto',ar:'a',tor:'',dia:'1'},P={M:{}},I=[],R=null,falla='';try{G={...G,...JSON.parse(localStorage.getItem(K)||'{}')}}catch(e){}
const graba=()=>{try{localStorage.setItem(K,JSON.stringify(G))}catch(e){}};
const vivos=()=>Object.values(P.M).filter(p=>Date.parse(p.ini)>Date.now()).sort((a,b)=>a.ini<b.ini?-1:1);
const clave=p=>p.t+' ('+p.c+'), '+p.hora.slice(0,5);
const seg=(k,o)=>`<div class="sg" role="group">${o.map(([v,t])=>`<button type="button" data-k="${k}" data-v="${v}" class="${String(G[k])===String(v)?'on':''}" aria-pressed="${String(G[k])===String(v)}">${t}</button>`).join('')}</div>`;
function calcula(){const {P:L,dob,raras}=Tip.lee(G.txt),hay=L.some(x=>x.cod);
 R={dob,raras,hay,L:L.map(x=>{const r=Tip.busca(x,P.M,I,+G.sup),y={...x,r,cod:hay?x.cod:'SR',A:Tip.apellido(x.a,r&&r.na),B:Tip.apellido(x.b,r&&r.nb)};y.g=r?(r.q>=.5?0:1):null;return y})};
 const t=R.L.find(x=>x.r&&x.r.t);if(t)G.tor=t.r.t;const cin=G.cinco==='5'||G.cinco==='auto'&&R.L.some(x=>x.r&&x.r.cinco);
 const ap={};for(const x of R.L)for(const [z,tx] of [['A',x.a],['B',x.b]])(ap[x[z]]=ap[x[z]]||new Set()).add(Tip.norm(tx));
 for(const x of R.L){x.n=cin?5:3;for(const z of ['A','B'])if(ap[x[z]].size>1){const i=(x[z==='A'?'a':'b'].trim()[0]||'').toUpperCase();x[z]=i+'. '+x[z]}}reparte();graba()}
// 2-1 en los más igualados; a 5 sets, por debajo del 60% el 3-1 sale tanto como el 3-0 y desempata mejor
function reparte(){const f=x=>Math.max(x.r.q,1-x.r.q),C=R.L.filter(x=>x.r&&f(x)<.7).sort((a,b)=>f(a)-f(b));for(const x of R.L){const i=C.indexOf(x);x.s3=i>=0&&G.ar!=='0'&&(G.ar==='a'?i===0||f(x)<.6&&(i===1||x.n===5):i<+G.ar);pon(x)}}
const cod=x=>x.cod||(G.foro==='tf'?'SR':'');
// probabilidad de que gane el elegido y marcador de partida
function pon(x){const q=x.r?(x.g?1-x.r.q:x.r.q):.5,f=Math.max(q,.5),s3=!!x.s3;x.sr=x.n===5?(s3?'31':'30'):(s3?'21':'20');x.pts=Tip.juegos(f,x.r?x.r.c:'ATP',x.n,s3)}
const linea=x=>{if(x.g==null)return `${x.A} / ${x.B} ???`;const w=x.g?x.B:x.A;return w+(cod(x)==='SR'?' '+(G.foro==='tf'?x.sr[0]+'-'+x.sr[1]:x.sr):cod(x)==='PTS'?' '+x.pts:'')};
const texto=()=>R.L.map(linea).join('\n'),titulo=()=>`TT: ${G.tor||'Torneo'}, day ${G.dia||'1'}`;
function salida(){const o=document.getElementById('sal');if(o){o.textContent=texto();document.getElementById('tit').textContent=titulo()}}
function partido(x,i){const q=x.r?x.r.q:null,pc=v=>Math.round(v*100)+'%',ig=q!=null&&Math.max(q,1-q)<.55;
 return `<div class="p"><div class="vs">${[['A',0],['B',1]].map(([z,l])=>`<button type="button" data-i="${i}" data-g="${l}" class="${x.g===l?'on':''}" aria-pressed="${x.g===l}">${esc(x[z])}<small>${q==null?'sin datos':pc(l?1-q:q)}</small></button>`).join('')}</div>
 <div class="pie"><span>${q==null?'No lo encuentro: elige tú':ig?'<span class="ig">Muy igualado</span>':x.r.de==='cuotas'?'Según las cuotas':'Según su nivel'+(x.r.pocos?', con pocos partidos':'')}${ig&&x.r.de!=='cuotas'?' según su nivel':''}</span>${cod(x)==='SR'?`<select data-sr="${i}" aria-label="Sets">${(x.n===5?['30','31','32']:['20','21']).map(s=>`<option value="${s}"${s===x.sr?' selected':''}>${s[0]}-${s[1]}</option>`).join('')}</select>`:cod(x)==='PTS'?`<input data-pt="${i}" value="${esc(x.pts)}" aria-label="Marcador" autocomplete="off">`:'<span>Solo ganador</span>'}</div></div>`}
function pinta(){const V=vivos(),T={};for(const p of V){const k=clave(p);T[k]=(T[k]||0)+1}
 M.innerHTML=`<div class="f"><label>Foro</label>${seg('foro',[['mtf',"Men's Tennis Forums"],['tf','TennisForum']])}<label>Orden de juego<textarea id="tx" placeholder="Carlos ALCARAZ vs Arthur FILS - PTS1&#10;Alex DE MINAUR vs Tommy PAUL SR1" spellcheck="false">${esc(G.txt)}</textarea></label>
 <div class="d2"><label>Pista<select data-s="sup">${[[10,'Dura'],[11,'Tierra'],[12,'Hierba']].map(([v,t])=>`<option value="${v}"${+G.sup===v?' selected':''}>${t}</option>`).join('')}</select></label><label>Al mejor de<select data-s="cinco">${[['auto','Automático'],['3','3 sets'],['5','5 sets']].map(([v,t])=>`<option value="${v}"${G.cinco===v?' selected':''}>${t}</option>`).join('')}</select></label></div>
 <button type="button" class="b1" data-ya>Dame los picks</button>${Object.keys(T).length?`<label style="margin-top:14px">O parte de un torneo, ordenado por hora<select data-t><option value="">Elegir torneo</option>${Object.entries(T).map(([t,n])=>`<option value="${esc(t)}">${esc(t)}: ${n} ${n===1?'partido':'partidos'}</option>`).join('')}</select></label>`:''}</div>
 ${falla?`<div class="av" role="status">${falla}</div>`:''}<div id="r"></div>
 <h2>Cómo elige</h2><div class="f"><p><b>Ganador:</b> el favorito de las cuotas. Si aún no las tenemos, el que tiene más nivel en esa pista.</p><p><b>Sets:</b> 2-0, que es lo que más sale, menos en el partido más igualado (si no llega al 70%) y en el segundo (si no llega al 60%). Ahí pone 2-1: si empatas a ganadores y a sets acertados, pasa quien haya dado más sets al ganador en los partidos que falló.</p><p><b>Marcador:</b> uno de los más corrientes cuando gana un favorito así.</p><p>Se lee la marca de cada partido: con <b>SR</b> pone los sets, con <b>PTS</b> o <b>TB</b> el marcador. Sin marca pone solo el ganador o, en TennisForum, los sets. Si ningún partido lleva marca, pone los sets en todos.</p><p>Repasa siempre las instrucciones del hilo: cada organizador puede pedir algo distinto.</p></div>`;res()}
function res(){const e=document.getElementById('r');if(!R){e.innerHTML='';return}if(!R.L.length){e.innerHTML='<div class="av" role="status">No veo ningún partido. Cada uno tiene que llevar «vs» o «v» entre los dos nombres.</div>';return}
 const sin=R.L.filter(x=>!x.r).length,niv=R.L.filter(x=>x.r&&x.r.de==='nivel').length,C=R.L.filter(x=>x.r),es=C.reduce((a,x)=>a+Math.max(x.r.q,1-x.r.q),0);
 e.innerHTML=`${sin?`<div class="av">${sin===1?'Hay 1 partido':'Hay '+sin+' partidos'} sin datos. Toca quién crees que gana.</div>`:''}${HORA?'<div class="av"><b>Este orden es por hora, no el del foro.</b> Los foros piden los picks en el orden de su lista: pégala arriba y lo respeto.</div>':''}${R.raras.length?`<div class="av"><b>No he entendido ${R.raras.length===1?'esta línea':'estas líneas'}:</b><br>${R.raras.map(esc).join('<br>')}</div>`:''}<h2>Para copiar</h2><div class="f"><label>Mensaje</label><pre id="sal"></pre><button type="button" class="b1" data-co="sal">Copiar los picks</button><div class="d2"><label>Torneo<input id="to" value="${esc(G.tor)}" autocomplete="off"></label><label>Día<input id="di" inputmode="numeric" value="${esc(G.dia)}"></label></div><label style="margin-top:12px">Título del mensaje privado</label><pre id="tit"></pre><button type="button" class="li" data-co="tit">Copiar el título</button></div>
 <h2>Partido a partido</h2><div class="f"><label>Cuántos 2-1, en los más igualados</label>${seg('ar',[['a','Automático'],['0','0'],['1','1'],['2','2'],['3','3']])}${R.L.some(x=>x.s3)?'':G.ar==='0'?'':'<p style="font-size:14px;margin:0 0 10px">Hoy ninguno: todos tienen un favorito del 70% o más, y ahí el 2-0 es mejor.</p>'}<p style="font-size:14px;color:var(--sub);margin:0 0 14px">Lo normal es acertar unos ${Math.round(es)} de ${C.length}.${niv?` ${niv} ${niv===1?'va':'van'} por nivel, sin cuotas.`:''}${R.dob?` Me he saltado ${R.dob} de dobles.`:''}${R.hay?'':' No había marcas SR ni PTS: pongo los sets en todos.'}</p>${R.L.map(partido).join('')}</div>`;salida()}
M.addEventListener('input',e=>{const t=e.target;if(t.id==='tx'){HORA=false;G.txt=t.value;graba()}else if(t.id==='to'){G.tor=t.value;salida();graba()}else if(t.id==='di'){G.dia=t.value;salida();graba()}else if('pt' in t.dataset){R.L[+t.dataset.pt].pts=t.value.trim();salida()}});
M.addEventListener('change',e=>{const d=e.target.dataset;if('sr' in d){R.L[+d.sr].sr=e.target.value;salida()}else if(d.s){G[d.s]=e.target.value;graba();if(R){calcula();res()}}else if('t' in d&&e.target.value){const v=e.target.value;G.txt=vivos().filter(p=>clave(p)===v).map(p=>p.a[1]+' vs '+p.b[1]).join('\n');G.dia='1';HORA=true;calcula();pinta()}});
M.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b)return;const d=b.dataset;
 if('ya' in d){calcula();res();document.getElementById('r').scrollIntoView({behavior:'smooth',block:'start'})}
 else if(d.k){G[d.k]=d.v;graba();b.parentNode.querySelectorAll('button').forEach(x=>{const o=x===b;x.classList.toggle('on',o);x.setAttribute('aria-pressed',o)});if(R){if(d.k==='ar')reparte();const y=scrollY;res();scrollTo(0,y)}}
 else if('g' in d){const x=R.L[+d.i];x.g=+d.g;pon(x);const y=scrollY;res();scrollTo(0,y)}
 else if(d.co){const t=document.getElementById(d.co).textContent,o=b.textContent;try{if(window.AndroidBridge&&AndroidBridge.copy){if(AndroidBridge.copy(t)!=='ok')throw 0}else await navigator.clipboard.writeText(t);b.textContent='Copiado'}catch(z){b.textContent='No se pudo: mantén pulsado el texto'}setTimeout(()=>b.textContent=o,1800)}});
const J=u=>fetch(u+'?'+Date.now()).then(r=>r.ok?r.json():null).catch(()=>null);
Promise.all([J('datos/precios.json'),J('jugadores/indice.json')]).then(([p,i])=>{P=p&&p.M?p:{M:{}};I=(i||{}).jugadores||[];if(!p||!i)falla='No se han cargado todos los datos. Comprueba la conexión y vuelve a entrar.';if(G.txt)calcula();pinta()});
})();
