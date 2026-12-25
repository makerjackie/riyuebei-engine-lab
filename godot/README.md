# Godot 版 · 珠海日月贝

用 [Godot 4.8-stable 标准版](https://godotengine.org/download/archive/4.8-stable/)打开共享场景。代码使用 GDScript 和 Godot 着色语言。对照帧使用 Forward+ 与 Vulkan，运行时直接读取公共模型，首次启动无需打开编辑器或安装插件。

## 本地复拍

先按[仓库说明](../README.md)准备 `stage/`，包括 `scene.json`、解压后的 `scene.bin`、`shots.json`、贴图和 Radiance HDR 天空。以下 PowerShell 示例从仓库根目录执行。请将第一行改为解压后控制台版的路径。

```powershell
$godot = "C:\tools\Godot_v4.8-stable_win64_console.exe"
$lab = (Get-Location).Path
$engine = @("--path", "$lab/godot", "--rendering-method", "forward_plus",
            "--rendering-driver", "vulkan", "--audio-driver", "Dummy")

# 只做几何、参数和轨道校验。省略 -- 及后面的参数即可在缺少场景时自测。
& $godot --path "$lab/godot" --headless --script res://verify.gd -- --stage "$lab/stage" --shot bay --first 150 --end 151
if ($LASTEXITCODE -ne 0) { throw "Godot verification failed" }

# 从共享相机位置开始，进入自由预览。
& $godot @engine -- --stage "$lab/stage" --shot bay --first 150

# 只拍第 150 帧，得到 renders/godot/bay/00150.png。
& $godot @engine --disable-vsync --fixed-fps 30 -- --stage "$lab/stage" --shot bay --first 150 --end 151 --out "$lab/renders/godot/bay"
if ($LASTEXITCODE -ne 0) { throw "Godot capture failed" }

# 共享相机与时间保持不变，输出 1920×1080。脚本选项在 -- 之前。
& $godot @engine --disable-vsync --fixed-fps 30 --script res://capture_fhd.gd -- --stage "$lab/stage" --shot bay --first 150 --end 151 --scale 2 --msaa 2 --warmup 18 --out "$lab/renders/1080/godot/bay"
if ($LASTEXITCODE -ne 0) { throw "Godot FHD capture failed" }
```

其他平台可以直接使用带 Vulkan 支持的 Godot 可执行文件。这里的 `--` 分隔引擎开关和本工程参数。引擎的 offscreen 读回目标与桌面窗口大小、缩放比例互相独立。请保留图形驱动，`--headless` 只适合脚本检查。批量拍摄会拒绝非 Vulkan 后端。参见 [Godot 命令行](https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html)。

```sh
godot --path "$PWD/godot" --rendering-method forward_plus --rendering-driver vulkan \
  --audio-driver Dummy --disable-vsync --fixed-fps 30 -- \
  --stage "$PWD/stage" --shot dusk --first 0 --end 30 --out "$PWD/renders/godot/dusk"
```

## 批量与断点

可以把同组参数写进 UTF-8 的 JSON 对象，作为 `--` 之后的首对参数 `--job /absolute/path/job.json` 传入，再用命令行覆盖其中的单项。工程参数中的相对路径以 `godot/` 为起点。

```json
{
  "stage": "../stage",
  "shot": "plaza",
  "first": 17,
  "end": 20,
  "out": "../renders/godot/plaza",
  "warmup": 12,
  "scale": 2,
  "msaa": 2,
  "mirror": 1,
  "probe": 1
}
```

- 每次拍一条轨道，名称从 `shots.json` 动态读取。未指定名称时使用第一条。省略 `out` 为交互预览。
- 首帧包含在内，末帧排除。示例写出 `00017.png`、`00018.png`、`00019.png`。未指定范围时拍完该轨道。输出目录须在共享场景目录之外，同名帧会更新。
- 每批开头先把首帧固定渲染 12 次。之后按轨道逐帧设置相机与绝对秒数，等待 `RenderingServer.frame_post_draw` 完成再读回。成功时输出 `GODOT_JOB_END`。报错时检查控制台，确认帧数和文件序号连续。
- 默认帧为 1280 × 720、RGB8、sRGB、自上而下的 PNG。默认每边 2 倍采样配合 2× MSAA，再用 Lanczos 缩小。关闭 TAA，避免分批首帧混入前一镜的时间历史。首次加载与逐帧 PNG 编码耗时不代表实时游戏帧率。
- `capture_fhd.gd` 仅供源码工程拍摄，保留试玩包的入口和共享 `shots.json` 的 1280×720 校验。它在创建离屏目标时将主相机与镜像相机的宽高各乘 1.5。使用 `--scale 2` 时主缓冲为 3840×2160，镜像缓冲为 2880×1620，读回后用 Lanczos 得到 1920×1080。使用 `--scale 1` 时直接在 1920×1080 渲染。两种方式都会检查读回和输出尺寸。
- `scale` 可取 1 或 2，`msaa` 可取 0、2、4 或 8，`warmup` 可取 1 到 240。默认 `probe=1` 会将有效预热帧数提升至至少 12，使局部反射的各粗糙度层有时间生成。临时排查可设 `--probe 0 --warmup 3`。使用 `--mirror 0` 时，海面仅保留环境反射。正式比较请开启两种反射并使用相同采样设置。

## 复查方法

1. `verify.gd` 检查三角形绕序、错误索引、镜像相机、分段帧号和启动参数。提供轨道参数时会解析 `shots.json` 并校验帧区间。核对退出码为 0 且 `GODOT_VERIFY_END` 报告零失败。此步骤不渲染，无法发现 Vulkan 着色器编译或显卡资源不足。
2. 用默认设置分别真拍 `bay` 第 150 帧、`plaza` 第 105 帧和 `dusk` 第 135 帧。检查建筑基座完整、店面有环境反射、金属外皮能分辨接缝和内架，水面倒影朝向与实物一致。沿 `arc` 检查海天线上有无白带。
3. 想检验断点复拍，可在另一目录拍 `bay` 区间 `[148, 152)` 并对照其中的 `00150.png`。同一份资源、同一 GPU 与驱动下应有一致的机位、波相、曝光。不同显卡和驱动的浮点舍入、抗锯齿可能略有差异。

## 预览操作

| 操作 | 效果 |
|---|---|
| 空格 | 播放或暂停轨道。离开轨道后控制海面时间 |
| 左右方括号 | 返回轨道并逐帧检查 |
| 右键拖动 | 自由转头 |
| W A S D、Q E | 前后左右、下降与上升 |
| Shift、滚轮 | 快速移动、调节垂直视场角 |
| Home、Esc | 回到该批首帧、退出 |

## 工程边界

- `stage.gd` 一次解包 36 字节顶点。保留米制坐标与原始 UV，反转三角形绕序。仅漫反射图片采样翻转 V，顶点 RGB 平方解码。透明玻璃与不透明网格使用独立着色器变体，镂空叶片使用带阈值的 mipmap。
- `lighting.gd` 与 `sky.gdshader` 共用旋转后的 HDR 天空做背景与环境照明。固定曝光与太阳方向，使用四级方向光阴影、近场遮蔽和来自网格灯具位置的局部补光。场景的雾消光系数保持原值，散射颜色按日夜校准，天空与海面在地平线使用同一个值。Godot 关闭物理光度单位时会在内部把方向光能量乘以 π，所以直接按场景的白色漫反射目标设置强度。相关实现见 [Godot 4.8 光照提交代码](https://github.com/godotengine/godot/blob/4.8-stable/servers/rendering/renderer_rd/storage_rd/light_storage.cpp)。
- 门厅的 [ReflectionProbe](https://docs.godotengine.org/en/stable/classes/class_reflectionprobe.html) 在加载时拍摄实景几何并生成一个 512 像素边长的立方体贴图。其影响范围限于广场、门窗和少数金属件。它近似表现远处室外反射，无法逐像素还原近身物件的反射视差。
- `surface.gdshader` 根据双贝的扇形坐标处理铝板接缝、穿孔与立面灯光，按屏幕覆盖率压低远处的高频细节。穿孔铝板背后的斜撑采用材质视差近似。屋顶、石材、玻璃、木材、近岸湿痕和楼窗分别着色。
- [公共建筑构件](../tools/fixtures.py)根据共享模型的网格边界和剖面生成 20 批静态构件，包括门廊筒灯、幕墙金属框、檐边灯带和曲桥导光条。灯具排布是设计近似。引擎发现共享场景中的 `id=4201` 时改用实体灯具，自动关闭基础网格 21、29 等位置的替代发光。重导场景时应保留这些编号或同步修改 `stage.gd` 和 `surface.gdshader`。
- 正午以太阳仰角控制漫射填光和空气散射。蓝调时刻采用较柔和的 AgX 暗部曲线。剧院附近的低处表面根据两座贝体的相对位置、表观面积和接收面方向近似计算补光，未做多次反弹的路径追踪。全程固定曝光，所有调节均独立于画面位置和帧号。
- `bay.gd` 与 `sea.gdshader` 让第二台相机在海平面下以镜像视锥拍摄同一座岛。二版在主相机每边 2 倍采样时将镜像缓冲设为 1920×1080。水面由连续三维网格承载，远处展开至地平线，近处用几何涌浪与细波法线扰动倒影。几何波、掠射高光与岸边薄沫属于实时近似，未进行潮汐和流体模拟。镜头超出反射视锥的部分平滑退回 HDR 天空。
- 本目录原创代码适用 [MIT](../LICENSE)。数据与第三方素材的许可见[来源说明](../docs/credits.md)。共享接口详见[场景约定](../docs/contract.md)。
