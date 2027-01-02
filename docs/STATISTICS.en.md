# Statistics

[简体中文](STATISTICS.md) | **English**

Tactics are judged by estimated points per match. The xG difference, the tested side's xG minus the opponent's, stands beside them. An effect is the change in a mean. A context is one opponent at one venue and, if chosen, one team quality.

| Part | Source |
| --- | --- |
| Estimated points | `src/desktop_points.py` |
| Comparison of two tactics over whole matches | `src/tactics_ui/experiment-results.js`, `points_gaps` in `src/fm27_tactics_server.py` |
| Comparison of several tactics | `src/desktop_compare.py` |
| Record of a tactic | `src/desktop_combined_results.py` |
| Detailed analysis | `src/tactics_ui/enhanced-analytics.js`, `src/desktop_enhanced_analytics.py` |
| Labs, manual match counts | `src/desktop_tactical_analysis.py` |
| Labs, automatic plan | `src/desktop_sampling_plan.py` |
| Find best tactic | `src/desktop_best_tactic.py`, `src/desktop_best_search.py`, `src/desktop_best_rating.py`, `src/desktop_series.py` |

## Estimated points

Points decide a season, but the points of one match are mostly luck. Three figures on the scale of points are therefore taken from every match:

1. **Points won:** 3, 1 or 0.
2. **Goal score:** the points a match with so many goals brings on average. Both teams' goals are treated as independent Poisson counts with 0.8 times the goals scored as their means, and the result is multiplied by 1.327.
3. **Calm score:** the same from the chances. A team's chances are worth `xG − 0.09 × shots + 0.17 × shots on target` goals; the means are 0.4 times that plus 0.1 times the goals, and the result is multiplied by 1.454. It has the least luck, but some tactics win a little more or fewer points than it says.

The estimated points gap of two tactics is a weighted average of their gaps in these three figures. The weights are those with the smallest error for the number of matches; the results do not influence them. The gaps in goal score and calm score count 0.75 times against stronger and 0.85 times against weaker teams, where the same gap in play brings fewer points.

| Matches per tactic | Points won | Goal score | Calm score | Usual 95% range, even teams |
|---|---|---|---|---|
| 100 | 0 | 0 | 1 | ±0.21 |
| 300 | 0 | 0.18 | 0.82 | ±0.13 |
| 1,000 | 0 | 0.49 | 0.51 | ±0.08 |
| 3,000 | 0.24 | 0.48 | 0.28 | ±0.05 |

The 95% range is a Student t interval. Its error has two parts: the luck of the matches, measured in the run itself, and what the figures miss about a tactic, which more matches do not remove. The constants were fixed on recorded matches and are not fitted in the app. All of them stand in one place, `FIGURES` in `src/desktop_points.py`; plans, verdicts, ranges and the numbers on the page follow from it. An experiment keeps the figures it was planned with. Below 100 matches per tactic there is no estimate, and the xG difference decides. A match without shots or shots on target counts in the other figures only.

**Long shots.** One team instruction, Shots from Distance, makes the calm score lean in every kind of tactic. One step more (Discourage, Standard, Encourage) brings 2.4 more shots, 0.9 more on target and 0.07 less xG a match. Goals fall by 0.05, as the xG says, but the calm score falls by 0.06 points and the goal score by only 0.02. So the calm score is corrected by 0.034 points for each step from the standard setting (95% range 0.025 to 0.042, from 91,000 matches of 22 searches; the same sign in all 11 families of tactics). In 196 finished tactics on other matches it is 0.040 (0.017 to 0.063). Other weights for shots and shots on target would remove only half of it and make the estimate less exact for all other tactics. An experiment planned without the correction goes on without it.

An estimate describes the matches played: these opponents, venues and team qualities. In a run with home matches only it is a gap per home match, not per match of a season.

## Whole-match comparison

- The verdict is the estimated points gap of B over A with its 95% range. With paired matches it rests on the differences of the pairs, so what two matches with the same seed share drops out. It is given once all matches are played. Before that the page says whether B is ahead or behind so far, by the same range of the matches played: from 100 matches per tactic on in estimated points, below that in the xG difference. Under a filter by team quality a second gap rests on the matches the filter leaves.
- With equal tactics a simulated verdict was wrong in 4.5% to 5.9% of runs, with 100 to 1,500 matches per tactic, home and away or at home only. A true gap of 0.10 points per match is found in 80% of runs with about 1,500 matches per tactic, 0.15 with about 550, and 0.20 with about 250. At home only the same numbers find it in 76% to 80% of runs.
- These error rates hold for the final verdict. The state during a run is off more often, because it is looked at again and again: with equal tactics it showed a false lead at some point between matches 10 and 99 per tactic in 30% of simulated runs, between matches 100 and 500 in about 20%, and between matches 100 and 1,500 in about 28%.
- For points won and the xG difference, with paired matches (same opponent, venue, team quality and seed) the range is a 95% Student t interval on the B minus A differences. Without pairs it is a Welch interval on the two means. Both use the same method; the range of a single tactic is the 95% t interval of its mean. When every match gave the same points, no range is shown for points.
- Team qualities count equally, however many matches of each are finished. Matches of different qualities that share an opponent, venue and seed are one block when the error is worked out.
- With one or two tested tactics, every opponent of the tactic list gets its exact share of the matches, by largest remainder, spread evenly along the seed list.

## Comparison of several tactics

- Every tactic plays every opponent at every chosen venue and team quality equally often. Its figures are means over these contexts, each weighted alike, also when some have more matches. The error comes from the spread inside each context, with Satterthwaite's degrees of freedom.
- Estimated points rank the tactics once each has 100 matches, otherwise the xG difference does. All tactics get the weights of the two with the most matches, so the differences add up whichever tactic is the reference.
- When the tested tactics are also the opponents, with equal teams and both venues, "A at home to B" is the same match as "B away to A". It is played once and counts for both. The error of a difference allows for the matches two tactics share. All other matches have seeds of their own, so tactics count as independent.
- One-sided t tests decide which tactics are behind the leader. The clearest difference comes first. With `r` tactics left it must pass at `α / (r (r − 1))`; then the next is tested with `r − 1` tactics, and the first that fails ends the tests. `r (r − 1)` is the number of ways to pick a leader and a tactic behind it, so the chance of any false "behind" is at most `α`, also though the leader is picked for being highest.
- During a run the page names the tactic that leads so far and marks those behind so far, by the same tests on the matches played. The error rates hold for the final verdict; the state during a run is off more often, because it is looked at again and again.
- `α` is 5% for all looks together: 4% for the matches first planned, divided by the rounds, and half of what is left for each later addition of matches.
- The range of a difference to the leader uses the limit of its test, so it excludes zero exactly when a tactic is behind. With any other reference it is a plain 95% range for that pair. Under a filter every range to the leader uses the strictest limit. The leader's own figure is on average somewhat too high, because it was picked for being highest.
- "Drop weak tactics early" tests after a quarter and after half of the matches, but not before each tactic has 100. Tactics that are behind leave, and their remaining matches go to the others. The run ends early when only one is left.
- It can also be switched on while the comparison plays. The tests after a quarter and after half stay the same and use only the matches planned for them, whatever was played since; if both are already past, only the second is made. What a dropped tactic no longer plays is not given to the others: otherwise the moment of switching would decide how long they are tested, and a moment chosen by the results so far would raise the error. So the final verdict is the same test at any moment and keeps its 4%, each look gets 0.5%, together 5%. Nothing is left for added matches, so none can be added.
- Simulated with eight equal tactics and 500 matches each, switched on after 0, 25, 50 and 75% of the matches: a tactic was falsely dropped in 0.4% of runs at most, and some tactic was falsely called behind in 3.1%. With one, three or six tactics worse by 0.40 points per match, 9, 28 and 54% of all matches were saved when it was switched on by a quarter of the run, 6, 19 and 37% at half, and 3, 10 and 19% at three quarters; a false verdict came in 3.5% of runs at most.
- Simulated with ten equal tactics, 16 opponents and 100 to 1,500 matches per tactic, some tactic was falsely called behind in at most 5% of runs: home and away, at home only, with early dropping and with shared matches. With one tactic better than nine others by 0.20 points per match, it was named the only best in 64% of runs with 500 matches per tactic and in 95% with 1,000. With early dropping it was 51% and 94%, and the run of 1,000 took a quarter fewer matches. After additions that were chosen by the result the ranges are approximate.

## Record of a tactic

- Figures are plain averages over the matches, so the total depends on how many matches of each kind were played. It shows its make-up.
- The 95% range uses the spread within groups of matches with the same opponent, circumstances and venue, so differences between circumstances do not count as luck. Matches that share a seed can move together; the larger of the two errors counts. Degrees of freedom are Welch's, at most the number of seeds less one.
- The range for points is at least as wide as with one more win, draw and defeat. A single match has no range.
- From 100 matches between even teams the estimated points of a tactic are shown. They are the program's one estimate, with the same measures and weights as the gap between two tactics, here as a level: the points of both teams divided by two, plus half the gap to the opponents. The range covers the luck of the matches and the error of the measures.
- Matches as the favourite or the underdog stand apart, with the points won and the xG difference. There the estimate misses a tactic's level: it is about 0.1 points too low for favourites and 0.3 too high for underdogs.
- Matches of teams that are not equally good are left out if no team quality was chosen: the starters' average attributes, the goalkeeper's, or their familiarity with their positions differ by more than half a point. Matches with the teams of a save and attribute experiments count.
- The matches of each experiment are read once. The summary is kept in `tactic-record.sqlite` in the data folder; it can be deleted and is then made again. The same match counts once. Files with test matches in the folder `record` of the data folder count as well; the page has a switch for them.

## Detailed analysis

The rows by opponent strength and league describe the matches played. They are not tests: the card names no difference as real, and whether A and B differ is tested in the whole-match comparison only.

- The ranges of points and net xG are 95% Student t intervals on the mean per match, with the blocks and the equal weights of the whole-match comparison. Points and their range are multiplied by 38. With fewer than two matches, or when all results are equal, there is no range.
- Opponents are ranked by the average of all attributes of their starting eleven and split into thirds, or into two groups if there are fewer than six.
- Goal times are displayed minutes. Player rates are per 90 minutes played, from matches whose goals or cards agree with the game's own totals.

## Labs: manual match counts

Every option is played against the unchanged tactic on the same seeds. The two best options of each setting, ranked by estimated points, are played again on new seeds, or all of them if that is chosen.

**Chance from luck** is a two-sided paired t-test on the change in estimated points, with one value per seed, averaged over the contexts. Its error holds the luck of the matches and what the estimate misses. The smaller figure is the Benjamini-Hochberg adjusted value over all options explored, also in the retest [1].

In the Attribute Lab only "Stable recommendation" has a test. Its limit for `p` is 5% divided by the number of attributes explored at the position, so if no attribute has an effect, at most 5% of positions get one by mistake. The other labels only compare the change in the exploration and in the retest with the gains set in the form: up to about half of the retested attributes that do nothing reach the lower one twice. The standard errors and ranges hold both errors. With few seeds the degrees of freedom follow from the usual luck of so many matches, not from the luck measured in them.

## Labs: automatic plan

Options are judged by the estimated points described above, with the weights for the matches they have played. The xG difference is shown beside the result and decides nothing. Older experiments go on with the figure they were started with.

The user chooses the target effect (0.03 to 0.32 estimated points per match), the confidence `1 − α` (80, 90, 95 or 99%), improvements only or both directions, and whether interactions are flagged at no extra cost or the first stage is sized to find them.

**What the confidence means.** Of the options reported as real, on average at most `α` are false (false discovery rate). The average is taken over experiments, and one that reports none counts as 0. If nothing tested has an effect, at most a share `α` of experiments reports anything. This covers the luck of the matches and what the estimate misses about a tactic. An option with an effect of the target size is confirmed with a probability of at least about `1 − α`; in simulations at 95% it was 98% to 99%.

**Small effects.** What the calm score misses does not shrink with more matches, so it can never prove a small effect. The goal score and the points won miss less and take over as matches are added, so small targets need many more matches. Where a target needs more than 100,000, the page says so beside it and names the smallest one that fits.

The planner takes the cheaper of two designs: a screen followed by a retest, or a retest of every option.

### 1. Screen

Each match changes many settings at once. Of the matches, each of a setting's `k` options gets a share of `1 / (k + √k)` and the original value `1 / (1 + √k)`. At most 1,000 distinct tactics are used; larger screens repeat them on new seeds.

A regression separates the options. The options other than the one being judged are treated as small random effects, unless they look large. An option's own estimate is not shrunk.

The screen has up to three rounds after an opening block of about 300 matches that only measures the spread. After each round, options that can no longer have an effect of the target size leave the design. The screen stops when retesting the rest costs less than another round.

The screen makes no claims. It can only lose a real option, and may use 65% of `α` for that. At most 24 options and 4 pairs go on, 8 pairs if the screen is sized for interactions.

### 2. Interactions

An interaction is the effect of two options together minus the sum of their separate effects. Half of the allowance for chance finds goes to pairs with at least one promising option, half to all other pairs. In the retest a pair is played as `A+B`, `A`, `B` and unchanged; its effect is `AB − A − B + 0`.

### 3. Retest

The options that are left are played alone against the unchanged tactic, on matches the screen has not used. All of them share one baseline, whose size is chosen to keep the total smallest [2].

What the estimate misses about an option is the same in the screen and in the retest. An option that got through the screen because of it meets it again, so fresh matches are no independent evidence of this part. Options are therefore judged among all that were screened, not only among those retested. Pairs pay for it in the screen.

Each claim is sized for 90% of the target, at the level it has to meet when no other claim is real, and is checked 2 to 8 times:

- the checks are spaced by what is known, one over the squared error, and not by matches. Each estimate has the least error of its matches, so what one check adds is independent of those before, and the bounds hold although the weights change [6];

- the error budget is spent evenly over the checks, the miss budget by a Hwang-Shih-DeCani function with `γ = 1` [3]. The bounds are found by numerical integration [4];
- a claim whose evidence falls below the lower bound stops as unproven. The upper bounds ignore this, so it does not raise the error rate;
- each check measures the spread in the claim's own matches, adds what the figures miss (Welch-Satterthwaite) and sizes the next check with both.

At every check each claim has a sequential p-value: the smallest error budget at which it would have been a success by now. The Benjamini-Hochberg step-up is applied to these values, separately for each direction and for options and pairs, at the level that belongs to the group's share of all claims.

A check only uses matches assigned to it in advance, so an interrupted experiment resumes to the same decisions.

### 4. Numbers shown

- **Between checks:** the estimate from all matches so far, once every tactic compared has 30. It is not used for decisions.
- **After a claim has stopped:** the estimate is corrected for the optimism of early stopping, and the 95% range follows the stagewise ordering of outcomes [5]. It uses the retest matches alone. The screen favours options that the estimate rates too high, and fresh matches do not remove that: in simulations about 94% of the ranges of retested options with no effect contained 0.
- **Spread:** the plan starts from an SD of 0.7 estimated points per match. The run then uses its own.

### 5. Size

Six settings with two options each, two contexts, a target of 0.11 estimated points per match, improvements only, as calculated by `make_plan`:

| Confidence | Expected total | One option at a time |
| --- | ---: | ---: |
| 80% | 8,335 | 33,094 |
| 90% | 11,748 | 57,567 |
| 95% | 15,198 | 84,785 |
| 99% | 23,280 | 152,935 |

"One option at a time" gives each option its own baseline and the level `α / 12`, without early stopping. The expected total assumes that one option has an effect of the target size. If none has, it is usually similar or lower with improvements only; a single option tested both ways then takes about a third more.

Other sizes at 95% confidence, improvements only:

| Target | 1 option | 6 options in 3 settings | 12 options in 6 settings |
| --- | ---: | ---: | ---: |
| 0.05 | 16,767 | 69,441 | 94,585 |
| 0.11 | 2,635 | 11,186 | 15,198 |
| 0.22 | 489 | 2,054 | 2,767 |

### 6. Limits

- Results are averages over the chosen opponents, venues and team qualities.
- The screen measures an option while other settings vary, the retest measures it on the original tactic. If interactions make the two differ, a useful option can fail the screen.
- What the estimate misses was measured between whole tactics. A single change is given the same error, as none was measured for it; it may be smaller.
- Repeating an experiment on the same option does not remove what the estimate misses about it.
- "Unproven" does not mean "no effect".
- The confidence covers one experiment, not several in a row.
- Interactions of three or more options are not modelled.
- The limit of 100,000 matches applies to the expected total. The maximum can be higher.

## Labs: limits and weights

They change only how the results table is shown and ordered. Matches, retests, verdicts, p-values and ranges do not depend on them.

- Goals conceded, draws, yellow and red cards are averages over the matches behind the option's latest retest figure, or over its exploration in the manual labs. A second yellow card counts as one yellow and one red. Cards come only from matches whose card record agrees with the game's own totals; without any there is no figure.
- The 95% range is a Student t interval. Its standard error comes from the spread within opponent and venue (automatic plan) or between seeds (manual match counts).
- "Over the limit" means that the whole range is above it, "not certain" that only the average is. Each option and each limit has its own 95% range, without a correction for their number.
- The score is the sum of weight × change from the unchanged tactic, from one stage. Retested options come before the others, because the two stages are different matches. The built-in weights leave out the xG difference where the verdict rests on estimated points, which already contain it. The score is not a test.

## Find best tactic

### 1. Search

The search looks for a better tactic among all allowed changes of role, position, player instruction, team instruction and mentality. Each match plays a tactic with many changes. What a match counts for is its calm score in points: the points that its chances, with a small part of its goals, bring on average (`src/desktop_points.py`). It has less luck than the goals or the points themselves. A regression shares what it learns: the same role or instruction has one effect wherever it is played, plus a part of its own for each option. Later rounds play what looks best so far. The tactic recommended has the best cautious estimate, that is the predicted gain minus 0.5 standard errors (1 when more than roles is searched).

The search proves nothing: the best of many candidates looks better than it is. Until the proof has figures, the page shows what the search estimates for its best tactic so far, marked as not yet proven. The regression alone promises too much, most of all after the first round: its tactic has changes that were never played together, and the user's own tactic is not played in the search. So the less sure the regression is of a gain, the nearer the estimate shown is to what such tactics really were worth in later and fresh matches, 0.25 xG below the user's own, and the wider its range. At a standard error of 0.12 xG both count alike. Early in a search the estimate can therefore be below 0. In 17 stored searches from 15 starting tactics it was right on average after every round within the luck of the matches. Only the proof measures a gain. Without it the page says that no gain was measured.

The code can also rate 2 to 20 whole tactics; the interface does not offer this. All meet the same opponents at the same venues in three rounds. A tactic that is clearly worse than the leader is dropped; the last round is for the best five. With 95% confidence the pick is at most the shown amount worse than the best tactic rated.

### 2. Proof

The tactic found plays the user's own on new seeds, half the matches each, after the search. The proof judges by the **estimated points gap**: points per match, estimated from goals, xG, shots and shots on target, and with many matches from the points themselves. Its range covers the luck of the matches and what the estimate itself misses. The xG difference and the points really won by both stand beside it. The table by opponent counts home and away together. From 100 matches per tactic against an opponent on it gives the estimated points gap with a plain 95% range, below that the xG difference only.

A fifth of the matches is kept for the proof, at least 800, or 400 where the search needs the rest (about 960 after a rating). There are up to four looks, after each quarter. The estimate is checked from 100 matches per tactic on, so an earlier look is left out. Each look has its own small chance of a false result: after a share `t` of what the whole proof tells, `t²` of the 2.5% on each side is used (error spending [3, 6]). With 95% confidence the ranges of all looks contain the true gap, so the proof may end after any look, for any reason.

The proof ends by itself at the first look whose range leaves 0, on either side, and at a look where the new tactic is not ahead. A look uses exactly the matches planned for it, whatever the number played at once. A match without goals, shots or shots on target is left out together with the other tactic's match on the same seed, and the page counts both. Until the proof ends, also while its rest is played, the page says whether the new tactic is ahead or behind so far, by the range of the last look. In simulations with the usual luck and misfit, for a tactic that was not chosen by the calm score:

| True gap, points per match | 800 matches: better / played | 1,000 matches | 2,000 matches |
|---|---|---|---|
| 0 | 2.3% / 437 | 2.4% / 548 | 2.4% / 1,100 |
| 0.05 | 12% / 548 | 13% / 699 | 20% / 1,467 |
| 0.10 | 35% / 604 | 40% / 758 | 62% / 1,456 |
| 0.20 | 89% / 487 | 94% / 560 | 99% / 817 |
| 0.30 | 99.7% / 319 | 99.9% / 356 | 100% / 544 |

An early end has a price: a wider range, and a proven gain that is shown too high, by 0.03 points on average at a true gap of 0.20 with 1,000 matches. A slightly better tactic can also end as not ahead: 18% of such proofs at a true gap of 0.10. The user can therefore play the rest; the range of the last look then counts, also if the answer changes.

The page says so when the points really won speak against the estimate by more than luck explains. Both come from the same matches and share most of their luck, so only the luck and misfit of their difference count. If the estimate is right, this warning appears by chance in about 2% of proofs.

If the whole proof is unclear but in favour of the new tactic, the user can add one second proof of at least 2,400 matches. It is judged on its own matches alone. Each proof has its own 95% range; that is not 95% for both together. A second proof is a second chance to be lucky, so a tactic that gains nothing is called better more often than with one proof.

Fresh matches remove the luck of the search, but not what the calm score misses about a tactic. The search chooses by that score, so it favours tactics the score flatters. In simulated searches in which no change gains anything, one proof then called the tactic better in about 3% to 4% of cases, and two proofs in 4% to 5%. The larger the search, the higher the rate. These rates rest on the size of the miss in recorded searches: for the gap to the original its variance grows by about .00003 with each setting changed (95% range .000004 to .000054). At the upper end of that range one proof was wrong in up to 7% and two in up to 11%.

### 3. Several starting tactics

The search and its proof run once for each tactic, one after the other, each on its own. Every gain is measured against that tactic's own original, so gains do not rank the tactics.

The optional final round does. It is a comparison of several tactics (above) between the originals and the new versions, on fresh matches. They remove the luck of the searches, but not what the calm score misses about the tactics they chose. In the same simulations some tactic was falsely called behind in 3% to 4% of final rounds, and in up to 6% at the upper end of that range. It plays the same opponents as the searches, so its ranking holds for these opponents.

## Seeds

A lab experiment derives its seeds from the starting seed and everything that defines the experiment. Two different experiments therefore do not share matches, and a repeated one plays the same matches. In the automatic plan, tactics that share a seed count as independent: in 12,300 recorded pairs of matches with the same seed, opponent and venue, neither the points won nor the calm scores of the two were correlated (0.00 ± 0.02).

## References

1. Benjamini Y, Hochberg Y. Controlling the false discovery rate: a practical and powerful approach to multiple testing. *JRSS B* 1995;57:289–300.
2. Dunnett CW. A multiple comparison procedure for comparing several treatments with a control. *JASA* 1955;50:1096–1121.
3. Hwang IK, Shih WJ, DeCani JS. Group sequential designs using a family of type I error probability spending functions. *Statistics in Medicine* 1990;9:1439–1445.
4. Armitage P, McPherson CK, Rowe BC. Repeated significance tests on accumulating data. *JRSS A* 1969;132:235–244.
5. Emerson SS, Fleming TR. Parameter estimation following group sequential hypothesis testing. *Biometrika* 1990;77:875–892.
6. Jennison C, Turnbull BW. Interim analyses: the repeated confidence interval approach. *JRSS B* 1989;51:305–334.
