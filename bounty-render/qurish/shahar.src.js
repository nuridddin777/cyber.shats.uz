// Bosh sahifadagi jonli 3D shahar. Manba: qurish/shahar.src.js, yig'ilgani: web/shahar.js. WebGL bo'lmasa, eski SVG rasm qoladi
import {Scene,PerspectiveCamera,WebGLRenderer,Group,Mesh,BoxGeometry,PlaneGeometry,CylinderGeometry,MeshStandardMaterial,MeshBasicMaterial,ShaderMaterial,CanvasTexture,SRGBColorSpace,ACESFilmicToneMapping,PCFSoftShadowMap,DirectionalLight,HemisphereLight,PointLight,Color,Vector3,Vector2,Raycaster,LineSegments,EdgesGeometry,LineBasicMaterial,Points,BufferGeometry,BufferAttribute,PointsMaterial,AdditiveBlending,DoubleSide,CatmullRomCurve3,TubeGeometry,SphereGeometry,RepeatWrapping,Fog,Plane} from 'three'
const S=1,OX=3.9,OZ=3.9 // markaz: scope o'rtasi
// x,z,en,bo'y,balandlik,tur
const B=[[0,0,1,1,1.7,'q'],[2,0,1.4,1,3.3,'q'],[4.4,0,1,1.4,2,'q'],[0,2,1,1.4,2.7,'q'],[2,2,1.6,1.6,4.9,'kirish'],[4.6,2.2,1.2,1.2,2.9,'api'],[6.6,1.8,1,1,1.35,'q'],[0,4.6,1.2,1,1.25,'q'],[2.2,4.6,1.2,1.2,2.3,'zaif'],[4.4,4.4,1.6,1.4,1.6,'ichki'],[6.8,4.2,1,1.6,2.6,'q'],[1.8,6.8,1.8,.8,.85,'q'],[4.6,6.8,1,1,1.85,'q']]
const M={kirish:['Kiriş xizmati','scope içida','dasturlar','#ffffff'],api:['API','scope içida','dasturlar','#cfe0ff'],zaif:['Zaiflik topildi','hisobot yuboring','hisobot','#ff6a72']}
const rnd=(s=>()=>(s=(s*16807)%2147483647)/2147483647)(77)
function deraza(w,h,tur){
 const c=document.createElement('canvas');c.width=256;c.height=512;const g=c.getContext('2d'),qiz=tur==='zaif',oq=tur==='kirish'||tur==='api'||tur==='ichki'
 g.fillStyle='#000';g.fillRect(0,0,256,512);const nx=Math.max(4,Math.round(w*6)),ny=Math.max(5,Math.round(h*5.5)),dx=256/nx,dy=512/ny
 for(let y=0;y<ny;y++)for(let x=0;x<nx;x++){const r=rnd();if(r<(qiz?.25:oq?.42:.62))continue;const a=.25+.75*rnd();g.fillStyle=qiz?`rgba(255,${70+60*rnd()|0},${70+40*rnd()|0},${a})`:oq?`rgba(${190+50*rnd()|0},220,255,${a})`:`rgba(${rnd()<.18?'255,205,130':'120,165,235'},${a*.75})`;g.fillRect(x*dx+dx*.2,y*dy+dy*.24,dx*.6,dy*.46)}
 const t=new CanvasTexture(c);t.colorSpace=SRGBColorSpace;t.anisotropy=4;return t
}
function qur(el){
 const cv=document.createElement('canvas');cv.setAttribute('aria-hidden','true');let r
 try{r=new WebGLRenderer({canvas:cv,antialias:true,alpha:true,powerPreference:'high-performance'})}catch{return null}
 const past=matchMedia('(prefers-reduced-motion:reduce)').matches,kichik=innerWidth<820
 r.setPixelRatio(Math.min(devicePixelRatio||1,kichik?1.5:1.8));r.outputColorSpace=SRGBColorSpace;r.toneMapping=ACESFilmicToneMapping;r.toneMappingExposure=1.15;r.shadowMap.enabled=true;r.shadowMap.type=PCFSoftShadowMap
 const s=new Scene();s.fog=new Fog(0x0b0f18,24,40);const cam=new PerspectiveCamera(28,1,.1,90),city=new Group();s.add(city)
 s.add(new HemisphereLight(0x9db8ff,0x0a0c12,1.15));const sun=new DirectionalLight(0xe6eeff,3.1);sun.position.set(-7,13,6);sun.castShadow=true;sun.shadow.mapSize.set(kichik?1024:2048,kichik?1024:2048);Object.assign(sun.shadow.camera,{left:-9,right:9,top:9,bottom:-9,near:1,far:34});sun.shadow.bias=-.0006;s.add(sun)
 const qizil=new PointLight(0xff3344,16,5,1.9);s.add(qizil);const kok=new PointLight(0x4a86ff,9,8,1.8);kok.position.set(3.4,3.2,-3);s.add(kok)
 /* 1-qatlam: yer, setka va radar to'lqini */
 const U={t:{value:0},skan:{value:0},q:{value:new Vector3()},m:{value:new Vector2(99,99)}}
 const yer=new Mesh(new PlaneGeometry(46,46),new ShaderMaterial({transparent:true,uniforms:U,vertexShader:'varying vec3 p;void main(){vec4 w=modelMatrix*vec4(position,1.);p=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}',fragmentShader:`varying vec3 p;uniform float t,skan;uniform vec3 q;uniform vec2 m;
 float ch(float v,float k){float d=abs(fract(v-.5)-.5)/fwidth(v);return 1.-min(d/k,1.);}
 void main(){float R=length(p.xz),f=smoothstep(12.5,3.5,R);float g=max(ch(p.x+.1,1.2),ch(p.z+.1,1.2)),g2=max(ch(p.x*4.+.4,1.),ch(p.z*4.+.4,1.))*.18;
 vec3 c=vec3(.42,.52,.72)*(g*.5+g2);float ic=step(max(abs(p.x),abs(p.z)),2.4);c+=vec3(.10,.15,.26)*ic;
 float w=abs(R-skan*13.);c+=vec3(.25,.75,1.)*exp(-w*w*7.)*(1.-skan)*(.35+g*1.6);
 float d=length(p.xz-q.xz);c+=vec3(1.,.14,.2)*(exp(-d*d*.55)*(.5+.18*sin(t*3.))+exp(-pow(d-fract(t*.45)*3.4,2.)*26.)*(1.-fract(t*.45))*.9);
 float b=length(p.xz-m);c+=vec3(.5,.7,1.)*exp(-b*b*1.6)*(g*.9+.08);
 float a=clamp(max(max(c.r,c.g),c.b)*1.25,0.,1.)*f;gl_FragColor=vec4(c/max(a,.001)*a*1.1,a);
 #include <colorspace_fragment>
 }`}));yer.rotation.x=-Math.PI/2;yer.position.y=.004;city.add(yer)
 
 const pol=new Mesh(new CylinderGeometry(11,11,.02,72),new MeshStandardMaterial({color:0x0c111b,roughness:.42,metalness:.55,transparent:true,opacity:.96}));pol.position.y=-.012;pol.receiveShadow=true;city.add(pol)
 /* 2-qatlam: binolar */
 const T=[],hit=[]
 for(const [x,z,w,d,h,tur] of B){
  const g=new Group(),oq=tur!=='q',qz=tur==='zaif',col={q:0x2b3342,kirish:0xdfe8f6,api:0xa9b8d0,ichki:0x8794aa,zaif:0xd63240}[tur]
  const yon=k=>new MeshStandardMaterial({color:col,roughness:oq?.34:.55,metalness:oq?.25:.35,emissive:qz?0xff5a62:0xffffff,emissiveMap:deraza(k,h,tur),emissiveIntensity:qz?1.5:tur==='q'?.75:.8}),tom=new MeshStandardMaterial({color:qz?0xff5964:tur==='q'?0x3d4759:0xffffff,roughness:.35,metalness:.2,emissive:qz?0xff2233:0,emissiveIntensity:qz?.55:0})
  const m=new Mesh(new BoxGeometry(w,h,d),[yon(d),yon(d),tom,tom,yon(w),yon(w)]);m.position.y=h/2;m.castShadow=m.receiveShadow=true;g.add(m)
  const e=new LineSegments(new EdgesGeometry(m.geometry),new LineBasicMaterial({color:qz?0xffb0b4:oq?0xffffff:0x71809c,transparent:true,opacity:oq?.55:.32}));e.position.copy(m.position);g.add(e)
  /* tom ustidagi jihozlar */
  for(let i=0;i<(w>1.3?3:2);i++){const a=.14+.2*rnd(),b=.08+.16*rnd(),u=new Mesh(new BoxGeometry(a,b,a),tom);u.position.set((rnd()-.5)*(w-.4),h+b/2,(rnd()-.5)*(d-.4));u.castShadow=true;g.add(u)}
  if(tur==='kirish'||tur==='q'&&h>2.6){const l=tur==='kirish'?1.1:.7,a=new Mesh(new CylinderGeometry(.012,.028,l,6),tom);a.position.set(w*.25,h+l/2,-d*.25);g.add(a);const p=new Mesh(new SphereGeometry(.045,10,10),new MeshBasicMaterial({color:tur==='kirish'?0x8fd0ff:0xff6a72}));p.position.set(w*.25,h+l,-d*.25);g.add(p);T.push(t=>p.material.color.setHSL(tur==='kirish'?.57:.99,1,.35+.3*(Math.sin(t*3+x)>.2)))}
  g.position.set(x+w/2-OX,0,z+d/2-OZ);g.userData={tur,h,y:0,m};city.add(g);m.userData.g=g;hit.push(m)
  if(qz){U.q.value.copy(g.position);qizil.position.set(g.position.x,h+1.1,g.position.z+.4)}
 }
 const top=t=>city.children.find(g=>g.userData.tur===t),Z=top('zaif'),K=top('kirish'),A=top('api')
 /* 3-qatlam: uzoq shahar siluetlari */
 const uz=new MeshStandardMaterial({color:0x161c28,roughness:.8,transparent:true,opacity:.9});for(let i=0;i<(kichik?26:46);i++){const a=rnd()*6.283,R=6.9+rnd()*3.2,h=.2+rnd()*rnd()*1.5,w=.35+rnd()*.6,b=new Mesh(new BoxGeometry(w,h,w),uz);b.position.set(Math.round(Math.cos(a)*R*2)/2,h/2,Math.round(Math.sin(a)*R*2)/2);city.add(b)}
 /* 4-qatlam: scope chegarasi, yuruvchi punktir va energiya devori */
 const q=2.4,dv=new ShaderMaterial({transparent:true,side:DoubleSide,depthWrite:false,blending:AdditiveBlending,uniforms:U,vertexShader:'varying vec2 u;varying vec3 p;void main(){u=uv;vec4 w=modelMatrix*vec4(position,1.);p=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}',fragmentShader:`varying vec2 u;varying vec3 p;uniform float t,skan;void main(){float s=p.x+p.z,b=step(.42,fract(s*1.35+t*.32));float a=smoothstep(.055,.0,u.y)*b*1.6+pow(1.-u.y,2.4)*.42+step(.975,fract(u.y*9.-t*.35))*.10*(1.-u.y);float R=length(p.xz);a+=exp(-pow(R-skan*13.,2.)*3.)*.5*(1.-u.y);gl_FragColor=vec4(vec3(.72,.86,1.)*a,a);}`})
 for(const [x,z,ry] of [[0,q,0],[0,-q,0],[q,0,Math.PI/2],[-q,0,Math.PI/2]]){const w=new Mesh(new PlaneGeometry(2*q,1.15),dv);w.position.set(x,.575,z);w.rotation.y=ry;city.add(w)}
 /* 5-qatlam: ma'lumot oqimi */
 const yolak=[],oqim=(a,b,h,c,n)=>{const P=a.position.clone().setY(a.userData.h),Q=b.position.clone().setY(b.userData.h),mid=P.clone().lerp(Q,.5).setY(Math.max(P.y,Q.y)+h),k=new CatmullRomCurve3([P,mid,Q]),l=new Mesh(new TubeGeometry(k,40,.011,5),new MeshBasicMaterial({color:c,transparent:true,opacity:.34,blending:AdditiveBlending,depthWrite:false}));city.add(l);for(let i=0;i<n;i++){const p=new Mesh(new SphereGeometry(.045,10,10),new MeshBasicMaterial({color:c}));city.add(p);yolak.push([p,k,i/n,.16+.05*rnd()])}}
 oqim(K,A,.7,0x8fc3ff,3);oqim(A,Z,1.25,0xff8088,3);oqim(K,Z,.45,0xff8088,2);oqim(top('ichki'),A,.7,0x8fc3ff,2)
 /* 6-qatlam: zaif bino ustidagi nishon halqalari */
 const hal=new Group();for(const [R,w] of [[.62,.02],[.82,.012]]){const m=new Mesh(new CylinderGeometry(R,R,w*2.5,64,1,true,0,5.1),new MeshBasicMaterial({color:0xff5b66,transparent:true,opacity:.9,side:DoubleSide,blending:AdditiveBlending,depthWrite:false}));hal.add(m)}
 const nur=new Mesh(new CylinderGeometry(.05,.5,4.2,28,1,true),new ShaderMaterial({transparent:true,side:DoubleSide,depthWrite:false,blending:AdditiveBlending,uniforms:U,vertexShader:'varying vec2 u;void main(){u=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',fragmentShader:'varying vec2 u;uniform float t;void main(){float a=pow(1.-u.y,1.6)*.32*(.8+.2*sin(t*4.));gl_FragColor=vec4(vec3(1.,.22,.28)*a,a);}'}));city.add(hal,nur);nur.position.set(Z.position.x,Z.userData.h+2.1,Z.position.z)
 /* 7-qatlam: havodagi zarralar */
 const n=kichik?160:360,pa=new Float32Array(n*3);for(let i=0;i<n;i++){pa[i*3]=(rnd()-.5)*17;pa[i*3+1]=rnd()*7;pa[i*3+2]=(rnd()-.5)*17}
 const pg=new BufferGeometry();pg.setAttribute('position',new BufferAttribute(pa,3));const pt=new Points(pg,new PointsMaterial({color:0x9cc2ff,size:.034,transparent:true,opacity:.6,blending:AdditiveBlending,depthWrite:false}));city.add(pt)
 /* ---- Yorliqlar: HTML, shuning uchun aniq o'qiladi va klaviatura bilan ham ochiladi */
 const yor=document.createElement('div');yor.className='yor';const Y=Object.entries(M).map(([k,[a,b,h,c]])=>{const e=document.createElement('a');e.href='#'+h;e.className='yo '+k;e.innerHTML=`<b>${a}</b><span>${b}</span>`;const l=document.createElement('i');yor.append(l,e);return {k,e,l,g:top(k)}}),sc=document.createElement('p');sc.className='sco';sc.innerHTML='<b>Scope çegarasi</b><span>taşqarisi taqiqlangan</span>';yor.append(sc)
 el.append(cv,yor);el.classList.add('tayyor')
 let W=0,H=0,az=.785,el_=.60,taz=.785,tel=.60,mx=0,my=0,sud=null,ust=null,ish=true,oxir=0,kir=past?1:0;const v=new Vector3(),ray=new Raycaster(),yp=new Plane(new Vector3(0,1,0),0)
 const olc=()=>{const b=el.getBoundingClientRect();W=b.width;H=b.height;if(!W||!H)return;r.setSize(W,H,false);cam.aspect=W/H;cam.fov=W<520?33:28;cam.updateProjectionMatrix();if(past||!ish)chiz(performance.now())}
 const joy=(p)=>{v.copy(p).applyMatrix4(city.matrixWorld).project(cam);return [(v.x+1)*W/2,(1-v.y)*H/2]}
 function chiz(ms){
  const t=ms/1000,dt=Math.min(.05,t-oxir);oxir=t;U.t.value=past?1:t;U.skan.value=past?.5:(t*.16)%1;kir=Math.min(1,kir+dt*.55)
  az+=(taz+mx*.16-az)*.07;el_+=(tel-my*.07-el_)*.07;const R=W<520?25:23.4;cam.position.set(Math.sin(az)*Math.cos(el_)*R,Math.sin(el_)*R+.6,Math.cos(az)*Math.cos(el_)*R);cam.lookAt(0,1.5,0)
  if(!past&&!sud)taz+=(.785+Math.sin(t*.16)*.3-taz)*.006
  for(const g of city.children){const d=g.userData;if(!d.tur)continue;const i=B.findIndex(b=>b[5]===d.tur&&Math.abs(b[4]-d.h)<.001),k=Math.min(1,Math.max(0,kir*1.9-i*.07)),e=1-Math.pow(1-k,3);d.y+=((ust===g?.22:0)-d.y)*.14;g.scale.y=Math.max(.001,e);g.position.y=d.y;if(d.tur==='zaif')d.m.material[0].emissiveIntensity=d.m.material[4].emissiveIntensity=1.25+.75*Math.sin(t*3.1)}
  for(const f of T)f(t);for(const [p,k,o,w] of yolak){const u=(o+t*w)%1;k.getPoint(u,p.position);p.scale.setScalar(.6+Math.sin(u*3.14)*.8);p.visible=kir>.95}
  hal.position.set(Z.position.x,Z.userData.h+.45+Z.position.y+.08*Math.sin(t*1.7),Z.position.z);hal.children[0].rotation.y=t*1.3;hal.children[1].rotation.y=-t*.9;hal.children[1].rotation.z=.35*Math.sin(t*.8);qizil.intensity=13+6*Math.sin(t*3.1);nur.scale.x=nur.scale.z=1+.05*Math.sin(t*2);pt.rotation.y=t*.012;pt.position.y=.25*Math.sin(t*.22)
  r.render(s,cam);yozuv()
 }
 function yozuv(){
  const kic=W<520;for(const x of Y){const h=x.g.userData.h,[a,b]=joy(new Vector3(x.g.position.x,h*x.g.scale.y+x.g.position.y+(x.k==='zaif'?.75:.08),x.g.position.z)),bw=x.e.offsetWidth,bh=x.e.offsetHeight,chap=x.k==='zaif';let ex=chap?a-bw-(kic?6:58):a+(kic?6:58),ey=b-(x.k==='api'?56:x.k==='zaif'?44:34)-bh/2;ex=Math.max(6,Math.min(W-bw-6,ex));ey=Math.max(4,Math.min(H-bh-4,ey));if(kic&&x.k==='api')ey=Math.max(ey,Y[0].by||0)
   x.by=ey+bh+6;x.e.style.transform=`translate(${ex.toFixed(1)}px,${ey.toFixed(1)}px)`;const lx=chap?ex+bw:ex,ly=ey+bh+3,dx=a-lx,dy=b-ly,L=Math.hypot(dx,dy);x.l.style.cssText=`width:${L.toFixed(1)}px;transform:translate(${lx.toFixed(1)}px,${ly.toFixed(1)}px) rotate(${Math.atan2(dy,dx).toFixed(4)}rad)`;x.e.style.opacity=x.l.style.opacity=Math.max(0,Math.min(1,(kir-.6)*3))}
  const [a,b]=joy(new Vector3(q,0,q));sc.style.transform=`translate(${(a-sc.offsetWidth/2).toFixed(1)}px,${Math.min(H-sc.offsetHeight-4,b+14).toFixed(1)}px)`
 }
 const nuq=e=>{const b=cv.getBoundingClientRect();return new Vector2((e.clientX-b.left)/b.width*2-1,1-(e.clientY-b.top)/b.height*2)}
 cv.addEventListener('pointerdown',e=>{sud={x:e.clientX,y:e.clientY,a:taz,e:tel,m:0};if(e.pointerType==='mouse')cv.setPointerCapture(e.pointerId)})
 el.addEventListener('pointermove',e=>{const p=nuq(e);mx=p.x;my=p.y;if(sud){const dx=e.clientX-sud.x,dy=e.clientY-sud.y;sud.m=Math.max(sud.m,Math.abs(dx)+Math.abs(dy));taz=sud.a-dx*.006;tel=Math.max(.28,Math.min(1.15,sud.e+(e.pointerType==='mouse'?dy*.004:0)));if(past)chiz(1000);return}
  ray.setFromCamera(p,cam);const h=ray.intersectObjects(hit,false)[0];ust=h?h.object.userData.g:null;cv.style.cursor=ust&&M[ust.userData.tur]?'pointer':'grab';const o=ray.ray.intersectPlane(yp,v);if(o)U.m.value.set(o.x,o.z);for(const x of Y)x.e.classList.toggle('on',x.g===ust)})
 const qoy=()=>{sud=null};cv.addEventListener('pointerup',e=>{if(sud&&sud.m<6&&ust&&M[ust.userData.tur])location.hash=M[ust.userData.tur][2];qoy()});cv.addEventListener('pointercancel',qoy);el.addEventListener('pointerleave',()=>{mx=my=0;ust=null;U.m.value.set(99,99);for(const x of Y)x.e.classList.remove('on')})
 for(const x of Y){x.e.addEventListener('mouseenter',()=>ust=x.g);x.e.addEventListener('mouseleave',()=>ust=null);x.e.addEventListener('focus',()=>ust=x.g);x.e.addEventListener('blur',()=>ust=null)}
 cv.addEventListener('webglcontextlost',e=>{e.preventDefault();el.classList.remove('tayyor');yop()})
 const ro=new ResizeObserver(olc);ro.observe(el);let kor=true;const io=new IntersectionObserver(L=>{kor=L[0].isIntersecting;yur()});io.observe(el)
 let raf=0,sek=0,sn=0,past_=0;const kadr=ms=>{raf=0;if(!el.isConnected)return yop();chiz(ms);/* Sekin qurilmada sifat o'zi tushadi */sn++;if(ms-sek>2000){const f=sn*1000/(ms-sek);sek=ms;sn=0;if(f<24&&past_<3){past_++;r.setPixelRatio([1,.8,.6][past_-1]);if(past_>1)r.shadowMap.autoUpdate=false;olc()}}yur()}
 const yur=()=>{ish=kor&&!document.hidden&&!past;if(ish&&!raf)raf=requestAnimationFrame(kadr)};document.addEventListener('visibilitychange',yur)
 function yop(){cancelAnimationFrame(raf);raf=0;ro.disconnect();io.disconnect();document.removeEventListener('visibilitychange',yur);s.traverse(o=>{o.geometry?.dispose();for(const m of [].concat(o.material||[])){m.emissiveMap?.dispose();m.dispose?.()}});r.dispose();cv.remove();yor.remove()}
 olc();if(past)chiz(1000);yur();return yop
}
const top_=()=>{const e=document.getElementById('sahna');if(e&&!e.dataset.b){e.dataset.b='1';try{qur(e)}catch(x){e.classList.remove('tayyor');console.warn('3D:',x.message)}}}
new MutationObserver(top_).observe(document.body,{childList:true,subtree:true});top_()
