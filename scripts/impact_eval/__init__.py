"""Google 2026 vs GloFAS v4 against the humanitarian impact record, every CERF rapid-response
flood country. Spec: docs/superpowers/specs/2026-11-11-impact-evaluation-design.md.

Stages, each a script with a main():
    countries   the 61 countries and CERF US$ per country-year, from the public OneGMS feed
    points      every Google outlet in them matched to a GloFAS cell, kept or dropped with a reason
    pull        per country: both reanalyses at the kept points reduced to annual maxima,
                Weibull levels and flags, and the per-point agreement statistics
    score       country-year scores against EM-DAT and CERF
    agreement   the agreement statistics summarised by country and river size
"""
