# 同一座日月贝，四种渲染方案怎么选

> 以下保留[首版工程](https://github.com/makerjackie/riyuebei-engine-lab/tree/284077884180c5d5fb4a2cce7536f3dedc95017e)的记录。当前版本请看[二版说明](v2.md)。

先看日落时水面上的金色亮光。四个版本都在海平面下放了一台镜像相机，从这个角度重绘场景里的建筑和天空。倒影是连成一条，还是碎成一片，取决于水面坡度、反射采样和亮部处理。同样，贝壳上的穿孔在远景里比一个像素还小。着色器如何把它们合成一片有明暗变化的铝板，会直接影响镜头移动时的闪烁。

对照工程统一了[场景、镜头和时间](contract.md)，包括双贝的尺寸、太阳方向、天空原图和相机视场角。波浪、灯光、曝光、抗锯齿和色调映射由各项目实现。以下观察来自本次试拍，选型建议也以这里的交付方式为前提。

## 三个值得停下来的镜头

| 建议复拍 | 画面里看什么 |
| --- | --- |
| `bay` 第 150 帧 | 看渔船之间的反光。Unity 版能看到一条集中的金色光带，Three.js 版的亮斑散得更开。再看远处山脊，判断雾色能否自然接上天空。 |
| `dusk` 第 135 帧 | 从贝壳底部看到顶部。Godot 版的明暗过渡柔和，Unity 版的板缝更显眼。放大看最亮的下缘，检查还能分辨多少斜撑。 |
| `skyline` 第 120 帧 | 看连接野狸岛的桥和对岸楼群。Unreal 版岸线轮廓清楚，Godot 版海水偏蓝绿。同一座白色屋顶，在不同的水色衬托下也会显得冷暖不同。 |

## 从交付方式反推技术选择

### Three.js r188 · 让观众点开网页就能逛

[WebGLRenderer](https://threejs.org/docs/pages/WebGLRenderer.html) 通过 WebGL 2 绘制场景，适合把三维预览嵌进展览页。[导出程序](../three/src/renderer.js)默认在同一时刻对每个像素取四个略微错开的样本，合成后减轻锯齿。广场铺装还会在近处单独渲染[低分辨率倒影](../three/src/reflections.js)。代价是开发者要自行协调多次绘制，并检查浏览器是否支持浮点颜色缓冲。在 `steps` 镜头加上 `--no-paving` 复拍，对照石砖上檐灯的反光。

### Godot 4.8 · 用脚本快速调整原生场景

[主视图和倒影视图](../godot/bay.gd)共享同一个三维世界，改动一处建筑，两台相机都能看到。门厅则用[反射探针](https://docs.godotengine.org/en/stable/classes/class_reflectionprobe.html)从固定位置记录四周环境，给不同粗糙度的玻璃和金属提供反射。适合想直接从 GDScript 调整灯光和机位的小团队。本项目的[探针只更新一次](../godot/lighting.gd)，移动物体的倒影不会随之更新。由于从单点采集，近物视差也有偏差。可以在 `plaza` 加 `--probe 0` 对照门窗。本次采用 Forward+ 渲染，批量输出要求 Vulkan。

### Unity 6000.3.30f1 · 让原生预览和自动复拍共用工程

适合已有 C# 工具链、需要反复审核指定镜头的项目。这里使用 URP 17.3.0，[播放器](../unity/Assets/Runtime/Harbour.cs)先提交倒影相机，再提交主相机，通过 [StandardRequest](https://docs.unity3d.com/6000.3/Documentation/ScriptReference/Rendering.RenderPipeline.StandardRequest.html) 将两次渲染写入各自的纹理。批处理无需等待桌面窗口刷新。代价是要维护相机顺序、纹理和图像读回。本例提供 Windows 构建脚本，导出用 `-scale 2` 可检查细板缝，预览默认只用单倍采样。

### Unreal Engine 5.9 · 在编辑器里继续打磨建筑与灯光

[材质、贴图和几何](../unreal/Source/PearlTools/PearlBakeCommandlet.cpp)先转成引擎资产，适合接着在编辑器中检查材质和布光。主视图使用 [Lumen](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine) 处理动态间接照明与反射。海面另用[镜像捕捉](../unreal/Source/PearlLab/Basin.cpp)，这一路关闭了动态阴影，倒影细节可能与实物有差别。这条流程需要先编译 C++ 工程，共享模型变动后还要重新生成对应资产。若只改了网格，可用 `Run.ps1 Bake -Part Geometry` 单独更新。

## 自己验证一次

按[根目录说明](../README.md)准备数据，再查看 [Three.js](../three/README.md)、[Godot](../godot/README.md)、[Unity](../unity/README.md) 或 [Unreal](../unreal/README.md) 的入口。要复拍 `bay` 第 150 帧，起点填 150，终点填 151，四个版本都应输出 `00150.png`。每次只改一个选项，另存到新目录。再连拍前后几帧，观察屋顶灯带是否闪烁、船边的倒影有没有断开。预热、图像编码与写盘都计入导出耗时，不能据此推断游玩流畅度。
