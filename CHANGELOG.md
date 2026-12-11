# Changelog

## v0.1.3 — 2026-12-10

## v0.1.4 — 2026-12-11

- 「环境 → 模型服务参数」新增**思考模式**开关：关闭走 `--no-reasoning`（只出动作），开启显式
  `--reasoning`；通过 drop-in 重建 `ExecStart`，并显示 `/health.reasoning` 实际值。
- **双屏最大化**：首次显示即判定，最大化到游戏之外的屏幕；无游戏窗口时放最大副屏；单屏不移动，
  可在设置里关闭。
- **任意游戏窗口**：枚举所有可见窗口（标题/进程/PID），选单之外的游戏也能跑；国服与国际服都识别。
- **焦点锁定 + 键鼠拦截**：只在目标窗口前台时拦截，Ctrl+F12 永远放行。
- **全局热键**：Ctrl+F12 暂停/继续（挂起 Client 进程），Ctrl+F11 停止；RegisterHotKey 失败时轮询。
- **Discord 远程控制**：Bot + 频道 ID，REST 轮询；`!task/!pause/!resume/!stop/!status/!health/!help`，
  思考与动作限频回传。
- **路径检测**：从 systemd 单元读取 `WorkingDirectory` / `MODEL_PATH` 并校验源码、venv、模型目录。
- 修复：`build_exe.ps1` 可重复构建；启动放置改为 `showEvent` 立即执行。
- 测试：217 项通过；双屏实测启动 600 ms 后 `x=1920`、最大化。

- 「环境」页新增「模型服务参数」：可编辑 GPU 编号、上下文上限、强制思考间隔、思考历史轮数、
  异步压缩、动作窗口、KV 类型、注意力后端、量化模式、TP_SIZE；保存后写入
  `/etc/systemd/system/lumine2-server.service.d/override.conf` 并重启服务。
- 参数校验（范围/枚举/TP_SIZE 只能为 1）与「恢复默认」按钮；设置持久化到 `gui_settings.json`。
- 实测：应用后 `systemctl show` 显示 `FORCE_THINKING_STEPS=60`，`/health` 正常；恢复默认后
  drop-in 被删除、服务仍健康。

## v0.1.2 — 2026-12-10

- 性能页新增「最近动作」：最近 8 步的步骤 / 状态 / 动作，与 CPU/内存/GPU、思考、键鼠可视化同页。
- 修复思考文本乱码：客户端 stdout 强制 UTF-8，GUI 按行解码并在必要时回退 GBK。
- 记忆页上下文新增「强制思考间隔」（`force_thinking_steps`），便于判断为何某几步没有思考。

## v0.1.1 — 2026-12-10

修复：打包版 GUI 找不到 Client 入口（`app/run.py` 不存在）。

- 新增 `Lumine2-client.exe`（PyInstaller），随 `app/client/` 一起分发，GUI 优先调用它。
- 修复 `app.py` 因错误转码导致的语法损坏（冻结版 `No module named lumine2_client.gui.app` 的根因）。
- 性能页输入可视化：完整键盘布局（F1–F12、数字、字母、修饰键、方向键/编辑区）+ 鼠标圆圈显示拖动距离与方向、按键高亮。
- 文档明确写出**双 GPU 卡**布局：GPU0 游戏/桌面、GPU1 模型。
- `resolve_client_entry()` 支持三种布局：同目录 exe、`client/` 子目录、源码 `run.py`。
- 错误信息会列出实际查找过的路径。
- 新增测试 `test_build_launch_prefers_packaged_client_exe`（全量 172 项通过）。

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
