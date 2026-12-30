# KiCad Case

面向 DeepSeek Harness 和 Codex 的中文 KiCad 工程标准化技能。支持单个工程或整批目录。可按需只做检查、只生成文档，或在备份后执行修复流程。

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
- 原有两个脚本分别负责板图统计与评分、将已撰写的三段正文排成 Word。信号判断、正文编写及工程修复由智能体结合设计完成。实际 F8 需要可操作的 KiCad 图形界面，命令行一致性检查不能代替该步骤。
- 成果包括按工程名命名的本地库、特征标注规范 JSON 和产品需求 DOCX。默认不整理位号丝印。检查通过不代表已完成样机测试。

参阅 [工作流程](SKILL.md)、[工程验证](references/engineering.md) 和 [特征评分与文档格式](references/delivery.md)。

## DXF 版图迁移

完整流程会为每块板生成三份不同的 DXF。单独生成时可以这样提问。

> 使用 kicad-case，只为 D:/Boards/Demo/Demo.kicad_pcb 生成三份 DXF。保留原 PCB，第二、三份可改变板框和固定件布局，说明各方案差异。

在能导入 pcbnew 的 KiCad Python 环境中安装 ezdxf 和 Shapely。脚本针对 KiCad 9，使用毫米制 DXF R2018。请将下面的 python 换成对应的解释器。

~~~shell
python -m pip install "ezdxf>=1.4" "shapely>=2,<3"
python scripts/dxf.py Demo.kicad_pcb --out targets
~~~

默认生成原外框、圆角外扩、切角外扩三份候选。输出 Demo1.dxf、Demo2.dxf、Demo3.dxf。全局坐标保持 1:1，底面不额外镜像。需要指定固定件、位移、禁布与限高区时，按 [DXF 方案说明](SKILL.md#dxf-版图迁移--v11) 编写三组配置，再传入 --plans plans.json。自动筛选可能找不到连通的元件丝印，需检查输出清单与实板的接口和安装关系。DXF 不含新布线，不可直接当作生产设计。

## 许可证

[MIT](LICENSE) © 2026 Wsr200
