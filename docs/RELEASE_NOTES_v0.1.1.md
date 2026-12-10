# Lumine2-SM75-GUI v0.1.1

修复打包版点击「启动 Client」时报 **“找不到 Client 入口: ...\app\run.py”** 的问题。

## 修复内容

- 修复 `app.py` 的编码损坏（上一版改版本号时误按 GBK 读写），这正是冻结版报 `No module named 'lumine2_client.gui.app'` 的根因。

- 新增 `Lumine2-client.exe`（PyInstaller 打包的客户端），随 `app/client/` 一起分发；
  GUI 现在优先调用它，**不再要求目标机器安装 Python**。
- `resolve_client_entry()` 支持三种布局：
  1. `app/Lumine2-client.exe`（同目录）
  2. `app/client/Lumine2-client.exe`（本版本布局）
  3. 源码 `client/run.py`（开发环境，自动使用配置的解释器）
- 找不到时错误信息会列出实际查找过的路径。
- 客户端 EXE 已内置 `prompts/`、`windows_capture.pyd`、OpenCV 等运行依赖，并读取同目录的 `config.json`。
- 性能页输入可视化改为**完整键盘**（F1–F12、数字行、字母区、修饰键、方向/编辑区）加**鼠标圆圈**：圆点偏移表示拖动距离与方向，左/中/右键与滚轮分别高亮。
- 文档明确标注本项目使用**双 GPU 卡**：GPU0 游戏/桌面、GPU1 模型。
- GUI 与客户端 EXE 内嵌 `requireAdministrator` 清单：双击即弹 UAC，以管理员运行。

## 验证

- `app/client/Lumine2-client.exe --help` 正常输出参数表。
- `--game does_not_exist` 返回预期的 `No prompt for game ...`，证明内置 prompts 与 config 可读。
- GUI 解析结果：`program = app\client\Lumine2-client.exe`、`cwd = app\client`。
- 全量测试：`Ran 172 tests, OK (skipped=83)`。

## 升级方式

下载 `Lumine2-SM75-GUI-v0.1.1-win64.zip`，解压后整个 `app/` 目录替换旧版本即可；
`gui_settings.json` 与 `memory/`（若在 `app/` 下）请先备份保留。

模型权重仍不随包分发；许可与署名见 `LICENSE`、`NOTICE`、`CREDITS.md`、`THIRD_PARTY_NOTICES.md`。
