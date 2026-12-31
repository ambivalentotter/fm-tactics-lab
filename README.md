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
- **Match conditions.** Play as underdog, evenly matched or favourite, home and away, against several tactics with exact shares.
- **Clearer A/B results.** xG, goals and points for both tactics, with a 95% range for the xG difference, in total, per team quality and per opponent.
- **Labs that plan their own matches** and say which changes are proven and which are not.
- **Find best tactic**, a search over the changes you allow, checked on fresh matches.
- **Pause and resume**, also after the app was closed.
- **Fixes** for role duties, sample line-ups, stuck or cancelled experiments, damaged match files and players moved to the other side.

Experiments made with v1216 open in this version. v1216 does not show experiments made with this version.

## Compare two tactics

1. Choose **Free simulation**. Import your tactic with **Import Home Match tactic FMF**, or edit the board. Import an opponent for the away side, or tick **Opponent mix** to play several.
2. Select **Save current as reference A**.
3. Change the tactic, or import another one. This is B.
4. Tick **Run A/B comparison**, set **Matches per scenario**, and choose **Team quality** and **Venue** if you want them.
5. Select **Run matches**. The results are under **Experiment results**.

Luck decides much of a single match: the xG difference varies by about 1.3 from match to match. With 1,000 matches per tactic the 95% range is about ±0.11 xG, and most single changes are worth less than that. If the range includes 0, the matches do not show which tactic is better.

**Fast mode** plays the same complete matches but collects only scores and team statistics.

## Labs

Select **Lab** on the tactics board to test player attributes, roles, team instructions, player instructions, or positions with roles.

![Team Instruction Lab with opponents, team quality and the expected number of matches](docs/screenshots/labs.png)

With **Automatic** sampling you choose the smallest effect that matters to you and the confidence. The lab tests many changes in the same matches, then plays the promising ones again on fresh matches and stops when the answer is clear. The form shows the expected number of matches before you start. **Set match counts manually** keeps fixed counts.

## Find best tactic

Choose which players may change, and what: roles, or with **Experimental** also positions, player instructions, team instructions and mentality. A search plays 2,500, 5,000 or 10,000 matches. Its last part plays the tactic it found against your own on fresh matches and reports the gain with a 95% range. You can also rate whole tactics against each other. The result can be saved as an FMF file for the game.

![Find best tactic with the players who may change](docs/screenshots/best-tactic.png)

How the labs and the search work, with formulas and limits: [Statistics](docs/STATISTICS.en.md).

## Career saves

**Save match mode** reads an FM27 save, so that you can play your real squad and tactic against clubs from your league or the five major leagues. The opponents use a preset that fits their head coach.

**Save tactics** lists the coaches of any loaded league with their preferred tactics, which you can export or add to the opponent mix. For opponents in your league the original engine can also generate their real AI tactics, at home and away.

### Single-club seasons

The original project includes a season simulator for one club. Open PowerShell in the folder with the EXE and run:

```powershell
.\FM27-Tactics-Lab-v1216-fork-16.exe --season
```

Choose a save from before your first league match. It follows the club through the league schedule and writes a report to the data folder. The season window is in Chinese.

## How it works

The app loads the match engine of your own FM27 installation, gives it the players and tactics, and lets it play each match to the end without showing the pitch. Scores, xG, shots and passes are read from the engine. Decisions, movement and match rules are the game's own.

Both teams start with full condition and match sharpness and with the same morale and cohesion, so that tactics are compared under equal conditions. Injuries, tiredness and morale in your own season can change what works best. More in [Simulation Fidelity](docs/SIMULATION_FIDELITY.md) (Chinese).

Experiments, tactics and logs stay on your PC. The default data folder is `%LOCALAPPDATA%\FM27TacticsDesktop`; you can choose another one in the app.

## Documents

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
- [ytytujru](https://github.com/ytytujru): player identity in saves and five-league testing ([PR 19](https://github.com/lqf0624/fm-tactics-lab/pull/19))
- [seva324](https://github.com/seva324): Xbox PC / Game Pass support ([PR 24](https://github.com/lqf0624/fm-tactics-lab/pull/24))
- [jtstothard](https://github.com/jtstothard): Steam 27.2.0 support ([PR 30](https://github.com/lqf0624/fm-tactics-lab/pull/30))

Save reading uses [fmsave](https://pypi.org/project/fmsave/). See the [third-party notices](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE), as in the original project. The license covers the tool's code. The match engine and game data belong to their owners and come from your own installation.
