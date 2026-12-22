// Claro u oscuro: por defecto, como tenga puesto el móvil. Se cambia en «Más».
window.Tema=(()=>{const m=matchMedia('(prefers-color-scheme:dark)'),lee=()=>{try{return localStorage.getItem('tema')||'auto'}catch(e){return 'auto'}};
const pon=()=>{const t=lee(),o=t==='osc'||(t==='auto'&&m.matches);document.documentElement.dataset.tema=o?'osc':'cla'};
pon();m.addEventListener('change',pon);addEventListener('storage',pon);
return {lee,cambia(t){try{localStorage.setItem('tema',t)}catch(e){}pon()}}})();
