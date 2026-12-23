import {Model} from './model.js'
import {engineering} from './engineering.js'
const $=id=>document.getElementById(id)
const icons={
  plus:'M12 5v14M5 12h14',minus:'M5 12h14',down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',
  box:'M12 2 2.8 7v10l9.2 5 9.2-5V7ZM3 7l9 5 9-5m-9 5v10M7 4.7l9.3 5',
  sheet:'M5 2h10l5 5v15H5zM14 2v6h6M8 12h9m-9 4h9',
  focus:'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 10v4m-2-2h4',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  settings:'M3 6h6m4 0h8M3 12h11m4 0h3M3 18h3m4 0h11M13 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0M18 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0M10 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  mouse:'M5 10a7 7 0 1 1 14 0v4a7 7 0 1 1-14 0ZM12 7v4',
  expand:'M8 4H4v4M16 4h4v4M8 20H4v-4m12 4h4v-4',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1m0 3h.01',
  close:'M5 5l14 14M5 19 19 5',
  check:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M7 12l3 3 7-7',
  warn:'M12 3 2 21h20zM12 9v5m0 3h.01'
}
const icon=k=>'<i><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[k]+'"/></svg></i>'
for(let el of document.querySelectorAll('[data-icon]'))el.outerHTML=icon(el.dataset.icon)
const fmt=n=>String(+n.toFixed(3))
let model,meta,params,active,source,samples,version=0,zoom=1,px=0,py=0,timer
let review=null
let tracking=false
let pages=[]
const sleep=ms=>new Promise(r=>setTimeout(r,ms))

function notice(message){
  $('toast').textContent=message
  $('toast').hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>$('toast').hidden=true,4800)
}
let activeJob=null,previous=null,changes=[]
$('gate').onclick=()=>$('engNav').querySelector('[data-tab=qa]').click()
$('abortJob').onclick=async()=>{
  const key=activeJob
  ++version
  busy()
  $('abortJob').hidden=true
  $('gate').textContent='已取消'
  $('export').disabled=true
  if(key)await request('cancel',{key}).catch(report)
  notice('分析已取消，请重新选择零件')
}
function busy(message,sub=''){
  $('busy').hidden=!message
  $('progress').textContent=message||''
  $('sub').textContent=sub
}
async function request(path,body){
  const res=await fetch('/api/'+path,body?{method:'POST',headers:{'X-Axis':'1'},body:body instanceof File?body:JSON.stringify(body)}:{})
  const data=await res.json()
  if(!res.ok)throw Error(data.error||'请求失败')
  return data
}
function report(err){
  console.error(err)
  notice(err.message)
  $('samples').value=source?.id||samples[0].id
  if(!meta)$('status').textContent='请重新导入'
  busy()
}
async function load(sample,axis='auto'){
  const token=++version
  $('export').disabled=true
  $('gate').textContent='分析中'
  busy('正在分析 '+sample.file,'计算实体投影和截面，复杂零件首次载入需要一些时间')
  const {key}=await request('prepare',{source:sample.id,axis})
  if(token!==version)return
  activeJob=key
  $('abortJob').hidden=false
  for(;;){
    if(token!==version)return
    const job=await request('job/'+key)
    if(job.error)throw Error(job.message)
    if(job.ready)break
    await sleep(350)
  }
  $('abortJob').hidden=true
  if(token!==version)return
  busy('正在生成工程图','关联孔段与尺寸')
  const q={source:sample.id,key,axis,title:sample.title,code:sample.code,engineering:{mode:new URLSearchParams(location.search).get('learn')==='1'||new URLSearchParams(location.search).get('mode')==='classic'?'classic':'standard'},marked:true,centers:true,hidden:false}
  const [preview,bin]=await Promise.all([request('preview',q),fetch('/api/mesh/'+key).then(r=>r.arrayBuffer())])
  if(token!==version)return
  if(review)endReview()
  source=sample
  $('samples').value=source.id
  changes=[]
  params=q
  active=preview.meta.groups[0]?.id||0
  model?.load(bin,preview.meta)
  if(model)model.guide=true
  $('guide').setAttribute('aria-pressed','true')
  setView('orbit')
  fit()
  render(preview)
  busy()
}
async function change(diff){
  if(!params)return
  const token=++version
  const q={...params,...diff}
  const last=params.engineering
  const previousReview=review
  $('export').disabled=true
  $('status').textContent='正在更新图纸'
  try{
    const result=await request('preview',q)
    if(token!==version)return
    if(diff.engineering)changes.push({before:last,after:q.engineering,time:new Date().toLocaleTimeString()})
    params=q
    render(result)
    if(previousReview&&previousReview.h.id===active&&q.marked&&q.ids.includes(active)){
      review=previousReview
      if(model)$('bbox').textContent=model.b<0?'背面复核 · +Y 朝下':'正面复核 · +Y 朝上'
      checkHole()
    }
  }catch(e){report(e)}
  finally{if(token===version)$('export').disabled=false}
}
function render({meta:m,svg,extra=[]}){
  meta=m
  params.ticket=m.ticket
  params.revision=m.revision
  const b=m.decision.blocks.length
  $('gate').textContent=!params.marked?'仅轮廓 · 未质检':b?'阻断 '+b:'审阅稿 · 质检'
  $('gate').classList.toggle('blocked',b>0)
  $('export').classList.toggle('blocked',b>0)
  $('export').title=!params.marked?'恢复自动标注并重新质检':b?'请先处理阻断项':'导出审阅稿'
  $('export').innerHTML=icon(b?'warn':'download')+(!params.marked?'恢复标注':b?'处理阻断':'导出图纸')
  params.ids??=meta.groups.map(h=>h.id)
  pages=[svg,...extra]
  $('page').replaceChildren(...pages.map((_,i)=>new Option((i+1)+' / '+pages.length,i)))
  $('page').hidden=pages.length===1
  const match=m.pageGroups.findIndex(groups=>groups.includes(active))
  showPage(Math.max(0,match))
  $('modelTitle').textContent=params.title
  $('bbox').textContent=m.size.map(fmt).join(' × ')+' mm'
  $('scale').textContent=m.scale
  $('count').textContent=m.dims+' 项标注'
  document.querySelector('.sheetStatus .tag').textContent=m.paper||'A3'
  $('hidden').checked=params.hidden
  $('centers').checked=params.centers
  $('annotated').classList.toggle('chosen',params.marked)
  $('blank').classList.toggle('chosen',!params.marked)
  $('num').textContent=m.groups.length
  $('manage').disabled=!m.groups.length
  $('included').textContent=(params.marked?params.ids.length:0)+' 组入图'
  $('tabs').innerHTML=m.groups.map(h=>'<button data-select="'+h.id+'" class="'+(params.ids.includes(h.id)?'':'excluded')+'">'+h.label+'</button>').join('')
  $('status').textContent=meta.cut?'图纸已生成':'断面缺失，请更换视向'
  $('summary').textContent='1 实体　'+m.faces.toLocaleString()+' 个面　'+m.triangles.toLocaleString()+' 个三角形'
  $('projection').textContent=(m.exact?'曲线消隐':'网格消隐')+'　 /　'+(params.axis==='auto'?'自动主视 ':'主视 ')+m.axis+'　 /　mm'
  $('export').disabled=false
  position()
  select(active)
  engineering(meta,params.engineering,{source:source.id,history:changes,
    restore:()=>change({ids:meta.groups.map(h=>h.id),marked:true,engineering:{...params.engineering,edits:{}}}),
    undo:()=>{const step=changes.pop();if(step)change({engineering:step.before}).then(()=>changes.pop())},
    remember:()=>{previous={page:+$('page').value,zoom,px,py}},
    back:()=>{if(previous&&pages[previous.page]){showPage(previous.page);({zoom,px,py}=previous);position()}else fit();model?.highlight([])},
    locate:at=>{
      const w=Math.min($('space').clientWidth-40,($('space').clientHeight-38)*420/297)
      zoom=2.8;px=(210-at[0])*w*zoom/420;py=(148.5-at[1])*w*zoom/420;position()
    },
    rank:()=>request('view-review',{key:params.key}),
    orient:axis=>load({...source,title:params.title,code:params.code},axis).catch(report),
    pmi:()=>request('pmi',{source:source.id}),page:i=>{showPage(i);fit()},mesh:ids=>model?.highlight(ids),
    apply:diff=>change({engineering:{...params.engineering,...diff}})})
}
function showPage(index){
  $('page').value=String(index)
  $('paper').innerHTML=pages[index]
}
$('page').onchange=()=>{
  const index=+$('page').value
  showPage(index)
  fit()
  select(meta.pageGroups[index][0]||0)
}
function select(id){
  if(review)endReview()
  active=id
  const page=meta.pageGroups?.findIndex(groups=>groups.includes(id))??-1
  if(page>=0&&page!==+$('page').value){showPage(page);if(!tracking)fit()}
  $('locate').hidden=page<0
  if(page<0&&tracking)fit()
  if(model){model.highlight([]);model.active=id;model.request()}
  let h=meta.groups.find(h=>h.id===id)
  if(!h){
    $('info').textContent='当前视向下未识别到闭合内圆柱，可在图纸设置中更换方向。'
    return
  }
  const p=h.pattern
  $('paper').querySelectorAll('[data-id]').forEach(el=>el.classList.toggle('active',+el.dataset.id===id))
  if(tracking)focusGroup()
  $('tabs').querySelectorAll('button').forEach(el=>el.setAttribute('aria-pressed',String(+el.dataset.select===id)))
  const tab=$('tabs').querySelector('[aria-pressed=true]')
  if(tab)$('tabs').scrollLeft=tab.offsetLeft-$('tabs').offsetLeft-($('tabs').clientWidth-tab.clientWidth)/2
  const scattered=!p&&h.pts.length>1
  const flag=p?(p.equal?'等分孔组':'不等分 · 逐孔复核'):scattered?'逐孔查坐标':'内圆柱段'
  const cells=p?[['分度圆直径','Ø'+fmt(p.diameter)],['角度间隔',p.equal?fmt(p.pitch)+'°':fmt(p.minAngle)+'° – '+fmt(p.maxAngle)+'°']]:
        scattered?[['孔心 X 范围',extent(h.pts,0)],['孔心 Y 范围',extent(h.pts,1)]]:
        [['孔心 X',fmt(h.pts[0][0])],['孔心 Y',fmt(h.pts[0][1])]]
  cells.push(['轴向跨度',fmt(h.depth)+' mm'])
  $('info').innerHTML='<div class="spec"><strong>'+h.count+' × Ø'+fmt(h.dia)+' <small>mm</small></strong><button id="review" class="flag '+(p&&!p.equal?'warn':'')+'">'+icon(p&&!p.equal?'warn':scattered?'focus':'check')+flag+(p||scattered?icon('right'):'')+'</button></div><dl>'+
    cells.map(([k,v])=>'<div><dt>'+k+'</dt><dd>'+v+'</dd></div>').join('')+'</dl>'
  if(!p&&!scattered){$('review').disabled=true;return}
  $('review').title=p?'逐孔检查坐标和相邻夹角':'按孔位表中的序号检查坐标'
  $('review').onclick=()=>{
    if(model){
      setView('plan')
      model.guide=true
      $('guide').setAttribute('aria-pressed','true')
      model.zoom=.88
      if(h.low+h.high<0)model.b=-Math.PI/2
      $('bbox').textContent=(model.b<0?'背面复核 · +Y 朝下':'正面复核 · +Y 朝上')
    }
    const rows=h.pts.map(([x,y],i)=>{
      if(!p)return {x,y,i}
      const angle=Math.atan2(y-p.center[1],x-p.center[0])*180/Math.PI
      return {x,y,i,deg:Math.round(((angle+360)%360)*10000)/10000%360}
    }).sort((a,b)=>p?a.deg-b.deg:a.x-b.x||a.y-b.y)
    if(p)rows.forEach((row,i)=>row.step=(rows[(i+1)%rows.length].deg-row.deg+360)%360)
    const minStep=p?Math.min(...rows.map(v=>v.step)):null
    review={rows,index:p?rows.findIndex(r=>r.step===minStep):0,h}
    checkHole()
  }
}
function extent(pts,j){
  const values=pts.map(pt=>pt[j]),lo=Math.min(...values),hi=Math.max(...values)
  return lo===hi?fmt(lo):fmt(lo)+' ~ '+fmt(hi)
}
function checkHole(){
  const {rows,index,h}=review
  const current=rows[index],next=rows[(index+1)%rows.length]
  if(model){model.review={current,next,index};model.request()}
  $('paper').querySelectorAll('.ring.active').forEach((el,i)=>el.classList.toggle('one',i===current.i))
  const label=h.pattern?'间隔 '+fmt(current.step)+'°':h.label+' · Ø'+fmt(h.dia)
  const third=h.pattern?'<dt>从 +X 起算</dt><dd>'+fmt(current.deg)+'°</dd>':'<dt>轴向跨度 / mm</dt><dd>'+fmt(h.depth)+'</dd>'
  $('info').innerHTML='<div class="inspect"><button id="prev" aria-label="上一孔">‹</button><strong>孔 '+(index+1)+' / '+rows.length+'</strong><button id="next" aria-label="下一孔">›</button><span>'+label+'</span><button id="finish">退出复核</button></div>'+
    '<dl><div><dt>X / mm</dt><dd>'+fmt(current.x)+'</dd></div><div><dt>Y / mm</dt><dd>'+fmt(current.y)+'</dd></div><div>'+third+'</div></dl>'
  $('next').onclick=()=>{review.index=(index+1)%rows.length;checkHole()}
  $('prev').onclick=()=>{review.index=(index-1+rows.length)%rows.length;checkHole()}
  $('finish').onclick=()=>{endReview();select(active);setView('orbit')}
}
function endReview(){
  review=null
  if(meta)$('bbox').textContent=meta.size.map(fmt).join(' × ')+' mm'
  if(model){model.review=null;model.request()}
  $('paper').querySelectorAll('.one').forEach(el=>el.classList.remove('one'))
}
function setView(id){
  if(!model)return
  if(review){endReview();select(active)}
  model.reset()
  if(id==='plan'){model.a=0;model.b=Math.PI/2}
  if(id==='slice'){
    model.a=.24;model.b=.34;model.cut=true
    const group=meta.groups.find(g=>g.id===active)
    const row=group?.pts.length===1?group.pts[0][1]:group?.pattern?.center?.[1]
    if(Number.isFinite(row)&&Math.abs(row)<=model.meta.size[1]*.49)model.slice=row
    $('plane').value=model.slice/model.meta.size[1]*100
    $('depth').textContent=fmt(model.slice)+' mm'
  }
  $('hint').hidden=model.cut
  document.querySelector('.sliceBar').hidden=!model.cut
  for(let k of ['plan','orbit','slice'])$(k).classList.toggle('chosen',k===id)
  model.request()
}
for(let k of ['plan','orbit','slice'])$(k).onclick=()=>setView(k)
$('plane').oninput=()=>{
  model.slice=+$('plane').value*meta.size[1]/100
  $('depth').textContent=fmt(model.slice)+' mm'
  model.request()
}
$('guide').onclick=()=>{
  if(!model)return
  model.guide=!model.guide
  $('guide').setAttribute('aria-pressed',String(model.guide))
  model.request()
}
$('tabs').onclick=e=>{if(e.target.dataset.select)select(+e.target.dataset.select)}
$('annotated').onclick=()=>change({marked:true,centers:params?.marked?params.centers:true})
$('blank').onclick=()=>change({marked:false,centers:false})
$('hidden').onchange=()=>change({hidden:$('hidden').checked})
$('centers').onchange=()=>change({centers:$('centers').checked})
function position(){
  const box=$('space'),p=$('paper')
  const w=Math.min(box.clientWidth-40,(box.clientHeight-38)*420/297)
  const limitX=Math.max(0,(w*zoom-box.clientWidth)/2+36)
  const limitY=Math.max(0,(w*zoom*297/420-box.clientHeight)/2+36)
  px=Math.max(-limitX,Math.min(limitX,px))
  py=Math.max(-limitY,Math.min(limitY,py))
  p.style.width=w+'px'
  p.style.transform='translate(-50%,-50%) translate('+px+'px,'+py+'px) scale('+zoom+')'
  $('ratio').textContent=Math.round(zoom*100)+'%'
}
function magnify(f,x=0,y=0){
  setTracking(false)
  const next=Math.max(1,Math.min(9,zoom*f))
  px=x-(x-px)*next/zoom;py=y-(y-py)*next/zoom
  zoom=next
  if(zoom===1)px=py=0
  position()
}
function setTracking(flag){
  tracking=flag
  $('locate').setAttribute('aria-pressed',String(flag))
  $('locate').querySelector('span').textContent=flag?'查看整图':'定位标注'
}
function focusGroup(){
  const box=$('space'),paper=$('paper'),rings=[...paper.querySelectorAll('.ring.active')]
  if(!rings.length)return fit()
  const points=rings.flatMap(c=>{
    const x=+c.getAttribute('cx'),y=+c.getAttribute('cy'),r=+c.getAttribute('r')
    return [[x-r,y-r],[x+r,y+r]]
  })
  // The upper block carries the diameter text. Exclude the table and the separate pitch callout.
  for(const t of paper.querySelectorAll('text.active')){
    const m=t.transform.baseVal.getItem(0).matrix
    if(m.f>=208||t.textContent.startsWith('PCD'))continue
    const b=t.getBBox()
    points.push([m.e+b.x,m.f+b.y],[m.e+b.x+b.width,m.f+b.y+b.height])
  }
  const x=points.map(p=>p[0]),y=points.map(p=>p[1])
  const x0=Math.min(...x),x1=Math.max(...x),y0=Math.min(...y),y1=Math.max(...y)
  const scale=paper.offsetWidth/420
  if(!scale)return
  zoom=Math.max(1,Math.min(5,box.clientWidth/((x1-x0+24)*scale),box.clientHeight/((y1-y0+24)*scale)))
  px=(210-(x0+x1)/2)*scale*zoom
  py=(148.5-(y0+y1)/2)*scale*zoom
  position()
}
function fit(){setTracking(false);px=py=0;zoom=1;position()}
$('locate').onclick=()=>{
  if(tracking)return fit()
  setTracking(true)
  focusGroup()
}
$('plus').onclick=()=>magnify(1.35)
$('minus').onclick=()=>magnify(1/1.35)
$('fit').onclick=$('ratio').onclick=fit
new ResizeObserver(()=>{position();if(tracking)focusGroup()}).observe($('space'))
function zoomAt(e,f){
  const r=$('space').getBoundingClientRect()
  magnify(f,e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)
}
$('space').onwheel=e=>{e.preventDefault();zoomAt(e,Math.exp(-e.deltaY*.0016))}
$('space').ondblclick=e=>zoom>1?fit():zoomAt(e,2.7)
let drag
$('space').onpointerdown=e=>{
  drag={x:e.clientX,y:e.clientY,px,py,id:e.target.dataset.id}
  $('space').setPointerCapture(e.pointerId)
}
$('space').onpointermove=e=>{
  if(!drag||zoom<=1)return
  if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)return
  if(tracking)setTracking(false)
  px=drag.px+e.clientX-drag.x;py=drag.py+e.clientY-drag.y
  position()
}
$('space').onpointerup=e=>{
  if(drag?.id && Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4)select(+drag.id)
  drag=null
}
$('space').onpointercancel=()=>drag=null

function modal(title,html){
  $('caption').textContent=title
  $('content').innerHTML=html
  $('modal').showModal()
}
$('close').onclick=()=>$('modal').close()
$('settings').onclick=()=>{
  if(!meta)return
  modal('图纸设置','<form id="prefs"><label>零件名称<input id="title" required maxlength="20"></label><label>图纸编号<input id="code" required maxlength="16" pattern="[a-zA-Z0-9_.\\-]+"></label><label>主视方向<select id="axis">'+
    ['auto','Z','-Z','Y','-Y','X','-X'].map(k=>'<option value="'+k+'">'+(k==='auto'?'自动 · 综合结构评分':k)+'</option>').join('')+
    '</select></label><div class="axisStats">'+(meta.choices||[]).map(c=>'<div class="'+(c.axis.replace('-','')===meta.axis.replace('-','')?'current':'')+'"><b>'+c.axis+' 向</b><span>'+c.positions+' 个孔位</span><small>'+c.segments+' 段 · '+c.groups+' 组</small></div>').join('')+'</div>'+
    '<p class="fine">同心孔段按一个孔位计数。按投影范围、安装面、孔系与轴向综合评分。更换方向将重置基准与人工标注，恢复全选。</p><button class="primary">更新图纸</button></form>')
  $('title').value=params.title;$('code').value=params.code;$('axis').value=params.axis
  $('prefs').onsubmit=e=>{
    e.preventDefault()
    const title=$('title').value.trim(),code=$('code').value.trim(),axis=$('axis').value
    if(!title || !code.replaceAll('.',''))return
    $('modal').close()
    if(params.axis!==axis)load({...source,title,code},axis).catch(report)
    else change({title,code})
  }
}
$('manage').onclick=()=>{
  modal('选择入图孔段','<p>默认全部入图。超过一页容量或引线过密时自动分页。取消勾选将同步移除对应的标注和坐标记录。</p>'+
    meta.groups.map(h=>'<label class="row"><input type="checkbox" value="'+h.id+'" '+(params.ids.includes(h.id)?'checked':'')+'>'+h.label+'　'+h.count+' × Ø'+fmt(h.dia)+'<span>'+(h.pattern?(h.pattern.equal?'等分':'不等分')+' · Ø'+fmt(h.pattern.diameter):'跨度 '+fmt(h.depth))+'</span></label>').join('')+
    '<p class="err" id="limit"></p><button class="primary" id="apply">更新标注</button>')
  $('apply').onclick=()=>{
    const ids=[...$('content').querySelectorAll('input:checked')].map(el=>+el.value)
    $('modal').close()
    if(ids.length&&!ids.includes(active))active=ids[0]
    change({ids,marked:true})
  }
}
async function exportDrawings(){
  if(!params)return
  busy('正在导出图纸','写入原生尺寸，生成 PDF 与孔心坐标表')
  try{
    const result=await request('export',params)
    busy()
    const groups=meta.groups.filter(h=>params.marked&&params.ids.includes(h.id))
    const total=groups.reduce((n,h)=>n+h.count,0)
    modal('审阅稿已导出','<div class="receipt"><div><b>'+result.pages+'</b>页 '+result.paper+'</div><div><b>'+result.dims+'</b>可编辑尺寸</div><div><b>'+groups.length+'</b>入图孔组</div><div><b>'+total+'</b>孔段记录</div></div>'+
      '<p>DXF 按 1∶1 毫米输出。'+(total?'CSV 序号对应当前主视方向的逐孔复核顺序。':'本次未包含孔组，CSV 仅含表头。')+'</p><div class="files">'+
      [['decision.json','复核结论'],['sheet.dxf','DXF · 图纸'],['sheet.pdf','PDF · 审阅'],['sheet.svg','SVG · 矢量'],['holes.csv','CSV · 孔表'],...(result.engineering?[['engineering.json','JSON · 工程记录']]:[])].map(([file,title])=>'<a download href="/file/'+result.token+'/'+file+'">'+title+icon('download')+'</a>').join('')+
      '</div><details class="destination"><summary>查看本机保存位置</summary><code id="folder"></code></details><p class="fine">AutoCAD 已加载插件时，在毫米模型空间执行 <code>AXISIN</code> 即可导入本次图纸。使用 AXISPAGE 翻页、AXISLOCATE 查尺寸、AXISCHECK 核验，最后 AXISDWG 生成 DWG。再次导出会更新导入目标。</p>')
    $('folder').textContent=result.folder
    $('content').insertAdjacentHTML('beforeend','<p class="fine">执行 <code>AXISDWG</code> 可在同一目录另存原生 DWG，保留当前画布。</p>')
    $('status').textContent='导出完成'
  }catch(e){report(e)}
}
$('export').onclick=()=>{
  if(meta?.decision?.blocks?.length){
    if(params?.engineering.mode==='classic'||!params?.marked){
      const engineering={...params.engineering}
      if(engineering.mode==='classic')engineering.mode='standard'
      change({marked:true,centers:true,engineering})
      notice('已请求重新标注，复核后可导出审阅稿')
    }else $('gate').click()
    return
  }
  if(params?.marked)return exportDrawings()
  modal('当前为仅轮廓模式','<p>直接导出将不含尺寸和孔表记录。可以先恢复自动标注，也可以继续导出轮廓。</p><button id="restore" class="primary">恢复标注并导出</button><button id="outlines">仅导出轮廓</button>')
  $('restore').onclick=async()=>{
    $('modal').close()
    await change({marked:true,centers:true})
    if(params.marked&&!$('export').disabled)await exportDrawings()
  }
  $('outlines').onclick=()=>{$('modal').close();exportDrawings()}
}
$('help').onclick=()=>{
  modal('使用说明','<p><b>1　选择零件</b><br>从顶部切换样件，或拖入单实体 STEP / STP 文件。文件只保存到本机。自动比较各方向的平面、孔系、投影范围与主轴。在图纸设置中可查看分向统计、切换视向。</p><p><b>2　对照孔壁和尺寸</b><br>点孔段编号、孔壁或表格行，橙色显示关联位置。圆环为投影提示，可能包含背面特征。剖切滑杆仅影响模型，图纸 A–A 固定通过基准点。</p><p><b>3　复核图纸</b><br>滚轮放大，拖动平移，双击局部查看。只对当前视向平行的内圆柱段分组。孔段跨度不等于钻深。斜孔、孔口和公差请人工确认。</p><p><b>4　导出</b><br>全部已选孔段将按容量自动分页，PDF 逐页打印，DXF 并排显示。CSV 按主视包围盒中心计坐标，角度从 +X 逆时针起算。图纸为审阅稿。</p>'+
    (meta?'<p class="fine">本次未归入孔表的候选含 '+meta.off+' 个非轴向内圆柱面及 '+meta.partial+' 组未闭合柱面。面数不等于孔数。</p>':'')+
    (new URLSearchParams(location.search).get('learn')==='1'?'':'<a href="/?learn=1" target="_blank" rel="noopener">孔系实操 · 20 步 ↗</a>　<a href="/?sample=ax&learn=2" target="_blank" rel="noopener">机械制图实操 ↗</a>'))
}
function list(){
  $('samples').replaceChildren(...samples.map(s=>new Option(s.file+'　/　'+s.title,s.id)))
}
$('samples').onchange=()=>load(samples.find(s=>s.id===$('samples').value)).catch(report)
$('import').onclick=()=>$('file').click()
async function upload(file){
  if(!file)return
  if(!/\.(stp|step)$/i.test(file.name)||file.size>64000000){notice('请选择小于 64 MB 的 STEP 或 STP 单零件');return}
  busy('正在读取本地模型')
  const {source:id}=await request('upload',file)
  const title=file.name.replace(/\.[^.]+$/,'').replace(/[^\u4e00-\u9fa5A-Za-z0-9_() -]/g,'').trim().slice(0,20)||'新零件'
  const sample={id,file:file.name,title,code:'AX-'+id.slice(0,6).toUpperCase()}
  if(!samples.some(s=>s.id===id))samples.push(sample)
  list()
  await load(sample)
}
$('file').onchange=e=>{upload(e.target.files[0]).catch(report);e.target.value=''}
document.ondragover=e=>{e.preventDefault();if($('busy').hidden&&!$('modal').open)$('drop').hidden=false}
document.ondragleave=e=>{if(!e.relatedTarget)$('drop').hidden=true}
document.ondrop=e=>{
  e.preventDefault();$('drop').hidden=true
  if($('busy').hidden&&!$('modal').open)upload(e.dataTransfer.files[0]).catch(report)
}
try{model=new Model($('mesh'),$('overlay'),select)}
catch(e){notice(e.message);$('hint').textContent='三维视图需启用 WebGL 2'}
$('export').disabled=true
request('info').then(r=>{
  samples=r.samples
  list()
  const urlParams=new URLSearchParams(location.search)
  const start=urlParams.get('sample')||(urlParams.get('learn')==='1'?'large':'ax')
  return load(samples.find(s=>s.id===start)||samples[0])
}).catch(e=>{busy();notice(e.message)})

// Use the ordinary workbench in both modes. The optional guide only observes its controls.
if(new URLSearchParams(location.search).get('learn')==='1'){
  import('./practice.js').catch(()=>notice('练习面板无法载入，仍可使用项目根目录的实操手册。'))
}
