# AXIS 轴线

**机械标注工程审阅分支**　·　Windows x64　·　AutoCAD 2023　·　STEP 单实体

本机打开[本轮验收首页](本轮验收.html)按章节听普通话讲解，或直接打开[有声主片](out/delivery-voice/AXIS轴线/作品演示.mp4)和[新版演示包](out/delivery-voice/AXIS轴线.zip)。[两份 GT 的复核片](out/gt-private-final/作品演示.mp4)仅供内部使用，未放入演示包。[覆盖核验](out/acceptance/coverage.html)可查实印值并跳回[新旧图纸对照](out/acceptance/index.html)。完整任务结果见[全量回归](out/acceptance/regression.html)。详见[分级验收报告与限制](docs/测试报告/工程标注全量验收.md)。这些本地入口需要同机的验证产物。Git 只保留程序、页面源文件、验证工具和开发文档，客户素材、历史图纸及演示包在本地独立保存。旧版 V2.0.0 的标签保持不变。

### 三分钟练习

1. 运行 [Start.cmd](Start.cmd)，使用项目根目录的 Axis.sln 和默认启动项目 Axis.Start。首次安装先运行 Setup.cmd。进入本机工作台后导入解压包素材目录的 counter.step。若端口正由其他版本使用，先核实正在运行的工程目录，避免向另一版本导出。
2. 点「剖切」，观察孔口和台肩。在「尺寸」中选「沉孔深 6」，确认高亮的两个端面。20 为板厚，14 为下段参考跨度。
3. 勾选「隐藏」并应用，在「质检」试用「定位」「返回视点」「恢复标注」。阻断清除后核对两项提示，再导出审阅稿。如需试验导出，请使用独立副本，避免改动现有的 CAD 默认导入目标。
4. 在 AutoCAD 2023 的空白图形加载本工作树的 Release 插件。用 AXISIN 导入本次输出，AXISLOCATE 定位尺寸，AXISCHECK 核对记录，AXISDWG 另存。修改轮廓不会自动驱动标注，请从 STEP 重算。

### 原有功能与版本资料

从 STEP 自动生成供复核的多页工程图，关联 B-Rep 面、尺寸、检验项和可编辑 CAD 实体。首屏使用原创法兰 AX-160。复核图纸后再用于设计决策或制造。

本分支新增「图页布局」。标准和详细标注默认按特征合并，可在「出图」切换到原布局后重新生成。参见[双样件对照、表列说明与复测方法](docs/测试报告/紧凑布局分支.md)。

在 P0 复核分支可从「尺寸」查看来源面、孔壁与端面，从「质检」定位共投影疑点。参见[二轮工程验收和复核口径](docs/测试报告/P0二轮工程验收.md)。本机验证包另含[可筛选的标注审查台](out/p0-acceptance/index.html)，几何推荐仍需设计人员签审。

## 先跑一遍

1. 源码首次安装运行 `Setup.cmd`。使用非默认 AutoCAD 路径时先设置环境变量 `AutoCADDir`，值为含有 acdbmgd.dll 的安装目录。已配好环境可直接双击 [Start.cmd](Start.cmd)。
2. 在[工作台](http://127.0.0.1:18573/)选择「机械特征」，或用[工程实操](http://127.0.0.1:18573/?learn=2&sample=ax)走完流程。前端只访问本机。首次加载会计算实体投影。
3. 在「出图」选择基准、图幅和定位策略，点「重新生成」。切到「尺寸」核实测量点，再去「质检」逐项复核。导出后用本项目 Release 插件执行 AXISIN、AXISLOCATE、AXISCHECK、AXISDWG。
4. 在完整交付目录打开 [验证总览](验证总览.html) 查看网页、AutoCAD 初次导入和重开效果。也可双击 [五版本对比页](out/compare-product/index.html)，或打开[实操手册](实操手册.html)。工作台与离线对比页相互独立。仓库不含用户模型、历史素材或批量出图文件。

|需要做的事|入口|
|---|---|
|安装、编译、操作、实机试验、常见问题|[操作与验收](docs/操作与验收.md)|
|解决方案、默认启动项目|[Axis.sln](Axis.sln) 中的 Axis.Start，Debug 或 Release，x64|
|查看测试数据与适用边界|[V2.0 报告](docs/测试报告/V2.0.md) · [基线](docs/测试报告/基线.md)|
|比较版本与安全回退|[版本记录](CHANGELOG.md) · [回退指南](docs/版本回退指南.md) · [演示来源](docs/客户演示版本记录.md)|

## 工程结构

- `app` 包含启动器、本机服务、独立的 STEP 语义 PMI 读取进程和 WebGL 工作台。原有孔系操作与工程模式共用模型和导出入口。
- `engine` 包含几何、拓扑、特征、复合结构、视图、尺寸、质量检查和输出。三维坐标以当前选向下的包围中心为原点。DXF 和 DWG 用毫米，角度值以度计。
- `plugin` 是 AutoCAD 2023 .NET 插件。原生尺寸在导入时刷新，特征编号由扩展数据关联，修改 STEP 后需重新出图。
- `tools` 包含原创件生成、独立真值、回归、对比页、Core Console 验证与单独编译的桌面试验插件。日常使用不需要加载试验插件。

## 早期客户演示和教学说明

<details><summary>仅供在原开发机回看 V1.0 的历史操作。以下路径和记录随历史工作区保留，独立交付包请使用上方入口。</summary>

以下为 V1.0 系列留档。历史计数和旧图链接对应原批次，部分练习、演示及图纸仅保存在开发机。新版本导出默认有工程记录，DWG 需使用宿主命令生成。

## 自己动手练习

先看 [项目地图和 20 步实操手册](实操手册.html)，也可打开 [可打印的 A4 练习册](docs/AXIS实操手册.pdf)。双击 `Start.cmd` 后，从工作台右下角「使用说明」打开 [练习模式](http://127.0.0.1:18573/?learn=1)。侧栏提供项目结构、步骤目录、控件定位和 AutoCAD 命令说明。核对结果后点「完成此步」，再点「下一步」。自查进度保存在当前浏览器，重新载入须重新选件。

前三件从工作台顶部选择，另有 [练习样件](练习样件/) 中的 TEN 原创分页板、FTC09-B 孔板和 FTC08-T 网格反例。后两件取自 [NIST 测试文件](out/public-step-20261222/实测说明.md)。第 10 步起会真实导出并更新 `out/latest.dxf`。第 15 步的 TRAIN-09 对应 11 个尺寸，后续操作请用 AutoCAD 新建的毫米空图。已有文件无需覆盖。

## 客户演示

优先播放 [78 秒中文讲解](交付/AXIS客户演示/AXIS-从STEP到可编辑工程图-中文讲解版.mp4)。现场讲解可以打开 [章节提纲](交付/AXIS现场讲解提纲.html)，可跳转到逐孔复核、H07 定位和 AutoCAD 图纸。单独转发 MP4 即可播放。工作台页面已开着时刷新一次即可看到新增的「定位标注」和多孔组「逐孔查坐标」。[本轮复测与样图](out/public-step-r3/复测与演示.md)含验证范围与显示限制。

## 工作台

双击 [Start.cmd](Start.cmd)，或查看 [修正前后对照](out/public-step-r2/index.html)。原版 [约 53 秒的实操视频](docs/preview/AXIS.mp4) 保留供参考。先选径向壳体 GT-901，再点 H02 和橙色的「不等分 · 逐孔复核」。第一处相邻夹角是 24°，切到下一孔变为 39°。这两个角度来自同一分度圆。把这圈孔直接标成 10 等分会丢失位置差异。

已生成的成果在 [out](out) 中。GT-901 对应 gt.step，GT-302 对应 gt (1).step，AX-160 为原创。每个目录都含可直接打开的 sheet.dwg、sheet.pdf、sheet.dxf、sheet.svg 和 holes.csv。先看 PDF 即可了解图面，无需预装软件开发环境。

**AutoCAD 2023 桌面实测**　用原件 gt (1).step 生成了 [多向散热孔座 DWG](out/AX-23EC8E_20261222-150530_bc671/AX-23EC8E.dwg) 和 [A3 审阅图](out/AX-23EC8E_20261222-150530_bc671/sheet.pdf)。可对照 [首次导入画面](docs/preview/AX-23EC8E-live.jpg)、[全屏审图](docs/preview/AX-23EC8E-focus.jpg) 和 [局部放大](docs/preview/AX-23EC8E-detail.jpg)。桌面实拍取自本次新建图纸，尺寸已在保存前显示。

![工作台实测](docs/preview/workspace.png)

## 首次打开与默认入口

1. 本机目录已备好环境，双击 `Start.cmd`。工作台使用默认浏览器和本机 [127.0.0.1:18573](http://127.0.0.1:18573/)，不需要登录或上传。若已运行会复用同一工作台。按首次启动时控制台中的 Ctrl+C 停止。三维显示需要 WebGL 2。
2. 迁移时先完整解压，保留目录结构。Windows x64 需具备 .NET Framework 4.8 和 uv，或已安装带 py 启动器的 Python 3.12。运行 `Setup.cmd` 会在项目下建立虚拟环境、下载 requirements.txt 中的依赖。首次解析大件较慢，成功结果按文件内容、内核代码和视向缓存在 `.cache/models`。新导入的原件留在 `.cache/uploads`。本地包不携带解释器或 AutoCAD。
3. 开发用 [Axis.sln](Axis.sln)。Visual Studio 安装 .NET 桌面开发、.NET Framework 4.8 目标包与 .NET SDK 后，默认首项目是 `Axis.Start`，选择 Debug / x64 运行。第一次用源码开发先初始化 Python 环境。Release 编译命令如下。

```powershell
dotnet build Axis.sln -c Release -p:Platform=x64
.\bin\Release\Axis.Start.exe --headless
```

第二行供无图形界面的服务测试，平常双击启动即可。已核验默认入口对应的 Debug 和 Release 启动、重复打开、关闭联动和工作台浏览器流程，未操作 Visual Studio 图形界面的 F5。

### 在 AutoCAD 中使用

本机验证的是 AutoCAD 2023 简体中文版 x64。编译时按 `Directory.Build.props` 查找本机安装目录或标准安装目录。自定义安装路径可在构建命令上加 `-p:AutoCADDir="<安装目录>"`。缺少托管 SDK 时只有独立工作台可用。不要把空壳构建当成可加载插件。

在空白毫米图的模型空间用 `NETLOAD` 加载项目中 [bin/Release/Axis.AutoCAD.dll](bin/Release/Axis.AutoCAD.dll)。保留插件与启动器的相对位置。宿主信任策略由本机管理。

| 命令 | 使用方法 |
| --- | --- |
| AXISOPEN | 打开本地工作台，导入 STEP 并导出。也可以先从 Start.cmd 进入 |
| AXISIN | 在当前图中导入最新结果并重建原生标注。空图按原点插入，关闭当前视口网格，给底部命令区留白。已有内容时提示选择插入点。支持宿主撤销 |
| AXISFOCUS | 全屏审阅当前模型空间中的 AXIS 图元。滚轮缩放、拖动平移、双击复位，点右上角“退出”回到编辑图 |
| AXISCHECK | 回读当前模型空间 AX_DIM 层的实际尺寸值。测量后放弃缓存修改 |
| AXISDWG | 在最近的输出目录生成 sheet.dwg，并通过宿主重新打开检查。若同名图已存在，另加时间后缀。无需先执行 AXISIN |

工作台每次导出在 `out/图号_日期时间_短码/` 里留下四份文件。导入指针 `out/latest.dxf` 指向最近一次完整导出。PDF 是 A3 审阅版，SVG 适合放大，DXF 为毫米模型空间的分层原生尺寸和二维几何，CSV 给出图上选中的各孔段坐标。浏览器下载副本与本地目录中的原件内容一致。

确认加载的是本次 DLL。AutoCAD 若仍驻留旧插件，请先保存工作并重新启动。执行 `AXISIN` 后直接看命令历史中的 `AXIS_GRAPHICS ready=8/8`。分子为含有效文字和线条的标注图块数，分母为本次导入的原生尺寸数，数值随模型变化。无需保存、重开或另行执行刷新命令。

插件已加载且 AXIS 图纸处于模型空间时，空闲状态按 `Ctrl+0` 可打开独立的只读审图窗口。它读取当前图中的 AXIS 图层和标注图块，不会切换工作空间。用右上角“退出”返回编辑最可靠。审图模式只针对工作台生成的二维图元，无关图层及后加的复杂 CAD 对象不在显示保证范围。AutoCAD 自身的清屏命令在本机曾异常退出，插件以独立窗口规避，不涉及全局配置修复。

## 如何审图

- 拖动三维模型旋转，滚轮缩放。选择孔段编号或图中表格行进行联动。橙色圆环是空间位置投影，可能穿过遮挡物。右上角定位图标可关闭圆环。
- 点击等分或不等分的标志逐孔检查。下侧开孔会从背面显示，此时显示坐标的 +Y 朝下，数值仍按主视坐标给出。切换剖切模式拖动滑杆观察材料和空腔。图纸断面保持在基准面。
- 双击图纸局部放大，拖动平移，双击还原。切换「仅轮廓」检查标注前后差别。当前视向按默认全选出图，一页最多 8 组。引线无法排开或超出容量时自动分页。可从底栏切页，点击孔段索引也会跳至对应页。PDF 逐页打印，SVG 纵排，DXF 和 DWG 横向并排。孔表包含全部已选孔段，手动取消的组同步移除。
- 输入限单实体 .step 或 .stp，最大 64 MB。自动比较 X、−Y、Z 三向的独立孔位数，同心阶梯孔按一处计算。相同则依次比较圆柱段总数、较小厚度。图纸设置可查看各向统计、指定正反向、改图号和名称。换向重算并恢复全选。侧面和斜向特征不能据此视为已标完。二维坐标原点位于主视包围盒中心，+X 向右，+Y 向上。+Z 指向观察者。角度从 +X 逆时针计算。断面取靠近中心的最大单组内圆柱轴线所在的水平位置，缺少候选时过包围盒中心。
- GT-302 的新版自动方向为 Z，4 个孔位、5 段、4 组、7 项原生尺寸。要查看旧的 Ø4.2 孔组，手动切到 −Y 向即可。未改动旧版的历史图纸。新图固定预留命令栏空间，整图显示时小字号需要放大。若本机打开时询问其他形文件，可用默认的“无”继续。测试机的 FONTALT 显示为两个问号，空白模板也报告字体提示，未更改系统或用户设置。
- Open CASCADE 读取实体曲面并识别朝内的轴向圆柱，在同轴同半径的角区间合并后，按直径、轴向起止位置分组。至少三个不同孔心才拟合分度圆，半径极差阈值 0.02 mm，角距极差阈值 0.05°。拟合结果仅代表几何分布。尤其三点共圆不能证明设计意图。斜孔、开口圆弧、相贯和修剪面需要复核。台阶孔各段分别列出，跨度取圆柱轴向范围，不能当作钻深。
- 1,900 面以内使用曲线消隐，更复杂的模型使用三角网格消隐。二维轮廓按折线离散，识别的多孔圆心及分度圆带圆实体，标注值来自几何定义点。图纸供审阅，未给出装配关系、螺纹、公差、加工基准或制造放行结论。

## 目录与验证

| 位置 | 内容 |
| --- | --- |
| app | C# 启动器、回环服务及 WebGL 工作台 |
| engine | 几何分析、孔组判别、图纸布局和导出公共库 |
| plugin | AutoCAD C# 命令 |
| samples | 用户的两份本地样件和一份原创 STEP，详见[来源说明](samples/素材说明.txt) |
| tools | 原创样件构建、几何与宿主验证、浏览器流程和实录工具 |
| docs | [验收表与边界](docs/验收与复核.md)、[逐孔复核](docs/preview/indexing.png)、[剖面](docs/preview/section.png)及视频 |

```powershell
.\.venv\Scripts\python.exe tools\check.py
.\.venv\Scripts\python.exe tools\check.py --host
python tools\interface.py
```

第一项验证本地样件的几何、孔组、DXF 读回与导出。第二项使用 Release 插件和 AutoCAD 2023，在缓存内用模板副本检查保存前的标注图块、审图数据、实测值和输出 DWG。仅在另加 `--publish` 时才会导出到 out 并更新最近导入目标。用 `--acad` 和 `--template` 可指定 Core Console 与空白毫米模板。第三项需要已启动工作台、有 Playwright 和 Chromium 的 Python 环境。可选参数 `--film` 需要 FFmpeg，会重新录制并覆盖演示视频。压缩包内已附实测图纸，无须先运行测试。

## 公开 STEP 样例实测

2026-12-22 的 [新版图册](out/public-step-r2/index.html) 可查看修正前后差别。[初测](out/public-step-20261222/index.html) 保留相同的 49 份 STEP 来源与对照数据。48 份自动出图和 12 次指定方向补测通过，1 份三角化文件明确拒绝。详见 [复测结论](out/public-step-r2/复测说明.md)。使用 `tools/check_pages.py --host` 可另测十组不同孔径的分页板。案例目录与用户图纸、默认最近导入目标分开存放。

本机当前 AutoCAD 进程占用旧 Release DLL。新 Release 构建通过 `dotnet build Axis.sln -c Release -p:Platform=x64 -p:OutputPath=bin/Validation/` 并排生成，用于记录原生引线。以下 public_step 命令在本机加 `--plugin bin/Validation/Axis.AutoCAD.dll`，分页板加 `--validation`。新版独立压缩包已把同一构建放入 bin/Release，无需这两个参数。工作台和导出的图纸可直接使用，原会话不必重启。

在项目根目录使用已配置的虚拟环境及 Release 插件复核。前三条命令使用 AutoCAD 2023 Core Console，按需用 `--acad` 和 `--template` 指定程序及毫米模板。可加 `--only FLANGE` 等文件代号限制首条的范围。最后一条使用安装了 PyMuPDF 的 Python，去掉 `--pdf` 后只依赖标准库。

```powershell
.\.venv\Scripts\python.exe tools\public_step.py
.\.venv\Scripts\python.exe tools\public_step.py --axis Z --only HS01 BOX905 BOX907 FTC10-B ANGLE WELD
.\.venv\Scripts\python.exe tools\public_step.py --axis X --only CTC02-B CTC04-B FTC10-B ANGLE WELD CHANNEL
python tools\public_review.py --pdf
```

重测会更新相应 cases 子目录里的数据和出图文件。HTML 与汇总 CSV 保留本次实测的统计快照，后续测试以各目录的 test.json 和复核脚本输出为准。脚本用独立模板副本和临时导入位置，不修改工作台的最近导入文件。

## 独立复测与录制

本轮从原始 STEP 重新投影，输出位于 `out/public-step-r3`。重测上方三条 public_step 命令时分别追加 `--fresh --batch public-step-r3`，再运行以下命令。本机开发目录下的 reopen_batch 加 `--plugin bin/Check3/Axis.AutoCAD.dll`，独立压缩包使用随附的 Release 版本。

```powershell
python tools/public_review.py --batch public-step-r3 --pdf
.\.venv\Scripts\python.exe tools/reopen_batch.py
.\.venv\Scripts\python.exe tools/private_run.py interface.py
```

private_run 在随机本地端口运行验证服务，上传和导出使用独立目录。将 AXIS_UI_PYTHON 设为已安装 Playwright、PyMuPDF、NumPy 和 Pillow 的 Python 解释器路径，并准备好 Playwright 的 Chromium。录制工具还需要 FFmpeg、中文 Windows 语音、HarmonyOS Sans SC 常规与粗体字体。以下命令用于重新制作视频，最后一条会覆盖 `交付/AXIS客户演示` 中的两版视频和封面。只观看时无需运行。

```powershell
.\.venv\Scripts\python.exe tools/private_run.py capture_demo.py
python tools/demo_audio.py
python tools/demo_render.py --preview
python tools/demo_render.py
```

## 本地使用范围

模型说明中的 GPT6.3 为指定展示名称，实际子版本、推理强度未核实。此版本使用了本地项目记录流程，不作禁用 Skill 的试标合规声明。历史演示素材只保留在本地。可分发源码、验证工具和说明已纳入 GitHub 私有仓库。参考了 [CAD Operations](https://github.com/XiaoGuai23/cad-operations-skill) 对图纸核验的公开介绍和 [AutoCAD Redraw](https://github.com/pengxiaoan/autocad-dwg-redraw-skill) 对输出复核的说明，未运行这两个 Skill。

</details>
