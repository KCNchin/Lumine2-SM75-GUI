# SM75（RTX 2080 Ti）移植说明

上游 Lumine 2 的快速路径面向 Hopper/Ampere。Turing（SM75）缺 FP8、缺部分 Triton/FlashAttention 路径，
直接运行会失败或算错。本仓库的补丁目标只有一个：**让 22 GB 的 2080 Ti 能稳定跑完整推理**。

## 关键改动

| 问题 | 处理 |
|---|---|
| `ampere_quant` 只支持 SM80+ 的向量化 | INT8 权重按块量化（W8A8 / W8A16），SM75 走同一实现 |
| 小批次 GEMM 的 M<17 对齐崩溃 | 显式 padding 到 16 行，输出裁回 |
| FP8 KV cache 在 SM75 不存在 | `KV_CACHE_DTYPE=bf16`，连续布局 + 分页回退 |
| FlashAttention 后端缺失 | portable SDPA，手写 bottom-right mask（对齐训练时的因果偏移） |
| 共享内存上限 48 KB | 64 KB tile 的 kernel 改为可配置，SM75 降到 48 KB 以内 |
| ViT 的 Triton 路径不可用 | eager 实现，`SKIP_ENGINE_WARMUP=1` 跳过 JIT 预热 |

## 实测配置

```bash
cd ~/Lumine2/server
export CUDA_VISIBLE_DEVICES=1 TP_SIZE=1 ATTENTION_BACKEND=portable \
  KV_CACHE_DTYPE=bf16 AMPERE_QUANT=auto MAX_LEN=32768 \
  SKIP_ENGINE_WARMUP=1 PYTHONUNBUFFERED=1
setsid bash start.sh --idle-reset-secs 3600 \
  >> ~/Lumine2/server/server-gpu1.log 2>&1 < /dev/null &
```

`/health` 返回：

```json
{"status":"ok","arch_name":"sm75","tp_size":1,"kv_backend":"contig_bf16","max_len":32768}
```

## 双卡与 SLI

本项目按**双 GPU 卡**布局设计与实测：GPU0 游戏/桌面，GPU1 模型。

- **SLI 开启时显存是镜像记账**：在 `cuda:1` 分配 1 GB，两张卡的 `nvidia-smi` 同时 +157 MiB；
  可用显存并不叠加，且游戏渲染跨两张卡。
- 关闭 SLI 并执行一次 `wsl --shutdown` 后，两卡才独立。推荐布局：**模型 GPU1、游戏/桌面 GPU0**
  （显示器接 GPU0，避免跨卡拷贝）。
- 切换 SLI 或更新驱动后，WSL 的 `/dev/dxg` 会失效，表现为 `torch.cuda.is_available() == False`、
  `No CUDA GPU visible`；`wsl --shutdown` 后恢复。

## TP2 现状

`server/sash/kernels/tp2_runtime.py` 自述为 “Dual-process SM90 NV12 TP2 Coordinator”，
依赖 SM90 的 NV12 路径与双进程协调；INT8 后端也限制 `TP_SIZE=1`。
**SM75 上不要开 TP2**：2080 Ti 的 NVLink 桥只提供 P2P 带宽、不做显存池，跨卡 all-reduce 的收益与稳定性均未验证。

## WSL 生命周期

WSL2 在最后一个会话结束后会回收整台虚拟机，模型服务随之停止（日志里是 `Deactivated successfully`，
随后 `KeyboardInterrupt`）。不要用 `nohup`/`setsid` 硬扛，改用：

1. systemd 单元 `lumine2-server.service`（`Restart=always`，`enabled`）；
2. GUI 启动 Client 前持有一个隐藏会话 `wsl.exe -d Ubuntu-24.04 -- sleep infinity` 保活；
3. 纯命令行用户自行保留一个 WSL 终端。

## 性能与限制

- 72 项服务端测试与 171 项客户端测试通过（含跳过的项见测试输出）。
- `MAX_LEN=32768` 是为 22 GB 显存显式设置的；模型训练上下文是 131072。
- 客户端 `action_window_frames=120`（约 24 秒 @5 Hz），`reasoning_history_rounds=15`。
- `ASYNC_CONTEXT_COMPACT` 只做 KV/滑窗整理，不是语义摘要。
