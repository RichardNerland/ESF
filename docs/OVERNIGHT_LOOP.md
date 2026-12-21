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
