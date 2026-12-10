# Lumine2-SM75-GUI v0.1.0

首个公开版本：把 Lumine 2 在 **RTX 2080 Ti（SM75）** 上跑起来，并配一个能自检、能启停服务的桌面 GUI。

## 下载

- `Lumine2-SM75-GUI-v0.1.0-win64.zip` —— 完整包（EXE + 源码 + 脚本），SHA256 见同名 `.sha256` 文件。
- 模型权重**不包含**在包里，请从 Lumine 2 上游获取。

## 亮点

- **7 页桌面 GUI**：总览 / 游戏控制 / 运行日志 / 性能 / 记忆 / 环境 / 设置。
- **环境自检 9 项**：WSL2、发行版、Server 源码、venv、模型权重、CUDA GPU、systemd 服务、`/health`、Client 解释器，每项都带修复建议。
- **一键启停模型服务**：GUI 调 `systemctl` 控制 WSL 内的 `lumine2-server`，并自动持有 WSL 会话防止 VM 被回收。
- **长期记忆**：SQLite + FTS5 落盘 + RAM 缓存，检索后注入 system prompt；GUI 可搜索、删除、压缩。
- **SM75 补丁**：INT8 W8A8/W8A16、M<17 padding、BF16 KV、portable SDPA + bottom-right mask、48 KB tile、eager ViT。

## 安装（简版）

1. `wsl --install -d Ubuntu-24.04`
2. 把 `server/` 复制进 WSL，`bash install.sh`
3. 权重放到 `~/model/Lumine2`
4. `sudo bash packaging/install_server.sh` 注册 systemd 服务
5. 双击 `app/Lumine2-SM75-GUI.exe` → 「环境」页全 ✅ → 「游戏控制」启动

完整步骤与排障见 `docs/INSTALL.zh-CN.md`。

## 已知限制

- TP2 仍是 SM90 实现，SM75 不可用。
- WSL 空闲会回收 VM；GUI 会保活，命令行用户需自己留一个终端。
- 操控 High 完整性游戏需要管理员/SYSTEM（UIPI 限制）。
- CPU 温度无传感器时显示 `N/A`。

## 许可

Apache-2.0（与上游一致）。第三方组件与模型权重许可见 `THIRD_PARTY_NOTICES.md`。
本项目为社区移植，非 LumineResearch 官方发布。
