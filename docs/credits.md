# 数据、许可与改编

本实验是珠海大剧院及周边的美术重建。坐标原点为东经 113.584°、北纬 22.287°，平面投影按每经度 103,074 米、每纬度 110,742 米近似。高度、部分天际线、室内、路缘、商铺、植被和夜景灯光存在艺术调整。请勿据此导航或施工。

## 代码和运行环境

- 本仓库原创代码按 MIT 许可。可自行修改、移植或复做影片，保留许可与版权声明。
- [Three.js](https://github.com/mrdoob/three.js/blob/dev/LICENSE) 与 [Godot](https://godotengine.org/license/) 按 MIT 许可提供。Unity 和 Unreal Engine 分别由开发者按 [Unity 条款](https://unity.com/legal)和 [Unreal Engine EULA](https://www.unrealengine.com/eula/unreal) 自行获得。本项目不包含引擎程序或引擎源码。
- 本次对比不需要 Fab 市场资产。站点和视频包含的引擎名称用于识别实际渲染来源，不代表任何厂商参与或背书。

## 场景

- 日月贝双壳、裙房、商街、步行空间和街道家具来自 MakerJackie 珠海项目的自制模型。本次将岛、远山、市区和桥梁导出为静态网格，剔除广告位，重建坐标、贴图和材质参数，并将短距离环境遮蔽烘焙到顶点。贝壳高度约 90 m 和 60 m。[工程报道](https://www.sznews.com/news/content/2021-03/24/content_24072945.htm)与[照明工程资料](https://www.cies.ac.cn/zzzmj/hjtj/art/2021/art_82ef4d0e29cd49c4b5cedc40516f80f6.html)用于比对结构与照明，未把新闻照片当场景贴图。
- 几何数据库及由地图派生的部分以 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) 提供。数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，经 [OpenFreeMap](https://openfreemap.org/) 与 © [OpenMapTiles](https://openmaptiles.org/) 矢量瓦片简化、投影、裁剪和三维化。请保留地图署名与数据库许可。原始数据和本实验均非官方测绘成果。
- 部分城市轮廓的补充来源为 Yecheng Zhang, Huimin Zhao & Ying Long (2025), [CMAB v7](https://doi.org/10.6084/m9.figshare.27992417.v7), figshare, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。上游对轮廓进行了配准、裁剪和简化，建筑属性与高度为估算。
- 周边地形来自 [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) 的 Mapzen Terrarium 高程切片，依照 [Tilezen 的分地区署名说明](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)。经重新采样、过滤、降面和海岸过渡处理。
- [Poly Haven](https://polyhaven.com/license) 的 HDR 环境与部分 PBR 材料、植被采用 [CC0](https://creativecommons.org/publicdomain/zero/1.0/)。场景加工中旋转了环境图、限制太阳圆盘峰值并按镜头调节亮度，压缩了部分纹理。环境图呈现模拟光照，天气和时刻不代表某天实测。
- 天空来源为 [Kloofendal 48d](https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky)、[Qwantani late afternoon](https://polyhaven.com/a/qwantani_late_afternoon_puresky)、[Qwantani sunset](https://polyhaven.com/a/qwantani_sunset_puresky)、[Industrial sunset 02](https://polyhaven.com/a/industrial_sunset_02_puresky) 和 [Qwantani dusk 2](https://polyhaven.com/a/qwantani_dusk_2_puresky)。
- 材料和植被来源标识包括 clean_asphalt、brushed_concrete、concrete_pavement、concrete_pavement_02、grass_ground、rock_face、island_tree_02、jacaranda_tree、shrub_02。原创的非地图纹理可按照 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 复用并署名 MakerJackie。各素材原有的第三方权利不受影响。
- 广场游客采用 tevy.dev 按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 提供的 [Casual Walker](https://tevy.dev/models/casual-walker)、[Dog Walker](https://tevy.dev/models/dog-walker) 和 [Hiker](https://tevy.dev/models/hiker)，在环境制作时从动作中选取不同姿态，合并为静态网格。仅用作尺度参照。实验数据包不含原始动画。
- 码头、堤岸、泊船、照明构件和入口细节为本次重新建模。参考了[香洲区滨海路线](https://pub-zhtb.hizh.cn/a/202408/20/AP66c48f2fe4b083785a6387c5.html)和[香洲港航拍](https://www.vjshi.com/watch/24555644.html)的空间关系和水域尺度。船型、位置和灯具布置为美术近似。未使用这些来源的视频、图片或声音文件。双语方向牌为原创排版，不包含字体文件。
- 独立制作的非地图场景网格和实拍引擎截图按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名 MakerJackie。建议署名为「珠海日月贝四引擎实验 · MakerJackie · https://github.com/makerjackie/riyuebei-engine-lab」。需要引用地图成果时还应保留以上数据署名。音乐、人物原始文件、完整游戏和商业引擎程序不属于此场景发布包。
