# Changelog

## v0.1.0 — 2026-12-10

首个可发布版本。

### 新增
- PySide6 桌面 GUI：总览、游戏控制、运行日志、性能、记忆、环境、设置 7 页。
- 环境自检：WSL2 / 发行版 / Server 源码 / venv / 模型权重 / CUDA GPU / systemd 服务 / `/health` / Client 解释器。
- 模型服务控制：GUI 内启动/停止 WSL 内的 `lumine2-server` systemd 单元，并持有隐藏 WSL 会话防止 VM 被回收。
- 长期记忆：SQLite + FTS5 落盘、RAM LRU 缓存、确定性 episode 摘要、去重/截断/容量压缩；GUI 可检索与删除。
- EXE 构建与发布脚本：`packaging/build_exe.ps1`、`packaging/make_zip.ps1`。
- `--self-test` 无界面自检，供 CI 与排障使用。

### SM75（RTX 2080 Ti）支持
- INT8 W8A8 / W8A16、M<17 padding、BF16 KV cache、portable SDPA + bottom-right mask、64 KB shared-memory tile、eager ViT。
- 实测 `arch=sm75`、`tp=1`、`max_len=32768`，`/health` 正常。
- 双卡：SLI 开启时显存镜像；关闭后模型固定 GPU1、游戏/桌面 GPU0。SM75 上不支持 TP2。

### 已知限制
- TP2 仍为 SM90 NV12 实现，SM75 未验证。
- CPU 温度在无传感器的主机上显示 `N/A`（不伪造数据）。
- 长期记忆是客户端检索，不是模型内置记忆；“压缩”不含语义摘要。
