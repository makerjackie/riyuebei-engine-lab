# 日月贝 · Unreal Engine 5

本项目把同一份[共享场景](../docs/contract.md)烘焙为原生静态网格和材质。运行时根据相机表设定取景与光照。实验环境是 Windows 11 x64、Unreal Engine 5.9.0、DX12、Shader Model 6，使用桌面 C++ 工具链和 Windows SDK。需要安装引擎及兼容的 Visual Studio C++ 构建工具。已测路径是 Win64，不要求安装 Twinmotion、Fab 插件或其它商城素材。

## 从仓库根目录复拍

在 PowerShell 7 中运行。默认查找 `Program Files\Epic Games\UE_5.9`，不同位置请设置 `UE_ROOT` 指向自己的安装目录。每条命令都可单独传入 `-Engine`。

```powershell
python tools/prepare.py
python tools/prepare.py --check
$env:UE_ROOT = 'C:\Program Files\Epic Games\UE_5.9'
./unreal/Run.ps1 Build
./unreal/Run.ps1 Bake
./unreal/Run.ps1 Preview -Shot bay
```

首次构建会生成两个 C++ 模块。首次打开还需生成距离场、编译着色器并填充缓存，耗时取决于设备。可将构建参数设为 `-Workers 1` 降低并发。海洋关卡 Harbour 由本机的 Water 插件生成，游戏模式加载后按场景表安放建筑和灯光。预览用空格切换跟拍和自由机位，右键拖动转向，WASD 移动，E/Q 抬高或降低机位，左 Shift 加速，滚轮变焦，R 复位，Esc 退出。

```powershell
./unreal/Run.ps1 Capture -Shot bay -First 150 -End 151 -OutputDir ./renders/unreal/bay
./unreal/Run.ps1 Capture -Shot dusk -OutputDir ./renders/unreal/dusk
```

第一条得到 `00150.png`，第二条输出整个暮色镜头。帧区间左闭右开，默认输出在 `unreal/Saved/Captures/<shot>/`。相同编号会被覆盖。支持 `-Stage` 外部数据目录、`-Warmup` 预热帧数（默认 48）和 `-SharedHost`（向引擎传入 `-Multiprocess`，适用于一台电脑有多个独立项目时）。同一项目请串行构建、烘焙和录制。各机位名称见[轨道表](../tools/shots.py)。

## 调整和核对

- 源数据由 [PearlTools](Source/PearlTools/PearlBakeCommandlet.cpp) 转换为 `Content/Generated` 下的本地资源。不要手动修改自动生成的包。只改 [HLSL](StageShaders/) 后用 `./unreal/Run.ps1 Bake -Part Materials`。网格分组或资源清单改变后重新执行完整 Bake。
- 采用软件 Lumen、虚拟阴影贴图、TSR，关闭硬件光追和动态分辨率。穿孔铝板使用米制 UV。海面由引擎 Water 插件的 Water Zone、Water Body Ocean 和原生单层水材质生成。近岸与远海都不需要自定义水面着色器。
- [海洋关卡生成器](Source/PearlTools/ForgeOcean.cpp)使用内置 Gerstner 简单生成器调节港湾的风向、振幅与波长。改参数后执行 Build，再执行 Bake -Part Ocean。该步应保持离屏渲染，NullRHI 会跳过生成水体信息网格。首轮材质编译可能较久。
- `Capture` 使用离屏游戏视口，默认 1280×720，加 `-Height 1080` 输出 1920×1080。30 fps 固定时间步，先预热时域历史再逐帧回读 PNG。脚本检查输出文件、运行结果和镜头上报的位置及水平视角。相机校验容差为 0.01 厘米和 0.001 度。时域累积会使分段起始帧与整轨中间帧略有不同。
- 日志保存在 `unreal/Saved/Pearl/`。大型非 Nanite 网格有时触发 VSM 划页队列性能提示。实验以画面为观察对象，包含回读、编码和同步等待，不能从录制耗时推算实时帧率。

## 复查四版海面

```powershell
# 相机与光照固定，分别测试旧设置、仅推远过渡起点、四版定稿。
./unreal/Run.ps1 Capture -Shot coast -First 135 -End 136 -Height 1080 -Preset v3 -OutputDir ./renders/v3
./unreal/Run.ps1 Capture -Shot coast -First 135 -End 136 -Height 1080 -Preset offset -OutputDir ./renders/offset
./unreal/Run.ps1 Capture -Shot coast -First 135 -End 136 -Height 1080 -OutputDir ./renders/final
python tools/ocean_probe.py renders/v3/00135.png renders/offset/00135.png renders/final/00135.png
```

命名试验在[参数表](Config/OceanTests.json)里以三版为起点，仅覆盖列出的参数。省略 `-Preset` 时用[四版场景默认值](Source/PearlLab/PearlSet.cpp)，包括随夜间权重变化的远处法线参数。试验命令用于编辑器离屏采集。参数读回不符、名称无效或相机越界都会停止本轮。检查工具需安装 NumPy 和 Pillow，指标解读详见[同帧实验](../docs/v4.md)。预载 6 帧后再预热 48 帧，均不计入输出。

## 在同一条轨道检查历史版本

用独立目录分别检出[首版](https://github.com/makerjackie/riyuebei-engine-lab/tree/2840778)、[二版](https://github.com/makerjackie/riyuebei-engine-lab/tree/b56d7b1)、[三版](https://github.com/makerjackie/riyuebei-engine-lab/tree/16c2dcf)及当前版本，指定同一份 `-Stage`。保持相机、时段、起止帧、预热、输出尺寸相同。各版请分开生成资源，旧版的 `M_Ocean.uasset` 不应打入新版。

| 核对位置 | 现场观察 |
| --- | --- |
| `coast` 第 4 至 235 帧 | 二版手写波浪及镜像相机与三版 Water 插件的连续近岸反光。 |
| `skyline` 第 120 帧 | 沿桥墩、对岸和船只查看远海的覆盖、亮度与波纹尺度。 |
| `dusk` 第 135 帧 | 暗处照明、穿孔板、窗格及水中亮斑。 |

固定 1/30 秒步长，相机按轨道取值，Water 子系统也读取对应秒数。引擎时域历史、自动细节等级与材质内部计时会影响像素。整轨采集结果比单独跳帧更适合比较运动。

## 测量 Windows 玩家包

在上述 `Build`、`Bake` 完成后，退出本工程的预览和采集进程。使用已安装的 Win64 引擎和 PowerShell 7，从仓库根目录运行，给每次测量指定一个新目录。

```powershell
./unreal/Package.ps1 -Workers 1 -OutputDir ./artifacts/ue-win64-01
```

[打包脚本](Package.ps1)单独构建 Win64 Shipping，先以无图形模式烹制资源，再将实际可运行的目录压为 ZIP。默认限制一个编译任务，允许调至两个。脚本将两份运行时 JSON 随包放在启动器旁的 `stage/`，模型、纹理和材质已在烹制内容中。如需分发，请另行检查[许可与署名](../docs/credits.md)，本仓库没有附带玩家包。

- `measurement.json` 记录编译、烹制及归档、ZIP 压缩和离屏启动的墙钟耗时。玩家下载样本取 `zipBytes`。解压后目录取 `playerBytes`，不含编辑器、首次运行产生的缓存或另装的系统运行库。
- 默认在打包目录离屏启动，读取同目录下的文件并导出 `smoke/00150.png`。通过后仍需看图检查内容。加 `-SkipSmoke` 仅测大小，运行状态记为未验证。使用本机已安装的运行库启动，无法验证全新 Windows 环境。
- 可以用独立的 `-Stage`，请确保两份 JSON 与烘焙时的数据一致。不要把 `Saved`、`Intermediate`、日志或引擎安装目录计入下载量。

使用 `-SkipSmoke` 后应另行验证解压版。在非交互式 Win64 会话中安装 Pillow，从仓库根目录执行下列命令。脚本在新目录里逐文件核对解压结果，运行解压后的程序并检查输出。保留原来的 `archive` 和 `measurement.json`。若没有整段参考帧，可以省略 `--reference`。首次解压启动可能出现明显较暗的画面，请另开输出目录重复默认测试，并用 `--warmup 144` 对照。详见[三次实测记录](../docs/v2.md#玩家拿到的内容)。

```powershell
python tools/smoke_unreal.py artifacts/ue-win64-01 --out artifacts/ue-proof --reference renders/native
```
