# 安装与排障（Windows + WSL2）

## 0. 前置条件

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10 2004+ / Windows 11，x64 |
| 显卡 | NVIDIA Turing 及更新（本项目实测 RTX 2080 Ti ×2，SM75）；显存 ≥ 22 GB |
| 驱动 | 支持 WSL2 GPU 的 NVIDIA 驱动（`nvidia-smi` 可用） |
| WSL | WSL2 + Ubuntu 24.04（`systemd=true`） |
| 磁盘 | 模型约 37 GB，另需 Python 依赖约 6 GB |
| 权限 | 安装 systemd 服务需要 sudo；操控 High 完整性游戏需要管理员/SYSTEM |

## 1. 安装 WSL 与 Ubuntu

```powershell
wsl --install -d Ubuntu-24.04
wsl --update
```

首次启动按提示创建 Linux 用户。确认 `systemd` 已启用：

```bash
cat /etc/wsl.conf     # 应包含 [boot] systemd=true
```

修改后执行 `wsl --shutdown` 再进入。

## 2. 部署 server

把本仓库的 `server/` 复制进发行版（路径可改，GUI 里也要同步改）：

```bash
mkdir -p ~/Lumine2
cp -r /mnt/c/path/to/Lumine2-SM75-GUI/server ~/Lumine2/server
cd ~/Lumine2/server
bash install.sh            # 创建 .venv 并安装依赖（较慢）
```

安装后自检：

```bash
.venv/bin/python -m sash.check_install
```

## 3. 下载模型权重

从 Lumine2 上游（Hugging Face）下载权重到 `~/model/Lumine2`，确认包含 `config.json` 与权重分片：

```bash
ls ~/model/Lumine2
```

> 权重不随本仓库分发；请遵守模型卡的许可与使用限制。

## 4. 注册 systemd 服务

```bash
cd ~/Lumine2/server
sudo bash ../packaging/install_server.sh --service-only   # 或手动执行下面两步
sudo cp ../packaging/lumine2-server.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now lumine2-server
systemctl status lumine2-server --no-pager
curl -s localhost:8000/health | head -c 200
```

服务默认把模型放在 GPU1（`CUDA_VISIBLE_DEVICES=1`）。单卡机器请改成 `0`。

## 5. 运行 GUI

两种方式：

- **EXE**：双击 `app/Lumine2-SM75-GUI.exe`；程序会请求 UAC 并以管理员身份运行（首次运行会在同目录生成 `gui_settings.json`）。
  解压后请保持 `app/` 与 `app/client/` 的相对位置：GUI 会自动调用 `app/client/Lumine2-client.exe`。
- **源码**：`cd client && powershell -ExecutionPolicy Bypass -File run_gui.ps1 -Admin`。

进入「环境」页 → “重新检测”，应看到 9 项 ✅：

```
WSL2 / Linux 发行版 / Server 源码 / Server venv / 模型权重 / CUDA GPU / systemd 服务 / 模型 /health / Client 解释器
```

若某项 ❌，按其“建议”列处理，常见如下：

| 现象 | 处理 |
|---|---|
| `Linux 发行版 ❌` | `wsl -l -q` 看名字；在「环境」页把发行版改成实际名称（如 `Ubuntu`） |
| `Server 源码 ❌` | 第 2 步的路径与 GUI 里 `Server 目录` 不一致 |
| `Server venv ❌` | 在 server 目录执行 `bash install.sh` |
| `模型权重 ❌` | 权重目录不对，或缺少 `config.json` |
| `CUDA GPU ❌` | 切换 SLI/更新驱动后执行 `wsl --shutdown` 再开 |
| `systemd 服务 ❌` | 第 4 步未执行，或服务名不是 `lumine2-server` |
| `/health ❌` | 服务刚启动需等 35–60 秒；看 `journalctl -u lumine2-server -n 50` |

## 6. 启动游戏 Client

1. 打开游戏，进入大世界（不要在登录/加载界面）。
2. 「游戏控制」选择游戏与任务、捕获后端（普通权限用 `wgc`，SYSTEM 用 `dxgi`）。
3. 需要 SYSTEM 权限时，用管理员启动 GUI，并勾选“以 SYSTEM 运行”。
4. 点“启动 Client”。GUI 会先确保模型服务就绪，再拉起客户端。

按 `Ctrl+F12` 停止。

## 7. 已知问题

- **WSL 空闲回收**：最后一个 WSL 会话结束约 1 分钟后整台 VM 会关闭，模型服务随之停止。GUI 在启动 Client 时会自动持有隐藏会话；命令行用户需保留一个 `wsl -d Ubuntu-24.04` 终端。
- **SLI**：开启时两张卡的显存显示为镜像值，且游戏渲染跨卡；建议在 NVIDIA 控制面板关闭 SLI。
- **TP2**：SM75 上不要设置 `TP_SIZE=2`。
- **CPU 温度**：无传感器时显示 `N/A`，这不是 bug。
