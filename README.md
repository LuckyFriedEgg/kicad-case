# KiCad Case

KiCad Case 是面向 DeepSeek Harness、Codex 和 Claude Code 的中文技能，支持单个或批量 KiCad 工程的检查与修复、本地库整理、特征标注和产品需求文档生成，也可为每块 PCB 生成三份不同的 DXF 版图迁移方案。

## 安装

在 GitHub 选择 **Code → Download ZIP**，解压后将包含 SKILL.md 的文件夹改名为 kicad-case，整体复制到下列位置之一。已有同名技能请先备份，避免目录嵌套。

| 客户端 | 用户级目录 |
|---|---|
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/skills.zh.md) | ~/.dsh/skills/kicad-case |
| Codex | ~/.agents/skills/kicad-case |
| [Claude Code](https://code.claude.com/docs/en/skills) | ~/.claude/skills/kicad-case |

Windows 下 ~ 表示当前用户主目录。DeepSeek Harness 用户也可以在 PowerShell 中执行以下命令，已安装 Git 时适用。

~~~powershell
git clone https://github.com/Wsr200/kicad-case.git "$HOME/.dsh/skills/kicad-case"
~~~

重开客户端并新建会话。检查技能列表中是否出现 kicad-case。卸载时将对应的技能文件夹移出技能目录即可。

## 第一次试用

先用工程副本，明确指定范围。以下提示可直接改写路径后发送。

> 使用 kicad-case，只读检查 D:/Boards/Demo/Demo.kicad_pro，报告 ERC、DRC 和原理图一致性，不修改源文件。

> 使用 kicad-case，仅为 D:/Boards 下的工程生成特征标注 JSON 和产品需求 Word 文档。

> 使用 kicad-case，完整处理 D:/Boards/Demo，保留板框、布局和规则，遇到必须改变设计的情况先询问。

## 环境和限制

- 需要能访问目标目录、运行本地命令的智能体。涉及保密工程时，先确认所使用模型的文件处理权限和数据政策。
- 检查需有匹配版本的 KiCad 和 kicad-cli。运行 scripts/features.py 需使用能导入 pcbnew 的 Python。生成 Word 需在运行 scripts/product.py 的环境中执行 python -m pip install python-docx。
- 信号判断、正文编写及工程修复由智能体结合设计完成。实际 F8 需要可操作的 KiCad 图形界面，命令行一致性检查不能代替该步骤。
- 成果包括按工程名命名的本地库、特征标注规范 JSON 和产品需求 DOCX。默认不整理位号丝印。检查通过不代表已完成样机测试。

参阅 [工作流程](SKILL.md)、[工程验证](references/engineering.md) 和 [特征评分与文档格式](references/delivery.md)。

## 许可证

[MIT](LICENSE) © 2026 Wsr200
