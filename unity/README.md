# 日月贝 · Unity URP

本目录是可独立重建的 Unity 项目，使用 **Unity 6000.3.30f1、URP 17.3.0、Windows x64、Direct3D 11**。播放器在运行时读取仓库根目录的 [共享场景](../docs/contract.md)，同一份程序可自由漫游或输出指定的一段原始帧号。

## 构建

准备对应版本的 Unity Editor 和 Windows Mono 构建模块。首次构建需能从 Unity 包管理器取得 manifest 中的依赖。请在有图形设备的 Windows 会话中运行，保留图形初始化。此目录若已在编辑器中打开，请先保存并关闭项目，或用编辑器内的菜单。

以下命令均从本目录的 PowerShell 执行。

```powershell
.\Build.ps1
```

脚本先读环境变量 `UNITY_EDITOR`，默认从 Unity Hub 的常规安装目录找编辑器。自定义安装时可将 `-Editor` 参数设为 `Unity.exe` 的完整路径。输出为 `Build\BayLab.exe` 与同目录的运行库，日志为 `Logs\Build.log`。等价的构建入口为 `-batchmode -projectPath <本目录绝对路径> -buildTarget Win64 -executeMethod BayLab.BuildPlayer.Windows -quit`。在编辑器中也可以选择 **Bay Lab → Build Windows**。

构建脚本会重新生成 `Assets/Generated` 下的渲染管线与场景，并设置当前项目为线性工作空间。手动预览时，先保存当前场景，选择 **Bay Lab → Configure preview**，再进入 Play 模式。

## 预览与漫游

运行前将完整场景包解到 `..\stage`，包含 `scene.json`、未压缩的 `scene.bin`、`shots.json` 及文件内引用的 `sky`、`textures` 等资源。单独生成相机轨道只能得到 `shots.json`。

```powershell
$stage = (Resolve-Path -LiteralPath ..\stage).ProviderPath
.\Build\BayLab.exe -force-d3d11 -stage $stage -shot bay
```

| 输入 | 操作 |
| --- | --- |
| 空格 | 暂停或继续镜头及波浪。暂停时允许移动相机 |
| ← / → | 回到预设轨道，暂停并向前或向后查看一帧 |
| 鼠标右键拖动、滚轮 | 自由转向、调节垂直视角 |
| W A S D、Q / E | 自由前后左右移动、下降或升高 |
| 左 Shift、左 Ctrl | 加速或精细移动 |
| R、Esc | 返回预设轨道、退出播放器 |

默认按轨道循环播放。自由视角从当前机位接手，R 返回离开时的轨道位置。为匹配批量截图的抗锯齿可加 `-scale 2`。屏幕窗口的尺寸不改变导出的画面。

## 批量导出

```powershell
.\Capture.ps1 -Shot bay -First 0 -End 1
.\Capture.ps1 -Shot plaza -First 0 -End 1
.\Capture.ps1 -Shot dusk -First 17 -End 18
```

默认写入 `Captures\<镜头名>`。最后一条只生成 `00017.png`。范围含 `First`、不含 `End`，省略终点将导出到该镜头末尾。可用 `-Stage` 更改场景目录，`-OutputDir` 指定输出位置。脚本会等待播放器退出并检查完成标记与帧文件。请给不同任务分配独立目录，同名帧会被替换。

需要 1920×1080 时，用当前源码在独立工程副本运行 `.\Build.ps1`，再执行以下命令。沿用原始 `shots.json` 的 1280×720 轨道约定，保留原试玩包。脚本会逐帧读取 PNG 文件头，旧播放器忽略分辨率参数时会报错。

```powershell
.\Capture.ps1 -Shot bay -First 150 -End 151 -Height 1080 -Scale 2
python .\Tests\check_capture.py .\Captures-1080\bay --height 1080 --first 150 --end 151
```

其他程序可以直接按下面的格式调用播放器。先创建输出目录，再将占位符替换成实际的绝对路径，启动后等待进程退出。

```text
BayLab.exe -batchmode -force-d3d11 -stage "<场景目录>" -shot dusk -first 17 -end 18 -scale 2 -ev 0 -out "<输出目录>" -logFile "<日志文件>"
```

- `-out` 触发离屏截图，批处理必须提供。保留 GPU 渲染，不使用 `-nographics`。完成后退出码为 0，日志含 `[Bay] Complete`。
- `-shot` 取 `shots.json` 内的 id，大小写敏感。`-scale` 是主相机的线性采样倍数，1 为快速预览，2 以 4 个样本合成每个像素，3 为 9 个。截图默认 2，预览默认 1。
- 播放器参数 `-height`（脚本的 `-Height`）仅供拍摄，支持 720 和 1080。默认输出 1280×720 的 8 位 sRGB PNG。选择 1080 时默认写入 `Captures-1080\<镜头名>`。在 `-scale 2` 下，两种尺寸的主相机分别渲染 2560×1440 和 3840×2160，再合成 1280×720 和 1920×1080。
- 可执行文件的 `-ev`（在 PowerShell 脚本中用 `-ExposureEV` 传入）仅用于校色，默认固定为 0，跨引擎对比保留默认值。每段开头在首个指定姿态预热两次，光照与波浪取自轨道时间。每个文件先写入 `.part`，成功后原子更名。
- 后台导出会先提交倒影相机，再提交主相机。主相机使用超采样时，镜像缓冲宽高各为最终尺寸的 1.5 倍，分别为 1920×1080 和 2880×1620。默认发出 `RenderPipeline.StandardRequest`，首帧读回会检查全黑或大面积洋红色错误。排查渲染管线时，可在播放器参数中增加 `-single-camera`，为两台相机分别发出 [URP 单相机请求](https://docs.unity3d.com/6000.3/Documentation/Manual/urp/User-Render-Requests.html)。

### 分段复拍检查

同一台机器、同一版本和同样参数下，用连续输出和单帧重拍检查首帧预热及编号。此步骤只需 Python 3 标准库。

```powershell
.\Capture.ps1 -Shot bay -First 16 -End 19 -OutputDir .\Captures\sequence
.\Capture.ps1 -Shot bay -First 17 -End 18 -OutputDir .\Captures\single
python .\Tests\check_capture.py .\Captures\sequence --first 16 --end 19
python .\Tests\check_capture.py .\Captures\single --first 17 --end 18 --compare .\Captures\sequence
```

检查涵盖文件完整性、PNG 校验和、尺寸、编码和解压后扫描行的一致性。它无法判定朝向、光照和构图，请再与共用机位对照。驱动或硬件改变可能带来像素差异。

## 实现与取舍

- `Stage.cs` 和 `Scenery.cs` 逐块读取共享顶点与索引。Unity 坐标取 `(x,y,-z)`，法线同样翻转 Z，每个三角形交换一次 B、C 两个顶点，让几何叉积仍与表面法线一致。顶点色平方还原，贴图按 sRGB 解码，表面用线性 HDR 着色。
- `Radiance.cs` 加载 RGBE 天空并积分二阶球谐漫反射。`SkyAccess.cs` 在启动时从六个方向投影静态遮挡物，估计双贝周围的天空可见度，同时汇集发光体在近处铺装上的暖色散射。直射光采用 URP 的级联阴影。
- `Surfaces.hlsl` 以实际米制 UV 构造两座铝幕的放射形分板、折边、孔阵列与后方斜撑。孔距 54 毫米，远景按像素足迹切换到平均覆盖率。远处建筑每个纹理周期划为六行六列窗格，夜间约 27% 亮灯。
- `Water.shader` 在真实网格上叠加三列长波，用七组独立方向和尺度的随机波坡模拟风纹，按像素在海面上覆盖的面积过滤高频波。第二台相机在海平面另一侧渲染实时反射，浅水依据主相机颜色与深度估算折射。平面投影对缓波近似，背面折射与遮挡区域的间接光没有采用路径追踪。
- `Harbour.cs` 在批处理时从播放器主循环主动提交离屏渲染请求，交互预览时等待相机回调，再解析 HDR 帧。`Finish.shader` 负责受控辉光、空间采样、亮部压缩和传输曲线。预览的第三台相机仅显示结果，不参与离屏输出。单帧包含两次场景渲染及同步 PNG 读回，耗时不代表游戏帧率。

本目录的原创代码依据仓库 [MIT 许可](../LICENSE) 发布。引擎、软件包、场景与贴图依其[各自许可](../docs/credits.md)使用。
