# ROV 机载补光验证

[完整说明与启动命令](../../rov_lighting_20261118.md)。

- [三种目标总览](static_comparison/lighting_overview.png)：原灯原图 / 中档双灯原图 / 中档双灯处理预览。
- 五档灯光：[蓝管](static_comparison/blue_pipe/comparison.png)、[黄箱](static_comparison/yellow_box/comparison.png)、[红箱](static_comparison/red_box/comparison.png)。
- [15 帧离线指标](static_comparison/metrics.json)、[来源哈希](static_comparison/sources.json)。
- [蓝管实际导航轨迹](blue_navigation/trajectory.png)、[审核](blue_navigation/audit.json)、[USD 灯光证据](blue_navigation/sim/lighting.json)。

补光确实增加目标原始像素亮度，但强光下红箱漏检；中档红箱分数也比原灯低。本次不能宣称总体检测率提升。只完成一次规则策略蓝管导航，不代表 Qwen 或所有场景的表现。

灯光尚无完整水中入射传播/体积散射模型。原始数据 `logs/rov_lighting_20261118/`，离线目标掩码不供导航使用。改动尚未提交。
