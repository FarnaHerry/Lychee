# Lychee

Lychee is a cross-platform drawing application built with C++23 Modules, HuxerUI, and mcpp.

一个使用 C++23 Modules、HuxerUI 与 mcpp 的跨平台绘画应用。当前专注于单工作区的基础绘画，不是完整的图像编辑器。

[源码](https://github.com/FarnaHerry/Lychee) · [下载与软件仓库](https://farnaherry.github.io/Lychee/) · [CI](https://github.com/FarnaHerry/Lychee/actions/workflows/ci.yml) · [Releases](https://github.com/FarnaHerry/Lychee/releases) · [Pages 部署](https://github.com/FarnaHerry/Lychee/actions/workflows/pages.yml)

> **数据丢失警告：画作只保存在内存中。当前没有保存、自动恢复或导出功能；关闭窗口或退出进程后，当前工作区及撤销历史都会丢失。请勿用于需要保留的作品。**

## 当前功能

- 在白色纸面上点按画圆点，按住主按键拖动绘制连续笔画，笔画使用圆形端点和连接。
- 六种画笔颜色，笔宽为 1–40 文档像素。
- 撤销、重做，以及可以撤销的清空操作；提交新笔画或清空非空文档会截断原来的重做分支。
- 固定 1200 × 800 文档，纸面随窗口可用区域等比缩放、居中，纸外内容被裁切；窄窗口精简说明、重排工具组，工具区可滚动，不将整页画布放入滚动容器。
- 外观可选跟随系统、浅色或深色，默认跟随系统；切换不改变白色纸面、画笔颜色、当前画作及撤销历史。外观选择仅在本次运行中保留。
- 界面提供英文和中文资源，以及当前会话不保存的提示。

| 操作 | 快捷键 |
| --- | --- |
| 撤销 | `Ctrl+Z` / `Meta+Z` |
| 重做 | `Ctrl+Shift+Z` / `Meta+Shift+Z`，或 `Ctrl+Y` / `Meta+Y` |
| 取消尚未提交的笔画 | `Esc` |

macOS 的 `Meta` 对应 Command。活动笔画期间不执行撤销、重做或清空；取消笔画不会删除已有画作。

## 平台与限制

仓库包含 Linux、Windows、macOS、Android 与 iOS 平台壳。桌面与移动端 CI/Release 契约见下文，实际成功状态以对应 Actions 为准。GitHub Pages 是下载与软件仓库站点，**不是 Web 版绘画应用**。

- 尚无文件读写、导入/导出、多文档或图层；当前缩放是适配窗口，不是交互式缩放或平移工具。
- 所选 GTK 4.16.13 在提供 linux-dmabuf v6 的原生 Wayland 环境中会于初始化阶段崩溃，尚无随项目交付的依赖修复；已验证的进程级临时启动命令见[已知坑点](project-memory/pitfalls.md#gtk-41613-在-linux-dmabuf-v6-下启动崩溃)。不能把 X11/软件渲染结果当作 Wayland 验收。
- Windows、macOS 平台壳存在，但不据此声明已完成本项目的实机绘画验收。
- 模型和视口测试不覆盖原生指针捕获、快捷键、GPU 绘制或全部桌面环境；CI 成功也不等于这些交互均已验收。

## 环境要求

需要 Git、可联网获取依赖的 mcpp，以及目标平台的开发环境。本项目使用 C++23 Modules，不以系统任意版本的 C++ 编译器兼容性作保证。

- CI 固定 **mcpp 2026.11.27.1**；本地建议使用相同版本。安装与版本选择见 [mcpp 官方入门](https://github.com/mcpp-community/mcpp/blob/v2026.11.27.1/docs/01-getting-started.md)，安装后用 `mcpp --version` 核对。
- manifest 当前声明 `huxerui.huxerui = "0.5.5"`，测试依赖为 `mcpplibs.mtest = "0.11.3"`；后续以 [mcpp.toml](mcpp.toml) 为准。
- mcpp 负责依赖与工具链解析，HuxerUI 的构建规则负责 composable 转换及资源编译；不要绕过 [build.mcpp](build.mcpp) 手动编译模块或生成资源。

| 原生构建平台 | 对应 CI 环境 | LLVM | 额外环境 |
| --- | --- | --- | --- |
| Linux x86_64 | Ubuntu 24.04 | 23.1.6 | GTK 4 桌面与可用图形会话；构建依赖由 mcpp/HuxerUI 规则解析 |
| Windows x86_64 | Windows Server 2022 runner | 23.1.6 | Visual Studio 2022 C++ 开发工具与 Windows SDK（MSVC ABI） |
| macOS arm64 | macOS 15 runner | 23.1.3 | Xcode Command Line Tools 与 macOS SDK |
| Android arm64 / x86_64 模拟器 | Ubuntu 24.04 | 23.1.6 | JDK 17、Android SDK 36、NDK 29、可用 KVM；具体版本见移动端工作流 |
| iOS arm64 / arm64 模拟器 | macOS 15 | 23.1.3 | Apple Silicon、Xcode 与可用 iPhone 模拟器运行时 |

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
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

- [`test_drawing.cpp`](tests/test_drawing.cpp)：笔画提交/取消、历史边界、撤销/重做、清空、分支及画笔参数。
- [`test_canvas.cpp`](tests/test_canvas.cpp)：纸面缩放、居中、留白、坐标反变换与空间塌缩。
- Python 回归覆盖分发边界、移动端烟测失败处理，以及 iOS 核心归档的当前链接输入选择；不替代真实模拟器启动。

这些是模型与视口数学测试，不会替代真实窗口里的绘画、焦点和快捷键检查。修改代码前先读[开发规范](AGENTS.md)及[构建与测试技能](project-skills/lychee-build-and-test/SKILL.md)。

## CI 与下载包

[CI](.github/workflows/ci.yml) 在 `main` 推送、PR 和手动运行时调用[桌面工作流](.github/workflows/desktop.yml)及[移动端工作流](.github/workflows/mobile.yml)。桌面运行 `drawing`/`canvas` 测试并打包，Android 使用独立的 x86_64 模拟器 APK 安装/启动烟测，iOS 构建并启动 arm64 模拟器应用。普通 CI 不需要发行签名 Secrets；Android CI 包使用开发签名，不可当作正式发行包。

移动端工作流也可单独手动运行，默认仍为不使用发行密钥的 CI 模式。维护者可在 `main` 上验证发行打包与签名：

```bash
gh workflow run mobile.yml --ref main -f release=true
```

该模式只上传 Actions artifacts，不创建标签、不公开 GitHub Release，也不更新稳定软件仓库。

| 平台/架构 | Actions artifact 名称 | 内含的发行归档名 |
| --- | --- | --- |
| Linux x86_64 | `Lychee-linux-x86_64` | `Lychee-{version}-linux-x86_64.tar.gz` |
| Windows x86_64 | `Lychee-windows-x86_64` | `Lychee-{version}-windows-x86_64.zip` |
| macOS arm64 | `Lychee-macos-arm64` | `Lychee-{version}-macos-arm64.tar.gz` |
| Debian / Ubuntu amd64 | `Lychee-linux-packages` | `Lychee-{version}-linux-amd64.deb` |
| Fedora / RPM x86_64 | `Lychee-linux-packages` | `Lychee-{version}-linux-x86_64.rpm` |
| Android arm64 | `Lychee-android-arm64`（Release 模式） | `Lychee-{version}-android-arm64.apk` |
| iOS arm64 | `Lychee-ios-arm64-unsigned`（Release 模式） | `Lychee-{version}-ios-arm64-unsigned.ipa` |

`{version}` 是 manifest 版本，不含标签的 `v` 前缀。发行包携带 `LICENSE`、`NOTICE` 和 HuxerUI 许可通知；移动端位于 `Legal/` 资源中。不要只取出可执行文件而丢弃资源、运行库或许可文件。诊断日志和模拟器截图只留在 Actions artifacts，不进入公开 Release。

macOS 包**没有 Developer ID 发行签名，也未经 Apple 公证**（unsigned / non-notarized）；不保证 Gatekeeper 允许直接打开。请先核对来源与校验和，不要把它当作已签名、公证的正式安装包。Linux 的构建环境也不代表所有发行版或图形后端均可运行。

Android Release 使用专用长期密钥签名，校验 APK 中的应用 ID、版本、arm64 架构、资源与签名证书；不上传 Google Play。后续更新必须使用同一签名密钥。

iOS Release 是真实 arm64 真机归档生成的 **unsigned IPA**；必须自行使用合适的 Apple 证书与描述文件签名后侧载，不能在普通 iPhone/iPad 上直接安装，也不上传 App Store 或 TestFlight。模拟器构建成功不能替代真机签名与触控验收。

查看 [Actions](https://github.com/FarnaHerry/Lychee/actions) 与 [Releases](https://github.com/FarnaHerry/Lychee/releases) 确认实际结果；本文不声明全部平台已通过或首个版本已经发布。完整 Release 提供七个发行文件和 `SHA256SUMS`，下载后应先核对 SHA-256。

## GitHub Pages 与 Linux 软件仓库

站点：**https://farnaherry.github.io/Lychee/**。安装命令及公开签名指纹以站点为准；公开密钥同时提交于 [website/lychee.asc](website/lychee.asc)，可独立核对。

- APT：`https://farnaherry.github.io/Lychee/apt`，发行名 `stable`、组件 `main`、架构 `amd64`；用专用 keyring 的 `signed-by` 验证 `InRelease`，不使用 `trusted=yes` 或全局 `apt-key`。
- RPM：配置文件 `https://farnaherry.github.io/Lychee/rpm/lychee.repo`，同时启用 `gpgcheck=1` 和 `repo_gpgcheck=1`；RPM 包及 `repomd.xml` 均有签名。
- 只从公开、非预发布的稳定 Release 收录 deb/rpm；先验证 Release 的 `SHA256SUMS`，再生成索引。历史稳定版本保留。首次稳定 Release 前显示尚无版本，并发布真实签名的空仓库，不提供伪造安装包。
- [Pages 工作流](.github/workflows/pages.yml) 覆盖站点更新、公开 Release 更新和手动部署；标签流程在公开稳定 Release 后显式调用它。包更新不依赖 `GITHUB_TOKEN` 产生的事件再次触发其他工作流。
- GitHub Pages 有站点容量限制；构建超过 950 MiB 会拒绝部署，需要迁移仓库存储，而不是静默丢弃旧版本或签名检查。

### 维护者的签名 Secrets

Android 使用 `ANDROID_KEYSTORE_BASE64`、`ANDROID_KEYSTORE_PASSWORD`、`ANDROID_KEY_ALIAS`、`ANDROID_KEY_PASSWORD`。软件仓库使用 `REPOSITORY_GPG_PRIVATE_KEY` 与 `REPOSITORY_GPG_PASSPHRASE`；导入后必须匹配已提交的公开密钥。私钥不进入 Git、下载页或发行包。

缺少 Android 密钥时标签发布失败，不退回 debug 签名；缺少或不匹配仓库密钥时 Pages 部署失败，不发布 unsigned 索引。安全备份这些长期密钥，普通 CI 重跑和版本更新不得重新生成签名身份；密钥轮换需要另行迁移客户端信任。iOS 当前分发方式不需要 Apple Secrets。

## 维护者发布步骤

1. 在 [mcpp.toml](mcpp.toml) 中更新 `[package].version`，例如 `X.Y.Z`，并完成相关变更。
2. 将待发布提交合入并推送到 `main`，等待**该提交**的桌面与移动端 CI 全部成功；不要以其他提交或仅本地测试成功代替。
3. 在这个已通过 CI 的提交上创建并推送严格匹配的 `vX.Y.Z` 标签（将下例的 `X.Y.Z` 替换为真实版本号）：

   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

4. 标签触发后先核对版本，再复用桌面及移动端流程。三个桌面归档、deb/rpm、Android 签名 APK 和 iOS unsigned IPA 全部成功且文件名精确齐全，才生成 `SHA256SUMS`、上传草稿并公开；失败时不发布不完整版本。
5. 核对七个发行文件、校验文件和许可通知；稳定版公开后还要确认 Pages 的 APT/RPM 更新成功。流程不覆盖同名 Release；上传失败留下草稿时先保留诊断，只删除尚未公开的同名草稿后重跑。修复代码时使用新版本与标签，不改写旧标签或覆盖公开版本。

## 项目指引与许可

- [开发规范](AGENTS.md)、[项目共享记忆](project-memory/README.md)、[架构与能力边界](project-memory/architecture.md)、[已知坑点](project-memory/pitfalls.md)。
- 项目技能：[绘图](project-skills/lychee-drawing/SKILL.md)、[UI](project-skills/lychee-ui/SKILL.md)、[构建与测试](project-skills/lychee-build-and-test/SKILL.md)；保留的[官方 HuxerUI 应用开发技能](.agents/skills/huxerui-app-development/SKILL.md)。
- Lychee 原创应用贡献采用 [Apache License 2.0](LICENSE)，Copyright 2026 Lychee contributors。来源归属见 [NOTICE](NOTICE)。
- 本项目使用 HuxerUI，并保留/改编其应用模板和开发技能材料。当前所选 HuxerUI 0.5.5 的实际 `LICENSE` 包含 **MIT License 与 Unicode License V3**，已原样保存在 [licenses/HuxerUI.txt](licenses/HuxerUI.txt)；其 manifest 却标为 Apache-2.0，二者不一致，不能据元数据把第三方材料改按 Apache-2.0 授权。
- 上述应用协议不重新许可第三方代码、模板、技能、数据或随包运行库。其各自协议及归属通知继续适用；分发其他依赖时也须保留相应许可，不能以这三个文件替代所有依赖自身的通知。
