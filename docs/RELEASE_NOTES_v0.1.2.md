# Lumine2-SM75-GUI v0.1.2

界面整合与显示修复。

## 变更

- **性能页加入最近动作**：性能页新增「最近动作」表（最近 8 步的步骤 / 状态 / 动作），
  与 CPU / 内存 / GPU、模型思考、完整键盘与鼠标拖动圆圈放在同一页。
- **思考乱码修复**：客户端启动时把 stdout/stderr 强制为 UTF-8；GUI 以字节读取并按行解码，
  UTF-8 失败或出现替换字符时回退 GBK。旧版客户端输出也能正确显示。
- **思考间隔可见**：记忆页的上下文区域新增 `force_thinking_steps`，可直接看到服务端当前设置
  （默认 120，表示连续 119 步未思考后强制思考一次）。
- 其他：`decode_client_line()` 及对应单测；性能页表格单测。

## 说明

`force_thinking_steps` 是**服务端**环境变量，GUI 只显示、不远程修改；如需更频繁思考，请在
WSL 中调整 `FORCE_THINKING_STEPS` 并重启 `lumine2-server`。

## 验证

- `Ran 176 tests, OK (skipped=83)`
- 合并后的总览页截图：`screenshots/gui-overview.png`

模型权重仍不随包分发；许可与署名见 `LICENSE`、`NOTICE`、`CREDITS.md`、`THIRD_PARTY_NOTICES.md`。
