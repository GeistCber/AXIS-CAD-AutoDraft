import {installReview} from './review.js'
const el=id=>document.getElementById(id)
const panel=el('engPanel')
const nav=el('engNav')
const viewName={top:'主视',front:'正投影',side:'右视',left:'左视',section:'A-A',iso:'等轴测',rear:'后视',bottom:'仰视',aux:'辅助'}
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const num=v=>Number(v.toFixed(3))
let tab=new URLSearchParams(location.search).get('learn')==='2'?'guide':'classic'
let env,doc,opts,featureId,selectedDim

function focus(fid,id,issue){
  const f=doc.features.find(v=>v.id===fid)
  const dims=[...doc.plan,...doc.overview,...(doc.tabulated||[]),...(doc.covered||[])]
  const dm=id?dims.find(v=>v.id===id):dims.find(v=>v.refs.includes(fid))
  const candidate=!dm&&id?[...doc.deferred,...doc.hiddenDims].find(x=>x.id===id):null
  const row=doc.coordinates.find(r=>r.source===fid||r.fid===fid)
  if(!f&&!issue&&!dm&&!candidate)return
  featureId=fid
  selectedDim=id
  const index=issue?.page||dm?.page||candidate?.ledger?.page||row?.page||1
  env.page(index-1)
  const witness=(dm||candidate)?.witness
  env.mesh(id?(witness?.faces||[]):(f?.faces||[]))
  const paper=el('paper')
  const nodes=[...paper.querySelectorAll('[data-fid],[data-id]')].filter(n=>
    (id?n.dataset.dim===id:n.dataset.fid===fid||n.dataset.dim===dm?.id&&!!dm||f?.group&&+n.dataset.id===f.group))
  nodes.forEach(n=>n.classList.add('eng-focus'))
  let at=issue?.location||dm?.location||row?.location
  if(candidate?.ledger)at=candidate.ledger.location
  else if(candidate?.a&&candidate?.b)at=[111+(candidate.a[0]+candidate.b[0])*doc.factor/2,123-(candidate.a[1]+candidate.b[1])*doc.factor/2]
  if(!at&&!nodes.length&&f)at=[111+doc.factor*f.position[0],123-doc.factor*f.position[1]]
  if(at){
    const ring=document.createElementNS('http://www.w3.org/2000/svg','circle')
    for(const [k,v] of Object.entries({cx:at[0],cy:at[1],r:7,fill:'#ff8f1d22',stroke:'#ed801f','stroke-width':.65}))ring.setAttribute(k,v)
    paper.querySelector('svg')?.append(ring)
    if(issue&&issue.level)env.locate(at)
  }
  panel.querySelectorAll('[data-feature]').forEach(b=>b.classList.toggle('current',id?b.dataset.dim===id:b.dataset.feature===fid))
  const box=el('featureFocus')
  if(box&&f){
    const p=Object.entries(f.params).filter(([k,v])=>typeof v==='number'&&!['phase','sense','sign','long','short'].includes(k))
    const names={dia:'直径',length:'长度',lo:'下界',hi:'上界',angle:'角度',width:'宽度',depth:'深度',height:'高度',count:'数量',start:'起角',pitch:'节距',leg:'投影',pcd:'分度圆',radius:'半径',mouth:'入口'}
    box.innerHTML='<code>'+f.id+'</code> '+esc(f.type)+'　'+p.slice(0,6).map(([k,v])=>esc(names[k]||k)+' '+num(v)).join(' · ')+
      '<br>实体 '+f.solid+'　面 '+(f.faces.slice(0,5).join(' / ')||(f.type==='外形'?'整体外形':'待定位'))+'　'+(viewName[f.view]||'')+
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
    '<em class="'+(f.review?'warn':'')+'">'+(f.review?'待确认':({complete:'图面',tableOnly:'仅表列',mixed:'图面及表',partial:'缺项',review:'待核',hidden:'已隐藏',indirect:'间接表达'}[f.status]||viewName[f.view]))+'</em></button>').join('')+'</details>').join('')
  panel.querySelectorAll('button').forEach(b=>b.onclick=()=>focus(b.dataset.feature))
  if(doc.relationships?.length){
    const block=document.createElement('details')
    block.innerHTML='<summary>复合结构 · 关联复核<span>'+doc.relationships.length+'</span></summary>'+
      doc.relationships.map(c=>'<p>'+c.id+'　'+esc(c.type)+' · '+'XYZ'[c.axis]+' 向</p><div class="items">'+
        c.refs.map((id,i)=>'<button class="action" data-target="'+id+'">'+id+'　'+num(c.levels[i])+' mm</button>').join('')+
        '</div><p>'+esc(c.review)+'</p>').join('')
    block.querySelectorAll('button').forEach(b=>b.onclick=()=>focus(b.dataset.target))
    el('featureFocus').after(block)
  }
}

function views(){
  const selected=opts.views||doc.views
  panel.innerHTML='<div class="metric">当前主视 '+esc(doc.axis)+'　·　'+esc(doc.partType)+'</div>'+
    '<p>'+doc.choices.map(c=>esc(c.axis)+' 向 '+c.positions+' 个孔位 · '+c.score+' 分').join('　')+'</p>'+
    '<p>按孔位、支承平面、轮廓和轴向评分。主视方向可在图纸设置中更改。</p>'+
    action('scoreViews','按实际轮廓复查选向')+'<div id="scoreResults"></div>'+
    '<div class="items">'+doc.availableViews.map(v=>'<label><input type="checkbox" value="'+v+'" '+(selected.includes(v)?'checked':'')+'> '+viewName[v]+'</label>').join('')+'</div>'+
    '<p>'+doc.cutInfo.map(c=>esc(c.label+'　'+c.type+'　'+'XY'[c.axis]+' = '+c.offset)).join('<br>')+'</p>'+
    '<div class="items"><select id="sectionMode" aria-label="断面形式"><option value="auto">自动全剖</option><option value="main">仅 A-A</option><option value="half">附加半剖</option><option value="local">附加局部剖</option></select>'+
    '<button class="action" id="setViews">更新视图</button><button class="action" id="resetViews">自动</button></div>'
  el('scoreViews').onclick=async()=>{
    const root=el('scoreResults')
    root.textContent='正在核对实际投影…'
    try{
      const {scores}=await env.rank()
      if(!root.isConnected)return
      root.innerHTML='<p>比较现有三向的可见 / 隐藏折线、对称性、空余区域、特征分布与轮廓相似度。比例来自采样估计。首行是推荐方向。切换会重置局部调整和基准。</p>'+
        scores.map(r=>'<button data-axis="'+esc(r.axis)+'" '+(r.axis===doc.axis?'disabled':'')+'><code>'+esc(r.axis)+'</code>'+
        r.visible+' / '+r.hidden+'　对称 '+Math.round(100*r.symmetry)+'%　'+num(r.score)+' 分<em>'+(r.axis===doc.axis?'当前':'切换')+'</em></button>').join('')
      root.querySelectorAll('button').forEach(b=>b.onclick=()=>env.orient(b.dataset.axis))
    }catch(e){root.textContent=e.message}
  }
  el('sectionMode').value=opts.section||'auto'
  el('setViews').onclick=()=>env.apply({views:[...panel.querySelectorAll('input:checked')].map(x=>x.value),section:el('sectionMode').value})
  el('resetViews').onclick=()=>env.apply({views:null,section:'auto'})
}

function refresh(){
  nav.querySelectorAll('button').forEach(b=>b.classList.toggle('on',tab===b.dataset.tab))
  panel.hidden=tab==='classic'
  el('classicPanel').hidden=!panel.hidden
  if(tab==='tree')tree()
  if(tab==='guide')guide()
  if(tab==='views')views()
  if(!doc.quality?.summary && ['rules','dims','qa'].includes(tab)){panel.innerHTML='<p>请先切换到自动标注。</p>';return}
  if(tab==='rules')rules()
  if(tab==='dims')dimensions()
  if(tab==='qa')quality()
}

export function engineering(m,options,callbacks){
  env=callbacks
  if(doc?.sourceHash!==m.sourceHash||doc?.axis!==m.axis || doc?.origin?.join()!==m.origin?.join()){
    selectedDim=null
    featureId=null
    category=''
    filter=''
  }
  doc=m
  opts=options
  // Outline previews have no engineering panel. Keep the user's tab so
  // returning to the annotated sheet restores the same inspection context.
  if(m.quality?.summary&&m.decision?.blocks?.length&&opts.mode!=='classic')tab='qa'
  nav.hidden=opts.mode==='classic'
  if(nav.hidden)return
  const score=doc.quality?.summary
  const alerts=doc.decision?.blocks?.length||0
  nav.querySelector('[data-tab=qa]').textContent=alerts?'质检 '+alerts:'质检'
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
  const sheet=doc.recommendedSheet
  panel.innerHTML='<div class="metric">制图参数<span>主视局部坐标 · mm</span></div><div class="options">'+
    choice('modeChoice','标注密度',[['compact','精简'],['standard','标准'],['detail','详细']],opts.mode)+
    choice('layoutChoice','图页布局',[['grouped','按特征合并'],['legacy','V2.0.0 原布局']],opts.layout||'grouped')+
    choice('methodChoice','定位方式',[['mixed','组合'],['baseline','基准'],['chain','连续'],['ordinate','坐标'],['symmetric','对称']],opts.method||'mixed')+
    choice('paperChoice','图幅',['A4','A3','A2','A1'].map(x=>[x,x+' 横向']),doc.paper)+
    choice('projectionChoice','对齐投影',[['auto','独立视图'],['first','第一角法'],['third','第三角法']],opts.projection||'auto')+'</div>'+
    '<p id="sheetSuggestion">按当前图框、外形与标注密度推荐 '+sheet.paper+' '+sheet.orientation+'　'+sheet.scale+'　·　标注字高约 '+sheet.height+' mm</p>'+
    action('paperSuggest','采用推荐图幅')+
    choice('datumChoice','原点',[['auto','自动推荐'],['custom','手动输入'],...(datum.choices||[]).map(v=>[v.key,v.name+'  ('+v.origin.map(num).join(', ')+')'])],opts.datum||'auto')+
    '<div id="xyz" class="items">'+(datum.origin||[0,0,0]).map((n,i)=>'<label>'+'XYZ'[i]+' <input class="xyz" type="number" step="any" required value="'+n+'"></label>').join('')+'</div>'+
    '<p id="datumReason"></p><details><summary>技术要求 · 人工指定</summary><p>未指定的要求保留待填写。可从原 STEP 读取语义 PMI，核实关联对象后手工填写。</p>'+action('loadPmi','读取 STEP 的 PMI')+'<div id="pmiResults"></div>'+
    Object.entries(fields).map(([k,v])=>'<label class="note">'+v+'<input id="n-'+k+'" maxlength="96" placeholder="待填写" value="'+esc(doc.notes[k])+'"></label>').join('')+'</details>'+
    '<div class="items">'+action('applyRules','重新生成')+action('automatic','恢复自动布局')+'</div><p>重新生成保留同一几何的修改。恢复自动布局将清除手动偏移、换视图和隐藏操作。</p>'
  el('paperSuggest').onclick=()=>{el('paperChoice').value=sheet.paper}
  el('loadPmi').onclick=readPmi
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
    env.apply({notes,origin,datum:el('datumChoice').value,mode:el('modeChoice').value,layout:el('layoutChoice').value,
      method:el('methodChoice').value,paper:el('paperChoice').value,projection:proj==='auto'?undefined:proj})
  }
  el('automatic').onclick=()=>env.apply({edits:{},views:null,section:'auto'})
}

function evidenceView(d){
  const w=d.witness
  if(!w)return '<p class="warn">缺少几何绑定证据，需重新解析。</p>'
  const group=(name,faces)=>faces?.length?'<p>'+esc(name)+'　'+faces.map(face=>
    '<button type="button" class="action" data-face="'+face+'">'+face+'</button>').join(' ')+'</p>':''
  const members=Object.entries(w.byFeature||{})
  return '<div id="dimEvidence" style="overflow-wrap:anywhere"><code>'+esc(d.id)+'</code>'+
    (Number.isInteger(w.axis)?'　轴向 '+'XYZ'[w.axis]:'')+
    (w.projectedRims?'<p>两端投影　'+w.projectedRims.map(k=>({visible:'可见轮廓',hidden:'隐藏轮廓',unknown:'待核'})[k]).join(' / ')+'</p>':'')+
    (w.sectionProof?'<p>实体剖面放大　P'+w.sectionProof.page+'　'+esc(w.sectionProof.section)+'</p>':'')+
    (w.datum?'<p>基准原点　'+esc(w.datum.origin.join(' / '))+'</p>':'')+
    ((w.issues||[]).map(msg=>'<p class="warn">'+esc(msg)+'</p>').join(''))+
    (w.faces?.length?group('测量面',w.faces):'<p class="warn">无可核实的关联面</p>')+
    (w.ends||[]).map((faces,i)=>group('端面 '+(i+1),faces)).join('')+
    (members.length>1?'<details><summary>关联成员与面号<span>'+members.length+'</span></summary>'+
      members.map(([id,faces])=>group(id,faces)).join('')+'</details>':'')+
    (d.derivedFrom?.length?'<p>推导自 '+esc(d.derivedFrom.join(' / '))+'</p>':'')+
    (w.faces?.length?action('showWitness','高亮所有关联面'):'')+'</div>'
}

function dimensions(){
  const list=[...doc.overview,...doc.plan,...(doc.tabulated||[]),...(doc.covered||[]),...doc.deferred.map(d=>({...d,waiting:true})),...doc.hiddenDims.map(d=>({...d,hidden:true}))]
  const cats=[...new Set(list.map(d=>d.category))]
  const shown=list.filter(d=>(!category||category===d.category||category==='register'&&d.tabulated||category==='covered'&&d.covered||
    category==='key'&&['manual','key'].includes(d.need)||category==='aux'&&(d.need==='reference'||d.category==='参考'||d.reference)||
    category==='check'&&(d.waiting||d.hidden||d.reference||d.checkGeometry||d.need==='verify'||d.witness?.issues?.length))&&
                         (!filter||(d.label+d.refs.join(' ')+d.id).toLowerCase().includes(filter.toLowerCase())))
  const detail=list.find(d=>d.id===selectedDim)
  panel.innerHTML='<div class="items">'+choice('dimFilter','',[['','全部 '+list.length],['key','优先尺寸'],['check','待复核'],['covered','孔表已载 '+(doc.covered?.length||0)],['register','表列 '+(doc.tabulated?.length||0)],['aux','测量参考'],...cats.map(k=>[k,k])],category)+
    '<input id="dimSearch" placeholder="名称或特征编号" value="'+esc(filter)+'" aria-label="搜索尺寸"></div>'+
    '<div id="dimEditor"></div><div id="dimList">'+shown.map(d=>'<button data-feature="'+d.fid+'" data-dim="'+d.id+'">'+
    '<code>'+d.fid+'</code>'+esc(d.label)+'　'+num(d.value)+(d.kind==='angle'?'°':'')+
    '<em class="'+(d.hidden||d.waiting?'warn':'')+'">'+(d.hidden?'隐藏':d.waiting?((d.need==='verify'?'待核':d.need==='reference'?'参考':'待排')+(d.ledger?' P'+d.ledger.page:'')):(d.covered?'孔表 ':d.tabulated?'表列 ':d.reference?'参考 ':'')+'P'+d.page)+'</em></button>').join('')+'</div>'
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
      (d.reason?'<p>'+esc(d.reason)+'</p>':'')+
      (d.evidence?'<p>'+esc(d.evidence.map(v=>v.fid+' · '+v.row+' P'+v.page).join(' / '))+'</p>':'')+
      '<p>'+esc(f?.type)+(d.a?' · '+d.a.map(num).join(', ')+' → '+d.b.map(num).join(', '):'')+'</p>'+evidenceView(d)+
      '<div class="items">'+choice('dimView','',d.views.map(k=>[k,viewName[k]]),d.view)+
      '<label>偏移 <input id="dimMove" type="number" min="-90" max="90" step="0.5" value="'+(op.offset||0)+'"></label>'+
      '<label><input type="checkbox" id="controlLock" '+(op.lock?'checked':'')+'>锁定</label><label><input type="checkbox" id="dimHide" '+(d.hidden?'checked':'')+'>隐藏</label></div>'+
      '<div class="items">'+action('dimApply',d.waiting||d.tabulated||d.covered?'优先入图':'应用调整')+action('dimUndo','还原')+'</div></div>'
    el('dimEditor').querySelectorAll('button[data-face]').forEach(b=>b.onclick=()=>env.mesh([Number(b.dataset.face)]))
    if(el('showWitness'))el('showWitness').onclick=()=>env.mesh(d.witness.faces)
    const group=doc.deferred.filter(x=>x.refs.includes(d.fid))
    if(group.length>1){
      const priority=document.createElement('button')
      priority.className='action'
      priority.textContent='优先排入该特征的 '+group.length+' 个待排项'
      priority.onclick=()=>{
        const edits={...opts.edits}
        for(const x of group)edits[x.id]={...edits[x.id],view:edits[x.id]?.view||x.view}
        env.apply({edits})
      }
      el('dimEditor').append(priority)
    }
    if(locate)focus(d.fid,d.id,d.page?d:null)
    el('dimApply').onclick=()=>{
      if(!el('dimMove').reportValidity())return
      if(op.lock&&el('controlLock').checked)return
      const adj={lock:el('controlLock').checked,hide:el('dimHide').checked,offset:Number(el('dimMove').value),view:el('dimView').value}
      env.apply({edits:{...opts.edits,[d.id]:adj}})
    }
    el('dimUndo').onclick=()=>{
      if(op.lock&&el('controlLock').checked)return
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
  const items=[['原生总数',s.nativeTotal],['附加原生',s.candidateDrawn],['孔表已载',s.covered],['表列测量',s.tabulated],
    ['必要待排',s.unplacedRequired],['待核候选',s.unconfirmed],['参考待排',s.optional],['手动隐藏',s.hidden],
    ['特征总数',s.features],['仅表列特征',s.tableOnly],['关联异常',s.linkErrors],['缺项',s.missing],['重复',s.duplicate],
    ['冲突',s.conflicts],['共投影待核',s.projectionMatches??'—'],['复核提示',s.review],['参考链',s.reference],['原生中参考',s.referenceNative],
    ['各载体待核',s.verificationNeeded],['盘点异常',s.inventoryErrors],['错误',s.errors]]
  const names={native:'附加原生',covered:'孔表已载',measured:'表列测量',pending:'尚未入图',hidden:'手动隐藏'}
  const counts=Object.entries(q.disposition||{}).map(([channel,v])=>
    '<tr><th scope="row">'+names[channel]+'</th>'+['required','verify','reference','hidden'].map(r=>'<td>'+(v[r]||0)+'</td>').join('')+'</tr>').join('')
  panel.innerHTML='<div id="priority"></div><div class="tools reviewOps"><select aria-label="筛选问题" id="severity"><option value="">全部问题</option><option value="blocked">仅阻断</option><option value="open">待复核</option><option value="checked">已看</option></select><button id="markRead">已看</button><button id="recheck">重检</button><button id="reportReview">导出报告</button></div>'+
    '<details><summary>修改记录</summary><p id="history"></p><button class="action" id="reverse">撤销上次调整</button></details>'+
    '<details><summary>统计与证据</summary><div class="metric">'+esc(s.result)+'<span>候选入图 '+s.candidateDrawn+' / '+s.candidateTotal+
    (s.coverage==null?'':'　'+s.coverage+'%')+'</span></div><div class="measures">'+items.map(([name,n])=>'<div><strong>'+n+'</strong>'+name+'</div>').join('')+
    '</div><p>'+esc(q.basis)+'</p>'+
    (counts?'<details><summary>附加候选逐项核算<span>'+s.candidateTotal+'</span></summary>'+
      '<table style="width:100%;text-align:center;font-size:12px"><thead><tr><th>去向</th><th>必要</th><th>待核</th><th>参考</th><th>隐藏</th></tr></thead><tbody>'+counts+'</tbody></table>'+
      '<p>合并前 '+(q.ledger.raw??'未知')+'，合并 '+q.ledger.merged+'。总图隐藏 '+s.hiddenNative+' 项另计。缺项按问题记录，可能涉及同一特征。</p></details>':'')+
    '</details><div id="issueEdit"></div><div id="checkList"></div>'
  installReview({m:doc,env,opts,el,esc,panel,focus,edit:item=>{
    filter=category=''
    tab=item.id?'dims':'tree'
    featureId=item.fid
    selectedDim=item.id
    refresh()
    focus(item.fid,item.id,item)
    panel.scrollTop=0
  }})
  const groups={error:'数值或关联异常',conflict:'排版冲突',missing:'必要尺寸缺项',pending:'待核与参考候选',review:'结构待核实',hidden:'手动隐藏',chain:'参考尺寸链',duplicate:'重复标注'}
  for(const [group,name] of Object.entries(groups)){
    const list=q.issues.filter(e=>e.level===group)
    if(!list.length)continue
    const section=document.createElement('details')
    section.open=false
    section.innerHTML='<summary>'+name+'<span>'+list.length+'</span></summary>'+list.map(e=>
       '<button data-feature="'+esc(e.fid)+'" data-dim="'+esc(e.id)+'"><code>'+esc(e.fid)+'</code>'+esc(e.message)+
       '<em>'+(e.page?'P'+e.page:'几何')+'</em></button>').join('')
    section.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{
      const e=list[i]
      focus(e.fid,e.id,e)
      b.classList.add('current')
      const edit=el('issueEdit')
      edit.replaceChildren()
      if(!e.id||![...doc.plan,...doc.deferred,...doc.hiddenDims,...doc.overview,...(doc.tabulated||[]),...(doc.covered||[])].some(x=>x.id===e.id))return
      edit.innerHTML=action('jumpEdit','调整 '+esc(e.fid)+' · '+esc(e.id))
      el('jumpEdit').onclick=()=>{
        category=filter=''
        selectedDim=e.id
        tab='dims'
        refresh()
        panel.scrollTop=0
      }
      edit.scrollIntoView({block:'nearest'})
    })
    el('checkList').append(section)
  }
}

function guide(){
  const s=doc.quality?.summary
  const sample=doc.plan.find(d=>!d.reference)||doc.overview?.[0]
  const tasks=[
    ['识别特征','tree','展开任一组，选择一项，对照高亮面和图中橙色位置。','当前 '+doc.features.length+' 项'],
    ['核对主视和剖切','views','核对孔轴、支持面和剖切偏移。试选半剖或局部剖，点击更新视图。','主视 '+doc.axis],
    ['指定基准','rules','切换基准面或边，选取定位方式和投影法后重新生成。加工要求只填已知值。',doc.datumInfo?.name],
    ['调整尺寸','dims','选一条尺寸，将偏移改成 2 后应用，比较标注位置，再点还原。',sample?sample.label+' '+num(sample.value)+(sample.kind==='angle'?'°':' mm'):'打开列表'],
    ['复核图纸','qa','点开缺项，定位待排尺寸。按需要优先入图，再次检查原有标注是否被移到待排页。',s?'待排 '+doc.deferred.length+' 项':'请切换自动标注']
  ]
  panel.innerHTML='<div class="metric">工程出图练习<span>点击步骤进入相应面板</span></div>'+
    '<p>可用 AX-160 或上传单实体 STEP。完成每步后点「实操」查看实时变化。</p>'+
    tasks.map(([name,key,hint,value],i)=>'<button class="lesson" data-to="'+key+'"><code>0'+(i+1)+'</code><span>'+name+'<small>'+hint+'</small></span><em>'+esc(value)+' ›</em></button>').join('')+
    '<div class="focus lessonEnd">06　导出图纸 → AutoCAD 2023<p>用右上角导出。新建空白毫米图，NETLOAD 加载 Axis.AutoCAD.dll。依次运行 AXISIN、AXISPAGE、AXISLOCATE、AXISCHECK 和 AXISDWG，重开输出文件检查所选尺寸。</p></div>'
  panel.querySelectorAll('[data-to]').forEach(b=>b.onclick=()=>{
    if(b.dataset.to==='dims'&&sample){selectedDim=sample.id;category=filter=''}
    nav.querySelector('[data-tab="'+b.dataset.to+'"]').click()
  })
}

async function readPmi(){
  const target=el('pmiResults'),button=el('loadPmi'),source=env.source
  target.textContent='正在读取 STEP 语义属性…'
  button.disabled=true
  try{
    const result=await env.pmi()
    if(source!==env.source||!target.isConnected)return
    const dims=result.rows.filter(r=>r.id.startsWith('D')).length
    const names={Size_Diameter:'直径',Size_Radius:'半径',Location_LinearDistance:'线性距离',
      Flatness:'平面度',Position:'位置度',Perpendicularity:'垂直度',Parallelism:'平行度',
      ProfileOfSurface:'面轮廓度',ProfileOfLine:'线轮廓度',Symmetry:'对称度',Cylindricity:'圆柱度',Straightness:'直线度'}
    target.innerHTML='<p>已读取 '+dims+' 条尺寸、'+(result.rows.length-dims)+' 条形位记录。跳过 '+result.skipped+' 条。'+
      (result.rows.length?'序号仅用于本次读取。公差保留内核返回值及顺序，请对照原文核实单位、正负号、基准及修饰符。':'未读取到可展示的语义记录，图形注释需人工复核。')+'</p>'+
      result.rows.map(r=>'<div class="pmi"><code>'+esc(r.id)+'</code> '+esc(names[r.kind]||r.kind)+'　'+esc(r.value)+
        (r.tolerance?'　公差字段 '+r.tolerance.map(esc).join(' / '):'')+
        (r.range?'　上下限 '+r.range.map(esc).join(' → '):'')+'</div>').join('')
  }catch(e){target.textContent=e.message}
  finally{button.disabled=false}
}
