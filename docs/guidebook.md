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
