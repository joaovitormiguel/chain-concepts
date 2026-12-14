const $=id=>document.getElementById(id);
function bez(x1,y1,x2,y2){const A=(a,b)=>1-3*b+3*a,B=(a,b)=>3*b-6*a,C=a=>3*a,f=(t,a,b)=>((A(a,b)*t+B(a,b))*t+C(a))*t;return x=>{if(x<=0)return 0;if(x>=1)return 1;let lo=0,hi=1,t=x;for(let i=0;i<30;i++){const v=f(t,x1,x2);if(Math.abs(v-x)<1e-5)break;if(v<x)lo=t;else hi=t;t=(lo+hi)/2;}return f(t,y1,y2);};}
const E=bez(.9,0,.08,1),O=bez(.12,1,.2,1);
const p=(t,a,b)=>Math.min(1,Math.max(0,(t-a)/(b-a))),L=(a,b,k)=>a+(b-a)*k;
const PH={sourcing:['renders/stages/sourcing.jpg','renders/D-chevrons-bluehour.jpg'],booking:['renders/stages/booking.jpg','renders/C-nightstand.jpg'],tracking:['renders/stages/tracking.jpg','renders/D-chevrons-bluehour.jpg'],comms:['renders/B-cab-214am.jpg'],exceptions:['renders/E-dock-conversation.jpg'],docs:['renders/stages/documentation.jpg','renders/C-nightstand.jpg'],dock:['renders/A-dock-214am.jpg']};
const mk=([src,fb],cls)=>{const i=new Image();if(cls)i.className=cls;if(fb)i.onerror=()=>{i.onerror=null;i.src=fb;};i.src=src;return i;};
const el=(parent,cls,html)=>{const d=document.createElement('div');if(cls)d.className=cls;if(html!=null)d.innerHTML=html;parent.appendChild(d);return d;};
const box=(e,x,y,w,h,r,rot=0,sc=1,extra='')=>{e.style.width=w+'px';e.style.height=h+'px';e.style.borderRadius=r+'px';e.style.transform=`translate(${x-w/2}px,${y-h/2}px) ${extra} rotate(${rot}deg) scale(${sc})`;};
const circ=(e,x,y,R)=>{e.style.transform=`translate(${x}px,${y}px) scale(${R/50})`;e.style.opacity=R>0?1:0;};
const MARK='<div class="goldg"></div><svg viewBox="0 16 96 96"><path d="M29.5349 35.7275C32.5019 33.6502 36.5909 34.3712 38.6686 37.3379L45.9811 47.7812L35.4792 55.1367C32.5121 57.2144 31.7912 61.3033 33.8688 64.2705L43.1081 77.4658L38.5681 80.6455C35.6009 82.7231 31.511 82.0022 29.4333 79.0351L12.8806 55.3955C10.803 52.4283 11.5238 48.3384 14.4909 46.2607L29.5349 35.7275Z"/><path d="M38.6953 65.3609C36.6176 62.3937 37.3388 58.304 40.306 56.2263L55.3492 45.6929C58.3164 43.6153 62.4061 44.3364 64.4838 47.3036L81.0363 70.943C83.1139 73.9102 82.3928 77.9999 79.4256 80.0775L64.3823 90.611C61.4151 92.6886 57.3255 91.9675 55.2478 89.0003L38.6953 65.3609Z"/></svg>';
const markAt=(e,x,y,sc)=>{e.style.transform=`translate(${x-150}px,${y-150}px) scale(${sc})`;e.style.opacity=sc>0.001?1:0;};
function boot(T,W,H,render){
  if(location.search.includes('shot'))document.body.classList.add('shot');
  const st=$('stage'),f=$('frame');st.style.width=W+'px';st.style.height=H+'px';f.style.setProperty('--ar',W/H);
  let cur=0,last=null,playing=true;const scrub=$('scrub'),clock=$('clock'),pl=$('play');scrub.max=T;
  const show=ms=>{cur=((ms%T)+T)%T;render(cur/1000);scrub.value=cur;clock.textContent=(cur/1000).toFixed(1)+'s';};
  const tick=now=>{if(last!=null&&playing)show(cur+(now-last));last=now;requestAnimationFrame(tick);};
  window.seek=ms=>{playing=false;pl.textContent='Play';show(ms);};
  pl.onclick=()=>{playing=!playing;pl.textContent=playing?'Pause':'Play';};
  scrub.oninput=()=>{playing=false;pl.textContent='Play';show(+scrub.value);};
  const fit=()=>{st.style.transform=`scale(${f.clientWidth/W})`;};addEventListener('resize',fit);fit();show(0);requestAnimationFrame(tick);
  const qt=new URLSearchParams(location.search).get('t');if(qt!=null)window.seek(+qt);
}
