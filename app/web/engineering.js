const el=id=>document.getElementById(id)
const panel=el('engPanel')
const nav=el('engNav')
const viewName={top:'主视',front:'正投影',side:'右视',left:'左视',section:'A-A',iso:'等轴测',rear:'后视',bottom:'仰视',aux:'辅助'}
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const num=v=>Number(v.toFixed(3))
let tab='classic',env,doc,opts,featureId,selectedDim

function focus(fid,id,issue){
  const f=doc.features.find(v=>v.id===fid)
  const dims=[...doc.plan,...doc.overview]
  const dm=id?dims.find(v=>v.id===id):dims.find(v=>v.refs.includes(fid))
  const candidate=!dm&&id?[...doc.deferred,...doc.hiddenDims].find(x=>x.id===id):null
  const row=doc.coordinates.find(r=>r.fid===fid)
  if(!f&&!issue&&!dm)return
  featureId=fid
  selectedDim=id
  const index=issue?.page||dm?.page||row?.page||1
  env.page(index-1)
  env.mesh(f?.faces||[])
  const paper=el('paper')
  const nodes=[...paper.querySelectorAll('[data-fid],[data-id]')].filter(n=>
    (id?n.dataset.dim===id:n.dataset.fid===fid||n.dataset.dim===dm?.id&&!!dm||f?.group&&+n.dataset.id===f.group))
  nodes.forEach(n=>n.classList.add('eng-focus'))
  let at=issue?.location||dm?.location||row?.location
  if(candidate)at=[111+(candidate.a[0]+candidate.b[0])*doc.factor/2,123-(candidate.a[1]+candidate.b[1])*doc.factor/2]
  if(!at&&!nodes.length&&f)at=[111+doc.factor*f.position[0],123-doc.factor*f.position[1]]
  if(at){
    const ring=document.createElementNS('http://www.w3.org/2000/svg','circle')
    for(const [k,v] of Object.entries({cx:at[0],cy:at[1],r:7,fill:'#ff8f1d22',stroke:'#ed801f','stroke-width':.65}))ring.setAttribute(k,v)
    paper.querySelector('svg')?.append(ring)
  }
  panel.querySelectorAll('[data-feature]').forEach(b=>b.classList.toggle('current',id?b.dataset.dim===id:b.dataset.feature===fid))
  const box=el('featureFocus')
  if(box&&f){
    const p=Object.entries(f.params).filter(([k,v])=>typeof v==='number'&&!['phase','sense','sign','long','short'].includes(k))
    const names={dia:'直径',length:'长度',lo:'下界',hi:'上界',angle:'角度',width:'宽度',depth:'深度',height:'高度',count:'数量',start:'起角',pitch:'节距',leg:'投影',pcd:'分度圆',radius:'半径',mouth:'入口'}
    box.innerHTML='<code>'+f.id+'</code> '+esc(f.type)+'　'+p.slice(0,6).map(([k,v])=>esc(names[k]||k)+' '+num(v)).join(' · ')+
      '<br>实体 '+f.solid+'　面 '+(f.faces.slice(0,5).join(' / ')||'整体')+'　'+(viewName[f.view]||'')+
      (f.review?'<br><span class="warn">'+esc(f.review)+'</span>':'')
  }
}

function tree(){
  const grouped=new Map()
  for(const f of doc.features){
    if(!grouped.has(f.type))grouped.set(f.type,[])
    grouped.get(f.type).push(f)
  }
  const review=doc.features.filter(f=>f.review)
  if(review.length)grouped.set('待人工确认',review)
  panel.innerHTML='<div class="metric">'+esc(doc.partType)+'　·　'+doc.features.length+' 项特征<span>'+doc.faces+' 个面</span></div>'+
    '<div id="featureFocus" class="focus">点选特征，同步定位实体面及图纸。</div>'+
    [...grouped].map(([key,rows])=>'<details><summary>'+esc(key)+'<span>'+rows.length+'</span></summary>'+
    rows.map(f=>'<button data-feature="'+f.id+'"><code>'+f.id+'</code>'+f.position.map(num).join(' , ')+
    '<em class="'+(f.review?'warn':'')+'">'+(f.review?'待确认':f.status==='complete'?'已表达':viewName[f.view])+'</em></button>').join('')+'</details>').join('')
  panel.querySelectorAll('button').forEach(b=>b.onclick=()=>focus(b.dataset.feature))
}

function views(){
  const selected=opts.views||doc.views
  panel.innerHTML='<div class="metric">当前主视 '+esc(doc.axis)+'　·　'+esc(doc.partType)+'</div>'+
    '<p>'+doc.choices.map(c=>esc(c.axis)+' 向 '+c.positions+' 个孔位 · '+c.score+' 分').join('　')+'</p>'+
    '<p>按孔位、支承平面、轮廓和轴向评分。主视方向可在图纸设置中更改。</p>'+
    '<div class="items">'+doc.availableViews.map(v=>'<label><input type="checkbox" value="'+v+'" '+(selected.includes(v)?'checked':'')+'> '+viewName[v]+'</label>').join('')+'</div>'+
    '<p>'+doc.cutInfo.map(c=>esc(c.label+'　'+c.type+'　'+'XY'[c.axis]+' = '+c.offset)).join('<br>')+'</p>'+
    '<div class="items"><select id="sectionMode" aria-label="断面形式"><option value="auto">自动全剖</option><option value="main">仅 A-A</option><option value="half">附加半剖</option><option value="local">附加局部剖</option></select>'+
    '<button class="action" id="setViews">更新视图</button><button class="action" id="resetViews">自动</button></div>'
  el('sectionMode').value=opts.section||'auto'
  el('setViews').onclick=()=>env.apply({views:[...panel.querySelectorAll('input:checked')].map(x=>x.value),section:el('sectionMode').value})
  el('resetViews').onclick=()=>env.apply({views:null,section:'auto'})
}

function refresh(){
  nav.querySelectorAll('button').forEach(b=>b.classList.toggle('on',tab===b.dataset.tab))
  panel.hidden=tab==='classic'
  el('classicPanel').hidden=!panel.hidden
  if(tab==='tree')tree()
  if(tab==='views')views()
  if(!doc.quality?.summary && ['rules','dims','qa'].includes(tab)){panel.innerHTML='<p>请先切换到自动标注。</p>';return}
  if(tab==='rules')rules()
  if(tab==='dims')dimensions()
  if(tab==='qa')quality()
}

export function engineering(m,options,callbacks){
  env=callbacks
  if(doc?.axis!==m.axis || doc?.origin?.join()!==m.origin?.join()){
    selectedDim=null
    featureId=null
    category=''
  }
  doc=m
  opts=options
  nav.hidden=opts.mode==='classic'
  if(nav.hidden)return
  const score=doc.quality?.summary
  nav.querySelector('[data-tab=qa]').textContent=score?.conflicts?'质检 '+score.conflicts:'质检'
  nav.onclick=e=>{
    const key=e.target.closest('button')?.dataset.tab
    if(key){
      tab=key
      env.mesh([])
      refresh()
      panel.scrollTop=0
    }
  }
  refresh()
}

let category='',filter=''
const choice=(id,caption,items,current)=>'<label>'+caption+'<select id="'+id+'">'+items.map(([value,name])=>
  '<option value="'+esc(value)+'" '+(value===current?'selected':'')+'>'+esc(name)+'</option>').join('')+'</select></label>'
const action=(id,label)=>'<button class="action" id="'+id+'">'+label+'</button>'
const fields={material:'材料',tolerance:'尺寸公差',form:'形位公差',roughness:'表面粗糙度',heat:'热处理',thread:'螺纹及配合',other:'技术要求'}

function rules(){
  const datum=doc.datumInfo||{}
  panel.innerHTML='<div class="metric">制图参数<span>主视局部坐标 · mm</span></div><div class="options">'+
    choice('modeChoice','标注密度',[['compact','精简'],['standard','标准'],['detail','详细']],opts.mode)+
    choice('methodChoice','定位方式',[['mixed','组合'],['baseline','基准'],['chain','连续'],['ordinate','坐标'],['symmetric','对称']],opts.method||'mixed')+
    choice('paperChoice','图幅',['A4','A3','A2','A1'].map(x=>[x,x+' 横向']),doc.paper)+
    choice('projectionChoice','对齐投影',[['auto','独立视图'],['first','第一角法'],['third','第三角法']],opts.projection||'auto')+'</div>'+
    choice('datumChoice','原点',[['auto','自动推荐'],['custom','手动输入'],...(datum.choices||[]).map(v=>[v.key,v.name+'  ('+v.origin.map(num).join(', ')+')'])],opts.datum||'auto')+
    '<div id="xyz" class="items">'+(datum.origin||[0,0,0]).map((n,i)=>'<label>'+'XYZ'[i]+' <input class="xyz" type="number" step="any" required value="'+n+'"></label>').join('')+'</div>'+
    '<p id="datumReason"></p><details><summary>技术要求 · 人工指定</summary><p>没有可验证的 PMI 输入。空项保留待填写。</p>'+
    Object.entries(fields).map(([k,v])=>'<label class="note">'+v+'<input id="n-'+k+'" maxlength="96" placeholder="待填写" value="'+esc(doc.notes[k])+'"></label>').join('')+'</details>'+
    '<div class="items">'+action('applyRules','重新生成')+action('automatic','恢复自动布局')+'</div><p>重新生成保留同一几何的修改。恢复自动布局将清除手动偏移、换视图和隐藏操作。</p>'
  const datumChanged=()=>{
    const key=el('datumChoice').value
    el('xyz').hidden=key!=='custom'
    const target=datum.choices?.find(v=>v.key===(key==='auto'?datum.recommended:key))
    el('datumReason').textContent=(target?.reason||'输入相对于主视包围中心的坐标')+'。几何推荐需结合工艺确认。'+(datum.support?' 最大支承候选 '+datum.support:'')
  }
  el('datumChoice').onchange=datumChanged
  datumChanged()
  el('applyRules').onclick=()=>{
    const notes=Object.fromEntries(Object.keys(fields).map(k=>[k,el('n-'+k).value]))
    const origin=[...panel.querySelectorAll('.xyz')].map(x=>x.valueAsNumber)
    if(el('datumChoice').value==='custom'&&origin.some(n=>!Number.isFinite(n))){
      el('datumReason').textContent='请输入三个有效数字'
      return
    }
    const proj=el('projectionChoice').value
    env.apply({notes,origin,datum:el('datumChoice').value,mode:el('modeChoice').value,
      method:el('methodChoice').value,paper:el('paperChoice').value,projection:proj==='auto'?undefined:proj})
  }
  el('automatic').onclick=()=>env.apply({edits:{},views:null,section:'auto'})
}

function dimensions(){
  const list=[...doc.overview,...doc.plan,...doc.deferred.map(d=>({...d,waiting:true})),...doc.hiddenDims.map(d=>({...d,hidden:true}))]
  const cats=[...new Set(list.map(d=>d.category))]
  const shown=list.filter(d=>(!category||category===d.category||category==='check'&&(d.waiting||d.hidden||d.reference))&&
                         (!filter||(d.label+d.fid+d.id).toLowerCase().includes(filter.toLowerCase())))
  const detail=list.find(d=>d.id===selectedDim)
  panel.innerHTML='<div class="items">'+choice('dimFilter','',[['','全部 '+list.length],['check','待复核'],...cats.map(k=>[k,k])],category)+
    '<input id="dimSearch" placeholder="名称或特征编号" value="'+esc(filter)+'" aria-label="搜索尺寸"></div>'+
    '<div id="dimEditor"></div><div id="dimList">'+shown.map(d=>'<button data-feature="'+d.fid+'" data-dim="'+d.id+'">'+
    '<code>'+d.fid+'</code>'+esc(d.label)+'　'+num(d.value)+(d.kind==='angle'?'°':'')+
    '<em class="'+(d.hidden||d.waiting?'warn':'')+'">'+(d.hidden?'隐藏':d.waiting?'待排':(d.reference?'参考 ':'')+'P'+d.page)+'</em></button>').join('')+'</div>'
  el('dimFilter').onchange=e=>{category=e.target.value;dimensions()}
  el('dimSearch').oninput=e=>{
    filter=e.target.value
    dimensions()
    el('dimSearch').focus()
  }
  function edit(d,locate){
    const op=opts.edits?.[d.id]||{}
    const f=doc.features.find(f=>f.id===d.fid)
    selectedDim=d.id
    el('dimEditor').innerHTML='<div class="focus"><code>'+d.fid+'</code> '+esc(d.label)+'　'+num(d.value)+(d.kind==='angle'?'°':' mm')+
      '<p>'+esc(f?.type)+' · 关联面 '+(f?.faces.slice(0,5).join(' / ')||'整体')+(d.a?' · '+d.a.map(num).join(', ')+' → '+d.b.map(num).join(', '):'')+'</p>'+
      '<div class="items">'+choice('dimView','',d.views.map(k=>[k,viewName[k]]),d.view)+
      '<label>偏移 <input id="dimMove" type="number" min="-90" max="90" step="0.5" value="'+(op.offset||0)+'"></label>'+
      '<label><input type="checkbox" id="dimHide" '+(d.hidden?'checked':'')+'>隐藏</label></div>'+
      '<div class="items">'+action('dimApply',d.waiting?'优先入图':'应用调整')+action('dimUndo','还原')+'</div></div>'
    if(locate)focus(d.fid,d.id,d.page?d:null)
    el('dimApply').onclick=()=>{
      if(!el('dimMove').reportValidity())return
      const adj={hide:el('dimHide').checked,offset:Number(el('dimMove').value),view:el('dimView').value}
      env.apply({edits:{...opts.edits,[d.id]:adj}})
    }
    el('dimUndo').onclick=()=>{
      const edits={...opts.edits}
      delete edits[d.id]
      env.apply({edits})
    }
  }
  panel.querySelectorAll('#dimList button').forEach(b=>b.onclick=()=>{
    edit(list.find(d=>d.id===b.dataset.dim),true)
    panel.scrollTop=0
  })
  if(detail)edit(detail,true)
}

function quality(){
  const q=doc.quality
  if(!q?.summary){panel.innerHTML='<p>请先切换到自动标注。</p>';return}
  const s=q.summary
  const items=[['特征',s.features],['需标',s.required],['已表达',s.complete],['缺项',s.missing],['重复',s.duplicate],
    ['冲突',s.conflicts],['需确认',s.review],['参考链',s.reference]]
  panel.innerHTML='<div class="metric">'+esc(s.result)+'<span>候选入图 '+s.candidateDrawn+' / '+s.candidateTotal+
    (s.coverage==null?'':'　'+s.coverage+'%')+'</span></div><div class="measures">'+items.map(([name,n])=>'<div><strong>'+n+'</strong>'+name+'</div>').join('')+
    '</div><p>'+esc(q.basis)+'</p><div id="checkList"></div>'
  const groups={error:'数值异常',conflict:'排版冲突',missing:'缺少或待排尺寸',review:'结构待核实',chain:'参考尺寸链',duplicate:'重复标注'}
  for(const [group,name] of Object.entries(groups)){
    const list=q.issues.filter(e=>e.level===group)
    if(!list.length)continue
    const section=document.createElement('details')
    section.open=!el('checkList').childElementCount
    section.innerHTML='<summary>'+name+'<span>'+list.length+'</span></summary>'+list.map(e=>
       '<button data-feature="'+esc(e.fid)+'" data-dim="'+esc(e.id)+'"><code>'+esc(e.fid)+'</code>'+esc(e.message)+
       '<em>'+(e.page?'P'+e.page:'几何')+'</em></button>').join('')
    section.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
      const e=list[i]
      focus(e.fid,e.id,e)
      b.classList.add('current')
    })
    el('checkList').append(section)
  }
}
