# Lychee AI 开发规范

阅读、修改或评审前先读本文件，再按任务加载相关技能；任务范围变化时重新匹配。
`AGENTS.md` 统一维护项目约束，`CLAUDE.md` 只引用本文件，不维护第二份规则。

## 项目入口

Lychee 是使用 C++23 Modules、HuxerUI 与 mcpp 的绘画应用。
当前能力、模块职责与平台边界见 [架构记忆](project-memory/architecture.md)；不要把 manifest 中的目标声明当作已通过的平台验收。

| 入口 | 职责 |
| --- | --- |
| [mcpp.toml](mcpp.toml)、[build.mcpp](build.mcpp) | 包与依赖声明、平台目标、HuxerUI 构建图和资源编译 |
| [src/app.cppm](src/app.cppm) | 工作区、画笔控件、状态持有、焦点与快捷键 |
| [src/drawing.cppm](src/drawing.cppm) | 笔画、活动笔画和撤销/重做历史 |
| [src/canvas.cppm](src/canvas.cppm) | 文档坐标映射、绘制、命中与指针生命周期 |
| [resources/strings/](resources/strings/) | 默认英文与中文文案 |
| [tests/](tests/) | 模型及视口回归；不等于原生 UI 验收 |
| [.github/workflows/](.github/workflows/) | 桌面与移动端 CI、标签 Release、Pages 下载页与签名 APT/RPM 仓库 |

## 按任务必读

项目技能的权威文件位于普通目录 `project-skills/`，按本表读取，不依赖工具自动发现。
涉及多个领域时读取各相关技能，不一次性加载所有参考资料。

| 任务/触及范围 | 先读 |
| --- | --- |
| 笔画模型、历史、坐标、画布绘制、指针输入 | [lychee-drawing](project-skills/lychee-drawing/SKILL.md) |
| UI、状态、控件、布局、主题、文案、焦点与快捷键 | [lychee-ui](project-skills/lychee-ui/SKILL.md) |
| 构建、模块图、依赖、平台入口、测试、打包、CI/Release 及修改后的验证 | [lychee-build-and-test](project-skills/lychee-build-and-test/SKILL.md) |
| 理解设计取舍、排查已知问题或维护共享记忆 | [共享记忆索引](project-memory/README.md)，再读取相关专题 |

HuxerUI 相关改动还须读取已有的 [官方应用开发技能](.agents/skills/huxerui-app-development/SKILL.md) 及其按任务引用。
公共 API 和构建行为以当前实际选中的包或 SDK 为准，不能用附近 checkout 或另一版本的示例代替。

## 全局底线

- 保留用户已有改动，不擅自清理无关文件、重置工作区、提交、推送或发布。
- 延续现有模块与职责边界；`src/` 使用模块导入，不为普通应用代码引入头文件或全局模块片段。确需平台桥接时隔离到平台实现。
- 构建与资源走现有 `huxerui.rules`；不手改生成文件，不另起一套源码扫描、SDK 链接或 UI 转换流程。
- 正确性优先，复用现有组件和状态路径；高频输入不复制整份文档或历史，不为格式或抽象增加无用层。
- 交互行为变更同时核对模型、画布、控件、快捷键与已有断言；导出接口变更先查引用，再迁移全部直接调用方。
- 修根因，不靠关闭校验、吞错、硬编码本机路径或产品级强制渲染回退绕过问题。
- 验证在最后一次修改后执行，选最小相关检查；UI 变更必须操作真实界面。最终说明实际命令、结果和未覆盖边界。
- 不把构建成功、模型测试通过、隔离显示服务器上的烟测写成全平台或原生 Wayland 验收。

## 规范维护

- 根指南只放全局底线和入口，最多 150 行、6,000 字符；每个项目 `SKILL.md` 最多 100 行，均包含空行与 frontmatter。
- 技能记录操作流程和验收要求；记忆记录现状、已有决策依据与实测坑点。详细规则只维护一份，通过相对链接引用。
- 结构或工作流变化时同步受影响的入口、技能与记忆；删除过时结论，不追加会话日志。
- 规范与技能使用仓库相对路径，不写个人目录、临时服务名、缓存指纹或未经验证的功能计划。
