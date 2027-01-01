# FM Tactics Lab

[简体中文](README.md) | **English**

**Test your tactics locally with the original FM27 match engine.**

> This is a fork of [lqf0624/fm-tactics-lab](https://github.com/lqf0624/fm-tactics-lab), based on v1216. It adds complete English, faster batches, team quality, venue and opponent mix, a sampling plan for the labs, Find best tactic, a check of every tactic against the game's rules, a queue for experiments, pausing, and a season simulator. Downloads are under [Releases](https://github.com/ambivalentotter/fm-tactics-lab/releases). Tested with real matches on Windows with Steam 27.2.1 only.

Configure both squads in Free Simulation or import an FM27 career save to play opponents from the same league. Compare scores, xG, shots, possession and passing statistics across complete matches.

Use it to explore which formation suits your players, how pressing or role changes affect performance, and whether an advantage holds across repeated matches.

## Interface preview

Edit possession and out-of-possession formations, team instructions and player roles side by side.

![Dual-phase tactical boards and team instructions](docs/screenshots/tactics.png)

The screenshots show Free Simulation with the included example players. The interface is in Chinese.

Save tactics: read a career save, browse any loaded league's coaches by primary and secondary preference preset, then export or add them to the opponent mix.

![Save tactics page](docs/screenshots/save-tactics.png)

Opponent mix: play against several tactics with exact shares, from local FMF files or the save tactic library.

![Away tactic pool page](docs/screenshots/away-pool.png)

## How it works

The tool loads the original match engine from your local FM27 installation. It supplies player and tactical inputs, then runs the original code for decisions, movement, passing, challenges, shooting and match rules until the match finishes naturally.

```text
Players and tactics → Original engine runs a complete match → Scores, events and statistics → Batch comparison
```

**Match calculation and visual presentation are separate layers.** The engine advances players, the ball and match events; the match view presents those states. FM Tactics Lab runs detailed matches in the background and collects their results without displaying the pitch.

### Is this a played match, a holiday simulation, or Instant Result?

The tool runs the **original detailed match calculation**, corresponding to the detailed simulation layer used when entering a match. Set your inputs before kickoff, let the engine finish, then inspect the results. Live player interventions such as changing tactics or giving touchline instructions belong to the normal game interface.

A complete background simulation can also use detailed match logic. Holiday and Instant Result additionally involve game-level task scheduling and assistant management. Think of this project as a way to run the original detailed engine repeatedly for tactical experiments.

### Comparing results

Player actions and match rules use the original implementation. Scores, xG, shots and passing statistics are read from native match objects.

Each batch uses a sequence of random seeds. When comparing a saved reference with an edited setup, both variants run with the same seed sequence. Repeated matches help show average changes and variability.

## Download and launch

Download the unified Windows EXE from [GitHub Releases](https://github.com/lqf0624/fm-tactics-lab/releases). Quit the previous version before launching the update, then read your save again in Save Matchups.

The latest verified Steam build is `27.2.1+2536568`. For Steam, open the client and sign in to the account that owns the game. The app looks for the installation automatically. You can also select the game root containing `fm_Data` and `shared` in Engine Settings.

The EXE includes its Python runtime. Players do not need Python or a compiler. The interface follows the Windows display language and supports Chinese and English. Source setup is described in the [developer guide](docs/DEVELOPMENT.md).

## [v1216](https://github.com/lqf0624/fm-tactics-lab/releases/tag/v1216)

- Added the original match engine and save reader support for Steam FM27 `27.2.1+2536568`, including Free Simulation, Save Matchups, experimental tactical execution, match importance and detailed event export.
- Save Matchups now preselects the tactic selected in the save, preserves manual tactic choices, and prompts you to choose when the active slot cannot be verified.
- Fixed missing shirt numbers in newer saves and a missing player name interrupting Chinese name generation for an entire batch.
- Updated the save reader's fixture and league detection for the latest build and retained compatibility with older saves.

## [v1211 · December 11, 2026](https://github.com/lqf0624/fm-tactics-lab/releases/tag/v1211)

- Updated to fmsave 0.18.2 to restore missing youth intakes and first-team players. Read the same save again in the app to rebuild the squad. You can use the original file.
- Fixed zero values in the pre-match player log. On supported Steam 27.1.1 and 27.2.0 builds, detailed mode logs player condition at kickoff and full time. Quick mode skips these snapshots.
- Support for the Steam FM27 `27.2.0+2531741` match engine and saves. Thanks to [jtstothard for PR #30](https://github.com/lqf0624/fm-tactics-lab/pull/30).
- Export detailed match events, including shot xG, passes and turnovers. Thanks to [Rankf for PR #27](https://github.com/lqf0624/fm-tactics-lab/pull/27) for single-club season simulation and career calibration.
- The win rate card shows a short comment when a Free Simulation or Save Matchups experiment finishes.

### Single-club seasons

On supported Steam 27.1.1, 27.2.0 and 27.2.1 builds, open PowerShell in the folder containing the EXE and run the following command. The separate season window currently uses Chinese labels. Native match tests pass on 27.2.1. A full-season play-test on this build is still pending.

```powershell
.\FM27-Tactics-Lab-v1216.exe --season
```

Select a save from before your first league match. The simulator can automatically identify the Premier League and La Liga. It follows one club through the league schedule and saves an HTML report in the data folder under `seasons`. Matches use the native engine. Between matches, the tool estimates recovery and fatigue from a model.

To calibrate with an ongoing career, choose a branch name and select `从本次存档校准`. Reuse that name for subsequent saves from the same timeline. Mid-season saves can supply calibration data. For a full season, return to the pre-season save and clear the calibration checkbox.

## v1126

The unified Windows EXE now supports the original match engine from Xbox PC / Game Pass FM27 `27.1.1+2511875`. If Xbox auto-discovery misses your installation, select the game's `Content` folder in Engine Settings. Thanks to [seva324](https://github.com/seva324) for contributing and testing the adapter. [v1126 release notes](https://github.com/lqf0624/fm-tactics-lab/releases/tag/v1126)

## v1125

- Support Steam FM27 `27.1.1+2511875` saves and the original match engine. The unified EXE retains the Steam 27.1.0 and existing Epic adapters.
- Fix club selection in careers with multiple human managers, league discovery in some large saves, and save imports left pending after the app is forcibly closed.
- Show the result summary first and display the exact tactics used for A and B. Search previous experiments by name or choose a past result to compare win rate, goals, and points per match.
- Save edited tactics as FMF from the board. Automatic parallel mode chooses a worker count when a batch starts using available resources and an optional memory budget. Manual selection remains available.

The Tauri app uses pipes for backend requests. Its default data folder is `%LOCALAPPDATA%\FM27TacticsDesktop`. You can choose another folder at startup or in Settings.

Open **Attribute Lab** from the tactics board to test individual attribute increases for selected starters. It pairs matches on the same seeds and uses a fresh seed set to validate shortlisted changes. In career-save mode, open **Select save opponents** inside Attribute Lab to filter clubs by league and mix up to 120 available opponents from the five major leagues in one batch. In Free Simulation, use the current opponent or the opponent mix. Compare xG difference and effect per attribute point, then export an HTML report. The role-attribute research originated in [PR #18](https://github.com/lqf0624/fm-tactics-lab/pull/18).

## Career-save matches

1. Switch to **存档对战** (Career-save Matches), import an FM27 .fm save, and select a managed club or a club from the loaded top five leagues.
2. Load its tactic, or explicitly reuse the current board with the selected real squad; review first-team attributes and adjust the lineup and bench.
3. Select same-league or cross-league opponents. Preview their in-possession and out-of-possession boards, then run home and away matches.

Opponent tactics use a built-in preset selected from the head coach's saved style and formation preferences. A team is selectable when both the coach and preferences can be verified. Opponent squads load in batches as needed. You can track or cancel match preparation.

## Save tactics

On **存档战术** (Save Tactics), read a save, then pick any loaded league in the game world to list every opponent head coach's preferences, excluding your club. Each coach produces up to two original game presets: one for his primary preferred formation and one for his secondary formation (tactic 1 and 2; a single preset remains when the secondary preference is missing or identical). Export the league's tactics into a local folder or add them to the opponent mix in one click; pool imports are not deduplicated, so the same tactic may be added more than once. Exported files follow `club-coach-第1套战术.fmf` / `club-coach-第2套战术.fmf` (the tactic suffix is Chinese). League and country names are read from the local FM27 game database and follow the interface language (Chinese or English); each league is listed once, using the active or nearest schedule, and unavailable names fall back to league numbers. Exported files are preset approximations, not the actual match-day tactics.

Opponents in your current league can also batch-generate **real AI tactics**: for each club the tool reads its current head coach, current squad and your own coach, runs the original engine's zero-tick match preparation, and reads back the AI-generated two-phase plan (mentality, team instructions, roles and duties, player instructions and phase mapping). Every opponent produces two plans - tactic 1 for the opponent at home and tactic 2 for the opponent away - and they replace the two list columns (shown as `club home tactic` / `club away tactic`). Generation shows a progress bar, caches finished variants and only fills missing clubs and contexts on later full runs, while a single-club button rebuilds both of that club's plans; the cache is bound to the generation engine identity, so a changed original engine or native adapter invalidates it and regenerates. Export as `club-coach-主场战术.fmf` or `club-coach-客场战术.fmf` or import straight into the opponent mix; export and pool import merge generated plans with still-available manager presets per club and variant, keep presets for clubs without generated plans and report them as omitted. This is the original AI's output in a controlled preview context (current save squad, fixed preview seed 0 and the tool's default player-side template), not a recording of a finished match; a real fixture is generated by the in-game AI from its own squad and context, and this tool never recalculates per match - the opponent mix stores this fixed plan. Clubs whose coach profile falls outside the engine's supported range keep their presets and show the failure reason.

![Batch real AI tactic generation progress](docs/screenshots/save-tactics-progress.png)

## Season simulator, detailed analysis and limits in the labs

From pull request 33 by [ytytujru](https://github.com/ytytujru).

**Season.** With a team loaded from a save, "Season" in the save area plays its whole league season round by round, 1 to 50 seasons at once. Cards, injuries, condition and morale of each match decide the next line-up; each of these can be switched off. The card rules of the Premier League, La Liga, Serie A, the Bundesliga and Ligue 1 are built in; set your own if you like, or only the ban for a straight red card. A second tactic can be used for away matches, against the strongest opponents, or against teams better than yours; on request every season is also played without it, on the same calendar and seeds, and the difference in points is given with its 95% range. A season runs like any experiment, with pause, resume and cancel. Points are the team's own; there is no league table.

**Detailed analysis.** Ordinary, A/B and save match results have a section with results by venue and opponent strength, goals by 15-minute period, and every player's goals, assists, cards and minutes. Choose the columns. It describes the matches played; whether A and B differ is tested in "A/B comparison".

**Limits and weights in the labs.** Options that exceed your limits for cards, goals conceded or draws are marked, and you can rank by your own weights. What counts as proven does not change. Cards are only counted when "Record cards" was on.

**Opponents and results.** Pick save opponents at random or clear the choice; the table by opponent shows the league and wins, draws and losses.

**Without the game's reader.** Open tactic files (.fmf) can be imported when the engine is not available, for example right after a game update. What cannot be read safely is refused with the reason. Files that the game itself saved and exporting need the engine.

**Data folder.** "Open folder" shows your data in Explorer. "Remove leftover files" deletes old errors and temporary files left by interrupted work; experiments, saves, imported and exported files stay.

## Free Simulation

### 1. Configure both squads

Start with the included player inputs and choose each side's starting lineup. Both sides can be edited independently. In **球员属性** (Player Attributes), adjust abilities and positional familiarity. Export a full JSON setup to keep your experiment.

![Player attributes and whole-squad editing](docs/screenshots/players.png)

### 2. Import or edit a tactic

Open **战术板** (Tactics Board):

- Use **导入主队／客队比赛战术 FMF** to import a home or away tactic.
- Edit **有球阶段** (In Possession) and **无球阶段** (Out of Possession) separately; both phases share the starting lineup.
- Drag shirts to swap players while keeping roles, duties and instructions attached to their positions. Moving to an empty position prompts for confirmation if any settings need to change.
- Adjust mentality, passing, pressing and other team instructions.
- Configure or import set-piece routines separately in **定位球与职责** (Set Pieces and Responsibilities). **Import all set pieces** loads a file saved with all set pieces in the game and shows what will be replaced first. **Undo import** brings the previous routines back. Takers stay as they are.
- **Opponent mix**: tick the option beside Run matches to import FMF files and set each tactic's share. Every tactic plays its exact share of the matches, spread evenly over the seeds. Save tactics can add tactics without switching the mix on. Without the tick the current opponent tactic is used, and the mix is kept.

**Rules for tactics**: every tactic is checked against the game's own rules when it is loaded and again before a match. The answer depends only on the tactic and the game version. A tactic that breaks a rule is refused with all its problems at once: the phase, the position, the player and the reason. Examples are a role the game does not offer at that position, two goalkeepers, overlap together with underlap, or an instruction the role cannot have. Instructions that the role fixes anyway are fine, and so is marking a specific player without naming one. An instruction that the game offers only at other positions is shown as a note and blocks nothing. An instruction that the role switches off at that position is refused.

A complete plan that breaks the rules opens only after you have seen and accepted a list of every correction. If saved tactics have to be corrected at start-up, each change is listed too, and every start of an experiment asks until you have confirmed them. Tactics in an opponent mix that break the rules are marked in the list and have to be removed before a run. The tactics of opponents from a save, also in a season, were made by the game and play as they are; anything in them that this app's rules would not allow is listed by club with the results.

Imported tactics remain editable. With an opponent mix, the opposing starters get full familiarity with the positions of the tactic they play.

**Team quality and venue**: instead of the edited squads, a run can use uniform squads in which the tested team is the underdog, even or the favourite, one or several at a time. Every setup can be played both home and away. **Set all position familiarity** gives every player of a team full familiarity with his position in one step.

### 3. Run matches

At the bottom, set the starting seed, matches per variant and worker count, then select **运行比赛** (Run Matches). The recommended worker count is the number of logical processors, or fewer when memory is short (384 MiB per worker, with 2 GiB kept free). Start with a small batch to check your setup. **Pause** in the bottom bar stops the engines and keeps every finished match; **Resume** plays the rest.

| Setting | Purpose |
| --- | --- |
| 起始种子 — Starting seed | Controls the batch's seed sequence for later comparison |
| 每方案场数 — Matches per variant | Number of matches for each setup |
| 并行数 — Workers | Number of concurrent native workers |
| 快速模式 — Quick mode | Complete detailed matches, scores and team statistics, with reduced player-event collection |
| 完整模式 — Full mode | Also collects and checks scorer, assist and card details |

**Quick mode still runs complete detailed matches.** The difference is the scope of event collection and validation.

### Queue and several experiments at once

While matches are being played, every start button (ordinary run, A/B, league test, set pieces, attribute analysis, the labs, retest and resume) says "Add to queue". The settings and tactics are fixed at that moment; later edits change nothing in what waits. The queue is one line above the bottom bar and unfolds to a list: what is playing with its progress, speed and time left, what waits with its place and number of matches, and what is paused. Waiting experiments can be moved with the arrows or by dragging, and removed. Pausing one lets the next start; resuming puts it at the front. One that fails or is cancelled does not hold up the others.

"Run at once" sets how many experiments play side by side (1 by default). The worker count is the total for all of them, shared equally; when one ends, its workers go to the others. It does not make the matches faster in total: each experiment is slower. Results do not depend on it: the same settings and seeds give the same matches. With experiments of different worker counts the largest is the total.

The results page stays on the experiment you opened while others start, play and end. After closing the app the queue is kept in order, and interrupted experiments are marked paused. Nothing starts by itself: "Start queue" goes on. An experiment that was still reading opponents from a save when the app was closed has to be started again.

### 4. Read the results

Open **实验结果** (Results) for batch summaries, averages and individual matches. Full mode includes player-event details. Export individual results as CSV to keep your own comparisons.

Failed matches are listed separately. Aggregates use completed matches that passed validation.

![Paired tactical comparison and native team statistics](docs/screenshots/results.png)

Example: six completed matches per variant, showing the comparison, xG, shots, possession and passing statistics.

## Example: does stronger pressing help?

1. Load your original tactic, confirm both squads and set pieces, and save it as the reference.
2. Increase pressing while keeping the other inputs unchanged.
3. Enable **与已保存战术对比** (Compare with Saved Tactic), choose the seed and batch size, then run.
4. Compare goals for and against, xG, shots and possession.
5. Try another seed sequence or opponent setup, or swap home and away, to examine stability.

With 100 matches per variant, the tool runs 100 reference matches and 100 edited matches: 200 in total. The saved reference contains the entire setup, so changing one thing at a time makes the comparison easier to interpret.

## Reading the numbers

| Question | Look at |
| --- | --- |
| Is attack improving? | Goals, xG, shots and shots on target |
| Is defence improving? | Opponent goals, xG, shots and shots on target |
| Is the playing style changing? | Possession, passes and completed passes |
| Is the advantage stable? | Multiple seed sequences, opponent setups and home/away comparisons |

For example, after increasing possession, check whether the side also creates more or better shooting opportunities.

### Comparison with the saved tactic

The results page lists xG for and against, the xG difference with a 95% range, goals and points for A, B and B minus A, in total, per team quality and per opponent.

### Role, instruction and position labs

The labs on the tactics board test changes of role, position, player instruction and team instruction. With the **Automatic** plan you choose the smallest xG difference that matters to you and the confidence (80, 90, 95 or 99%). The tool screens many changes at once, plays those that are left again on fresh matches, and stops each one as soon as it is settled. The form shows the expected number of matches. **Set match counts manually** keeps fixed counts. The position lab tests one role at each new position first, which takes the fewest matches: the role of the teammate on the other side, or the one strong tactics use most there. It is only a place to start; you can choose another role for each position, or test all roles at once. Methods, formulas and limits are in [Statistics](docs/STATISTICS.en.md).

### Find best tactic

This mode searches for a better tactic among the changes you allow, then plays it against your own tactic on fresh matches. It reports the gain in xG with a 95% range. You can also start from several whole tactics. The result can be saved as an FMF file. The method is described in [Statistics](docs/STATISTICS.en.md).

### Starting conditions

Both full squads start with condition and match sharpness at 100%, accumulated fatigue at 0, morale at 20/20, team cohesion at 80 and club cohesion at 100. States evolve normally after kickoff. This makes repeated tactical comparisons easier; consider actual fatigue, morale, cohesion and injuries when applying findings in your season.

### Tactical effectiveness experiment

Set tactical understanding, player buy-in and opposition information separately for each team on a 0–100 scale. The native engine calculates player ability contributions from each player's CA and suitability for both phase roles. The experiment is off by default. Career-save effectiveness values are not yet available.

The opponent mix can be combined with experimental tactical execution. Each side retains its three manual scores, while the native engine computes ability contribution from the current roster CA and the two-phase roles of the tactic played. Execution matches use isolated processes and run more slowly than normal reused sessions. The mix changes tactics and retains the current opposing squad. Native-generated tactics remain incompatible with the mix.

## Save and export

On the verified Steam FM27 27.1.1, 27.2.0 and 27.2.1 builds, **Export detailed match events** adds a per-match JSONL download in full-match simulations. This option is off by default. The single-club season window offers the same option, also available as `--event-telemetry` in its Python entry point, and links the compressed match files from the season report.

The export includes shot xG and coordinates, passes, possession changes, and disciplinary records. Each event has a match identifier and an engine tick when available. Unknown fields are left empty.

- **Full setup JSON:** save both sides and reopen the setup for later experiments.
- **Tactic FMF:** export the selected side's tactic; set pieces have separate export controls, for one routine or all of them.
- **Match CSV:** save individual results for analysis.
- **Compressed match logs:** the app compresses each experiment's match logs in the background, 64 matches to a file, in the `packs` folder of the experiment. This is lossless: every log comes back byte for byte, and a loose file is deleted only after it has been compared with the compressed copy read back from disk. Downloading a log, continuing an experiment and checking its matches work as before. Experiments of earlier versions stay as they are until you choose **Compress the match logs of finished experiments** under **Data folder**; running and paused ones are never included. Older versions of the app cannot fully use compressed experiments: they cannot download their logs or continue them. Do not continue a paused experiment in an older version: it would be marked as failed. To restore an experiment's loose files, run `python src/match_packs.py unpack <experiment folder>` from the source code.
- **Experiment history:** name, find, rename or delete experiments. Confirming deletion removes their local results and logs.
- **Tray menu:** open the local results directory or exit the desktop tool.

## Version and project information

The current source version is **v1114**, for Windows x64. The adapter reference build is `27.0.1+2503222`. Tool code is licensed under MIT; the engine and game resources come from your local installation.

Original engine code and a career match's complete conditions are separate considerations. This tool standardizes starting states; inputs, random states and in-match interventions affect results. Evidence and validation scope are described in [Simulation Fidelity](docs/SIMULATION_FIDELITY.md).

For startup, path or version issues, see [Troubleshooting](docs/TROUBLESHOOTING.md). Developers can read the [build guide](docs/DEVELOPMENT.md), [contribution guide](CONTRIBUTING.md) and [third-party notices](THIRD_PARTY_NOTICES.md).

The interface follows the Windows display language. Simplified Chinese and English are supported, with English as the fallback. Player names, club names, tactic data and raw logs retain their original text.

## v1113.1 compatibility

The Windows EXE supports both Steam and Epic and selects the native adapter from the installed game. The Tauri desktop interface uses standard I/O pipes for backend requests.

Supports the November 12 Steam hotfix (`27.0.1+2503222`). Start a new batch with this build. To resume an unfinished batch, retain the original tool and game build used for that batch.

A Manchester United save re-saved on this build was imported and used for 38 native matches with tactical execution enabled. Startup failures now report the diagnostic log path.
