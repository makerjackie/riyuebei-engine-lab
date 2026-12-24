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

首次构建会生成两个 C++ 模块。首次打开还需生成距离场、编译着色器并填充缓存，耗时取决于设备。可将构建参数设为 `-Workers 1` 降低并发。空白的引擎 Entry 地图是预期行为，游戏模式在开始运行时创建场景。预览用空格切换跟拍和自由机位，右键拖动转向，WASD 移动，E/Q 抬高或降低机位，左 Shift 加速，滚轮变焦，R 复位，Esc 退出。

```powershell
./unreal/Run.ps1 Capture -Shot bay -First 150 -End 151 -OutputDir ./renders/unreal/bay
./unreal/Run.ps1 Capture -Shot dusk -OutputDir ./renders/unreal/dusk
```

第一条得到 `00150.png`，第二条输出整个暮色镜头。帧区间左闭右开，默认输出在 `unreal/Saved/Captures/<shot>/`。相同编号会被覆盖。支持 `-Stage` 外部数据目录、`-Warmup` 预热帧数（默认 48）和 `-SharedHost`（向引擎传入 `-Multiprocess`，适用于一台电脑有多个独立项目时）。同一项目请串行构建、烘焙和录制。各机位名称见[轨道表](../tools/shots.py)。

## 调整和核对

- 源数据由 [PearlTools](Source/PearlTools/PearlBakeCommandlet.cpp) 转换为 `Content/Generated` 下的本地资源。不要手动修改自动生成的包。只改 [HLSL](StageShaders/) 后用 `./unreal/Run.ps1 Bake -Part Materials`。网格分组或资源清单改变后重新执行完整 Bake。
- 采用软件 Lumen、虚拟阴影贴图、TSR，关闭硬件光追和动态分辨率。穿孔铝板使用米制 UV，海面由网格位移和实时[镜像相机](Source/PearlLab/Basin.cpp)共同实现。反射用 1024×576 的独立视图，关闭了次级视图的动态阴影，不会与主视图完全一致。
- `Capture` 使用离屏游戏视口，1280×720、30 fps 固定时间步，先预热时域历史再逐帧回读 PNG。脚本检查输出文件、运行结果和镜头上报的位置及水平视角。相机校验容差为 0.01 厘米和 0.001 度。时域累积会使分段起始帧与整轨中间帧略有不同。
- 日志保存在 `unreal/Saved/Pearl/`。大型非 Nanite 网格有时触发 VSM 划页队列性能提示。实验以画面为观察对象，包含回读、编码和同步等待，不能从录制耗时推算实时帧率。
