# Guidebook: where the a-priori view works and where it does not (pilot, v0)

PRD v1.2 section 9.5. Each entry states a pattern, the evidence, and what it should change in our
priors. The evidence comes from the backtest tables (`reports/backtest_calibration_pilot.csv`,
`backtest_attempts`, `backtest_attempt_screens`) and from documented attempts, each with a page
reference. The pilot covers three families (nuts, fruit, wood), plus cashew split into in-shell
nuts and kernels (HS12, 2012 onward). Trade outcomes run from 1995. Booms are judged at +10
years under two definitions:

- **Big:** world share ≥ 1%, ≥ 3× the starting share, ≥ $25M.
- **Growth:** ≥ 2× the starting share (floored at 0.05%), ≥ $100M, with no 1% bar. This catches
  real upgrading that stays below world scale.

Read the rates as descriptive. Base years overlap, so country-year counts overstate the
independent evidence, and the attempt lists still over-represent a few countries (Ghana for
fruit, Tanzania and Mozambique for cashew).

---

## 1. A raw-material base predicts processing booms in fruit and nuts, but not in wood

**Pattern.** For fruit and nuts, countries that already held at least 1% of world raw exports
were about 15 times as likely as the base rate to have a processed-export boom within 10 years.
For wood, log exporters had **no** processed-wood boom.

| Family | Raw-exporter country-years | Booms | Boom rate | Base rate | Lift |
|---|---|---|---|---|---|
| Fruit | 130 | 19 | 14.6% | 0.96% | 15.2× |
| Nuts | 151 | 14 | 9.3% | 0.64% | 14.5× |
| Wood | 214 | 0 | 0.0% | 0.46% | 0× |

**The wood result depends on the threshold.** Gabon banned log exports in 2010. Its
processed-wood exports rose from about $182M (2009) to about $607M ten years later, and its world
share from 0.17% to 0.41%. That is real upgrading, but below the 1% bar. Ghana went the other
way: 0.54% in 2005, 0.16% in 2015. The four big wood booms since 1995 are China, Viet Nam,
Türkiye and the Philippines, none of them a major tropical-log exporter at the start.

Under the growth definition, a log base does help in wood, though far less than in fruit and
nuts. Gabon counts as a growth boom from 2009, and Cameroon from 1995.

| Wood, growth definition | Country-years | Growth booms | Rate | Base rate | Lift |
|---|---|---|---|---|---|
| Raw-material exporter | 214 | 14 | 6.5% | 3.3% | 2.0× |
| Already exports a little | 853 | 102 | 12.0% | 3.3% | 3.6× |
| Regional peers ≥ 5% | 2,245 | 107 | 4.8% | 3.3% | 1.4× |

**Cashew kernels confirm the pattern on the processing step itself.** HS12 separates kernels
(080132) from in-shell nuts (080131) from 2012. Among country-years that held at least 1% of
world in-shell exports, 5 of 25 went on to a big kernel boom within 10 years (20% against a base
of 0.9%, 21.7×). These were Côte d'Ivoire (0.65% of world kernel exports in 2012, 10.1% in 2024),
Ghana, Benin and Nigeria. Tanzania, the largest raw exporter in the attempts log, did not
(0.69% in 2012, 0.55% in 2024). The HS12 base years with a 10-year outcome are only 2012–2014,
so treat these as a few cases, not a rate.

**Prior adjustment.** In fruit, nuts and cashew, treat a raw-material base as strong evidence of
plausibility. In wood, treat it as weak evidence: a log base plus a ban can grow processed
exports several-fold, but it does not by itself make a country a world-scale exporter within a
decade. Size wood cases to growth of a few hundred million dollars, not to a world-share jump.

*Note (section 10):* across 29 systematic chains, wood is not unusual. Ten chains, wood among
them, had no big processed boom among raw-material exporters. The pilot fruit result (15.2×) was
also flattered by its tropical raw set: with all fresh fruit as the raw base it falls to 3.4×.

## 2. A small existing export of the processed product is the most consistent signal

**Pattern.** Country-years that already held 0.05–1% of world processed exports boomed at 3.6×
(fruit), 5.2× (nuts) and 4.6× (wood) the base rate. It is the only screen that works in all
three families.

**Prior adjustment.** Weight "someone already exports a little of this, from here" heavily. It
is cheap to check in trade data and travels across families.

## 3. Regional peers add little

**Pattern.** Having neighbours that together hold at least 5% of world processed exports lifts
the boom rate only 1.3–1.7× (1.4× for wood growth booms). For cashew it lowers it: 0.5× in HS92
(in-shell and kernels together) and 0.3× for kernels in HS12, where Viet Nam's dominance of
Asia's kernel trade makes every Asian country pass the screen.

**Prior adjustment.** Do not count a regional cluster as plausibility evidence on its own.
Neighbours are as likely to be competitors for the same raw material as a source of spillovers.

## 4. State-built processing capacity ahead of commercial operators fails, while appraisals expect profit

**Evidence.** These are attempts with both an ex-ante and an ex-post source:

- **Tanzania, cashew.** The World Bank's 1978 Second Cashewnut Development Project planned
  three 10,000-ton factories (President's report P-2314-TA, p. 13). By the 2003 sub-sector
  study, all twelve government plants (113,000 t a year of capacity) had been idle since the
  1985/86 season (DAI/ECIAfrica 2003, p. 63), and Newala I had never operated (Annex 10, p. 82). After privatisation, all 11 large factories either
  stopped using the large-scale technology or ran far under capacity (UNIDO 2012, p. 28).
- **Malaysia, wood.** For the Jengka plywood, sawmill and moulding complex, net profits were
  projected from 1972 at appraisal. In fact it made substantial losses from the start (World
  Bank audit 1978, p. 20).
- **Congo, wood.** The Ouesso sawmill and veneer plant was never started up: the turnkey
  contractor went bankrupt in 1988, and none of it was operational (World Bank completion report
  1991, p. 12).

**Prior adjustment.** Where the proposed operator is a state company or a turnkey project
without an experienced commercial processor, discount appraisal-stage profitability heavily.
Ask who will run the plant before asking whether the plant pencils out.

## 5. A shift in the market standard removes exporters who cannot follow it

**Evidence.** Ghana's fresh-pineapple exporters grew on the Smooth Cayenne variety. When buyers
switched to MD2 around 2005, the business collapsed for those who could not follow (Wageningen
2014, p. 32). Of 54 exporters registered in 2004, only 11 were still exporting in
2008 (DIIS Working Paper 2010:28, p. 34). Farmapine, the World Bank-financed smallholder
cooperative exporter, did not make the switch to MD2 and collapsed a few years later (same,
p. 34). Ghana's trade data showed a growing industry until the switch, so no screen at
t − 1 could have seen it coming.

**Prior adjustment.** For fresh produce, plausibility needs a capability test as well as a
market test: can the exporters change variety, certification or cold chain when buyers do? A
cluster of many small exporters with one financed champion is fragile to a standard shift.

## 6. Plants kept alive by a programme close when it ends

**Evidence.** In Mozambique, cashew factories in Xai-Xai, Macia, Manica and Mandacate closed in
2010–2012, after financial and management problems and the end of a USAID programme
(TechnoServe 2015, p. 6).

**Prior adjustment.** Count programme-dependent processing capacity as unproven until it has run
through at least one season without the programme's support. Ask what the plant earns at
farm-gate prices without the subsidy, guarantee or technical assistance.

## 7. Relatedness adds little once you know a country already exports a little

**Pattern.** The Growth Lab's relatedness measure (the top quarter of countries by density to
the product) lifts the growth-boom rate 2.5× (fruit), 4.5× (nuts) and 3.6× (wood) on its own.
But it is built from what a country already exports, and the lift comes almost entirely from
countries that already export a little of the product:

| Growth-boom rate | Related only | Exports a little only | Both |
|---|---|---|---|
| Fruit | 0 of 143 | 5.4% | 4.0% |
| Nuts | 0 of 352 | 0.6% | 3.9% |
| Wood | 6.6% | 9.1% | 13.8% |

**Prior adjustment.** Use relatedness to generate candidates, not to rank them. Among countries
already exporting a little, it helps in nuts and wood and not in fruit or cashew kernels.

*Note (section 10):* across all products, relatedness does add to "already exports a little".
Fruit is the exception, not the rule.

## 8. Processed exports often come before fresh ones

**Pattern.** The usual story runs from raw to processed. The reverse also happens: among
country-years not yet big in the raw or fresh product, those already exporting a little of the
processed product were 3.3× (fruit), 3.4× (wood) and 4.2–4.8× (cashew) as likely to have a
later raw-product growth boom (`reports/backtest_reverse_pilot.csv`). Part of this is size: a
country exporting the processed product exports more of the family overall.

**Prior adjustment.** A processed niche that already works is evidence for the supply chain
behind it, not only for more processing. Where fresh export is blocked (cold chain,
phytosanitary access), a processed product can be the first step rather than the last.

## 9. Half the attempts log rests on claims

**Pattern.** For 53% of the 755 logged attempts, the furthest stage reached is shown only by
news, case studies or operators named in reports, which mostly relay what firms say. For four
(including Dénia's cashew plant and Ghana's Buipe shea factory), a source published no earlier
than a closure report still describes the plant as running.

**Prior adjustment.** Count a firm's stage only when someone outside its management confirms
it: an evaluation, a register, a buyer, a supplier or former staff. The scoping checklist
(`docs/scoping_checklist.md`) asks for this for every key firm.

## 10. Across all products: what holds and what doesn't

The pilot used four hand-picked families. This section repeats the tests on every product, with
the same boom definitions, screens and re-export hub exclusion (`esf backtest-all`,
`esf/backtest/all_products.py`). There are two layers:

- **Layer 1, every HS92 heading.** Each of 1,241 4-digit headings (1995–2024) is a target in its
  own right, with no raw input, so the feedstock screen does not apply. Results are by WCO HS
  section (`reports/backtest_all_products_by_section.csv`), by heading
  (`reports/backtest_all_products_by_heading.csv`), and split into nascent × related
  (`reports/backtest_all_products_nascent_related.csv`) and starting-share bands × related
  (`reports/backtest_all_products_share_bands.csv`).
- **Layer 2, 29 raw → processed chains** (`seeds/backtest_chains.csv`). These cover all
  agri-food chapters 01–24 plus leather, cotton, apparel, wood, paper, iron, aluminium, copper,
  petroleum and rubber. Shrimp and salmon stand in for aquaculture. Cashew (HS12) is a case study
  inside nuts. Results: `reports/backtest_chains_calibration.csv`,
  `reports/backtest_chains_reverse.csv` and `reports/backtest_chains_nascent_related.csv`.
  Raw and processed roles are set by HS heading, with a one-line rationale in the seed's note
  column. They are **not** taken from the official HS–BEC correlation, which we did not pull.

`n` counts country × heading (or chain) × base years among country-years not yet at 1% and not
hubs. Most layer-1 rows are countries that export none of the heading.

### What holds: "already exports a little" is the best screen nearly everywhere

Lift on growth booms at +10 years, by HS section:

| Section | n | Growth booms | Base rate | Nascent | Related | Peers |
|---|---|---|---|---|---|---|
| All products | 4,981,495 | 32,275 | 0.65% | 6.0× | 4.7× | 1.5× |
| I Live animals, animal products | 176,034 | 1,128 | 0.64% | 5.7× | 4.3× | 1.3× |
| II Vegetable products | 318,805 | 1,413 | 0.44% | 5.3× | 3.9× | 1.3× |
| III Fats and oils | 89,381 | 306 | 0.34% | 6.4× | 4.7× | 1.3× |
| IV Prepared foodstuffs | 224,135 | 2,007 | 0.90% | 4.9× | 4.0× | 1.4× |
| V Mineral products | 268,844 | 2,296 | 0.85% | 4.8× | 3.2× | 1.2× |
| VI Chemicals | 708,089 | 3,137 | 0.44% | 7.0× | 4.9× | 1.4× |
| VII Plastics and rubber | 171,918 | 2,005 | 1.17% | 6.0× | 4.3× | 1.6× |
| VIII Hides and leather | 84,462 | 189 | 0.22% | 4.4× | 4.7× | 1.5× |
| IX Wood | 107,753 | 562 | 0.52% | 5.9× | 4.3× | 1.7× |
| X Pulp and paper | 164,371 | 852 | 0.52% | 6.4× | 5.4× | 1.6× |
| XI Textiles and apparel | 596,959 | 1,838 | 0.31% | 5.8× | 4.4× | 1.7× |
| XII Footwear | 81,054 | 289 | 0.36% | 5.8× | 3.9× | 1.8× |
| XIII Stone, ceramics, glass | 195,918 | 482 | 0.25% | 6.7× | 5.1× | 1.5× |
| XIV Precious metals | 72,765 | 988 | 1.36% | 5.3× | 3.3× | 1.3× |
| XV Base metals | 626,300 | 3,726 | 0.59% | 6.2× | 4.6× | 1.5× |
| XVI Machinery | 533,233 | 6,538 | 1.23% | 6.6× | 5.3× | 1.6× |
| XVII Vehicles | 152,745 | 2,332 | 1.53% | 5.8× | 4.8× | 1.5× |
| XVIII Instruments | 227,271 | 1,406 | 0.62% | 8.5× | 5.6× | 1.6× |
| XIX Arms | 28,165 | 68 | 0.24% | 8.0× | 6.8× | 1.5× |
| XX Misc. manufactures | 128,698 | 641 | 0.50% | 6.1× | 5.4× | 1.6× |
| XXI Works of art | 24,595 | 72 | 0.29% | 5.7× | 5.1× | 1.3× |

Nascent is the strongest single screen in 20 of 21 sections, for both boom definitions and at
both horizons. The exception is hides and leather, where relatedness edges it (4.7× against
4.4×). Pooled over all products the lifts barely move between horizons or definitions: nascent
6.1× (big, +10), 6.1× (growth, +5); related 4.6× and 4.5×; peers 1.5× in all four. At heading
level, among the 523 headings with at least 10 growth booms, the nascent lift is never below
1×. Only one heading is below 2×, and the middle 80% run from 3.9× to 9.5× (median 6.2×).

**Fruit, nuts and wood were typical in direction but at the low end.** The pilot's processed
headings have nascent lifts of 3.4× (plywood, 4412) to 6.8× (fibreboard, 4411). Most sit between
the 13th and 45th percentile of the 523 headings: sawnwood 4.1× (13th), prepared fruit and nuts
(2008) 4.6× (21st), wooden furniture (9403) 4.6× (21st), frozen fruit (0811) 4.8× (25th), other
nuts (0802) 4.9× (28th). Among sections with at least 10 such headings, the median heading lift is highest in
instruments (7.6×), machinery (7.1×) and chemicals (7.0×), and lowest in textiles (4.3×),
prepared foodstuffs (4.8×) and minerals (4.8×).

**Peers add little everywhere** (1.2–1.8× by section), as in the pilot (section 3).

### Much of the lift is size, and that matters for reading it

Half the layer-1 country-years (2,601,269 of 4,981,495) start with zero exports of the heading,
and almost none of them boom. The boom rate climbs steadily with the starting share (all
products, growth booms at +10 years):

| Starting world share | Not related | Related (top quarter) |
|---|---|---|
| 0 | 683 / 2,575,397 (0.03%) | 24 / 25,872 (0.09%) |
| under 0.05% | 3,047 / 1,420,942 (0.21%) | 2,391 / 282,054 (0.85%) |
| 0.05–0.2% | 2,542 / 153,342 (1.66%) | 5,951 / 182,485 (3.26%) |
| 0.2–1% | 3,766 / 104,056 (3.62%) | 13,871 / 237,347 (5.84%) |

So "nascent" is mostly saying "not starting from nothing". A screen that only separates
zero from non-zero exporters would already capture much of its lift.

### What doesn't hold: relatedness does add beyond nascent, except in resource sections

The pilot found relatedness added little once a country already exported a little (section 7).
Across all products it does. Growth-boom rates at +10 years:

| Section | Related only | Nascent only | Both | Neither |
|---|---|---|---|---|
| All products | 0.78% (2,415 / 307,926) | 2.45% (6,308 / 257,398) | 4.72% (19,822 / 419,832) | 0.09% |
| II Vegetable products | 0.45% | 1.79% | 2.78% | 0.06% |
| IV Prepared foodstuffs | 0.88% | 3.15% | 5.33% | 0.08% |
| V Mineral products | 1.44% | 4.38% | 3.87% | 0.32% |
| IX Wood | 0.19% | 2.65% | 3.39% | 0.02% |
| XIV Precious metals | 2.04% | 7.10% | 7.25% | 0.48% |
| XVI Machinery | 2.07% | 3.20% | 9.76% | 0.09% |

Part of the "both" advantage is size again: related countries are bigger within the nascent
band. Holding the band fixed (0.2–1%) separates the two. Relatedness still roughly doubles to
triples the rate in machinery (4.3% → 11.1%). It adds about a third in vegetable products
(3.0% → 3.9%). It adds **nothing** in wood (4.4% → 4.3%) or precious metals (7.4% → 7.4%), and
it lowers the rate in mineral products (5.4% → 4.2%). Relatedness is a manufacturing
capability measure. In resource-based sections, what a country already exports matters more
than how close its other exports are. The pilot families (fruit, nuts, wood) sit in exactly
that part of the product space, which is why relatedness looked weak there.

### Raw → processed chains: the feedstock screen is chain-specific

Big processed booms at +10 years among country-years holding ≥ 1% of world raw exports, against
the nascent screen in the same chain:

| Chain | Feedstock: booms / n | Feedstock lift | Nascent lift |
|---|---|---|---|
| Rubber (4001 → tyres, gloves) | 8 / 69 | 23.7× | 6.6× |
| Pulses (0713 → flour, prepared beans) | 12 / 158 | 19.0× | 4.6× |
| Oilseeds (12 → oils, oilcake) | 6 / 57 | 17.6× | 4.4× |
| Fish (whole → fillets, preserved) | 6 / 154 | 16.8× | 3.9× |
| Shrimp (frozen → prepared) | 24 / 222 | 16.3× | 9.7× |
| Live animals → meat | 7 / 121 | 14.2× | 7.6× |
| Nuts (0801/0802 → 2008 nuts) | 12 / 177 | 10.6× | 5.2× |
| Coffee (green → roasted, extracts) | 17 / 246 | 7.9× | 5.8× |
| Rice (paddy → milled) | 4 / 106 | 7.7× | 6.0× |
| Cotton → yarn and fabric | 8 / 257 | 6.5× | 3.7× |
| Petroleum (crude → refined) | 9 / 225 | 6.2× | 3.3× |
| Sugar | 3 / 160 | 4.9× | 3.5× |
| Cocoa | 3 / 137 | 4.8× | 4.5× |
| Copper (ore → blister, refined) | 7 / 102 | 4.5× | 5.7× |
| Fruit (all fresh → frozen, dried, preserved, juice) | 2 / 122 | 3.4× | 3.3× |
| Hides → leather | 2 / 119 | 2.7× | 2.8× |
| Aluminium (bauxite → unwrought) | 6 / 125 | 2.5× | 3.4× |
| Tobacco | 14 / 255 | 2.0× | 3.5× |
| Tea (→ extracts) | 1 / 116 | 1.6× | 7.5× |
| Zero booms: cereals, dairy, iron, leather → goods, meat → prepared, pulp → paper, salmon, cotton fabric → apparel, vegetables, wood | 0 in each (57–214) | 0× | 3.3–9.1× |

On big booms, the feedstock screen beats nascent in 14 of 29 chains. It gives no boom at all in
10, and wood is one of those 10, not an outlier. On growth booms it does better: lift ≥ 3× in 20
of 29, and no boom among raw exporters only in salmon, vegetables and tea (tea extracts have no
growth boom anywhere). The pattern: a raw base helps where processing is a
simple, near-source first step whose input does not travel well or loses weight. Examples are
shelling, filleting, slaughter, milling paddy and crushing oilseed. It does not help where the
next step is capital-heavy or market-facing: steel, paper, apparel, branded meat preparations,
frozen vegetables, dairy products. The chain fruit result (3.4×) is far below the pilot's
15.2×, because the pilot's raw base was tropical fruit only. Among all chains, the cashew case
(5 of 25 in-shell exporters had a kernel boom, 21.7×) is the strongest feedstock result, but it
rests on three HS12 base years.

### The reverse test holds in almost every chain

Among country-years not yet big in the raw product, already exporting a little of the processed
product lifted the later raw growth-boom rate in every one of the 29 chains with any boom
(cashew case included). Most lifts
were 2–5×. The highest were rice (8.8×: milled-rice exporters later booming in paddy and husked
rice), salmon (5.4×) and tea (5.3×). The lowest were rubber (1.4×) and tobacco (1.8×). The only
chain with no boom was hides → leather. The size caveat from section 8 applies with more force
here: a processed exporter of the family is a bigger exporter of it.

### Caveats

- **Code changes.** The Atlas HS92 series converts later HS revisions back to HS92. Headings that
  later revisions split or merged can show artificial jumps, and heading-level booms inherit
  them. Using 4-digit headings rather than 6-digit codes reduces this but does not remove it.
- **Hubs.** Belgium, the Netherlands, Luxembourg, Hong Kong, Singapore, the UAE and Panama are
  left out of calibration but stay in world-share denominators. Re-exports through any other
  country are still counted as its exports.
- **Small cells.** Section XIX (arms, 68 growth booms), XXI (art, 72), the tea, pulses and
  cashew chains, and every feedstock cell (57–257 country-years) are small. Base years overlap,
  so counts overstate independent evidence.
- **Roles are ours.** Raw and processed roles come from HS headings with a stated rationale, not
  from UN BEC. Aquaculture cannot be separated from capture fisheries in HS; shrimp and salmon
  are proxies because most of their trade is farmed.

**Prior adjustment.** Keep "already exports a little" as the first screen in every sector, but
read most of its power as "is not starting from zero". In manufacturing, rank candidates by
relatedness as well. In resource-based chains, do not. A raw-material base is strong evidence
for a near-source first processing step (shelling, filleting, slaughter, milling, crushing). It
is no evidence for capital-heavy or market-facing steps further down the chain.

---

## Survivorship note

DFI commitment lists keep their failures, while lists from reports and case studies favour
survivors. Their overlap by family × region × decade gives a capture–recapture estimate of the
attempts that no list recorded (`reports/backtest_survivorship_pilot.csv`).

Records are matched on the distinctive part of the company name within a country and family
("MALI SHI SA" in IFC's list and "Mali Shi SA shea butter plant, Bamako" in a news search), not
on the exact name. That raised the overlap from 8 to 18 attempts and the estimable strata from 8
to 12. In the larger African strata (nuts in the 2000s, 2010s and 2020s; wood in the 2010s)
the estimates imply roughly 1.4–1.9 times the attempts we have documented, with standard errors
of a quarter to two-fifths of the estimate. Most strata still rest on one to three overlapping attempts, so use
the estimates only as a floor. Matching is at firm level: two plants of one firm in one country
are one attempt. A firm named only by its town (Tanzania's state cashew factories) can still be
merged with another firm in the same town.

## Open items for the next entries

- **Cashew before 2012.** HS12 starts in 2012, and most logged cashew attempts started earlier.
  Comtrade's HS2007 series (2007 onward) or BACI would extend the kernel series back five years.
- **Attempt-level calibration.** `backtest_attempt_screens` scores each attempt's screens at
  start_year − 1 against the industry's outcome under both boom definitions. Report its Brier
  score by family once the second search round is in.
