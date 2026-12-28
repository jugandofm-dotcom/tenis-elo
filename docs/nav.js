// Barra de navegación común a todas las páginas (abajo, al alcance del pulgar)
(()=>{const P=location.pathname.split('/').pop()||'index.html';
const I={lista:'<path d="M4 6h16M4 12h16M4 18h10"/>',aviso:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4"/>',apu:'<path d="M5 4h14v16l-3.5-2-3.5 2-3.5-2L5 20zM9 9h6M9 13h6"/>',jug:'<circle cx="12" cy="8" r="3.5"/><path d="M5 20c.6-4 3.4-6 7-6s6.400 2 7 6"/>',mas:'<circle cx="5.500" cy="12" r="1.300"/><circle cx="12" cy="12" r="1.300"/><circle cx="18.500" cy="12" r="1.300"/>'};
const T=[['index.html','Partidos','lista'],['avisos.html','Avisos','aviso'],['apuestas.html','Apuestas','apu'],['jugadores.html','Jugadores','jug'],['','Más','mas']];
const M=[['fun.html','Fun del día','Una combinada de 1 € para seguir los partidos'],['pronosticos.html','Tus pronósticos','Pronostica sin ver las cuotas y mide tu ojo'],['torneo.html','Torneos','Resultados, próximos partidos y jugadores'],['sistema.html','¿Funciona el sistema?','Resultado de todos los avisos y tus reglas'],['directo.html','Calculadora en directo','Cuota justa según el marcador'],['calculadora.html','Simular un partido','Elige dos jugadores y mira la cuota justa']];
const act=a=>a===P||(a==='index.html'&&(/^partido|^ejemplo/.test(P)));
const st=document.createElement('style');st.textContent=`
body{padding-bottom:calc(74px + env(safe-area-inset-bottom))!important}
header.app nav,header.top nav,div.top:has(>a[href="index.html"]),header.top:has(>nav:only-child){display:none!important}
#nv{position:fixed;left:0;right:0;bottom:0;z-index:50;background:var(--card);border-top:1px solid var(--line);padding:0 0 env(safe-area-inset-bottom);font-family:Barlow,system-ui,sans-serif}
#nv .in{max-width:620px;margin:0 auto;display:grid;grid-template-columns:repeat(5,1fr)}
#nv a,#nv button{position:relative;display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 2px 7px;font-family:inherit;font-size:12px;font-weight:600;line-height:1.2;color:var(--sub);text-decoration:none;background:none;border:0;cursor:pointer;min-height:56px}
#nv svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.900;stroke-linecap:round;stroke-linejoin:round}
#nv .on{color:var(--court)}#nv .on::before{content:"";position:absolute;top:-1px;left:22%;right:22%;height:3px;border-radius:0 0 3px 3px;background:var(--court)}
#nv i{position:absolute;top:4px;left:calc(50% + 6px);min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:var(--ok);color:var(--on);font:700 11.500px/18px Barlow,sans-serif;text-align:center}
#nv a:focus-visible,#nv button:focus-visible,#nvm a:focus-visible{outline:3px solid var(--court);outline-offset:-3px}
#nvm{position:fixed;inset:0;z-index:49;background:rgba(18,32,51,.45);display:flex;align-items:flex-end;justify-content:center}#nvm[hidden]{display:none}
#nvm div{width:100%;max-width:620px;background:var(--card);border-radius:18px 18px 0 0;padding:8px 8px calc(72px + env(safe-area-inset-bottom));font-family:Barlow,system-ui,sans-serif}
#nvm a{display:block;padding:12px 14px;border-radius:12px;color:var(--ink);text-decoration:none;font-size:16.500px;font-weight:600}#nvm a small{display:block;font-weight:400;font-size:13.500px;color:var(--sub)}
#nvt{display:grid;grid-template-columns:auto 1fr 1fr 1fr;gap:4px;align-items:center;margin:10px 8px;font-size:14.5px}#nvt span{font-weight:600;color:var(--sub);padding:0 8px 0 6px}#nvt button{font:600 14px Barlow,sans-serif;border:0;border-radius:10px;padding:11px 4px;background:var(--soft);color:var(--ink);cursor:pointer}#nvt button.on{background:var(--court);color:var(--on)}
#nvm a+a{border-top:1px solid var(--line2)}`;document.head.appendChild(st);
const n=document.createElement('nav');n.id='nv';n.setAttribute('aria-label','Secciones');
n.innerHTML='<div class="in">'+T.map(([h,t,i])=>{const s=`<svg viewBox="0 0 24 24" aria-hidden="true">${I[i]}</svg>${t}`;const on=h?act(h):M.some(m=>m[0]===P);
 return h?`<a href="${h}" class="${on?'on':''}" ${on?'aria-current="page"':''}>${s}</a>`:`<button type="button" class="${on?'on':''}" aria-expanded="false" id="nvb">${s}</button>`}).join('')+'</div>';
const m=document.createElement('div');m.id='nvm';m.hidden=true;m.innerHTML='<div>'+M.map(([h,t,d])=>`<a href="${h}">${t}<small>${d}</small></a>`).join('')+'<p id="nvt"><span>Aspecto</span>'+[['auto','Automático'],['cla','Claro'],['osc','Oscuro']].map(([k,t])=>`<button type="button" data-t="${k}">${t}</button>`).join('')+'</p></div>';
document.body.append(m,n);const b=document.getElementById('nvb'),ab=v=>{m.hidden=!v;b.setAttribute('aria-expanded',v)};
b.onclick=()=>ab(m.hidden);const pt=()=>m.querySelectorAll('#nvt button').forEach(x=>{const o=window.Tema&&Tema.lee()===x.dataset.t;x.classList.toggle('on',o);x.setAttribute('aria-pressed',!!o);x.onclick=()=>{Tema.cambia(x.dataset.t);pt()}});pt();m.onclick=e=>{if(e.target===m)ab(false)};addEventListener('keydown',e=>{if(e.key==='Escape')ab(false)});
fetch('alertas.json?'+Date.now()).then(r=>r.json()).then(d=>{const k=[...(d.dinero||[]),...(d.noche||[])].filter(a=>Date.parse(a.inicio)>Date.now()&&a.id.startsWith('c-')).length;
 if(k)n.querySelector('a[href="avisos.html"]').insertAdjacentHTML('beforeend',`<i>${k}</i>`)}).catch(()=>{})})();
