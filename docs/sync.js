/* Sincronización entre dispositivos (app, móvil, ordenador) con un gist secreto de GitHub.
   Se sincronizan: Mis apuestas (misApuestas), jugadores seguidos (seguidos) y la unidad de stake (unidadEur).
   Configuración en localStorage 'syncCfg' = {t: token con permiso solo para gists, g: id del gist}.
   El "código" para otro dispositivo es base64(token|gist). */
(function(){
 const KEYS=['misApuestas','seguidos','unidadEur','topeFun','notasJug','pronos','llegadas'],API='https://api.github.com/gists',FILE='tenis.json';
 const ls={get:k=>{try{return localStorage.getItem(k)}catch(e){return null}},set:(k,v)=>{try{_set.call(localStorage,k,v)}catch(e){}}};
 const _set=Storage.prototype.setItem;
 let cfg=null;try{cfg=JSON.parse(ls.get('syncCfg')||'null')}catch(e){}
 // cada vez que la página guarda algo nuestro, se apunta la hora y se programa una sincronización
 Storage.prototype.setItem=function(k,v){_set.call(this,k,v);if(this===localStorage&&KEYS.includes(k)){_set.call(this,'syncTs_'+k,String(Date.now()));programa()}};
 let tmr=null;function programa(){if(!cfg)return;clearTimeout(tmr);tmr=setTimeout(()=>sync(),2500)}
 const hdr=()=>({'Authorization':'Bearer '+cfg.t,'Accept':'application/vnd.github+json','Content-Type':'application/json'});
 const leer=k=>{const v=ls.get(k);if(v==null)return null;try{return JSON.parse(v)}catch(e){return v}};
 function local(){const o={ts:{}};for(const k of KEYS){o[k]=leer(k);o.ts[k]=+(ls.get('syncTs_'+k)||0)}return o}
 function mezclaApuestas(L,R,prev){L=L||[];R=R||[];const P=new Set(prev||[]);
  const idL=new Set(L.map(x=>x.id)),idR=new Set(R.map(x=>x.id));
  const borradasL=[...P].filter(i=>!idL.has(i)),borradasR=[...P].filter(i=>!idR.has(i)),fuera=new Set([...borradasL,...borradasR]);
  const M={};for(const x of R)if(!fuera.has(x.id))M[x.id]=x;
  for(const x of L){if(fuera.has(x.id))continue;const r=M[x.id];if(!r||(x.mod||0)>=(r.mod||0))M[x.id]=x}
  return Object.values(M).sort((a,b)=>(a.creado||'').localeCompare(b.creado||''))}
 let ocupado=false;
 async function sync(){if(!cfg||ocupado)return;ocupado=true;estado('Sincronizando…');
  try{const g=await fetch(API+'/'+cfg.g,{headers:hdr(),cache:'no-store'});if(!g.ok)throw new Error('GitHub respondió '+g.status);
   const j=await g.json();let R={};try{R=JSON.parse((j.files[FILE]||{}).content||'{}')}catch(e){}
   R.ts=R.ts||{};const L=local(),prev=leer('syncPrev')||[];
   const N={ts:{}};
   N.misApuestas=mezclaApuestas(L.misApuestas,R.misApuestas,prev);N.ts.misApuestas=Math.max(L.ts.misApuestas,R.ts.misApuestas||0);
   for(const k of ['seguidos','unidadEur','topeFun']){const usaL=L.ts[k]>=(R.ts[k]||0)&&L[k]!=null;N[k]=usaL?L[k]:(R[k]??L[k]);N.ts[k]=Math.max(L.ts[k],R.ts[k]||0)}
   // notas de jugadores: se juntan las de los dos sitios; de cada una vale la última versión (también si se borró)
   // (de cada pronóstico vale el primero, para que no se pueda cambiar después de ver la cuota)
   for(const k of ['notasJug','pronos','llegadas']){const M={};for(const x of [...(R[k]||[]),...(L[k]||[])])if(!M[x.id]||(k==='pronos'?(x.mod||0)<(M[x.id].mod||0):(x.mod||0)>=(M[x.id].mod||0)))M[x.id]=x;
    N[k]=Object.values(M).sort((a,b)=>a.id<b.id?-1:1);N.ts[k]=Math.max(L.ts[k]||0,R.ts[k]||0)}
   // guardar en este dispositivo (sin volver a disparar la sincronización)
   for(const k of KEYS)if(N[k]!=null){_set.call(localStorage,k,typeof N[k]==='string'?N[k]:JSON.stringify(N[k]));_set.call(localStorage,'syncTs_'+k,String(N.ts[k]||0))}
   _set.call(localStorage,'syncPrev',JSON.stringify(N.misApuestas.map(x=>x.id)));
   const cambioR=JSON.stringify({a:N.misApuestas,s:N.seguidos,u:N.unidadEur,tf:N.topeFun??null,n:N.notasJug,p:N.pronos,l:N.llegadas||[]})!==JSON.stringify({a:R.misApuestas||[],s:R.seguidos,u:R.unidadEur,tf:R.topeFun??null,n:R.notasJug||[],p:R.pronos||[],l:R.llegadas||[]});
   if(cambioR){N.dispositivo=navigator.userAgent.slice(0,60);N.guardado=new Date().toISOString();
    const p=await fetch(API+'/'+cfg.g,{method:'PATCH',headers:hdr(),body:JSON.stringify({files:{[FILE]:{content:JSON.stringify(N)}}})});if(!p.ok)throw new Error('GitHub respondió '+p.status)}
   _set.call(localStorage,'syncUlt',new Date().toISOString());estado('Sincronizado '+new Date().toLocaleTimeString('es-ES',{hour:'2-digit',minute:'2-digit'}));
   try{if(window.AndroidBridge&&AndroidBridge.setSeguidos&&N.seguidos)AndroidBridge.setSeguidos(JSON.stringify(Object.keys(N.seguidos)))}catch(e){}
   if(typeof window.trasSync==='function')window.trasSync();document.dispatchEvent(new Event('trasSync'))}
  catch(e){estado('⚠️ No se pudo sincronizar: '+e.message)}
  finally{ocupado=false}}
 function estado(t){window.__syncEstado=t;const el=document.getElementById('syncEstado');if(el)el.textContent=t}
 async function activar(token){token=(token||'').trim();if(!token)throw new Error('Pega la clave de GitHub');
  const r=await fetch(API,{method:'POST',headers:{'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','Content-Type':'application/json'},
   body:JSON.stringify({description:'Modelo tenis: sincronización (no borrar)',public:false,files:{[FILE]:{content:JSON.stringify({ts:{}})}}})});
  if(!r.ok)throw new Error(r.status===401?'La clave no es válida':r.status===403||r.status===404?'La clave no tiene permiso para gists':'GitHub respondió '+r.status);
  const j=await r.json();cfg={t:token,g:j.id};_set.call(localStorage,'syncCfg',JSON.stringify(cfg));_set.call(localStorage,'syncPrev','[]');await sync();return codigo()}
 function codigo(){return cfg?btoa(cfg.t+'|'+cfg.g).replace(/=+$/,''):null}
 async function unir(cod){let s=(cod||'').trim();while(s.length%4)s+='=';let t,g;try{[t,g]=atob(s).split('|')}catch(e){}
  if(!t||!g)throw new Error('El código no es correcto');
  const r=await fetch(API+'/'+g,{headers:{'Authorization':'Bearer '+t,'Accept':'application/vnd.github+json'}});if(!r.ok)throw new Error('No se pudo abrir con ese código ('+r.status+')');
  cfg={t,g};_set.call(localStorage,'syncCfg',JSON.stringify(cfg));_set.call(localStorage,'syncPrev','[]');await sync()}
 function quitar(){cfg=null;try{localStorage.removeItem('syncCfg')}catch(e){}estado('Sincronización desactivada en este dispositivo')}
 window.Sync={sync,activar,unir,codigo,quitar,activo:()=>!!cfg};
 if(cfg){sync();document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')sync()});setInterval(()=>{if(document.visibilityState==='visible')sync()},120000)}
})();
