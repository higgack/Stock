"""🧪 실험실 화면 — `lab.html`. 모형과 회사 자료는 `bot.lab`, 3D 는 레포에 넣어 둔 three.js(MIT, `bot/vendor`)가 그린다."""
from __future__ import annotations

import html
import shutil
from pathlib import Path

from bot import chain_page as cp
from bot.ideas import CSS as BOX

PAGE = "lab.html"
LIB = "three-0.170.0.module.min.js"

CSS = """
.lb-new li{margin:0 0 12px}.lb-mk{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0 0}
.lb-mk button{font:inherit;font-size:13px;padding:6px 12px;border:1px solid var(--border);border-radius:8px;background:var(--card);color:var(--text);cursor:pointer}.lb-mk button:disabled{opacity:.5;cursor:default}
.lb-seg{display:flex;flex-wrap:wrap;gap:8px 18px;margin:0 0 14px}
.lb-grp{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.lb-grp>small{color:var(--muted);font-size:12px;margin-right:2px}
.lb-seg button,.lb-parts button{border:1px solid var(--border);background:var(--card);color:inherit;font:inherit;font-size:13px;border-radius:999px;padding:6px 13px;cursor:pointer}
.lb-seg button.on{background:var(--accent);border-color:var(--accent);color:var(--bg);font-weight:600}
.lb-two{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:14px;align-items:start}
.lb-view{position:relative;border:1px solid var(--border);border-radius:14px;background:var(--card);overflow:hidden}
.lb-view canvas{display:block;width:100%;height:auto;touch-action:pan-y;cursor:grab}
.lb-zoom{position:absolute;right:10px;top:10px;display:flex;gap:6px}
.lb-zoom button{width:34px;height:34px;border:1px solid var(--border);border-radius:9px;background:var(--card);color:inherit;font:inherit;font-size:16px;cursor:pointer}
.lb-tip{position:absolute;pointer-events:none;background:var(--strong);color:var(--bg);font-size:12px;border-radius:7px;padding:4px 9px;transform:translate(-50%,-140%);white-space:nowrap}
.lb-ctl{padding:10px 14px;border-top:1px solid var(--border)}
.lb-ctl input[type=range]{width:100%;accent-color:var(--accent)}
.lb-ctl label{font-size:13px;color:var(--muted)}
.lb-step{display:flex;align-items:center;gap:10px}
.lb-step button{flex:none;border:1px solid var(--accent);background:none;color:var(--accent);font:inherit;font-weight:600;font-size:13px;border-radius:9px;padding:7px 13px;cursor:pointer}
.lb-step button:disabled{opacity:.4;cursor:default}
.lb-step div{flex:1;min-width:0;font-size:14px;line-height:1.55}
.lb-step small{display:block;color:var(--muted);font-size:13px}
.lb-parts{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 0}
.lb-parts button{font-size:12.5px;padding:4px 11px}
.lb-parts button.on{border-color:var(--accent);color:var(--accent);font-weight:600;background:var(--sel)}
.lb-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
.lb-info h2{margin:0 0 4px;font-size:18px;color:var(--strong)}
.lb-info p{margin:0 0 8px;line-height:1.65;font-size:14px}
.lb-info h3{margin:14px 0 4px;font-size:14px;color:var(--strong)}
.lb-nw{border-top:1px solid var(--border);padding:7px 0;font-size:14px}
.lb-nw small{color:var(--muted);margin-left:4px}
.lb-nw p{margin:2px 0 0;line-height:1.55}
.lb-co{display:flex;justify-content:space-between;gap:10px;align-items:baseline;border-top:1px solid var(--border);padding:7px 0;font-size:14px}
.lb-co small{color:var(--muted);margin-left:6px}
.lb-co span{flex:none;font-variant-numeric:tabular-nums}
.lb-heat{display:flex;gap:7px;align-items:center;font-size:13px;color:var(--muted);margin:10px 0 0;cursor:pointer}
@media(max-width:820px){.lb-two{grid-template-columns:minmax(0,1fr)}.lb-seg{gap:7px}.lb-grp{width:100%;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}.lb-grp>*{flex:none}}
"""

JS = r"""
import * as T from './vendor/LIBNAME';
const S=JSON.parse(document.getElementById('data').textContent),$=i=>document.getElementById(i);
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches,M0={KR:'한국',US:'미국',TW:'대만',JP:'일본',CN:'중국·홍콩',EU:'유럽'};
let cur=null,step=1,open=0,sel='',heat=false,yaw=.7,pitch=.45,zoom=1,spin=!calm,items=[],want=true;
let ren=null;try{ren=new T.WebGLRenderer({canvas:$('cv'),antialias:true,alpha:true})}catch(e){$('cv').style.display='none';$('no3d').hidden=false}
const scene=new T.Scene(),cam=new T.PerspectiveCamera(32,1.35,.1,400),root=new T.Group(),ray=new T.Raycaster();
scene.add(root,new T.HemisphereLight(0xffffff,0x8a93a5,2.1));
const sun=new T.DirectionalLight(0xffffff,2.2);sun.position.set(9,18,12);scene.add(sun);const back=new T.DirectionalLight(0xffffff,.7);back.position.set(-12,6,-10);scene.add(back);
const GEO={box:new T.BoxGeometry(1,1,1),cyl:new T.CylinderGeometry(.5,.5,1,28),ball:new T.SphereGeometry(.5,18,12),cone:new T.ConeGeometry(.5,1,28),frus:new T.CylinderGeometry(.3,.5,1,28),ring:new T.TorusGeometry(.4,.1,14,40),hoop:new T.TorusGeometry(.46,.04,10,48),
  wedge:bend((p,i)=>{if(p.getX(i)>0)p.setZ(i,0)}),trap:bend((p,i)=>{if(p.getY(i)>0){p.setX(i,p.getX(i)*.62);p.setZ(i,p.getZ(i)*.86)}})},EDGE={};
for(const k of ['box','wedge','trap'])EDGE[k]=new T.EdgesGeometry(GEO[k]);
function bend(f){const g=new T.BoxGeometry(1,1,1),p=g.attributes.position;for(let i=0;i<p.count;i++)f(p,i);g.computeVertexNormals();return g}
function state(o,n){let r={p:o.p,s:o.s,o:o.o==null?1:o.o};for(const k of Object.keys(o.a||{}).map(Number).sort((a,b)=>a-b))if(k<=n)r=Object.assign({},r,o.a[k]);return r}
const inStep=o=>!o.st||(step>=o.st[0]&&step<=o.st[1]);
function heatColor(p){if(p.med==null)return '#8c93a0';const t=Math.max(-1,Math.min(1,p.med/60));return '#'+new T.Color('#c3c8d1').lerp(new T.Color(t>=0?'#d5272e':'#1e63d6'),Math.min(1,.18+Math.abs(t)*.95)).getHexString()}
const part=k=>cur.parts.find(p=>p.k===k);
function build(){
  for(const x of items){root.remove(x.g);x.g.traverse(m=>{if(m.material)m.material.dispose();if(m.isInstancedMesh)m.dispose()})}items=[];
  for(const o of cur.obj){const mat=new T.MeshStandardMaterial({color:o.c,roughness:.5,metalness:.12,transparent:true,opacity:1}),g=new T.Group();let m;
    if(o.rep){const [a,b,dx,dz]=o.rep;m=new T.InstancedMesh(GEO[o.g],mat,a*b)}else m=new T.Mesh(GEO[o.g],mat);
    m.userData.k=o.k;g.add(m);if(EDGE[o.g]&&!o.rep){const l=new T.LineSegments(EDGE[o.g],new T.LineBasicMaterial({color:0x1b2030,transparent:true,opacity:.28}));g.add(l)}
    if(o.r)for(const c of g.children)c.rotation.set(...o.r.map(d=>d*Math.PI/180));
    const s=state(o,step),v={p:[...s.p],s:[...s.s],o:inStep(o)?s.o:0};items.push({o,g,m,mat,v});root.add(g)}
  want=true}
const Q=new T.Matrix4();
function place(x){const {o,g,m,v}=x;g.position.set(...v.p);
  if(o.rep){const [a,b,dx,dz]=o.rep;let i=0;for(let q=0;q<a;q++)for(let w=0;w<b;w++){Q.makeScale(...v.s);Q.setPosition((q-(a-1)/2)*dx,0,(w-(b-1)/2)*dz);m.setMatrixAt(i++,Q)}m.instanceMatrix.needsUpdate=true;m.boundingSphere=null}
  else{m.scale.set(...v.s);if(g.children[1])g.children[1].scale.set(...v.s)}
  const dim=sel&&sel!==o.k,p=part(o.k);x.mat.opacity=v.o*(dim&&(!cur.steps||cur.flow)?.42:1);x.mat.depthWrite=x.mat.opacity>.6;g.visible=v.o>.02;x.mat.color.set(heat?heatColor(p):o.c);x.mat.emissive.set(sel===o.k?(heat?0x222222:o.c):0);x.mat.emissiveIntensity=sel===o.k?.38:0;
  if(g.children[1])g.children[1].material.opacity=dim?.1:.28*Math.min(1,v.o*2)}
let last=0,fx=0,near=1;
// 모형이 화면에 다 들어오는 거리와 가운데 — 접었을 때와 펼쳤을 때를 따로 잰다
function fit(m,op){const lo=[1e9,1e9,1e9],hi=[-1e9,-1e9,-1e9];for(const o of m.obj){const e=o.e||[0,0,0],R=o.r||[0,0,0];let h=o.s.map(v=>v/2);if(o.rep){h[0]+=(o.rep[0]-1)*o.rep[2]/2;h[2]+=(o.rep[1]-1)*o.rep[3]/2}
    if(o.g==='ring'||o.g==='hoop')h[2]=o.s[2]*(o.g==='ring'?.1:.04);for(const [q,i,j] of [[0,1,2],[2,0,1],[1,0,2]])if(R[q]%180){const m=Math.max(h[i],h[j]);[h[i],h[j]]=R[q]%90?[m,m]:[h[j],h[i]]}
    for(let i=0;i<3;i++){const c=o.p[i]+e[i]*op;lo[i]=Math.min(lo[i],c-h[i]);hi[i]=Math.max(hi[i],c+h[i])}}
  const [dx,dy,dz]=hi.map((v,i)=>v-lo[i]),W=m.flow?dx:Math.hypot(dx,dz),sp=m.flow?.32:.45,tn=Math.tan(16*Math.PI/180);
  return {c:hi.map((v,i)=>(v+lo[i])/2),H:(dy*Math.cos(sp)+(m.flow?dz:W)*Math.sin(sp))/2/tn,W:W/2/tn,d:(m.flow?dz:Math.min(dx,dz))/2}}
const focus=()=>{if(!cur.flow||!sel)return 0;const a=cur.obj.filter(o=>o.k===sel).map(o=>o.p[0]);return (Math.min(...a)+Math.max(...a))/2};
function frame(t){requestAnimationFrame(frame);if(!ren||document.hidden)return;const dt=Math.min(60,t-last)/1000;last=t;let mv=want;want=false;
  const k=calm?1:1-Math.exp(-dt*6);
  for(const x of items){const s=state(x.o,step),e=x.o.e||[0,0,0],go=s.p.map((a,i)=>a+e[i]*open),al=inStep(x.o)?s.o:0;let d=0;
    for(let i=0;i<3;i++){d=Math.max(d,Math.abs(go[i]-x.v.p[i]),Math.abs(s.s[i]-x.v.s[i]));x.v.p[i]+=(go[i]-x.v.p[i])*k;x.v.s[i]+=(s.s[i]-x.v.s[i])*k}
    d=Math.max(d,Math.abs(al-x.v.o));x.v.o+=(al-x.v.o)*k;if(d>.002)mv=true}
  {const gx=focus(),gn=cur.flow&&sel?.6:1;if(Math.abs(gx-fx)+Math.abs(gn-near)>.004)mv=true;fx+=(gx-fx)*k;near+=(gn-near)*k}
  if(spin){yaw+=dt*.16;mv=true}if(!mv)return;
  items.forEach(place);let L,aim,cx=fx,cz=0;
  if(cur.cam){L=Math.hypot(...cur.cam)*(1+open*.45);aim=(cur.aim||0)+open*(cur.lift||0)}
  else{const far=f=>Math.max(f.H,f.W/cam.aspect)*1.06+f.d,m=i=>cur.f0.c[i]+(cur.f1.c[i]-cur.f0.c[i])*open;L=far(cur.f0)+(far(cur.f1)-far(cur.f0))*open;aim=m(1);if(!cur.flow||!sel)cx=m(0)*(cur.flow?Math.max(0,near*2-1):1)+fx;cz=m(2)}
  L*=zoom*near*(cur.cam?Math.max(1,1.25/cam.aspect):1);
  cam.position.set(cx+L*Math.cos(pitch)*Math.sin(yaw),aim+L*Math.sin(pitch),cz+L*Math.cos(pitch)*Math.cos(yaw));cam.lookAt(cx,aim,cz);ren.render(scene,cam);window.__lab={calls:ren.info.render.calls,step,open,sel}}
function size(){if(!ren)return;const w=$('view').clientWidth;if(!w){setTimeout(size,60);return}const h=Math.round(Math.min(w/1.25,innerHeight*.68));ren.setPixelRatio(Math.min(2,devicePixelRatio||1));ren.setSize(w,h,false);$('cv').style.height=h+'px';cam.aspect=w/h;cam.updateProjectionMatrix();want=true}
function hit(ev){const b=$('cv').getBoundingClientRect();ray.setFromCamera(new T.Vector2((ev.clientX-b.left)/b.width*2-1,1-(ev.clientY-b.top)/b.height*2),cam);
  const see=items.filter(x=>x.g.visible&&x.v.o>.02),h=ray.intersectObjects(see.map(x=>x.m),false);if(!h.length)return '';
  const f=h.find(q=>q.object.material.opacity>.6||(sel&&q.object.userData.k===sel))||h[0];return f.object.userData.k}
const yoy=v=>v==null?'<span class="flat">—</span>':'<span class="'+(v>0?'up':v<0?'down':'flat')+'">'+(v>0?'+':'')+v.toFixed(1)+'%</span>';
const mon=v=>v.slice(2,4)+'년 '+ +v.slice(5,7)+'월';
const firm=c=>'<div class="lb-co"><div><a class="link" href="'+esc(c.u)+'">'+esc(c.n)+'</a><small>'+[M0[c.m]||c.m,c.s,c.ym?mon(c.ym)+' 근거':'',c.in,c.y==null?'':'매출 '+c.q].filter(Boolean).map(esc).join(' · ')+'</small></div>'+yoy(c.y)+'</div>';
function info(){const p=part(sel);$('parts').innerHTML=cur.parts.map(q=>{const o=cur.obj.find(x=>x.k===q.k);return '<button type="button" data-k="'+q.k+'" class="'+(q.k===sel?'on':'')+'" aria-pressed="'+(q.k===sel)+'"><span class="lb-dot" style="background:'+(heat?heatColor(q):o.c)+'"></span>'+esc(q.n)+'</button>'}).join('');
  if(!p){$('info').innerHTML='<h2>'+esc(cur.n)+'</h2><p>'+esc(cur.lead)+'</p><p class="note">모형에서 부품을 누르거나 아래 이름을 누르면 하는 일과 만드는 회사가 나옵니다.</p>'+srcs();return}
  $('info').innerHTML='<h2>'+esc(p.n)+'</h2><p>'+esc(p.w)+'</p><p class="note"><b>체크포인트</b> '+esc(p.watch)+'</p>'+(p.med!=null?'<p>관련 회사 매출 증가율(최근 분기, 1년 전 대비) 가운데값 '+yoy(p.med)+' <span class="note">('+p.ny+'곳)</span></p>':'')
   +p.cos.map(firm).join('')
   +(p.add.length?'<h3>새로 들어온 회사</h3>'+p.add.map(firm).join('')+'<p class="note">처음 목록에 없다가 주간 조사나 공시로 더해진 곳입니다'+(p.add.some(c=>c.in)?'. 분야가 적힌 곳은 그 분야의 회사라, 바로 이 부품을 만드는지는 원문에서 확인하십시오':'')+(p.na>p.add.length?' · 모두 '+p.na+'곳':'')+'.</p>':'')
   +(p.news.length?'<h3>최근 소식</h3>'+p.news.map(x=>'<div class="lb-nw"><a class="link" href="'+esc(x.h)+'">'+esc(x.n)+'</a> <small>'+[mon(x.ym),x.s,x.ok===1?'':x.ok===2?'원문을 서버가 못 읽음':'원문 확인 전'].filter(Boolean).map(esc).join(' · ')+'</small><p>'+esc(x.x)+' <a class="link" href="'+esc(x.u)+'" target="_blank" rel="noopener noreferrer">원문</a></p></div>').join(''):'')
   +'<p class="note">'+(p.cos.length?'오른쪽 숫자는 회사 전체 매출을 1년 전 같은 분기와 견준 값이고, 이름 아래에 언제 매출인지 적었습니다. ':'아직 이어 둔 회사가 없습니다. ')+(p.more.length?'전체 '+p.of+'곳: '+p.more.map(m=>'<a class="link" href="'+m[0]+'">'+esc(m[1])+'</a>').join(' · '):'')+'</p>'+srcs()}
const aiNote=()=>cur.ai?'<p class="note">✨ AI가 만든 모형입니다('+esc(cur.ai)+'). 모양과 설명이 틀릴 수 있으니 근거 문서로 확인하십시오.'+(cur.src.length?'':' 서버가 열어 본 근거 문서가 없습니다.')+'</p><div class="lb-mk"><button type="button" data-ai="redo">다시 그리기</button><button type="button" data-ai="del">모형 지우기</button><small class="flat" role="status"></small></div>':'';
const srcs=()=>aiNote()+(cur.src.length?'<p class="note">모형 근거: '+cur.src.map(s=>'<a class="link" href="'+esc(s[1])+'" target="_blank" rel="noopener">'+esc(s[0])+' ↗</a>').join(' · ')+'</p>':'');
function ctl(){const c=$('ctl'),n=cur.steps;if(!n){c.innerHTML='<label for="op">펼치기</label><input id="op" type="range" min="0" max="100" value="'+Math.round(open*100)+'">';return}
  c.innerHTML='<div class="lb-step"><button type="button" data-go="-1"'+(step<2?' disabled':'')+' aria-label="앞 단계">◀</button><div aria-live="polite"><b>'+step+'/'+n.length+' · '+esc(n[step-1][0])+'</b><small>'+esc(n[step-1][1])+'</small></div><button type="button" data-go="1"'+(step>=n.length?' disabled':'')+' aria-label="다음 단계">▶</button></div>'}
function show(id){cur=S.find(s=>s.id===id)||S[0];step=1;open=0;sel='';zoom=1;fx=0;near=1;if(!cur.cam){cur.f0=fit(cur,0);cur.f1=cur.steps?cur.f0:fit(cur,1)}yaw=cur.steps?.35:.7;pitch=cur.steps?.32:.45;$('seg').innerHTML=[...new Set(S.map(s=>s.grp))].map(g=>'<div class="lb-grp"><small>'+esc(g)+'</small>'+S.filter(s=>s.grp===g).map(s=>'<button type="button" data-id="'+s.id+'" class="'+(s===cur?'on':'')+'" aria-pressed="'+(s===cur)+'">'+(s.ai?'✨ ':'')+esc(s.n)+'</button>').join('')+'</div>').join('');{const b=$('seg').querySelector('.on'),r=b.parentNode;r.scrollLeft=b.offsetLeft-r.offsetLeft-70}build();ctl();info();history.replaceState(null,'','#'+cur.id)}
$('seg').onclick=e=>{const b=e.target.closest('[data-id]');if(b)show(b.dataset.id)};
$('parts').onclick=e=>{const b=e.target.closest('[data-k]');if(b){sel=sel===b.dataset.k?'':b.dataset.k;const o=cur.obj.filter(x=>x.k===sel);if(o.length&&cur.steps&&!o.some(inStep)){step=(o[0].st||[1])[0];ctl()}spin=false;info();want=true}};
$('ctl').addEventListener('input',e=>{if(e.target.id==='op'){open=e.target.value/100;want=true}});
$('ctl').onclick=e=>{const b=e.target.closest('[data-go]');if(b){step=Math.max(1,Math.min(cur.steps.length,step+ +b.dataset.go));sel=cur.steps[step-1][2];spin=false;ctl();info();want=true;const n=$('ctl').querySelector('[data-go="'+b.dataset.go+'"]');if(n&&!n.disabled)n.focus({preventScroll:true})}};
$('heat').onchange=e=>{heat=e.target.checked;info();want=true};
$('zoom').onclick=e=>{const b=e.target.closest('[data-z]');if(b){if(b.dataset.z==='0'){spin=!spin}else zoom=Math.max(.45,Math.min(1.9,zoom*+b.dataset.z));want=true}};
{const c=$('cv'),P=new Map();let mvd=0,gap=0;
 c.onpointerdown=e=>{P.set(e.pointerId,[e.clientX,e.clientY]);mvd=0;gap=0;if(e.pointerType==='mouse')c.setPointerCapture(e.pointerId)};
 c.onpointermove=e=>{const a=P.get(e.pointerId);if(a){const dx=e.clientX-a[0],dy=e.clientY-a[1];mvd+=Math.abs(dx)+Math.abs(dy);P.set(e.pointerId,[e.clientX,e.clientY]);
   if(P.size===2){const [p,q]=[...P.values()],d=Math.hypot(p[0]-q[0],p[1]-q[1]);if(gap)zoom=Math.max(.45,Math.min(1.9,zoom*gap/d));gap=d}else if(mvd>4){spin=false;yaw-=dx*.008;if(e.pointerType==='mouse')pitch=Math.max(-.15,Math.min(1.45,pitch+dy*.006))}want=true}
   else if(e.pointerType==='mouse'){const k=hit(e),t=$('tip'),b=$('view').getBoundingClientRect();t.hidden=!k;if(k){t.textContent=part(k).n;t.style.left=e.clientX-b.left+'px';t.style.top=e.clientY-b.top+'px'}c.style.cursor=k?'pointer':'grab'}};
 c.onpointerup=e=>{const was=P.delete(e.pointerId);if(was&&mvd<6){const k=hit(e);sel=k===sel?'':k;spin=false;info();want=true}};c.onpointercancel=e=>P.delete(e.pointerId);c.onpointerleave=()=>{$('tip').hidden=true}}
new ResizeObserver(size).observe($('view'));addEventListener('hashchange',()=>{const h=location.hash.slice(1);if(h!==cur.id&&S.some(s=>s.id===h))show(h)});
size();show(location.hash.slice(1));requestAnimationFrame(frame);
// 화면에서 모형 넣기 — 만드는 일은 서버가 하고, 여기서는 시키고 끝났는지 묻는다
const api=(u,b)=>fetch('api/'+u,b?{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{credentials:'include',cache:'no-store'}).then(r=>r.json()).catch(()=>({ok:false,error:'서버에 닿지 못했습니다. 잠시 뒤 다시 눌러 주십시오'}));
let wait=null,poll=0;const jobs=[];
const spot=j=>[...document.querySelectorAll('#fresh li')].find(l=>l.dataset.mk===j.mk&&l.dataset.f===j.k)||(cur.id===j.id?$('info'):null);
function say(box,t,busy){if(!box)return;const s=box.querySelector('.lb-mk small');if(s)s.textContent=t;box.querySelectorAll('.lb-mk button').forEach(b=>b.disabled=!!busy)}
function draw(){for(const j of jobs){const b=spot(j);if(j.st==='running')say(b,j.at+'부터 만드는 중입니다. 끝나면 화면이 새로 열립니다.',1);else if(j.st==='fail')say(b,'만들지 못했습니다: '+j.why);else if(j.st==='stop')say(b,'서버가 도중에 다시 시작돼 멈췄습니다. 다시 눌러 주십시오.')}}
async function look(){clearTimeout(poll);const d=await api('lab_jobs');if(d.ok){jobs.splice(0,jobs.length,...d.jobs);const j=wait&&jobs.find(x=>x.id===wait);if(j&&j.st==='done'){location.hash=j.id;location.reload();return}const r=jobs.find(x=>x.st==='running');if(r)wait=r.id;else wait=null;draw()}if(wait)poll=setTimeout(look,8000)}
async function make(mk,k,box){say(box,'맡기는 중…',1);const d=await api('lab_make',{mk,k});if(!d.ok){say(box,d.error);return}wait=d.id;look()}
if($('fresh'))$('fresh').onclick=async e=>{const b=e.target.closest('button');if(!b)return;const l=b.closest('li');if(b.dataset.make){make(l.dataset.mk,l.dataset.f,l);return}
  say(l,'빼는 중…',1);const d=await api('idea',l.dataset.mk==='idea'?{id:l.dataset.f,do:'no'}:{kind:'lab',uid:l.dataset.mk,key:l.dataset.f,do:'no'});if(d.ok)location.reload();else say(l,d.error)};
let sure=0;$('info').addEventListener('click',async e=>{const b=e.target.closest('[data-ai]');if(!b)return;const j=jobs.find(x=>x.id===cur.id),I=$('info');if(!j){say(I,'서버에서 이 모형을 찾지 못했습니다. 화면을 새로 고쳐 주십시오.');look();return}
  if(b.dataset.ai==='redo'){make(j.mk,j.k,I);return}
  if(sure!==cur.id){sure=cur.id;say(I,'한 번 더 누르면 지웁니다.');return}
  const d=await api('lab_remove',{id:cur.id});if(d.ok){location.hash='';location.reload()}else say(I,d.error)});
look();
""".replace("LIBNAME", LIB)


def _unseen(xs: list[dict]) -> str:
    if not xs:
        return ""
    e = html.escape
    rows = ""
    for x in xs:
        who = ", ".join(x["cos"][:5]) + (f" 외 {len(x['cos']) - 5}곳" if len(x["cos"]) > 5 else "")
        rows += f"<li data-mk='{e(x['mk'])}' data-f='{e(x['k'])}'><a class='link' href='{e(x['u'])}'>{e(x['n'])}</a> <small class='flat'>{e(x['in'])}{' · ' + e(who) if who else ''}</small><br>{e(x['w'] or '설명이 아직 없습니다')}<div class='lb-mk'><button type='button' data-make='1'>3D 모형 만들기</button><button type='button' data-no='1'>필요 없음</button><small class='flat' role='status'></small></div></li>"
    return f"<details class='guide'><summary>🆕 아직 모형에 없는 새 분야 {len(xs)}개 — {e(' · '.join(x['n'] for x in xs[:3]))}{' …' if len(xs) > 3 else ''}</summary><p>주간 조사가 원문에서 찾은 것들입니다. '3D 모형 만들기'를 누르면 AI가 구조를 웹에서 확인해 모형을 만들고 이 화면에 넣습니다. 몇 분에서 20분쯤 걸리고, 화면을 닫아도 계속 만듭니다. Claude 구독을 쓰고, 한도가 차 있으면 유료인 Gemini가 대신합니다(비용 카드의 '보조').</p><ul class='lb-new' id='fresh'>{rows}</ul></details>"


def render(d: list[dict], new: list[dict] = (), box: str = "") -> str:
    n = len({s["grp"] for s in d})
    return cp.shell("🧪 실험실", (f"<h1>🧪 실험실</h1><p class='sub'>칩부터 차·배·공장까지 3D로 돌려 보고, 부품을 누르면 누가 만드는지 봅니다 — 모형 {len(d)}개 · 산업 묶음 {n}개</p>{_unseen(new)}{box}"
                                 "<div class='lb-seg' id='seg'></div><div class='lb-two'><div><div class='lb-view' id='view'><canvas id='cv' role='img' aria-label='3D 모형. 부품은 아래 단추로도 고를 수 있습니다'></canvas>"
                                 "<p class='warn' id='no3d' hidden>이 브라우저가 3D를 그리지 못합니다. 아래 부품 이름을 누르면 설명과 회사는 볼 수 있습니다.</p><div class='lb-tip' id='tip' hidden></div>"
                                 "<div class='lb-zoom' id='zoom'><button type='button' data-z='0.85' aria-label='크게'>＋</button><button type='button' data-z='1.18' aria-label='작게'>－</button><button type='button' data-z='0' aria-label='자동 회전 켜고 끄기'>⟳</button></div>"
                                 "<div class='lb-ctl' id='ctl'></div></div><label class='lb-heat'><input type='checkbox' id='heat'> 매출 증가율로 색칠(붉을수록 빠르게 늘고, 파랄수록 줄고 있음 · 회색은 자료 부족)</label><div class='lb-parts' id='parts'></div></div>"
                                 "<div class='card lb-info' id='info'></div></div><p class='note'>크기와 간격은 보기 좋게 바꾼 모형입니다. 실제 비율이 아닙니다. 회사와 매출은 산업분석·AI 5단·휴머노이드 화면의 자료이고, 색은 부품을 가르려는 것일 뿐 뜻이 없습니다. 모형의 모양은 저절로 바뀌지 않고, 설명은 AI가 매주 몇 개씩 훑어 바뀐 공정을 찾으면 화면 위 '넣을까요?' 에서 묻습니다. ✨가 붙은 모형은 이 화면에서 AI로 만든 것이라 모양과 설명이 틀릴 수 있고, 다시 그리거나 지울 수 있습니다. 주간 조사에서 모형에 없는 새 분야가 나오면 이 화면 맨 위에 적습니다. 은행·게임·유통처럼 눈에 보이는 구조가 없는 산업은 모형이 없습니다.</p>"
                                 f"<script id='data' type='application/json'>{cp.blob(d)}</script><script type='module'>{JS}</script>"), CSS + BOX)


def regenerate() -> bool:
    from bot import ideas
    from bot.dashboard import ARCHIVE_ROOT
    from bot.lab import load, payload, unseen
    maps = load()
    src, dst = Path(__file__).parent / "vendor" / LIB, ARCHIVE_ROOT / "vendor" / LIB
    if not dst.exists() or dst.stat().st_size != src.stat().st_size:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_suffix(".tmp")
        shutil.copyfile(src, tmp)
        tmp.replace(dst)
    return cp.save(PAGE, render(payload(maps), unseen(maps), ideas.panel("lab")))
