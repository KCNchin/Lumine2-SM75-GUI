# Lumine2-SM75-GUI v0.1.4

这一版把「思考模式」、双屏摆放、任意游戏窗口、Discord 远程控制与路径自检都接进了 GUI。

## 新增

- **思考模式开关**：「环境 → 模型服务参数」新增 `思考模式（reasoning）`。关闭时用
  `--no-reasoning` 启动（只出动作、不产生思考），开启时显式 `--reasoning`；写入 systemd
  drop-in 的 `ExecStart`，并显示 `/health.reasoning` 的实际值。
- **双屏最大化**：检测到两块以上显示器时，启动即最大化到「游戏之外」的屏幕；没有游戏窗口时
  放到最大副屏。单屏不移动，可在「设置 → 界面与文件」关闭。
- **任意游戏窗口**：「游戏控制」页可枚举所有可见窗口（标题 / 进程 / PID），选中即填进程名，
  下拉选单之外的游戏也能跑；国服 `YuanShen.exe`／国际服 `GenshinImpact.exe` 都识别。
- **焦点与输入锁**：启动时聚焦所选窗口；`锁定焦点` 会在窗口被抢后拉回，`拦截键鼠` 只在目标
  窗口位于前台时吞掉输入，Ctrl+F12 永远放行。
- **全局热键**：Ctrl+F12 暂停/继续（挂起/恢复 Client 进程，暂停时解除输入锁），Ctrl+F11 停止；
  `RegisterHotKey` 不可用时自动退化为轮询。
- **Discord 远程控制**：「设置 → Discord」填 Bot token、频道 ID、可选所有者 ID。手机 Discord 里
  `!task <指令>`、`!pause`/`!resume`、`!stop`、`!status`、`!health`、`!help`；模型每步的思考与
  动作（限频 5 秒）会发回频道。采用 REST 轮询（无需 Gateway/额外依赖），token 只存本机
  `gui_settings.json`。
- **路径检测**：「环境 → WSL 路径」可「从 systemd 检测」，读取 `lumine2-server` 单元的
  `WorkingDirectory` 与 `MODEL_PATH`，并校验 `sash/server.py`、`.venv`、模型目录；来源与问题
  直接显示在卡片里。
- **界面整理**：游戏页改成双列，去掉重复的「最近动作」「运行环境」副本；性能页保留唯一的
  最近动作表。

## 修复

- `packaging/build_exe.ps1` 可重复构建：先清理旧的 `app/client`、`_internal` 与 exe，不再因
  `Move-Item ... already exists` 中断。
- 启动放置不再依赖 900 ms 定时器：首次 `showEvent` 立刻执行，避免「启动后没有最大化」。

## 测试

- `python -m unittest discover -s tests -p "test_*.py"` → `Ran 217 tests, OK (skipped=83)`
- 双屏摆放专项 19 项；真机双屏（主屏 0,0 / 副屏 1920,0）实测：启动 600 ms 后即
  `x=1920`、`isMaximized=true`。

## 说明

- 关闭 reasoning 会重启模型服务（约 40–60 秒），正在运行的游戏会短暂失去模型。
- Discord bot 需要自建应用并邀请到服务器；未填 token/频道时桥接保持关闭。
- 打包 EXE 仍为 `requireAdministrator`；Client exe 无清单，继承 GUI 提权。
