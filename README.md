# FM Tactics Lab

**English** | [简体中文](README.zh-CN.md)

**Test your tactics with the original FM27 match engine, on your own PC.**

FM Tactics Lab plays hundreds or thousands of complete FM27 matches in the background and compares the results. Use it to find out which of two tactics is better, which role or instruction helps, or whether an advantage holds against different opponents.

> **Original project:** [lqf0624/fm-tactics-lab](https://github.com/lqf0624/fm-tactics-lab) by [lqf0624](https://github.com/lqf0624) and its [contributors](#credits). This fork is based on their v1216 and adds the features listed below.

![Tactics board with both phases and team instructions](docs/screenshots/board.png)

## Download

1. Download the EXE from the [latest release](https://github.com/ambivalentotter/fm-tactics-lab/releases/latest). It is a single file and needs no installation.
2. Close any older version of the app.
3. Start Steam and sign in to the account that owns FM27, then open the EXE. The game itself does not have to run.

The app finds the game by itself. If it does not, open **Local engine** at the top and choose the folder that contains `fm_Data` and `shared`. The EXE is not signed, so Windows may show a warning the first time.

You need Windows x64, WebView2, the Microsoft Visual C++ x64 runtime and an installed copy of FM27. The interface follows the Windows display language: Chinese on a Chinese system, English on all others.

| FM27 version | Status in this fork |
| --- | --- |
| Steam 27.2.1 | Tested with real matches |
| Steam 27.1.0, 27.1.1, 27.2.0 · Epic 27.0.1, 27.1 · Xbox PC / Game Pass 27.1.1 | Supported by the original project's adapters, included unchanged; not tested with real matches in this fork |
| Mac, Linux | Not supported |

## What this fork adds to v1216

- **Complete English**, with the game's own names for roles, positions and instructions.
- **Faster batches.** Engines stay open between matches, and each finished match is saved once.
- **Tactic list.** All tactics to test and to play against in one list, kept between sessions. Import many FMF files at once.
- **Comparisons** of 2 to 48 tactics against the same opponents, or of your team with a saved setup (A/B), with estimated points, xG, goals, points won and 95% ranges.
- **Experiment history.** All experiments by day with their results, to search, narrow, hide or delete.
- **Tactic record.** How one tactic fared against every other, over all your experiments, with its own estimated points.
- **Match conditions.** Underdog, evenly matched or favourite, home and away, with exact shares for several opponents.
- **Labs that plan their own matches** and say which changes are proven and which are not.
- **Find best tactic** for up to eight tactics in a row: a search over the changes you allow, checked on fresh matches.
- **Season** of your club from a save, round by round, with cards, injuries, condition and morale.
- **Queue.** Experiments wait their turn or run side by side. Pause and resume, also after the app was closed.
- **Start Football Manager** from the app, with the running experiments paused meanwhile.
- **Rules check.** Every tactic is checked against the game's own rules, and every problem is named.
- **Set pieces:** import and export all set pieces of a team in one file.
- **Compressed match logs**, without losing a byte.
- **Fixes** for role duties, sample line-ups, stuck or cancelled experiments, damaged match files and players moved to the other side.

Experiments made with v1216 or an earlier version of this fork open in this version. v1216 does not show experiments made with this version. Version 16 of this fork cannot download the logs of compressed experiments or continue them, and marks a paused one as failed if you try. This version compresses its own experiments automatically, and older ones only when you ask for it.

## Compare two tactics

1. Choose **Free simulation**. On the tactics board, click the button beside **Matches** in the bottom bar and choose **Tactic list**.
2. Import the FMF files with **Import FMF**, or add the tactics on the board.
3. Tick **Test** for the two tactics and **Opponent** for the tactics they should play.
4. Set **Matches** for each tactic. **Options** has team quality and venue.
5. Select **Run matches**. The results are under **Experiment results**.

![Tactic list with the boxes Test and Opponent](docs/screenshots/tactic-list.png)

To compare more than the tactic, for example players or set pieces, choose **Home v Away** in the same window and save the present setup as A. Everything else is described in the [user guide](docs/GUIDE.en.md).

Luck decides much of a single match: the xG difference varies by about 1.25 from match to match. Tactics are therefore compared by estimated points, which use the chances, goals and points of all matches. With 1,000 matches per tactic the 95% range is about ±0.08 points per match, and most single changes are worth less than that. If the range includes 0, the matches do not show which tactic is better.

**Fast mode** plays the same complete matches but collects only scores and team statistics.

## Labs

The **Lab** page tests roles, positions with roles, player instructions, team instructions or player attributes, one change at a time.

![Team Instruction Lab with opponents, team quality and the expected number of matches](docs/screenshots/labs.png)

With **Automatic** sampling you choose the smallest effect that matters to you and the confidence. The lab tests many changes in the same matches, then plays the promising ones again on fresh matches and stops when the answer is clear. The form shows the expected number of matches before you start. **Set match counts manually** keeps fixed counts. You can mark options that exceed your limits for goals conceded, draws or cards; this changes nothing in what counts as proven.

## Find best tactic

Choose which players may change, and what: roles, or with **Experimental** also positions, player instructions, team instructions and mentality. A search plays 2,500, 5,000 or 10,000 matches. Its last part plays the tactic it found against your own on fresh matches and reports the measured gain with a 95% range. This part ends early when the answer is clear; you can have the rest played for a narrower range.

Several tactics are searched one after another. An optional final round ranks the originals and the new versions against the same opponents. Results can be saved as FMF files for the game.

![Find best tactic with the players who may change](docs/screenshots/best-tactic.png)

How the labs and the search work, with formulas and limits: [Statistics](docs/STATISTICS.en.md).

## Career saves

**Save match mode** reads an FM27 save, so that you can play your real squad and tactic against clubs from your league or the five major leagues. The opponents use a preset that fits their head coach.

**Tactics from a save** lists the coaches of any loaded league with their preferred tactics, which you can export or add to the tactic list as opponents. For opponents in your league the original engine can also generate their real AI tactics, at home and away.

### Season

With your team loaded from a save, **Season** in the save area plays its whole league season round by round, up to 50 seasons at once. Cards, injuries, condition and morale of each match decide the next line-up. The card rules of the five major leagues are built in. A second tactic can be used for away matches or against strong opponents, and its effect on the points can be measured on the same calendar and seeds. Points are your team's own; there is no league table.

The season window of the original project is still included. Open PowerShell in the folder with the EXE and run:

```powershell
.\FM27-Tactics-Lab-v1216-fork-20.exe --season
```

## How it works

The app loads the match engine of your own FM27 installation, gives it the players and tactics, and lets it play each match to the end without showing the pitch. Scores, xG, shots and passes are read from the engine. Decisions, movement and match rules are the game's own.

Both teams start with full condition and match sharpness and with the same morale and cohesion, so that tactics are compared under equal conditions. Injuries, tiredness and morale in your own season can change what works best. More in [Simulation Fidelity](docs/SIMULATION_FIDELITY.md) (Chinese).

Experiments, tactics and logs stay on your PC. The default data folder is `%LOCALAPPDATA%\FM27TacticsDesktop`; you can choose another one in the app.

## Documents

- [User guide](docs/GUIDE.en.md)
- [Changelog](CHANGELOG.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Statistics](docs/STATISTICS.en.md)
- [Building from source](docs/DEVELOPMENT.md)
- [Contributing](CONTRIBUTING.md)

## Credits

FM Tactics Lab was created and is maintained by **[lqf0624](https://github.com/lqf0624)**. The engine connection, the tactics board, save reading, the original labs and the desktop app are the work of the original project. If the app is useful to you, please star [the original repository](https://github.com/lqf0624/fm-tactics-lab).

Contributors to the original project:

- [SeverusZh](https://github.com/SeverusZh): tactic pool, save tactic library and real AI tactics ([PR 2](https://github.com/lqf0624/fm-tactics-lab/pull/2), [PR 3](https://github.com/lqf0624/fm-tactics-lab/pull/3))
- [speedfire-xp](https://github.com/speedfire-xp): Epic Games Store support ([PR 13](https://github.com/lqf0624/fm-tactics-lab/pull/13))
- [Rankf](https://github.com/Rankf): role attribute research and single-club seasons ([PR 18](https://github.com/lqf0624/fm-tactics-lab/pull/18), [PR 27](https://github.com/lqf0624/fm-tactics-lab/pull/27))
- [ytytujru](https://github.com/ytytujru): player identity in saves and five-league testing ([PR 19](https://github.com/lqf0624/fm-tactics-lab/pull/19)); seasons in the main window, detailed analysis, limits and weights in the labs, and reading tactic files without the engine ([PR 33](https://github.com/lqf0624/fm-tactics-lab/pull/33), included in this fork)
- [seva324](https://github.com/seva324): Xbox PC / Game Pass support ([PR 24](https://github.com/lqf0624/fm-tactics-lab/pull/24))
- [jtstothard](https://github.com/jtstothard): Steam 27.2.0 support ([PR 30](https://github.com/lqf0624/fm-tactics-lab/pull/30))

Save reading uses [fmsave](https://pypi.org/project/fmsave/). See the [third-party notices](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE), as in the original project. The license covers the tool's code. The match engine and game data belong to their owners and come from your own installation.
