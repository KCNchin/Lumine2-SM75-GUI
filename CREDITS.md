# 上游与致谢

本仓库是**非官方社区移植**，与 LumineResearch 没有任何隶属或背书关系。项目名中的
“Lumine2” 仅用于说明兼容的上游项目，属于描述性使用；相关名称与商标归其权利人所有。

## 直接上游

**[LumineResearch/Lumine2](https://github.com/LumineResearch/Lumine2)** — Apache License 2.0

- `server/` 与 `client/` 的大部分代码派生自该上游仓库。
- 本仓库的修改：SM75（Turing）可运行性补丁、Windows 桌面 GUI、客户端长期记忆、
  打包与安装脚本。逐项改动见 `NOTICE` 与 `docs/SM75_NOTES.zh-CN.md`。
- 上游 `LICENSE`（Apache-2.0）原样保留在仓库根目录与 `client/`、`server/` 中。

**上游 PR #24**（Ampere SM80/SM86 INT8 与 W4A16 支持）——本仓库的 INT8 量化与
相关测试以其为基础，版权归该 PR 作者所有。

## 参考项目（未复制代码或素材）

**[zaodonganqi/Lumine2-desktop](https://github.com/zaodonganqi/Lumine2-desktop)** — Apache License 2.0

- 本仓库的 GUI **信息架构**（总览 / 游戏控制 / 日志 / 性能 / 设置的组织方式）参考了该项目。
- 未复制其源代码、界面素材、图标或文案；GUI 由本仓库独立实现（PySide6，7 页布局，
  含环境自检与 WSL 服务控制）。
- 特此致谢其作者公开的实现思路。

## 运行时与构建依赖

PySide6（LGPL-3.0）、psutil（BSD-3-Clause）、PyInstaller（GPL-2.0 + 打包例外）、
PyTorch（BSD-3-Clause）、FastAPI/Uvicorn（MIT/BSD-3-Clause）等。
完整清单与许可说明见 `THIRD_PARTY_NOTICES.md`。

## 品牌、图标与素材

- 本仓库**不包含**上游或任何第三方的 logo、角色美术、游戏截图素材。
- 应用图标与侧栏标记是**自绘几何图形**（三层方块，代码位于
  `client/lumine2_client/gui/app.py` 的 `_brand_icon()`），不含任何他人商标。
- `screenshots/` 中的图片是本项目在自己的机器上截取的界面，不含游戏画面。
- `server/docs/figures/` 与 `server/tests/test_data/` 中的图片来自上游仓库（Apache-2.0），
  分别是文档示意图与测试夹具，仅随上游代码一并分发；如上游移除，本仓库也会同步移除。
- 如果权利人认为某处使用不当，请开 issue，我们会立即调整或移除。

## 模型权重

模型权重由上游单独发布，**不在本仓库与 Release 资产中**。下载和使用须遵守模型卡上的许可。
