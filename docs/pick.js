// «Recomiéndame un pick»: lo que mejor respaldan los números en cada partido. Los calcula scripts/fun.py (picks).
(()=>{const EJ=/ejemplo/.test(location.pathname),esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),n2=x=>x.toFixed(2).replace('.',',');
const TI={ganador:'Ganador',set1:'1er set',hcp:'Hándicap juegos',tot:'Total juegos',s25:'Sets'};
const st=document.createElement('style');st.textContent=`
.pk{margin:12px 0}.pk .ab{display:flex;align-items:center;justify-content:center;gap:9px;width:100%;border:2px solid var(--court);border-radius:14px;padding:14px 12px;background:var(--card);color:var(--court);font:600 16.5px/1.2 Barlow,system-ui,sans-serif;cursor:pointer}
.pk svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.pk .t{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;color:var(--ink);font-size:15px;line-height:1.4}.pk h4{margin:0 0 10px;font:600 14.5px/1.2 Barlow,sans-serif;color:var(--sub)}
.pk .c{display:flex;justify-content:space-between;align-items:flex-start;gap:14px}.pk .c b{font:700 25px/1.1 var(--num)}.pk .c div:last-child{text-align:right;flex:none}.pk .c small{display:block;font-size:14px;color:var(--sub);margin-top:2px}
.pk ul{margin:12px 0 0;padding:0 0 0 18px}.pk li{margin:4px 0}.pk .v{margin:14px 0 0;border-radius:12px;padding:12px 14px;background:var(--mid2);color:var(--midt)}.pk .v.s{background:var(--ok2);color:var(--okt)}.pk .v b{display:block;font-size:15.5px}
.pk .bs{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:14px}.pk .bs button,.pk .bs a{border:1px solid var(--line);border-radius:11px;background:var(--card);color:var(--ink);font:600 15px/1.2 Barlow,sans-serif;padding:13px 8px;cursor:pointer;text-align:center;text-decoration:none}.pk .bs .p{background:var(--court);border-color:var(--court);color:var(--on)}.pk .bs .so{grid-column:1/-1}
.pk .pie{margin:12px 0 0;font-size:13.5px;color:var(--sub)}`;document.head.appendChild(st);
let D=null,H=null;const S={};
const J=u=>fetch(u+'?'+Date.now()).then(r=>r.ok?r.json():null).catch(()=>null);
const baja=()=>D?Promise.resolve():Promise.all([J('datos/picks'+(EJ?'_ejemplo':'')+'.json'),J('datos/picks_hist.json')]).then(([a,b])=>{D=a;H=(b||[]).filter(x=>x.r===0||x.r===1)});
const lee=()=>{try{const v=JSON.parse(localStorage.getItem('misApuestas')||'[]');return Array.isArray(v)?v:[]}catch(e){return []}},uni=()=>{let v=2;try{v=parseFloat(localStorage.getItem('unidadEur'))||2}catch(e){}return v};
const POR={fisico:['Mejor no apostar','Uno de los dos llega con dudas físicas: pidió al médico o se retiró hace poco.'],cuotas:['Aún no tenemos sus cuotas','Las casas ya pueden haberlas puesto, pero la app las descarga la tarde anterior al partido, sobre las 15:30, y otra vez por la noche. Vuelve a probar entonces.'],datos:['Mejor no apostar','Tenemos muy pocos partidos de alguno de los dos.']};
function marca(){if(!H||H.length<20)return 'Desde el 1 de enero apuntamos todos los picks para ver cómo van de verdad.';
 const g=H.filter(x=>x.r).length,b=H.reduce((a,x)=>a+(x.r?x.cuota-1:-1),0)/H.length*100;return `Van ${g} de ${H.length} acertados. Con 1 € en cada uno: ${b>=0?'+':'−'}${Math.abs(b).toFixed(1).replace('.',',')}%.`}
function dib(el,d){const id=d.id.slice(1);
 if(!S[id]){el.innerHTML='<button type="button" class="ab"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a6 6 0 0 0-3.500 10.900V16h7v-2.100A6 6 0 0 0 12 3zM9.500 19.500h5"/></svg>Recomiéndame un pick</button>';return}
 const s=S[id];if(s.c)return el.innerHTML='<div class="t" role="status">Mirando los números…</div>';
 if(!D)return el.innerHTML='<div class="t"><b>No se ha podido cargar.</b> Comprueba la conexión. <div class="bs"><button type="button" class="so" data-k="re">Reintentar</button></div></div>';
 const L=D[id];if(!Array.isArray(L)||!L.length){const [a,b]=POR[L]||['Sin pick en este partido','Ninguna apuesta entre 1,60 y 2,50 tiene los números a favor en tus casas.'];return el.innerHTML=`<div class="t"><h4>Pick para este partido</h4><div class="c"><div><b>${a}</b></div></div><p style="margin:8px 0 0">${b}</p></div>`}
 const x=L[s.i%L.length],y=!EJ&&lee().find(b=>b.fun==='pick-'+id),av=(d.dataset.s||'').split('|'),mal=x.e<-.07,bien=x.e>=.03;
 el.innerHTML=`<div class="t"><h4>${s.i%L.length?`Opción ${s.i%L.length+1} de ${L.length}`:'Pick para este partido'}</h4><div class="c"><div><b>${esc(x.lab)}</b><small>Debería salir ${Math.round(x.q*100)} de cada 100 veces</small></div><div><b>${n2(x.cuota)}</b><small>${esc(x.casa)}</small></div></div>
 <ul>${x.por.map(p=>`<li>${esc(p)}</li>`).join('')}</ul>
 <p class="v${bien?' s':''}">${bien?'<b>Paga algo más de lo que vale, según el modelo</b>Comprueba la cuota antes: puede ser una casa que se ha quedado atrás. Aún no está demostrado que gane.':mal?'<b>Es lo mejor del partido, pero pagan poco</b>Yo lo dejaría pasar.':'<b>Tiene respaldo, pero no ventaja</b>Picks así aciertan 56 de cada 100 veces y aun así pierden unos 4 céntimos por euro.'}</p>
 ${av[0]?`<p class="pie"><b>En este partido ya hay un aviso del sistema: ${esc(av[0])} a ${esc(av[1]||'')}.</b> Ese va primero y es el que cuenta para tus 2 €.</p>`:''}
 <div class="bs">${y?`<a class="so" href="apuestas.html">Apuntado: ${esc(y.lab)} a ${n2(y.cuota)}</a>`:`${L.length>1?'<button type="button" data-k="ot">Ver otra opción</button>':''}<button type="button" class="p${L.length>1?'':' so'}" data-k="ap">Lo he jugado por 1 €</button>`}</div>
 <p class="pie">${marca()} Va aparte de tus apuestas del sistema.</p></div>`}
function apunta(d,b){if(EJ){b.textContent='Es un ejemplo: no se guarda';return}const id=d.id.slice(1),L=D[id],x=L[S[id].i%L.length],v=lee();if(v.some(z=>z.fun==='pick-'+id))return;
 const t=prompt(`¿A qué cuota has jugado «${x.lab}»?`,n2(x.cuota));if(t==null)return;const o=parseFloat(t.replace(',','.'));if(!(o>1)){b.textContent='Revisa la cuota';return}
 v.push({id:'pick-'+id,fun:'pick-'+id,creado:new Date().toISOString(),mod:Date.now(),mid:id,ini:x.ini,hora:x.hora,t:x.t,c:x.c,s:x.s,a:x.a,b:x.b,tipo:TI[x.fam]||'Otra',k:x.k,jid:x.jid||null,sel:x.sel||null,lin:x.lin??null,lab:x.lab,casa:x.casa,cuota:o,stake:1/uni(),conf:1,nota:'Pick de la app',pj:null,pq:x.q,manual:null,mot:[]});
 try{localStorage.setItem('misApuestas',JSON.stringify(v));document.dispatchEvent(new Event('apuestas'))}catch(e){b.textContent='No se pudo guardar'}}
document.addEventListener('click',e=>{const el=e.target.closest('.pk');if(!el)return;const b=e.target.closest('button');if(!b)return;const d=el.closest('details.pm'),id=d.id.slice(1),k=b.dataset.k;
 if(b.classList.contains('ab')||k==='re'){S[id]={i:0,c:1};dib(el,d);baja().then(()=>{S[id].c=0;dib(el,d)})}else if(k==='ot'){S[id].i++;dib(el,d)}else if(k==='ap'){apunta(d,b);if(!EJ&&lee().some(z=>z.fun==='pick-'+id))dib(el,d)}});
window.Pick={pon(d){if(d.querySelector('.pk')||(!EJ&&!(Date.parse(d.dataset.ini)>Date.now())))return;const r=d.querySelector('[data-rp]')||d.querySelector('.pn[data-p="r"]>*');if(!r)return;const el=document.createElement('div');el.className='pk';r.after(el);dib(el,d)}}})();
