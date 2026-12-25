# 从四端原帧制作第二版

四个象限按 Three.js、Unity、UE5、Godot 排列，左上起逐行读取。整片 30 fps、2,570 帧，时长 85.67 秒。首版原始帧作基线，二版重新采集。每个在剪辑中出现的画面都可以在[剪辑表](cut.json)查到源轨、入点、布局和放大位置。

## 两个工作副本

基线使用 [2840778](https://github.com/makerjackie/riyuebei-engine-lab/tree/284077884180c5d5fb4a2cce7536f3dedc95017e)。二版的四端渲染代码见 [1d3041d](https://github.com/makerjackie/riyuebei-engine-lab/tree/1d3041d)。在二版仓库根目录运行下列命令，给首版创建独立的目录。也可以自行克隆到两个不同目录。

```sh
git worktree add --detach ../riyuebei-base 284077884180c5d5fb4a2cce7536f3dedc95017e
```

分别在两边执行 `python tools/prepare.py` 与 `python tools/prepare.py --check`。可传 `--archive` 复用同一份本地场景压缩包。不要跨版本共用编辑器缓存与导入结果。按各自目录下的 [Three.js](../../three/README.md)、[Unity](../../unity/README.md)、[UE5](../../unreal/README.md)、[Godot](../../godot/README.md) 说明安装依赖、编译并生成资源。两边的相机表 SHA-256 应同为 `e76329944dde7fbc162bfe2a527a29bb02e6201ce2d829f3678b93ef3824fc16`。

在两个工作副本根目录分别执行同一组命令。Windows 复拍前设置对应引擎的环境变量，使用带硬件加速的显卡。下面的全段采集要在空目录执行，可先加 `--dry-run` 查看计划。原帧检查需 NumPy 和 OpenCV，压卷需可执行的 FFmpeg 和 ffprobe，包含 libx264rgb 和 libx264。

```sh
python tools/shoot.py --engine all --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza --full --angle vulkan --shared-host --output renders/roll
python tools/check_frames.py renders/roll --list renders/roll/jobs.json --align --report renders/audit.json
python tools/encode.py pack renders/roll renders/master --shot bay --shot skyline --shot dusk --shot coast --shot sail --shot plaza
```

每版六个镜头，每端 1,470 帧。将首版和二版 `renders/master` 分别作为二版工作区的 `renders/rolls/base` 和 `renders/rolls/native`。可用目录链接。每个目录下应有四个引擎的子目录，每个子目录下有六个按轨道命名的 RGB 无损 MKV。之后的命令都在二版仓库根目录执行。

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

运行 `python edit/v2/test_edit.py` 可离线核对两组划线的时长、源轨帧区间、四格顺序、画面裁切范围和两处实测表。每条拼图动片先核对四个输入的尺寸、包数和全部时间戳。按帧号合并 RGB 图像后统一编码，四格共用同一个播放器时钟。2560 × 1440 的拼图中每格是独立的 1280 × 720 输出。WebP 静帧直接取自无损输入的中点。验收脚本另将首、中、尾四格及静帧与各自原卷对照，允许色彩转换和编码误差。

## 剪辑、封面和有声审核

用相同的取景框放大四个象限，同一源帧逐行读取。两次天际线划线分别从第 63 帧开始。UE5 的前后划线从首版与二版海湾轨道的第 6 帧开始。正片没有补帧或按单个引擎再调色。要迭代剪辑，请先检查 `cut.json` 里的每段时长是否能由源轨完整覆盖。

```sh
python edit/v2/film.py --boards renders/review/media --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --output renders/boards
python edit/v2/covers.py --media renders/review/media/native --font local/SC.ttf --out renders/review
```

`--boards` 仅供检查版式。正式视频使用 `--rolls`。本仓库提供[旁白文本、入点和语速](voice.json)、[表格](tables.json)和[发布文案草案](press.json)，不分发音乐、录音、字体、引擎程序或成片。可提供自己有权使用的立体声底轨和 12 个按序命名的语音文件（FFmpeg 可读的 `1.dat` 至 `12.dat`）。二版使用即梦 Seed TTS 3.0「知性熟女」。`--original-takes` 仅用于原录音，换录音后请核对停顿与字幕。

```sh
python edit/v2/mix.py local/bed.wav local/voice renders/zh.wav
python edit/v2/film.py --rolls renders/rolls --tracks stage/shots.json --font local/SC.ttf --tables edit/v2/tables.json --mix renders/zh.wav --output renders/review/film.mp4
python -c "import shutil; shutil.copyfile('renders/zh.vtt','renders/review/zh.vtt')"
python edit/v2/check_media.py renders/review film
python edit/v2/review.py web/v2/data.json renders/review --film
```

`mix.py` 同时写出与混音同名的 VTT。没有声音素材时可跳过混音并去掉 `--mix` 生成静音版，静音版不能通过有声验收。审核时只需对外提供页面、清单、MP4、VTT、封面和拼图资源，保留音频原件在非服务目录。请用支持字节范围请求的本地静态服务器打开审核目录。发布衍生内容前核对[署名和许可](../../docs/credits.md)。
