# Changelog

Versions named `v1216-fork.N` belong to this fork. All others are releases of the [original project](https://github.com/lqf0624/fm-tactics-lab/releases) by lqf0624 and its contributors.

## [v1216-fork.20](https://github.com/ambivalentotter/fm-tactics-lab/releases/tag/v1216-fork.20) · 2027-01-02

Based on v1216 of the original project.

### 中文

- 实验结果新增「历史实验」标签页：按日期列出所有实验，每项一行，并用几个字说明结果。可以搜索、按类型和状态筛选，也可以一次删除或隐藏多项。
- 战术战绩：战术列表可以搜索和排序，同一战术的各个版本合为一行。实力相当的比赛满 100 场后，每套战术都有自己的估计积分和 95% 区间。作为强队或弱队的比赛单独列出。未选择球队实力而双方实力不同的比赛不计入。
- 同名战术用不同之处区分，例如阵型或某项指令。
- 估计积分正确计入远射：「远射」设置高于或低于标准的战术，不再只因射门次数而失分或得分。数值见[使用说明](docs/GUIDE.md#如何计算)。
- 新的默认设置：普通比赛和战术比较在主场和客场进行，双方战术熟悉度为 70。实验室和「寻找最佳战术」只测主场，因为它们的目的是找出作用。程序会记住你的选择。
- 比较三套或更多战术时，可在等待、进行或暂停期间开启或关闭「提前淘汰落后的战术」。
- 左下角的「启动 Football Manager」会暂停正在运行的实验，通过 Steam 启动游戏，然后继续这些实验。
- 实验进行时，底栏同时显示进度和下一项实验将增加的场数。
- 比赛进行时，结果页的下拉菜单保持打开。
- 实验室在表格上方用一句话说明结论。估计积分列在最前，比赛条件列在结果下方。
- 三种球队实力的战术比较在较窄的窗口中也能完整显示。
- 「寻找最佳战术」：「相邻空位」也包括两条中场线上空着的边路位置。
- 存档比赛：由游戏安排主队时，所选的比赛重要性也会传给引擎。此前这类比赛会被拒绝。
- 只有能继续的实验才显示「继续」，否则页面会说明原因。每场比赛的事件文件都包含每名球员的出场时间。

v1216 和本分支早期版本的实验可以在本版本打开，各自沿用安排时的数值。第 16 至 19 版未完成的实验可以继续，并沿用开始时的规则。首次启动时，程序会根据所有已保存的比赛重新生成战术战绩；实验较多时需要一些时间，期间可以照常使用。v1216 不显示用本版本完成的实验。只在 Windows 的 Steam 27.2.1 上用真实比赛测试过。

### English

- **Experiment history** is a new tab of the results: every experiment by day, one line each, with its result in a few words. Search, narrow the list by kind and state, and delete or hide several at once.
- **Tactic record:** the list of tactics can be searched and sorted, versions of one tactic fold into one line, and every tactic with 100 matches between even teams has its own estimated points with a 95% range. Matches as favourite or underdog are shown apart. Matches between unequal teams are left out if no team quality was chosen.
- Tactics that share a name are told apart by what differs, such as the formation or an instruction.
- Estimated points count long shots correctly: a tactic that plays **Shots from Distance** more or less often than standard no longer loses or gains by the number of its shots alone. The [user guide](docs/GUIDE.en.md#how-it-is-worked-out) has the figures.
- New defaults: runs and comparisons play home and away, and both teams have a tactic familiarity of 70. The labs and Find best tactic play at home only, because they are there to find effects. What you choose is remembered.
- **Drop weak tactics early** can be switched on or off while a comparison of three or more tactics waits, plays or is paused.
- **Start Football Manager**, at the bottom left, pauses the running experiments, starts the game through Steam and resumes them.
- While an experiment plays, the bottom bar shows both its progress and how many matches the next one adds.
- Menus in the results stay open while matches are being played.
- Labs say what they found in a sentence above the table. Estimated points come first, and the conditions stand below the results.
- A comparison at three team qualities fits into a narrow window.
- Find best tactic: **Nearest free** also offers the free wide places of the two midfield lines.
- Saves: the chosen match importance also reaches the engine when the game prepares the home team. Such matches were refused before.
- **Resume** is only offered where an experiment can go on; otherwise the page says why not. The event file of every match has the playing time of each player.

Experiments made with v1216 or an earlier version of this fork open in this version, and each keeps the figures it was planned with. Unfinished ones of versions 16 to 19 can be continued and keep the rules they began with. At the first start the tactic record is made anew from all stored matches. This takes a while with many experiments, and the app can be used meanwhile. v1216 does not show experiments made with this version. Tested with real matches on Windows with Steam 27.2.1 only.

## [v1216-fork.19](https://github.com/ambivalentotter/fm-tactics-lab/releases/tag/v1216-fork.19) · 2027-01-02

Based on v1216 of the original project.

### 中文

- 战术按每场估计积分（xP）评判，并给出 95% 区间。估计积分使用每场比赛的积分、进球和机会，旁边列出 xG 差。战术比较、A/B 对比、实验室和「寻找最佳战术」都按此评判。公式和适用范围见[使用说明](docs/GUIDE.md#估计积分xp)。
- 比较、A/B 对比和验证进行时，页面会说明目前哪套战术领先。「寻找最佳战术」搜索时显示目前最佳战术的估计值。
- 球队实力默认为「势均力敌」，双方使用标准球员。程序会记住球队实力、场地和战术熟悉度。如果改用战术板上的球队，程序会显示两队的平均属性，并在两队实力不同时说明。
- 实验按类型、战术和编号命名，例如 Press v Wall #03。一次搜索与它找到的战术使用同一个名称，例如 Optimizer-Press 4-3-3 v2-07。
- 结果按球队实力和对手列出，并可按球队实力筛选。主场和客场比赛合并计算。
- 比赛进行时可以更改并行数。
- 战术列表：一键加入战术板上的两套战术，拖动即可同时移动多行。无法读取的文件会留在列表中并注明原因。
- 统计数据分为进攻、防守和球权三组。
- 在第一场比赛完成前就结束的实验不会保留，页面会说明结束的原因。
- 引擎崩溃或没有进展时，程序会自动换用新引擎并重赛该场比赛，实验继续进行。只有再也无法推进时实验才会停止，并说明原因。
- 运行开始时，程序会为较慢的引擎等待更长时间。已完成的比赛占用更少内存。
- 球队每赛季交手超过两次的联赛，现在也能找到真实 AI 战术。
- 窗口标题显示版本号，新实验会保存该版本号。

v1216 和本分支早期版本的实验可以在本版本打开。第 16、17 版未完成的实验可以继续，并沿用开始时的规则。早期版本的战术比较仍按 xG 差评判。早期版本自动生成的名称在首次启动时改为新形式，用旧名称仍可搜索到。自行输入的名称不变。v1216 不显示用本版本完成的实验。要测试自己的球员、阵容或属性，请把球队实力设为「两队与战术板相同」。选择其他选项时，双方都使用标准球员。只在 Windows 的 Steam 27.2.1 上用真实比赛测试过。

### English

- Tactics are judged by estimated points (xP) per match, with a 95% range. xP uses the points, goals and chances of every match and stands beside the xG difference. This holds for comparisons, A/B, the labs and Find best tactic. The [user guide](docs/GUIDE.en.md#estimated-points-xp) explains the formula and its limits.
- Comparisons, A/B runs and proofs say while they are played which tactic is ahead so far. The search of Find best tactic shows an estimate for its best tactic so far.
- Team quality starts at Evenly matched, with standard players for both teams. Team quality, venue and tactical familiarity are remembered. If the teams on the board play instead, the app shows the average attribute of both and says if they differ.
- Experiments are named after their kind and tactics with a number, such as Press v Wall #03. A search and the tactic it finds share one name, such as Optimizer-Press 4-3-3 v2-07.
- Results are shown by team quality and by opponent and can be filtered by team quality. Home and away matches count together.
- The number of workers can be changed while matches are played.
- Tactic list: add both tactics on the board with one button and move several rows at once by dragging. A file that cannot be read stays in the list with the reason.
- Statistics are grouped into attack, defence and ball.
- A run that ends before its first finished match is not kept, and the page says why it ended.
- When an engine crashes or stands still, the app replaces it by itself, plays the match again and goes on. A run stops only when nothing moves forward any more, and then names the cause.
- The app waits longer for a slow engine at the start of a run. Finished matches take less memory.
- Real AI tactics are also found in leagues whose clubs meet more than twice a season.
- The window title shows the version, and new experiments save it.

Experiments made with v1216 or an earlier version of this fork open in this version. Unfinished ones of versions 16 and 17 can be continued and keep the rules they began with. Comparisons from earlier versions stay judged by xG difference. Automatic names given by earlier versions take the new form at the first start. The search still finds them by their old name, and names you typed stay. v1216 does not show experiments made with this version. To test your own players, lineups or attributes, set Team quality to Teams as on the board. With any other choice both teams get standard players. Tested with real matches on Windows with Steam 27.2.1 only.

## [v1216-fork.17](https://github.com/ambivalentotter/fm-tactics-lab/releases/tag/v1216-fork.17) · 2027-01-01

Based on v1216 of the original project.

### 中文

- 新增「战术列表」：要测试的战术和对手都在一个列表中，可一次导入多个 FMF 文件，关闭程序后保留。
- 比较 2 至 48 套战术，按 xG 差排名，给出 95% 区间和对每个对手的表格。A/B 对比可保存包含球员、定位球和指令的完整方案。
- 新增「战术战绩」：一套战术在所有实验中对其他每套战术的成绩。实验列表可按战术和对手筛选。
- 「实验室」成为单独页面。「寻找最佳战术」可依次处理最多八套战术，可在球场图上选择球员和位置，并可用最后一轮给原版和新版排名。结果明确时验证提前结束，剩余比赛可以补打。
- 「位置与角色」实验室默认每个新位置只测试一个角色，所需场次更少。
- 实验可以排队或同时运行。底栏显示速度和剩余时间。
- 每套战术都按游戏自己的规则检查，并一次列出全部问题。不再需要密钥文件。
- 一次导入或导出一队的全部定位球。
- 比赛日志自动无损压缩。旧实验可在「数据目录」中压缩。
- 主窗口中的赛季模拟、详细分析、实验室的约束与权重、随机选择存档对手、不用引擎读取公开格式的战术文件，以及打开和清理数据目录，来自 [ytytujru](https://github.com/ytytujru) 的 [PR #33](https://github.com/lqf0624/fm-tactics-lab/pull/33)，并在本分支中修改。
- 界面更简洁：一条底栏，每个概念一个名称。程序不设置任何进程的优先级或处理器关联。

v1216 和第 16 版的实验可以在本版本打开。第 16 版未完成的实验可以继续，并沿用开始时的规则。第 16 版无法下载压缩后实验的日志，也无法继续这些实验；如果用它继续已暂停的实验，该实验会被标记为失败。v1216 不显示用本版本完成的实验。只在 Windows 的 Steam 27.2.1 上用真实比赛测试过。尚未在游戏中打开导出的全部定位球文件。

### English

- New tactic list: tactics to test and opponents in one list. Import many FMF files at once. The list is kept between sessions.
- Compare 2 to 48 tactics, ranked by xG difference, with 95% ranges and a table per opponent. A/B now saves a whole setup, including players, set pieces and instructions.
- New tactic record: how one tactic fared against every other, over all experiments. The list of experiments can be filtered by tactic and opponent.
- The labs have their own page. Find best tactic takes up to eight tactics in a row, lets you choose players and positions on the pitch, and can rank the originals and the new versions in a final round. The proof ends early when the answer is clear; the rest can be played.
- The position lab tests one role at each new position by default, which takes fewer matches.
- Experiments can wait in a queue or run side by side. The bottom bar shows the speed and the time left.
- Every tactic is checked against the game's own rules, and all problems are listed at once. No key file is needed any more.
- Import and export all set pieces of a team in one file.
- Match logs are compressed without loss. Older experiments can be compressed under Data folder.
- Seasons in the main window, detailed analysis, limits and weights in the labs, a random choice of save opponents, reading open tactic files without the engine, and opening and cleaning the data folder come from [PR #33](https://github.com/lqf0624/fm-tactics-lab/pull/33) by [ytytujru](https://github.com/ytytujru), with changes in this fork.
- Calmer interface: one bottom bar, one name for each thing. The app sets no process priority or processor affinity.

Experiments made with v1216 or version 16 open in this version. Unfinished ones of version 16 can be continued and keep the rules they began with. Version 16 cannot download the logs of compressed experiments or continue them, and marks a paused one as failed if you try. v1216 does not show experiments made with this version. Tested with real matches on Windows with Steam 27.2.1 only. An exported file with all set pieces has not been opened in the game yet.

## [v1216-fork.16](https://github.com/ambivalentotter/fm-tactics-lab/releases/tag/v1216-fork.16) · 2026-12-31

Based on v1216 of the original project.

### 中文

- 完整英文界面，包括对话框、导出文件和提示。角色、位置和指令使用游戏自己的名称。
- 引擎在比赛之间保持运行，每场完成的比赛只保存一次，大型实验的保存和打开更快。
- 新增球队实力（较弱、相当、占优）、主客场，以及按准确比例对阵多套战术。
- A/B 结果列出 xG、进球和积分，xG 差附 95% 区间，并按球队实力和对手分别列出。
- 角色、指令和位置实验室可以自动安排场次并控制误报。方法见[统计方法](docs/STATISTICS.md)。
- 新增「寻找最佳战术」，用新的比赛检验搜索结果。
- 新增暂停和继续，底部栏重新分组。并行数超过逻辑处理器数时显示警告。
- 修复角色职责、示例阵容、卡住或取消的实验、损坏的比赛文件，以及换边球员的问题。

v1216 的实验可以在本版本打开。v1216 不显示用本版本完成的实验。只在 Windows 的 Steam 27.2.1 上用真实比赛测试过。

### English

- Complete English, including dialogs, exports and messages. Roles, positions and instructions use the game's own names.
- Engines stay open between matches, and each finished match is saved once. Large experiments save and open faster.
- Team quality (underdog, evenly matched, favourite), home and away, and exact shares for several opposing tactics.
- A/B results list xG, goals and points, with a 95% range for the xG difference, in total, per team quality and per opponent.
- The role, instruction and position labs can plan their own matches and control false claims. See [Statistics](docs/STATISTICS.en.md).
- Find best tactic searches the changes you allow and checks the result on fresh matches.
- Pause and resume. The bottom bar is arranged in groups. A warning appears when there are more workers than logical processors.
- Fixes for role duties, sample line-ups, stuck or cancelled experiments, damaged match files and players moved to the other side.

Experiments made with v1216 open in this version. v1216 does not show experiments made with this version. Tested with real matches on Windows with Steam 27.2.1 only.

## [v1216](https://github.com/lqf0624/fm-tactics-lab/releases/tag/v1216) · 2026-12-16

### 中文

- 新增 Steam FM27 `27.2.1+2536568` 的原版比赛引擎和存档适配，支持自由推演、存档对战、手动战术执行力、比赛重要性及逐事件导出。
- 存档对战现在按存档里球队选中的战术槽预选方案，手动切换后会保留选择。多套方案且无法确认选中槽时，提示手动选择。
- 修复部分新版存档的球衣号码读取失败，以及个别球员缺失姓名导致整批中文译名读取失败的问题。
- 适配新版存档的赛程和联赛识别，保留旧存档读取兼容性。

关闭旧版工具，用新版重新读取存档。Steam 27.2.1 的自由推演、存档对战及上述比赛选项已完成原生验证。旧版 Steam、Epic 和 Xbox PC / Game Pass 适配继续包含在统一 EXE 中。本次实机验证使用 Steam。

### English

- Added the original match engine and save reader support for Steam FM27 `27.2.1+2536568`, including Free Simulation, Save Matchups, experimental tactical execution, match importance and detailed event export.
- Save Matchups now preselects the tactic selected in the save, preserves manual tactic choices, and prompts you to choose when the active slot cannot be verified.
- Fixed missing shirt numbers in newer saves and a missing player name interrupting Chinese name generation for an entire batch.
- Updated the save reader's fixture and league detection for the latest build and retained compatibility with older saves.

Close the old app and read your save again in the new version. The new Steam build was tested locally with native matches and the match options above. The unified Windows EXE retains the previous Steam, Epic and Xbox PC / Game Pass adapters. This release was play-tested on Steam.

## [v1211](https://github.com/lqf0624/fm-tactics-lab/releases/tag/v1211) · 2026-12-11

### 中文

- [#22](https://github.com/lqf0624/fm-tactics-lab/issues/22) 升级至 fmsave 0.18.2，修复部分青训新生和一线队球员因唯一 ID 缺失而无法入选的问题。在工具里重新读取原存档即可。
- [#25](https://github.com/lqf0624/fm-tactics-lab/issues/25) 修正开赛状态日志显示为零的问题。Steam 27.1.1 和 27.2.0 的详细模式记录双方开球与终场体能，快速模式不增加这项记录。
- 适配 Steam FM27 `27.2.0+2531741` 的存档、战术、战术执行力和比赛重要性。感谢 [jtstothard](https://github.com/jtstothard) 的 [PR #30](https://github.com/lqf0624/fm-tactics-lab/pull/30)。
- 新增单队联赛赛季推演和本地生涯校准，感谢 [Rankf 的 PR #27](https://github.com/lqf0624/fm-tactics-lab/pull/27)。用 `--season` 打开赛季窗口，整季推演要用首轮前的存档，赛季中途的存档也可以用于校准。
- 详细模式可选逐事件导出，包含逐射门 xG、传球、球权转换和纪律事件。修正部分延迟记录的进球与射门之间的关联。自由推演和存档对战完成后显示胜率评语。

### English

- Updated to fmsave 0.18.2 to recover missing youth intakes and first-team players in match squads (#22). Read the same save again in the app to refresh the roster.
- Fixed zeroed pre-match player logs (#25). Detailed mode now records condition at kickoff and full time on supported Steam 27.1.1 and 27.2.0 builds. Quick mode skips these snapshots.
- Added Steam FM27 `27.2.0+2531741` support for saves, tactics, experimental tactical execution and match importance, with thanks to [jtstothard for PR #30](https://github.com/lqf0624/fm-tactics-lab/pull/30).
- Added single-club league seasons and local career calibration with thanks to [Rankf for PR #27](https://github.com/lqf0624/fm-tactics-lab/pull/27). Launch with `--season`. Use a save from before the first league match for a full season. Mid-season saves also work for calibration.
- Detailed mode can export individual shots with xG, passes, turnovers and disciplinary events. Improved the link between shots and goals recorded later. Completed Free Simulation and Save Matchups runs now show a win rate comment.

## v1126 · 2026-11-26

- 统一 Windows EXE 新增 Xbox PC / Game Pass 版 FM27 `27.1.1+2511875` 的原版引擎适配。支持自动发现常见 Xbox 安装目录，手动选择时可使用游戏的 `Content` 目录。感谢 [seva324](https://github.com/seva324) 的 [PR #24](https://github.com/lqf0624/fm-tactics-lab/pull/24)。
- Add the Xbox PC / Game Pass FM27 `27.1.1+2511875` native adapter to the unified Windows EXE. The app detects standard Xbox installation paths and accepts the game's `Content` folder in Engine Settings. Thanks to [seva324](https://github.com/seva324) for [PR #24](https://github.com/lqf0624/fm-tactics-lab/pull/24).

## v1125 · 2026-11-25

- 适配 Steam FM27 `27.1.1+2511875` 的存档和原版比赛引擎。统一 Windows EXE 保留 Steam 27.1.0 和现有 Epic 适配，后端继续使用管道。
- 修复多人类经理存档、部分大型存档的联赛识别，以及强制退出后遗留的存档读取任务。重新启动后仍可读取存档和接续未完成的实验。
- 将胜率等结果移到结果页顶部，显示 A、B 当次使用的战术名，支持搜索历史实验和选择对照结果。兼容的历史对照显示胜率、场均进失球和积分变化。
- 战术板可另存编辑过的战术为 FMF。未命名的实验按战术名和序号命名。新增自动并行和可选内存预算，继续支持手动设置并行数。
- 保留角色、球队指令、个人指令和属性实验室，以及按双阶段位置熟练度和能力自动挑选阵容。

- Support Steam FM27 `27.1.1+2511875` saves and the original match engine. The unified Windows EXE retains existing Steam 27.1.0 and Epic adapters and uses pipe-based backend communication.
- Fix saves with multiple human managers, league discovery in some large saves, and imports left pending after a forced exit. The app can read saves again and resume unfinished experiments after restarting.
- Put the summary first, show the A and B tactics used, and add searchable history with a selectable comparison result. Compatible comparisons show changes in win rate, goals per match, and points per match.
- Save edited tactics as FMF. Unnamed experiments use the tactic name and a sequence number. Choose manual workers or automatic selection with an optional memory budget.
- Retain the Role, Team Instruction, Player Instruction, and Attribute Labs, and squad auto-pick using player ability and positional familiarity in both tactical phases.

## v1118.1 · 2026-11-18

### 中文

新增 Epic `27.1.0+2505117` 的原生适配，修复新版 Epic DLL 被送入 Steam 适配器后报 `PE_layout` 的问题。Steam 和 Epic 继续共用一个 EXE。已核对 Epic 样本的指纹、布局和接口，样本可加载。Epic 完赛仍待完整安装环境复测。Steam 27.1.0 已通过原生完赛复测。

### English

Adds a native adapter for Epic `27.1.0+2505117` and fixes the `PE_layout` error caused by selecting the Steam adapter for this Epic build. Steam and Epic still use one EXE. The supplied Epic DLL passed fingerprint and interface checks and loaded on Windows. A complete match on a full Epic installation still needs confirmation. Steam 27.1.0 passed a complete native match in regression testing.

## v1118 · 2026-11-18

### 中文

相比 v1114，本次更新适配 **Steam FM27 27.1.0+2505117**。新版保存的生涯存档可以读取阵容、两阶段战术和自定义定位球。原版引擎也已重新验证了旧档对战、FMF 导入导出、战术执行力和 AI 战术生成。

- **角色、球队指令和个人指令实验室**。从战术板点「实验室」，选一个首发位置的角色，或选一项球队／个人指令，批量比较可用候选。原战术和候选共用对手、主客场和种子，筛出的候选可以换种子再测。原有属性实验室也能从这里进入，存档实验可跨联赛选对手。
- **自动挑选阵容**。在「一线队／比赛名单」里点「自动挑选」，按有球和无球两个阶段的位置熟练度、球员能力安排首发，并兼顾替补的位置覆盖。
- **比赛重要性**。自由推演和存档对战共用预设，默认普通联赛，也可以自定义 1–20。手动战术执行力面板说明了战术理解总分和八个区域的关系。
- **联赛测试和结果**。运行前可看到预计场数。「跑一圈联赛」默认对每个对手主客各一场，可加第二轮复测。详细模式提供整批进球榜和助攻榜，可按对照战术、本次战术和球队查看。
- **并行启动修复**。原生宿主依次完成激活，激活后并行比赛。启动超时会单独提示，已完成的场次可继续接着跑。

新版曼联档和旧版佛罗伦萨档均通过原生主客场测试。Steam 玩家更新工具后，在「存档对战」里重新点一次「读取存档」。统一 EXE 仍含原有 Epic 适配器，本轮原生验证覆盖 Steam。启动窗口会显示内部构建号 v1115。

### English

Compared with v1114, this release supports **Steam FM27 27.1.0+2505117**. It reads squads, both tactical phases, and custom set pieces from career saves written by the updated game. Native checks also covered older saves, FMF import and export, tactical execution, and AI tactic generation.

- **Role, Team Instruction, and Player Instruction Labs.** Open Labs from the tactics board to test available roles for a starting position, or alternatives for a single team or player instruction. The baseline and variants share opponents, venues, and seeds. Shortlisted variants can be retested with fresh seeds. The existing Attribute Lab is available from the same menu, and career-save experiments can use opponents from multiple leagues.
- **Auto-pick the match squad.** The lineup picker uses each player's ability and positional familiarity in and out of possession, with positional coverage on the bench.
- **Match importance.** Free Simulation and Save Matchups share the same presets. The default is an ordinary league match, and custom values range from 1 to 20. The manual tactical execution panel also clarifies how the overall tactical understanding setting relates to the eight tactical areas.
- **League tests and results.** See the estimated match count before running. The league shortcut schedules one home and one away match per opponent by default, with an optional retest. Detailed Save Matchups include batch goal and assist leaderboards for either tactic and team.
- **Parallel startup fixes.** Native workers activate one at a time and run matches in parallel once ready. Activation timeouts are reported separately, and completed matches are retained for resume.

Home and away native matches passed with a new Manchester United save and an older Fiorentina save. Steam users can re-import their save after updating. The unified EXE also includes the existing Epic adapter. This compatibility round was verified on Steam. The startup window shows the internal build number v1115.

## v1115

- 各路原生宿主依次激活，激活成功后照常并行比赛。激活超时会单独提示，已完成场次可以接续。
- 对齐存档对战的「两轮测试」复选框，勾选后显示第二轮每队场数。
- 在手动执行力面板标明战术理解的设置用于总分，八个区域仍由引擎计算。
- 自由推演和存档对战共用比赛重要性预设，默认普通联赛。自定义可填 1–20，开赛前核对双方首发实际使用的值。
- 把比赛设置、A/B 对照和预计总场数放到运行按钮附近。跑一圈联赛默认每个对手主客各一场，确认时可单独加复测。历史结果显示实际采用的条件和统计轮次。
- 存档对战完整模式新增整批进球榜和助攻榜。按存档球员合并主客场数据，分别查看对照方案、本次方案、己方和对手。
- Activate native workers one at a time and run matches in parallel once ready. Report activation timeouts explicitly and keep completed matches available for resume.
- Align the two-round checkbox and show the round-two match count when enabled.
- Clarify that the manual tactical understanding setting changes the overall score. The engine calculates the eight tactical areas.
- Add shared match importance presets to Free Simulation and Save Matchups. Default to the league preset and allow a custom value from 1 to 20. Verify the value for every starter before kick-off.
- Place match settings, A/B tactics, and the estimated match count by the Run button. The league shortcut defaults to one home and one away match per opponent, with optional retesting. Results show the settings used and the scope of each round's statistics.
- Add batch goal and assist leaderboards to detailed Save Matchups, combining home and away counts by save player identity and showing A/B and team scopes.

## v1114 · 2026-11-14

- Add Attribute Lab to the tactics board. Test one attribute at a time for selected starters, retest on fresh seeds, and export an HTML report. Pick up to 120 available career-save opponents and mix clubs from the five major leagues in one batch. The main EXE includes the feature from PR #18.

- Read save-specific player display names and registered shirts, including active loans; bind opposition instructions and historical events to player identity.
- Select clubs and opponents across the loaded top five leagues using current-season membership.
- Add independent screening/retest rounds, per-round results and CSV fields, opposition neutralization, and cancellation/resume validation.
- Resolve first-team coach references and reject unavailable or unverifiable AI opponents.
- Read additional saved tactic, lineup and set-piece layouts. A club with an unverifiable coach no longer blocks the opponent list. Skip stored substitutes whose player identity cannot be verified when loading the current tactic board.
- Preserve completed work when Windows temporarily blocks summary replacement and discard stale squad/opponent responses.
- Fix the opponent-picker click handler, remap personal instructions when replacing a roster, and keep paired A/B statistics scoped to the active round.
- Preserve unbound legacy roster drafts on startup, clear player-specific overrides when changing saves, and retain the original fixture identity in retest summaries.
- Include product, backup-boundary and portability documentation. Full user-data backup/restore remains planned.
- Ship a single Tauri Windows EXE for Steam and Epic with pipe-based backend communication, selectable data folders, fixed and random seeds, and online fantasy draft save support.

## v1113.1 · 2026-11-13

- Register the save layout for `27.0.1+2503222`.
- Record native tactical execution at the original roster identity and report specific verification mismatches.
- Retain startup diagnostics even if the backend exits without output.
- Verified with a Manchester United save, 19 same-league opponents and 38 completed native matches with tactical execution enabled.

## v1113 · 2026-11-13

- Adapt the original-engine host to the FM27 Steam hotfix `27.0.1+2503222`, including its updated initialization address and compatibility checks.
- Validate the packaged build with complete native matches, tactical execution, worker reuse and FMF import/export.

## v1112 · 2026-11-12

- Keep each supported native worker alive until its assigned batch lane finishes instead of recycling after 64 matches. Release the original match, recording references, event observer and thread context after every match.
- Install execution trampolines once per process and reset policies, team bindings, CA receipts and counters for every match. Execution and random-pool A/B batches now reuse workers too.
- Negotiate the counted-session protocol by host identity; older hosts retain the previously verified 64-match/isolated-execution behavior. Keep per-match progress timeouts, cancellation and periodic disk-space checks.
- Let users enter 1–256 concurrent workers directly and preserve their choice. CPU and free-memory estimates only set the default recommendation (up to four); they do not cap manual choices. Counts above the recommendation display a nonblocking resource warning. Higher counts than eight have not been benchmarked.
- Validation: 160 matches in one process matched cold-worker scores, statistics and execution receipts; mixed execution transitions matched full events; three-preset execution A/B cancel/restart/resume passed. A fixed 48-match quick-mode trial took 51.687 / 34.859 / 26.468 seconds at 4 / 6 / 8 workers, with identical results and about 332 MiB peak private memory per native process. These are local measurements, not universal speed guarantees.
- Same-process multi-threaded simulation remains a separate research prototype and is not exposed by this release.


## v1111.2 · 2026-11-11

- Move random opponent tactics into the match run controls and remove the standalone away-pool sidebar page.
- Enable the option to open candidate import, weights and uniform-attribute settings; closing the settings retains the enabled state, while disabling randomization retains candidates and weights.
- Rename save-library import to Add random candidates, without enabling randomization automatically.
- Keep empty-candidate setup local and prevent starting a random match until candidates are added.
- Preserve the existing pool format, per-seed draws and tactical-execution integration; update Chinese and English copy.


## v1111.1 · 2026-11-11

- Integrate PR #3 with the v1111 official FM27 27.0.1+2494687 adapter.
- Browse loaded leagues and read league/country names from local game data.
- Generate original-engine AI plans for opponents in the managed league, with club-home/club-away contexts, progress, caching and retry.
- Export verified FMF plans and import mixed generated/preset plans into the away pool without silently dropping teams.
- Invalidate derived plans when engine identity changes and preserve missing-coach restrictions.
- Retain v1111 save-layout, tactic auxiliary-map, TEAM-count discovery and tactical-execution compatibility fixes.
- AI generation uses current squads, fixed seed 0 and the default player-side template; imported pool plans are static.
- Validation on a 27.0.1 Manchester United save: 19 opponents; 36 generated plans plus one fallback preset exported/imported; one unavailable secondary preset explicitly reported. HIGHWAY STAR FMF round-trip passed. Three complete native matches passed, including one using the final bundled runtime. Automated checks: 145 passed, one Windows symlink skip; i18n and EXE self-test passed.


## v1109.3 · 2026-11-09

- Allow random away tactic pools with experimental tactical execution.
- Isolate every execution match and verify native ability contribution, actual roster identity, CA, and manual component scores.
- Recheck execution receipts against the original drawn inputs when resuming.
- Preserve current squads and automatic CA/role ability calculation across pool expansion.
- Validation: 28 accepted native matches with three opponent presets, same-seed A/B, actual cancel/restart/resume, independent replays, CA and role-suitability changes, and the combined UI flow; zero unexpected failures. Automated checks: 72 passed, one Windows symlink-permission skip. These checks establish functional input handling, not tactical superiority.

## v1109.2 · 2026-11-09

- Follow the Windows display language in the interface and system tray, with Simplified Chinese and English support.
- Merge the weighted away tactic pool and same-league preset library from PR #2.
- Count one shared A/B opponent draw per seed and preserve replayed draws when resuming.
- Select active or upcoming complete league schedules first, with a 90-day limit for preseason and postseason tables.
- Integrate the v1109.1 save-header, named set-piece, split tactical-effectiveness and bounded large-save fixes.
- Retain separate disk budgets for save import, preparation and batch simulation, with the actual data path in errors.


## 未发布

- 新增真实AI战术批量生成：读取每队现任主教练、当前阵容和你自己的主教练，用本机原版引擎做 0 tick 对局准备并回读完整双阶段战术；每个对手生成对手主场/对手客场两套（列表显示为「球队主场战术/球队客场战术」）并直接替换第1/2套，支持进度条、并行生成与缓存增量补齐；缓存绑定引擎与生成协议身份，引擎或适配器变化后失效重生成；导出与导入客队战术池按球队/变体合并真实战术与可用预设并报告遗漏，空库不再阻断预设导出。
- 客队战术池统一属性核对：开启统一属性时，每名首发在战术位置的熟练度固定为满 20，其余属性统一为可配置面板值（默认 15），并在展开后核对。
- 重新设计存档战术导出：可从存档中任意已载入联赛导出对手战术，每位主教练按主/次偏好阵型各生成一套原装预设，文件按「俱乐部-教练-第x套战术」命名并平铺写入导出目录。
- 联赛与国家名称改为读取本机 FM27 游戏数据库（lang_db.dat），并按存档 ID 交叉校验；读取失败时回退到联赛编号。
- 客队战术池导入不再去重，支持重复加入同一套战术；池上限调整为 128 套。
- 重新设计「存档战术」与「客队战术池」页面：联赛选择、球队/教练/两套战术表格、导出与导入主流程，移除旧页面冗余控件。
- 存档战术页的联赛与国家名称跟随界面语言显示中文或英文（读取 FM27 游戏数据库的中文名称表）；同一联赛只列出一条，自动选择进行中或最近的赛程。
- 联赛教练偏好改为直接读取一线队教练分配，不再依赖仅对部分存档可用的球队表；一线队主教练空缺的球队明确标记为不可用。
- 新增存档战术页面：识别存档后按当前联赛浏览除玩家以外的教练偏好预设战术，可导出到本机文件夹或一键导入客队战术池。
- 客队战术池改为侧边栏独立页面，支持导入本机 FMF 或从存档页面导入联赛对手预设；底栏快速模式旁新增随机模式开关，按权重逐场抽取客队战术。
- 统一客队球员属性只统一能力属性，首发按抽中战术的对应位置获得最高位置熟练度，避免此前整队位置熟练度统一为 15 后明显变弱。
- 修复赛季结束后读取存档时无法识别当前联赛、导致存档战术页面提示教练偏好读取失败的问题。

## v1108.5 — 2026-11-08

- Import career saves, edit match squads and run home and away matches against selectable same-league opponents.
- Preview both tactical phases using presets matched to the head coach's saved preferences.
- Preserve position settings when swapping players, correct Chinese transition labels and add experiment management.
- Add optional manual tactical effectiveness settings for both sides.

## v1106 — 2026-11-06

- Add actual interface screenshots to both player guides.
- Serve `engine-settings.js` from the static route allowlist so engine diagnostics and manual path selection initialize correctly. The v1103.2 release is retained. New desktop builds display v1106 and self-test the engine settings endpoint.

## v1103.2 — Public release

- Publish FM Tactics Lab under MIT with Chinese and English player documentation.
- Release the original `FM27战术推演_v1103.2.exe`, unchanged.
- Publish the corresponding desktop application payload and native adapter sources.
- Include double-phase tactics, player input editing, set pieces, batch comparison, original match statistics and full/quick collection modes.
- Include graded engine compatibility and manual game-path selection.
- Keep career-save versus modules in later development versions.
- Add standalone source preparation, build and export scripts. Local initial inputs can be read from the verified release EXE.
