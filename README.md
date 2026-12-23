# omghub-spatial-audio-build

为 OMGHub 跨平台构建空间音频渲染引擎（`Omniphony` `orender`）与三套音频解码桥（`harletty-bridge`：Dolby / DTS / IAMF），同时在每次 Release 自动将全部 8 个上游及间接个人 Git 仓库源码归档冷备，实现**主线跟随上游持续升级 + 防个人仓关库灾备**。

## 许可说明
- `Omniphony` (`orender`) 与 `harletty-bridge` 组合产物均遵循 **GPL-3.0-or-later**。
- `libopus` 遵循 BSD 3-Clause。
