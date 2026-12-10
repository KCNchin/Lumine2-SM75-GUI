# Lumine2-SM75-GUI v0.1.3

在 GUI 里直接修改服务端启动参数。

## 新增

- 「环境」页 →「模型服务参数」：可编辑
  `CUDA_VISIBLE_DEVICES`、`MAX_LEN`、`FORCE_THINKING_STEPS`、`REASONING_HISTORY_ROUNDS`、
  `ASYNC_CONTEXT_COMPACT`、`ACTION_WINDOW_FRAMES`、`KV_CACHE_DTYPE`、`ATTENTION_BACKEND`、
  `AMPERE_QUANT`、`TP_SIZE`。
- 「应用并重启」写入
  `/etc/systemd/system/lumine2-server.service.d/override.conf`（不动原始 unit），
  `daemon-reload` 后重启服务；「恢复默认」删除该 drop-in 再重启。
- 校验：整数范围、枚举值、`TP_SIZE` 只能为 1（SM75）、`CUDA_VISIBLE_DEVICES` 只能 0/1/0,1；
  非法输入弹窗提示，不会写入。
- 参数随 `gui_settings.json` 保存，下次打开仍显示。

## 实测

- 应用 `FORCE_THINKING_STEPS=60`：`systemctl show lumine2-server -p Environment` 显示该值，
  `/health` 返回 200；模型重启约 40–60 秒。
- 恢复默认：`override.conf` 被删除，`/health` 仍为 200。

## 测试

- `Ran 178 tests, OK (skipped=83)`

## 说明

修改参数会重启模型服务，正在运行的游戏会短暂失去模型；建议在开始新一局前修改。
