# 🍊 Orange Book Forge (`orange-book` Skill)

> **输入任意主题，一键锻造超越行业标杆的出版级「橙皮书（Orange Book）」**
> 零幻觉数据锁死 (`facts.json`) × 六大全领域透镜 × 四层去 AI 味引擎 × 8 种零依赖 SVG 矢量图 × 四端同步编译交付（交互式网页书 HTML + EPUB 3 电子书 + 16:9 高管演示 Deck + 印刷级 A4 PDF）

---

## 一、为什么要做这套「100x 进化版」橙皮书引擎？

我们对标并拆解了中文 AI 圈最具代表性的深度长文标杆（花叔「橙皮书系列」、《从开机到拆开》、`huashu-report` 机构级报告规范、`电车站.skill` 四层去 AI 味实证模型），以及国际数字出版标杆 **Stripe Press** 与 **Distill.pub**。

行业最顶尖的做法做对了五件事：

1. **主语置换**：官方发布稿的主语是「它」（它是什么架构），橙皮书把主语换回**「我」**（我碰它的前十分钟干什么、花不花我的钱、会在哪一步踩坑）。
2. **反设计考古**：每章固定挖出**《他们本来想这么做，后来没做》**——看被否决的方案，比看最终成品更能看懂底层取舍。
3. **数据不许从正文长出来**：动笔前先建 `facts.json`，写不出一整句统计口径的数字一律禁用。
4. **能写成代码的规则绝不留在手册里**：把排版、引用回填、加粗超标、首字下沉笔画过滤交给编译器与自检器。
5. **人味不是删词删出来的**：穿透「词汇 < 句式 < 结构 < 经验」四层去 AI 味。

同时，我们在标杆基础上完成了 **7 项架构级跃迁**，彻底打破原有体系的边界：

| 维度 | 传统 AI 生成白皮书 | 行业一代橙皮书 / 报告工具 | **Orange Book Forge (本仓库)** |
| :--- | :--- | :--- | :--- |
| **主题普适性** | 泛泛而谈，千篇一律 | 强绑定 AI 编程与 CLI 工具，非技术题材易水土不服 | **六大领域自适应透镜**（科技工具 / 商业赛道 / 硬核科学 / 传统工艺 / 增长打法 / 历史人物，任意主题自动转译母语） |
| **内容深度控制** | 目录宏大，正文像十几本书序言拼盘 | 依赖作者高成本人工实测喂料 | **三层机制穿透律 + 红队反方检索**（表象 → 定量账本 → 失效边界，强制拆解「那笔反直觉的账」） |
| **数据溯源体验** | 正文随手编数字，前后打架 | 编译期静态校验 + 文末附录表 | **编译期锁死 + 网页端悬浮溯源胶囊 `[F01]`**（鼠标悬停即看一句话统计口径、样本范围、一手出处与快照时间 + 裸统计数字 AST 扫描拦截） |
| **阅读交互体验** | 死板的静态 Markdown / PDF | 静态单栏 HTML | **Stripe Press 级交互式活书**：左侧滚动目录 + `⌘K` 毫秒级全文检索 + **三档阅读模式**（`⚡3分钟速览` / `📖完整精读` / `🛠️实操清单`）+ **三套主题切换**（暖橙羊皮纸 / 暗夜黑曜石 / 瑞士印刷白） |
| **图表工程** | 丑陋 ASCII 字符画或外部重依赖 | 依赖外部绘图库，偶发负值坍缩或文字裁切 | **零第三方依赖 `svg_charts.py` 8 种矢量图**（水平条形 / 哑铃差距 / 瀑布账本 / 四象限 / 机制流 / 时间轴 / 分层架构 / 决策矩阵，内置负值基线保护与 `clamp_x` 防裁切） |
| **多端交付物** | 单一文本 | HTML / PDF | **单命令四端齐发**：交互式 `.html` + 标准 `.epub`（可直接导入微信读书 / Apple Books）+ `16:9 Magazine Deck` 演示文稿 + 印刷级 A4 `.pdf` |
| **机械门禁自检** | 肉眼抽检 | 渲染后人工拼图扫页 | **四道 AST 机械门禁 `lint_orange_book.py`**（数字门禁 / 四层去 AI 味黑名单与加粗配额 / 橙皮书灵魂组件完整性 / HTML 锚点与 SVG `viewBox` 闭合度，自动百分制打分） |

---

## 二、仓库目录结构

```text
geminitask/
├── README.md                                      # 项目总览、架构对比与安装使用指南
└── orange-book/                                   # 标准 Agent Skill 包（兼容 Claude Code / Gemini / Codex / Cursor）
    ├── SKILL.md                                   # 核心技能定义与六阶锻造工作流
    ├── references/
    │   ├── methodology-and-structure.md           # 橙皮书灵魂方法论、六大领域透镜与四幕骨架
    │   ├── de-slop-writing-dna.md                 # 四层去 AI 味模型与行文呼吸律
    │   └── visual-and-chart-system.md             # 8% 品牌橙配额律、排版基线与 8 种图表选型树
    ├── scripts/
    │   ├── svg_charts.py                          # 零依赖 8 模式出版级 SVG 图表生成引擎
    │   ├── build_orange_book.py                   # 单命令四端编译器（HTML + EPUB 3 + 16:9 Deck + PDF）
    │   └── lint_orange_book.py                    # 四道机械门禁质检与去 AI 味扫描器
    └── templates/
        ├── book.example.json                      # 书籍元数据与章节编排模板
        └── facts.example.json                     # 零幻觉数据表（含口径、样本、出处、快照日期）模板
```

---

## 三、一键安装到你的 AI Agent

本技能完全遵循开放 **Agent Skills (`SKILL.md`)** 标准，支持所有主流 Agent 运行时：

```bash
gh repo clone twinsshehp/geminitask

# 1. 安装到 Claude Code 全局技能目录
mkdir -p ~/.claude/skills && cp -r geminitask/orange-book ~/.claude/skills/

# 2. 安装到 Codex 全局技能目录
mkdir -p ~/.codex/skills && cp -r geminitask/orange-book ~/.codex/skills/

# 3. 安装到当前项目 Cursor / Gemini 技能目录
mkdir -p .agent/skills && cp -r geminitask/orange-book .agent/skills/
```

### 触发暗号（输入任意主题即可）

安装后，直接对 AI 说以下任意一句话即可自动启动六阶锻造流水线：

- `把「固态电池产业链与半固态量产暗账」做成一本橙皮书`
- `帮我写一本《MCP 协议从开机到拆开》橙皮书`
- `用橙皮书标准深度拆解「宋代汝窑天青釉古法造物与烧成热力学」`
- `给「跨境独立站冷启动与投流归因」做一份橙皮书，导出 HTML、EPUB 和 16:9 Deck`

---

## 四、手工调用编译器与门禁（零第三方 pip 依赖，仅需 Python 3.9+）

```bash
# 1. 单独渲染任意出版级 SVG 矢量图表
python3 orange-book/scripts/svg_charts.py my-book/charts/cost-waterfall.json -o my-book/charts/cost-waterfall.svg

# 2. 一键编译交互式 HTML 网页书 + EPUB 3 电子书 + 16:9 演示 Deck (+ 自动检测 Chrome 导出 PDF)
python3 orange-book/scripts/build_orange_book.py --project-dir ./my-book --export-all

# 3. 运行四道机械门禁质检（数字口径锁死 / 四层去 AI 味 / 灵魂模块完整性 / 版式锚点闭合）
python3 orange-book/scripts/lint_orange_book.py --project-dir ./my-book
```

---

## License

MIT License
