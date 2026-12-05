# Lychee

Lychee is a desktop drawing application built with C++23 Modules, HuxerUI, and mcpp.

一个使用 C++23 Modules、HuxerUI 与 mcpp 的桌面绘画应用。当前专注于单工作区的基础绘画，不是完整的图像编辑器。

[源码](https://github.com/FarnaHerry/Lychee) · [CI 运行记录](https://github.com/FarnaHerry/Lychee/actions/workflows/ci.yml) · [Releases](https://github.com/FarnaHerry/Lychee/releases) · [发布运行记录](https://github.com/FarnaHerry/Lychee/actions/workflows/release.yml)

> **数据丢失警告：画作只保存在内存中。当前没有保存、自动恢复或导出功能；关闭窗口或退出进程后，当前工作区及撤销历史都会丢失。请勿用于需要保留的作品。**

## 当前功能

- 在白色纸面上点按画圆点，按住主按键拖动绘制连续笔画，笔画使用圆形端点和连接。
- 六种画笔颜色，笔宽为 1–40 文档像素。
- 撤销、重做，以及可以撤销的清空操作；提交新笔画或清空非空文档会截断原来的重做分支。
- 固定 1200 × 800 文档，纸面随窗口可用区域等比缩放、居中，纸外内容被裁切；工具组可换行。
- 界面提供英文和中文资源，以及当前会话不保存的提示。

| 操作 | 快捷键 |
| --- | --- |
| 撤销 | `Ctrl+Z` / `Meta+Z` |
| 重做 | `Ctrl+Shift+Z` / `Meta+Shift+Z`，或 `Ctrl+Y` / `Meta+Y` |
| 取消尚未提交的笔画 | `Esc` |

macOS 的 `Meta` 对应 Command。活动笔画期间不执行撤销、重做或清空；取消笔画不会删除已有画作。

## 平台与限制

仓库当前只有 Linux、Windows 和 macOS 平台壳。**Android、iOS 和 Web 尚不受本应用支持**；manifest 中残留的相关配置不代表可构建、可打包或已发布。

- 尚无文件读写、导入/导出、多文档或图层；当前缩放是适配窗口，不是交互式缩放或平移工具。
- 原生 Wayland 启动仍有已知问题；不能把其他显示/渲染路径的结果当作 Wayland 验收。Linux 运行时还依赖可用的 GTK/图形环境，详见[已知坑点](project-memory/pitfalls.md)。
- Windows、macOS 平台壳存在，但不据此声明已完成本项目的实机绘画验收。
- 模型和视口测试不覆盖原生指针捕获、快捷键、GPU 绘制或全部桌面环境；CI 成功也不等于这些交互均已验收。

## 环境要求

需要 Git、可联网获取依赖的 mcpp，以及当前桌面平台的开发环境。本项目使用 C++23 Modules，不以系统任意版本的 C++ 编译器兼容性作保证。

- CI 固定 **mcpp 2026.11.27.1**；本地建议使用相同版本。安装与版本选择见 [mcpp 官方入门](https://github.com/mcpp-community/mcpp/blob/v2026.11.27.1/docs/01-getting-started.md)，安装后用 `mcpp --version` 核对。
- manifest 当前声明 `huxerui.huxerui = "0.5.5"`，测试依赖为 `mcpplibs.mtest = "0.11.3"`；后续以 [mcpp.toml](mcpp.toml) 为准。
- mcpp 负责依赖与工具链解析，HuxerUI 的构建规则负责 composable 转换及资源编译；不要绕过 [build.mcpp](build.mcpp) 手动编译模块或生成资源。

| 原生构建平台 | 对应 CI 环境 | LLVM | 额外环境 |
| --- | --- | --- | --- |
| Linux x86_64 | Ubuntu 24.04 | 23.1.6 | GTK 4 桌面与可用图形会话；构建依赖由 mcpp/HuxerUI 规则解析 |
| Windows x86_64 | Windows Server 2022 runner | 23.1.6 | Visual Studio 2022 C++ 开发工具与 Windows SDK（MSVC ABI） |
| macOS arm64 | macOS 15 runner | 23.1.3 | Xcode Command Line Tools 与 macOS SDK |

这些是自动化的目标组合，不是全部操作系统版本的兼容性承诺，也不表示已通过实际 Actions 运行。工具链选择方式见 [mcpp 工具链文档](https://github.com/mcpp-community/mcpp/blob/v2026.11.27.1/docs/20-toolchains.md)。

## 获取、构建和运行

先按上述官方文档安装 mcpp，然后在当前原生桌面环境执行：

```bash
git clone https://github.com/FarnaHerry/Lychee.git
cd Lychee
mcpp --version
```

下面命令用于 Linux/Windows；**macOS 请将所有命令中的 `llvm@23.1.6` 换成 `llvm@23.1.3`**。初次运行可能下载工具链与依赖，不要因为等待下载就删除缓存或切换全局工具链。

```bash
mcpp build --toolchain llvm@23.1.6
mcpp run --toolchain llvm@23.1.6
```

`mcpp run` 会构建并启动当前平台的应用，需要图形桌面。若机器以前配置过不同目标，请为下文所有 build/run/test 命令附加一致的原生目标：Linux 为 `--target x86_64-linux-gnu`，Windows 为 `--target x86_64-windows-msvc`，macOS 为 `--target aarch64-macos`；不要混用不同 ABI 的输出。

只需查看启动描述而不打开窗口时，可使用：

```bash
mcpp run --toolchain llvm@23.1.6 --print-launch --message-format json
```

该命令仍可能构建；输出启动描述不代表已经启动或验收了 GUI。

## 测试

从仓库根目录运行两个现有测试文件（macOS 同样替换 LLVM 版本）：

```bash
mcpp test drawing --toolchain llvm@23.1.6
mcpp test canvas --toolchain llvm@23.1.6
```

- [`test_drawing.cpp`](tests/test_drawing.cpp)：笔画提交/取消、历史边界、撤销/重做、清空、分支及画笔参数。
- [`test_canvas.cpp`](tests/test_canvas.cpp)：纸面缩放、居中、留白、坐标反变换与空间塌缩。

这些是模型与视口数学测试，不会替代真实窗口里的绘画、焦点和快捷键检查。修改代码前先读[开发规范](AGENTS.md)及[构建与测试技能](project-skills/lychee-build-and-test/SKILL.md)。

## CI 与下载包

[CI 配置](.github/workflows/ci.yml)在 `main` 推送、面向 `main` 的 PR 及手动运行时，调用[可复用桌面工作流](.github/workflows/desktop.yml)；[标签发布工作流](.github/workflows/release.yml)调用同一工作流。三行均执行构建、`drawing`/`canvas` 测试和打包检查，因此普通 CI 也会覆盖打包流程。

| 平台/架构 | Actions artifact 名称 | 内含的发行归档名 |
| --- | --- | --- |
| Linux x86_64 | `Lychee-linux-x86_64` | `Lychee-{version}-linux-x86_64.tar.gz` |
| Windows x86_64 | `Lychee-windows-x86_64` | `Lychee-{version}-windows-x86_64.zip` |
| macOS arm64 | `Lychee-macos-arm64` | `Lychee-{version}-macos-arm64.tar.gz` |

`{version}` 是 manifest 版本，不含标签的 `v` 前缀。每个 artifact 应只包含一个非空归档；发行归档携带根级 `LICENSE`、`NOTICE` 和 `licenses/HuxerUI.txt`，不得只取出可执行文件而丢弃资源、运行库或许可文件。这里只约定三种便携归档，不承诺其他安装包格式。

macOS 包**没有 Developer ID 发行签名，也未经 Apple 公证**（unsigned / non-notarized）；不保证 Gatekeeper 允许直接打开。请先核对来源与校验和，不要把它当作已签名、公证的正式安装包。Linux 的构建环境也不代表所有发行版或图形后端均可运行。

查看实际 [Actions 记录](https://github.com/FarnaHerry/Lychee/actions)和 [Releases](https://github.com/FarnaHerry/Lychee/releases)确认是否已有成功运行或可下载版本；本文不声明 CI 已通过或二进制已经发布。成功发布时，Release 除三个归档外还会提供 `SHA256SUMS`，下载后应先核对 SHA-256。

## 维护者发布步骤

1. 在 [mcpp.toml](mcpp.toml) 中更新 `[package].version`，例如 `X.Y.Z`，并完成相关变更。
2. 将待发布提交合入并推送到 `main`，等待**该提交**的 CI 三个平台全部成功；不要以其他提交或仅本地测试成功代替。
3. 在这个已通过 CI 的提交上创建并推送严格匹配的 `vX.Y.Z` 标签（将下例的 `X.Y.Z` 替换为真实版本号）：

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

4. 标签触发 Release 后，会核对标签与 manifest 版本，再调用同一桌面流程重新构建、测试和打包。只有三个包均成功且文件名齐全，才生成 `SHA256SUMS` 并发布 Release；单个平台失败不应公开不完整的发行版。
5. 核对发布运行及 Release 的三个包、校验文件和许可通知。本流程不会覆盖同名 Release；上传失败留下草稿时，先保留诊断信息，只删除尚未公开的同名草稿，再重跑发布。若修复需要改动源码，使用新的版本和标签，不改写旧标签或覆盖已公开的 Release。

## 项目指引与许可

- [开发规范](AGENTS.md)、[项目共享记忆](project-memory/README.md)、[架构与能力边界](project-memory/architecture.md)、[已知坑点](project-memory/pitfalls.md)。
- 项目技能：[绘图](project-skills/lychee-drawing/SKILL.md)、[UI](project-skills/lychee-ui/SKILL.md)、[构建与测试](project-skills/lychee-build-and-test/SKILL.md)；保留的[官方 HuxerUI 应用开发技能](.agents/skills/huxerui-app-development/SKILL.md)。
- Lychee 原创应用贡献采用 [Apache License 2.0](LICENSE)，Copyright 2026 Lychee contributors。来源归属见 [NOTICE](NOTICE)。
- 本项目使用 HuxerUI，并保留/改编其应用模板和开发技能材料。当前所选 HuxerUI 0.5.5 的实际 `LICENSE` 包含 **MIT License 与 Unicode License V3**，已原样保存在 [licenses/HuxerUI.txt](licenses/HuxerUI.txt)；其 manifest 却标为 Apache-2.0，二者不一致，不能据元数据把第三方材料改按 Apache-2.0 授权。
- 上述应用协议不重新许可第三方代码、模板、技能、数据或随包运行库。其各自协议及归属通知继续适用；分发其他依赖时也须保留相应许可，不能以这三个文件替代所有依赖自身的通知。
