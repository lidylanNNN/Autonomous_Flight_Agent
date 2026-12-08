# 本地地点目录

格式、名称检索及返回语义以[工具契约](../../contracts/tools_contract.md#resolve_poi)为准。目录由服务启动时的 `--catalog` 选择，运行时不联网搜索。

- `places.json`：默认空目录，保留原场景的未命中行为。
- `purdue_places.json`：普渡校园已核对的单建筑摘录，保留 OSM 原名 `University Hall (UNIV)`；支持从原名提取 `University Hall` 和 `UNIV`。项目维护中文检索词“大学礼堂、大学会堂”，只作为待确认候选，不声称它们是 OSM 官方中文名称。`area_names` 是项目维护的校园检索上下文，不扩展已核对的建筑范围。
- 每份目录旁侧的同名 `.sha256` 校验目录原始字节。

## 校园来源

原始下载：[OSM API 固定范围](https://www.openstreetmap.org/api/0.6/map?bbox=-86.919,40.421,-86.903,40.434)。获取完成时间采用原下载文件保存的 UTC mtime，记录于目录 `sources.fetched_at`，不是对象的更新时间。

`sources.sha256` 对应原始完整下载，而非派生摘录：`ca02675d862c108a6e778ff5a24b3ed57af15536d8f11007718fec5e5f716495`。原始本地文件为 `artifacts/purdue/georeference_01/test_temp_map.osm`，不随代码提交。

提交的 `purdue_places.source.osm` 从该快照保留 way `158307901`、版本 7，以及全部被引用的原始节点、名称和坐标。摘录 SHA256 为 `f6ccbe23760bd4e587f5c92ab0ac443cac3a73762e5c5d626e0772ac55778cf4`。

代表点生成方法：按 way 的节点顺序，移除闭合环末尾与首节点重复的一项，然后分别计算纬度、经度的算术均值。它是地图标记代表点，不是屋顶飞行目标。建筑与冻结模型的对应证据见[校园配准记录](../../plans/purdue.md#第二批结果2026-12-03基线-52f9974)。

OSM 原记录没有楼高字段；目录的 `building_height_m`、`roof_geometry` 按现有查询接口保持 null。仿真观察位置和人物布局不进入地点目录。

## 署名与许可

© OpenStreetMap contributors。OSM 摘录与目录数据遵循 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)，参见 [OpenStreetMap 版权说明](https://www.openstreetmap.org/copyright)。仿真模型的来源或许可不能替代此数据许可。
