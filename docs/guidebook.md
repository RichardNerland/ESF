# Guidebook: where the a-priori view works and where it does not

PRD v1.2 section 9.5. Each entry states a pattern, the evidence, and what it should change in our
priors. The trade evidence covers every product (`esf backtest-all`,
`esf/backtest/all_products.py`), in two layers:

- **Layer 1, every HS92 heading.** Each of 1,241 4-digit headings is a target in its own right,
  with no raw input, so the raw-material screen does not apply. Results are by WCO HS section
  (`reports/backtest_all_products_by_section.csv`), by heading
  (`reports/backtest_all_products_by_heading.csv`), and split into nascent × related
  (`reports/backtest_all_products_nascent_related.csv`) and starting-share bands × related
  (`reports/backtest_all_products_share_bands.csv`).
- **Layer 2, 29 raw → processed chains** (`seeds/backtest_chains.csv`): most agri-food chapters
  plus leather, cotton, apparel, wood, paper, iron, aluminium, copper, petroleum and rubber.
  Results: `reports/backtest_chains_*.csv`. Raw and processed roles are set by HS heading, with a
  one-line rationale in the seed's note column. They are not taken from the official HS–BEC
  correlation, which we did not pull.

Outcomes run from 1995 to 2024 and are judged at +10 years under two definitions:

- **Big:** world share ≥ 1%, ≥ 3× the starting share, ≥ $25M. Zambia's copper metal went from
  0.9% of world exports in 2005 to 5.7% in 2015.
- **Growth:** ≥ 2× the starting share (floored at 0.05%), ≥ $100M, with no 1% bar. This catches
  real upgrading that stays below world scale: Uganda's processed fish (0.18% in 1997 to 0.38% in
  2007, $142M) or Kenya's meat (0.02% in 2013 to 0.11% in 2023, $150M).

`n` counts country × product (or chain) × base years among country-years not yet at 1% and not
re-export hubs. Lift is the boom rate among those that pass a screen over the rate among all of
them. Read the rates as descriptive: base years overlap, so counts overstate the independent
evidence.

The case evidence (sections 6 to 9) comes from the attempts log, whose targeted searches for
failures have covered only the fruit, nuts and wood chains so far. Those entries are cases, not
rates, and the pattern may differ elsewhere.

---

## 1. A small existing export is the best screen that applies to every product

**Pattern.** Country-years that already held 0.05–1% of world exports of a product had a growth
boom at 6.0× the base rate over all products. Lift on growth booms at +10 years, by HS section:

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

Nascent ("already exports a little") is the strongest of the three in 20 of 21 sections, for both
boom definitions. The exception is hides and leather, where relatedness edges it (4.7× against
4.4×). Pooled over all products the lifts barely move between horizons or definitions: nascent
6.1× (big, +10), 6.1× (growth, +5); related 4.6× and 4.5×; peers 1.5× in all four. Among the 523
headings with at least 10 growth booms, the nascent lift is never below 1×. Only one is below
2×, and the middle 80% run from 3.9× to 9.5× (median 6.2×). Among sections with at least 10 such
headings, the median heading lift is highest in instruments (7.6×), machinery (7.1×) and
chemicals (7.0×), and lowest in textiles (4.3×), prepared foodstuffs (4.8×) and minerals (4.8×).

**Much of the lift is size.** Half the layer-1 country-years (2,601,269 of 4,981,495) start with
zero exports of the heading, and almost none of them boom. The rate climbs steadily with the
starting share:

| Starting world share | Not related | Related (top quarter) |
|---|---|---|
| 0 | 683 / 2,575,397 (0.03%) | 24 / 25,872 (0.09%) |
| under 0.05% | 3,047 / 1,420,942 (0.21%) | 2,391 / 282,054 (0.85%) |
| 0.05–0.2% | 2,542 / 153,342 (1.66%) | 5,951 / 182,485 (3.26%) |
| 0.2–1% | 3,766 / 104,056 (3.62%) | 13,871 / 237,347 (5.84%) |

So "nascent" is mostly saying "not starting from nothing". A screen that only separates zero from
non-zero exporters would already capture much of its lift.

**Prior adjustment.** Make "someone already exports a little of this, from here" the first screen
in every sector. It is cheap to check in trade data. But most country-years that pass still do
not boom: 3.9% did over all products, from 1.0% in hides and leather to 8.9% in vehicles.

## 2. A raw-material base helps most chains grow, but only some reach world scale

**Pattern.** For growth booms, holding at least 1% of world raw exports lifted the processed rate
at least 3× in 20 of 29 chains, and beat a small existing export in 16 of the 28 chains with any
boom. For big booms the picture splits. The raw base beat a small existing export in 14 chains and
gave no big boom at all in 10.

| Chain (HS order) | Big: booms / n with a raw base | Raw base, big | Already exports a little, big | Raw base, growth | Already exports a little, growth |
|---|---|---|---|---|---|
| Live animals → meat | 7 / 121 | 14.2× | 7.6× | 5.2× | 4.8× |
| Meat → prepared meat | 0 / 82 | 0.0× | 6.0× | 3.4× | 5.9× |
| Fish → fillets, preserved fish | 6 / 154 | 16.8× | 3.9× | 5.6× | 3.6× |
| Shrimp → prepared shrimp | 24 / 222 | 16.3× | 9.7× | 18.4× | 10.1× |
| Salmon → smoked, prepared salmon | 0 / 61 | 0.0× | 9.1× | 0.0× | 9.3× |
| Milk → dairy products | 0 / 101 | 0.0× | 4.9× | 1.8× | 3.6× |
| Vegetables → frozen, dried, preserved | 0 / 57 | 0.0× | 4.4× | 0.0× | 4.3× |
| Pulses → flour, prepared beans | 12 / 158 | 19.0× | 4.6× | 25.4× | 4.9× |
| Fruit → frozen, dried, preserved, juice | 2 / 122 | 3.4× | 3.3× | 4.8× | 3.3× |
| Nuts → prepared nuts | 12 / 177 | 10.6× | 5.2× | 13.7× | 5.2× |
| Coffee → roasted, extracts | 17 / 246 | 7.9× | 5.8× | 5.5× | 5.8× |
| Tea → extracts | 1 / 116 | 1.6× | 7.5× | n/a | n/a |
| Cereals → flour, malt, pasta, bakery | 0 / 128 | 0.0× | 3.6× | 4.5× | 3.0× |
| Paddy → milled rice | 4 / 106 | 7.7× | 6.0× | 8.4× | 5.4× |
| Oilseeds → oils, oilcake | 6 / 57 | 17.6× | 4.4× | 5.8× | 3.0× |
| Sugar → syrups, confectionery | 3 / 160 | 4.9× | 3.5× | 5.6× | 3.7× |
| Cocoa → paste, butter, chocolate | 3 / 137 | 4.8× | 4.5× | 5.6× | 4.8× |
| Tobacco leaf → cigarettes, other tobacco | 14 / 255 | 2.0× | 3.5× | 2.5× | 3.3× |
| Hides → leather | 2 / 119 | 2.7× | 2.8× | 4.6× | 3.3× |
| Leather → footwear, bags | 0 / 190 | 0.0× | 4.9× | 3.3× | 4.2× |
| Cotton → yarn, fabric | 8 / 257 | 6.5× | 3.7× | 6.8× | 3.0× |
| Cotton yarn, fabric → apparel | 0 / 85 | 0.0× | 3.3× | 1.9× | 2.4× |
| Logs → sawnwood, panels, furniture | 0 / 214 | 0.0× | 4.6× | 2.0× | 3.6× |
| Pulp → paper | 0 / 106 | 0.0× | 5.1× | 0.2× | 3.7× |
| Iron ore → iron, steel | 0 / 91 | 0.0× | 4.7× | 7.0× | 2.7× |
| Bauxite → aluminium | 6 / 125 | 2.5× | 3.4× | 1.5× | 4.0× |
| Copper ore → copper metal | 7 / 102 | 4.5× | 5.7× | 3.5× | 4.9× |
| Crude → refined petroleum | 9 / 225 | 6.2× | 3.3× | 3.8× | 2.2× |
| Natural rubber → tyres, gloves | 8 / 69 | 23.7× | 6.6× | 11.5× | 5.8× |

- **Strong at world scale:** mostly simple steps near the source, where the input does not travel
  well or loses weight. Slaughter, shrimp and fish processing, crushing oilseeds and milling
  pulses all lift big booms 14× or more; nuts 10.6×, coffee and rice about 8×. Rubber goods
  (23.7×, on 69 country-years) are the exception to "simple".
- **Growth but no big boom:** cereals, iron and steel, prepared meat, leather goods, dairy,
  apparel and wood. Raw exporters grew these industries at 1.8× to 7.0× the base rate, but none
  took a world-scale share within 10 years. Gabon is an example: it banned log exports in 2010, and
  its processed-wood exports rose from $182M (2009) to $607M (2019), or from 0.17% to 0.41% of the
  world.
- **Little or nothing on either:** paper, frozen and preserved vegetables, and smoked and prepared
  salmon. Aluminium is weak (1.5× and 2.5×).

The cells are small (57 to 257 country-years, often under 10 booms), so read the order, not the
decimals.

**Prior adjustment.** Where the next step is simple and near the source, a raw base is strong
evidence. For capital-heavy or market-facing steps, treat it as evidence of growth, not of a
world-share jump, and size the case accordingly.

## 3. Relatedness adds a lot in manufacturing and nothing in several resource sections

**Pattern.** The Growth Lab's relatedness measure (the top quarter of countries by density to the
product) lifts the growth-boom rate 4.7× on its own. Part of that comes from countries that
already export a little, because the measure is built from what a country exports. Growth-boom
rates at +10 years:

| Section | Related only | Nascent only | Both | Neither |
|---|---|---|---|---|
| All products | 0.78% (2,415 / 307,926) | 2.45% (6,308 / 257,398) | 4.72% (19,822 / 419,832) | 0.09% |
| II Vegetable products | 0.45% | 1.79% | 2.78% | 0.06% |
| IV Prepared foodstuffs | 0.88% | 3.15% | 5.33% | 0.08% |
| V Mineral products | 1.44% | 4.38% | 3.87% | 0.32% |
| IX Wood | 0.19% | 2.65% | 3.39% | 0.02% |
| XIV Precious metals | 2.04% | 7.10% | 7.25% | 0.48% |
| XVI Machinery | 2.07% | 3.20% | 9.76% | 0.09% |

Relatedness still helps when no small export exists yet (0.78% against 0.09% over all products),
but the rate stays under 1%. By chain it varies: in 9 of the 28 chains with any growth boom
(coffee and sugar among them) no related country boomed without a small existing export, while in
oilseeds and paper 15% did.

Part of the "both" advantage is size: related countries are bigger within the nascent band.
Holding the starting share fixed (0.2–1%) separates the two. Relatedness then adds 5 to 7 points in
machinery (4.3% → 11.1%), vehicles (6.6% → 12.2%) and instruments (3.2% → 8.1%), and 1 to 2 points
in farm and food sections (vegetable products 3.0% → 3.9%). It adds nothing in wood
(4.4% → 4.3%), precious metals (7.4% → 7.4%) or footwear (2.9% → 2.6%), and lowers the rate in
mineral products (5.4% → 4.2%).

**Prior adjustment.** Use relatedness to generate candidates everywhere. In manufacturing, rank by
it as well. In resource-based sections, what a country already exports matters more than how close
its other exports are.

## 4. Regional peers add little

**Pattern.** Having neighbours that together hold at least 5% of world exports of the product lifts
the growth-boom rate only 1.2× to 1.8× by section, and 0.9× to 1.9× by chain.

**Prior adjustment.** Do not count a regional cluster as plausibility evidence on its own.
Neighbours can as easily compete for the same raw material as spill over.

## 5. Processed exports often come before raw ones

**Pattern.** The usual story runs from raw to processed. The reverse also happens. Among
country-years not yet big in the raw product, already exporting a little of the processed product
lifted the later raw growth-boom rate in all 28 chains with any raw boom
(`reports/backtest_chains_reverse.csv`). Most lifts were 2–5×. The highest were rice (8.8×:
milled-rice exporters later booming in paddy and husked rice), salmon (5.4×) and tea (5.3×). The
lowest were rubber (1.4×) and tobacco (1.8×). The chain with no raw boom was hides → leather. Part
of this is size: a country exporting the processed product exports more of the whole chain.

**Prior adjustment.** A processed niche that already works is evidence for the supply chain
behind it, not only for more processing. Where fresh export is blocked (cold chain,
phytosanitary access), a processed product can be the first step rather than the last.

## 6. State-built processing capacity ahead of commercial operators fails, while appraisals expect profit

**Evidence.** Three attempts with both an ex-ante and an ex-post source:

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

## 7. A shift in the market standard removes exporters who cannot follow it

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

## 8. Capacity that rests on one plant or one programme disappears with it

**Evidence.**

- **Kenya, paper.** Paper production ceased when Pan Paper, the country's only mill, closed in 2009
  (Kenya Ministry of Environment and Forestry 2025, p. 25).
- **Mozambique, cashew.** Cashew factories in Xai-Xai, Macia, Manica and Mandacate closed in
2010–2012, after financial and management problems and the end of a USAID programme
(TechnoServe 2015, p. 6).

**Prior adjustment.** A sector with one plant has no second chance built in: ask what happens to
suppliers if it stops. Count programme-dependent processing capacity as unproven until it has run
through at least one season without the programme's support. Ask what the plant earns at
farm-gate prices without the subsidy, guarantee or technical assistance.

## 9. Half the attempts log rests on claims

**Pattern.** For 47% of the 1,566 logged attempts, the furthest stage reached is shown only by
news, case studies or operators named in reports, which mostly relay what firms say. For four, a
source published no earlier than a closure report still describes the plant as running. The share
says as much about our sources as about firms: attempts found only in finance lists count as
confirmed, because a commitment proves financing, though nothing later.

**Prior adjustment.** Count a firm's stage only when someone outside its management confirms
it: an evaluation, a register, a buyer, a supplier or former staff. The scoping checklist
(`docs/scoping_checklist.md`) asks for this for every key firm.

---

## Caveats on the trade evidence

- **Code changes.** The Atlas HS92 series converts later HS revisions back to HS92. Headings that
  later revisions split or merged can show artificial jumps, and heading-level booms inherit
  them. Using 4-digit headings rather than 6-digit codes reduces this but does not remove it.
- **Hubs.** Belgium, the Netherlands, Luxembourg, Hong Kong, Singapore, the UAE and Panama are
  left out of calibration but stay in world-share denominators. Re-exports through any other
  country are still counted as its exports. Some booms look like this: Niger reaches 3.4% of
  world processed-tobacco exports ten years after 2003, which we have not checked.
- **Small cells.** Section XIX (arms, 68 growth booms), XXI (art, 72), the tea and pulses chains,
  and every raw-base cell (57–257 country-years) are small.
- **Roles are ours.** Raw and processed roles come from HS headings with a stated rationale, not
  from UN BEC. HS92 also lumps some steps: in-shell and shelled nuts share a code, as do raw and
  refined sugar. Aquaculture cannot be separated from capture fisheries; shrimp and salmon are
  proxies because most of their trade is farmed.

## The attempts log and what it misses

**Coverage.** The log has 1,566 attempts across the 29 chains, from three kinds of source.
Development-finance lists and operators named in reports were matched to every chain by keyword
(`seeds/dfi_family_rules.csv`). Targeted searches that look for failures first have been run only
for fruit, nuts and wood. Those three hold 101 of the 134 recorded failures, so failure counts
cannot be compared across chains. Operators named in reports are logged as built with no end, even
where the report says the plant later closed (Pan Paper above is one).

**Match quality.** In a random sample of 120 keyword matches in the 26 other chains, 112 (93%)
were firms that grow, process or trade the chain's product. The misses were suppliers (an
industrial-gas plant serving a steelworks), power or ethanol from sugar, leather upholstery, and
one denim mill filed under apparel. A match does not show that the firm exports.

**Unrecorded attempts.** DFI commitment lists keep their failures, while lists from reports and
case studies favour survivors. Their overlap by chain × region × decade gives a capture–recapture
estimate of the attempts that no list recorded (`reports/backtest_survivorship.csv`). It needs
attempts that appear in both kinds of list, and only 16 do, so just 14 strata can be estimated.
In the five with at least 30 documented attempts (African nuts in the 2000s, 2010s and 2020s;
African wood in the 1990s and 2010s) the estimates imply 1.5 to 2.4 times the attempts we have
documented, with standard errors of a third to nearly half of the estimate. Use them only as a
floor.

Records are matched on the distinctive part of the company name within a country and chain, not on
the exact name. Two plants of one firm in one country are one attempt, and a firm named only by
its town can still be merged with another firm in the same town. A firm active in two chains is
logged in both.

## Open items for the next entries

- **Targeted failure searches beyond fruit, nuts and wood.** Until they are run, sections 6 to 8
  rest on three chains and one report.
- **Attempt-level calibration.** `backtest_attempt_screens` scores each attempt's screens at
  start_year − 1 against the industry's outcome under both boom definitions. Report its Brier
  score by chain once more chains have been searched.
