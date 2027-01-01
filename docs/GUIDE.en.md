# User guide

[简体中文](GUIDE.md) | **English**

- [Teams and tactics](#teams-and-tactics)
- [What to run](#what-to-run)
- [Running matches](#running-matches)
- [Results](#results)
- [Estimated points (xP)](#estimated-points-xp)
- [Lab](#lab)
- [Career saves](#career-saves)
- [Conditions of the matches](#conditions-of-the-matches)
- [Saving, files and data folder](#saving-files-and-data-folder)

## Teams and tactics

The app starts with two example teams. **Player attributes** changes abilities and position familiarity. On the **Tactics board**:

- **Import FMF** in a team's row loads a tactic file. It can be edited afterwards.
- Edit the two phases, in possession and out of possession, separately; both phases share the starting lineup.
- Drag shirts to swap players while keeping roles, duties and instructions attached to their positions. Moving to an empty position prompts for confirmation if any settings need to change.
- Adjust mentality, passing, pressing and other team instructions.
- Configure or import set-piece routines separately in **Set pieces and responsibilities**. **Import all set pieces** loads a file saved with all set pieces in the game and shows what will be replaced first. **Undo import** brings the previous routines back. Takers stay as they are.
- **Add to Tactics** in a team's row puts its tactic into the tactic list, see [What to run](#what-to-run).

### Rules for tactics

Every tactic is checked against the game's own rules when it is loaded and again before a match. The answer depends only on the tactic and the game version. A tactic that breaks a rule is refused with all its problems at once: the phase, the position, the player and the reason. Examples are a role the game does not offer at that position, two goalkeepers, overlap together with underlap, or an instruction the role cannot have. Instructions that the role fixes anyway are fine, and so is marking a specific player without naming one. An instruction that the game offers only at other positions is shown as a note and blocks nothing. An instruction that the role switches off at that position is refused.

A complete plan that breaks the rules opens only after you have seen and accepted a list of every correction. If saved tactics have to be corrected at start-up, each change is listed too, and every start of an experiment asks until you have confirmed them. Tactics in the tactic list that break the rules are marked there; select one to read why, and untick it before a run. The tactics of opponents from a save, also in a season, were made by the game and play as they are; anything in them that this app's rules would not allow is listed by club with the results.

## What to run

The button beside **Matches** in the bottom bar shows what the next run plays. Click it to change that. With **Home v Away** the two teams on the board play each other, each with its own tactic, players, attributes, set pieces, takers and opposition instructions. With **Tactic list** the ticks in the list are played. The ticks stay when you switch.

![Tactic list with one tactic to test and one opponent](screenshots/tactic-list.png)

### Tactic list

One list for everything you test and play against. Import FMF files, or add both tactics on the board with **Add from board**, then tick **Test** or **Opponent** on any row. Drag or use Shift and Ctrl to select several rows; a tick then applies to all of them. Drag the selected rows to move them, also across the line. With one row selected, **Put on the board** loads it there for editing. Order, names and ticks are kept between sessions.

- Nothing ticked: the two teams on the board play. With opponents ticked only, the home team on the board plays against them.
- One or two tactics to test: each opponent gets its exact share of the matches, set in **Share** and spread evenly over the seeds. Two tactics play the same seeds.
- Three or more: all of them are compared in fast mode, with the same number of matches against every opponent. **Drop weak tactics early** stops those clearly behind and gives their matches to the others.

Every tactic is played by the team on the board, with its set pieces, takers and opposition instructions. The opposing starters get full familiarity with the positions of the tactic they play.

### Team quality and venue

Instead of the edited squads, a run can use uniform squads in which the tested team is the underdog, even or the favourite, one or several at a time. Every setup can be played both home and away. **Set all position familiarity** gives all players of a team full familiarity with their positions in one step. Team quality and venue are in **Options** at the bottom.

## Running matches

At the bottom, set the matches per tactic, then select **Run matches**. The bar is the same on every page: matches, tactics, fast mode, and workers or memory budget. Match conditions, seeds, the experiment name and the event log are behind **Options**; the changed ones are listed beside the button. The recommended worker count is the number of logical processors, or fewer when memory is short (384 MiB per worker, with 2 GiB kept free). Start with a small batch to check your setup. **Pause** in the bottom bar stops the engines and keeps every finished match; **Resume** plays the rest.

| Setting | Purpose |
| --- | --- |
| Starting seed | Controls the batch's seed sequence for later comparison |
| Matches | Number of matches for each tactic |
| Workers | Number of concurrent native workers |
| Fast mode | Complete detailed matches, scores and team statistics, with reduced player-event collection |
| Fast mode off | Also collects and checks scorer, assist and card details |

**Fast mode still runs complete detailed matches.** The difference is the scope of event collection and validation.

### Queue and several experiments at once

While matches are being played, every start button (Run matches, save matches, seasons, set pieces, the lab page, more matches and resume) says "Add to queue". The settings and tactics are fixed at that moment; later edits change nothing in what waits. While anything plays, waits or is paused, the queue is one line above the bottom bar that unfolds to a list: what is playing with its progress, speed and time left, what waits with its place and number of matches, and what is paused. Waiting experiments can be moved with the arrows or by dragging, and removed. Pausing one lets the next start; resuming puts it at the front. One that fails or is cancelled does not hold up the others.

"Run at once" sets how many experiments play side by side (1 by default). The worker count is the total for all of them, shared equally; when one ends, its workers go to the others. It does not make the matches faster in total: each experiment is slower. Results do not depend on it: the same settings and seeds give the same matches. With experiments of different worker counts the largest is the total.

**Running workers** in the queue line changes the total while matches are played: enter a number and select **Apply**. With fewer workers, surplus engines finish the matches they hold and then close, which can take a minute; with more, new engines start. Nothing is played twice, and the results stay the same. The experiments that are playing keep the new number after a pause or a restart, as do the remaining searches of several tactics started together; other waiting experiments keep their own.

The results page stays on the experiment you opened while others start, play and end. After closing the app the queue is kept in order, and interrupted experiments are marked paused. Nothing starts by itself: "Start queue" goes on. An experiment that was still reading opponents from a save when the app was closed has to be started again.

## Results

**Experiment results** shows totals, averages and single matches. Failed matches are listed separately and do not count. Single results can be exported as CSV.

### Comparing tactics

Tick two or more tactics to test in the tactic list and run. Tactics are compared by **estimated points**: how many points per match one tactic brings more than another against the same opponents, with its 95% range. The estimate uses points, goals, xG and shots of the matches played, because points alone are mostly luck. It needs 100 matches per tactic; with fewer, the xG difference decides and the page says so. In a run with home matches only it stands for home matches. **Points won** are the points the matches really brought.

For two tactics the verdict is at the top. Below it are points won and xG difference per match, each with a 95% range, and xG for and against, for A, B and B minus A, in total, per team quality, at home and away, and per opponent. Everything else is under **More statistics**, grouped into attack, defence and ball. Three or more tactics are ranked by estimated points, with the 95% range of each difference; more matches can be added for the ones you tick. **Drop weak tactics early** needs at least 200 matches per tactic. A table below gives the xG difference by opponent, by team quality, or at home and away: one column per tested tactic. Click a heading to sort the rows by that tactic's value or by name, click again to reverse the order, and a third time for the original order. **Team quality** and **Venue** above the tables limit them, and the estimated points beside them, to those matches; the verdict above, and which tactics are first or behind, always rest on all matches.

### Comparing with a saved setup (A/B)

Use A/B when more than the tactic changes. In the **What to run** window of the bottom bar choose **Home v Away** and click **Save this setup as A**. Then change anything about the home team: tactic, starting places, attributes, set pieces, takers or opposition instructions. With **Run A/B** ticked, A and the setup on the board, B, play on the same seeds against the same opponents: the away team on the board, or the ticked opponents of the list. The window and the results page list what B has different from A, and the results give the estimated points of B minus A with their 95% range. A is kept between sessions; you can view it, put it back on the board or remove it.

With a team quality chosen, A and B use the same standard players, so different players do not count. In save match mode A is the tactic as imported from the save or a setup you saved yourself, and the opponents are those chosen from the save.

### Tactic record

Experiment results has two tabs. **One experiment** shows the experiments one by one; its list can be narrowed by tactic and by opponent. **Tactic record** shows how one tactic fared against every other, over all experiments. Choose a tactic, then the experiments it was in (all at first). The list shows tactics with more than 200 matches, a limit you can change beside the search box. Each opponent tactic has one row with matches, wins, draws, losses, points won and xG difference per match with 95% ranges, and xG for and against. Opening a row shows the same figures by team quality, venue, familiarity, experiment, and players, set pieces or engine, wherever they differ. The last row is the total of the rows in the table and shows what it is made of.

A tactic is its mentality, team instructions, positions, roles, player instructions and opposition instructions, whatever its name. Other players, another line-up, or other set pieces, takers and captains are another setup of the same tactic, so A and B of a comparison that differ only in these count for one tactic and are told apart in the open row. Every match counts from the tactic's own side, also where it was the opponent, and a match that two experiments played counts once. Changed versions that a lab or search only tried are left out unless you add them.

### Detailed analysis

Ordinary, two-tactic and save match results have a section with results by venue and opponent strength, goals by 15-minute period, and every player's goals, assists, cards and minutes. Choose the columns. It describes the matches played; whether A and B differ is tested in the comparison table above it.

## Estimated points (xP)

### What the figure is

Estimated points, xP for short, compare two tactics. The figure is the estimated gap in points per match between them when both play under the same conditions. "B minus A: +0.10" means that B brings about 0.10 points per match more than A, or about 4 more over 38 matches.

The figure belongs to the pair and to these conditions. It is not the number of points a team will get in a save, where opponents, fitness, morale and injuries are different. It describes tactics that were played and says nothing about a change that was not.

### Why not points or xG alone

Points decide a season, but the points of one match are mostly luck. They vary from match to match by about 1.25 (standard deviation), while a gap worth finding is often 0.1. Comparing points alone therefore takes very many matches.

The xG difference varies less, but it misses part of what wins points. Many weak shots bring fewer goals than their xG says, and shots on target bring more. A fifth goal is also worth less than a first one.

xP uses points, goals and chances together, all measured in points.

### How it is worked out

**1. Three figures from every match**, seen from the tested tactic's side:

| Figure | Formula |
| --- | --- |
| Points won | 3 for a win, 1 for a draw, 0 for a defeat |
| Goal score | 1.327 × average points of a match in which each side expects 0.8 × its goals |
| Calm score | 1.454 × average points of a match in which each side expects 0.4 × its chances + 0.1 × its goals |

- Chances = xG − 0.09 × shots + 0.17 × shots on target, at least 0.05.
- "Average points" is what a match with these expected goals brings if it is played again and again: 3 × the chance of a win + the chance of a draw. The goals of both sides are taken as independent Poisson counts.
- A win by five counts a little more than a win by one in the goal score. In the calm score the result hardly counts, so it has the least luck.
- Only part of the goals and chances counts, which makes gaps too small. The factors 1.327 and 1.454 bring them back to the size of gaps in real points.

**2. Averages.** With three or more tactics, every combination of opponent, venue and team quality is averaged on its own and counts the same. Two tactics also play the same seeds; every pair of matches of one team quality counts the same, and so does every team quality. Both tactics must have played the same opponents, venues and qualities. Otherwise an easier opponent, more home matches or better players would look like a better tactic.

**3. Unequal teams.** Between unequal teams the same gap in play brings fewer points. Goal score and calm score are therefore multiplied by 0.75 when the tested team is the underdog and by 0.85 when it is the favourite. Points won stay as they are.

**4. One figure.** The gap between the tactics is taken for each of the three figures, and xP is their weighted average. The weights are those with the least expected error. They depend only on the number of matches, never on the results:

| Matches per tactic | Points won | Goal score | Calm score |
| ---: | ---: | ---: | ---: |
| 100 | 0% | 0% | 100% |
| 200 | 0% | 8% | 92% |
| 500 | 0% | 31% | 69% |
| 1,000 | 0% | 49% | 51% |
| 2,000 | 12% | 53% | 36% |
| 5,000 | 41% | 40% | 20% |

The calm score has the least luck but can rate a tactic slightly too high or too low. Luck shrinks with more matches, this error does not. So the goal score joins in above 127 matches, and points won above about 1,200. Percentages are rounded.

### An example

All numbers are made up; the results were worked out with the app's own formula.

**One match.** The tested team wins 2–1, with 1.6 xG to 0.9, 14 shots to 9 and 6 on target to 3.

- Points won: 3.
- Goal score: the sides expect 1.6 and 0.8 goals. Such a match brings 1.941 points on average; × 1.327 = 2.58.
- Calm score: chances are 1.6 − 0.09 × 14 + 0.17 × 6 = 1.36 and 0.9 − 0.09 × 9 + 0.17 × 3 = 0.60. The sides expect 0.4 × 1.36 + 0.1 × 2 = 0.744 and 0.4 × 0.60 + 0.1 × 1 = 0.34 goals. Such a match brings 1.679 points on average; × 1.454 = 2.44.

**Two tactics**, 200 matches each between even teams, at home and away against the same opponent:

| Average per match | A | B | B − A | Weight |
| --- | ---: | ---: | ---: | ---: |
| Points won | 1.345 | 1.540 | +0.195 | 0% |
| Goal score | 1.756 | 1.934 | +0.178 | 8.4% |
| Calm score | 1.811 | 1.910 | +0.099 | 91.6% |

xP = 0.084 × 0.178 + 0.916 × 0.099 = **+0.106** points per match, 95% range −0.027 to +0.238. The range contains 0, so the app reports no clear difference, although B won 39 points more in its 200 matches. Had both played as underdogs, the same matches would give +0.079, with a range of −0.031 to +0.189.

### At least 100 matches per tactic

With fewer matches the formula has not been checked, and luck is larger than most gaps between tactics. Below 100 matches per tactic the xG difference decides, and the page says "Estimated points need 100 matches each". With three or more tactics, xP takes over once every one of them has 100 matches. The labs are an exception, see [below](#where-it-is-used).

### Reading the 95% range

- The whole range is above 0: the tactic counts as better under these conditions. Below 0: as worse. For two equally good tactics this happens by luck in about 5% of cases.
- The range contains 0: there is no clear difference yet. That does not show that the two are equally good.
- The middle is the best estimate, but every value in the range is possible.
- With three or more tactics, the ranges against the first tactic are wider: the chance that any tactic is wrongly shown as behind is at most 5% in all. Against another reference a range applies to that pair alone.

Usual size of the range for two tactics between even teams:

| Matches per tactic | 100 | 200 | 500 | 1,000 | 2,000 | 5,000 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 95% range | ±0.21 | ±0.16 | ±0.11 | ±0.08 | ±0.06 | ±0.04 |

The range covers the luck of the matches, what the three figures usually miss about a tactic, and the uncertainty of the factors. It does not cover:

- other opponents, players, team qualities or venues than those played;
- fitness, morale and injuries in your save;
- the choice of the best of many: the figure of the tactic that comes first is probably a little too high.

### Filters and home matches

With **Team quality** or **Venue** set, xP is worked out again from the matches that are left. Each tactic needs 100 of those as well.

With home matches only, xP is the gap per home match, and the page says "per home match". That is also the case when **Venue** is left unchanged in the options. In the matches checked, home matches named the same better tactic as home and away together, but the gap was about 10% larger. For a whole season, play home and away.

### Where it is used

| Place | What xP decides |
| --- | --- |
| Three or more tactics | the ranking, which tactics are behind and which are dropped early |
| Two tactics, A/B | the verdict |
| Find best tactic | the search learns from the calm score; the proof and the final round are judged by xP |
| Role, position, instruction and attribute tests | the verdict, by the calm score alone |
| Number of matches | the expected range shown before a run and the target of the automatic plan |

The one-change tests count every match by its calm score, with the factor for unequal teams, and show a running estimate below 100 matches too. Their range does not contain what the calm score misses about a tactic, about 0.04 points per match.

The xG difference stands beside xP in these results. It alone fills the table by opponent, and it decides below 100 matches. The results of a single tactic, the tactic record and seasons describe what was played and show no xP: points won and, except for seasons, the xG difference.

### How close it comes

The table shows how far each measure is from the true gap between two tactics, in points per match; smaller is better. The true gap is estimated from all matches of the two tactics, with their luck taken out. In brackets: 95% ranges.

| Matches per tactic | 100 | 200 | 500 | 1,000 |
| --- | --- | --- | --- | --- |
| **xP** | 0.105 [0.094, 0.120] | 0.077 [0.065, 0.095] | 0.052 [0.039, 0.068] | 0.038 [0.024, 0.051] |
| Points won | 0.163 [0.135, 0.177] | 0.119 [0.106, 0.126] | 0.077 [0.071, 0.079] | 0.055 [0.052, 0.056] |
| Goal difference | 0.141 [0.114, 0.158] | 0.106 [0.089, 0.121] | 0.076 [0.057, 0.104] | 0.062 [0.036, 0.099] |
| xG difference | 0.144 [0.094, 0.167] | 0.122 [0.070, 0.149] | 0.106 [0.047, 0.141] | 0.100 [0.035, 0.138] |

It rests on 148 tactics of eight kinds with 90,533 matches between even teams, compared in 3,163 pairs. Goals and xG were converted to points with the factor that suited them best in other matches.

- The constants of xP had been set with these matches among others. Set again without them, they gave the same errors within 0.002.
- The lead over points won is larger than chance explains at 100, 200 and 500 matches, over goals at 100 and 200, and over xG at 500 and 1,000. The other leads are not proven.
- Few tactics had 500 or 1,000 matches. Those columns are mostly calculated from fewer.
- The 95% ranges of xP contained the true gap in 96%, 96% and 95% of cases at 100, 200 and 500 matches.
- For unequal teams this was not tested. The factors 0.75 and 0.85 are less certain, and the range is made wider for that.

## Lab

### Testing one change at a time

The **Lab** page in the left menu starts with Find best tactic. Beside it are five tests of one change: role, position and role, player instructions, team instructions, and attributes. They test the team on the board against the opponents ticked in the tactic list. With the **Automatic** plan you choose the smallest gap in estimated points per match that matters to you and the confidence (80, 90, 95 or 99%). The tool screens many changes at once, plays those that are left again on fresh matches, and stops each one as soon as it is settled. The form shows the expected number of matches. **Set match counts manually** keeps fixed counts. The position lab tests one role at each new position first, which takes the fewest matches: the role of the teammate on the other side, or the one strong tactics use most there. It is only a place to start; you can choose another role for each position, or test all roles at once. Methods, formulas and limits are in [Statistics](STATISTICS.en.md).

The Attribute Lab raises single attributes of the chosen starters and reports the change in estimated points, the xG difference and the effect per attribute point, also as an HTML report. In save match mode up to 120 clubs of the five major leagues can be opponents in one experiment.

### Limits and weights

Options that exceed your limits for cards, goals conceded or draws are marked, and you can rank by your own weights. What counts as proven does not change. Cards are only counted when "Record cards" was on.

### Find best tactic

The first tab of the **Lab** page searches for a better tactic among the changes you allow, then plays it against your own tactic on fresh matches. It reports the estimated gain in points per match with a 95% range, and beside it the points really won and the xG difference of both. This check ends early when the answer is clear; the rest can be played for a narrower range.

1. **Which tactics**: the tactics ticked as tests in the tactic list, up to eight, or a tactic on the board when none is ticked.
2. **What may change**: roles, positions, player instructions, team instructions and mentality, and which players. The two pitches show the team with and without the ball; click a player or drag a box around several. For positions, click the places where the selected players may play. ⇄ lets a player change places with a teammate.
3. **Matches and start**: three search sizes. Several tactics are searched one after another. An optional final round then plays every original and new version against the same opponents. **Team quality** gives both teams standard players and shows their CA: underdog, evenly matched or favourite, one or several. With none ticked, the edited players on the board play. Every search can be played home and away.

The running or latest experiment is one click away at the top of the page. The result can be saved as an FMF file. The method is described in [Statistics](STATISTICS.en.md).

## Career saves

### Save match mode

1. Switch to **Save match mode**, import an FM27 .fm save, and select a managed club or a club from the loaded top five leagues.
2. Load its tactic, or explicitly reuse the current board with the selected real squad; review first-team attributes and adjust the lineup and bench.
3. Select same-league or cross-league opponents. Preview their in-possession and out-of-possession boards, then run home and away matches.

Opponent tactics use a built-in preset selected from the head coach's saved style and formation preferences. A team is selectable when both the coach and preferences can be verified. Opponent squads load in batches as needed. You can track or cancel match preparation.

Pick save opponents at random or clear the choice; the table by opponent shows the league and wins, draws and losses.

### Save tactics

On **Save tactics**, read a save, then pick any loaded league in the game world to list every opponent head coach's preferences, excluding your club. Each coach produces up to two original game presets: one for the primary preferred formation and one for the secondary formation (tactic 1 and 2; a single preset remains when the secondary preference is missing or identical). Export the league's tactics into a local folder or add them to the tactic list as opponents in one click. League and country names are read from the local FM27 game database and follow the interface language (Chinese or English); each league is listed once, using the active or nearest schedule, and unavailable names fall back to league numbers. Exported files are preset approximations, not the actual match-day tactics.

Opponents in your current league can also batch-generate **real AI tactics**: for each club the tool reads its current head coach, current squad and your own coach, runs the original engine's zero-tick match preparation, and reads back the AI-generated two-phase plan (mentality, team instructions, roles and duties, player instructions and phase mapping). Every opponent produces two plans - tactic 1 for the opponent at home and tactic 2 for the opponent away - and they replace the two list columns (shown as `club home tactic` / `club away tactic`). Generation shows a progress bar, caches finished variants and only fills missing clubs and contexts on later full runs, while a single-club button rebuilds both of that club's plans; the cache is bound to the generation engine identity, so a changed original engine or native adapter invalidates it and regenerates. Export them or add them straight to the tactic list as opponents; export and list merge generated plans with still-available manager presets per club and variant, keep presets for clubs without generated plans and report them as omitted. This is the original AI's output in a controlled preview context (current save squad, fixed preview seed 0 and the tool's default player-side template), not a recording of a finished match; a real fixture is generated by the in-game AI from its own squad and context, and this tool never recalculates per match - the tactic list stores this fixed plan. Clubs whose coach profile falls outside the engine's supported range keep their presets and show the failure reason.

![Batch real AI tactic generation progress](screenshots/save-tactics-progress.png)

### Season

With a team loaded from a save, "Season" in the save area plays its whole league season round by round, 1 to 50 seasons at once. Cards, injuries, condition and morale of each match decide the next line-up; each of these can be switched off. The card rules of the Premier League, La Liga, Serie A, the Bundesliga and Ligue 1 are built in; set your own if you like, or only the ban for a straight red card. A second tactic can be used for away matches, against the strongest opponents, or against teams better than yours; on request every season is also played without it, on the same calendar and seeds, and the difference in points is given with its 95% range. A season runs like any experiment, with pause, resume and cancel. Points are the team's own; there is no league table.

The separate season window of the original project is still there. Open PowerShell in the folder with the EXE and run:

```powershell
.\FM27-Tactics-Lab-v1216-fork-17.exe --season
```

It recognises the Premier League and La Liga, writes an HTML report to `seasons` in the data folder, and can be calibrated with saves of an ongoing career. Its labels are in Chinese.

## Conditions of the matches

Both full squads start with condition and match sharpness at 100%, accumulated fatigue at 0, morale at 20/20, team cohesion at 80 and club cohesion at 100. States evolve normally after kickoff. This makes repeated tactical comparisons easier; consider actual fatigue, morale, cohesion and injuries when applying findings in your season.

### Tactical execution

Set tactical understanding, player buy-in and opposition information separately for each team on a 0–100 scale. The native engine calculates player ability contributions from each player's CA and suitability for both phase roles. The experiment is off by default. Career-save effectiveness values are not yet available.

Opponents from the tactic list can be combined with experimental tactical execution. Each side retains its three manual scores, while the native engine computes ability contribution from the current roster CA and the two-phase roles of the tactic played. Execution matches use isolated processes and run more slowly than normal reused sessions. The opposing team changes its tactic and keeps its squad. Native-generated tactics cannot be combined with opponents from the list.

## Saving, files and data folder

On the verified Steam FM27 27.1.1, 27.2.0 and 27.2.1 builds, **Export detailed match events** adds a per-match JSONL download in full-match simulations. This option is off by default. The single-club season window offers the same option, also available as `--event-telemetry` in its Python entry point, and links the compressed match files from the season report.

The export includes shot xG and coordinates, passes, possession changes, and disciplinary records. Each event has a match identifier and an engine tick when available. Unknown fields are left empty.

- **Full setup JSON:** save both sides and reopen the setup for later experiments.
- **Tactic FMF:** export the selected side's tactic; set pieces have separate export controls, for one routine or all of them. A file with all set pieces has been checked by reading it back in this app, not by opening it in the game.
- **Match CSV:** save individual results for analysis.
- **Compressed match logs:** the app compresses each experiment's match logs in the background, 64 matches to a file, in the `packs` folder of the experiment. This is lossless: every log comes back byte for byte, and a loose file is deleted only after it has been compared with the compressed copy read back from disk. Downloading a log, continuing an experiment and checking its matches work as before. Experiments of earlier versions stay as they are until you choose **Compress the match logs of finished experiments** under **Data folder**; running and paused ones are never included. Older versions of the app cannot fully use compressed experiments: they cannot download their logs or continue them. Do not continue a paused experiment in an older version: it would be marked as failed. To restore an experiment's loose files, run `python src/match_packs.py unpack <experiment folder>` from the source code.
- **Experiment history:** name, find, rename or delete experiments. Confirming deletion removes their local results and logs.
- **Without the game's reader:** open tactic files (.fmf) can be imported when the engine is not available, for example right after a game update. What cannot be read safely is refused with the reason. Files that the game itself saved and exporting need the engine.
- **Data folder:** "Open folder" shows your data in Explorer. "Remove leftover files" deletes old errors and temporary files left by interrupted work; experiments, saves, imported and exported files stay.
