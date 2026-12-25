# 从四端原帧制作第四版

目录沿用 `v2`。四版成片为 1920×1080、30 fps、2,786 帧，共 92.87 秒。[剪辑表](cut.json)沿用原有入点、布局和放大中心。四格从左上起逐行是 Three.js、Unity、UE5、Godot。UE5 划线两边均使用引擎自带的 Water，左侧为三版设置，右侧为四版调校。

## 准备原卷

共享场景按[仓库说明](../../README.md)准备。保留原始 `stage/shots.json` 的 1280×720、30 fps 参数与相机轨迹，SHA-256 应为 `e76329944dde7fbc162bfe2a527a29bb02e6201ce2d829f3678b93ef3824fc16`。导出尺寸来自拍摄参数。按 [Three.js](../../three/README.md)、[Unity](../../unity/README.md)、[UE5](../../unreal/README.md) 和 [Godot](../../godot/README.md) 的说明安装依赖、编译和生成资源。

以下命令在仓库根目录执行。使用 Python 3.10 或更新版，以及带 libx264rgb、libx264 的 FFmpeg 和 ffprobe。Windows 复拍需设置引擎环境变量，启用硬件加速。采用空采集目录，可先为拍摄命令加 `--dry-run` 查看计划。

```sh
python -m pip install numpy opencv-python-headless Pillow
python tools/shoot.py --engine all --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza --full --height 1080 --angle vulkan --shared-host --output renders/roll
python tools/check_frames.py renders/roll --list renders/roll/jobs.json --height 1080 --align --report renders/audit.json
python tools/encode.py pack renders/roll renders/rolls/native --height 1080 --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza
python tools/shoot.py --engine unreal --shot coast --preset v3 --height 1080 --full --shared-host --output renders/previous
python tools/check_frames.py renders/previous --list renders/previous/jobs.json --height 1080 --report renders/previous-audit.json
python tools/encode.py pack renders/previous renders/rolls/previous --height 1080 --engine unreal --shot coast
```

无损 RGB 原卷存放在 `renders/rolls/版本/引擎/镜头.mkv`，每条从第 0 帧开始。

| 目录 | 来源与用途 |
|---|---|
| `base` | 首版 1280×720。影片只用四路 `skyline`，完整互动页面另需其余五条。 |
| `previous` | 以三版 UE5 参数复拍 1920×1080 的 `unreal/coast.mkv`，使用当前工程的 `--preset v3`。 |
| `native` | 四版四端各六条 1920×1080 轨道，每端 1,470 帧。UE5 使用四版默认设置。 |

如需从头生成首版，在独立工作副本运行原版的拍摄和压卷命令，使用同一份场景和相机表，省略 `--height`。将首版压卷输出目录设为当前工程的 `renders/rolls/base`。保留各自的引擎缓存和构建目录。

```sh
git worktree add --detach ../riyuebei-base 284077884180c5d5fb4a2cce7536f3dedc95017e
```

## 同步页面

```sh
python edit/v2/test_edit.py
python -c "import shutil; shutil.copytree('web/v2','renders/review',ignore=shutil.ignore_patterns('media','data.json','*.test.mjs','README.md'))"
python edit/v2/atlas.py renders/rolls/base renders/review/media/base
python edit/v2/atlas.py renders/rolls/native renders/review/media/native --height 1080
python edit/v2/atlas.py renders/rolls renders/review --ocean --height 1080
python edit/v2/check_media.py renders/review base --rolls renders/rolls
python edit/v2/check_media.py renders/review native --rolls renders/rolls --height 1080
python edit/v2/check_media.py renders/review ocean --rolls renders/rolls --height 1080
python edit/v2/review.py web/v2/data.json renders/review
```

`atlas.py` 的 `--height` 指原卷高度。可加 `--shot bay` 等参数单独重做一条四格轨道。脚本先检查输入尺寸、包数和逐帧时间戳，再按帧号拼接。每个 1080p 画面先单独用 Lanczos 缩至 1280×720，合并 RGB 后统一转 BT.709 并编码。四格同步动片为 2560×1440，`ocean.mp4` 为 2560×720，含海面轨道第 0 至 269 帧。四格 WebP 从原卷中点提取。

网页 MP4 使用 x264 CRF 16、最大码率 15,500 kbit/s、缓冲 21,000 kbit 和 faststart。脚本在替换文件前确认单件小于 24 MiB。验收时用独立的面积重采样核对原卷，四格检查首、中、尾帧及静帧，海面对照逐帧检查两侧。容许缩放、色彩转换和编码产生小幅误差。

## 影片、封面与声音

字体需自备有使用权的简体中文可变字重字体，示例放在 `local/SC.ttf`。可先使用三版网页的 `coast.webp` 作左侧排版参考。下面的 `--boards` 只生成排版样张，正式剪辑直接读取各版无损原卷。

```sh
python -c "from pathlib import Path; import subprocess; p=Path('renders/review/media/previous/coast.webp'); p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(subprocess.check_output(['git','show','16c2dcf0ff0b734dca84da3a57ffe835ba636655:web/v2/media/native/coast.webp']))"
python edit/v2/film.py --boards renders/review/media --height 1080 --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --output renders/boards
python edit/v2/covers.py --media renders/review/media/native --font local/SC.ttf --out renders/review
```

仓库提供[旁白文本、入点和语速](voice.json)、[表格](tables.json)与[文案草案](press.json)。制作有声版时，自备有权使用的 48 kHz 立体声底轨（至少 92.87 秒）和 13 个按序命名的语音文件（FFmpeg 可读的 `1.dat` 至 `13.dat`）。`--original-takes` 只适合原录音，替换语音后请重新核对停顿和字幕。无声音素材可跳过混音并省略 `--mix`，静音版无法通过有声验收。

```sh
python edit/v2/mix.py local/bed.wav local/voice renders/zh.wav
python edit/v2/film.py --rolls renders/rolls --height 1080 --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --mix renders/zh.wav --output renders/review/film.mp4
python -c "import shutil; shutil.copyfile('renders/zh.vtt','renders/review/zh.vtt')"
python edit/v2/check_media.py renders/review film --height 1080
python edit/v2/review.py web/v2/data.json renders/review --film
```

`film.py` 默认 720p，选择 `--height 1080` 后只允许首版使用 720p 原卷。四格各为 960×540，按同一源帧、裁切中心和倍率取景。两次天际线划线都从第 63 帧开始，海面划线从第 4 帧开始。全幅划线直接使用两路原始 1080p 像素。文字按成片尺寸绘制。默认最多四个线程并行解码、处理画面，繁忙时可设 `--workers 2`。x264 另使用四个编码线程。

成片保存在独立的审核目录，网页单件 24 MiB 限制只用于四格及海面对照片段。使用支持字节范围请求的本地静态服务器审核，音频原件和拍摄中间文件留在非服务目录。公开分享前请核对[署名和许可](../../docs/credits.md)。

`press.json` 是三套封面与文案的示例。可另外准备同结构的私有草稿，再给本地审核命令添加 `--film --press local/copy.json`。网站打包时不读取私有草稿。
