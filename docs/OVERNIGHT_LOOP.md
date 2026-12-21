# The overnight loop

How the prospect ranking is attacked, rebuilt and re-tested, round after round. Started 2026-12-20.

**Rules.** The first ranking (v1) is frozen and every later one is compared with it. A third of
countries (chosen by a hash of the country code) are held back: no rule is tuned on them, and they
are scored once, at the end. A screen enters the method only if it improves past predictions.
Large plants and multinational-led industries are in scope; for each kind of boom we record a
playbook (context, catalyst, first mover, who enabled it). Reviews of individual prospects stay
out of this public repo.

**Each round.** Attack the top prospects; collect failures in their industries; log every source
and its bias; turn what killed them into general screens; test those on 1962-2024; re-rank every
African country and product; research the newcomers.

**Stop** after two rounds with no new screen, no change in the top 10 and no changed verdict, or
after six rounds.

## Log

### Round 0: longer history
- Data: exports by country and product, 1962-2024 (SITC, Growth Lab), in 2025 dollars; real
  incomes from 1950 (Maddison). Pool: countries under 30% of US income, exporting the product
  steadily, under 1% of the world market. 227,790 cases with a known outcome in the 89 countries
  not held back.
- **v1's ordering fails.** Ordering by the size of the prize over local income caught 4 big booms
  since 2000 where 9 were expected by chance.
- **Big booms can be predicted, modestly.** A big boom is a tripled world share and $100M a year
  more in ten years. Trained only on outcomes known at the time, the top 25 for Africa held 57 big
  booms in 875 picks over 35 yearly lists, against 27 by chance (22 against 9 since 2000). These
  are 29 distinct booms, since yearly lists overlap.
- **Small take-offs are barely predictable in Africa** (1.2 times chance).
- **The industries v1 excluded boom most.** Electronics and cars had big booms in 14 to 15% of
  cases across poor countries, clothing in 7%.

### Round 1 (in progress)
- **The edge is about two times chance, and survives resampling whole countries.** The full signal
  set scores 2.2 (90% range 1.4-2.8); product and position signals alone 2.5 (1.8-3.3). With at
  most two products per country, exports of $5M or more and at least a quarter of imports, it is 2.0
  (1.1-2.7). Many variants were compared, so only the held-back countries give a fair score.
- **It cannot be read as a probability.** For Africa, cases scored above 20% boomed 5% of the time,
  against 2.6% for the average case. Use it to sort, not to forecast.
- **Hits are concentrated** in Egypt, South Africa and Tunisia. Capping products per country spreads
  them over 15 countries and costs some accuracy.
- **Tested and rejected:** "already far below its own past peak" does not predict failure.
- **Tested, small gain:** past booms in the same product group, and recent booms by other poor
  countries in the same product.
- **Tested and rejected:** "an earlier boom that stalled" is not a warning sign. African exporters
  now under 0.1% of the world market that once boomed and lost over two thirds of it had a big boom
  4.1% of the time, against 1.9% for those never above 0.1%. Not yet checked for reporting noise.
- **Not testable yet:** dependence on a single buyer, and exporter figures far above importers'.
  Both need trade by partner over many years, which we do not hold.
- **Case histories, first 16 (South Asia, Latin America, Mauritius), each with a matched failure.**
  In six pairs the failure was ahead when the boom began, so starting share says little. About half
  began when an established exporter was squeezed. A named first mover usually brought the buyer.
  Tax breaks did not separate winners from losers in the one pair where terms could be compared.
- **Tested, adopted: established exporters losing ground.** Where big exporters gave up under 5
  points of the world market in five years, 4.6% of cases had a big boom; at 20 points or more, 9.4%.
  In Africa the link is weaker and uneven (1.9% to 3.1%). With an own share that recently doubled,
  Africa reaches 3.6% against 2.4% for the rest. The gain to the combined ranking is small.
- **New sources.** World Bank project list with outcome ratings (22,560 projects, recorded at
  approval), IFC investments from 1994, AidData project ratings, country-level exporter survival.
  No free product-level export file for 1950-61 was found; scans for Korea 1959-60 and Africa 1961
  are being transcribed.
- **World Bank export projects: 131 plans judged from their approval summary, outcome hidden.**
  Selected from 473 candidates approved 1962-2014; 65 countries, 258 country-product pairs. Ten
  years on, 15.9% of pairs had taken off, against 10.1% for the same product in borrower countries
  with a similar starting share. The gap could be nothing (90% range -0.2 to 12.6 points). In
  Africa it was 11.4% against 8.7%, within noise. Where the country already had over 0.01% of the
  world market, its share had at least halved within ten years in 43% of African pairs.
  Limits: a gap is not proof the project caused it; most plans expand existing industries, only
  4 projects start new ones; plan summaries almost never name a buyer, so that cannot be tested.
- **Case histories, 17 from Japan, Taiwan, South Korea and China, each with a matched failure.**
  A foreign customer or maker moved early in 12. The failure started ahead in 5. Cheap wages, raw
  materials and an export zone alone did not decide it. Inputs at world prices
  and export customers (not a reserved home market) recur in the reported reasons.
- **Tested, holds outside Africa only: a richer neighbour giving up the product.** Over all poor
  countries big booms rise from 6.4% to 10.8% as richer neighbours give up more of the market.
  In Africa few neighbours held enough to give up (636 cases of 3 points or more) and those boomed
  no more often. It adds nothing to the combined ranking.
- **Booms must now last.** A boom is judged on the median of years 9 to 11 against the median of
  the three starting years. 83% of African booms measured on single years passed.
- **Country traits dropped.** Income, size, growth and diversity alone did half as well as chance
  in Africa. Product and position signals do best: 56 booms in 850 picks against 23 by chance, 29
  distinct. This is the v2 ranking. All seven of v1's strongest contenders came out weaker when
  attacked, so round 2 mixes hidden low-ranked decoys with v2's top 12 to test the reviewers.

### Round 2 (in progress)
- **19 more case histories, from nine South-East Asian countries: 52 booms in all, each with a
  matched failure.** In 18 of the 52 the failure started level or ahead.
- **Tested and rejected: "a duty on the leading exporter opens the door".** All US and EU antidumping
  cases, 1996-2013, on products where the targets held 10% or more of world exports. Small poor
  exporters tripled their share and added $25M in 6.3% of cases after a duty, 6.5% after a case that
  was dropped, and 4.6% in sibling products never investigated. The case marks an industry on the
  move; the duty adds nothing measurable. In Africa: 1.7%, 3.0% and 1.1%, on 20, 19 and 303 hits.
- **1959-61 tables transcribed**: Korea 1959-60 and 13 African territories in 1961, checked against
  printed totals. Item lists are partial, and Uganda and Kenya do not line up with the 1962 data,
  so they are context, not part of the ranking test.
- **The forecast is weakest where a founder would add most.** With at most two picks per country,
  v2 finds 2.2 times as many lasting booms as chance. For industries under 0.1% of the world market
  it is 1.9; for those also not growing, 1.4 (23 booms against 17 by chance, 13 distinct). A list of
  likely booms tends to be a list of booms already under way, so the ranking must be split: early
  industries are ranked apart, and additionality is judged by review, not by the model.
- **On modern customs codes the edge is not established.** Converting recent trade to the old codes
  splits some goods at fixed rates: Slovakia shows 14% of its cars and trucks as trucks in 2024 in
  the converted data and 1% in customs codes. Learning on 1962+ and testing African picks on customs codes for
  2000-2013 gives 1.5 times chance (90% range 0.4-2.7, 9 booms in 350 picks). Under 0.1% of the
  world market it is 2.2 (0.4-4.4); if also not growing, 0.9. On the old codes the same years gave
  2.6 (0.6-5.0). Earlier figures of 2 to 2.5 in this log are therefore flattering.
- The model is now code (`esf/backtest/booms.py`), learns on the long history, and ranks today's
  exports on customs codes in two lists: established (0.1% to 1% of the world market) and early.

### Held-back test, written before running it
Model: `esf/backtest/booms.py` as committed, fitted for each year T only on countries not held back
and on years up to T-11. Pool: held-back countries that pass the same screens. Main measure:
lasting booms among the top 10 each year (at most 2 per country, 2 per product) against chance,
with a 90% range from resampling countries. Four results, all reported: African held-back
countries on old codes 1980-2013 and on customs codes 2000-2013; and all held-back poor countries
on the same two. The ranking counts as better than chance only if the range excludes 1. One run.

**Result (one run, 2026-12-20).**

| Held-back countries | Data | Lasting booms | By chance | Times chance (90% range) |
|---|---|---|---|---|
| Africa | old codes 1980-2013 | 14 of 340 | 7.0 | 2.0 (0.2-4.3) |
| Africa | customs codes 2000-2013 | 2 of 140 | 1.6 | 1.3 (0.0-3.7) |
| All poor countries | old codes 1980-2013 | 62 of 340 | 12.3 | 5.0 (2.1-8.4) |
| All poor countries | customs codes 2000-2013 | 26 of 140 | 4.6 | 5.6 (2.1-9.2) |

By the rule set beforehand, the ranking beats chance for poor countries as a whole and **does not for
Africa**. Part of the wider result is picking countries (Turkey, Vietnam, the Philippines), not
products. In Africa the ranking is a research queue, not a forecast. The test is now spent: no
later change to the model can be scored on these countries.

### Round 2 closed
- 16 blind reviews, 12 top picks and 4 low-ranked decoys. Average score out of 50: 27.2 and 23.8.
  None was strong. Most of the gap is size (could it add $100M: 4.2 and 2.0). Four decoys are too
  few to conclude much; one scored as well as the second tier of top picks.
- **New checks from the reviews:** is growth in tonnes or only in price; how large is the market for
  the actual 6-digit goods; do importers' records agree; is one market most of the sales.

### Round 3 (in progress)
12 unreviewed names from the customs-code ranking and 4 drawn at random from the same pool, reviewed blind.
- **Tested, weak support: success in one African country spreads to others.** Where at least one
  other African country had recently multiplied its exports of a product fivefold to $10M or more,
  the odds of a take-off were 1.35 times higher on customs codes (90% range 1.06-1.73) and 1.12
  times on old codes (0.97-1.32), comparing products of similar size, starting share and period.
  Countries not held back only. A take-off here is a doubled share and $25M a year more.
- **109 African export lines at 6-digit level grew at least fivefold** from their best year in
  2016-18 to $10M or more in 2024. The heading-level ranking misses many of them. Some repeat
  across countries, such as ceramic tiles. Not yet checked against importers' records.
- **Phantom exports.** Two reviewed prospects were growth on paper only: importers record almost
  nothing. A comparison with importers' records has to come before any review.

### Round 3 closed
- 12 names from the customs-code ranking averaged 22.3 of 50 in blind review; 4 drawn at random
  averaged 21.5. **The model does not pick better African prospects than chance, by review either.**
  The best four picks scored 29 to 31, above every random draw, so the list still holds good leads.
- Checked against importers' records, 57 of 128 African surges to 2023 are confirmed at the same
  6-digit code, 46 more only at the 4-digit heading, and 25 not at all. Neighbours that do not
  report trade explain some of the gaps. From here, no prospect is reviewed without this check.

### Round 4 (in progress)
The question changes: for eight confirmed African successes, how did each start, and which other
African country could repeat it?
- Eight confirmed African successes were traced and tested for a copy elsewhere. Five copies are
  possible and none is strong. Two of the eight successes changed on inspection: one was a coding
  change in the exporter's own figures, one fell 85% after the data ended.
- **Growth is now checked in importers' records at both ends.** Using 2018 and 2023 records from
  160 importers, 50 of the 57 surges confirmed in 2023 also show at least three times the value and
  twice the weight. Importers' records alone show 353 such surges from Africa to $10M or more.
- **Recent data is a required check.** EU import figures run to October 2026, two years past our
  main file. Among 25 lines checked, Moroccan vans and wheels are down 85% on January-October 2025,
  Ethiopian women's clothing 67%, Ivorian chocolate 31% and Malagasy knitwear 23% by value.
- Booms that rest on avoiding a duty aimed at another country can end when the duty follows them.

### Round 5 (in progress)
Four more confirmed surges: ceramic tiles, diapers, bottle-grade PET resin and frozen potato products.
Tiles stand out because importers record growth from seven African countries at once.
- Results: tiles, diapers and PET resin have no good copy; frozen potato products have one possible
  copy, with low confidence. The tile and diaper booms added a seventh playbook.

### Round 6 (last)
The eight best prospects each get a second, independent review: six key facts rechecked at the
source, and the one question that would end the idea answered from the desk where possible.
- **Eight finalists averaged 30 of 50 before this second review and 23 after it.** Two are still
  possible, five are weak and one is dead. None is strong.
- Of 48 key facts rechecked at the source, 25 were supported, 19 partly, 3 contradicted and 1 could
  not be opened. First reviews lean optimistic, so every new prospect needs a second one.

## Where the loop ended
- It ran the maximum six rounds. Round 6 still changed the top of the list, so it stopped on the
  round limit, not because there was nothing left to learn.
- For Africa, no ranking from trade data beat chance on held-back countries or in blind review.
  Trade data can say what to look at. Costs, buyers and inputs decide.
- Order of checks for a new prospect: importers' records at both ends; the last twelve months;
  volume as well as value; one buyer or many; whether it is happening without us; then the one
  question that would end it.

## Round 7: 200 cases (design written before any result, 2026-12-21)
The first 51 cases could not say which way of *finding* a prospect works. This round adds 149, from
seven sources, reviewed blind to the source.

| Source | Cases | How chosen |
|---|---|---|
| Confirmed surge | 21 | Drawn from African exports whose growth buyers' records confirm, 2018 to 2023 |
| Copy a neighbour | 21 | Same products, in another African country that sells $0.3-50M |
| Leader retreating | 21 | China's share fell 5 points or more, 2018 to 2024, in a growing market; country sells $0.3-50M |
| Raw to processed | 21 | Country sells $50M+ of a raw material and little of the next product |
| Random | 21 | Any product the country sells for $0.3-50M |
| Named investor | 22 | A dated move by a foreign maker or buyer, 2023 to 2026 |
| First list | 22 | Names from the first list never retested (see correction below) |

- World trade in the exact product must be at least $1 billion. The five drawn sources allow at most two products per
  country and two per heading. First-list cases skip these limits.
- **Main measure:** mean score out of 50 for each source minus random, with a 90% range from
  resampling cases. Second measure: share of cases still "possible" or "strong" after a second,
  independent review. With 21 or so per source, only gaps of about 4 points can be told from noise.
- Fifteen cases are reviewed twice by different reviewers, to measure how far scores can be trusted.
- Every reviewer names one main reason for failure from a fixed list, so reasons can be counted.
- The best dozen get a second review built to kill them. No ranking is published from first reviews alone.

### Round 7: first reviews in (164 reviews of 149 cases)
- **Verdicts:** 16 cases rated possible by at least one reviewer, none strong.
- **Scores can be repeated.** Fifteen cases scored by two independent reviewers differed by 1.3 points of 50
  on average (correlation 0.96). That shows agreement, not that the scores forecast success.

| Source | Cases | Mean of 50 | Against random (90% range) | Same, at equal size | Possible |
|---|---|---|---|---|---|
| Long list, top rows | 22 | 22.6 | +8.1 (5.7 to 10.5) | +4.1 (1.4 to 6.8) | 9 |
| Confirmed surge | 21 | 19.9 | +5.4 (3.0 to 7.8) | +2.3 (-0.2 to 4.7) | 3 |
| Named investor | 22 | 17.2 | +2.7 (-0.1 to 5.3) | +3.9 (1.6 to 6.2) | 2 |
| Copy a neighbour | 21 | 16.4 | +1.9 (-0.2 to 4.0) | +1.1 (-0.9 to 3.1) | 0 |
| Raw to processed | 21 | 16.3 | +1.8 (-0.3 to 4.0) | +3.4 (1.6 to 5.2) | 1 |
| Leader retreating | 21 | 15.4 | +0.9 (-1.2 to 3.0) | +0.4 (-1.4 to 2.2) | 0 |
| Random | 21 | 14.5 | | | 1 |

- The "equal size" column was added after seeing results. It allows for the size of today's exports in buyers'
  records, since long-list names were already larger (median $75M against $1.5M).
- **Correction to the design.** The 22 "first list" cases were the top rows of the 80-name long list in trade-data
  order, not the published 25. Only 7 were published; an earlier desk review had dropped the other 15. The group
  therefore tests the trade-data ordering, which beat random draws. The names the desk review had kept averaged 25.1,
  the ones it had dropped 21.4. The 11 published names still untested were then reviewed too, for 211 cases in all.
- **Copying a neighbour and filling China's space did not beat random.** Both are common arguments for a new industry.
- **Main reasons for failure**, one per review: already happening without us 31, market too small 29, nothing there 28,
  costs more than rivals 22, input missing 14, trade on paper only or re-exports 14, all others 26.
- **The better an industry looks, the more often it is already under way.** Half the named-investor cases
  failed for that reason.

### Correction: renumbered customs codes
Buyers' records use recent customs codes and our long history uses the 1992 codes. About 12% of buyers' 2023 trade
sits under a code that changed, so some real trade looked like nothing. Converted with the UN tables, **80 of
128 African surges are confirmed at the 6-digit code, not 57**; 70 of the 80 also show real growth from 2018 (before: 50 of
57). Buyers' records alone show 409 surges, not 353. The screen in rounds 3 and 4 was too harsh.
Other traps found: some EU national records carry wrong origins that Eurostat does not show, and one odd record can look like a boom.

### Round 7 closed: second reviews
- 22 cases had a second, independent review built to kill them: every case rated possible, plus three left untested in
  round 6. They averaged 26.0 of 50 before and 22.0 after. **Three stayed possible.**
- With two survivors from round 6, five prospects of 211 have now passed two reviews. None is strong.
  Three of the five were among the 25 names first published.
- **Neighbouring customs codes must be added up.** One surge was a move from one code to the next; one boom sat under a code
  the data pack did not show.
- **A missing buyer's record is not proof of a phantom.** DR Congo records almost none of the branded goods Zambia and
  Uganda declare. Imports of the same goods, input purchases and other buyers' records help tell the two apart.
- **Ask what an outsider adds.** Several of the best-scoring cases are real booms that others are paying for.
- What this does not show: scores are reviewers' judgement, not outcomes. No score has been tested against what happened next.
