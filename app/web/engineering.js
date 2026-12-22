const el=id=>document.getElementById(id)
const panel=el('engPanel')
const nav=el('engNav')
const viewName={top:'主视',front:'正投影',side:'右视',left:'左视',section:'A-A',iso:'等轴测',rear:'后视',bottom:'仰视',aux:'辅助'}
const esc=s=>String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))
const num=v=>Number(v.toFixed(3))
let tab='classic',env,doc,opts,featureId,selectedDim

function focus(fid,id,issue){
  const f=doc.features.find(v=>v.id===fid)
  const dm=doc.plan.find(v=>v.id===id)||doc.plan.find(v=>v.refs.includes(fid))
  if(!f&&!issue&&!dm)return
  featureId=fid
  selectedDim=id
  const index=issue?.page||dm?.page||1
  env.page(index-1)
  env.mesh(f?.faces||[])
  const paper=el('paper')
  const nodes=[...paper.querySelectorAll('[data-fid],[data-id]')].filter(n=>
    (id?n.dataset.dim===id:n.dataset.fid===fid||n.dataset.dim===dm?.id&&!!dm||f?.group&&+n.dataset.id===f.group))
  nodes.forEach(n=>n.classList.add('eng-focus'))
  let at=issue?.location||dm?.location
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
}

export function engineering(m,options,callbacks){
  env=callbacks
  doc=m
  opts=options
  nav.hidden=opts.mode==='classic'
  if(nav.hidden)return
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
