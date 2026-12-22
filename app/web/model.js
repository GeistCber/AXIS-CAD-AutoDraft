// Orthographic STEP viewer. Each vertex is tied to its detected cylinder group.
const VS = `#version 300 es
in vec3 pos;
in vec3 nor;
in float group;
uniform mat3 basis;
uniform vec3 scale;
uniform int cap;
uniform float clipY;
uniform float extent;
out vec3 N;
out vec3 P;
flat out float id;
void main() {
  N = basis * nor;
  P = pos;
  id = group;
  if(cap==1){
    P=vec3((gl_VertexID%2==0?-.55:.55)*extent,clipY,(gl_VertexID<2?-.55:.55)*extent);
  }
  gl_Position = vec4(basis * P * scale, 1.);
}`;
const FS = `#version 300 es
precision highp float;
precision highp int;
in vec3 N;
in vec3 P;
flat in float id;
out vec4 color;
uniform float selected;
uniform float section;
uniform float extent;
uniform float halfH;
uniform int pick;
uniform int cap;
uniform float clipY;
float rect(float v, float a, float width) {
  return smoothstep(a-width,a,v) * (1.-smoothstep(a,a+width,v));
}
void main(){
  if(cap==1){
    float stripe=mod( (P.x-P.z)*48./extent, 1.);
    float tone=smoothstep(.10,.21,stripe);
    color=vec4(mix(vec3(.92,.43,.13),vec3(1.,.77,.43),tone),1.);
    return;
  }
  if(section>.5 && P.y<clipY) discard;
  if(pick>0){
    color=vec4(mod(id,256.)/255.,floor(id/256.)/255.,0.,1.);
    return;
  }
  vec3 n=normalize(gl_FrontFacing?N:-N);
  vec3 r=reflect(vec3(0,0,-1),n);
  float ndv=max(0.,n.z);
  float rim=pow(1.-ndv,3.);
  float height=clamp(.5+P.z/(2.*halfH),0.,1.);
  float d=dot(n,normalize(vec3(-.45,.68,.74)));
  float diff=.29+.52*max(d,0.)+.19*max(n.y,0.)+.08*height;
  float box1=rect(dot(r,normalize(vec3(.92,.2,.13))),-.34,.30);
  float box2=rect(dot(r,normalize(vec3(-.49,.81,-.3))),.64,.19);
  float env=.23*box1+.16*box2+.09*rect(r.y,-.36,.2);
  float gloss=pow(max(dot(r,normalize(vec3(.4,.84,.30))),0.),28.);
  float light=diff*(.83+.17*height);
  vec3 steel=mix(vec3(.39,.54,.63),vec3(.89,.95,.99),light);
  vec3 base=steel*light*.91 + env*vec3(.74,.84,.92) + .25*gloss;
  base+=rim*vec3(.28,.42,.48);
  base+=.19*pow(max(dot(n,normalize(vec3(.73,-.46,.26))),0.),8.)*vec3(.43,.67,.94);
  if(id==selected && selected>.0){
    base=vec3(1.,.36,.065)*(.66+.65*light)+vec3(.09,.09,.035)+.16*env;
  }
  if(!gl_FrontFacing) base*=.54;
  if(section>.5 && abs(P.y-clipY)<extent*.002) base=vec3(1.,.56,.14);
  color=vec4(base,1.);
}`;

const svgNS='http://www.w3.org/2000/svg'
function child(parent,tag,attrs,content){
  const e=document.createElementNS(svgNS,tag)
  for(const k in attrs)e.setAttribute(k,attrs[k])
  if(content!=null)e.textContent=content
  parent.appendChild(e)
  return e
}
const dot=(p,v)=>p[0]*v[0]+p[1]*v[1]+p[2]*v[2]
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v))
export class Model {
  constructor(canvas,overlay,onPick){
    this.canvas=canvas
    this.overlay=overlay
    const gl=this.gl=canvas.getContext('webgl2',{alpha:true,antialias:true,stencil:true,preserveDrawingBuffer:true})
    if(!gl) throw Error('此浏览器未启用 WebGL 2，仍可查看工程图')
    const pr=this.program=gl.createProgram()
    for(const [type,src] of [[gl.VERTEX_SHADER,VS],[gl.FRAGMENT_SHADER,FS]]){
      const sh=gl.createShader(type)
      gl.shaderSource(sh,src)
      gl.compileShader(sh)
      if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh))
      gl.attachShader(pr,sh)
    }
    gl.linkProgram(pr)
    if(!gl.getProgramParameter(pr,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(pr))
    gl.useProgram(pr)
    this.uni=Object.fromEntries(['basis','scale','selected','section','halfH','extent','pick','clipY','cap'].map(k=>[k,gl.getUniformLocation(pr,k)]))
    gl.enable(gl.DEPTH_TEST)
    this.vertices=gl.createBuffer()
    this.indices=gl.createBuffer()
    this.reset()
    let drag
    canvas.onpointerdown=e=>{
      canvas.setPointerCapture(e.pointerId)
      drag={x:e.clientX,y:e.clientY,a:this.a,b:this.b}
    }
    canvas.onpointermove=e=>{
      if(!drag)return
      this.a=drag.a-(e.clientX-drag.x)*.009
      this.b=clamp(drag.b+(e.clientY-drag.y)*.009,-Math.PI/2,Math.PI/2)
      this.request()
    }
    canvas.onpointercancel=()=>drag=null
    canvas.onpointerup=e=>{
      if(drag && Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4 && this.meta){
        this.draw(true)
        const px=new Uint8Array(4)
        const rect=canvas.getBoundingClientRect()
        gl.readPixels((e.clientX-rect.left)*canvas.width/rect.width,(rect.bottom-e.clientY)*canvas.height/rect.height,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px)
        let id=px[0]+px[1]*256
        if(!id){
          const hit=this.hot?.find(p=>Math.hypot(e.clientX-rect.left-p[0],e.clientY-rect.top-p[1])<p[2])
          if(hit)id=hit[3]
        }
        if(id && this.meta.groups.some(h=>h.id===id))onPick(id)
        this.draw()
      }
      drag=null
    }
    canvas.onwheel=e=>{
      e.preventDefault()
      this.zoom=clamp(this.zoom*Math.exp(-e.deltaY*.001),.5,4)
      this.request()
    }
    this.observer=new ResizeObserver(()=>this.request())
    this.observer.observe(canvas)
  }
  load(data,meta){
    const gl=this.gl
    const [v,t]=new Uint32Array(data,0,2)
    this.meta=meta
    this.extent=Math.max(...meta.size)
    this.count=t*3
    gl.bindBuffer(gl.ARRAY_BUFFER,this.vertices)
    this.sourceMesh=new Float32Array(data,8,v*7)
    let radius=0
    for(let i=0;i<this.sourceMesh.length;i+=7){
      const x=this.sourceMesh[i],y=this.sourceMesh[i+1],z=this.sourceMesh[i+2]
      radius=Math.max(radius,x*x+y*y+z*z)
    }
    this.orbitDiameter=2*Math.sqrt(radius)
    this.special=false
    gl.bufferData(gl.ARRAY_BUFFER,this.sourceMesh,gl.DYNAMIC_DRAW)
    for(const [key,size,off] of [['pos',3,0],['nor',3,12],['group',1,24]]){
      const i=gl.getAttribLocation(this.program,key)
      gl.enableVertexAttribArray(i)
      gl.vertexAttribPointer(i,size,gl.FLOAT,false,28,off)
    }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,this.indices)
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint32Array(data,8+v*28,t*3),gl.STATIC_DRAW)
    this.reset()
  }
  highlight(faces=[]){
    if(!this.sourceMesh || (!faces.length && !this.special))return
    const gl=this.gl, data=faces.length?this.sourceMesh.slice():this.sourceMesh
    for(const i of faces){
      const start=this.meta.ranges[i],stop=this.meta.ranges[i+1]
      for(let v=start;v<stop;v++)data[v*7+6]=65000
    }
    gl.bindBuffer(gl.ARRAY_BUFFER,this.vertices)
    gl.bufferSubData(gl.ARRAY_BUFFER,0,data)
    this.special=!!faces.length
    this.active=this.special?65000:0
    this.request()
  }
  reset(){
    this.a=.57
    this.b=.73
    this.zoom=1
    this.cut=false
    this.slice=this.meta?.datum[1]||0
    this.request()
  }
  request(){
    if(!this.raf)this.raf=requestAnimationFrame(()=>{this.raf=0;this.draw()})
  }
  draw(pick=false){
    if(!this.meta)return
    const {gl,canvas,uni,meta,a,b,extent}=this
    let w=canvas.clientWidth,h=canvas.clientHeight
    if(!w||!h)return
    const dp=Math.min(2,Math.max(1.35,devicePixelRatio))
    if(canvas.width!==Math.round(w*dp)||canvas.height!==Math.round(h*dp)){
      canvas.width=Math.round(w*dp);canvas.height=Math.round(h*dp)
    }
    gl.viewport(0,0,canvas.width,canvas.height)
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT|gl.STENCIL_BUFFER_BIT)
    const ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b)
    const ex=[ca,sa,0],ey=[-sa*sb,ca*sb,cb],ez=[sa*cb,-ca*cb,sb]
    const r=Math.min(w*.81,h*.81)/Math.max(extent,this.orbitDiameter)*this.zoom
    gl.uniformMatrix3fv(uni.basis,false,[ex[0],ey[0],ez[0],ex[1],ey[1],ez[1],ex[2],ey[2],ez[2]])
    gl.uniform3f(uni.scale,2*r/w,2*r/h,-.95/extent)
    gl.uniform1f(uni.selected,this.active||0)
    gl.uniform1f(uni.section,this.cut?1:0)
    gl.uniform1f(uni.clipY,this.slice)
    gl.uniform1f(uni.halfH,meta.size[2]/2)
    gl.uniform1f(uni.extent,extent)
    gl.uniform1i(uni.pick,pick?1:0)
    gl.drawElements(gl.TRIANGLES,this.count,gl.UNSIGNED_INT,0)
    if(pick)return
    if(this.cut){
      // Winding count of the clipped solid marks the exposed material, leaving bores open.
      gl.enable(gl.STENCIL_TEST)
      gl.disable(gl.DEPTH_TEST)
      gl.colorMask(false,false,false,false)
      gl.stencilFunc(gl.ALWAYS,0,255)
      gl.stencilOpSeparate(gl.FRONT,gl.KEEP,gl.KEEP,gl.DECR_WRAP)
      gl.stencilOpSeparate(gl.BACK,gl.KEEP,gl.KEEP,gl.INCR_WRAP)
      gl.drawElements(gl.TRIANGLES,this.count,gl.UNSIGNED_INT,0)
      gl.enable(gl.DEPTH_TEST)
      gl.colorMask(true,true,true,true)
      gl.stencilOp(gl.KEEP,gl.KEEP,gl.KEEP)
      gl.stencilFunc(gl.NOTEQUAL,0,255)
      gl.uniform1i(uni.cap,1)
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4)
      gl.uniform1i(uni.cap,0)
      gl.disable(gl.STENCIL_TEST)
    }
    const project=p=>[w/2+dot(p,ex)*r,h/2-dot(p,ey)*r]
    const ov=this.overlay
    ov.setAttribute('viewBox','0 0 '+w+' '+h)
    ov.replaceChildren()
    const ax=w-43,ay=h-38
    for(let i=0;i<3;i++){
      let color=['#ff8660','#74d3b0','#78b8ff'][i]
      child(ov,'line',{x1:ax,y1:ay,x2:ax+ex[i]*21,y2:ay-ey[i]*21,stroke:color,'stroke-width':1.5})
      child(ov,'text',{x:ax+ex[i]*29,y:ay-ey[i]*29+3,fill:color,'text-anchor':'middle','font-size':10},'XYZ'[i])
    }
    this.hot=[]
    const group=meta.groups.find(g=>g.id===this.active)
    for(const g of meta.groups){
      if(g.count<2)continue
      for(const [x,y] of g.pts)
        this.hot.push([...project([x,y,sb>=0?g.high:g.low]),Math.max(5,g.dia*.5*r),g.id])
    }
    this.hot.sort((a,b)=>a[2]-b[2])
    if(!group||!this.guide||this.cut)return
    const pat=group.pattern, z=sb>=0?group.high:group.low
    const ring=(x,y,radius,props)=>{
      let p=project([x,y,z])
      child(ov,'ellipse',{cx:p[0],cy:p[1],rx:radius*r,ry:Math.abs(sb)*radius*r,fill:'none',stroke:'#ffad53','stroke-width':1.5,...props})
      return p
    }
    if(pat)ring(...pat.center,pat.diameter*.5,{'stroke-dasharray':'5 5','stroke-width':1.3})
    const anchors=group.pts.map(([x,y])=>ring(x,y,group.dia*.5,{'stroke-width':1.8,fill:'#ff8e282b'}))
    if(this.review && !pat){
      const {current,index}=this.review
      const [x,y]=anchors[current.i],radius=Math.max(8,group.dia*.5*r+3)
      child(ov,'circle',{cx:x,cy:y,r:radius,stroke:'#fff','stroke-width':2,fill:'#ff8127a0'})
      const tx=Math.max(32,Math.min(w-32,x+(x>w/2?-46:46)))
      const ty=Math.max(26,Math.min(h-26,y+(y<80?42:-42)))
      child(ov,'line',{x1:x,y1:y,x2:tx,y2:ty,stroke:'#ffbf73','stroke-width':1.6})
      child(ov,'rect',{x:tx-24,y:ty-12,width:48,height:24,rx:4,fill:'#ffb565'})
      child(ov,'text',{x:tx,y:ty+4.5,fill:'#102030','font-size':13,'text-anchor':'middle','font-weight':700},'#'+(index+1))
      return
    }
    if(this.review && pat){
      const {current,next}=this.review
      const cc=project([...pat.center,z])
      const a=anchors[current.i],b=anchors[next.i]
      const path=[cc,a]
      for(let k=0;k<=45;k++){
        const phi=(current.deg+current.step*k/45)*Math.PI/180
        path.push(project([pat.center[0]+Math.cos(phi)*pat.diameter*.5,pat.center[1]+Math.sin(phi)*pat.diameter*.5,z]))
      }
      path.push(b)
      child(ov,'polygon',{points:path.join(' '),stroke:'#ffb461','stroke-width':2,fill:'#ffae514a'})
      child(ov,'circle',{cx:a[0],cy:a[1],r:Math.max(9,group.dia*.55*r),stroke:'#fff','stroke-width':2,fill:'#ff8027bb'})
      const phi=(current.deg+current.step*.5)*Math.PI/180
      const [x,y]=project([pat.center[0]+Math.cos(phi)*pat.diameter*.70,pat.center[1]+Math.sin(phi)*pat.diameter*.70,z])
      child(ov,'rect',{x:x-30,y:y-12,width:60,height:24,rx:5,fill:'#ffb461'})
      child(ov,'text',{x,y:y+5,fill:'#102030','text-anchor':'middle','font-weight':650},+current.step.toFixed(2)+'°')
      return
    }
    const p=anchors.sort((u,v)=>(u[1]-u[0])-(v[1]-v[0]))[0]
    const tx=Math.min(w-95,p[0]+42),ty=Math.max(24,p[1]-46)
    if(p[0]>0 && p[0]<w && p[1]>0 && p[1]<h){
      child(ov,'polyline',{points:[p,[tx,ty],[tx+12,ty]].join(' '),fill:'none',stroke:'#ffb565','stroke-width':1.3})
      child(ov,'circle',{cx:p[0],cy:p[1],r:3.1,fill:'#ffb565'})
      child(ov,'rect',{x:tx+9,y:ty-12,width:76,height:24,rx:4,fill:'#ffb565'})
      child(ov,'text',{x:tx+47,y:ty+4.4,'text-anchor':'middle',fill:'#112035','font-size':12,'font-weight':700},group.count+'× Ø'+(+group.dia.toFixed(3)))
    }
  }
}
