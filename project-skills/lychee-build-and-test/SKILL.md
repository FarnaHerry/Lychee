---
name: lychee-build-and-test
description: 修改 Lychee 构建、依赖、模块图、平台入口、测试、打包或 CI/Release，以及选择修改后的最小验证范围时使用。
---

# 构建、平台与验证

命令从仓库根执行；先读取 [mcpp.toml](../../mcpp.toml)、[build.mcpp](../../build.mcpp) 与所改代码，不切换用户工具链。
HuxerUI 相关流程另读官方 [C++ Modules 与 mcpp](../../.agents/skills/huxerui-app-development/references/cpp-modules-and-mcpp.md)。

## 构建边界

- 依赖声明、解析记录和当前构建实际选中的包/SDK共同用于核实版本；公共 API 以选中的实现和公开契约为准。
- 保持 `[build] sources = []`，由 `huxerui.rules::configure` 管理 composable 转换、源码选择、资源编译和应用注册。
- 不把原始 `src/` 和转换输出同时加入编译；不手改 `.huxerui/generated/`、`target/` 或解析生成的 `mcpp.lock`。
- `resources = "resources"` 当前由构建程序传给规则；不要误以为 manifest 缺少同名元数据就没有资源管线。
- Linux 的 glib/fontconfig workspace 声明与 `link_linux_xpkg_closure()` 是配套设置，改一处必须核对另一处；原因见 [坑点](../../project-memory/pitfalls.md)。
- 平台壳包含 Linux、Windows、macOS、Android 和 iOS；移动端构建、启动及签名契约见 [mobile.yml](../../.github/workflows/mobile.yml)。Pages 是下载与软件仓库站点，不是 Web 绘画应用。
- 保留现有增量构建；模块图或链接缓存确有失效证据时再做针对性重建，不默认 `mcpp clean`，不删除全局缓存。
- 打包参数先查安装版本的 CLI 帮助和现有平台配置；没有验收过的包格式、签名和平台不得写成支持。

## 最小检查选择

完成所有修改后再运行适用检查；用户明确指定的命令和边界优先。下面不是每次都要全跑的清单。

| 改动 | 检查 |
| --- | --- |
| 纯文档/技能 | 校验相对链接、入口引用、技能 frontmatter 和篇幅，核对源码事实与命令；不为文字改动重新编译应用 |
| 保持行为的重构、接口或导入调整 | `mcpp build`，并检查受影响调用方均完成迁移 |
| 笔画/历史行为 | `mcpp test drawing`；画布是其调用方，另跑 `mcpp test canvas` |
| 视口映射行为 | `mcpp test canvas`；涉及输入或绘制还要真实窗口验证 |
| UI、画笔控件、历史键盘行为 | `mcpp build`；涉及文档/画布行为时跑上述相关测试，并按 UI/绘图技能操作真实窗口 |
| 依赖、构建规则或平台入口 | `mcpp build`，运行受影响测试；启动链路另用下方命令检查并实际启动受影响平台 |

```bash
# 构建并取得启动描述；不是启动 GUI，也不是原生交互验收。
mcpp run --print-launch --message-format json

# 启动当前平台的应用，UI 改动需实际操作。
mcpp run
```

- 测试按文件名模式选择：模型是 `drawing`，视口是 `canvas`；当前测试使用 `mcpplibs.mtest` 的 `UTest`，不写独立 `main`。
- 新测试只覆盖真实边界或用户要求，保持确定性和隔离，不把模型断言误称为指针、快捷键或 GPU 测试。
- 验证请求点名的每个边界。失败定位根因后修复并重新运行受影响检查；无关既有失败单独报告，不顺手改动。
- GUI 验证使用应用的实际资源和启动环境；隔离显示服务器须为测试自建，不复用或关闭用户会话。
- 结果注明命令、通过/失败、实际平台与显示/渲染路径；已知 Wayland/渲染限制见坑点，不能以换环境掩盖未覆盖项。

## CI 与 Release

- [ci.yml](../../.github/workflows/ci.yml) 调用 [desktop.yml](../../.github/workflows/desktop.yml) 与 [mobile.yml](../../.github/workflows/mobile.yml)：桌面构建和模型/视口测试、Android 与 iOS 构建/启动烟测，以及发行包结构检查。Python 分发边界测试由同一 CI 执行。
- [release.yml](../../.github/workflows/release.yml) 仅由与 manifest 版本匹配的 `v*` 标签触发；三个桌面归档、deb、rpm、Android 签名 APK、iOS 明确标记 unsigned 的 IPA 齐全后生成 `SHA256SUMS`，先上传草稿再公开。
- 版本更新、发布和失败草稿处理见 [README](../../README.md)。不得覆盖已公开的 Release 或重写标签；需要代码修复时使用新版本，避免在旧标签上伪造修复。
- 修改工作流后先运行 `actionlint` 和相关打包助手的定向检查；原生平台证据来自实际 Actions 运行，不能以本地 YAML 解析替代。
- 发行包必须携带应用协议与第三方许可通知；Apache-2.0 不替代所携依赖各自的许可。
- [pages.yml](../../.github/workflows/pages.yml) 在站点更新、公开 Release 更新和手动运行时重建；标签发布通过可复用调用显式更新 Pages，不依赖 `GITHUB_TOKEN` 创建的事件再次触发工作流。
- APT/RPM 仅收录经过校验的公开稳定 Release，保留历史版本；仓库元数据与 RPM 包使用专用 GPG 密钥签名。私钥和 Android 长期签名密钥只进入 Actions Secrets，公开密钥见 [website/lychee.asc](../../website/lychee.asc)。不得为重跑生成新的发行签名身份。
