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

The app starts with two example teams. On **Player attributes** you change abilities and position familiarity; **Bulk edit** sets a whole team at once, and **Set all position familiarity for this team** gives its players full familiarity with their positions.

On the **Tactics board**:

- **Import FMF** in a team's row loads a tactic file. It can be edited afterwards.
- **Load squad** beside it puts the players of a club from a save into the team and keeps the tactic.
- Edit the two phases, in possession and out of possession, separately; both phases share the starting lineup.
- Drag shirts to swap players while roles, duties and instructions stay at their positions. Moving to an empty position asks for confirmation if settings have to change.
- Adjust mentality, passing, pressing and other team instructions.
- **Opposition instructions** says whether to close down, mark, tackle and show onto a foot, for single opponents or for positions.
- Set up or import set pieces on **Set pieces and responsibilities**. **Import all set pieces** loads a file saved with all set pieces in the game and shows what will be replaced first. **Undo import** brings the previous routines back. Takers stay as they are. One routine can be tested on its own; **Keep to compare** remembers it for the next test.
- **Add to Tactics** in a team's row puts its tactic into the tactic list, see [What to run](#what-to-run).

### Rules for tactics

Every tactic is checked against the game's own rules when it is loaded and again before a match. The answer depends only on the tactic and the game version. A tactic that breaks a rule is refused with all its problems at once: the phase, the position, the player and the reason. Examples are a role the game does not offer at that position, two goalkeepers, overlap together with underlap, or an instruction the role cannot have. Instructions that the role fixes anyway are fine, and so is marking a specific player without naming one. An instruction that the game offers only at other positions is shown as a note and blocks nothing. An instruction that the role switches off at that position is refused.

A complete plan that breaks the rules opens only after you have seen and accepted a list of every correction. If saved tactics have to be corrected at start-up, each change is listed too, and every start of an experiment asks until you have confirmed them. Tactics in the tactic list that break the rules are marked there; select one to read why, and untick it before a run. The tactics of opponents from a save, also in a season, were made by the game and play as they are; anything in them that this app's rules would not allow is listed by club with the results.

## What to run

The button beside **Matches** in the bottom bar shows what the next run plays. Click it to change that. With **Home v Away** the two teams on the board play each other, each with its own tactic, set pieces, takers and opposition instructions; their own players and attributes play when **Team quality** is **Teams as on the board**. With **Tactic list** the ticks in the list are played. The ticks stay when you switch. The window also shows the total number of matches and, for a comparison, how wide the 95% range will be.

![Tactic list with one tactic to test and one opponent](screenshots/tactic-list.png)

### Tactic list

One list for everything you test and play against. Import FMF files, or add both tactics on the board with **Add from board**, then tick **Test** or **Opponent** on any row. Drag or use Shift and Ctrl to select several rows; a tick then applies to all of them. Drag the selected rows to move them, also across the line. With one row selected, **Put on the board (home)** or **(away)** loads it there for editing. Rows can be searched, renamed and removed, and a removal can be undone. A file that cannot be read stays in the list with the reason and a **Try again** button, and does not play. Order, names and ticks are kept between sessions.

- Nothing ticked: the two teams on the board play. With opponents ticked only, the home team on the board plays against them.
- One or two tactics to test: each opponent gets its exact share of the matches, set in **Share** and spread evenly over the seeds. Two tactics play the same seeds; the upper one in the list is A, the lower one B.
- Three or more, up to 48: all of them are compared in fast mode, with the same number of matches against every opponent, at least two each. **Drop weak tactics early** stops those clearly behind, see [Comparing tactics](#comparing-tactics).

Every tactic is played by the team on the board, with its set pieces, takers and opposition instructions. The opposing starters get full familiarity with the positions of the tactic they play.

### Team quality and venue

Both are in **Options** at the bottom.

- **Team quality:** both teams get standard players with full position familiarity, and the tested team is the underdog, even or the favourite. Tick one or several. **Evenly matched** (CA 138 v 138) is set at first, and your choice is remembered. With **Teams as on the board** the players you see on the board play, with their own attributes. The bar, the **What to run** window and the results then show the average attribute of both starting elevens, and say so if they differ.
- **Venue:** **Home and away** is set at first and plays every setup equally often at both venues. **Home only** leaves out the away matches. Your choice is remembered. The labs and Find best tactic have a venue of their own, home only at first.

## Running matches

Set the matches in the bottom bar, then select **Run matches**. **Matches** counts for each tactic at each team quality and venue: 100 matches with three qualities, home and away, are 600 per tactic. The bar is the same on every page: matches, tactics, fast mode and workers. Match conditions, seeds, the experiment name and the event log are behind **Options**; the changed ones are listed beside the button. Start with a small batch to check your setup. **Pause** stops the engines and keeps every finished match; **Resume** plays the rest.

| Setting | Purpose |
| --- | --- |
| Matches | 1 to 10,000 for each tactic, team quality and venue |
| Starting seed | The random input of the first match; the next matches follow from it. The same settings and seeds give the same matches. Random seeds choose new ones for every run |
| Workers | Matches played at the same time, 1 to 256; the number is remembered. The recommended number is that of the logical processors, or fewer when memory is short (384 MiB per worker, with 2 GiB kept free). **Automatic** chooses it within a memory budget |
| Fast mode | Complete detailed matches, scores and team statistics, without player events |
| Fast mode off | Also collects and checks scorers, assists and cards |

**Fast mode still runs complete detailed matches.** Only the collection of events differs.

**Faults are repaired during the run.** An engine that crashes or stands still is started again, and a match that did not finish or failed its checks is played again with the same seed. After three failed tries a match with another seed takes its place, so every tactic keeps the same number of matches against each opponent. Where matches are compared in pairs with the same seed, that pair is left out of the comparison on both sides. The line under the progress counts these repairs. The run ends with an error only when that match fails three more times, or when engines end five times in a row without any match being finished; the message names the cause.

### Queue and several experiments at once

While matches are being played, every start button (Run matches, save matches, seasons, set pieces, the lab page, more matches and resume) says "Add to queue". The settings and tactics are fixed at that moment; later edits change nothing in what waits. While anything plays, waits or is paused, the queue is one line above the bottom bar that unfolds to a list: what is playing with its progress, speed and time left, what waits with its place and number of matches, and what is paused. Waiting experiments can be moved with the arrows or by dragging, and removed. Pausing one lets the next start; resuming puts it at the front. One that fails or is cancelled does not hold up the others. **Stop queue** lets the matches in progress finish their experiment but starts no further one.

**Run at once** sets how many experiments play side by side, 1 to 32 (1 by default). The worker count is the total for all of them, shared equally; when one ends, its workers go to the others. It does not make the matches faster in total: each experiment is slower. Results do not depend on it. With experiments of different worker counts the largest is the total.

**Running workers** in the queue line changes the total while matches are played: enter a number and select **Apply**. At least one worker per playing experiment is needed. With fewer workers, surplus engines finish the matches they hold and then close, which can take a minute; with more, new engines start. Nothing is played twice, and the results stay the same. The experiments that are playing keep the new number after a pause or a restart, as do the remaining searches of several tactics started together; other waiting experiments keep their own. The setting is missing for experiments whose engine cannot change it while running.

The results page stays on the experiment you opened while others start, play and end. After closing the app the queue is kept in order, and interrupted experiments are marked paused. Nothing starts by itself: **Start queue** goes on. An experiment that was still reading opponents from a save when the app was closed has to be started again.

Steam does not open Football Manager while matches are being played, so start the game before the matches. **Start Football Manager**, at the bottom left of every page, pauses the running experiments, starts the game through Steam and then resumes exactly those it paused.

## Results

**Experiment results** shows totals, averages and single matches. Failed matches are listed separately and do not count. Results can be exported as CSV.

### Comparing tactics

Tick two or more tactics to test in the tactic list and run. They are compared by **estimated points**: how many points per match one tactic brings more than another under the same conditions, with a 95% range. With fewer than 100 matches per tactic the xG difference decides, and the page says so. **Points won** are the points the matches really brought. [Estimated points (xP)](#estimated-points-xp) explains both and how to read a range.

**Two tactics.** The verdict is at the top. Below it are points won and xG difference per match, each with a 95% range, and xG for and against, for A, B and B minus A: in total, per team quality and per opponent. The ranges in this table belong to points won and xG difference alone and can differ from the verdict, which rests on estimated points. Everything else is under **More statistics**, grouped into attack, defence and ball.

**Three or more tactics.** They are ranked by estimated points.

- Every row gives the difference to a reference, at first the leading tactic, with its 95% range. You can choose another reference.
- A tactic marked **Behind** is clearly worse than the first. Those not marked may still be as good as it. During a run the page says which tactic leads so far and which are **Behind so far**; this can still change.
- Open a row to see its figures by team quality and opponent.
- Below the ranking, one table gives every tactic's matches, points won, xG difference, xG and xG against at each team quality. The best value of a column is marked.
- The last table gives the xG difference by opponent, one column per tactic: green for positive, red for negative. Point at a value for its range and number of matches.
- Click a heading to sort by that column, again to reverse the order, and a third time for the original order.

**Filter.** **Team quality** above the tables limits them, and the estimated points beside them, to the matches at that quality. The verdict above, and which tactics are first or behind, always rest on all matches. If a tactic has fewer than 100 of the chosen matches, two tactics are shown without an estimate, and three or more with the xG difference.

**Dropping tactics early.** With **Drop weak tactics early**, tactics that are clearly behind stop after a quarter and after half of the matches, but never before 100 each. The matches they no longer play go to the others, so the total stays the same. It needs at least 200 matches per tactic. A dropped tactic keeps its row and its results, marked as clearly behind, with the round it left after.

You can also switch this on during a comparison of three or more tactics, while it waits, plays or is paused: tick **Drop weak tactics early** in the queue line and select **Apply**. All finished matches count, and nothing is played twice. What a dropped tactic no longer plays is then saved, not given to the others. No matches can be added to that comparison afterwards. In the last tenth of the matches it can no longer be changed.

**Adding matches.** When a comparison of three or more has ended, and early dropping was not switched on while it ran, tick tactics, set **More matches per tactic** and select **Play more with the ticked tactics**. At first those not clearly behind are ticked; dropped ones can be ticked too. After that the ranges are approximate.

### Comparing with a saved setup (A/B)

Use A/B when more than the tactic changes. In the **What to run** window of the bottom bar choose **Home v Away** and click **Save this setup as A**. Then change anything about the home team: tactic, starting places, attributes, set pieces, takers or opposition instructions. With **Run A/B** ticked, A and the setup on the board, B, play on the same seeds against the same opponents: the away team on the board, or the ticked opponents of the list. The window and the results page list what B has different from A, and the results give the estimated points of B minus A with their 95% range. A is kept between sessions; you can view it, put it back on the board or remove it.

With a team quality chosen, as it is at first, A and B use the same standard players, so different players do not count. To compare players, lineups or attributes, choose **Teams as on the board**. In save match mode A is the tactic as imported from the save or a setup you saved yourself, and the opponents are those chosen from the save.

### Experiment history

Experiment results has three tabs. **One experiment** shows the experiment that is open. **Experiment history** lists all of them by day, one line each, with the result in a few words. Search by name, tactic or opponent, or narrow the list by kind and state. The searches of one "Find best tactic" for several tactics are one line that unfolds. Tick experiments to delete them or to hide them from the list; Shift ticks everything in between. Hidden ones are found under the state **Hidden**, and their matches still count in the tactic record. With two finished experiments of one tactic each ticked, **Compare these two** opens the later one with the earlier one beside it. When you return from an experiment, the list is where you left it.

### Tactic record

**Tactic record** shows how one tactic fared against every other, over all experiments. Type part of a name or a formation and press Enter, or choose from the list with the mouse or the arrow keys. A heading sorts the list: most played, estimated points or last played. Versions of one tactic are one line that unfolds with the arrow or the right arrow key. The line shows the figures of the version it names, the first one in the chosen order. The arrow above the list folds or unfolds all. Tactics that were only ever an opponent come last. Tactics with fewer than 200 matches are left out until you lower the limit under the list. Estimated points come from matches between evenly matched teams. **Team quality** under the list shows the tactics as favourite or as underdog instead, with points won and xG difference. The chosen tactic is kept for the next start. **Experiments counted** narrows the record to some of the experiments. Each opponent tactic has one row with matches, wins, draws, losses, estimated points and xG difference per match with 95% ranges, points won, and xG for and against. Opening a row shows the same figures by team quality, familiarity, experiment, and players, set pieces or engine, wherever they differ. The last row is the total of the rows in the table and shows what it is made of. The record describes what was played. Two tactics whose opponents or team qualities differed cannot be compared by it.

A tactic is its mentality, team instructions, positions, roles, player instructions and opposition instructions, whatever its name. Other players, another line-up, or other set pieces, takers and captains are another setup of the same tactic, so A and B of a comparison that differ only in these count for one tactic and are told apart in the open row. Every match counts from the tactic's own side, also where it was the opponent, and a match that two experiments played counts once. Changed versions that a lab or search only tried are left out unless you add them.

**Tactics with the same name.** If several different tactics share a name, the one played first keeps the bare name. After the name of every other one stands what sets it apart from the first: the formation, otherwise up to three changes, and "+4" for four more. Only when nothing else tells them apart is it the date. A tactic found by Find best tactic says what was changed, and which tactic it came from if its name does not. Hover over the name to see everything. The saved names do not change, and the words stay the same when more tactics are added.

### Detailed analysis

Ordinary, two-tactic and save match results have a section with results by opponent strength, goals by 15-minute period, and every player's goals, assists, cards and minutes. Choose the columns. Player figures are only there when fast mode was off. The section describes the matches played; whether A and B differ is answered by the verdict above it.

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
- Long shots: with **Shots from Distance** on Encourage, 0.034 points are added to a tactic's calm score; on Discourage, 0.034 are taken off. More long shots bring about 2.4 more shots a match for a little less xG, and the goals follow the xG. The calm score alone would count these poorer shots twice. Between two tactics with the same setting this changes nothing.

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

xP = 0.084 × 0.178 + 0.916 × 0.099 = **+0.106** points per match. With the usual luck of matches its 95% range is −0.05 to +0.26. The range contains 0, so the app reports no clear difference, although B won 39 points more in its 200 matches. Had both played as underdogs, the same matches would give +0.079, with a range of −0.05 to +0.21.

### At least 100 matches per tactic

With fewer matches the formula has not been checked, and luck is larger than most gaps between tactics. Below 100 matches per tactic the xG difference decides, and the page says "Estimated points need 100 matches each". With three or more tactics, xP takes over once every one of them has 100 matches. The labs are an exception, see [below](#where-it-is-used).

100 is the least, not a good choice for small gaps. In simulations with two tactics, a true gap of 0.20 points per match was found in 80% of runs with about 250 matches per tactic, 0.15 with about 550, and 0.10 with about 1,500. At home only the same numbers found it in 76% to 80%.

### Reading the 95% range

- The whole range is above 0: the tactic counts as better under these conditions. Below 0: as worse. For two equally good tactics this happens by luck in about 5% of cases.
- The 5% holds for the final verdict, when all matches are played. What a comparison says so far is off more often: in A/B runs with two equal tactics a false lead showed at some point between matches 10 and 99 per tactic in 30% of simulations, and between matches 100 and 500 in about 20%.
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

With **Team quality** set, xP is worked out again from the matches that are left. Each tactic needs 100 of those as well.

With home matches only, xP is the gap per home match, and the page says "per home match". That is the case with **Home only** in the options, and in the labs and Find best tactic unless you tick home and away. In the matches checked, home matches named the same better tactic as home and away together, but the gap was about 15% larger. A lab or search is there to find an effect, so home matches are enough. For the size of a gap over a whole season, compare the tactics home and away.

### Where it is used

| Place | What xP decides |
| --- | --- |
| Three or more tactics | the ranking, which tactics are behind and which are dropped early |
| Two tactics, A/B | the verdict |
| Find best tactic | the search learns from the calm score; the proof and the final round are judged by xP |
| Role, position, instruction and attribute tests | the verdict |
| Number of matches | the expected range shown before a run and the target of the automatic plan |

The one-change tests use the same weights and the same error, and show a running estimate below 100 matches too. Their confidence allows for the luck of the matches and for what xP misses about a tactic.

The xG difference stands beside xP in these results. It alone fills the table of opponents, and it decides below 100 matches. The results of a single tactic, the tactic record and seasons describe what was played and show no xP: points won and, except for seasons, the xG difference.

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
- The table was worked out without the correction for long shots.

## Lab

### Testing one change at a time

The **Lab** page in the left menu starts with Find best tactic. Beside it are five tests of one change: role, position and role, player instructions, team instructions, and attributes. They test the team on the board against the opponents ticked in the tactic list.

- **Automatic** plan: you choose the smallest gap in estimated points per match that matters to you and the confidence (80, 90, 95 or 99%). The app screens many changes at once, plays those that are left again on fresh matches, and stops each one as soon as it is settled. The form shows the expected number of matches. The smaller the gap, the more matches it takes: at 95%, one change takes about 490 matches for a gap of 0.22, 2,600 for 0.11 and 16,800 for 0.05. If a gap needs more than 100,000, the form says so beside it and names the smallest one that fits.
- **Set match counts manually** keeps fixed counts: every option is played, then by default the two best of each setting are played again on new seeds.

In the results of the automatic plan, **Real signal** means that the change was proven at the chosen confidence. **Not proven** means that no gain was shown, not that the change does nothing. A change is tested alone, in your tactic. Two proven changes together need not bring the sum of both, so compare the finished tactic with the old one.

The position lab tests one role at each new position first, which takes the fewest matches: the role of the teammate on the other side, or the one strong tactics use most there. It is only a place to start; you can choose another role for each position, or test all roles at once.

The Attribute Lab raises single attributes of the chosen starters and reports the change in estimated points, the xG difference and the effect per attribute point, also as an HTML report. In save match mode up to 120 clubs can be opponents in one experiment.

Methods, formulas and limits are in [Statistics](STATISTICS.en.md).

### Limits and weights

Options that exceed your limits for cards, goals conceded or draws are marked, and you can rank by your own weights. This changes only the table, not what counts as proven. Cards are only counted when **Record cards (needed for card limits)** was on.

### Find best tactic

The first tab of the **Lab** page searches for a better tactic among the changes you allow, then plays it against your own tactic on fresh matches, the proof. It reports the estimated gain in points per match with a 95% range, and beside it the points really won and the xG difference of both.

1. **Which tactics**: the tactics ticked as tests in the tactic list, up to eight, or a tactic on the board when none is ticked.
2. **What may change**: roles and, as experimental choices, positions, player instructions, team instructions and mentality; also which players and which phase. The two pitches show the team with and without the ball; click a player or drag a box around several. For positions, click the places where the selected players may play. ⇄ lets a player change places with a teammate. **Same for all tactics** uses one choice for every tactic.
3. **Matches and start**: 2,500, 5,000 or 10,000 matches per tactic; sizes too small for the allowed changes cannot be chosen. **Team quality** gives both teams standard players and shows their CA: underdog, evenly matched or favourite, one or several. With none ticked, the edited players on the board play. A search, its final round and **Prove further** play at home only unless you tick home and away. Gains at home come out about 15% larger than over home and away. Before the start you see the number of matches and the 95% range to expect of the proof.

**The result** is one of these:

- **Proven better:** the whole range is above 0. If it begins just above 0, the page adds that the gain may be small.
- **Not proven: keep your tactic.** The range contains 0. The new tactic may still be better, but these matches do not show it.
- **Proven worse: keep your tactic.**
- **Ahead so far** or **behind so far:** the proof is still being played, and this can change.
- **Nothing found in this search.** No proof was played. This does not show that your tactic is already the best.

**Results by opponent** gives the xG difference against each opponent, and the estimated points gap once each tactic has 100 matches against it. Home and away count together.

If the points really won speak against the estimate by more than luck explains, the page says so. Be careful with such a result. Matches without figures for goals, shots or shots on target are left out, and the page counts them.

**Going on.** The proof ends early when the answer is clear; **Play the rest of the proof** gives a narrower range, and the verdict can change. If the proof was unclear but in favour of the new tactic, **Prove further** plays a second one, which is judged alone. If nothing was found, **Search further** plays more matches. **Stop and keep this result** ends such an addition. The tactic can be saved as an FMF file.

**Names.** A search and the tactic it finds share one name: **Optimizer-**, the original's name and a number, such as *Optimizer-Press 4-3-3 v2-07*. Long names are shortened, but a version or another word that tells two tactics apart stays. Improving a tactic that was found counts on: *Optimizer-Press 4-3-3 v2-08*. The result names the tactic that the search started from.

**Several tactics** are searched one after another, as a series in the queue. The overview lists every search with its result. **Final round** then plays every original and new version against the same opponents, 500, 1,000 or 2,000 matches each depending on the size of the search, and ranks them by estimated points. Without it there is no ranking between the tactics. **Resume all** continues a stopped series.

The running or latest experiment is one click away at the top of the page. The method is described in [Statistics](STATISTICS.en.md).

## Career saves

### Save match mode

1. Switch to **Save match mode**, import an FM27 .fm save, and select a managed club or a club from the loaded top five leagues.
2. Load its tactic; the one in use in the save is selected at first. For another club you can also keep the tactic on the board and take only its real squad. Check the attributes of the first team and adjust the lineup and bench.
3. Select opponents from the same or other leagues, look at their boards for both phases, then run home and away matches. Every opponent is played equally often at both venues, so the number of matches per opponent is even.

Opponents play an original tactic of the game that fits the style and formation preferences of their head coach in the save. A club can be chosen when the save shows both. Squads are read when they are needed; the preparation of the matches shows its progress and can be cancelled.

**Choose at random** picks a number of opponents from those shown; **Clear the choice** empties the list. Up to 120 clubs can be chosen. The table by opponent shows the league and wins, draws and losses.

**Play the full league slate** plays one home and one away match against every opponent of your league. With **retest with fresh seeds** ticked, a second round on new seeds follows, with its own number of matches per opponent. In both rounds opposition instructions and marking of specific players are then switched off for both teams.

### Tactics from a save

On **Tactics from a save**, read a save and pick any league loaded in it. The page lists the clubs except your own, with the preferences of their head coaches. League and country names come from the game database on this PC and follow the language of the app; where a name is missing, the number of the league is shown.

**Presets.** For each coach there are up to two original tactics of the game: tactic 1 for the preferred formation, tactic 2 for the second choice. If the second choice is missing or the same, there is only tactic 1. Presets come close to a coach's style; they are not the tactics of a particular match.

**Real AI tactics.** For the clubs of your current league, the game's own engine can work out the tactics. **Generate all real AI tactics** uses each club's present coach and squad and your coach, and reads back the complete plan for both phases. Each club gets two: tactic 1 for its home matches and tactic 2 for its away matches. They take the place of the presets in the list.

- Finished tactics are kept, and a later run creates only the missing ones. The button beside a club creates both of its tactics again. After a change of the game engine all have to be generated again.
- If it does not work for a club, its presets stay and the reason is shown.
- They are what the game's AI chooses under fixed conditions: the squad in the save, seed 0 and a standard tactic on your side. In the game it chooses again for every match. This app always plays the tactic that was stored.

![Batch real AI tactic generation progress](screenshots/save-tactics-progress.png)

**Use them.** Export the tactics of the league to a folder, or add them to the tactic list as opponents in one step. Both take the real AI tactics where there are any and the presets otherwise, and report the clubs without real ones. File names contain the club, the coach and the tactic.

### Season

With a team loaded from a save, "Season" in the save area plays its whole league season round by round, 1 to 50 seasons at once. If the save has no complete schedule, one is made up, with the opponents in random order and a number of rest days you choose. Cards, injuries, condition and morale of each match decide the next line-up; each of these can be switched off. The card rules of the Premier League, La Liga, Serie A, the Bundesliga and Ligue 1 are built in; set your own if you like, or only the ban for a straight red card. A second tactic can be used for away matches, against the strongest opponents, or against teams better than yours; on request every season is also played without it, on the same calendar and seeds, and the difference in points is given with its 95% range. These are points won in the simulated seasons, not estimated points. A season runs like any experiment, with pause, resume and cancel. Points are the team's own; there is no league table.

The separate season window of the original project is still there. Open PowerShell in the folder with the EXE and run:

```powershell
.\FM27-Tactics-Lab-v1216-fork-20.exe --season
```

It recognises the Premier League and La Liga, writes an HTML report to `seasons` in the data folder, and can be calibrated with saves of an ongoing career. Its labels are in Chinese.

## Conditions of the matches

Both full squads start with condition and match sharpness at 100%, accumulated fatigue at 0, morale at 20/20, team cohesion at 80 and club cohesion at 100. They change normally during the match. So differences come from tactics and players alone. In your own season, take real fatigue, morale, cohesion and injuries into account.

### Tactical execution

How well a team carries out its tactic has three parts you can set for each team, from 0 to 100: tactical understanding, buy-in and opposition information. All three are 70 at first. To change them one by one, open **Match settings**; without **Enable manual tactical execution** the engine works them out. **Tactic familiarity** in the options sets the understanding of both teams in one step; it also counts for the labs and Find best tactic. Both teams have 70 unless you choose another value or **Set by the engine**. An experiment keeps the value it was started with, and the results show it. The share of the players' ability is still worked out by the engine, from each player's CA and how well he suits his role in both phases. Values from a save are not read.

This can be combined with opponents from the tactic list. The values of each team then apply against every opponent, and the away team keeps its squad while its tactic changes.

## Saving, files and data folder

- **Full setup JSON:** the **File** menu saves both sides with players and settings (**Save full scenario JSON**) and opens them again (**Open full scenario JSON**).
- **Tactic FMF:** export the selected side's tactic; set pieces have separate export controls, for one routine or all of them. A file with all set pieces has been checked by reading it back in this app, not by opening it in the game.
- **CSV:** the results page exports single matches, or the table of a comparison.
- **Compressed match logs:** the app compresses each experiment's match logs in the background, 64 matches to a file, in the `packs` folder of the experiment. This is lossless: every log comes back byte for byte, and a loose file is deleted only after it has been compared with the compressed copy read back from disk. Downloading a log, continuing an experiment and checking its matches work as before. Experiments of earlier versions stay as they are until you choose **Compress the match logs of finished experiments** under **Data folder**; running and paused ones are never included. Older versions of the app cannot fully use compressed experiments: they cannot download their logs or continue them. Do not continue a paused experiment in an older version: it would be marked as failed. To restore an experiment's loose files, run `python src/match_packs.py unpack <experiment folder>` from the source code.
- **Experiment history:** name, find, hide, rename or delete experiments. Without a name of your own, an experiment is called after its kind and tactics with a number, such as *Press v Wall #03* or *Position Lab-Press-01*. Names given by earlier versions take this form at the first start; the search still finds them by their old name. Names you typed stay. Confirming deletion removes their local results and logs. An experiment that ends without one finished match is not kept; the page says why it ended.
- **Detailed match events:** on Steam FM27 27.1.1, 27.2.0 and 27.2.1, with fast mode off, **Export detailed match events** adds a JSONL file to every match (off by default). It holds shots with xG and coordinates, passes, changes of possession, and cards. Each event has a match identifier and, when available, an engine tick. Unknown fields are left empty. The separate season window offers the same option and links the compressed match files from its report.
- **Without the game's reader:** open tactic files (.fmf) can be imported when the engine is not available, for example right after a game update. What cannot be read safely is refused with the reason. Files that the game itself saved and exporting need the engine.
- **Data folder:** in the **File** menu choose **Game folder and engine check**. The page shows the data folder and can change it; "Open folder" shows it in Explorer. "Remove leftover files" deletes old errors and temporary files left by interrupted work; experiments, saves, imported and exported files stay.
