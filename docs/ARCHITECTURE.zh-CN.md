# 架构

```
┌────────────────────────── Windows ──────────────────────────┐
│  Lumine2-SM75-GUI.exe (PySide6)                             │
│   ├─ HealthMonitor ── HTTP ──► 127.0.0.1:8000/health        │
│   ├─ ServerController ── wsl.exe -u root systemctl …        │
│   ├─ WslKeepalive ── wsl.exe -d Ubuntu-24.04 -- sleep ∞     │
│   ├─ ProcessController ── python run.py（Client 进程）       │
│   │     ├─ 窗口捕获：WGC / DXGI                              │
│   │     ├─ 键鼠注入：SendInput（SYSTEM 时不受 UIPI 限制）     │
│   │     └─ 长期记忆：SQLite + FTS5（client/memory/）          │
│   └─ 页面：总览 / 游戏控制 / 日志 / 性能 / 记忆 / 环境 / 设置  │
└──────────────────────────────┬──────────────────────────────┘
                               │ WSL2 localhost 转发
┌──────────────────────────────▼──────────────────────────────┐
│ Ubuntu 24.04（systemd）                                      │
│  lumine2-server.service → .venv/bin/python -m sash.server    │
│   ├─ 模型：~/model/Lumine2（外部权重，不随仓库分发）           │
│   ├─ CUDA：GPU1（CUDA_VISIBLE_DEVICES=1）                    │
│   └─ 上下文：MAX_LEN=32768、BF16 KV、ASYNC_CONTEXT_COMPACT   │
└─────────────────────────────────────────────────────────────┘
```

## 关键数据流

1. Client 通过 `POST /v1/chat/completions` 提交「截图 + 指令 + system prompt」。
2. Server 返回动作序列 `[((dx,dy,scroll), [keys]), …]`（每帧 33 ms，默认 6 帧）。
3. Client 在 Windows 上执行键鼠动作；下一帧截图与请求在推理期间并行准备。
4. 每局结束写一条 episode 记忆；下一局开始时检索并注入 `<long_term_memory>` 块。

## 为什么 Server 在 WSL2

上游服务端是 Linux 优先的（`bash start.sh`、CUDA kernel、Triton 路径）。SM75 的补丁也都在 Linux 路径上，
本项目按**双 GPU 卡**布局：GPU0 接显示器跑游戏与桌面，GPU1 通过 WSL2 直通给模型，两卡各自拥有完整 22 GB。
所以 Windows 侧只跑 GUI 与 Client，模型跑在 WSL2 并直通 GPU。GUI 本身不依赖 WSL——
只要 `MODEL_API_URL` 指向一台可达的服务端，也可以连远程 Linux 机器。

## 端口与文件

| 名称 | 位置 |
|---|---|
| `/health`、`/v1/chat/completions` | `127.0.0.1:8000`（WSL2 → Windows 转发） |
| GUI 设置 | `app/gui_settings.json`（EXE）或 `client/gui_settings.json`（源码） |
| 长期记忆 | `client/memory/lumine2_memory.sqlite3`（EXE 为 `app/memory/`） |
| 执行日志 | `client/execution_data/*.jsonl` |
| 服务日志 | `journalctl -u lumine2-server` |

## 线程模型

- GUI 主线程只做渲染；健康轮询、环境自检、服务启停都在后台线程，结果通过 Qt Signal 回主线程。
- Client 用两个执行器：推理（HTTP）与动作执行，二者流水线并行。

## 安全边界

- 模型服务只监听本机/WSL 网络；不要把 8000 端口暴露到公网。
- SYSTEM 模式会以最高权限注入键鼠，务必只在可信环境使用。
- 记忆库只保存文本摘要，不保存截图。
