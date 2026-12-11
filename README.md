# Lumine2-SM75-GUI

在 **Windows + WSL2** 上运行 [Lumine 2](https://github.com/LumineResearch/Lumine2) 的桌面整合包：
PySide6 图形界面 + Windows 客户端 + WSL2 模型服务，针对 **RTX 2080 Ti / SM75** 做了可用性修补。

> 本仓库是社区移植版，不是 LumineResearch 官方发布。模型权重不随仓库分发。

![性能页](screenshots/gui-performance.png)

## 功能

- **一个窗口管全部**：启动/停止 WSL 模型服务、启动/停止 Windows Client、查看日志与性能、浏览长期记忆。
- **启动即提权**：EXE 内嵌 `requireAdministrator` 清单，双击时由 Windows 弹出 UAC，以管理员身份运行（操控 High 完整性游戏必需）。
- **服务参数可改**：「环境」页可直接编辑 `MAX_LEN`、`FORCE_THINKING_STEPS`、`CUDA_VISIBLE_DEVICES` 等启动参数，写入 systemd drop-in 并重启服务，支持一键恢复默认。
- **环境自检**：WSL2、发行版、Server 源码、venv、模型权重、CUDA GPU、systemd 服务、`/health`、Client 解释器逐项检查，并给出修复建议。
- **思考模式开关**：「环境」页可切换 reasoning（`--reasoning` / `--no-reasoning`），并显示
  `/health.reasoning` 的实际值。
- **双屏最大化**：检测到双（多）屏时，启动即最大化到游戏之外的屏幕；无游戏时放副屏。
- **任意游戏窗口**：枚举所有可见窗口，选择即填进程名；国服 `YuanShen.exe` 与国际服
  `GenshinImpact.exe` 均支持。
- **焦点锁定 / 键鼠拦截 / 全局热键**：启动时聚焦游戏；Ctrl+F12 暂停或解除拦截，Ctrl+F11 停止。
- **Discord 远程控制**（可选）：手机 Discord 用 `!task`、`!pause`、`!status` 等指令操控，
  并回传思考与动作。
- **路径检测**：从 systemd 单元读取并校验 Server / 模型路径，可手动修改。
- **EXE 直接运行**：`app/Lumine2-SM75-GUI.exe`（随 **Release 的 zip** 分发；本仓库只保留源码，
  不含构建产物与 `_internal` 运行时）。客户端也已打包为 `app/client/Lumine2-client.exe`，
  GUI 会自动找到并启动它，无需安装 Python。
- **SM75 支持**：INT8 W8A8/W8A16、M<17 padding、BF16 KV、portable SDPA + bottom-right mask、64KB shared memory tile、eager ViT。
- **双 GPU 布局**：GPU0 跑游戏与桌面、GPU1 跑模型（`CUDA_VISIBLE_DEVICES=1`），两卡各自拥有完整 22 GB；SLI 需关闭。
- **长期记忆**（可选）：SQLite + FTS5 落盘，RAM 缓存；每局写确定性摘要，下一局按目标检索注入 system prompt。
- **SYSTEM Client + DXGI**：绕过 Windows UIPI 对 High 完整性游戏的输入拦截（详见 `docs/SM75_NOTES.zh-CN.md`）。

## 目录结构

```
Lumine2-SM75-GUI/
├─ app/            # 构建好的 EXE（含 config.json）
├─ client/         # Windows 客户端与 GUI 源码（Python / PySide6）
├─ server/         # WSL2 上的模型服务（SM75 补丁）
├─ packaging/      # 构建、安装、打包脚本
├─ docs/           # 安装、架构、SM75 说明
├─ screenshots/    # 界面截图
└─ release/        # 打包产物（zip + sha256，不提交 git）
```

## 快速开始

前置：Windows 10 2004+/11 x64、NVIDIA 驱动、WSL2、Ubuntu 24.04、约 40 GB 磁盘、22 GB 显存。

1. **安装 WSL 与发行版**
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
2. **把 server/ 放进发行版并安装依赖**（在 WSL 终端）
   ```bash
   cp -r /mnt/c/path/to/Lumine2-SM75-GUI/server ~/Lumine2/server
   cd ~/Lumine2/server && bash install.sh        # 或见 docs/INSTALL.zh-CN.md
   ```
3. **下载模型权重**到 `~/model/Lumine2`（Hugging Face 上的 Lumine2 权重，需自行遵守其许可）。
4. **注册 systemd 服务**
   ```bash
   sudo cp ~/Lumine2/server/../packaging/lumine2-server.service /etc/systemd/system/
   sudo systemctl enable --now lumine2-server
   ```
5. **运行 EXE**：双击 `app/Lumine2-SM75-GUI.exe`，进入「环境」页点“重新检测”，全部 ✅ 后到「游戏控制」启动 Client。

> WSL2 在最后一个会话结束时回收整台虚拟机，模型服务会随之停止。GUI 启动 Client 前会自动建立一个隐藏的 WSL 会话保活；纯命令行用户请保留一个 `wsl -d Ubuntu-24.04` 终端。

## 硬件与实测

**本项目按“双 GPU 卡”布局设计与实测**：一张卡跑模型，另一张卡跑游戏与桌面。

| 项目 | 结果 |
|---|---|
| GPU | **2 × RTX 2080 Ti 22 GB**（SLI 必须关闭） |
| 模型卡 | GPU1（`CUDA_VISIBLE_DEVICES=1`），权重约 11.9 GB，`arch=sm75`、`tp=1`、`max_len=32768` |
| 游戏卡 | GPU0（接显示器），实测 1080p 运行 |
| 启动耗时 | systemd 启动到 `/health` 200 约 35–60 秒 |
| 双卡分离 | SLI 开启时显存镜像且游戏跨卡渲染；关闭后两卡独立。SM75 不支持 TP2 |

## 许可

- 本项目与上游 Lumine 2 均为 **Apache-2.0**，见 `LICENSE`、`NOTICE`。
- 第三方依赖与模型权重许可见 `THIRD_PARTY_NOTICES.md`。
- 游戏画面、角色与商标归各自权利人；本仓库不包含游戏资源。

## 上游与致谢

- **上游**：[LumineResearch/Lumine2](https://github.com/LumineResearch/Lumine2)（Apache-2.0）。
  `server/`、`client/` 派生自上游；SM75 补丁、GUI、长期记忆与打包脚本由本仓库贡献。
- **Ampere INT8 补丁**：来自上游 PR #24 的作者。
- **界面思路参考**：[zaodonganqi/Lumine2-desktop](https://github.com/zaodonganqi/Lumine2-desktop)
  （Apache-2.0）。仅参考信息架构，未复制其代码、素材或图标。
- **品牌说明**：本项目是非官方移植，与 LumineResearch 无隶属关系；不使用任何上游或第三方
  logo。应用图标为自绘几何图形（`_brand_icon()`），侧栏标记为几何字符。
- 完整列表见 `CREDITS.md`。

## 免责声明

本项目通过操作系统级键鼠事件操控游戏，动作不严格限定在游戏窗口内。请在单人/离线场景使用，遵守游戏服务条款与当地法律；因使用造成的账号或数据风险由使用者自行承担。
