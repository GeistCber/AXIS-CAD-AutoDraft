// The optional training guide and the offline handbook share the same steps.
// Only reads live controls to give hints. Completion is always confirmed by the learner.
;(() => {
const manual=document.getElementById('axis-handbook')
const $=id=>document.getElementById(id)
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pad=n=>String(n).padStart(2,'0')
const start='http://127.0.0.1:18573/?learn=1'
const parts=[
  ['入口','app/Program.cs','启动或复用本机服务，打开浏览器。Start.cmd 是日常入口，Axis.sln 是 Visual Studio 入口。'],
  ['界面','app/web/desk.js','处理选件、图纸设置、选孔、换页和导出。index.html 放控件，desk.css 管样式，model.js 负责三维交互。'],
  ['本机服务','app/server.py','接收 STEP，调度几何计算，返回预览和导出目录。只监听本机。原件副本在 .cache/uploads，计算缓存在 .cache/models。'],
  ['几何','engine/geometry.py','用 Open CASCADE 读取实体、比较视向，生成三角网格、投影与截面。'],
  ['孔组','engine/features.py','识别完整内圆柱段，比较孔心、孔径和轴向范围，检查共圆与角距。'],
  ['制图','engine/sheet.py','安排 A3 主视、正投影、断面、尺寸和孔表。leaders.py 为直径引线选择位置，拥挤时可分页。'],
  ['导出','engine/export.py','写入 DXF、PDF、SVG 与 CSV。服务将本次 DXF 同步到 out/latest.dxf。'],
  ['宿主','plugin/Commands.cs','AutoCAD 插件读取最近一次导出的 DXF，重建原生尺寸、读回数值或另存 DWG。Review.cs 和 SheetCanvas.cs 负责只读审图。']
]

const commands=[
  ['AXISOPEN','打开本机工作台。可能新开普通标签页，原练习页可以继续用。'],
  ['AXISIN','把最近一次导出插入当前模型空间。空图自动定位，已有图元时需指定插入点。'],
  ['AXISCHECK','读取当前模型空间 AX_DIM 层的尺寸值。之前插入的图纸也会计入。'],
  ['AXISFOCUS','只读全屏审阅当前图中的 AXIS 图元。滚轮缩放、拖动平移、双击复位，Esc 退出。'],
  ['AXISDWG','按最近的导出生成 DWG，并在后台读回。要保存对当前图的手动改动，请使用 AutoCAD 另存为。']
]
const units=['认识图面','孔位与视向','导入与出图','AutoCAD 2023','独立练习']
const steps=[
{u:0,t:'看懂第一张图',part:'GT-901 · gt.step',file:'large',
 a:[
 ['等左侧出现九向径向壳体。若图不对，从顶部下拉框选择 gt.step。','#samples'],
 ['右侧从左上开始，找到主视图、正投影、A–A 断面、孔表和右下角标题栏。','#paper'],
 ['看左右两侧底栏。打开右下角「使用说明」，读完后点 × 关闭。','#help']
 ],check:'自动主视 Z，6 组入图、13 项标注。孔组数和尺寸数不同，尺寸还包括外廓、分度圆等。',why:'左边检查三维结构，右边检查出图结果。图纸固定在当前主视方向。',src:'app/web/desk.js'},
{u:0,t:'旋转模型，找同一个孔',part:'GT-901 · gt.step',file:'large',
 a:[
 ['在模型上按住左键拖动，再用滚轮缩放。点「俯视」看孔心分布，再点「轴测」复位。','#mesh'],
 ['点左上视图区右侧的定位图标，关闭再打开橙色投影。','#guide'],
 ['点下方 H01，再点图纸孔表的 H02 行。也可以试点可见孔壁。','#tabs']
 ],check:'选 H02 后，左边出现 10 × Ø8.5，模型、标注和孔表同步高亮。旋转三维模型不会修改右侧图纸。',why:'橙色圆环提示空间位置，可能透过遮挡显示背面的孔。',src:'app/web/model.js'},
{u:0,t:'剖开壳体看内部',part:'GT-901 · gt.step',file:'large',
 a:[
 ['点「剖切」，观察橙色斜线区域。','#slice'],
 ['拖动模型下方的 Y 滑杆，看看材料和孔腔怎么变化。','#plane'],
 ['对比右侧 A–A，最后点「轴测」。','#orbit']
 ],check:'橙色斜线随切面移动，孔腔留空。右侧 A–A 仍通过固定基准，三维剖切不移动出图截面。',why:'动态剖切用来读结构。要改变正式投影方向，请用「图纸设置」。',src:'app/web/model.js'},
{u:0,t:'核对轮廓和尺寸层',part:'GT-901 · gt.step',file:'large',
 a:[
 ['点「仅轮廓」，看底部标注数。点「自动标注」恢复。','#blank'],
 ['分别开关中心线、隐藏线。最后保留中心线，关掉隐藏线。','#hidden'],
 ['双击右图局部，再拖动、滚轮缩放。试试底部的 −、+ 和「适合窗口」。','#fit']
 ],check:'从 0 项恢复到 13 项；适合窗口后为 100%。缩放改变观看范围，标题栏的出图比例不变。',why:'“仅轮廓”会影响导出。后面会专门练习如何避免漏掉尺寸。',src:'engine/sheet.py'},
{u:1,t:'找出不能等分的孔',part:'GT-901 · gt.step',file:'large',
 a:[
 ['点 H01，再点「等分孔组」。看一处间隔后退出复核。','[data-select="1"]'],
 ['换成 H02，点橙色「不等分 · 逐孔复核」。','[data-select="2"]'],
 ['记下第一个角度。点 › 看下一孔，再用 ‹ 返回。对照右图的实心高亮，然后退出复核。','#next']
 ],check:'H01 等分间隔 45°。H02 的 Ø280 分度圆上依次看到 24°、39°，不能按 10 等分的 36° 标。',why:'复核背面孔时，画面的 +Y 可能朝下。坐标仍按主视方向给出。',src:'engine/features.py'},
{u:1,t:'控制哪些孔进入图纸',part:'GT-901 · gt.step',file:'large',
 a:[
 ['在「选择标注」中取消 H02，点「更新标注」。','#manage'],
 ['观察左侧的入图数、H02 虚线按钮和主视图下方的孔表。','#included'],
 ['重新勾选 H02 并更新。确认 6 组全部恢复。','#manage']
 ],check:'取消后为 5 组，孔表中没有 H02。恢复后回到 6 组。未勾选的孔段也不会写进 CSV。',why:'取消标注只改变输出清单，三维实体不会被删除。',src:'engine/sheet.py'},
{u:1,t:'比较自动选向和手动选向',part:'GT-302 · gt (1).step',file:'small',
 a:[
 ['顶部切换到 gt (1).step。等待生成后，打开「图纸设置」。','#samples'],
 ['记录 X、−Y、Z 三个候选方向的孔位数。切到 -Y，点「更新图纸」。','#settings'],
 ['观察底部主视方向和尺寸数。再改回自动，重新更新。','#projection']
 ],check:'X、−Y、Z 分别为 3、3、4 个孔位。自动 Z 有 4 组、7 项标注，手动 −Y 有 3 组、8 项标注。',why:'自动优先比较独立孔位，再比较孔段数，平局优先较薄方向。换向会重新投影并恢复全选。',src:'engine/geometry.py'},
{u:1,t:'识别同心的台阶孔',part:'AX-160 · AX-160.step',file:'ax',
 a:[
 ['切到 AX-160.step，点 H02，记下孔数和分度圆。','#samples'],
 ['再点 H03，比较孔径、分度圆、轴向跨度。','[data-select="3"]'],
 ['分别进入「等分孔组」，看第一孔坐标和角距，再退出。','#review']
 ],check:'H02 与 H03 都是 8 孔，分度圆 Ø128，角距 45°。孔径分别 Ø18、Ø11，跨度 8 和 13 mm。',why:'同一个孔位可以有多个内圆柱段。孔段数量不能直接当孔位数量，轴向跨度也不能当作钻深。',src:'engine/features.py'},
{u:2,t:'导入十组孔，练习分页',part:'TEN.step · 原创分页板',file:'TEN.step',path:'TEN.step',
 a:[
 ['复制下方完整路径。点「导入 STEP」，把路径粘贴到文件名栏，再点打开。也可从练习样件目录拖入。','#import'],
 ['点孔段索引 H10。若暂时看不到它，横向滚动孔段索引。','[data-select="10"]'],
 ['在右侧底栏切回第 1 页，再切到第 2 页。','#page']
 ],check:'10 组入图，2 页、16 项尺寸。点 H10 会跳到第 2 页，H10 为 Ø4。',why:'每页最多 8 组。程序会分配到多页，引线拥挤时也可能提前分页。',src:'engine/sheet.py'},
{u:2,t:'检查跨页输出',part:'TEN.step · 原创分页板',file:'TEN.step',
 a:[
 ['打开「选择标注」，只取消 H02 并更新。检查是否为 9 组入图。','#manage'],
 ['点「导出图纸」。展开「查看本机保存位置」，复制路径或从弹窗下载 PDF 和 CSV。','#export'],
 ['打开 PDF 翻到第 2 页，检查 CSV 的行数。返回工作台，关闭弹窗。']
 ],check:'PDF 仍有两页，CSV 有 9 行数据，另有一行表头，没有 H02。SVG 纵排，DXF 的各页横向并排。',why:'从这一步开始会真实写入 out。每次导出有独立目录，也会更新 AutoCAD 最近一次导入目标。',src:'engine/export.py'},
{u:2,t:'辨认不支持的文件',part:'FTC08-T.step · 网格反例',path:'FTC08-T.step',
 a:[
 ['复制下方路径，从「导入 STEP」打开 FTC08-T.step。','#import'],
 ['留意底部提示。若界面仍显示上一份成功图纸，先不要导出。']
 ],check:'程序提示没有可量测的实体边界，需要带精确曲面的 STEP。此处看到提示即完成练习。',why:'这个输入只有三角网格。文件扩展名正确，也不代表存在可准确量测的圆柱面。',src:'engine/geometry.py'},
{u:2,t:'导入孔板，逐孔查坐标',part:'FTC09-B.step · NIST 孔板',file:'FTC09-B.step',path:'FTC09-B.step',
 a:[
 ['点「导入 STEP」打开 FTC09-B.step，或把它拖入工作台。','#import'],
 ['点 H01，再点「逐孔查坐标」。记录前两孔的 X、Y，点 › 和 ‹ 来回切换。','#review'],
 ['核对左侧编号与右图高亮圆。看完后退出复核。','#finish']
 ],check:'自动选 −Y，7 组入图。H01 有 10 个 Ø6.35 孔，前两孔坐标为 (−85.09, −19.05) 和 (−85.09, 0) mm。',why:'这些孔按 CSV 顺序查看。坐标原点是主视包围盒中心，不能直接当作机床工件原点。',src:'app/web/model.js'},
{u:2,t:'定位 H07，填写图号',part:'FTC09-B.step · NIST 孔板',file:'FTC09-B.step',
 a:[
 ['点 H07，再点图纸底栏的「定位标注」图标。','[data-select="7"]'],
 ['核对直径和孔心。点「查看整图」返回。','#locate'],
 ['打开「图纸设置」，名称填“孔板练习”，图号填 TRAIN-09，保持自动方向并更新。','#settings']
 ],check:'H07 为 Ø19.05，孔心 (−31.75, 91.44) mm。标题栏名称与图号一起改变。',why:'定位时应同时看到孔口、引线和孔径值。图号用于命名每次导出目录。',src:'app/web/desk.js'},
{u:2,t:'试一次轮廓导出',part:'FTC09-B.step · 两种导出',file:'FTC09-B.step',
 a:[
 ['保持 7 组全选。点「仅轮廓」，再点「导出图纸」。','#blank'],
 ['在确认框点「仅导出轮廓」。查看导出数量，然后关闭弹窗。','#export'],
 ['回到工作台后保留仅轮廓状态，下一步会恢复尺寸。']
 ],check:'可编辑尺寸、入图孔组和孔段记录都是 0。CSV 只有表头，属于预期结果。',why:'现在最近导出的 DXF 没有尺寸。进入 AutoCAD 之前，请完成下一步的恢复操作。',src:'app/web/desk.js'},
{u:2,t:'导出正式练习图',part:'FTC09-B.step · TRAIN-09',file:'FTC09-B.step',
 a:[
 ['在仅轮廓状态点「导出图纸」，选「恢复标注并导出」。若已是自动标注，直接导出。','#export'],
 ['核对四个统计数，逐个下载 DXF、PDF、SVG、CSV。展开「查看本机保存位置」，记下本次目录。'],
 ['用 CSV 最后一行核对 H07，返回浏览器，关闭导出窗口。之后先不要再导出其他零件。']
 ],check:'1 页 A3、11 个可编辑尺寸、7 个入图孔组、29 行孔段记录。最后一行 H07 的直径为 19.05 mm。',why:'下载副本与 out 下的原件内容相同。插件依据 out/latest.dxf 读取最新结果，和浏览器下载位置无关。',src:'app/server.py'},
{u:3,t:'打开毫米空图，确认插件',part:'AutoCAD 2023 · 先准备空图',cmd:['NETLOAD','AXISOPEN'],dll:true,
 a:[
 ['切到 AutoCAD。若仍在全屏审图，点右上角「退出」。保留原有标签，用 NEW 新建 acadiso.dwt 毫米空图，切到「模型」。'],
 ['若已加载本项目插件，直接执行 AXISOPEN。若提示未知命令，用 NETLOAD 选择下方 DLL，再执行 AXISOPEN。'],
 ['普通工作台应能打开。切回这份练习，不要在新标签里重新导出。']
 ],check:'AutoCAD 可以识别 AXISOPEN。接下来的导入在新建的空白毫米图上练习。',why:'插件和启动器应留在原目录。若宿主拒绝加载，先核对文件与可信位置，不要关闭系统安全设置。',src:'plugin/Commands.cs'},
{u:3,t:'导入并验证即时显示',part:'AutoCAD 2023 · 模型空间',cmd:['AXISIN','AXISCHECK'],
 a:[
 ['在新建空图的命令行执行 AXISIN。先别保存，直接看尺寸与引线。'],
 ['按 F2 看命令历史，找 AXIS_GRAPHICS。再执行 AXISCHECK，找 measured_mm。'],
 ['选中一个尺寸按 Ctrl+1，确认它是原生标注对象，按 Esc 取消选择。']
 ],check:'本练习应看到 ready=11/11、dimensions=11，实测数值包含 19.05。导入后尺寸立即可见。',why:'AXISIN 读取最新导出。AXISCHECK 读取当前模型空间 AX_DIM 层的全部尺寸。数字翻倍时先检查是否重复插入。',src:'plugin/Commands.cs'},
{u:3,t:'只读审图，保存 DWG',part:'AutoCAD 2023 · 出图收尾',cmd:['AXISFOCUS','AXISDWG'],
 a:[
 ['执行 AXISFOCUS。滚轮放大 H07，按住左键平移，双击或按 Home 复位。Esc 退出。插件已接管当前 AXIS 图纸时也可用 Ctrl+0，练习优先用命令。'],
 ['回到命令行执行 AXISDWG。查看命令历史里的文件路径，打开该目录的 DWG。'],
 ['若要保留你在当前图里手动改过的内容，请另用 SAVEAS 保存为一个新文件。']
 ],check:'看到 AXIS_DWG_REOPENED dimensions=11 mm。原目录新增 sheet.dwg，若已存在会另加时间后缀。',why:'AXISDWG 从最新 DXF 生成独立 DWG，不写入你当前画布上的手工改动。',src:'plugin/SheetCanvas.cs'},
{u:3,t:'练习有图元时的插入点',part:'AutoCAD 2023 · 仅在练习图操作',cmd:['AXISIN','AXISCHECK'],
 a:[
 ['回到刚才已导入一次的练习图，再执行 AXISIN，看到指定位置提示后按 Esc。'],
 ['再执行一次 AXISIN，在原图右侧空白处指定位置。执行 AXISCHECK 检查两张图累计的尺寸数。'],
 ['核对完关闭这张临时练习图。若有要保留的改动，先用 SAVEAS 另存，勿覆盖用户原图。']
 ],check:'取消放置时图纸不变。成功插入第二张后，在只有这两份图的模型空间里应为 22 个尺寸。',why:'已有内容时需要指定插入位置。AXISDWG 仍只按最新的那一份 DXF 出图。',src:'plugin/Commands.cs'},
{u:4,t:'不看提示，独立完成一次',part:'GT-302 · gt (1).step',file:'small',
 a:[
 ['自己切回 gt (1).step。比较自动主视与 −Y，最后选自动，所有孔段入图。','#samples'],
 ['设置自己的图号，导出并检查孔表。另建毫米空图，完成导入、测量、全屏审图和生成 DWG。'],
 ['用自己的话说清楚从 STEP 到 DWG 的路径，并解释哪些位置还需要人工复核。']
 ],check:'自动 Z 向应为 4 组、5 行孔段、7 个尺寸。尺寸即显 ready=7/7。若是 8 个尺寸，先核对是否仍选 −Y。',why:'当前适合单实体机械件审阅。侧孔要换向查看，斜孔、开口槽、相交孔、螺纹和公差需要工程师判断。',src:'tools/check.py'}
]

const pathFor=(root,s)=>root+'\\'+(s.dll?'bin\\Release\\Axis.AutoCAD.dll':'练习样件\\'+s.path)
const renderParts=(links=false)=>parts.map(([name,path,detail],i)=>
  '<div class="ax-part"><b>'+pad(i+1)+'</b><div><strong>'+name+'</strong>'+
  (links?'<a href="'+path+'">'+path+'</a>':'<code>'+path+'</code>')+
  '<p>'+detail+'</p></div></div>').join('')
const renderCommands=()=>commands.map(([cmd,info])=>'<div class="ax-cmd"><code>'+cmd+'</code><span>'+info+'</span></div>').join('')
function extra(c,root){
  let str=''
  if(c.dll||c.path){
    const path=pathFor(root,c)
    str+='<div class="ax-path"><span>'+(c.dll?'插件位置':'练习文件')+'</span><code>'+esc(path)+'</code><button type="button" data-copy="'+esc(path)+'">复制路径</button></div>'
  }
  if(c.cmd)str+='<div class="ax-cmdset">'+c.cmd.map(cmd=>'<button type="button" data-copy="'+cmd+'" title="复制命令">'+cmd+' ⧉</button>').join('')+'</div>'
  return str
}
function bindCopy(where){
  where.addEventListener('click',async e=>{
    const button=e.target.closest('[data-copy]')
    if(!button)return
    const val=button.dataset.copy
    try{
      await navigator.clipboard.writeText(val)
      if(button.dataset.copied)return
      const initial=button.textContent
      button.textContent='已复制'
      button.dataset.copied='1'
      setTimeout(()=>{button.textContent=initial;delete button.dataset.copied},1350)
    }catch{
      const field=document.createElement('input')
      field.readOnly=true
      field.value=val
      field.className='ax-copyable'
      field.title='按 Ctrl+C 复制'
      button.after(field)
      field.focus()
      field.select()
      field.onblur=()=>field.remove()
    }
  })
}
function listGroups(row){
  return units.map((u,k)=>'<div class="ax-set"><h3>'+pad(k+1)+'　'+u+'</h3>'+
    steps.map((s,i)=>s.u===k?row(s,i):'').join('')+'</div>').join('')
}
function book(){
  let root='.'
  if(location.protocol==='file:')root=decodeURIComponent(location.pathname).replace(/^\/(?=[A-Z]:)/i,'').split('/').slice(0,-1).join('\\')
  $('ax-structure').innerHTML=renderParts(true)
  $('ax-codes').innerHTML=renderCommands()
  $('ax-course').innerHTML=listGroups((s,i)=>
    '<details id="step'+(i+1)+'"><summary><b>'+pad(i+1)+'</b><strong>'+s.t+'</strong><span>'+s.part+'</span></summary>'+
    '<div class="ax-body"><ol>'+s.a.map(([text])=>'<li>'+text+'</li>').join('')+'</ol>'+extra(s,root)+
    '<div class="ax-check"><b>自己核对</b><p>'+s.check+'</p></div><p class="ax-note">'+s.why+'</p>'+
    '<div class="ax-booklinks"><a href="'+s.src+'">'+s.src+'</a><a href="'+start+'&amp;step='+(i+1)+'" target="_blank" rel="noopener">在工作台练这一步 ↗</a></div></div></details>')
  const expand=value=>manual.querySelectorAll('details').forEach(el=>el.open=value)
  $('ax-expand').onclick=()=>expand(true)
  $('ax-fold').onclick=()=>expand(false)
  $('ax-print').onclick=()=>window.print()
  let open=[]
  addEventListener('beforeprint',()=>{open=[...manual.querySelectorAll('details[open]')];expand(true)})
  addEventListener('afterprint',()=>{expand(false);open.forEach(el=>el.open=true)})
  bindCopy(manual)
}
if(manual){book();return}
const qs=new URLSearchParams(location.search)
if(qs.get('learn')!=='1')return
const key='axis-practice-v1'
let root='.',data={},persist=true
try{data=JSON.parse(localStorage.getItem(key)||'{}')||{}}catch{persist=false}
const valid=n=>Number.isInteger(n)&&n>=0&&n<steps.length
const requested=Number(qs.get('step'))-1
let current=valid(requested)?requested:valid(data.current)?data.current:0
const done=new Set((Array.isArray(data.done)?data.done:[]).filter(valid))
const style=document.createElement('link')
style.rel='stylesheet'
style.href='/practice.css'
document.head.append(style)
const coach=document.createElement('div')
coach.id='ax-coach'
coach.setAttribute('role','complementary')
coach.setAttribute('aria-label','AXIS 实操练习')
const compact=document.createElement('button')
compact.id='ax-pop'
compact.hidden=true
compact.textContent='展开练习'
const panel=document.createElement('dialog')
panel.id='ax-panel'
panel.setAttribute('aria-label','项目与练习目录')
document.body.append(coach,compact,panel)
coach.innerHTML='<div class="ax-top"><b>AXIS　实操练习</b><button id="ax-hide">收起 ⤵</button></div>'+
 '<div class="ax-tools"><button data-menu="steps">全部步骤</button><button data-menu="parts">项目结构</button><button data-menu="codes">命令速查</button></div>'+
 '<div id="ax-meter"></div><div id="ax-content"></div><div id="ax-controls"></div>'
const view=$('ax-content')
const actions=$('ax-controls')
function save(){
  try{
    localStorage.setItem(key,JSON.stringify({current,done:[...done]}))
  }catch{persist=false}
}
function live(){
  const c=steps[current]
  const status=$('ax-live')
  if(!status)return
  const sample=$('samples').selectedOptions[0]
  const right=!c.file||sample?.value===c.file||sample?.textContent.startsWith(c.file+'　')
  const summary=[$('included').textContent,$('count').textContent].filter(Boolean).join(' · ')
  status.classList.toggle('ax-other',!right)
  status.textContent=c.u===3?'切到 AutoCAD，完成后回这里自查':!$('busy').hidden?'工作台正在准备图纸…':
    !right?'请先切换或导入 '+c.part:($('modelTitle').textContent||'等待模型')+(summary?'　'+summary:'')
}
function draw(){
  const s=steps[current]
  const doneHere=done.has(current)
  $('ax-meter').innerHTML='<div><span>自查进度</span><b>'+done.size+' / '+steps.length+'</b></div><div class="ax-track"><i style="width:'+done.size*100/steps.length+'%"></i></div>'
  view.innerHTML='<div class="ax-index">第 '+pad(current+1)+' 步　/　'+units[s.u]+'</div>'+
    '<h2>'+s.t+'</h2><div class="ax-item">'+s.part+'</div><div id="ax-live"></div>'+
    '<ol>'+s.a.map(([text,target],i)=>'<li><span>'+text+'</span>'+(target?'<button data-point="'+i+'" title="指出对应位置，不会替你点击">指位置</button>':'')+'</li>').join('')+'</ol>'+
    extra(s,root)+'<div class="ax-check"><b>自己核对</b><p>'+s.check+'</p></div>'+
    '<p class="ax-note">'+s.why+'</p><div class="ax-src">相关源码　'+s.src+'</div><div class="ax-note">'+
    (persist?'只在本浏览器记住步骤和勾选。刷新后需重新选件。':'浏览器未允许保存进度，当前页仍可练习。')+'</div>'
  actions.innerHTML='<div class="ax-nav"><button id="ax-prev" '+(current===0?'disabled':'')+'>‹ 上一步</button><button id="ax-done" class="'+(doneHere?'ax-checked':'')+'">'+(doneHere?'✓ 已完成 · 撤销':'完成此步')+'</button><button id="ax-next" '+(current===steps.length-1?'disabled':'')+'>下一步 ›</button></div>'+
    '<div id="ax-tip" role="status">按实际操作结果勾选，可自由跳步。</div>'
  view.scrollTop=0
  live()
  $('ax-prev').onclick=()=>jump(current-1)
  $('ax-next').onclick=()=>jump(current+1)
  $('ax-done').onclick=()=>{
    if(doneHere)done.delete(current)
    else done.add(current)
    save()
    draw()
    $('ax-tip').textContent=done.size===steps.length?'全部自查完成。可从「全部步骤」回看。':doneHere?'已撤销本步勾选。':'已记录。点「下一步」继续。'
  }
  view.querySelectorAll('[data-point]').forEach(btn=>btn.onclick=()=>point(s.a[+btn.dataset.point][1]))
}
function jump(n){
  if(!valid(n))return
  current=n
  save()
  clearPoint()
  draw()
  if(panel.open)panel.close()
  const u=new URL(location.href)
  if(u.searchParams.has('step')){
    u.searchParams.delete('step')
    history.replaceState(null,'',u)
  }
}
let ring,ringTimeout
function clearPoint(){clearTimeout(ringTimeout);ring?.remove()}
function point(selector){
  clearPoint()
  const el=document.querySelector(selector)
  if(!el||!el.getClientRects().length){
    $('ax-tip').textContent='当前控件还没出现。请先完成上一个动作。'
    return
  }
  if(innerWidth<1260)toggle(false)
  if(el.parentElement===$('tabs'))el.scrollIntoView({block:'nearest',inline:'center'})
  if(el.getBoundingClientRect().top<0||el.getBoundingClientRect().bottom>innerHeight)el.scrollIntoView({block:'center',inline:'nearest'})
  const r=el.getBoundingClientRect()
  const b=el.closest('#paper')?$('space').getBoundingClientRect():null
  const left=Math.max(4,r.left,b?.left??0)
  const top=Math.max(4,r.top,b?.top??0)
  const width=Math.min(innerWidth-4,r.right,b?.right??innerWidth)-left
  const height=Math.min(innerHeight-4,r.bottom,b?.bottom??innerHeight)-top
  if(width<1||height<1){$('ax-tip').textContent='请先在工程图底栏点「适合窗口」。';return}
  ring=document.createElement('div')
  ring.id='ax-ring'
  Object.assign(ring.style,{left:left-3+'px',top:top-3+'px',width:width+6+'px',height:height+6+'px'})
  document.body.append(ring)
  ringTimeout=setTimeout(clearPoint,3600)
}
function toggle(expanded){
  clearPoint()
  coach.hidden=!expanded
  compact.hidden=expanded
  document.body.classList.toggle('ax-guided',expanded)
}
$('ax-hide').onclick=()=>toggle(false)
compact.onclick=()=>toggle(true)
bindCopy(coach)
function openMenu(mode){
  const pages={steps:'全部步骤',parts:'项目结构',codes:'命令速查'}
  const menu=Object.entries(pages).map(([key,title])=>'<button data-menu="'+key+'" aria-pressed="'+(key===mode)+'">'+title+'</button>').join('')
  const files='<p class="ax-intro">双击 Start.cmd 启动，开发时打开 Axis.sln。默认项目 Axis.Start，另一个 C# 项目 Axis.AutoCAD 是宿主插件。Python 负责多数几何运算。</p>'
  const html=mode==='steps'?listGroups((s,i)=>'<button class="ax-pick" data-step="'+i+'" '+(i===current?'aria-current="step"':'')+'><b>'+pad(i+1)+'</b><span>'+s.t+'</span><small>'+(done.has(i)?'已完成':s.part.split(' · ')[0])+'</small></button>'):
    mode==='parts'?files+renderParts()+'<p class="ax-intro">samples 放内置样件，练习样件目录放额外输入，out 是出图位置。tools 是验证和录制工具，交付里有讲解视频。详细源码入口见根目录的「实操手册.html」。</p>':
    '<p class="ax-intro">在 AutoCAD 2023 毫米空图中练习。命令不可用时，用 NETLOAD 加载当前项目的 bin&#92;Release&#92;Axis.AutoCAD.dll。</p>'+renderCommands()
  panel.innerHTML='<div class="ax-modalbar">'+menu+'<button id="ax-back" aria-label="关闭目录">✕</button></div><div class="ax-modalbody">'+html+'</div>'
  if(!panel.open)panel.showModal()
  $('ax-back').onclick=()=>panel.close()
  const here=panel.querySelector('[aria-current="step"]')
  if(here)here.scrollIntoView({block:'nearest'})
}
function navigate(e){
  const menu=e.target.closest('[data-menu]')
  const row=e.target.closest('[data-step]')
  if(menu)openMenu(menu.dataset.menu)
  if(row)jump(+row.dataset.step)
}
coach.addEventListener('click',navigate)
panel.addEventListener('click',navigate)
window.addEventListener('resize',clearPoint)
document.addEventListener('pointerdown',e=>{if(!e.target.closest('[data-point]'))clearPoint()},true)
const watch=new MutationObserver(live)
for(const id of ['modelTitle','count','included','status','busy','samples']){
  watch.observe($(id),{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']})
}
toggle(true)
draw()
fetch('/api/health').then(r=>r.json()).then(r=>{
  if(r.root&&r.root!==root){
    root=r.root
    if(steps[current].path||steps[current].dll)draw()
  }
}).catch(()=>{})
})()


