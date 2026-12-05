# Lychee 架构与能力边界

## 当前能力

- 单工作区绘画：点按圆点、连续拖动画线，六种画笔色，笔宽 1–40 文档像素。
- 撤销、重做、可撤销清空；Ctrl 或 Meta 加 Z 撤销，加 Shift+Z 或 Y 重做；Esc 取消活动笔画。
- 固定 1200 × 800 文档，纸面随可用区域等比缩放、居中；按 `UseViewportClass()` 精简窄窗说明和间距。工具组使用 `Flow` 换行，长说明随工具区滚动；工具区与画布按 1:3 分配剩余高度，短横窗也为画布保留空间，底部显示简短未保存提示。
- 外观默认跟随系统，也可显式选浅色或深色；`App` 持有本次运行的可选亮度覆盖，并从对应 Material 主题工厂构建完整主题。白纸和笔画属于文档内容，不随 UI 换色。
- 画作仅存内存，没有保存、恢复或导出入口；关闭窗口丢弃当前工作区。界面已有中英文会话提示。

这些是当前实现，不是持久化、多文档、图层或移动端能力承诺。

## 模块与构建

| 位置 | 职责 |
| --- | --- |
| [src/app.cppm](../src/app.cppm)，模块 `app` | `App` 持有外观选择，`Workspace` 持有文档与画笔状态；外观、画笔、历史、画布与状态组件组装 UI；`HandleHistoryKey` 处理按键 |
| [src/drawing.cppm](../src/drawing.cppm)，模块 `lychee.drawing` | `Stroke`、`Drawing`、活动笔画和编辑历史；使用 HuxerUI 的颜色、点和路径类型，但不持有节点或磁盘资源 |
| [src/canvas.cppm](../src/canvas.cppm)，模块 `lychee.canvas` | `PaperSize`、`CanvasViewport`、`FitCanvas`、`PaintDrawing` 与 `DrawingInput::Extension` |
| [build.mcpp](../build.mcpp) | Linux 库闭包设置、iOS 当前链接闭包的核心归档适配，以及 `huxerui.rules::configure({.resources = "resources"})` |
| [resources/strings/](../resources/strings/) | 英文默认资源与中文覆盖；生成 `app.resources` 供 UI 导入 |
| [platform/](../platform/) | Linux、Windows、macOS 入口，以及 Android Gradle 与 iOS Xcode 平台壳 |

[mcpp.toml](../mcpp.toml) 声明 C++23、应用目标 `Lychee`、`huxerui.huxerui` 及测试依赖 `mcpplibs.mtest`。
HuxerUI 规则拥有源码选择、`hcg` 转换与 `hrc` 资源编译；`[build] sources = []` 避免原始与转换后的源重复链接。
版本取当前 manifest、解析记录和实际选中的包，不在本记忆维护另一份版本表。

## 状态、历史与所有权

- `Workspace` 用 `UseState` 分别持有 `Drawing`、颜色和笔宽，并用 `UseViewHandle` 持有画布焦点目标。
- 窄宽切换不分叉文档所有者或替换主题容器类型；画布保留稳定 key，外观/视口重组不重建文档、画笔或历史状态。
- `Drawing` 不可复制、可移动。`State<Drawing>` 回调经 `Update` 原地修改；`Strokes()` 返回常量引用，绘制不复制文档。
- 活动笔画与已完成笔画分开；`Begin` 固定当前颜色/笔宽，重复位置不扩展路径，`Finish` 追加抬起位置后提交。
- 编辑历史分新增笔画和清空；撤销/重做通过移动笔画或笔画向量转移资源，不为每次编辑复制整份画作。
- 活动笔画期间历史编辑不生效。取消只丢草稿；只有实际提交新笔画或非空清空才截断重做分支。
- 静止笔画路径为空，绘制为半径 `width / 2` 的圆；非空路径使用圆端点、圆连接。

## 坐标与输入

- `FitCanvas` 给画布四周预留 16 个布局单位，计算居中的等比纸面；空间不足返回零缩放与空纸面。
- `ToDocument` 反变换节点局部坐标，不钳制纸外值；调用前需保证缩放大于零。
- 绘制先裁切纸面，再应用文档到视口的变换；缩放不修改文档路径和笔宽。
- 仅纸面内、唯一主按键的 Down 可以开始笔画；扩展记录指针 ID、按下时视口并请求画布焦点。
- 同一指针后续移动即使离纸仍采样，主键 Up 提交并结束捕获；Cancel 丢弃草稿并结束捕获。
- 捕获期间出现非单一主按键状态会取消草稿；其它指针不进入当前笔画。当前笔画沿用按下时的视口映射。
- Esc 通过工作区按键拦截取消草稿；随后抬起不会补交。历史按钮操作后请求画布焦点，避免按钮禁用后快捷键丢失。

## 验证与平台范围

- [test_drawing.cpp](../tests/test_drawing.cpp) 有 9 个模型用例，覆盖点、抬起、取消、分支、清空、历史边界、活动编辑和画笔参数。
- [test_canvas.cpp](../tests/test_canvas.cpp) 有 4 个视口用例，覆盖横纵留白、缩放、纸外坐标与塌缩；不驱动原生指针扩展或键盘。
- 既有 Linux 交互烟测在隔离 Xwayland 与软件 GL 下完成；包含常规窗口、480 × 640 窄窗、历史/焦点、笔宽端点及纸外裁切。这不是本次重新运行，也不是正式最小窗口约束。
- 原生 Wayland 仍有启动限制，详见 [坑点](pitfalls.md)。Windows、macOS 的壳存在，但没有本项目实机验收结论。
- Android 与 iOS 的自动化构建/启动由 [移动端工作流](../.github/workflows/mobile.yml) 定义，结果以对应 Actions 运行为准；iOS 发行 IPA 未签名，不能直接在普通设备安装。Pages 只提供下载和仓库，不提供 Web 版绘画运行时。

## 开源与自动化入口

- 仓库为 [FarnaHerry/Lychee](https://github.com/FarnaHerry/Lychee)，应用协议为 [Apache-2.0](../LICENSE)；[NOTICE](../NOTICE) 和 [HuxerUI 许可](../licenses/HuxerUI.txt) 保留来源归属。
- [CI](../.github/workflows/ci.yml) 与 [Release](../.github/workflows/release.yml) 复用桌面和移动端工作流；测试、包结构检查和模拟器烟测不等于全设备实机绘画验收。
- Release 由与 manifest 版本匹配的 `v*` 标签触发，完整产物集包含桌面归档、deb/rpm、Android 签名 APK、iOS unsigned IPA 及 SHA-256 校验文件；没有 App Store、TestFlight 或 Google Play 上传步骤。
- [Pages 工作流](../.github/workflows/pages.yml) 从公开稳定 Release 重建下载页及签名 APT/RPM 仓库；[构建助手](../.github/scripts/build_pages.py) 校验下载包后交给仓库工具生成元数据。没有稳定 Release 时发布可验证的空仓库，不伪造可下载版本。
