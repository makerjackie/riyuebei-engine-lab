# 从一张机位图到 86 秒对比片

> 以下保留[首版工程](https://github.com/makerjackie/riyuebei-engine-lab/tree/284077884180c5d5fb4a2cce7536f3dedc95017e)的记录。当前版本请看[二版说明](v2/README.md)。

本文所有命令从仓库根目录运行。先按[总览](../README.md)准备共用场景，按照各自的说明完成 [Three.js](../three/README.md)、[Godot](../godot/README.md)、[Unity](../unity/README.md) 和 [Unreal Engine](../unreal/README.md) 的安装、构建与资源烘焙。可以只运行一种。如只想浏览四个版本的中间帧，直接看本文最后一节。

## 1. 先复拍一帧

```sh
python tools/shoot.py --engine three --shot bay --frame 150 --output renders/one
python tools/shoot.py --engine all --shot all --full --output renders/roll --dry-run
```

第一行只拍珠海大剧院落日机位的第 150 帧。第二行列出四组命令，共 36 次采集、8,400 张 PNG，不创建目录。省略 `--frame` 和 `--full` 时只拍镜头中点。可以重复传入 `--shot` 或 `--engine`。每条轨道从零开始编号，结束帧不含在内。

本次使用 64 位 Windows、PowerShell 7、Python 3.12。确保 `node` 和 `pwsh` 在 PATH 中。Godot 可用 `--godot` 指定可执行文件，UE 可用 `--ue` 指定安装目录，或者分别设置 `GODOT_BIN` 和 `UE_ROOT`。如同时打开了其他 UE 工程，可以在本次采集加 `--shared-host`。支持 Vulkan 的 Windows 主机可额外使用 `--angle vulkan` 切换 Three.js 采集进程使用的 ANGLE 后端。本次录制使用了该选项。

## 2. 导出和检查原帧

```sh
python -m pip install numpy opencv-python-headless pillow
python tools/shoot.py --engine all --shot all --full --output renders/roll --angle vulkan
python tools/check_frames.py renders/roll --list renders/roll/jobs.json --report renders/audit.json --align
```

采集依次执行。每次运行会生成一份 `jobs.json`，日志在各镜头子目录。默认拒绝覆盖已有批次，重拍时建议使用新目录。`--replace` 允许替换清单与指定帧，目录中其他旧文件仍然存在。检查器使用 OpenCV 逐帧解码，统计异常帧、跳变以及同机位的图像配准结果。雾、天空和反射会干扰配准，低置信度时请结合原图与引擎日志判断。

## 3. 准备剪辑素材

安装提供 libx264、libx264rgb 的 FFmpeg 和 ffprobe。导出 WebP 还需 `cwebp` 或 FFmpeg 的 libwebp 编码器。导出全套 PNG 和无损卷时，建议额外预留 25 GB，不含引擎、工程、烘焙和着色器缓存。

```sh
python tools/encode.py pack renders/roll reels
python tools/encode.py posters reels web/posters --packed
python tools/encode.py motion reels web/motion --packed
```

每条轨道生成一个 RGB 无损 MKV，剪辑从无损卷取帧。后两行分别输出轨道中点 WebP 与可拖动的 H.264 短视频。若只需要网页，可以跳过第一行，在后两行中改用 `renders/roll` 并去掉 `--packed`。同名 WebP 为仓库中已有的对照画面，想保留原图可改用新目录。`--skip` 只检查已有输出的格式与帧数，改动镜头或着色器后应重新导出。

## 4. 复刻剪辑和封面

字体用 [Noto Sans SC 可变 TTF](https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf)，遵循 [SIL OFL](https://github.com/google/fonts/blob/main/ofl/notosanssc/OFL.txt)。将字体保存为 `local/SC.ttf`。本次所用文件 SHA-256 为 `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`。上游字体更新后字宽可能改变，建议先看排版校样。

```sh
python edit/film.py --font local/SC.ttf --boards renders/layout
python edit/film.py --font local/SC.ttf --rolls reels --output renders/film.mp4
python edit/covers.py --font local/SC.ttf --images web/posters --out renders/covers
```

- [剪辑表](cut.json)记录源轨、入点和每次切换的绝对帧号。成片为 1280 × 720、30 fps、2,570 帧，约 85.67 秒。每个画面直接读取对应的引擎输出，不补帧、不对单版二次调色。
- 盲猜和四格画面将四份原图等比缩小，保留中间字幕条所需的上下裁切。滑动对照在相同像素坐标上换边。单镜头使用完整画幅。
- `--boards` 只用中点静帧生成排版校样。正式编码直接从卷中取帧。成片默认静音，可另加 `--mix local/stereo.wav` 指定有权使用且时长足够的立体声混音。仓库不分发音乐和声音素材。
- 封面工具输出两种横版、一张 4∶3 与两张竖版。使用公开引擎截图时请保留[场景数据署名](../docs/credits.md)。

## 5. 在浏览器里对照

```sh
python -m http.server 8808 --bind 127.0.0.1 --directory web
```

在浏览器打开 [本机对照页](http://127.0.0.1:8808/)。默认用 36 张中点静帧，支持分界拖动、换边、四屏盲猜和引擎选型表。按数字 1 至 9 切镜头，X 换边，F 放大，Esc 退出放大。无需运行引擎。

若已生成完整的 `web/motion`，将 [edition.json](../web/edition.json) 中的 `motion` 改为 `true` 即可启用同步播放。动态版适合用支持 HTTP Range 的本地静态服务器，拖动时会快很多。浏览器解码或网速跟不上时可以暂停，逐帧比对。在没有双路硬件解码的设备上，优先保留静帧模式。
