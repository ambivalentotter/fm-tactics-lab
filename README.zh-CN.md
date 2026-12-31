# FM 战术实验室 · FM Tactics Lab

[English](README.md) | **简体中文**

**用原版 FM27 比赛引擎，在自己的电脑上测试战术。**

FM 战术实验室在后台完整推演成百上千场 FM27 比赛并比较结果。你可以用它判断两套战术哪套更好、哪个角色或指令有用，以及优势面对不同对手是否稳定。

> **原项目：** [lqf0624/fm-tactics-lab](https://github.com/lqf0624/fm-tactics-lab)，作者 [lqf0624](https://github.com/lqf0624) 及[各位贡献者](#致谢)。本分支基于原项目 v1216，并加入下列功能。

![双阶段战术板与球队指令](docs/screenshots/tactics.png)

## 下载

1. 从[最新版本](https://github.com/ambivalentotter/fm-tactics-lab/releases/latest)下载 EXE。它是单个文件，无需安装。
2. 关闭旧版工具。
3. 启动 Steam 并登录拥有 FM27 的账号，再打开 EXE。不需要启动游戏。

工具会自动查找游戏。找不到时，展开顶部的**本地引擎**，选择包含 `fm_Data` 和 `shared` 的目录。EXE 没有签名，首次打开时 Windows 可能显示警告。

需要 Windows x64、WebView2、Microsoft Visual C++ x64 运行库和已安装的 FM27。界面跟随 Windows 显示语言：中文系统显示中文，其他系统显示英文。

| FM27 版本 | 本分支的状态 |
| --- | --- |
| Steam 27.2.1 | 已用真实比赛测试 |
| Steam 27.1.0、27.1.1、27.2.0 · Epic 27.0.1、27.1 · Xbox PC / Game Pass 27.1.1 | 原项目的适配器，未作改动；本分支未用真实比赛测试 |
| Mac、Linux | 不支持 |

## 本分支在 v1216 上新增的内容

- **完整英文界面**，角色、位置和指令使用游戏自己的名称。
- **更快的批量推演。** 引擎在比赛之间保持运行，每场完成的比赛只保存一次。
- **比赛条件。** 可以选择实力较弱、相当或占优，主场和客场，以及按准确比例对阵多套战术。
- **更清楚的 A/B 结果。** 列出两套战术的 xG、进球和积分，xG 差附 95% 区间，并按球队实力和对手分别列出。
- **实验室自动安排场次**，并说明哪些改动已证实、哪些没有。
- **寻找最佳战术**：在你允许的改动中搜索，再用新的比赛检验。
- **暂停和继续**，关闭工具后也能继续。
- **修复**角色职责、示例阵容、卡住或取消的实验、损坏的比赛文件，以及换边球员的问题。

v1216 的实验可以在本版本打开。v1216 不显示用本版本完成的实验。

## 比较两套战术

1. 选择**自由推演**。导入主队战术 FMF，或直接编辑战术板。为客队导入对手战术，或勾选**对手战术组合**对阵多套战术。
2. 把当前方案保存为对照 A。
3. 修改战术，或导入另一套战术，作为 B。
4. 勾选**运行 A/B 对照**，设置**每方案场数**，按需要选择**球队实力**和**场地**。
5. 选择**运行比赛**。结果在**实验结果**中。

单场比赛受运气影响很大：各场的 xG 差波动约为 1.3。每套战术 1,000 场时，95% 区间约为 ±0.11 xG，而大多数单项改动的作用比这更小。区间包含 0 时，这些比赛还不能说明哪套战术更好。

**快速模式**推演同样完整的比赛，只收集比分和球队统计。

## 实验室

在战术板上选择**实验室**，可以测试球员属性、角色、球队指令、球员指令，以及位置加角色。

使用**自动**抽样时，你设定有意义的最小作用和置信度。实验室在同一批比赛中测试许多改动，再用新的比赛重测有希望的改动，得出明确结论后就停止。开始前会显示预计场数。也可以手动设置场数。

## 寻找最佳战术

选择哪些球员可以改动，以及改动的内容：角色；勾选**实验性**后还包括位置、球员指令、球队指令和心态。一次搜索推演 2,500、5,000 或 10,000 场。最后一部分用新的比赛让找到的战术与你的战术对比，并报告增益和 95% 区间。也可以比较多套完整战术。结果可以保存为游戏可用的 FMF 文件。

实验室和搜索的方法、公式与限制见[统计方法](docs/STATISTICS.md)。

## 职业生涯存档

**存档对战**读取 FM27 存档，用你的真实阵容和战术对阵同联赛或五大联赛的球队。对手使用符合其主教练偏好的预设战术。

**存档战术**列出任一已加载联赛的主教练及其偏好战术，可以导出或加入对手战术组合。对同联赛的对手，还可以由原版引擎生成主客场的真实 AI 战术。

### 单队联赛赛季

原项目提供单支球队的赛季模拟。在 EXE 所在目录打开 PowerShell 并运行：

```powershell
.\FM27-Tactics-Lab-v1216-fork-16.exe --season
```

选择首场联赛之前的存档。模拟按联赛赛程进行，并在数据目录中生成报告。

## 原理

工具加载你本机 FM27 的比赛引擎，提交球员和战术，让引擎在不显示球场的情况下踢完整场比赛。比分、xG、射门和传球都从引擎读取，决策、跑位和比赛规则均为游戏原版。

双方以相同的满体能、满比赛状态、相同士气和默契开始，使战术在相同条件下比较。你自己赛季中的伤病、疲劳和士气可能影响最合适的选择。详见[模拟一致性](docs/SIMULATION_FIDELITY.md)。

实验、战术和日志都保存在你的电脑上。默认数据目录为 `%LOCALAPPDATA%\FM27TacticsDesktop`，可以在工具中更改。

## 文档

- [更新记录](CHANGELOG.md)
- [故障诊断](docs/TROUBLESHOOTING.md)
- [统计方法](docs/STATISTICS.md)
- [从源码构建](docs/DEVELOPMENT.md)
- [参与开发](CONTRIBUTING.md)

## 致谢

FM 战术实验室由 **[lqf0624](https://github.com/lqf0624)** 创建并维护。引擎接入、战术板、存档读取、原有的实验室和桌面程序都是原项目的成果。如果这个工具对你有帮助，请为[原项目](https://github.com/lqf0624/fm-tactics-lab)点一颗星。

原项目的贡献者：

- [SeverusZh](https://github.com/SeverusZh)：战术池、存档战术库和真实 AI 战术（[PR 2](https://github.com/lqf0624/fm-tactics-lab/pull/2)、[PR 3](https://github.com/lqf0624/fm-tactics-lab/pull/3)）
- [speedfire-xp](https://github.com/speedfire-xp)：Epic 版支持（[PR 13](https://github.com/lqf0624/fm-tactics-lab/pull/13)）
- [Rankf](https://github.com/Rankf)：角色属性研究和单队联赛赛季（[PR 18](https://github.com/lqf0624/fm-tactics-lab/pull/18)、[PR 27](https://github.com/lqf0624/fm-tactics-lab/pull/27)）
- [ytytujru](https://github.com/ytytujru)：存档球员身份和五大联赛测试（[PR 19](https://github.com/lqf0624/fm-tactics-lab/pull/19)）
- [seva324](https://github.com/seva324)：Xbox PC / Game Pass 支持（[PR 24](https://github.com/lqf0624/fm-tactics-lab/pull/24)）
- [jtstothard](https://github.com/jtstothard)：Steam 27.2.0 支持（[PR 30](https://github.com/lqf0624/fm-tactics-lab/pull/30)）

存档读取使用 [fmsave](https://pypi.org/project/fmsave/)。另见[第三方声明](THIRD_PARTY_NOTICES.md)。

## 许可

与原项目相同，采用 [MIT](LICENSE) 许可。许可范围是本工具的代码。比赛引擎和游戏数据归其权利人所有，并来自你自己的安装。
