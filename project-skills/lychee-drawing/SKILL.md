---
name: lychee-drawing
description: 修改或评审 Lychee 笔画模型、撤销重做、画布坐标、绘制、命中或指针生命周期时使用。
---

# 笔画、历史与画布

## 先读

- [架构记忆](../../project-memory/architecture.md) 的状态、坐标与输入边界，以及 [设计决策](../../project-memory/decisions.md)。
- 改模型读 [drawing.cppm](../../src/drawing.cppm) 与 [test_drawing.cpp](../../tests/test_drawing.cpp)。
- 改坐标、绘制或输入再读 [canvas.cppm](../../src/canvas.cppm)、[test_canvas.cpp](../../tests/test_canvas.cpp) 及 [app.cppm](../../src/app.cppm) 的调用方。
- 绘制读官方 [Canvas 与 Paint](../../.agents/skills/huxerui-app-development/references/canvas-paint-and-images.md)；输入扩展读 [retained node extensions](../../.agents/skills/huxerui-app-development/references/node-extensions.md)。

## 修改流程

1. 先划清模型状态、视口几何、挂载扩展与 UI 控件的职责，不把节点或指针捕获状态塞入文档模型。
2. 调整导出接口前查询引用，模型、画布、工作区与相关测试一起迁移；不保留旧接口别名兜底。
3. 沿用 `State<Drawing>` 句柄与 `Update` 原地修改；绘制只读文档，不在逐次采样或重组时复制笔画集合。
4. 保留 `Drawing` 的仅移动语义、历史资源转移和引用读取；涉及历史结构时核对新增笔画与清空两种编辑的所有权。
5. 坐标映射、命中与绘制共用 `FitCanvas`。笔宽属于文档坐标，不随窗口缩放改写文档。
6. 保留按下即捕获的输入路径，不以等待移动才识别的拖动手势替换；具体原因见设计决策。
7. 输入改动同时核对主指针、主按键、取消、抬起、纸外采样和焦点；活动笔画结束前不能让历史操作改写已完成文档。
8. 行为变更更新相关已有断言；新增测试限于真实边界和消费者可见错误，不测试源码文本或内部布线。

## 验收边界

按 [构建与测试技能](../lychee-build-and-test/SKILL.md) 选择相关检查；纯重构与行为变更的检查不同。

- 模型：静止点与重复采样、抬起位置、逐笔画笔参数、撤销/重做端点、新编辑截断重做分支、可撤销清空及顺序。
- 取消：`Cancel` 后再 `Finish` 不提交；取消草稿、清空空文档不删除已有重做分支。
- 活动笔画：撤销、重做与清空均不生效，禁用状态与快捷键处理保持一致。
- 视口：横向/纵向留白、缩放前后同一文档坐标与相对笔宽、纸外坐标不钳制、塌缩画布不可画或命中。
- 原生输入：点按落点、拖动与抬起、纸外拖出/返回、次键与多键拒绝、Esc 取消并保留重做。
- 焦点：历史按钮操作后继续按快捷键，特别是按钮操作后变为禁用的情况。

`test_canvas.cpp` 只覆盖视口数学，不会驱动 `DrawingInput::Extension`；输入与渲染修改必须补真实界面验证，不能仅凭该测试宣称通过。
