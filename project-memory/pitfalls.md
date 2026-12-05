# Lychee 已知坑点

区分已定位原因、当前环境观测和未覆盖平台；不把附近项目的 workaround 当成本项目事实。

## Linux 链接库与加载库不一致

- 现象：mcpp 的 Linux ELF 运行时闭包校验曾拒绝应用和测试产物，不能以“链接已成功”判断启动链路正常。
- 已定位：glib 链接选中的 2.88.3，加载却经活动环境找到 2.80.0；fontconfig 的 `.pc` 指向 `lib/x86_64-linux-gnu`，实际库在 `lib/`，链接可能落到宿主库。
- 已有处理：[mcpp.toml](../mcpp.toml) 在 Linux workspace 显式声明 glib/fontconfig；[build.mcpp](../build.mcpp) 的 `link_linux_xpkg_closure()` 从包目录推导 `lib/`，同时追加链接搜索路径与 rpath。
- 维护：升级依赖时一起核对两处，不复制本机绝对路径、不关闭闭包校验；链接参数确已变化而缓存仍旧时再做针对性重建。
- 验证入口：[构建与测试技能](../project-skills/lychee-build-and-test/SKILL.md) 的依赖/启动链路检查。

## macOS 测试图仍声明应用，但没有应用链接目标

- 已定位：mcpp 2026.11.27.1 的测试解析图保留 `app` 声明，同时实际链接只生成 `test` 目标；HuxerUI 0.5.5 原规则仍注册引用 `${mcpp.target_file:Lychee}` 的 macOS bundle 动作，导致测试构建报 unknown target。
- 项目通过 [manifest](../mcpp.toml) 的受支持 `patches` 字段回移 [规则修复](../patches/huxerui-0.5.5-test-program-graph.patch)：测试图仍编译资源、保留库元数据，但不为未链接的应用生成 bundle/core 产物；普通应用构建保持不变。iOS 的项目核心归档动作沿用相同的程序集合。
- 不删除模型/视口测试，不修改已安装 SDK，不把单纯移除 `--no-programs` 当成修复。macOS 最终结果以对应提交的实际 Actions 为准。

## GTK 4.16.13 在 linux-dmabuf v6 下启动崩溃

- 已定位：所选 GTK 4.16.13 将合成器公布的 `zwp_linux_dmabuf_v1` 版本原样传给 `wl_registry_bind`。当前 KWin 公布 v6，该版本不再发送 `main_device`；GTK 依赖该事件初始化反馈集合，随后在 `linux_dmabuf_tranche_done` 解引用空指针。崩溃发生在 GTK 初始化、进入绘画页之前，本地 core 与 Wayland 协议日志均指向此路径。
- 依赖层修复：给 GTK 包回移绑定版本上限（`MIN(version, 5)`），或整体升级到已限制版本的 GTK 及其兼容依赖；不能只换一个共享库。机制与上游证据见 [GTK 同类问题](https://github.com/niri-wm/niri/issues/4586)。当前 xim GTK 发布只有 4.16.13，Lychee 尚未携带该依赖修复。
- 临时运行：`GDK_BACKEND=x11 LIBGL_ALWAYS_SOFTWARE=1 mcpp run --toolchain llvm@23.1.6`。已在当前桌面观察到完整绘画页；这仅为进程级 X11/软件 GL 规避，不是默认配置或原生 Wayland 验收。当前包内 Mesa 还报告该 Intel GPU 需要 `INTEL_FORCE_PROBE`，不应靠强制启用未支持硬件作为产品修复。
- `Locale not supported` 与 GIO 的 `ELFCLASS32` 告警需分别核对所选 libc 的 locale 与插件架构/搜索路径；本次段错误的崩溃栈不在这些位置。不要通过屏蔽告警声称已修复。
- 不修改用户会话、合成器、默认工具链、已安装包或全局渲染设置来伪造通过；应用入口不强设 X11。

## 不支持的绘制路径会误导截图验收

- 当前环境曾在 GTK Cairo 路径观察到粉色标记或笔画未正常绘制；切换到可用的软件 GL 后完成点、线和裁切的实际验证。
- 纯模型与视口数学通过不能证明后端支持 `DrawCircle`、`StrokePath`、变换和裁切。
- 像素回归需确认实际渲染路径、等待真实绘制，并容忍抗锯齿差异；不能机械要求笔画边缘某个像素等于原始 RGB。
- 测试进程的渲染规避不等于默认产品配置，也不等于所有 GPU 或 Linux 会话都已通过。

## 历史按钮操作后失去快捷键目标

- 已复现的行为：按钮操作改变历史可用性，按钮随后被禁用时可能导致按键不再送达工作区。
- 已有处理：[app.cppm](../src/app.cppm) 的 `HistoryControls` 在操作后调用画布 `ViewHandle::RequestFocus()`；画布可聚焦，按键由工作区拦截。
- 回归：通过按钮撤销最后一笔或清空后，不重新点击画布，立即使用快捷键恢复；不能只从一直聚焦的画布测试键盘。
- 原生输入修改还需验证 Esc 取消后抬起不提交，且保留原重做分支；模型用例只覆盖其中的文档语义。

## Android CI 找不到已创建的 AVD

- 已观测：模拟器日志报告 `Unknown AVD name [lychee-ci]`，并在默认用户目录找不到对应 `.ini`；此时 APK 已通过校验，不能据此归因于 KVM 或 GPU。
- [移动端工作流](../.github/workflows/mobile.yml) 在同一步为创建与启动固定 `ANDROID_USER_HOME`、`ANDROID_AVD_HOME` 和 AVD 的 `--path`，并先通过 `-list-avds` 确认发现结果；不依赖不同 SDK 工具一致推导默认目录。
- [打包助手](../.github/scripts/package_mobile.py) 同时监督 ADB 子进程和模拟器存活状态。模拟器提前退出即停止等待；日志采集和清理失败保留原始错误，不用后续超时覆盖根因。

## iOS 核心归档混入非当前链接对象

- 已定位：HuxerUI 0.5.5 的 iOS 核心归档动作递归扫描整个 `obj/`，会混入另一个依赖上下文或增量构建遗留对象。实际 Xcode 链接曾在同一核心归档内报告约 2,600 个重复符号。
- 本项目的平台适配从当前程序的 Ninja 最终链接边读取对象集合，按编译数据库定位并排除由 UIKit 壳另行编译的入口；不按对象文件名去重，也不通过删除缓存或忽略重复符号掩盖问题。
- HuxerUI 仍拥有源码选择、composable 转换、资源编译和框架链接配置。当前链接边是归档输入的依据；新增依赖或源文件不能另维护一份手写列表。
- 模拟器与真机归档必须各自经过实际 Xcode 链接；Linux 上的输入集合回归不能代替 Apple 平台验收。

## iOS 模拟器必须与构建所选 Xcode / SDK 配对

- 已观测：失败任务使用 Xcode 16.4 / iPhoneSimulator 18.5 构建，却按宿主全量运行时名称排序选中只在 iOS 26.x 提供的 iPhone 17 Pro。该选择不符合构建 SDK；原诊断缺少安装器日志，不能据此断言它已证明安装超时的全部原因。
- 打包助手为构建与烟测固定同一个 `DEVELOPER_DIR`，核对 bundle 的 `DTSDKName`，按 Xcode 的运行时配对记录或同一 SDK 主次版本选择可用 iPhone，并创建专用临时设备；不会复用或关闭用户设备。
- 安装前等待启动和应用注册服务；失败时先保留 simctl / 安装服务日志，再关闭并删除本次创建的设备。诊断与清理失败不覆盖原始异常；安装超时仍为 90 秒，不靠增加时限或重试冒充修复。真实模拟器启动和真机 unsigned 归档仍以对应提交的 Actions 为准。
