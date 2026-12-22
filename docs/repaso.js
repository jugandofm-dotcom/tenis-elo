// Repaso antes de apostar: precio, Pinnacle, dinero, físico, datos y tus notas, en verde, amarillo o rojo.
// Los datos los pone scripts/chuleta.py (repaso_html); aquí se calcula con la cuota que escribas.
(()=>{const nf=x=>x.toFixed(2).replace('.',','),esc=t=>String(t??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const css=document.createElement('style');css.textContent=`
.rps{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin:12px 0;font-size:15px;line-height:1.4;color:var(--ink)}.rps h4{margin:0 0 8px;font:700 19px/1.2 "Barlow Condensed","Arial Narrow",sans-serif}
.rps .q{display:grid;grid-template-columns:1fr 1fr;gap:6px}.rps .q button{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;border:1px solid var(--line);background:var(--card);border-radius:10px;padding:10px 6px;font:600 14.5px/1.2 Barlow,system-ui,sans-serif;color:var(--ink);cursor:pointer}.rps .q button.on{background:var(--court);color:var(--on);border-color:var(--court)}
.rps label{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:10px 0;font-weight:600}.rps input{width:96px;text-align:center;font:700 20px/1 "Barlow Condensed",sans-serif;padding:9px 6px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink)}
.rps .sem{display:flex;align-items:center;gap:10px;border-radius:12px;padding:12px 14px;font:700 19px/1.15 var(--num)}.rps .sem i{width:16px;height:16px;border-radius:50%;background:currentColor;flex:none}.rps .sem.v{background:var(--ok2);color:var(--okt)}.rps .sem.a{background:var(--mid2);color:var(--midt)}.rps .sem.r{background:var(--ko2);color:var(--kot)}
.rps .cu{display:flex;flex-wrap:wrap;gap:5px 14px;margin:12px 0 4px}.rps .cu span{display:flex;align-items:center;gap:6px;font-size:14px}.rps .cu span::before{content:"";width:10px;height:10px;border-radius:50%;background:var(--gris)}.rps .cu .v::before{background:var(--ok)}.rps .cu .a::before{background:var(--mid);border-radius:2px;transform:rotate(45deg)}.rps .cu .r::before{background:var(--ko);border-radius:2px}
.rps ul{list-style:none;margin:8px 0 0;padding:0}.rps li{padding:2px 0 2px 11px;margin:9px 0;border-left:3px solid var(--gris)}.rps li b:first-child{display:block;font-size:13.5px;color:var(--sub)}.rps li.v{border-color:var(--ok)}.rps li.a{border-color:var(--mid)}.rps li.r{border-color:var(--ko)}.rps summary{font-size:14.5px;font-weight:600;color:var(--court);padding:9px 0;cursor:pointer}.rps details ul{margin-top:0}.rps .pie{margin:6px 0 0;font-size:13px;color:var(--sub)}
.rps .jg1{display:block;width:100%;margin-top:12px;border:0;border-radius:11px;padding:14px 10px;background:var(--court);color:var(--on);font:600 16px/1.2 Barlow,system-ui,sans-serif;cursor:pointer}.rps .jg1.ya{background:var(--ok2);color:var(--okt)}.rps button:focus-visible,.rps input:focus-visible{outline:3px solid var(--court);outline-offset:2px}`;document.head.appendChild(css);
const E=new WeakMap();
function pasos(D,l,q,ed,el){const o=1-l,n=D.n[l],P=[],mal=t=>P.push(['r',t,K]),ojo=t=>P.push(['a',t,K]),ok=t=>P.push(['v',t,K]);let K='Precio';
 if(!(q>1))ojo(`Escribe la cuota que te da tu casa. Compensa desde <b>${nf(D.min[l])}</b>.`);
 else if(q<D.min[l]-1e-9)mal(`A ${nf(q)} no compensa: haría falta <b>${nf(D.min[l])}</b> o más.`);
 else if(!ed&&D.h&&Date.now()-D.h>72e5)ojo(`${nf(q)} en ${esc(D.mej[l][1])} compensa, pero es una cuota de hace ${Math.round((Date.now()-D.h)/36e5)} h. Mira la de ahora y escríbela arriba.`);
 else ok(`${nf(q)} compensa: el mínimo es ${nf(D.min[l])}.`);
 K='Pinnacle';if(D.pin==null)P.push(['n','Sin precio de Pinnacle todavía: el precio justo sale de la media de las casas.',K]);
 else if(q>1){const p=l?1-D.pin:D.pin,v=q*p-1,t=`Pinnacle le da un ${Math.round(p*100)}%`;v>=0?ok(`${t}: a tu cuota sale a favor.`):v>=-.04?ojo(`${t}: a tu cuota perderías un ${(-v*100).toFixed(1).replace('.',',')}% de media.`):mal(`${t}: pagan bastante menos de lo que vale.`)}
 K='Dinero';const m=l?-D.mv:D.mv;
 if(m<=-8&&D.sx)mal(`El dinero va en su contra (${Math.round(-m)} pts) y no sabemos por qué. Mira las noticias antes.`);
 else if(m<=-5)ojo(`El dinero va en su contra: ${Math.round(-m)} pts desde que abrió.`);
 else if(m>=5)ok(`El dinero va a su favor: ${Math.round(m)} pts desde que abrió.`);else ok('El dinero no va en su contra.');
 K='Físico';D.fi[l].length?ojo(esc(D.fi[l].join('; ').replace(/(\d)\.(\d)/g,'$1,$2').replace(/^./,c=>c.toUpperCase()))+'.'):ok('Sin alertas físicas.');
 const da=[...D.da[l].map(x=>`${D.n[l]}: ${x}`),...D.da[o].map(x=>`${D.n[o]}: ${x}`)];K='Datos';da.length?ojo(`Hay pocos datos. ${esc(da.join('; '))}.`):ok('Hay datos suficientes de los dos.');
 K='Tus notas';if(window.Notas)for(const [i,j] of [[l,1],[o,-1]])for(const x of Notas.de(D.j[i],Notas.DIAS).slice(0,2)){const s=x.s*j,t=`Tu nota de ${esc(D.n[i])} (${Notas.cuando(x.f)}): ${esc(Notas.txt(x))}.`;s<0?ojo(t):s>0?ok(t):P.push(['n',t,K])}
 const pr=mio(el);if(pr!=null&&q>1){const p=l?1-pr:pr;K='Pronóstico';P.push(['n',`Tu pronóstico: le dabas un ${Math.round(p*100)}%. ${q*p>=1?'A esa cuota también te saldría a favor a ti.':'Con ese porcentaje, a esa cuota no te compensaría.'}`,K])}
 return P}
function mio(el){const id=el.closest('details.pm').id.slice(1);try{const x=JSON.parse(localStorage.getItem(/ejemplo/.test(location.pathname)?'pronosEj':'pronos')||'[]').find(x=>x.id===id);return x?x.p:null}catch(e){return null}}
function dib(el){const D=JSON.parse(el.dataset.rp);let S=E.get(el);if(!S){S={l:D.l,q:null};E.set(el,S)}
 const l=S.l,ed=S.q!=null,q=ed?parseFloat(String(S.q).replace(',','.')):(D.mej[l]?D.mej[l][0]:NaN);
 if(!el.firstChild){el.innerHTML=`<div class="rps"><h4>Repaso antes de apostar</h4><div class="q">${[0,1].map(i=>`<button type="button" data-l="${i}">${esc(D.n[i])}</button>`).join('')}</div>
  <label><span></span><input inputmode="decimal" autocomplete="off" aria-label="Cuota que te pagan"></label><div class="res" aria-live="polite"></div><button type="button" class="jg1"></button></div>`;
  const I=el.querySelector('input');I.oninput=()=>{S.q=I.value;dib(el)};el.querySelectorAll('.q button').forEach(b=>b.onclick=()=>{S.l=+b.dataset.l;S.q=null;dib(el)})}
 el.querySelectorAll('.q button').forEach(b=>{const on=+b.dataset.l===l;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
 if(!ed)el.querySelector('input').value=q>1?nf(q):'';el.querySelector('label span').textContent=!ed&&D.mej[l]?`Te pagan (${D.mej[l][1]})`:'Te pagan';
 const F=el.closest('details.pm'),pa=F?F.dataset:{},ya=window.Comun&&Comun.jugada((F||{id:'m'}).id.slice(1),D.n[l]),bj=el.querySelector('.jg1');
 if(bj&&window.Comun){bj.textContent=ya?`Ya apuntada a ${Comun.nf(ya.cuota)} en ${ya.casa}`:`He apostado a ${D.n[l]}`;bj.classList.toggle('ya',!!ya);bj.onclick=()=>Comun.jugar({mid:F.id.slice(1),jug:D.n[l],casa:D.mej[l]?D.mej[l][1]:'',cuota:q>1?q:null,min:D.min[l],fam:pa.s?['📉']:[],partido:D.n[0]+' vs '+D.n[1]+(D.f?' · '+D.f:''),ini:pa.ini,i:D.i,q:D.q==null?null:l?1-D.q:D.q},()=>dib(el))}
 const P=pasos(D,l,q,ed,el),r=P.filter(x=>x[0]==='r').length,a=P.filter(x=>x[0]==='a').length;
 const O={r:3,a:2,n:1,v:0},C={};P.forEach(([s,,k])=>{if(!(k in C)||O[s]>O[C[k]])C[k]=s});
 const N={v:'bien',a:'ojo',r:'mal',n:'dato'},li=f=>P.filter(f).sort((x,y)=>O[y[0]]-O[x[0]]).map(([s,t,k])=>`<li class="${s}"><b>${k}</b>${t}</li>`).join(''),peor=li(x=>x[0]!=='v'),bien=li(x=>x[0]==='v'),ab=el.querySelector('.res details[open]');
 el.querySelector('.res').innerHTML=`<div class="sem ${r?'r':a?'a':'v'}"><i></i><span>${r?'Mejor no entrar':a?`Mira ${a===1?'una cosa':a+' cosas'} antes de entrar`:'Nada lo desaconseja'}</span></div><div class="cu">${Object.entries(C).map(([k,s])=>`<span class="${s}" aria-label="${k}: ${N[s]}">${k}</span>`).join('')}</div>${peor?`<ul>${peor}</ul>`:''}${bien?`<details${ab||!peor?' open':''}><summary>Lo que está bien</summary><ul>${bien}</ul></details>`:''}<p class="pie">Verde no quiere decir que vaya a ganar: solo que el precio es bueno y no hay señales de alarma.</p>`}
const todo=()=>document.querySelectorAll('details.pm[open] .rp').forEach(dib);
document.addEventListener('toggle',e=>{if(e.target.matches&&e.target.matches('details.pm')&&e.target.open)e.target.querySelectorAll('.rp').forEach(dib)},true);
document.addEventListener('notas',todo);todo()})();
