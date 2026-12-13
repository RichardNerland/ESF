"""Phase 3: tree-search engine (venture_nodes generator, pruning rules, BOTEC calculator).

Planned modules:
- tree_search.py: candidate generation from conversion_templates x countries, configurable
  pruning (feedstock threshold, <2% export share, value density vs inland freight), niche splits.
- botec.py: exact reproduction of the "20261203 Fellows ventures impact BOTEC" spreadsheet plus
  the 7 operational screening inputs. Blocked on getting the spreadsheet.

Phase 1 already emits stable node ids (esf.rankings.paper_boom.node_id) so markups made later
attach to the same branches.
"""
