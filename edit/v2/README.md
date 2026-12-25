# 从四端原帧制作第三版

目录保留 `v2` 以便沿用制片工具。三版全片 30 fps、2,786 帧、92.87 秒，四格按 Three.js、Unity、UE5、Godot 排列，左上起逐行读取。[剪辑表](cut.json)记录源轨、入点、布局和放大位置。

## 三个工作副本

在三版仓库根目录运行下列命令。请分开使用编辑器缓存和生成的资源。

```sh
git worktree add --detach ../riyuebei-base 284077884180c5d5fb4a2cce7536f3dedc95017e
git worktree add --detach ../riyuebei-previous b56d7b1e1df3fee9a65de0a32d47ba3937350005
```

在各个目录分别执行 `python tools/prepare.py` 与 `python tools/prepare.py --check`。可传 `--archive` 复用同一份本地场景压缩包。按各自目录下的 [Three.js](../../three/README.md)、[Unity](../../unity/README.md)、[UE5](../../unreal/README.md)、[Godot](../../godot/README.md) 说明安装依赖、编译并生成资源。相机表 SHA-256 应同为 `e76329944dde7fbc162bfe2a527a29bb02e6201ce2d829f3678b93ef3824fc16`。

下面是每个工作副本生成六条轨道的示例。Windows 复拍前设置对应引擎的环境变量，使用硬件加速。采集需要空目录，可先加 `--dry-run` 查看计划。检查需 NumPy 和 OpenCV，压卷需 FFmpeg 和 ffprobe，包含 libx264rgb 和 libx264。

```sh
python tools/shoot.py --engine all --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza --full --angle vulkan --shared-host --output renders/roll
python tools/check_frames.py renders/roll --list renders/roll/jobs.json --align --report renders/audit.json
python tools/encode.py pack renders/roll renders/master --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza
```

每端六条共 1,470 帧，按 `renders/rolls/版本/引擎/镜头.mkv` 组织无损 RGB 原卷。每条从零开始。下列流程均在当前版本运行。

| 目录 | 所用内容 |
|---|---|
| `base` | 首版四端，影片使用 skyline，网页使用六条。 |
| `previous` | 二版 `unreal/coast.mkv`，用于近岸划线。 |
| `native` | 三版 UE5 六条，以及二版 Three.js、Unity、Godot 各六条。三版只重录 UE5，可直接复用其他原卷。[网页压缩](../../docs/web-delivery.md)独立验证。 |

## 同步页面

制作时使用 Python 3、NumPy 2.5.5、OpenCV 5.1.0、Pillow 13.0.0、FFmpeg 9.0.2。字体需要自备有使用权的简体中文可变字重字体，以下示例放在 `local/SC.ttf`。剪辑和网页查看器分开使用也可以。

```sh
python -m pip install numpy opencv-python-headless Pillow
python -c "import shutil; shutil.copytree('web/v2','renders/review',ignore=shutil.ignore_patterns('media','data.json','*.test.mjs','README.md'))"
python edit/v2/atlas.py renders/rolls/base renders/review/media/base
python edit/v2/atlas.py renders/rolls/native renders/review/media/native
python edit/v2/check_media.py renders/review base --rolls renders/rolls
python edit/v2/check_media.py renders/review native --rolls renders/rolls
python edit/v2/review.py web/v2/data.json renders/review
```

运行 `python edit/v2/test_edit.py` 可离线核对两组划线的时长、源轨帧区间、四格顺序、画面裁切范围和影片与页面的实测数字。每条拼图动片先核对四个输入的尺寸、包数和全部时间戳。按帧号合并 RGB 图像后统一编码，四格共用同一个播放器时钟。2560 × 1440 的拼图中每格是独立的 1280 × 720 输出。WebP 静帧直接取自无损输入的中点。验收脚本另将首、中、尾四格及静帧与各自原卷对照，允许色彩转换和编码误差。

## 剪辑、封面和有声审核

用相同的取景框放大四个象限，同一源帧逐行读取。两次天际线划线分别从第 63 帧开始。UE5 的前后划线从二版与三版贴海轨道的第 4 帧开始。正片没有补帧或按单个引擎再调色。要迭代剪辑，请先检查 `cut.json` 里的每段时长是否能由源轨完整覆盖。

```sh
# 仅版式检查另需二版贴海四宫格。影片实际编码直接读取两版原卷。
python -c "from pathlib import Path; import shutil; d=Path('renders/review/media/previous'); d.mkdir(parents=True, exist_ok=True); shutil.copyfile('../riyuebei-previous/web/v2/media/native/coast.webp',d/'coast.webp')"
python edit/v2/film.py --boards renders/review/media --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --output renders/boards
python edit/v2/covers.py --media renders/review/media/native --font local/SC.ttf --out renders/review
```

`--boards` 仅供检查版式。正式视频使用 `--rolls`。本仓库提供[旁白文本、入点和语速](voice.json)、[表格](tables.json)和[发布文案草案](press.json)，不分发音乐、录音、字体、引擎程序或成片。可提供自己有权使用的 48 kHz 立体声底轨（至少 92.87 秒）和 13 个按序命名的语音文件（FFmpeg 可读的 `1.dat` 至 `13.dat`）。三版使用即梦 Seed TTS 3.0「知性熟女」。`--original-takes` 仅用于原录音，换录音后请核对停顿与字幕。

```sh
python edit/v2/mix.py local/bed.wav local/voice renders/zh.wav
python edit/v2/film.py --rolls renders/rolls --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --mix renders/zh.wav --output renders/review/film.mp4
python -c "import shutil; shutil.copyfile('renders/zh.vtt','renders/review/zh.vtt')"
python edit/v2/check_media.py renders/review film
python edit/v2/atlas.py renders/rolls renders/review --ocean
python edit/v2/check_media.py renders/review ocean --rolls renders/rolls
python edit/v2/review.py web/v2/data.json renders/review --film
```

「UE5 换海」使用二版与三版的完整贴海逆光原轨，从第 0 帧播放至第 269 帧。上面的两条 `ocean` 命令生成并核验左右并排的 `renders/review/ocean.mp4`。如无需此项可跳过这两条命令。仅当指定 `--film` 且该文件存在时，审核清单才会加入换海对照。

`mix.py` 同时写出与混音同名的 VTT。没有声音素材时可跳过混音并去掉 `--mix` 生成静音版，静音版不能通过有声验收。审核时只需对外提供页面、清单、MP4、VTT、封面和拼图资源，保留音频原件在非服务目录。请用支持字节范围请求的本地静态服务器打开审核目录。发布衍生内容前核对[署名和许可](../../docs/credits.md)。
