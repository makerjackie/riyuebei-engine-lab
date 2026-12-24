# 一座剧院，四种引擎

**把珠海日月贝交给四个实时渲染器。** 用一台相机从野狸岛的广场走向海面，观察白昼、斜阳与亮灯后的双贝。

> 请在真实三维空间中，写实地还原珠海大剧院「日月贝」。尽可能还原双贝的尺度、辐射状穿孔铝板、玻璃门厅、临海广场、海面反射、远山和城市天际线。白天要能看清构造，日落要有空气透视，入夜要保留照明层次。支持自由移动和逐帧复拍。

四个实现共用一份米制几何、一组环境图、相同的摄影机路径和太阳方向。每个引擎独立处理水面、材质、阴影、反射、抗锯齿和色调映射。这样能对齐构图并查看具体差异。结果只代表本次代码和设置，不能据此给引擎的画质上限或性能排名。

| Three.js · WebGL 2 | Unity · URP |
|:---:|:---:|
| [![Three.js 海湾](web/posters/three/bay.webp)](web/posters/three/bay.webp) | [![Unity 海湾](web/posters/unity/bay.webp)](web/posters/unity/bay.webp) |
| **Godot · Forward+** | **Unreal Engine 5 · Lumen** |
| [![Godot 海湾](web/posters/godot/bay.webp)](web/posters/godot/bay.webp) | [![UE5 海湾](web/posters/unreal/bay.webp)](web/posters/unreal/bay.webp) |

同一个 `bay` 机位的第 150 帧。点击图片放大，先看渔船之间的反光，再看剧院背光面的接缝。画面 © MakerJackie，地图 © OpenStreetMap contributors、OpenMapTiles，经 OpenFreeMap，含 CMAB v7 等[数据与改编](docs/credits.md)。

## 不装引擎也能看

下载代码，在仓库根目录运行以下命令，打开 [本机对照页](http://127.0.0.1:8808/)。静态版自带 36 张引擎截图，支持左右拖动分界线、切换引擎、四屏盲猜和全屏查看。数字键 1 至 9 换镜头，X 换边，F 放大。网页只需要静态文件服务。需要双路同步播放或复刻影片时，请看[影片制作步骤](edit/README.md)。

```sh
python -m http.server 8808 --bind 127.0.0.1 --directory web
```

在这个项目里，我们会把点开链接就能逛的网页版留给 Three.js，写实桌面游戏继续使用 UE5。若工作重点是复用跨平台 C# 工具，可以优先看 Unity URP。若需要开源、可改底层并快速验证玩法，可以先看 Godot。Three.js 是三维渲染库，本文为了行文简便，将它和三款游戏引擎放在一起讨论。

## 复现实验

使用 Python 3.10 或以上版本执行下面两步。准备场景只用 Python 标准库。脚本下载并校验[固定版本的三维场景](https://github.com/makerjackie/riyuebei-engine-lab/releases/tag/stage-v1)，然后在 `stage/` 生成九条逐帧轨道。工作目录建议预留 600 MB，不包含编辑器和它们的缓存。

```sh
python tools/prepare.py
python tools/prepare.py --check
```

已经下载过压缩包的用户可用 `python tools/prepare.py --archive /path/to/stage-v1.tar.xz` 离线安装。校验如发现本地编辑过的素材，先另存再决定是否用 `--repair` 恢复。若需要保留自己改过的相机数据，也请在运行安装脚本前另存 `shots.json`。

共用资产包从 235.50 MB 压到 78.65 MB，解压后逐文件比对 SHA-256。包括 734 个网格批次、2,724,894 个三角形、51 张表面纹理和 5 张天空 HDR。日贝最高 90 m，月贝 60 m。还原以外观与摄影为目标，包含静止的游客、船舶和部分艺术调整。数据不含私有游戏剧情、控制器、声音或商业引擎。

[场景交换约定](docs/contract.md) · [镜头生成器](tools/shots.py) · [可选的原始数据加工步骤](docs/dressing.md)。额外安装 NumPy 后可以执行 `python tools/verify_stage.py` 检查几何和轨道。`python tools/test_prepare.py` 用离线小样验证安装与错误恢复。

## 选一个版本，复拍同一帧

下面四个工程互相独立，都从上一步的 `stage/` 读模型或生成对应引擎的资产。点开各自的说明获取启动、漫游和拍摄命令。第一张建议看 `bay` 第 150 帧，拍摄区间为 `[150, 151)`。

| 入口 | 本次配置 | 适合做什么 | 这里的额外工作 |
| --- | --- | --- | --- |
| [Three.js](three/README.md) | r188 · WebGL 2 | 直接在网页里看展、漫游 | 自写倒影与多重采样，处理浏览器差异 |
| [Godot](godot/README.md) | 4.8 · Forward+ | 用脚本快速做小型交互原型 | 调整反射探针的位置和更新策略 |
| [Unity](unity/README.md) | 6.3 LTS · URP 17.3 | 复用 C# 工具，组织多平台项目 | 维护双相机顺序和不同分辨率的渲染目标 |
| [Unreal Engine](unreal/README.md) | 5.9 · DX12 · 软件 Lumen | 写实桌面场景与动态光照 | 首次编译、生成资产与管理图形预算 |

[看图和技术取舍](docs/comparison.md)列出值得暂停的机位。正式对比采用固定时间步逐帧导出。渲染器、内部采样率、反射分辨率、光照和曝光各有调整，未统一渲染成本。画面中能看到的差异与本次实现有关。仅在 Windows 桌面环境中录制。

## 一次复拍多个版本

准备好各自的运行环境后，执行下方命令。第一行复拍同一帧，第二行仅列出全部 36 个采集任务。

```sh
python tools/shoot.py --engine all --shot bay --frame 150 --output renders/one
python tools/shoot.py --engine all --shot all --full --dry-run
```

[原帧与构图验证](docs/validation.md)包含 8,400 帧的检查摘要、162 次同机位对照和单帧复拍差异。[影片与对照页制作步骤](edit/README.md)说明如何从 PNG 生成无损卷、双路对照片段、横版剪辑与封面。可单独运行 `python tools/test_shoot.py` 检查采集计划，安装剪辑依赖并准备场景后用 `python edit/test_cut.py` 检查时间表。

## 检查导出

把同一引擎、同一机位的帧放在 `renders/<engine>/<shot>/00000.png` 这样的路径。新建 `jobs.json` 如下。下例只检查两张照片，改为 `"first":0,"end":300` 可检查整段运动。

```json
[
  {"engine":"three","shot":"bay","first":150,"end":151},
  {"engine":"unreal","shot":"bay","first":150,"end":151}
]
```

```sh
python -m pip install numpy opencv-python-headless
python tools/check_frames.py renders --list jobs.json --report audit.json --align
```

[检查器](tools/check_frames.py)核对缺帧、尺寸、明暗异常、重复帧和镜头跳变。对齐检查仅估计平移，置信度低的配对会标为 unknown。反光或曝光不同都可能影响图像估计，需要结合原帧复核。

## 来源与许可

原创程序代码采用 [MIT](LICENSE)。场景数据、天空、引擎和其他第三方资源分别遵循[各自的许可](docs/credits.md)。仓库不包含商业引擎、Fab 资源或完整私有游戏。
