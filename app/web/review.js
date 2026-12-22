// Review decisions are local notes. They never clear an engineering error.
export function installReview({m,env,opts,el,esc,panel,focus,edit}){
  const blocked=m.decision.blocks
  const queue=blocked.map(x=>({...x,blocked:true}))
  const key=x=>[x.code,x.fid,x.id,x.message].join('|')
  const seen=new Set(queue.map(key))
  for(const x of m.quality.issues)if(!seen.has(key(x)))queue.push(x)
  const storage='axis.review.'+m.sourceHash+'.'+m.axis
  const decisions=JSON.parse(localStorage.getItem(storage)||'{}')
  const signed=x=>decisions[key(x)]?.revision===m.revision
  const head=el('priority')
  let at=0
  const draw=()=>{
    const pending=queue.filter(x=>!x.blocked&&!signed(x)&&!['chain','hidden'].includes(x.level)).length
    const reviewed=queue.filter(signed).length
    const which=el('severity').value
    const list=queue.filter(x=>!which||which==='blocked'&&x.blocked||which==='checked'&&signed(x)||which==='open'&&!x.blocked&&!signed(x))
    at=(at+list.length)%(list.length||1)
    const item=list[at]
    const source=item&&[...m.plan,...m.overview,...m.hiddenDims,...m.tabulated,...m.deferred].find(d=>d.id===item.id)
    const page=item?.page||source?.page||source?.ledger?.page
    const type=item?.blocked?'阻断':item?.level==='chain'?'参考':signed(item||{})?'已看':'待核'
    const title=item?item.message:'当前筛选无问题'
    let hint='核对支撑面、基准与设计要求'
    if(item?.code==='hiddenControl')hint='不更新 AutoCAD 当前导入目标'
    else if(item?.code==='excluded')hint='恢复全部孔组后再导出'
    else if(item?.level==='conflict')hint='调整文字偏移或更换视图'
    else if(item?.code==='unconfirmed')hint='对照剖面确认位置与起止端'
    else if(item?.code==='rimVisibility')hint='切到剖面核对被遮挡的端缘'
    head.innerHTML='<div class="counts"><b>阻断 '+blocked.length+'</b><span>待核 '+pending+'</span><span>已看 '+reviewed+'</span><small>加工覆盖 · 未评定</small></div>'+
      (item?'<div class="case '+(item.blocked?'stop':'')+'"><div class="what"><strong>'+type+'</strong> '+esc(item.fid||'整图')+'　'+(page?'P'+page:'模型')+
      '<span>'+ (at+1)+' / '+list.length+'</span></div><div class="why">'+esc(title)+'</div>'+
      '<div class="how">'+hint+(decisions[key(item)]&&!signed(item)?' · 版本变化，需再确认':'')+'</div></div>'+
      '<div class="tools"><button id="findIssue">定位</button><button id="resolveIssue">'+
      (item.code==='hiddenControl'?'恢复标注':item.code==='excluded'?'恢复孔组':source?'调整尺寸':'查看特征')+
      '</button><button id="prevIssue" aria-label="上一项">‹</button><button id="nextIssue" aria-label="下一项">›</button>'+
      '<button id="returnView">返回视点</button></div>':
      '<div class="case"><div class="what">审阅稿</div><div class="why">'+(queue.length?'此筛选下暂无记录':'未发现自动阻断项')+'</div><div class="how">请由设计方确认基准与工艺要求</div></div>')
    el('markRead').disabled=!item||!!item.blocked
    el('markRead').onclick=()=>{
      decisions[key(item)]={revision:m.revision,time:new Date().toISOString()}
      localStorage.setItem(storage,JSON.stringify(decisions));draw()
    }
    if(!item)return
    el('findIssue').onclick=()=>{env.remember();focus(item.fid,item.id,item)}
    el('returnView').onclick=env.back
    el('prevIssue').onclick=()=>{at--;draw()}
    el('nextIssue').onclick=()=>{at++;draw()}
    el('resolveIssue').onclick=()=>{
      if(item.code==='hiddenControl'){
        const edits={...opts.edits};delete edits[item.id];env.apply({edits})
      }else if(item.code==='excluded')env.restore()
      else edit(item)
    }
  }
  el('severity').onchange=()=>{at=0;draw()}
  el('recheck').onclick=()=>env.apply({})
  el('reverse').onclick=env.undo
  el('reverse').disabled=!env.history.length
  el('history').textContent=env.history.map(h=>h.time+'　'+Object.keys(h.after).filter(k=>JSON.stringify(h.after[k])!==JSON.stringify(h.before[k])).join(' · ')).join(' / ')||'尚无修改'
  el('reportReview').onclick=()=>{
    const text=[['零件','模型摘要','配置版本','页码','对象','尺寸','代码','问题','阻断','本机复核'],...queue.map(x=>
      [el('modelTitle').textContent,m.sourceHash,m.revision,x.page||'',x.fid,x.id,x.code,x.message,x.blocked?'是':'否',signed(x)?'已读':'待核'])].map(line=>
      line.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"').join(',')).join('\r\n')
    const link=document.createElement('a')
    link.href=URL.createObjectURL(new Blob(['\ufeff'+text],{type:'text/csv'}))
    link.download='AXIS-复核-'+m.sourceHash.slice(0,8)+'.csv'
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000)
  }
  draw()
  panel.scrollTop=0
}
