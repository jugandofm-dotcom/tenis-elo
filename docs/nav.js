// Barra de navegación común a todas las páginas (abajo, al alcance del pulgar)
(()=>{const P=location.pathname.split('/').pop()||'index.html';
const I={lista:'<path d="M4 6h16M4 12h16M4 18h10"/>',aviso:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4"/>',apu:'<path d="M5 4h14v16l-3.5-2-3.5 2-3.5-2L5 20zM9 9h6M9 13h6"/>',jug:'<circle cx="12" cy="8" r="3.5"/><path d="M5 20c.6-4 3.4-6 7-6s6.400 2 7 6"/>',mas:'<circle cx="5.500" cy="12" r="1.300"/><circle cx="12" cy="12" r="1.300"/><circle cx="18.500" cy="12" r="1.300"/>'};
const T=[['index.html','Partidos','lista'],['avisos.html','Avisos','aviso'],['apuestas.html','Apuestas','apu'],['jugadores.html','Jugadores','jug'],['','Más','mas']];
const M=[['pronosticos.html','Tus pronósticos','Pronostica sin ver las cuotas y mide tu ojo'],['torneo.html','Torneos','Resultados, próximos partidos y jugadores'],['sistema.html','¿Funciona el sistema?','Resultados de las señales y reglas de la prueba'],['directo.html','Calculadora en directo','Cuota justa según el marcador'],['ranking.html','Ranking','Todos los jugadores por valoración'],['calculadora.html','Simular un partido','Elige dos jugadores y mira los mercados']];
const act=a=>a===P||(a==='index.html'&&(/^chuleta-|^partido|^ejemplo/.test(P)));
const st=document.createElement('style');st.textContent=`
body{padding-bottom:calc(74px + env(safe-area-inset-bottom))!important}
header.app nav,header.top nav,div.top:has(>a[href="index.html"]),header.top:has(>nav:only-child){display:none!important}
#nv{position:fixed;left:0;right:0;bottom:0;z-index:50;background:#fff;border-top:1px solid #dde3ea;padding:0 0 env(safe-area-inset-bottom);font-family:Barlow,system-ui,sans-serif}
#nv .in{max-width:620px;margin:0 auto;display:grid;grid-template-columns:repeat(5,1fr)}
#nv a,#nv button{position:relative;display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 2px 7px;font-family:inherit;font-size:12px;font-weight:600;line-height:1.2;color:#5b6778;text-decoration:none;background:none;border:0;cursor:pointer;min-height:56px}
#nv svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.900;stroke-linecap:round;stroke-linejoin:round}
#nv .on{color:#1e4fa8}#nv .on::before{content:"";position:absolute;top:-1px;left:22%;right:22%;height:3px;border-radius:0 0 3px 3px;background:#1e4fa8}
#nv i{position:absolute;top:4px;left:calc(50% + 6px);min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:#138a5a;color:#fff;font:700 11.500px/18px Barlow,sans-serif;text-align:center}
#nv a:focus-visible,#nv button:focus-visible,#nvm a:focus-visible{outline:3px solid #1e4fa8;outline-offset:-3px}
#nvm{position:fixed;inset:0;z-index:49;background:rgba(18,32,51,.45);display:flex;align-items:flex-end;justify-content:center}#nvm[hidden]{display:none}
#nvm div{width:100%;max-width:620px;background:#fff;border-radius:18px 18px 0 0;padding:8px 8px calc(72px + env(safe-area-inset-bottom));font-family:Barlow,system-ui,sans-serif}
#nvm a{display:block;padding:12px 14px;border-radius:12px;color:#122033;text-decoration:none;font-size:16.500px;font-weight:600}#nvm a small{display:block;font-weight:400;font-size:13.500px;color:#5b6778}
#nvm a+a{border-top:1px solid #eef1f5}`;document.head.appendChild(st);
const n=document.createElement('nav');n.id='nv';n.setAttribute('aria-label','Secciones');
n.innerHTML='<div class="in">'+T.map(([h,t,i])=>{const s=`<svg viewBox="0 0 24 24" aria-hidden="true">${I[i]}</svg>${t}`;const on=h?act(h):M.some(m=>m[0]===P);
 return h?`<a href="${h}" class="${on?'on':''}" ${on?'aria-current="page"':''}>${s}</a>`:`<button type="button" class="${on?'on':''}" aria-expanded="false" id="nvb">${s}</button>`}).join('')+'</div>';
const m=document.createElement('div');m.id='nvm';m.hidden=true;m.innerHTML='<div>'+M.map(([h,t,d])=>`<a href="${h}">${t}<small>${d}</small></a>`).join('')+'</div>';
document.body.append(m,n);const b=document.getElementById('nvb'),ab=v=>{m.hidden=!v;b.setAttribute('aria-expanded',v)};
b.onclick=()=>ab(m.hidden);m.onclick=e=>{if(e.target===m)ab(false)};addEventListener('keydown',e=>{if(e.key==='Escape')ab(false)});
fetch('alertas.json?'+Date.now()).then(r=>r.json()).then(d=>{const k=(d.dinero||[]).filter(a=>Date.parse(a.inicio)>Date.now()&&a.id.startsWith('c-')).length;
 if(k)n.querySelector('a[href="avisos.html"]').insertAdjacentHTML('beforeend',`<i>${k}</i>`)}).catch(()=>{})})();
