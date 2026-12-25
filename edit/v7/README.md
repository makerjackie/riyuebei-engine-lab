# 第七版剪辑 · 117.9 秒四路实机对照

[剪辑表](plan.json)保留 16 个场景、14 个单路放大时段和 53 条字幕的时间点。输出 1280 × 720，30 fps，共 3,537 帧。前 80.4 秒在同一机位对照四路画面，后半段给出按项目选工具的个人建议。公开版重新写了示例字幕，默认静音。原旁白录音、成片和字体均不随代码分发。

## 准备六段片源

以下命令在仓库根目录运行。需要 Python 3.10 或以上、带 libx264 的 FFmpeg、ffprobe 和可显示简体中文的字体。示例将自备字体放在 `local/SC.ttf`，支持静态字重和可变字重。

```sh
python -m pip install numpy opencv-python-headless 'Pillow>=10.1'
python edit/v7/test_edit.py
```

[四版拍摄与拼图步骤](../v2/README.md)中的 `native` 六路机位可直接使用。已有对应四端无损原卷时，只需生成优化版拼图。

```sh
python edit/v2/atlas.py renders/rolls/native renders/review/media/native --height 1080
python edit/v2/check_media.py renders/review native --rolls renders/rolls --height 1080
```

也可取用[公开对照页](https://riyuebei.makerjackie.com/)上的六段无声拼图。以下命令适用于 Bash 或 Zsh，请使用新目录。

```sh
mkdir -p renders/public
for shot in skyline bay dusk plaza sail coast; do
  curl -fL "https://riyuebei.makerjackie.com/media/native/$shot.mp4" -o "renders/public/$shot.mp4" || break
done
```

每段 2560 × 1440，左上 Three.js，右上 Unity，左下 UE5，右下 Godot。剪辑前检查分辨率、帧率和帧数。四格共用同一张解码帧。为配合剪辑节奏，每段按进度统一选帧，允许重复或跳过原帧。第 4 段只取白昼远景的前 48%。片中运动速度不能用于比较游戏性能。

## 先看分镜，再导出影片

以下示例使用下载的拼图。自行拍摄时，将 `--media` 改成 `renders/review/media/native`。请为每次导出指定新文件名。

```sh
python edit/v7/story.py --media renders/public --font local/SC.ttf --board --output renders/v7/board.jpg
python edit/v7/story.py --media renders/public --font local/SC.ttf --output renders/v7/silent.mp4
```

网页交互、手机跑酷和[像素横版](pixel.py)是后期绘制的应用示意。UE5 写实漫游来自海湾和夜景实机片段。四格对比段使用固定顺序，统一缩放和裁切。字幕占画面底部 68 像素，默认字号 44 像素，超宽时自动缩小。

## 换字幕和录音

先复制 `plan.json` 到本地，再改 `captions` 中的示例文字。每行包含起点秒数和字幕，空字符串表示暂时清屏。默认直接在画面上绘制字幕。使用外部字幕时，给 `story.py` 添加 `--no-burn`，避免两层文字重叠。

```sh
mkdir -p local
cp edit/v7/plan.json local/v7.json
python edit/v7/voice.py --plan local/v7.json --output renders/v7/subtitles
```

`voice.py` 输出 SRT 和 WebVTT。提供四段自有录音时，还会生成 48 kHz 单声道 WAV。默认起点是 0、24.9、51.3、80.6 秒，每段须在下一起点前结束，末段最晚在 117.9 秒结束。可在 `starts` 调整。程序检查电平与时长，对长停顿降噪，超出时段会报错。

```sh
python edit/v7/measure.py local/intro.wav local/day.wav local/bay.wav local/choice.wav
python edit/v7/voice.py --plan local/v7.json --output renders/v7/voice --clips local/intro.wav local/day.wav local/bay.wav local/choice.wav
python edit/v7/story.py --plan local/v7.json --media renders/public --font local/SC.ttf --audio renders/v7/voice/speech.wav --output renders/v7/narrated.mp4
```

也可直接给 `--audio` 指定本地成品混音。默认补静音或裁切到片长，再编码为 AAC。已有时长相符的 AAC 音轨时，添加 `--copy-audio` 可以直接封装。若使用 AI 旁白，添加 `--ai-voice` 在片尾标注。整个剪辑流程不调用配音服务。

[原创代码 MIT](../../LICENSE) · [画面、地图、地形与建筑署名](../../docs/credits.md)。改编请保留片尾地图和数据来源署名，字体与声音请使用有权使用的素材。
