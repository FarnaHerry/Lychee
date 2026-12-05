---
name: lychee-ui
description: 修改或评审 Lychee 工作区、HuxerUI 状态与控件、布局、主题、文案、焦点或快捷键时使用。
---

# 工作区与 HuxerUI UI

## 先读

1. 阅读 [官方应用开发技能](../../.agents/skills/huxerui-app-development/SKILL.md)，确认实际解析的 HuxerUI 版本；按官方入口选择相关引用。
2. 阅读官方 [C++ Modules 与 mcpp](../../.agents/skills/huxerui-app-development/references/cpp-modules-and-mcpp.md) 和 [DSL 风格](../../.agents/skills/huxerui-app-development/references/dsl-style.md)。
3. 阅读 [app.cppm](../../src/app.cppm) 与 [架构记忆](../../project-memory/architecture.md)。涉及画布或历史时另读 [绘图技能](../lychee-drawing/SKILL.md)。
4. 状态改动读 [fundamentals](../../.agents/skills/huxerui-app-development/references/fundamentals.md)；键盘、焦点与语义读 [modifiers](../../.agents/skills/huxerui-app-development/references/modifiers.md) 和 [text input and semantics](../../.agents/skills/huxerui-app-development/references/text-input-and-semantics.md)。

## 组合、状态与控件

- 工作区持有文档、颜色、笔宽与画布焦点句柄；子组件接收已有句柄，不另建一份独立文档或画笔状态。
- 调用组合期 hook 的组件标注 `[[huxerui::composable]]`；沿用未标注的 `App()` 根和应用注册方式，不手写生成 scope。
- 组合期只声明 UI 和读取状态；修改放在事件回调中。回调捕获状态句柄，不捕获瞬时 View 或借用重组局部变量。
- 优先内建 `Flow`、`Row`、`Column`、`Chip` 与 `Slider`。宽窄变化保留状态及控制能力，不把窄窗当作另一种平台。
- 调整画布布局时保持有界的可用区域、`Grow`、命中和绘制一致；不要仅压缩工具栏而让画布无法使用。
- 外框、文字、间距和形状沿用主题；画笔色和白纸是文档内容，不应随 UI 主题改色。
- 历史按钮与快捷键都调用同一模型操作并使用相同可用条件。保留按钮操作后归还画布焦点的行为。

## 文案与可访问性

- UI 文案使用 `app.resources` 中的 `app::strings`；输入源为 [default.properties](../../resources/strings/default.properties) 与 [zh.properties](../../resources/strings/zh.properties)。
- 新增或修改需翻译的键时同步英文与中文，并核对格式占位符；品牌标题目前仅在默认资源中定义，不要求机械复制所有键。
- 不直接编辑生成资源模块。模块与字符串资源由 `hrc` 生成，后续构建负责刷新。
- 保留画布 `painting-canvas` 语义标识、标签、提示、忙态，以及笔宽控件标签；修改标识前核对消费者。
- 显示的快捷键、文档尺寸和会话保存提示必须与实际行为一致；未实现持久化时不得暗示关闭窗口可恢复画作。

## 验证

执行 [构建与测试技能](../lychee-build-and-test/SKILL.md) 对应检查，UI 变更经过 HuxerUI codegen 并操作真实窗口。

按影响范围检查颜色/笔宽、历史按钮与快捷键、禁用后的焦点、画布落点与拖动、中英文文案及可访问标签。
布局检查常规窗口与窄窗换行，缩放后内容与笔宽保持文档比例；已有观测尺寸见架构记忆，不把它当作最小窗口声明。
等待实际布局和绘制完成后再比较画面；像素回归只比较纸面区域，排除笔画计数、按钮状态和提示文字等 UI 变化。
渲染或启动异常先查 [已知坑点](../../project-memory/pitfalls.md)，测试环境规避不等于可发布的产品修复。
