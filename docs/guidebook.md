# Guidebook: where the a-priori view works and where it does not (pilot, v0)

PRD v1.2 section 9.5. Each entry states a pattern, the evidence, and what it should change in our
priors. The evidence comes from the backtest tables (`reports/backtest_calibration_pilot.csv`,
`backtest_attempts`, `backtest_attempt_screens`) and from documented attempts, each with a page
reference. The pilot covers three families (nuts, fruit, wood). Trade outcomes run from 1995,
and booms are judged at +10 years (world share ≥ 1%, ≥ 3× the starting share, ≥ $25M).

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

**But the wood result depends on the threshold.** Gabon banned log exports in 2010. Its
processed-wood exports rose from about $182M (2009) to about $794M (2021), and its world share
from 0.17% to 0.39%. That is real upgrading, but below the 1% bar. Ghana went the other way:
0.54% in 2005, 0.04% in 2024. The four wood booms since 1995 are China, Viet Nam, Türkiye and the
Philippines, none of them a major tropical-log exporter at the start.

**Prior adjustment.** In fruit and nuts, treat a raw-material base as strong evidence of
plausibility. In wood, do not: a log base plus a ban can grow processed exports several-fold,
but it does not by itself make a country a world-scale exporter within a decade. Size wood cases
to growth of a few hundred million dollars, not to a world-share jump.

## 2. A small existing export of the processed product is the most consistent signal

**Pattern.** Country-years that already held 0.05–1% of world processed exports boomed at 3.6×
(fruit), 5.2× (nuts) and 4.6× (wood) the base rate. It is the only screen that works in all
three families.

**Prior adjustment.** Weight "someone already exports a little of this, from here" heavily. It
is cheap to check in trade data and travels across families.

## 3. Regional peers add little

**Pattern.** Having neighbours that together hold at least 5% of world processed exports lifts
the boom rate only 1.3–1.7×. For cashew in HS92 (in-shell and kernels together), it lowers it
(0.5×).

**Prior adjustment.** Do not count a regional cluster as plausibility evidence on its own.
Neighbours are as likely to be competitors for the same raw material as a source of spillovers.

## 4. State-built processing capacity ahead of commercial operators fails, while appraisals expect profit

**Evidence.** These are attempts with both an ex-ante and an ex-post source:

- **Tanzania, cashew.** The World Bank's 1978 Second Cashewnut Development Project planned
  three 10,000-ton factories (President's report P-2314-TA, p. 13). By the 2003 sub-sector
  study, the twelve government plants (113,000 t a year of capacity) "have become white
  elephants" and "all of them were closed in the 1985/86 season" (DAI/ECIAfrica 2003, p. 63).
  Newala I "never operated" (Annex 10, p. 82). After privatisation, all 11 large factories either
  stopped using the large-scale technology or ran far under capacity (UNIDO 2012, p. 28).
- **Malaysia, wood.** For the Jengka plywood, sawmill and moulding complex, net profits were
  projected from 1972 at appraisal. In fact it "operated with substantial losses since its
  inception" (World Bank audit 1978, p. 20).
- **Congo, wood.** The Ouesso sawmill and veneer plant was never started up: the turnkey
  contractor went bankrupt in 1988, and none of it was operational (World Bank completion report
  1991, p. 12).

**Prior adjustment.** Where the proposed operator is a state company or a turnkey project
without an experienced commercial processor, discount appraisal-stage profitability heavily.
Ask who will run the plant before asking whether the plant pencils out.

## 5. A shift in the market standard removes exporters who cannot follow it

**Evidence.** Ghana's fresh-pineapple exporters grew on the Smooth Cayenne variety. When buyers
switched to MD2 around 2005, "the pineapple business collapsed" for those who could not follow
(Wageningen 2014, p. 32). Of 54 exporters registered in 2004, only 11 were still exporting in
2008 (DIIS Working Paper 2010:28, p. 34). Farmapine, the World Bank-financed smallholder
cooperative exporter, "failed to make the switch to MD2 in 2005 and collapsed a few years later"
(same, p. 34). Ghana's trade data showed a growing industry until the switch, so no screen at
t − 1 could have seen it coming.

**Prior adjustment.** For fresh produce, plausibility needs a capability test as well as a
market test: can the exporters change variety, certification or cold chain when buyers do? A
cluster of many small exporters with one financed champion is fragile to a standard shift.

## 6. Plants kept alive by a programme close when it ends

**Evidence.** In Mozambique, cashew factories in Xai-Xai, Macia, Manica and Mandacate "closed in
2010–2012, following financial and management issues and the termination of an USAID program"
(TechnoServe 2015, p. 6).

**Prior adjustment.** Count programme-dependent processing capacity as unproven until it has run
through at least one season without the programme's support. Ask what the plant earns at
farm-gate prices without the subsidy, guarantee or technical assistance.

---

## Survivorship note

DFI commitment lists keep their failures, while lists from reports and case studies favour
survivors. Their overlap by family × region × decade gives a capture–recapture estimate of the
attempts that no list recorded (`reports/backtest_survivorship_pilot.csv`). The overlap is still
small (7 strata can be estimated), so use the estimates only as a floor. Two things would
tighten them: better name matching across lists, and IFU's audited history extended to other
bilateral DFIs.

## Open items for the next entries

- **Cashew kernels.** HS92 cannot separate kernels from in-shell nuts. An HS2012 series
  (080131 / 080132, 2012 onward) would let entry 1 be tested on the processing step itself.
- **Wood coverage.** Add Chile, Brazil and Uganda plantation-wood attempts, and test a growth
  threshold alongside the world-share bar (see entry 1).
- **Attempt-level calibration.** `backtest_attempt_screens` scores each attempt's screens at
  start_year − 1 against the industry's outcome. Once the cashew HS issue is fixed, report its
  Brier score by family.
