# 一座剧院，四种引擎

[打开四路实机对比](https://riyuebei.makerjackie.com/) · [拖动 UE5 海面分界线](https://riyuebei.makerjackie.com/#ocean) · [复制复现提示词](https://riyuebei.makerjackie.com/#prompts) · [查看测试参数](https://riyuebei.makerjackie.com/#capture)

**把珠海日月贝交给四个实时渲染器。** 用一台相机从野狸岛的广场走向海面，观察白昼、斜阳与亮灯后的双贝。

> 请在真实三维空间中，写实地还原珠海大剧院「日月贝」。尽可能还原双贝的尺度、辐射状穿孔铝板、玻璃门厅、临海广场、海面反射、远山和城市天际线。白天要能看清构造，日落要有空气透视，入夜要保留照明层次。支持自由移动和逐帧复拍。

四个实现共用一份米制几何、一组环境图、相同的摄影机路径和太阳方向。每个引擎独立处理水面、材质、阴影、反射、抗锯齿和色调映射。这样能对齐构图并查看具体差异。结果只代表本次代码和设置，不能据此给引擎的画质上限或性能排名。

[![落日海湾，四端同帧对照](web/v2/media/native/bay.webp)](web/v2/media/native/bay.webp)

**上排 Three.js、Unity，下排 UE5、Godot。** 第四版 `bay` 第 150 帧。点击图片放大，先看渔船之间的反光，再看剧院背光面的接缝。画面 © MakerJackie，地图 © OpenStreetMap contributors、OpenMapTiles，经 OpenFreeMap，含 CMAB v7 等[数据与改编](docs/credits.md)。

## 不装引擎也能看

下载代码，在仓库根目录运行以下命令，打开 [第四版四屏对照](http://127.0.0.1:8808/v2/)。六个机位都有两版截图，双击水面或桥墩，四格会一起放大到相同区域。也可自选两端拖动分界线，按 B 隐藏名称，按 F 全屏。

```sh
python -m http.server 8808 --bind 127.0.0.1 --directory web
```

[四版海面排障](docs/v4.md)包含 19 次同机位试验的读数、单变量对照图和重拍方法。在线版可逐帧播放，仓库离线页仅含中点静帧。

[复做第七版 720p 对比片](edit/v7/README.md)可直接使用公开的六段四屏动片。剪辑表保留 117.9 秒的镜头节奏、单路放大和字幕时间点，附示例字幕，可换成自己的录音。

[三版实测](docs/v3.md)列出 UE 海洋插件、打包前后差异和[网页版首次加载](docs/web-delivery.md)。[二版记录](docs/v2.md)保留前两版的投入、工具下载量和使用建议。[从原帧制作动片](edit/v2/README.md)说明如何给本地页面加入可拖动的同步视频、完整影片、字幕和封面。仓库内提供静态对照页、复拍工具和剪辑脚本。

**历史版本。** [三版原生海洋](https://github.com/makerjackie/riyuebei-engine-lab/tree/16c2dcf)保留旧材质设置。 [二版完整工程和原始水面](https://github.com/makerjackie/riyuebei-engine-lab/tree/b56d7b1)保留在 Git 历史中。 [首版网页](http://127.0.0.1:8808/)保留九个机位的 36 张图，按首版自己的顺序显示。[首版完整代码](https://github.com/makerjackie/riyuebei-engine-lab/tree/284077884180c5d5fb4a2cce7536f3dedc95017e)和公共场景 `stage-v1` 均可单独取用。三版共享定稿场景。首版各端调校时长未知，二版每端做了两轮调整，并给 UE5 补做远景和材质细节。三版只重录 UE5，其余三端复用二版无损原卷。Three.js 另做无损传输优化，逐项核对解码结果。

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

[二版对照说明](docs/v2.md)列出值得暂停的机位。Three.js 是三维渲染库，另外三款为游戏引擎。正式对比采用固定时间步逐帧导出。渲染器、内部采样率、反射分辨率、光照和曝光各有调整，未统一渲染成本。画面中能看到的差异与本次实现有关。仅在 Windows 桌面环境中录制。

## 一次复拍多个版本

准备好各自的运行环境后，执行下方命令。第一行复拍同一帧，第二行仅列出全部 36 个采集任务。

```sh
python tools/shoot.py --engine all --shot bay --frame 150 --height 1080 --angle vulkan --output renders/one
python tools/shoot.py --engine all --shot all --full --dry-run
```

[首版验证](docs/validation.md)包含 8,400 帧的检查摘要与 162 次对照。二版新增 5,880 帧，三版 UE5 另录 1,470 帧。四版六个机位每端 1,470 帧，另用三版参数复拍 270 帧 1080p 海面。详见[二版实测](docs/v2.md)与[重拍步骤](edit/v2/README.md)。用 `python tools/test_shoot.py` 检查采集计划，`node --test web/v2/atlas.test.mjs` 核对网页时钟、取景与静帧。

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

## 构建可拖动的同步页面

先按[剪辑与合成步骤](edit/v2/README.md)生成两组各六条四屏动片、海面划线和中点静帧。以下命令在新目录中组装公开站点。所有访问端仅需浏览器，无需安装游戏引擎。

```sh
python tools/build_site.py renders/review artifacts/site
python -m http.server 8808 --bind 127.0.0.1 --directory artifacts/site
```

[站点打包器](tools/build_site.py)只取所需的静态界面、数据、12 张 WebP 和 13 支无声 MP4。影片、音轨、字幕、封面和发布文案不随站点部署。部署到自己的域名时更换 [Wrangler 配置](wrangler.jsonc)中的应用名和域名。参考[页面数据约定](web/v2/README.md)。

## 来源与许可

原创程序代码采用 [MIT](LICENSE)。场景数据、天空、引擎和其他第三方资源分别遵循[各自的许可](docs/credits.md)。仓库不包含商业引擎、Fab 资源或完整私有游戏。
