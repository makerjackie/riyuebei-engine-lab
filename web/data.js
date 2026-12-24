export const engines = {
  three: { title: 'Three.js', color: '#98dad5' },
  godot: { title: 'Godot', color: '#82bdff' },
  unity: { title: 'Unity', color: '#e4d2ff' },
  unreal: { title: 'Unreal Engine 5', color: '#ffad74' }
};

export const shots = [
  ['bay', '日落海湾', 300, '看夕阳下的渔船与海面。光亮会顺着水波铺开，还是聚成一条从岸边通向镜头的金线？'],
  ['skyline', '野狸岛上空', 240, '沿着桥看向远处的楼群。海水的冷暖、岸线的清晰度和空气透视，一起影响这座岛看起来有多远。'],
  ['plaza', '剧院广场', 210, '把目光放低，看门厅玻璃背后的结构和地砖接缝。晴天的阴影里还能看到什么？'],
  ['sail', '贴近日贝', 180, '靠近白色铝板，观察接缝、三角网格和右侧最窄的支撑结构。移动时留意细线是否闪烁。'],
  ['arc', '双贝环绕', 240, '横移时观察月贝在日贝前方的遮挡关系。两座贝壳的背光面各保留了多少层次？'],
  ['coast', '海面逆光', 270, '从接近水面的位置望向剧院。留意岸墙倒影的断续和金色波光的宽度。'],
  ['crest', '掠过屋脊', 210, '朝日贝顶端靠近，观察弧形边缘与背后山线。逆光时，屋脊能否和远山分开？'],
  ['steps', '门厅初灯', 180, '从人眼附近的高度看入口。对照玻璃里的灯、挑檐下的暗部和脚下的铺装反光。'],
  ['dusk', '蓝调亮灯', 270, '从亮起的贝壳下缘看到顶部，比较纹理与明暗过渡，再看屋顶光带和海面的反射。']
].map(([id, name, count, hint]) => ({ id, name, count, hint }));

export const fps = 30;
export const poster = (engine, shot) => `posters/${engine}/${shot}.webp`;
export const footage = (engine, shot) => `motion/${engine}/${shot}.mp4`;
export const two = n => String(n).padStart(2, '0');
export function clock(seconds) {
  return `${two(Math.floor(seconds / 60))}:${two(Math.floor(seconds % 60))}`;
}
