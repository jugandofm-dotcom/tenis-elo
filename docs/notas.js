// Notas propias de cada jugador: se guardan en este dispositivo (y se sincronizan con sync.js)
// Cada nota: {id, j: id del jugador, n: nombre, f: fecha, c: [etiquetas], t: texto, s: -1 en contra | 0 | 1 a favor, mod, x: 1 si se borró}
(()=>{const K='notasJug',DIAS=45;
const T={molestias:['🤕 Molestias',-1],flojo:['🎾 Saca flojo',-1],cansado:['🥵 Cansado',-1],ganas:['😑 Sin ganas',-1],fino:['🔥 Muy fino',1],fisico:['💪 Entero de físico',1]};
const todas=()=>{try{const v=JSON.parse(localStorage.getItem(K)||'[]');return Array.isArray(v)?v:[]}catch(e){return []}};
const vivas=()=>todas().filter(x=>!x.x);
const esc=t=>String(t??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const hoy=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`};
const dias=f=>Math.round((Date.parse(hoy())-Date.parse(f))/864e5);
const guarda=L=>{try{localStorage.setItem(K,JSON.stringify(L));return true}catch(e){return false}};
const txt=x=>[...(x.c||[]).map(k=>T[k]?T[k][0]:k),x.t].filter(Boolean).join(' · ');
const cuando=f=>{const d=dias(f);return d<=0?'hoy':d===1?'ayer':d<31?`hace ${d} días`:`${f.slice(8)}/${f.slice(5,7)}/${f.slice(2,4)}`};
const de=(j,max)=>vivas().filter(x=>x.j===j&&(max==null||dias(x.f)<=max)).sort((a,b)=>b.id<a.id?-1:1);
const css=document.createElement('style');css.textContent=`
.nt{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px 14px;margin:12px 0;font-size:15px;line-height:1.45;color:var(--ink)}
.nt h4{margin:0 0 4px;font:700 19px/1.2 "Barlow Condensed","Arial Narrow",sans-serif}.nt p{margin:4px 0;color:var(--sub);font-size:14px}
.nt ul{list-style:none;margin:6px 0;padding:0}.nt li{display:flex;gap:8px;align-items:flex-start;padding:8px 0;border-top:1px solid var(--line2)}.nt li>div{flex:1;min-width:0;overflow-wrap:anywhere}.nt li small{display:block;color:var(--sub);font-size:13px}
.nt li button{background:none;border:0;color:var(--sub);font-size:20px;line-height:1;padding:8px 10px;margin:-6px -8px 0 0;cursor:pointer}
.nt .bs{display:flex;gap:8px;margin-top:8px}.nt .bs button{flex:1;min-width:0;border:1px solid var(--court);color:var(--court);background:var(--card);border-radius:10px;padding:11px 8px;font:600 14.5px/1.2 Barlow,system-ui,sans-serif;cursor:pointer;overflow:hidden;text-overflow:ellipsis}
.nt .bs button.ok{background:var(--court);color:var(--on)}.nt .cs{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0}.nt .cs button{border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:18px;padding:8px 12px;font:500 14px/1.2 Barlow,system-ui,sans-serif;cursor:pointer}.nt .cs button.on{background:var(--court);border-color:var(--court);color:var(--on)}
.nt textarea{width:100%;box-sizing:border-box;font:16px/1.4 Barlow,system-ui,sans-serif;padding:9px;border:1px solid var(--line);border-radius:10px;resize:vertical}.nt label{display:block;font-size:13.5px;font-weight:600;color:var(--sub);margin:8px 0 2px}
.nt button:focus-visible,.nt textarea:focus-visible{outline:3px solid var(--court);outline-offset:2px}.nm .ntm{font-style:normal;margin-left:3px}`;document.head.appendChild(css);
function pinta(el){const J=JSON.parse(el.dataset.j),L=J.flatMap(([id])=>de(id)).sort((a,b)=>b.id<a.id?-1:1).slice(0,8),v=J.length>1;
 el.innerHTML=`<div class="nt"><h4>Tus notas</h4>${L.length?`<ul>${L.map(x=>`<li><div>${x.s<0?'👎 ':x.s>0?'👍 ':''}${v?`<b>${esc(x.n)}</b>: `:''}${esc(txt(x))}<small>${cuando(x.f)}</small></div><button type="button" data-borra="${esc(x.id)}" aria-label="Borrar esta nota">×</button></li>`).join('')}</ul>`:'<p>Si ves un partido suyo, apunta lo que te llame la atención. Saldrá aquí la próxima vez que juegue.</p>'}
 <div class="bs">${J.map(([id,n])=>`<button type="button" data-nueva="${esc(id)}">${v?'Apuntar de '+esc(n):'Apuntar una nota'}</button>`).join('')}</div></div>`}
function forma(el,id){const n=(JSON.parse(el.dataset.j).find(x=>x[0]===id)||[])[1]||'';
 el.innerHTML=`<div class="nt" data-id="${esc(id)}" data-n="${esc(n)}"><h4>Nota sobre ${esc(n)}</h4><div class="cs">${Object.entries(T).map(([k,[t]])=>`<button type="button" data-c="${k}" aria-pressed="false">${t}</button>`).join('')}</div>
 <label for="ntt">Con tus palabras (opcional)</label><textarea id="ntt" rows="2" maxlength="300" placeholder="Ej.: cojeaba del pie izquierdo en el tercer set"></textarea>
 <label>Para su próximo partido, esto…</label><div class="cs"><button type="button" data-s="-1">👎 va en su contra</button><button type="button" data-s="0">Ni una cosa ni otra</button><button type="button" data-s="1">👍 va a su favor</button></div>
 <p class="er" hidden style="color:var(--ko)">Toca una etiqueta o escribe algo.</p><div class="bs"><button type="button" data-cancela>Cancelar</button><button type="button" class="ok" data-guarda>Guardar nota</button></div></div>`}
const marca=(q,s)=>{q.querySelectorAll('[data-s]').forEach(b=>b.classList.toggle('on',+b.dataset.s===s))};
document.addEventListener('click',ev=>{const b=ev.target.closest('.ntj button');if(!b)return;const el=b.closest('.ntj'),q=el.firstElementChild,d=b.dataset;ev.preventDefault();
 if(d.nueva)return forma(el,d.nueva);if('cancela' in d)return pinta(el);
 if(d.c){q.querySelector('.er').hidden=true;b.classList.toggle('on');b.setAttribute('aria-pressed',b.classList.contains('on'));if(!q.dataset.man){const s=[...q.querySelectorAll('[data-c].on')].reduce((a,x)=>a+T[x.dataset.c][1],0);marca(q,q.querySelector('[data-c].on')?Math.sign(s):NaN)}return}
 if(d.s!=null){q.dataset.man=1;return marca(q,+d.s)}
 if(d.borra){if(b.dataset.seg){guarda(todas().map(x=>x.id===d.borra?{id:x.id,j:x.j,x:1,mod:Date.now()}:x));return todo()}b.dataset.seg=1;b.textContent='Borrar';b.style.cssText='font-size:14px;color:var(--ko);font-weight:600';setTimeout(()=>{if(b.isConnected){delete b.dataset.seg;b.textContent='×';b.style.cssText=''}},3000);return}
 if('guarda' in d){const c=[...q.querySelectorAll('[data-c].on')].map(x=>x.dataset.c),t=q.querySelector('textarea').value.trim(),s=q.querySelector('[data-s].on');
  if(!c.length&&!t){q.querySelector('.er').hidden=false;return}
  const m=Date.now(),ok=guarda([...todas(),{id:m.toString(36)+Math.random().toString(36).slice(2,5),j:q.dataset.id,n:q.dataset.n,f:el.dataset.f||hoy(),c,t,s:s?+s.dataset.s:0,mod:m}]);
  if(!ok){const e=q.querySelector('.er');e.textContent='No se ha podido guardar en este dispositivo.';e.hidden=false;return}todo()}});
function todo(){document.querySelectorAll('.ntj').forEach(el=>{if(!el.querySelector('textarea')||!el.querySelector('textarea').value||document.activeElement!==el.querySelector('textarea'))pinta(el)});
 document.querySelectorAll('details.pm[data-ids]').forEach(d=>{const ids=d.dataset.ids.split(',');d.querySelectorAll('summary .pl').forEach((pl,i)=>{const nm=pl.querySelector('.nm');let k=nm&&nm.querySelector('.ntm');const hay=ids[i]&&de(ids[i],DIAS).length;
  if(hay&&!k&&nm)nm.insertAdjacentHTML('beforeend','<i class="ntm" title="Tienes una nota">📝</i>');else if(!hay&&k)k.remove()})});
 document.dispatchEvent(new Event('notas'))}
const caja=(J,f)=>`<div class="ntj"${f?` data-f="${esc(f)}"`:''} data-j="${esc(JSON.stringify(J))}"></div>`;
window.Notas={caja,de,txt,cuando,todas:vivas,pinta:todo,DIAS};
document.addEventListener('trasSync',()=>{if(![...document.querySelectorAll('.ntj textarea')].length)todo()});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',todo);else todo()})();
