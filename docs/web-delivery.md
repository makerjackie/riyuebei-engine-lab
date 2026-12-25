# Three.js 网页首屏要下载多少

在海湾默认机位打开日月贝，浏览器收到的 HTTP 响应正文从 **204.05 MB 降到 63.84 MB**。用 Chrome 把下载带宽限制在 100 Mbps 后，导航到第一帧读回的中位时间从 **17.78 秒降到 6.37 秒**。两份网页使用相同的 Three.js r188 渲染器、光照、阴影和相机。

| 同一台电脑上的测量 | 原静态包 | 无损压缩版 |
|---|---:|---:|
| 九个机位全部打包，ZIP DEFLATE 6 | 111,969,044 B | 74,711,092 B |
| 解压后，含本地模块、素材、许可和说明 | 238,022,286 B | 76,910,069 B |
| 解压一次，热缓存，含 CRC | 0.416 秒 | 0.105 秒 |
| 另计逐文件 SHA-256 检查 | 0.106 秒 | 0.039 秒 |
| 海湾首画，HTTP 响应正文 | 204,045,751 B | 63,839,572 B |
| 上述正文加 HTTP 响应头 | 204,058,969 B | 63,857,775 B |
| 浏览器限速 100 Mbps，三次中位数 | 17.781 秒 | 6.370 秒 |
| 同机不设带宽限制，三次中位数 | 1.862 秒 | 1.904 秒 |

**看网页时，无须先下载 ZIP。** ZIP 计入五套天空和九条轨道。直接访问解压后的网页，只需传输这个机位会请求的资源。普通静态服务在本次测量中按文件原样发送，原实现会直接传输未压缩的模型，所以网页首次访问的正文可以大于整个 ZIP。采用 HTTP 动态压缩、CDN 或客户端缓存时需要重新测量。这里的 MB 按一百万字节计。

## 哪些数据变小了

| 海湾首次出画前的响应正文 | 原版 | 压缩版 |
|---|---:|---:|
| 共享几何 | 166,656,204 B | 36,966,945 B |
| 当前天空 `ember` | 16,004,844 B | 5,871,148 B |
| 表面纹理 | 18,692,014 B | 18,692,014 B |
| 网页、模块、清单与轨道 | 2,692,689 B | 2,309,465 B |

- **几何**。以网格为边界分成 23 块，每块分别压缩，最多同时处理三块。顶点按原始 32 位字处理，先在各个分量内计算相邻差值，再做 ZigZag 编码、按字节拆成平面并用 gzip 压缩。浏览器恢复原本的浮点位模式和索引顺序。阴影、反射、遮蔽以及自由机位会用到画外几何，第一帧仍然读完全部几何。
- **天空与镜头**。原版已按机位只取一张 HDR。压缩版把 Radiance 的 RGBE 四个通道分别做横向差分，再用 gzip 压缩。浏览器还原 RGBE 后交给同版 HDRLoader 解析。相机表拆成目录和九条轨道，选中哪个机位才取哪条轨道。切换机位会重新打开页面。
- **范围**。完整 ZIP 减少 33.3%，海湾首画正文减少 68.7%。保留 734 批几何、2,724,894 个三角形和 51 张表面图。渲染库与解码器全部随包，无需运行 Node 后端或访问外部素材服务。使用者仍需能运行 WebGL 2 和 `DecompressionStream` 的浏览器。渲染阶段恢复了完整几何，不能从传输量推断 GPU 内存或帧率。

## 怎样计时

2026-12-25，Apple M2 Pro，macOS 27.0.1，无头 Chrome 159.0.8154.113，ANGLE Metal 硬件渲染。每次新开浏览器进程，禁用 HTTP 缓存与 Service Worker。两个版本走同样的本机 HTTP 服务。带宽受限组通过 Chrome DevTools 协议把下载设置为 12,500,000 字节每秒，无额外延迟。保留机器的文件系统和 GPU 缓存。正式测试前已试跑海湾机位。结果适用于这个环境，未模拟真实公网往返、丢包或首次安装。

计时从页面导航开始，包含资源传输、解码、上传、着色器准备、绘制和读回。终点为预览模式 `bay` 第 0 帧的 1280×720 WebGL 颜色缓冲完整读回，单样本、2048 阴影。排除浏览器和服务进程启动、显示器扫描输出与随后计算的哈希。正文由服务端按完成的响应统计，并与浏览器资源计时的 `encodedBodySize` 合计核对。含响应头一栏计 HTTP 层响应流，不含请求头和 TCP 开销。

| 次序为先原版、再压缩版，第二轮反过来 | 原版三次（秒） | 压缩版三次（秒） |
|---|---|---|
| 100 Mbps | 17.772、17.802、17.781 | 6.370、6.367、6.375 |
| 同机不限速 | 1.874、1.862、1.822 | 1.892、1.911、1.904 |

不限速时压缩版中位数反而多了约 42 毫秒。分块增加了请求，客户端还要解码。三轮样本只支持这里的带宽与等待时间观察。

## 一致性与复现

[数据和逐机位哈希](web-delivery.json)记录实测样本。解压后用随包 JS 解码器还原 `scene.bin`，SHA-256 与 [stage-v1 锁文件](../stage.lock.json) 一致。逐张核对五张天空的半浮点纹理，逐文件对比 51 张表面图，核对九条轨道全部 2,100 个相机姿态。九个机位各自的第一帧在两版间 RGBA 哈希相同。没有逐帧重拍整条影片。

保留[原静态包实现](../tools/player_samples.py)。本次复包的字节数与[第二版 Windows 样本](v2.md)一致，ZIP 哈希会随平台变化。仅将本次原包中央目录的 82 个创建平台标记从 macOS 上的 Unix 值换成 Windows 值后，内存校验结果与第二版留存 ZIP 的 SHA-256 相同。测试使用原封不动的复包。

准备 Python 3.10+、NumPy、Node.js 22 或更新版，以及启用硬件加速的 Chrome。测量用 Node.js 26.14.0、Python 3.12.16、NumPy 2.5.5、zlib 1.2.12。在仓库根目录运行以下命令，每次选择尚不存在的输出目录和报告文件。

```sh
python tools/prepare.py
python -m pip install numpy
npm ci --prefix three --ignore-scripts --no-audit --no-fund
python tools/web_delivery.py --out artifacts/web
node three/delivery/verify.mjs artifacts/web
node three/delivery/benchmark.mjs artifacts/web artifacts/web/bay100.json 3 100
node three/delivery/benchmark.mjs artifacts/web artifacts/web/bayLocal.json 3 0
node three/delivery/benchmark.mjs artifacts/web artifacts/web/others.json 1 0 plaza,coast,dusk,skyline,sail,steps,arc,crest
```

[构建器](../tools/web_delivery.py)分别生成 `original/three.zip` 和 `compact/three.zip` 并解压核对。`sizes.json` 只记录打包阶段，启动与画面验证见单独的[浏览器测试](../three/delivery/benchmark.mjs)和[数据校验](../three/delivery/verify.mjs)。换显卡或浏览器后请比较该环境中两版之间的差异。

要体验新版，把 `compact/three/` 作为网站根目录，例如运行 `python -m http.server 8084 --bind 127.0.0.1 --directory artifacts/web/compact/three`，打开 [本机预览](http://127.0.0.1:8084/)。普通静态服务即可。`.pack` 的内层 gzip 由网页解码，服务端按普通二进制原样返回。请保留[许可与场景署名](credits.md)。
