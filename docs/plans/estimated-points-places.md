# Where the estimated points gap belongs

A list for version 19, made from the code of version 17. Nothing here is built.

The **estimated points gap** is the difference between two tactics in points per match, with a 95% range. It is estimated from the matches both tactics played against the same opponents, home and away, with at least 100 matches per tactic. Rankings, comparisons and decisions on sample size are to rest on whatever best predicts points. The xG difference stays beside it.

Page files are in `src/tactics_ui`, server files in `src`; both are named without the folder. Texts in quotes are the app's English words.

## Result in short

| Verdict | Places | Small | Medium | Large | No change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Replace | 39 | 23 | 12 | 4 | |
| Add beside | 4 | 2 | | 2 | |
| Leave as it is | 33 | 8 (only a heading or label) | | | 25 |
| Total | 76 | 33 | 12 | 6 | 25 |

Five findings matter more than any single place:

1. **The run bar's defaults do not allow the estimate.** A run starts with 100 matches at "Unchanged (home)" (`index.html:5`, `save-mode.js:76`). Without "Home and away" no such comparison will ever show estimated points, however many matches it plays (place 31). Save match mode always plays both venues.
2. **Some looks come before 100 matches per tactic.** The first check of a proof has about 60 per tactic in a search of 2,500 matches. Early leaving can judge a tactic after as few as 2 matches per opponent and venue (places 48, 49, 55, 57).
3. **Two decisions already rest on points, but on points won.** The manual labs choose what to retest by points won, and the two-round test ranks by win rate, then points won. Both use noisier figures than xG (places 69, 70).
4. **The A/B verdict is worked out by the page each time it is opened.** No rule is stored with the experiment, so a new rule would silently change the verdict of every old A/B result (places 10, 53).
5. **Raising the version numbers would lock old experiments.** A comparison is readable only if its version is exactly the current one (`desktop_tactical_analysis.py:366`). The plan needs a field that names its measure; where it is missing, the measure is xG.

## What each kind of experiment allows

| Kind | Same opponents | Both venues | 100 matches per tactic |
| --- | --- | --- | --- |
| **C** Three or more tactics | yes, equally often | only with "Home and away" | usually; not for a tactic dropped early |
| **T** Two tactics, or Home v Away as A/B | yes, same seeds | only with "Home and away" | yes from the default up |
| **S** Save match mode, A/B | yes | always | per round; opponents × matches |
| **P** Proof of Find best tactic | yes | yes unless switched off | at the end always (240 or more); at the first check not in a search of 2,500 |
| **F** Final round | yes | as the searches | yes, 500 to 2,000 |
| **L** Lab, automatic, retest | yes, against one shared baseline | yes unless switched off | mostly; the first check can have fewer |
| **M** Lab, manual match counts | yes, same seeds | yes unless switched off | seldom; the default retest gives 32 per opponent and venue |

**Older versions.** For all of these the saved matches hold score, xG, opponent and venue, so the estimate can be worked out again if it needs nothing else. The saved tables do not hold it: they have points won as an average, without spread. Matches from very old versions have no xG (`desktop.js:100`) and stay without an estimate.

**When the estimate is not possible**, one rule for the whole page:

- Fewer than 100 matches per tactic: the xG verdict as today, with "Estimated points need 100 matches per tactic."
- One venue only: the xG verdict as today, with "Estimated points need home and away matches."
- Finished by an older version: its own verdict, with "Decided by xG difference, as in the version that made it."

The entries below say "usual fallback" for this. An experiment should fix its measure at the start and keep it. Changing from xG to points half-way would add a second chance to be lucky.

## Part 1: what the user sees

### Three or more tactics

**1. Sentence above the ranking.** Replace, small.
- Today: "X has the highest xG difference.", "Not clearly behind (2): …", "All other tactics are clearly behind." (`compare-results.js:65`, `compare-results.js:66`). Rests on xG.
- Why: this is the answer the user came for, so it must use the measure that ranks. Suggested: "X comes first on estimated points."
- Needs: kind C, usual fallback. Older results keep the xG sentence.

**2. Notes and tooltips of that sentence.** Replace, small.
- Today: "The first one's xG difference is probably a little too high.", tooltip "Being highest is what put it first.", tooltip "The chance that the truly best tactic is wrongly shown as behind is at most 5%…" (`compare-results.js:66`, `compare-results.js:67`). Rests on xG.
- Why: the bias of picking the highest moves to the estimate, and the 5% promise must be true for the new test before it is printed.
- Needs: as place 1, and a new simulation for the 5%.

**3. Headline while matches are played.** Replace, small.
- Today: "Highest xG difference so far: X", "Matches are still being played, so the figures will change." (`compare-results.js:63`, `compare-results.js:64`). Rests on xG; the table is renewed about every 10 seconds (`fm27_tactics_server.py:1715`).
- Why: the live leader must be the one the final ranking would name.
- Needs: kind C. Until every tactic has 100 matches keep the xG sentence; change over once, not tactic by tactic.

**4. Columns "Against reference" and "95% range of the difference".** Replace, medium.
- Today: difference in xG from the first or a chosen tactic (`tactic-table.js:77`, `tactic-table.js:58`, `compare-results.js:18`). The heading does not name its unit. Rests on xG.
- Why: this is the natural home of the gap. The column "xG difference" stays in the same row, so nothing is lost and no column is added.
- Needs: kind C, gap and range for every pair (place 52), because the user can choose any reference. Suggested heading: "Estimated points against reference".

**5. Order of the rows and the marks "First", "Behind", "Dropped after round 1".** Replace, small.
- Today: highest xG difference first (`compare-results.js:17`, `compare-results.js:40`). Rests on xG.
- Why: order, mark and sentence must agree.
- Needs: as place 1. A tactic dropped with fewer than 100 matches keeps its mark and shows a dash for the gap.

**6. Columns xG, xG against, xG difference with range, Goals, Goals against, Points.** Leave as it is, small (one heading).
- Today: `tactic-table.js:32`, `tactic-table.js:60`, `tactic-table.js:61`. Mix; "Points" is points won.
- Why: these are measured figures and the xG difference belongs beside the estimate. Rename "Points" to "Points won".
- Needs: nothing; old results have all of it.

**7. Lines that unfold by team quality, venue and opponent.** Leave as it is.
- Today: the same columns for a part of the matches, with dashes under the difference (`compare-results.js:24`). Mix.
- Why: a venue line has one venue and an opponent line rarely 100 matches, so the estimate is not allowed there.
- Needs: nothing.

**8. Table "xG difference by opponent".** Leave as it is.
- Today: one coloured cell per tactic and opponent, tooltip "95% range … · 40 matches" (`compare-results.js:46`, `compare-results.js:53`, `compare-results.js:81`). Where the opponents are the tested tactics, these are the head to heads. Rests on xG.
- Why: a cell describes one tactic against one opponent, not a gap between two tactics over the same opponents.
- Needs: nothing.

**9. "Export ranking (CSV)".** Add beside, small.
- Today: the table, then one row per tactic and opponent (`tactic-table.js:100`, `compare-results.js:83`). Mix.
- Why: a file has room, and existing spreadsheets read the xG difference columns; add gap, low and high, and name both measures in the headings.
- Needs: as place 4; empty cells where there is no estimate.

### Two tactics, Home v Away

**10. Verdict beside the title.** Replace, medium.
- Today: "B is better on xG difference", "B is worse on xG difference", "No clear xG difference", "Too few matches for a 95% range" (`experiment-results.js:191`, `experiment-results.js:251`). Rests on xG.
- Why: one verdict per page, on the measure that predicts points. Suggested: "B is better: about +0.12 points per match (95% range +0.03 to +0.21)".
- Needs: kinds T and S, usual fallback. Old results need a stored mark of their rule (place 53).

**11. Row "B − A", points and their range.** Replace, small.
- Today: difference in points won, its 95% range and a colour (`experiment-results.js:253`, headings `experiment-results.js:231`). Rests on points won.
- Why: a second range in points next to the verdict's would be taken for the same figure. The estimate in place 10 takes over range and colour; the plain difference stays under "Points won per match".
- Needs: as place 10. Without an estimate the row stays as it is.

**12. Tables by team quality and by opponent tactic.** Leave as it is, small (one heading).
- Today: "B − A" with Points and xG difference, each with range and colour, then A and B (`experiment-results.js:209`, `experiment-results.js:212`, `experiment-results.js:226`). Mix of points won and xG.
- Why: the lines are parts of the matches and seldom reach 100 per tactic. A team quality played at both venues might, but a second gap per page invites picking the best line.
- Needs: "Points won" as heading.

**13. "More statistics".** Leave as it is.
- Today: goals, xG, shots, possession and passes for A, B and "B − A" (`experiment-results.js:285`). Mix.
- Why: it explains how a tactic plays and judges nothing.
- Needs: nothing.

**14. "B's win rate and past experiments".** Leave as it is.
- Today: cards for B with changes against a past experiment and a comment on the win rate (`experiment-results.js:358`, `experiment-results.js:323`, `experiment-results.js:9`). Rests on win rate, points won and goals.
- Why: the past experiment may have had other opponents, seeds or settings, and the page says so itself (`experiment-results.js:328`).
- Needs: nothing.

**15. "Independent round results", column "Ranking".** Replace, small.
- Today: "Observed leader this round" or "Tied" in each of two rounds of save match mode (`league-testing.js:35`, `league-testing.js:43`). Rests on win rate, then points won, then goals.
- Why: the page can now name A as leader by win rate while the verdict above favours B.
- Needs: kind S per round, usual fallback. The server sends the order (place 70). Old results keep theirs.

### One tactic

**16. Cards of a run with one tactic.** Leave as it is, small (one label).
- Today: "Points per match", "xG difference per match", "xG for / against per match", win rate (`experiment-results.js:340`, `experiment-results.js:342`, `experiment-results.js:348`). Mix.
- Why: a gap needs two tactics. Rename the first card "Points won per match".
- Needs: nothing.

**17. "Results by team quality" and "Results by opponent tactic".** Leave as it is, small (one heading).
- Today: points per match and xG difference per match, each with range (`experiment-results.js:234`). Mix.
- Why: one tactic, no gap.
- Needs: nothing.

**18. Detailed analysis, goal times included.** Leave as it is, small (one heading).
- Today: "Points per 38 matches", "xG difference", "Goals minus xG" and more by opponent strength, venue and league, and the bars of goal times (`enhanced-analytics.js:13`, `enhanced-analytics.js:22`, `enhanced-analytics.js:113`). Mix; points won.
- Why: each section compares different opponents, which the estimate does not allow; the page already says these rows are no test (`enhanced-analytics.js:144`).
- Needs: "Points won per 38 matches".

**19. Save match mode: "Performance by opponent" and "Home and away results".** Leave as it is, small (one heading).
- Today: points per match, expected goals, win rate (`save-mode.js:594`, `save-mode.js:688`). Mix; points won.
- Why: single opponents and single venues.
- Needs: "Points won per match".

**20. Match lists, match statistics, distributions by player.** Leave as it is.
- Today: "Each match", "Average match statistics", "Player and position distributions" (`app.js:199`, `desktop.js:99`, `match-events.js:59`). Goals and xG of single matches.
- Why: raw matches; no tactic is judged. Apart from the goal times there are no charts of results.
- Needs: nothing.

**21. "Export matches as CSV".** Leave as it is.
- Today: one line per match with score, xG, venue and opponent (`desktop.js:106`). Goals and xG.
- Why: a gap belongs to an experiment, not to a match.
- Needs: nothing.

**22. "Export experiment results" (JSON).** Add beside, small.
- Today: the saved summary, with the table of a comparison or a proof (`fm27_tactics_server.py:2347`). For A/B it has averages and the mean difference in goals, but no verdict. Mix.
- Why: the file should carry the figure that decided and the name of its rule.
- Needs: follows by itself once places 52 and 54 store it; A/B needs place 53.

### Tactic record (results of several experiments combined)

**23. Table of one tactic against every other, with its total.** Leave as it is, small (one heading).
- Today: "Points per match" and "xG difference per match", each with "95% range", per opponent tactic and in total (`combined-results.js:25`, `combined-results.js:93`, `combined-results.js:145`; server `desktop_combined_results.py:769`). Mix; points won.
- Why: a row is a head to head and the total mixes experiments and circumstances, so neither compares two tactics over the same opponents.
- Needs: "Points won per match".

**24. "Export table as CSV" of the record.** Leave as it is, small (one heading).
- Today: `combined-results.js:201`. Mix; points won.
- Why: it follows the table.
- Needs: the same new heading.

### Lists and progress

**25. Experiment history and the choice of a past experiment.** Leave as it is.
- Today: name, matches, date and conditions, no result (`experiment-results.js:372`). Rests on nothing.
- Why: a gap without the names of both tactics misleads, and the list is quick because it has no results.
- Needs: nothing.

**26. Queue, bottom bar, "Latest experiment:" and end messages.** Leave as it is.
- Today: matches played, speed, time left (`queue.js:22`, `app.js:406`, `tactical-analysis.js:478`). Rests on counts.
- Why: progress, not results.
- Needs: nothing.

### Find best tactic

**27. Progress line.** Leave as it is.
- Today: "Step 1 of 2 · Search · Round 2 of 4", "Step 2 of 2 · Proof · Check 1 of 4" (`best-tactic.js:35`). During the search no figure is shown.
- Why: what the search believes is a forecast for changes, where the estimate must not appear.
- Needs: nothing.

**28. Verdict of the proof, while it runs and at the end.** Replace, medium.
- Today: "Proof in progress. Measured difference so far …", "Proven better: the new tactic beats yours by +0.21 xG difference per match (95% range …)", "Proven better, but the gain may be small: …", "Not proven: keep your tactic. …", "Proven worse: …" (`best-tactic.js:49`, `best-tactic.js:50`, `best-tactic.js:51`). Rests on xG.
- Why: the proof is a comparison of two played tactics, the exact case the estimate is made for. Say "estimated points" instead of "measured".
- Needs: kind P. Until the first check with 100 matches per tactic: "Proof in progress", without a figure. Old proofs keep their sentence.

**29. Sentence on an unclear first proof.** Replace, small.
- Today: "The first proof was unclear: measured difference +0.08 (95% range …)" (`best-tactic.js:36`). Rests on xG.
- Why: it stands below the second proof's verdict and must be in the same unit.
- Needs: as place 28. A first proof decided by xG needs a second one decided by xG.

**30. Line "Your tactic's xG difference … · New tactic's …" and the table "By opponent and venue".** Leave as it is.
- Today: `best-tactic.js:52`, `best-tactic.js:67`. Rests on xG.
- Why: this is the xG difference that stays beside the estimate; a block is one opponent at one venue.
- Needs: nothing.

**31. Forecasts of the range before a run, and the venue choice.** Replace, medium.
- Today: "95% range of the difference between two tactics: about ±0.19 xG difference" in the tactic list, the same for A/B (`tactic-experiment.js:92`, `tactic-experiment.js:83`, formula `tactic-experiment.js:79`). Rests on the usual spread of xG.
- Why: the width before the run must be in the unit of the result. It is a precision, not a forecast of a gain.
- Needs: a usual spread for the estimate (place 51). With home matches only or fewer than 100 per tactic, this line is where the usual fallback text belongs, before the matches are played.

**32. Forecast of the proof's range.** Replace, small.
- Today: "95% range of a full proof: about ±0.15 xG difference" (`best-page.js:260`). Rests on the usual spread of xG.
- Why: as place 31.
- Needs: place 58.

**33. Depths, matches and time in the form.** Leave as it is.
- Today: "Quick", "Standard", "Thorough" with matches, and "4,000 matches to search, then up to 1,000 new ones to check the result, fewer when it is clear early" (`best-page.js:222`, `best-page.js:259`). Counts only.
- Why: the text stays true; only its numbers move if places 57 or 61 change.
- Needs: nothing.

**34. "Play the rest of the proof", "Prove further", "Search further" with tooltips and questions.** Replace, small.
- Today: "A measured gain below 0.11 stays unclear.", "With two proofs, a tactic that is no better … about 3.7%" (`best-tactic.js:32`, `best-tactic.js:100`). Rests on xG and on simulations of the xG test.
- Why: the smallest gain a proof can find must be in points, and the percentages hold only for the tested rule.
- Needs: places 57 to 59. Old proofs keep the xG wording.

**35. List of changes and "Search rounds".** Leave as it is.
- Today: the changes of the new tactic, "Tested together, not one by one.", and matches per round (`best-tactic.js:61`, `best-tactic.js:69`). No results.
- Why: a single change was not played on its own, so a gap beside it would be a forecast.
- Needs: nothing.

**36. Overview of several searches: "Original xG difference", "New xG difference", "Gain 95% range".** Replace, small.
- Today: one row per tactic (`best-series.js:76`, `best-series.js:78`, `best-series.js:97`; server `desktop_series.py:236`). Rests on xG.
- Why: only "Gain" changes, to estimated points; the two xG columns beside it stay.
- Needs: kind P. With searches from two versions in one overview the unit must be written in the cell.

**37. Ranking after the final round, in the overview.** Replace, small.
- Today: sentence and table of places 1 and 4 (`best-series.js:82`, `best-series.js:96`). Rests on xG.
- Why: it is the same ranking and uses the same code.
- Needs: kind F. The server passes only named fields to the overview (`desktop_series.py:262`); the new ones must be added there.

**38. "The tactics are not ranked against each other yet" and "Without the final round the tactics are not ranked against each other."** Leave as it is.
- Today: `best-series.js:94`, `best-page.js:261`. No figures.
- Why: still true: each gain is against the tactic's own original.
- Needs: nothing.

### Labs

**39. "Effect size to plan for" and "Target xG difference 0.20".** Replace, medium.
- Today: a choice of 0.05 to 0.60 in the form, without a unit, and the target above the results (`tactical-analysis.js:150`, `tactical-analysis.js:526`). Rests on xG.
- Why: the target sizes the run, and sizes are to rest on the best predictor.
- Needs: new steps in points and place 64. Saved experiments and remembered choices keep their xG target.

**40. Columns "Pooled screening".** Leave as it is.
- Today: "Change in xG difference" and "Chance from luck (before correction)" (`tactical-analysis.js:475`, `tactical-analysis.js:503`). Rests on xG.
- Why: it is the average effect of an option while other settings change too; no tactic with only that option was played.
- Needs: nothing.

**41. Column "Change in xG difference" of the retest, with verdict, range and luck.** Replace, medium.
- Today: "+0.18, 95% range …", "Real signal", "Not proven", "Share of false signals allowed for", and a running estimate (`tactical-analysis.js:504`, `tactical-analysis.js:505`, tooltip `tactical-analysis.js:472`). Rests on xG.
- Why: in the retest the changed tactic is played alone against the original on the same opponents.
- Needs: kind L and place 66. Before 100 matches "Waiting for the first check", as now.

**42. Small line "Goal difference +0.10 · Points +0.14" in that cell.** Replace, small.
- Today: changes in goals and points won (`tactical-analysis.js:504`). Rests on goals and points won.
- Why: two changes in points in one cell cannot be told apart; show the change in xG difference here instead.
- Needs: nothing new. Experiments with an xG verdict keep the line, with "Points won".

**43. "Two-option interactions" and columns "By matchup".** Leave as it is.
- Today: extra effect of two options together, and the change per team quality (`tactical-analysis.js:521`, `tactical-analysis.js:333`). Rests on xG.
- Why: an interaction is a contrast of four tactics, not a gap between two, and a matchup is a part of the matches.
- Needs: nothing for display; for the shared error budget see question 7.

**44. "Limits and weights", score of an option.** Replace, medium.
- Today: weights for "Points" (1) and "xG difference" (0.35), with "Points already contain the effect of draws and goals conceded." (`tactical-analysis.js:353`, `tactical-analysis.js:354`, `tactical-analysis.js:374`). Mix of points won and xG.
- Why: the score should use the estimated change. Its xG weight must then go, or xG counts twice.
- Needs: as place 41. Own weights saved in the browser need a rule (question 8).

**45. Table of the labs with manual match counts.** Replace, medium.
- Today: win rate, win-rate change, points per match, change in xG difference, chance from luck, for both stages; ordered by win rate (`tactical-analysis.js:441`, `tactical-analysis.js:541`, `tactical-analysis.js:553`). Mix, led by win rate.
- Why: the order rests on the noisiest figure. In the retest the gap replaces "Win-rate change"; the order follows it.
- Needs: kind M. Below 100 matches per tactic order by the change in xG difference. Old results keep their columns.

**46. Attribute Lab, page and standalone report.** Leave as it is.
- Today: gains of single attributes in xG, ranks and recommendations (`attribute-analysis.js:246`, `attribute-analysis.js:263`, `attribute-analysis.js:273`). Rests on xG.
- Why: players change there, not tactics, and the estimate is defined for two tactics (question 9).
- Needs: nothing.

### Other results

**47. Season simulation and set-piece episode test.** Leave as it is.
- Today: "Average points per season", "Seasons with tactic B bring more points", "Points with tactic A only", "Matches of the two tactics" (`season-panel.js:211`, `season-panel.js:221`, `season-panel.js:242`, `season-panel.js:230`); goals and xG per 100 set pieces (`match-events.js:114`). Seasons rest on points won, episodes on goals and xG.
- Why: a season with cards, injuries and rotation is itself the thing counted, and an episode is not a match.
- Needs: nothing. See the warning on words below.

## Part 2: what the server and the page decide unseen

### Comparison of several tactics

**48. Who leads and who is behind.** Replace, large.
- Today: the highest xG difference leads; a t test on the xG gap decides "behind" (`desktop_compare.py:230`, `desktop_compare.py:234`, `desktop_compare.py:240`). Rests on xG.
- Why: this is the ranking.
- Needs: kind C, and a variance with degrees of freedom for the estimated gap of each pair. Matches between two tested tactics count for both, so the error must allow for that as now.

**49. Early leaving after a quarter and a half.** Replace, medium.
- Today: "Drop weak tactics early" uses the same test on the matches so far (`desktop_compare.py:277`, `desktop_compare.py:283`). Rests on xG.
- Why: it decides who stays in the ranking, so it must use the ranking's measure.
- Needs: at least 100 matches per tactic at each look. At a quarter that means a plan of 400 per tactic. Planned runs keep xG.

**50. Smallest run with early leaving.** Replace, small.
- Today: 8 matches per opponent, venue and quality, with "Dropping tactics early needs at least 16 matches per tactic" (`desktop_compare.py:29`, `desktop_compare.py:262`, `desktop_compare_mode.py:110`). Rests on counts.
- Why: with one opponent this allows a first look at 4 matches per tactic.
- Needs: the larger of today's figure and 400 per tactic, or one look at the half from 200 (question 4).

**51. Usual spread of a match, used for the forecast.** Replace, small.
- Today: 1.35 xG, in the server and again in the page (`desktop_compare.py:30`, `desktop_compare.py:259`, `tactic-experiment.js:79`). Rests on xG.
- Why: it feeds place 31.
- Needs: a figure measured from recorded matches. Keep it in one place.

**52. Stored figures of every pair.** Add beside, large.
- Today: average, variance and freedom of the xG difference per tactic, and variance per pair (`desktop_compare.py:34`, `desktop_compare.py:330`, `desktop_compare.py:335`). Rests on xG; points won is kept as an average (`desktop_compare.py:141`).
- Why: the page needs gap and range for any reference, and the xG figures stay.
- Needs: new fields per tactic and pair, quick enough for 48 tactics every 10 seconds. A finished comparison keeps its saved table (`fm27_tactics_server.py:1803`), so old ones get the fields only by a separate calculation.

**Changes with place 48, not counted:** the ticks set beforehand for "Play more with the ticked tactics" are those not behind (`compare-results.js:35`).

### Two tactics

**53. Difference and range of A/B.** Add beside, large.
- Today: paired differences per seed, or Welch without pairs, in the page (`experiment-results.js:135`). Rests on xG and points won.
- Why: the estimate must come from the same code as in the ranking, and that runs on the server.
- Needs: the result and its rule stored with the experiment. Experiments without the mark keep the xG verdict.

### Proof of Find best tactic

**54. Gain, range and verdict of a check.** Replace, large.
- Today: average xG difference of each tactic per opponent and venue, range ± 2.024 × √(4/check) standard errors (`desktop_best_tactic.py:247`, `desktop_best_tactic.py:387`, `desktop_best_tactic.py:409`). Rests on xG.
- Why: it is the only claim the search makes.
- Needs: kind P. The repeated ranges hold only if the estimate grows by independent parts from check to check; that must be shown for the formula.

**55. When the proof stops.** Replace, medium.
- Today: it ends when the range leaves 0, or from half-way when the new tactic is not ahead (`desktop_best_tactic.py:52`, `desktop_best_tactic.py:422`). Rests on xG.
- Why: a proof must not end on one measure and be judged by another.
- Needs: no stop before 100 matches per tactic. In a search of 2,500 the first check has about 60, the second about 120. Started proofs keep their saved rule.

**56. "May be small".** Replace, small.
- Today: a proven gain whose range begins below 0.10 xG (`desktop_best_tactic.py:54`, `desktop_best_tactic.py:542`). Rests on xG.
- Why: the limit needs a value in points (question 5).
- Needs: nothing else.

**57. Size of the proof and its checks.** Replace, medium.
- Today: a fifth of the matches, at least about 384, in four checks (`desktop_best_tactic.py:48`, `desktop_best_tactic.py:49`, `desktop_best_tactic.py:66`). Chosen for xG.
- Why: the size decides which gain can be proven, and a check needs 100 matches per tactic.
- Needs: four usable checks take 800 matches, so a search of 2,500 would give up a third of its matches or its first check.

**58. Smallest gain a proof can find.** Replace, small.
- Today: 2.024 × 1.32 × 2 / √matches (`desktop_best_tactic.py:159`, `desktop_best_tactic.py:178`, spread `desktop_best_search.py:48`). Rests on the usual spread of xG.
- Why: it feeds places 32 and 34.
- Needs: the spread of place 51, for the two tactics of a proof.

**59. What is offered afterwards.** Replace, small.
- Today: "Prove further" if the proof is unclear and the gain above 0, with at least 2,400 matches; "Play the rest" after an early end (`desktop_best_tactic.py:154`, `desktop_best_tactic.py:55`, `desktop_best_tactic.py:150`). Rests on xG.
- Why: the offer follows the verdict.
- Needs: 2,400 was chosen for xG and must be checked. A further proof keeps the measure of the first.

### Search and final round

**60. Which tactic the search puts forward, and "Nothing found".** Leave as it is.
- Today: a regression of the xG difference over thousands of mixed tactics; changes that do not pay are left out, and nothing is put forward if the cautious gain is not above 0 (`desktop_best_search.py:584`, `desktop_best_search.py:733`, `desktop_best_search.py:62`). Rests on xG.
- Why: it predicts tactics that were not played, with few matches each, where the estimate is not allowed.
- Needs: a decision (question 3): the search would look for xG and the proof would judge points.

**61. Length of the search and its rounds.** Leave as it is.
- Today: 2,500, 5,000 or 10,000 matches, 40% in the first round, a minimum by number of settings (`desktop_best_tactic.py:43`, `desktop_best_search.py:50`, `desktop_best_search.py:101`, `desktop_best_search.py:112`). Counts tried out on xG.
- Why: it belongs to the search of place 60.
- Needs: nothing unless place 57 takes matches from it.

**62. Length of the final round and who enters it.** Leave as it is.
- Today: 500, 1,000 or 2,000 matches per tactic, no early leaving; every original and every tactic that reached its proof enters, proven or not (`desktop_series.py:19`, `best-series.js:3`, `desktop_series.py:136`, `desktop_series.py:181`). Fixed counts.
- Why: all sizes are above 100 per tactic, and nothing is chosen by xG.
- Needs: a check of how wide the range in points is at 500.

**63. Older rating of whole tactics.** Leave as it is.
- Today: dropping after each round, the best five, the pick (`desktop_best_rating.py:83`, `desktop_best_rating.py:85`, `desktop_best_rating.py:90`). Rests on xG.
- Why: the page offers no such run.
- Needs: nothing.

### Labs

**64. Size of an automatic run.** Replace, large.
- Today: targets, usual spread 1.3, expected and highest number of matches, limit of 100,000 (`desktop_sampling_plan.py:40`, `desktop_sampling_plan.py:44`, `desktop_sampling_plan.py:596`, `fm27_tactics_server.py:1398`). Rests on xG.
- Why: it is the suggested number of matches.
- Needs: target and spread in points. If the estimate has more spread for its size than xG, every run gets longer.

**65. Screening: which options leave, when it stops, which are retested.** Leave as it is.
- Today: a regression of the xG difference; options that can no longer reach the target leave, at most 24 go on (`desktop_sampling_plan.py:658`, `desktop_sampling_plan.py:863`, `desktop_sampling_plan.py:1405`, `desktop_sampling_plan.py:1496`). Rests on xG.
- Why: many settings change in each match, so there are no two tactics to compare.
- Needs: a target in xG that fits the target in points of place 64 (question 3).

**66. Checks and verdict of the retest.** Replace, large.
- Today: looks sized from the measured spread, stopping for success or for no hope, share of false signals (`desktop_sampling_plan.py:1111`, `desktop_sampling_plan.py:212`, `desktop_sampling_plan.py:316`, `desktop_sampling_plan.py:1348`). Rests on xG.
- Why: it is a comparison of played tactics.
- Needs: kind L. First looks start at 2 matches per opponent and venue (`desktop_sampling_plan.py:73`) and must wait for 100 per tactic. The corrected estimate after stopping needs the property named in place 54.

**67. Running estimate from 30 matches.** Replace, small.
- Today: shown once every compared tactic has 30 (`desktop_sampling_plan.py:43`, `desktop_sampling_plan.py:1230`). Rests on xG, goals and points won.
- Why: it fills the cell of place 41 and must follow its minimum of 100.
- Needs: nothing else.

**68. Expected and highest total while a lab plays.** Leave as it is.
- Today: worked out from the matches the checks still need (`desktop_tactical_analysis.py:422`, `fm27_tactics_server.py:1519`). Counts.
- Why: it follows places 64 and 66 without a change of its own.
- Needs: nothing.

**69. Manual labs: the two options per group that are retested.** Replace, small.
- Today: highest change in points won, then xG (`desktop_tactical_analysis.py:699`, `desktop_tactical_analysis.py:705`). Rests on points won from 8 seeds by default.
- Why: of the three measures this is the least certain at so few matches.
- Needs: almost never 100 matches per tactic, so order by the change in xG difference below that. A resumed older run must choose the same options as before, so the rule has to be in its settings.

### Others

**70. Ranking of the two rounds in save match mode.** Replace, small.
- Today: win rate, then points won, then goal difference (`desktop_test_rounds.py:34`, `fm27_tactics_server.py:1756`). Rests on results only.
- Why: it contradicts the rule that comparisons use the best predictor.
- Needs: kind S per round; below 100 matches per tactic the xG difference.

**71. Attribute Lab: candidates and tiers.** Leave as it is.
- Today: thresholds of 0.02 and 0.05 xG choose what is validated and what is "Stable" (`desktop_attribute_analysis.py:175`, `desktop_attribute_analysis.py:249`, `desktop_attribute_analysis.py:267`). Rests on xG.
- Why: as place 46.
- Needs: nothing.

**72. Share of the error allowed at each look, and added matches.** Leave as it is.
- Today: 5% in all, split over tactics and looks; "More matches per tactic" starts with the first plan's number, and the user decides (`desktop_compare.py:208`, `desktop_compare.py:354`, `compare-results.js:79`). Independent of the measure.
- Why: the split holds for any estimate with a valid range.
- Needs: a new simulation with the estimate before the 5% is printed again.

## Part 3: guide and documents

**73. Guide in the app.** Replace, small.
- Today: "The results page starts with points and xG difference per match, each with its 95% range…" (`app.js:201`). Names points won and xG.
- Why: it describes the first thing the user will see.
- Needs: both languages.

**74. Guide.** Replace, small.
- Today: results of two tactics and ranking "by xG difference" (`docs/GUIDE.en.md:79`), A/B (`docs/GUIDE.en.md:83`), smallest difference in the labs (`docs/GUIDE.en.md:101`), gain "in xG" (`docs/GUIDE.en.md:111`); the same lines in `docs/GUIDE.md:79`. Mix.
- Why: it must match the page. This is also the place to explain points won against estimated points, once.
- Needs: one sentence on 100 matches, both venues and older experiments at `docs/GUIDE.en.md:43`.

**75. Statistics.** Replace, medium.
- Today: "The outcome of a match is the tested side's xG minus the opponent's." (`docs/STATISTICS.en.md:5`), then the tests, sizes and simulated error rates (`docs/STATISTICS.en.md:27`, `docs/STATISTICS.en.md:54`, `docs/STATISTICS.en.md:139`, `docs/STATISTICS.en.md:141`, `docs/STATISTICS.en.md:145`); same lines in `docs/STATISTICS.md:5`. Rests on xG.
- Why: the formula and its checks belong here, and every simulated percentage needs a new run.
- Needs: a section on which version decided by which rule.

**76. README.** Replace, small.
- Today: "xG, goals, points and 95% ranges" (`README.md:34`), "about ±0.11 xG" for 1,000 matches (`README.md:60`), "the measured gain" (`README.md:74`); the same in `README.zh-CN.md:34`, `README.zh-CN.md:60` and `README.zh-CN.md:72`. Mix.
- Why: it is the first promise a new user reads.
- Needs: the usual range in points. The pictures of the tactic list, the labs and Find best tactic must be taken again if they show a forecast.

## Where points won and estimated points can be confused

The Chinese source uses the same word for both, and "Points" stands for points won in all these places:

- "Points" in the ranking table and its CSV, in the same row as the gap (places 6, 9). The highest risk.
- "Points" for A, for B and in "B − A" (places 11, 12).
- "Points per match" on the cards and in the tactic record (places 16, 17, 19, 23).
- "Points per 38 matches" in the detailed analysis (place 18). A gap of 0.10 per match invites multiplying by 38 and comparing the two.
- "Points" in the labs: the small line, the weight and the manual table (places 42, 44, 45).
- Season points (place 47). A season is 38 matches in most leagues, so "+4 points" there and "+0.10 per match" in a comparison look like the same statement. They are not.

Rule: "Points won" for what happened, "Estimated points" for the gap, and never "Points" alone beside an estimate. One more trap: A and B show their own points won, and the estimated gap is not their difference. It should therefore stand in the verdict and not in the "B − A" cell.

## Order of building

1. **Formula and its proof.** Fix the formula, then test range, repeated looks and usual spread on recorded matches, for shared matches as well. Everything else waits for this.
2. **One calculation on the server, with the measure stored in every plan.** Places 51, 52, 53. Includes the rule for old experiments and the fallback texts.
3. **Words first.** "Points won" in places 6, 12, 16 to 19, 23, 24. Small, harmless, and it can go out before the estimate.
4. **Two tactics.** Places 10, 11, 15, 22, 70. The simplest case: one gap, no looks.
5. **Several tactics.** Places 1 to 5, 9, 48, then 37, which uses the same code. Early leaving last: 49, 50.
6. **Before a run.** Place 31, with the decision on the venue default.
7. **Proof.** Places 54 to 59 together, then what shows them: 28, 29, 32, 34, 36. A half-changed proof would stop on one measure and report another.
8. **Labs, manual.** Places 45, 69.
9. **Labs, automatic.** Places 64, 66, 67 together, then 39, 41, 42, 44. The largest part; it can wait for a later version without harm, because the labs are not compared with the other results.
10. **Documents.** Places 73 to 76 and 2, with the new simulated percentages.

Steps 4 and 5 can be published without 7 to 9, if the page names the measure in every verdict.

## Questions only the owner can answer

1. **Does the formula give one value per match that is averaged?** If so, the tests, looks and ranges of today carry over and most "large" entries shrink. If it is fitted over all matches together, places 48, 54 and 66 need new mathematics.
2. **Should runs start with "Home and away"?** Today's default never allows the estimate. Changing it doubles the matches of a run; keeping it means most first comparisons show xG only.
3. **May the search and the screening keep looking for xG?** They predict unplayed tactics, so the estimate itself cannot be used. The alternative is a points value per match as their hidden target, never shown.
4. **What decides below 100 matches per tactic?** Either xG, named as such, or nothing. This list assumes xG in small runs, and no look before 100 in runs that decide by points.
5. **Which gap in points is "small", and which targets should the labs offer?** Today 0.10 xG, and 0.05 to 0.60 xG.
6. **Should a finished older experiment also show the estimate, as information beside its xG verdict?** It can be worked out for most. It may contradict the verdict, and then the page shows two answers. Recommended: no.
7. **Do the labs change in version 19 at all?** If they do, should two-option interactions be judged in points too? They share one error budget with the single options.
8. **What happens to own weights for the lab score?** Recommended: the points weight applies to the estimated change, and the xG weight is dropped with a note.
9. **Does the estimate ever apply to changed players?** Home v Away can change players as well as tactics and is treated here like a comparison of tactics. The Attribute Lab is left on xG.
10. **Are 100 matches per tactic enough however many opponents and qualities there are?** 100 matches over 50 opponents at two venues are one each.
11. **Is the gap shown per match only?** Recommended: per match with two decimals, never per 38 matches, because of the season points.
12. **Should the 2,500-match search keep its first check?** With points it would fall away, or the proof would have to grow from about 500 to 800 matches.
