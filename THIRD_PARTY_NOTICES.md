# Third-party notices

本项目以 Apache-2.0 发布，但**不包含**以下组件的源码副本全部内容；运行时依赖各自的许可证。
发布 zip 中的 EXE 由 PyInstaller 打包，内含下列 Python 包。

| 组件 | 版本（构建时） | 许可证 | 说明 |
|---|---|---|---|
| Lumine 2（server/ 与 client/ 派生自上游） | 上游 main | Apache-2.0 | 见 `NOTICE`；上游版权归 LumineResearch |
| PySide6 / Qt for Python | 6.12.x | LGPL-3.0（Qt 为 LGPLv3/GPLv3/商业） | 动态链接；如需替换 Qt 库，可用同版本官方 wheel 中的 DLL 覆盖 `app/_internal/PySide6` 下同名文件 |
| psutil | 7.x | BSD-3-Clause | 进程与系统指标 |
| PyInstaller | 6.22.x | GPL-2.0-or-later，附**打包例外条款** | 允许将脚本打包为专有/其他许可的可执行文件 |
| FastAPI / Uvicorn / Starlette | 见 server 依赖 | MIT / BSD-3-Clause | HTTP 服务 |
| PyTorch | 2.12 + cu130 | BSD-3-Clause | 推理运行时 |
| Transformers / safetensors / tokenizers | 见 server 依赖 | Apache-2.0 | 模型加载 |
| Triton（若启用） | 见 server 依赖 | MIT | 仅在受支持的平台上使用 |
| NVIDIA CUDA 运行库 | 随 PyTorch wheel | NVIDIA CUDA Toolkit EULA | 不单独分发 |
| Lumine2 模型权重 | 上游 Hugging Face | 见模型卡 | **不随本仓库分发** |
| 游戏画面/角色/商标（《原神》等） | — | 归 miHoYo 等权利人 | 仓库与截图中不含游戏资源文件 |

## 关于 Qt/LGPL 的合规说明

- PySide6 以 **LGPL-3.0** 授权，本项目**动态链接** Qt 库（DLL 独立文件，未静态编译进 EXE）。
- 用户有权替换 `app/_internal/PySide6/` 下的 Qt DLL 为自己编译的同版本库。
- 本项目未修改 Qt 源码；如修改，需按 LGPL 提供修改后的源码。
- 完整许可证文本随 PySide6 wheel 分发（`PySide6/Qt/lib` 附近的 `LICENSE*` 文件），也可从 https://www.qt.io/licensing 获取。

## 关于 PyInstaller 的打包例外

PyInstaller 的 GPL 附带例外条款，明确允许将使用 PyInstaller 打包的程序以任何许可证发布（包括闭源）。
因此 `app/Lumine2-SM75-GUI.exe` 不受 GPL 传染，仍按本项目 Apache-2.0 发布。

## 关于模型权重

模型权重由上游单独发布，**不在本仓库或 Release 资产中**。下载与使用须遵守其模型卡上的许可与使用限制；
本项目仅提供加载与推理代码。

## 关于游戏

本项目不包含任何游戏文件、素材或破解内容。自动化操作可能违反游戏服务条款，请自行评估风险。
