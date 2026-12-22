// Piezas que comparten todas las páginas: palabras explicadas, países en español y «La he jugado»
(()=>{const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const nf=(x,d=2)=>Number(x).toFixed(d).replace('.',',');
const css=document.createElement('style');css.textContent=`
.gl{border:0;background:none;padding:0;margin:0;font:inherit;color:inherit;text-align:inherit;text-decoration:underline dotted;text-underline-offset:3px;text-decoration-thickness:1.5px;cursor:pointer;display:inline}
.hoja{position:fixed;inset:0;z-index:120;background:rgba(18,32,51,.5);display:flex;align-items:flex-end;justify-content:center}
.hoja>div{background:var(--card);color:var(--ink);width:100%;max-width:560px;max-height:88vh;overflow:auto;border-radius:18px 18px 0 0;padding:18px 18px calc(18px + env(safe-area-inset-bottom));font:15.5px/1.5 Barlow,system-ui,sans-serif;box-sizing:border-box}
@media(prefers-reduced-motion:no-preference){.hoja>div{animation:sube .18s ease-out}@keyframes sube{from{transform:translateY(30px)}}}
.hoja h3{margin:0 0 6px;font:700 22px/1.15 "Barlow Condensed","Arial Narrow",sans-serif}.hoja p{margin:0 0 10px}.hoja .g{color:var(--sub);font-size:14px}
.hoja .cs{display:flex;flex-wrap:wrap;gap:7px;margin:4px 0 12px}.hoja .cs button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:18px;padding:9px 13px;font:500 14.5px/1.2 Barlow,system-ui,sans-serif;cursor:pointer}.hoja .cs button.on{background:var(--court);border-color:var(--court);color:var(--on)}
.hoja .d2{display:grid;grid-template-columns:1fr 1fr;gap:10px}.hoja label{font-size:13.5px;font-weight:600;color:var(--sub);display:block}.hoja input{width:100%;box-sizing:border-box;margin-top:4px;padding:10px;border:1px solid var(--line);border-radius:10px;font:700 21px/1.1 "Barlow Condensed",sans-serif;color:var(--ink);background:var(--card);text-align:center}
.hoja .mn{border-radius:10px;padding:9px 12px;margin:12px 0 0;font-size:14.5px;font-weight:600}.hoja .mn.v{background:var(--ok2);color:var(--okt)}.hoja .mn.r{background:var(--ko2);color:var(--kot)}
.hoja .bs{display:flex;gap:8px;margin-top:14px}.hoja .bs button{flex:1;border-radius:11px;padding:13px 8px;font:600 16px/1.2 Barlow,system-ui,sans-serif;cursor:pointer;border:1px solid var(--court);background:var(--card);color:var(--court)}.hoja .bs button.ok{background:var(--court);color:var(--on)}
.hoja button:focus-visible,.hoja input:focus-visible,.gl:focus-visible{outline:3px solid var(--court);outline-offset:2px}`;document.head.appendChild(css);
let vuelve=null;
function hoja(html){cierra();vuelve=document.activeElement;const h=document.createElement('div');h.className='hoja';h.innerHTML=`<div role="dialog" aria-modal="true" tabindex="-1">${html}</div>`;
 h.addEventListener('click',e=>{if(e.target===h||e.target.closest('[data-x]'))cierra()});document.body.appendChild(h);h.firstChild.focus({preventScroll:true});return h}
function cierra(){const h=document.querySelector('.hoja');if(h){h.remove();if(vuelve&&vuelve.isConnected)vuelve.focus({preventScroll:true})}}
addEventListener('keydown',e=>{if(e.key==='Escape'&&document.querySelector('.hoja')){e.stopImmediatePropagation();cierra()}},true);
// ---- palabras
const G={valor:['Valor','Cuánto mejor es la cuota que cogiste que la cuota justa cuando empezó el partido. <b>+3%</b> quiere decir que compraste un 3% más barato que el mercado. Si te sale positivo muchas veces seguidas, vas bien, aunque una semana pierdas dinero.'],
 dominio:['Dominio','Quién manda en la pista. Compara los puntos que gana restando con los que pierde sacando.<br><b>Menos de 1</b>: suele perder. <b>Entre 1 y 1,5</b>: gana ajustado. <b>Más de 1,5</b>: gana con claridad.'],
 nivel:['Nivel','La fuerza de cada jugador según lo que le han dado las casas en sus partidos. <b>100 puntos</b> de diferencia son un 64% de ganar; <b>200</b>, un 76%.'],
 justa:['Cuota justa','La cuota que tendría el partido si la casa no se quedara nada. Si te pagan más que la justa, la apuesta sale a favor.'],
 minima:['Mínima','La cuota más baja a la que aún merece la pena entrar. Si tu casa paga menos, no entres, aunque sea por poco.'],
 rent:['Rentabilidad','Lo ganado entre lo apostado. Si apuestas 100 € en total y ganas 5 €, es un +5%.'],
 unidad:['Unidad','Lo que apuestas cada vez. En tu plan son 2 €. Así las cuentas no dependen de cuánto te juegues.'],
 puntos:['Puntos','Cuánto cambia la probabilidad. Si un jugador pasa del 50% al 54%, el mercado se ha movido 4 puntos hacia él.'],
 perfil:['Perfil de juego','Compara al jugador con los de su circuito en el último año: 50 es lo normal y 90, de los mejores.']};
const gl=(k,t)=>`<button type="button" class="gl" data-g="${k}">${t||G[k][0]}</button>`;
document.addEventListener('click',e=>{const b=e.target.closest('.gl');if(!b)return;e.preventDefault();e.stopPropagation();const g=G[b.dataset.g];if(g)hoja(`<h3>${g[0]}</h3><p>${g[1]}</p><div class="bs"><button type="button" class="ok" data-x>Entendido</button></div>`)},true);
// ---- países
let DN=null;try{DN=new Intl.DisplayNames(['es'],{type:'region'})}catch(e){}
const PX={USA:'Estados Unidos',World:'',Europe:'','Great Britain':'Reino Unido','Chinese Taipei':'Taiwán'};
const pais=(p,ISO)=>p in PX?PX[p]:(DN&&ISO&&ISO[p]?DN.of(ISO[p]):p||'');
// ---- «La he jugado»: guarda la apuesta en Mis apuestas con dos toques
const CASAS=['Winamax','bet365','Betway','Codere','Sportium','Versus','Betfair','Solcasino'],K='misApuestas';
const lee=()=>{try{const v=JSON.parse(localStorage.getItem(K)||'[]');return Array.isArray(v)?v:[]}catch(e){return []}};
const jugada=(mid,jug)=>lee().find(b=>b.mid===mid&&b.lab==='Gana '+jug);
const MOT={'🔷':'a_pin','📉':'a_mod','🏷️':'a_pre','💸':'a_din','📈':'a_mer'};
// x: {mid, jug, casa, cuota, min, fam:[…], partido:'A vs B · 02/01 11:00', ini, i:{ids,c,s,t}}
function jugar(x,hecho){const [vs,hora]=String(x.partido||'').split(' · '),N=vs.split(' vs '),l=N.indexOf(x.jug),I=x.i||{},ids=I.ids||['',''],u=(()=>{let v=2;try{v=parseFloat(localStorage.getItem('unidadEur'))||2}catch(e){}return v})();
 let casa=CASAS.includes(x.casa)?x.casa:'Winamax';
 const h=hoja(`<h3>He apostado a ${esc(x.jug)}</h3><p class="g">${esc(vs)}${hora?', '+esc(hora):''}${I.t?', '+esc(I.t):''}</p><label>Casa</label><div class="cs">${CASAS.map(c=>`<button type="button" data-c="${c}" class="${c===casa?'on':''}">${c}</button>`).join('')}</div>
  <div class="d2"><label>Cuota que te dieron<input data-o inputmode="decimal" autocomplete="off" value="${x.cuota?nf(x.cuota):''}"></label><label>Unidades (1 = ${String(u).replace('.',',')} €)<input data-u inputmode="decimal" autocomplete="off" value="1"></label></div><div data-av></div>
  <div class="bs"><button type="button" data-x>Cancelar</button><button type="button" class="ok" data-ok>Guardar</button></div>`);
 const O=h.querySelector('[data-o]'),S=h.querySelector('[data-u]'),A=h.querySelector('[data-av]'),num=e=>parseFloat(String(e.value).replace(',','.'));
 const mira=()=>{const o=num(O);A.className=o>1&&x.min?'mn '+(o>=x.min?'v':'r'):'';A.textContent=o>1&&x.min?(o>=x.min?`Bien: la mínima era ${nf(x.min)}.`:`Ojo: por debajo de la mínima (${nf(x.min)}).`):''};O.oninput=mira;mira();
 h.querySelector('.cs').onclick=e=>{const b=e.target.closest('button');if(!b)return;casa=b.dataset.c;h.querySelectorAll('.cs button').forEach(z=>z.classList.toggle('on',z===b))};
 h.querySelector('[data-ok]').onclick=()=>{const o=num(O),s=num(S);if(!(o>1)||!(s>0)){A.className='mn r';A.textContent=o>1?'Escribe cuántas unidades.':'Escribe la cuota que te dieron.';return}
  const b={id:Date.now()+'-'+Math.random().toString(36).slice(2,6),creado:new Date().toISOString(),mod:Date.now(),mid:x.mid,ini:x.ini||'',hora:(hora||'').slice(-5),t:I.t||'',c:I.c||'',s:I.s||'',a:[ids[0],N[0]],b:[ids[1],N[1]||''],tipo:'Ganador',k:l===1?'g1':'g0',jid:ids[l<0?0:l]||null,sel:null,lin:null,
   lab:'Gana '+x.jug,casa,cuota:o,stake:s,conf:2,nota:'',pj:null,pq:x.q??null,min:x.min??null,manual:null,mot:[...new Set((x.fam||[]).map(f=>MOT[f]).filter(Boolean))]};
  try{localStorage.setItem(K,JSON.stringify([...lee(),b]))}catch(e){A.className='mn r';A.textContent='No se ha podido guardar en este dispositivo.';return}
  h.querySelector('div').innerHTML=`<h3>Guardada ✅</h3><p>${esc(x.jug)} a ${nf(o)} en ${esc(casa)}, ${String(s).replace('.',',')} unidad${s===1?'':'es'}. El resultado se pone solo al día siguiente.</p><div class="bs"><button type="button" onclick="location.href='apuestas.html'">Ver mis apuestas</button><button type="button" class="ok" data-x>Listo</button></div>`;
  document.dispatchEvent(new Event('apuestas'));if(hecho)hecho(b)}}
// «Ya había bajado»: el aviso llegó tarde. Se guarda la casa y la cuota que quedaba, para saber dónde da tiempo y dónde no
const leeT=()=>{try{return JSON.parse(localStorage.getItem('llegadas')||'[]').filter(x=>!x.x)}catch(e){return []}},tardeDe=(mid,jug)=>leeT().find(x=>x.id===mid+'|'+jug);
function guardaT(y){try{const L=JSON.parse(localStorage.getItem('llegadas')||'[]').filter(x=>x.id!==y.id);localStorage.setItem('llegadas',JSON.stringify([...L,y]));return true}catch(e){return false}}
function tarde(x,hecho){const id=x.mid+'|'+x.jug,ya=tardeDe(x.mid,x.jug);let casa=ya?ya.casa:CASAS.includes(x.casa)?x.casa:'Winamax';
 const h=hoja(`<h3>Ya había bajado</h3><p class="g">${esc(x.jug)}${x.min?`, mínimo ${nf(x.min)}`:''}</p><label>¿En qué casa miraste?</label><div class="cs">${CASAS.map(c=>`<button type="button" data-c="${c}" class="${c===casa?'on':''}">${c}</button>`).join('')}</div>
  <div class="d2"><label>Cuota que viste (si te acuerdas)<input data-o inputmode="decimal" autocomplete="off" value="${ya&&ya.vista?nf(ya.vista):''}"></label></div><div data-av></div>
  <div class="bs">${ya?'<button type="button" data-q>Quitar</button>':'<button type="button" data-x>Cancelar</button>'}<button type="button" class="ok" data-ok>Guardar</button></div>`);
 const A=h.querySelector('[data-av]'),fin=y=>{if(!guardaT(y)){A.className='mn r';A.textContent='No se ha podido guardar en este dispositivo.';return}cierra();if(hecho)hecho(y.x?null:y)};
 h.querySelector('.cs').onclick=e=>{const b=e.target.closest('button');if(!b)return;casa=b.dataset.c;h.querySelectorAll('.cs button').forEach(z=>z.classList.toggle('on',z===b))};
 const q=h.querySelector('[data-q]');if(q)q.onclick=()=>fin({id,x:1,mod:Date.now()});
 h.querySelector('[data-ok]').onclick=()=>{const v=h.querySelector('[data-o]').value.trim(),o=parseFloat(v.replace(',','.'));if(v&&!(o>1)){A.className='mn r';A.textContent='Escribe la cuota, por ejemplo 1,85, o déjala vacía.';return}
  if(o&&x.min&&o>=x.min&&!A.dataset.visto){A.dataset.visto=1;A.className='mn v';A.textContent=`A ${nf(o)} todavía compensa: el mínimo es ${nf(x.min)}. Si ya no quieres entrar, pulsa Guardar otra vez.`;return}
  fin({id,mid:x.mid,jug:x.jug,casa,vista:o||null,cuota:x.cuota||null,min:x.min||null,fam:x.fam||[],ini:x.ini||'',t:ya?ya.t:new Date().toISOString(),mod:Date.now()})}}
window.Comun={tarde,tardeDe,leeT,hoja,cierra,gl,pais,jugar,jugada,lee,esc,nf}})();
