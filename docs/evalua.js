// Cómo acabó cada apuesta guardada. Lo usan Apuestas y el tope mensual de diversión (tope.js)
(()=>{let CIERRES={},CAMP={};
function sets(r){return (r||'').split(' ').map(x=>x.match(/^(\d+)-(\d+)/)).filter(Boolean).map(m=>[+m[1],+m[2]])}
function evalua(b){ // el resultado manual manda, pero el CLV se calcula igual
 const r=evaluaAuto(b);return b.manual?{...r,res:b.manual,nota:null}:r}
function evaluaAuto(b){ // devuelve {res:'W'|'L'|'P'|null, clv}
 if(b.combi){const E=b.legs.map(x=>evalua(x));
  if(E.some(e=>e.res==='L'))return {res:'L',clv:clvCombi(b,E),legs:E};
  if(E.some(e=>!e.res))return {res:null,clv:null,legs:E,nota:`${E.filter(e=>e.res).length} de ${E.length} resueltas`};
  if(E.every(e=>e.res==='P'))return {res:'P',clv:null,legs:E};
  return {res:'W',clv:clvCombi(b,E),legs:E}}
 if(b.camp){const x=CAMP[b.camp.k],j=b.camp.j;if(!x)return {res:null,clv:null}; // campeón o finalista de un torneo
  if(b.camp.t==='final'){if(x.f.includes(j))return {res:'W',clv:null};return x.el.includes(j)||x.c||x.f.length>1?{res:'L',clv:null}:{res:null,clv:null,nota:'Sigue en el torneo'}}
  return x.c?{res:x.c===j?'W':'L',clv:null}:x.el.includes(j)?{res:'L',clv:null}:{res:null,clv:null,nota:'Sigue en el torneo'}}
 const x=CIERRES[b.mid];if(!x)return {res:null,clv:null};
 if(x.e==='walkover')return {res:'P',clv:null,nota:'no se jugó'};
 const S=sets(x.r);if(!S.length)return {res:null,clv:null};
 const gw=S.reduce((a,s)=>a+s[0],0),gp=S.reduce((a,s)=>a+s[1],0),soy=b.jid===x.g;
 let res=null,clv=null;
 if(b.k==='g0'||b.k==='g1'){res=soy?'W':'L';const[c1,c2]=x.c;if(c1&&c2){const q=(1/c1)/(1/c1+1/c2);clv=b.cuota*(soy?q:1-q)-1}}
 else if(b.k==='s0'||b.k==='s1'){const ganaSet1Ganador=S[0][0]>S[0][1];res=(ganaSet1Ganador===soy)?'W':'L';
  if(x.s1&&x.s1[x.g]&&x.s1[x.p]){const o=x.s1[b.jid],ot=x.s1[b.jid===x.g?x.p:x.g];clv=b.cuota*((1/o)/(1/o+1/ot))-1}}
 else if(b.k==='u25'||b.k==='o25'){const dos=S.length===2;res=(b.sel==='under')===dos?'W':'L';
  if(x.s25&&x.s25.over&&x.s25.under){const o=x.s25[b.sel],ot=x.s25[b.sel==='under'?'over':'under'];clv=b.cuota*((1/o)/(1/o+1/ot))-1}}
 else if(b.k==='h0'||b.k==='h1'){const mio=soy?gw:gp,otro=soy?gp:gw,v=mio-otro+b.lin;res=v>0?'W':v<0?'L':'P';
  if(x.h){const p1=b.jid===x.h.p1,L=String(p1?b.lin:-b.lin),o=x.h.l[L];if(o&&o[0]&&o[1]){const q1=(1/o[0])/(1/o[0]+1/o[1]);clv=b.cuota*(p1?q1:1-q1)-1}}}
 else if(b.k==='to'||b.k==='tu'){const t=gw+gp;res=t===b.lin?'P':((t>b.lin)===(b.sel==='over')?'W':'L');
  if(x.t){const o=x.t[String(b.lin)];if(o&&o[0]&&o[1]){const qo=(1/o[0])/(1/o[0]+1/o[1]);clv=b.cuota*(b.sel==='over'?qo:1-qo)-1}}}
 if(x.e==='retirada'&&res)return {res:null,clv,nota:'retirada: márcala tú según tu casa'};
 return {res,clv}}
function cuotaEf(b,E){ // las selecciones nulas salen de la combinada: se divide la cuota total por la suya
 if(!b.combi||!E)return b.cuota;return b.legs.reduce((q,x,i)=>E[i]&&E[i].res==='P'?q/x.cuota:q,b.cuota)}
function clvCombi(b,E){if(!E.every(e=>e.clv!=null))return null;const prod=b.legs.reduce((a,x)=>a*x.cuota,1);
 return (b.cuota/prod)*E.reduce((a,e)=>a*(1+e.clv),1)-1}
function ben(b,res,E){return res==='W'?(cuotaEf(b,E)-1)*b.stake:res==='L'?-b.stake:0}
window.Evalua={evalua,ben,datos(d){if(d.cierres)CIERRES=d.cierres;if(d.camp)CAMP=d.camp}}})();
