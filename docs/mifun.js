/* Fun a medida: le dices cómo la quieres (con palabras o con los botones) y monta la combinada con las opciones que tienen los números a favor.
   Los datos salen de scripts/fun.py (fondo). Todo se calcula en el móvil: no usa Claude ni gasta nada. */
const MiFun=(()=>{
const norm=t=>String(t||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[-'’]/g,' ').replace(/\s+/g,' ').trim();
const FAM={ganador:'Ganador',set1:'Primer set',hcp:'Hándicap',tot:'Total de juegos',s25:'Dos sets'},CIR=['ATP','WTA','Challenger','WTA 125'];
const BASE={min:3,max:5,n:0,casa:'',cir:[],fam:[],hora:'',dia:'',con:[],sin:[]};
const ape=n=>norm(n).replace(/( [a-z]{1,3}\.?)+$/,'');
// de una frase a los ajustes. Devuelve {f, no}: lo que ha cambiado y lo que no ha entendido
function entiende(txt,Ju,casas){let t=' '+norm(String(txt).replace(/(\d)\s*[-–]\s*(\d)/g,'$1 a $2')).replace(/(\d),(\d)/g,'$1.$2').replace(/[,;!?¿¡]/g,' ').replace(/€/g,' euros ').replace(/\s+/g,' ')+' ';const f={};
 const NU={un:1,una:1,dos:2,tres:3,cuatro:4,cinco:5,seis:6},q=(re,fn)=>{let hay=false;t=t.replace(re,(...m)=>{const r=fn(...m);if(r===false)return m[0];hay=true;return ' '});return hay};
 q(/ \d+(?:\.\d+)? euros? /g,()=>{});
 // jugadores: «con Swiatek», «sin Medvedev»
 for(const j of [...Ju].sort((a,b)=>b.a.length-a.a.length)){if(j.a.length<2)continue;const i=t.indexOf(' '+j.a+' ');if(i<0)continue;const antes=t.slice(0,i+1),s=antes.match(/ (sin|quita|quitar|menos|no metas|no pongas|excepto|nada de)(?: a| al)?(?: [a-z ]+? (?:y|ni))*(?: a| al)? $/);
  (f[s?'sin':'con']=f[s?'sin':'con']||[]).push(j.id);t=t.replace(' '+j.a+' ',s?' ¬ ':' + ')}
 // cuota
 const num='(\\d+(?:\\.\\d+)?)';
 q(new RegExp(' (?:cuota |cuotas )?(?:de |entre |a )?'+num+' ?(?:-|a|y|o) ?'+num+' (?!partidos|selecciones|patas)','g'),(m,a,b)=>{a=+a;b=+b;if(!(b>a&&a>=1.3&&b<=100))return false;f.min=a;f.max=b})
 ||q(new RegExp(' (?:cuota|que pague|pague|multiplique por|x|sobre|a cuota)(?: total)?(?: de| a| por| unos| unas| sobre)* ?'+num+' ','g'),(m,a)=>{a=+a;if(!(a>=1.3&&a<=100))return false;f.min=+(a*.85).toFixed(2);f.max=+(a*1.18).toFixed(2)});
 // número de partidos
 q(/ (?:de |con )?(\d|un|una|dos|tres|cuatro|cinco|seis) (?:partidos?|selecciones|seleccion|patas|picks?|apuestas?|eventos?) /g,(m,a)=>{const k=NU[a]||+a;if(k<2||k>6)return false;f.n=k});
 if(q(/ (?:doble|dobles) /g,()=>{}))f.n=2;if(q(/ (?:triple|triples) /g,()=>{}))f.n=3;
 // casa
 for(const c of casas)q(new RegExp(' (?:en |de |con )?'+norm(c)+' ','g'),()=>{f.casa=c});
 // circuito y tipo de apuesta: «solo», «sin»
 const todosC=new Set(CIR),todosF=new Set(Object.keys(FAM)),pon=(k,v,sin)=>{const T=k==='cir'?todosC:todosF;if(sin){f[k]=(f[k]||[...T]).filter(x=>!v.includes(x))}else f[k]=[...new Set([...(f['_'+k]?f[k]:[]),...v])],f['_'+k]=1};
 const S='(sin |nada de |quita |no |ni )?(?:solo |solamente |unicamente |que sean |todo |todos |todas |de |del |en |la |las |los |el |y |partidos )*';
 const regla=(re,k,v)=>q(new RegExp(' '+S+'(?:'+re+') ','g'),(m,s)=>pon(k,v,!!s));
 regla('wta 125|wta125|125','cir',['WTA 125']);regla('challengers?|chall','cir',['Challenger']);regla('wta|chicas|mujeres|femenin[oa]s?','cir',['WTA','WTA 125']);regla('atp','cir',['ATP']);regla('chicos|hombres|masculin[oa]s?','cir',['ATP','Challenger']);
 regla('primer set|primeros? sets?|1er set','fam',['set1']);regla('handicaps?|handis?|hcp','fam',['hcp']);regla('total(?:es)?(?: de juegos)?|over|under|mas menos|mas de juegos|menos de juegos|juegos','fam',['tot']);regla('dos sets|2 sets|2 0|acabe en dos','fam',['s25']);regla('ganador(?:es|as|a)?|victorias?|quien gana|moneyline|favorit[oa]s?','fam',['ganador']);
 // momento y nivel de riesgo
 q(/ (?:de |por la |esta |para la |en la )*(?:madrugada) /g,()=>{f.hora='madrugada'});q(/ (?:para |por |de |esta )*(?:la )?noche /g,()=>{f.hora='noche'});q(/ (?:para |por |de |esta )*(?:la )?tarde /g,()=>{f.hora='tarde'});q(/ (?:para |por |de )?(?:la )manana /g,()=>{f.hora='manana'});q(/ (?:que pueda ver(?:la)?|para ver(?:la|los)?|despierto|de dia) /g,()=>{f.hora='despierto'});
 q(/ (?:para |de )?hoy /g,()=>{f.dia='hoy'});q(/ (?:para |de )?manana /g,()=>{f.dia='manana'});
 if(f.min==null){if(q(/ (?:mas |muy |algo |poco )?(?:segur[oa]s?|tranquil[oa]s?|conservador[a]?|facil(?:es)?|prudente) /g,()=>{}))Object.assign(f,{min:1.8,max:3});else if(q(/ (?:mas |muy |algo )?(?:loc[oa]s?|bestial|locura|bomba|cuoton) /g,()=>{}))Object.assign(f,{min:10,max:25});else if(q(/ (?:mas |muy |algo )?(?:arriesgad[oa]s?|atrevid[oa]s?|riesgo|alta|gorda) /g,()=>{}))Object.assign(f,{min:5,max:10})}
 delete f._cir;delete f._fam;
 const V=new Set('una un uno quiero dame hazme ponme haz monta montame combinada combinadas combi fun funbet bet apuesta apuestas de del a al la el los las en con sin por para que y o e me mi se sea sean cuota cuotas total unos unas algo mas menos muy solo partidos partido tenis casa jugadores jugador meta metas mete incluye incluyendo pon pongas este esta favor porfa quita quitar no ni nada excepto + ¬ solamente todo todos tenga lleve hay ver'.split(' '));
 return {f,no:[...new Set(t.trim().split(' ').filter(x=>x&&!V.has(x)&&!/^\d/.test(x)))]}}
const madrid=i=>{const p=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Madrid',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',hour12:false}).format(new Date(i));return {d:p.slice(0,10),h:+p.slice(11,13)%24}};
const HOR={despierto:h=>h>=9,madrugada:h=>h<8,manana:h=>h>=8&&h<14,tarde:h=>h>=14&&h<20,noche:h=>h>=20};
// las opciones que cumplen lo pedido
function filtra(P,F,ahora){const hoy=madrid(ahora).d,man=madrid(ahora+864e5).d;return P.filter(x=>{if(Date.parse(x.ini)<ahora+6e5)return false;const m=madrid(x.ini);
 return (!F.cir.length||F.cir.includes(x.c))&&(!F.fam.length||F.fam.includes(x.fam))&&(!F.hora||HOR[F.hora](m.h))&&(!F.dia||m.d===(F.dia==='hoy'?hoy:man))&&!(x.jid&&[x.a[0],x.b[0]].some(j=>j!==x.jid&&F.con.includes(j))&&!F.con.includes(x.jid))&&!F.sin.some(j=>j===x.a[0]||j===x.b[0])&&!(F.fuera||[]).includes(x.mid+x.lab)})}
// la mejor combinada: la que menos pierde frente a su precio justo dentro de la cuota pedida
function monta(P,F,ahora,casas,fijas=[]){const C=filtra(P,F,ahora),ob=F.con.length?[...new Set(P.filter(x=>F.con.includes(x.a[0])||F.con.includes(x.b[0])).map(x=>x.mid))]:[];let mej=null;
 for(const casa of (F.casa?[F.casa]:casas)){if(fijas.some(x=>!x.cu[casa]))continue;
  const B={};for(const x of C){const o=x.cu[casa];if(!o||fijas.some(y=>y.mid===x.mid))continue;const v=Math.log(x.q*o),k=x.mid+x.fam+(o>1.55?o>2.1?2:1:0);if(!B[k]||v>B[k].v)B[k]={v,o,x}}
  let L=Object.values(B).sort((a,b)=>b.v-a.v);const T=[],cf={};for(const z of L){const k=z.x.fam+(z.o>1.55?1:0);if(ob.includes(z.x.mid)||(cf[k]=(cf[k]||0)+1)<=5)T.push(z)}L=T.slice(0,F.n>=5?26:34);for(const z of T)if(ob.includes(z.x.mid)&&!L.includes(z))L.push(z);
  const falta=ob.filter(m=>!fijas.some(y=>y.mid===m)),o0=fijas.reduce((a,x)=>a*x.cu[casa],1),v0=fijas.reduce((a,x)=>a+Math.log(x.q*x.cu[casa]),0),N0=F.n||2,N1=F.n||5,nf=F.fam.length||5;let pasos=0;
  const ve=(i,S,o,v)=>{if(++pasos>4e5)return;const n=S.length+fijas.length;if(n>=N0&&n<=N1&&o>=F.min&&o<=F.max&&falta.every(m=>S.some(z=>z.x.mid===m))){const fs=new Set([...fijas,...S.map(z=>z.x)].map(x=>x.fam)).size,w=v+(fs>=Math.min(n,3,nf)?0:-.05)+(casa==='Winamax'?.02:0);if(!mej||w>mej.w)mej={w,casa,S:[...fijas,...S.map(z=>z.x)]}}
   if(n>=N1)return;for(let k=i;k<L.length;k++){const z=L[k];if(o*z.o>F.max||S.some(y=>y.x.mid===z.x.mid))continue;S.push(z);ve(k+1,S,o*z.o,v+z.v);S.pop()}};
  ve(0,[],o0,v0)}
 if(!mej)return null;const tot=c=>mej.S.every(x=>x.cu[c])?mej.S.reduce((a,x)=>a*x.cu[c],1):0,ot=Object.fromEntries(casas.map(c=>[c,tot(c)]).filter(([,o])=>o));let casa=mej.casa;
 if(!F.casa){const b=Object.keys(ot).filter(c=>ot[c]>=F.min&&ot[c]<=F.max).sort((a,b)=>ot[b]-ot[a])[0]||casa;casa=ot.Winamax>=.98*ot[b]&&ot.Winamax>=F.min?'Winamax':b}
 return {casa,cuota:Math.round(ot[casa]*100)/100,otras:Object.entries(ot).filter(([c])=>c!==casa).sort((a,b)=>b[1]-a[1]).slice(0,2),S:mej.S.slice().sort((a,b)=>a.ini<b.ini?-1:1),q:mej.S.reduce((a,x)=>a*x.q,1)}}
// si no sale: qué condición es la que lo impide
function porque(P,F,ahora,casas){const pr=[['n',{n:0},'el número de partidos'],['casa',{casa:''},'la casa'],['fam',{fam:[]},'los tipos de apuesta'],['cir',{cir:[]},'los circuitos'],['hora',{hora:''},'el horario'],['dia',{dia:''},'el día'],['con',{con:[]},'los jugadores que has pedido'],['cuota',{min:1.5,max:30},'la cuota']];
 return pr.filter(([k,v])=>(k==='cuota'||(Array.isArray(F[k])?F[k].length:F[k]))&&monta(P,{...F,...v},ahora,casas)).map(x=>({k:x[0],v:x[1],t:x[2]}))}
const abre=d=>d.O.map(([mid,fam,k,q,lab,lin,sel,jid,cu,por])=>{const m=d.M[mid];return {mid,fam,k,q,lab,lin,sel,jid,cu,por,ini:m[0],t:m[1],c:m[2],s:m[3],a:m[4],b:m[5],hora:m[6]}});
const jugadores=P=>{const J={};for(const x of P)for(const j of [x.a,x.b])J[j[0]]={id:j[0],n:j[1],a:ape(j[1])};return Object.values(J)};
return {norm,entiende,filtra,monta,porque,abre,jugadores,BASE,FAM,CIR}})();
if(typeof module!=='undefined')module.exports=MiFun;
if(typeof document!=='undefined'&&document.getElementById('mf'))(()=>{
const E=document.getElementById('mf'),K='misApuestas',esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),n2=x=>x.toFixed(2).replace('.',','),n1=x=>x.toFixed(1).replace('.',',').replace(',0','');
const st=document.createElement('style');st.textContent=`#mf{max-width:720px;margin:0 auto;padding:0 12px 8px}#mf label,#mf .et{display:block;font-size:14px;color:var(--sub);margin-top:14px}#mf textarea,#mf select,#mf input{width:100%;margin-top:4px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);font:16px/1.35 Barlow,sans-serif;padding:11px 12px}#mf select{min-height:48px}#mf textarea{min-height:76px;resize:vertical}
#mf .ch{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}#mf .ch button{min-height:42px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);font:600 15px/1.15 Barlow,sans-serif;padding:8px 12px;cursor:pointer}#mf .ch .on{background:var(--court);border-color:var(--court);color:var(--on)}
#mf .b1{width:100%;min-height:50px;margin-top:14px;border:0;border-radius:10px;background:var(--court);color:var(--on);font:600 16.5px/1.15 Barlow,sans-serif;cursor:pointer}#mf .d2{display:grid;grid-template-columns:1fr 1fr;gap:10px}#mf details{margin-top:14px;border-top:1px solid var(--line2)}#mf summary{cursor:pointer;color:var(--court);font-weight:600;padding:13px 0 2px}
#mf .av{background:var(--mid2);color:var(--midt);border-radius:10px;padding:11px 13px;margin-top:12px}#mf .av button{display:block;margin-top:9px;width:100%;min-height:44px;border:1px solid currentColor;border-radius:10px;background:none;color:inherit;font:600 15px Barlow,sans-serif;cursor:pointer}#mf .ac{grid-column:2/-1;display:flex;gap:18px}#mf .ac button{border:0;background:none;color:var(--court);font:600 15px Barlow,sans-serif;padding:9px 0;min-height:42px;cursor:pointer}#mf button:focus-visible,#mf summary:focus-visible,#mf select:focus-visible,#mf textarea:focus-visible{outline:3px solid var(--court);outline-offset:1px}`;document.head.appendChild(st);
let F={...MiFun.BASE,txt:''},P=[],J=[],CA=[],OPT=.92,R=null,av='',mas=false,fuera=[],ya=null,fallo='';
try{F={...F,...JSON.parse(localStorage.getItem('miFun')||'{}'),con:[],sin:[]}}catch(e){}
const graba=()=>{try{localStorage.setItem('miFun',JSON.stringify(F))}catch(e){}},nom=id=>(J.find(j=>j.id===id)||{}).n||'',lee=()=>{try{const v=JSON.parse(localStorage.getItem(K)||'[]');return Array.isArray(v)?v:[]}catch(e){return []}},uni=()=>{let v=2;try{v=parseFloat(localStorage.getItem('unidadEur'))||2}catch(e){}return v};
const NIV=[['Tranquila',1.8,3],['Normal',3,5],['Atrevida',5,10],['Loca',10,25]],hm=i=>new Date(i).toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit',timeZone:'Europe/Madrid'});
const sel=(k,t,o)=>`<label>${t}<select data-s="${k}">${o.map(([v,x])=>`<option value="${v}"${String(F[k])===String(v)?' selected':''}>${x}</option>`).join('')}</select></label>`;
const chips=(k,o)=>`<div class="ch">${o.map(([v,x])=>`<button type="button" data-t="${k}" data-v="${esc(v)}" class="${F[k].includes(v)?'on':''}" aria-pressed="${F[k].includes(v)}">${esc(x)}</button>`).join('')}</div>`;
function crea(fijas=[]){av='';ya=null;const f={...F,fuera};R=MiFun.monta(P,f,Date.now(),CA,fijas);if(!R&&fijas.length)R=MiFun.monta(P,f,Date.now(),CA);if(!R){const X=MiFun.porque(P,f,Date.now(),CA);av={t:`No sale ninguna combinada así con los números a favor.${X.length?' Si cambias una de estas cosas, sí:':' Prueba con menos condiciones.'}`,X}}}
function carta(){if(av)return `<div class="av" role="status">${esc(av.t)}${av.X.map((x,i)=>`<button type="button" data-q="${i}">Quitar ${x.k==='cuota'?'el límite de cuota':esc(x.t)}</button>`).join('')}</div>`;if(!R)return '';const q=R.q*OPT;
 return `<div class="f" style="margin-top:14px"><div class="tot"><b>${n2(R.cuota)}</b><div><b>${esc(R.casa)}</b>1 € puede dar ${n2(R.cuota)} €</div></div><p class="sub">Debería salir 1 de cada ${n1(1/q)} veces.${R.otras.length?` La misma en ${R.otras.map(([c,o])=>esc(c)+': '+n2(o)).join(', ')}.`:''}</p>
 <div class="ls">${R.S.map((x,i)=>`<div class="l"><span class="h">${hm(x.ini)}</span><span class="n"><a href="index.html#m${esc(x.mid)}">${esc(x.lab)}<small>${esc(x.a[1])} vs ${esc(x.b[1])}<br>${esc(x.t)} (${esc(x.c)}), ${esc(x.hora.slice(0,5))}</small></a></span><span class="q">${n2(x.cu[R.casa])}</span><ul>${x.por.slice(0,2).map(p=>`<li>${esc(p)}</li>`).join('')}</ul>${ya?'':`<div class="ac"><button type="button" data-c="${i}">Cambiar esta</button></div>`}</div>`).join('')}</div>
 ${ya?`<p class="ya">Apuntada a ${n2(ya)}, 1 €. <a href="apuestas.html">Verla en Apuestas</a></p>`:`<div class="j"><label style="margin:0">Cuota que te dan<input id="mo" inputmode="decimal" value="${n2(R.cuota)}"></label><button type="button" data-ap>La he jugado por 1 €</button></div><button type="button" class="b1" data-ot style="background:none;border:1px solid var(--line);color:var(--ink)">Dame otra distinta</button>`}</div>`}
function pinta(){if(fallo){E.innerHTML=`<h2>Hazla a tu medida</h2><div class="no">${fallo}</div>`;return}
 const niv=NIV.find(x=>x[1]===F.min&&x[2]===F.max);
 E.innerHTML=`<h2>Hazla a tu medida</h2><div class="f"><label style="margin:0">Dile cómo la quieres<textarea id="mt" placeholder="Cuota 6 en Winamax, 3 partidos, solo WTA y sin hándicaps">${esc(F.txt)}</textarea></label><div id="ent"></div>
 <span class="et">Cuota total</span><div class="ch">${NIV.map(([t,a,b])=>`<button type="button" data-n="${a}|${b}" class="${niv&&niv[0]===t?'on':''}" aria-pressed="${!!niv&&niv[0]===t}">${t}, ${n1(a)} a ${b}</button>`).join('')}${niv?'':`<button type="button" class="on" aria-pressed="true">De ${n2(F.min)} a ${n2(F.max)}</button>`}</div>
 <details${mas?' open':''}><summary>Más opciones</summary><div class="d2">${sel('n','Partidos',[[0,'Los que salgan'],[2,'2'],[3,'3'],[4,'4'],[5,'5'],[6,'6']])}${sel('casa','Casa',[['','La que más pague'],...CA.map(c=>[c,c])])}${sel('dia','Día',[['','Cualquiera'],['hoy','Hoy'],['manana','Mañana']])}${sel('hora','Horario',[['','Cualquiera'],['despierto','De 9 a 24 h'],['manana','De 8 a 14 h'],['tarde','De 14 a 20 h'],['noche','De 20 a 24 h'],['madrugada','De 0 a 8 h']])}</div>
 <span class="et">Circuitos (sin marcar, todos)</span>${chips('cir',MiFun.CIR.map(c=>[c,c]))}<span class="et">Tipos de apuesta (sin marcar, todos)</span>${chips('fam',Object.entries(MiFun.FAM))}
 ${F.con.length||F.sin.length?`<span class="et">Jugadores (toca para quitar)</span><div class="ch">${F.con.map(j=>`<button type="button" class="on" data-j="con|${esc(j)}">Con ${esc(nom(j))}</button>`).join('')}${F.sin.map(j=>`<button type="button" data-j="sin|${esc(j)}">Sin ${esc(nom(j))}</button>`).join('')}</div>`:''}</details>
 <button type="button" class="b1" data-ya>Montar la fun</button></div><div id="mr">${carta()}</div>`}
function lectura(){const b=MiFun.entiende(F.txt,J,CA);const B=F.txt.trim()?{...MiFun.BASE}:{};F={...F,...B,...b.f};return b}
function resumen(b){const p=[`cuota de ${n2(F.min)} a ${n2(F.max)}`];if(F.n)p.push(F.n+' partidos');if(F.casa)p.push(F.casa);if(F.cir.length)p.push(F.cir.join(' y '));if(F.fam.length)p.push(F.fam.map(x=>MiFun.FAM[x].toLowerCase()).join(', '));if(F.dia)p.push(F.dia==='hoy'?'hoy':'mañana');if(F.hora)p.push({despierto:'de 9 a 24 h',manana:'de 8 a 14 h',tarde:'de 14 a 20 h',noche:'de 20 a 24 h',madrugada:'de 0 a 8 h'}[F.hora]);if(F.con.length)p.push('con '+F.con.map(nom).join(', '));if(F.sin.length)p.push('sin '+F.sin.map(nom).join(', '));
 document.getElementById('ent').innerHTML=`<p class="sub">He entendido: ${esc(p.join('; '))}.${b.no.length?` <b>No he entendido: ${esc(b.no.join(', '))}.</b> Puede ser un jugador que no tiene opciones con los números a favor.`:''}</p>`}
let leido='';
function hazla(){let b=null;if(F.txt.trim()&&F.txt!==leido){b=lectura();leido=F.txt}graba();fuera=[];crea();pinta();if(b)resumen(b);document.getElementById('mr').scrollIntoView({behavior:'smooth',block:'start'})}
E.addEventListener('input',e=>{if(e.target.id==='mt')F.txt=e.target.value});
E.addEventListener('toggle',e=>{if(e.target.tagName==='DETAILS')mas=e.target.open},true);
const queda=()=>{const y=scrollY;pinta();scrollTo(0,y)};
E.addEventListener('change',e=>{const k=e.target.dataset.s;if(k){F[k]=k==='n'?+e.target.value:e.target.value;graba()}});
E.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;const d=b.dataset;
 if('ya'in d)return hazla();
 if(d.n){[F.min,F.max]=d.n.split('|').map(Number);graba();return queda()}
 if(d.t){F[d.t]=F[d.t].includes(d.v)?F[d.t].filter(x=>x!==d.v):[...F[d.t],d.v];graba();return queda()}
 if(d.j){const [k,j]=d.j.split('|');F[k]=F[k].filter(x=>x!==j);return queda()}
 if(d.q!=null){const x=av.X[+d.q];Object.assign(F,x.v);graba();crea();if(R&&x.k==='cuota')F.min=F.min;return queda()}
 if('ot'in d){const v=R;fuera.push(...R.S.map(x=>x.mid+x.lab));crea();if(!R){fuera=[];R=v;av='';pinta();document.querySelector('#mf [data-ot]').textContent='No hay otra con esas condiciones';return}return queda()}
 if(d.c!=null){const v=R,x=R.S[+d.c];fuera.push(x.mid+x.lab);crea(R.S.filter(y=>y!==x));if(!R){R=v;av=''}return queda()}
 if('ap'in d){const o=parseFloat(document.getElementById('mo').value.replace(',','.'));if(!(o>1)){b.textContent='Revisa la cuota';return}if(Tope.frena(b,1))return;const L=lee(),id='mia-'+Date.now(),TI={ganador:'Ganador',set1:'1er set',hcp:'Hándicap juegos',tot:'Total juegos',s25:'Sets'};
  const legs=R.S.map((x,i)=>({id:id+'-'+i,mid:x.mid,ini:x.ini,hora:x.hora,t:x.t,c:x.c,s:x.s,a:x.a,b:x.b,tipo:TI[x.fam]||'Otra',k:x.k,jid:x.jid||null,sel:x.sel||null,lin:x.lin??null,lab:x.lab,casa:R.casa,cuota:x.cu[R.casa],pq:x.q,manual:null,mot:[]}));
  L.push({id,fun:id,creado:new Date().toISOString(),mod:Date.now(),combi:true,legs,ini:legs.map(x=>x.ini).sort().pop(),tipo:'Combinada',lab:'🎉 Fun a medida',a:['',R.S.map(x=>x.a[1]+' vs '+x.b[1]).join(' · ')],b:['',''],c:'Varios',s:'Varias',casa:R.casa,cuota:o,stake:1/uni(),conf:1,nota:'',pj:null,manual:null,mot:[]});
  try{localStorage.setItem(K,JSON.stringify(L))}catch(x){b.textContent='No se pudo guardar';return}ya=o;queda();Tope.pinta()}});
fetch('datos/fun_fondo.json?'+Date.now()).then(r=>{if(!r.ok)throw 0;return r.json()}).then(d=>{OPT=d.opt||OPT;P=MiFun.abre(d).filter(x=>Date.parse(x.ini)>Date.now()+6e5);J=MiFun.jugadores(P);CA=[...new Set(P.flatMap(x=>Object.keys(x.cu)))].sort();if(!P.length)fallo='<b>Aún no hay opciones</b>Las cuotas se descargan la tarde anterior, sobre las 15:30. Vuelve entonces.';else{if(F.casa&&!CA.includes(F.casa))F.casa='';if(F.txt.trim())lectura(),leido=F.txt}pinta()}).catch(()=>{fallo='<b>No se ha podido cargar</b>Comprueba la conexión y vuelve a entrar.';pinta()});
})();
