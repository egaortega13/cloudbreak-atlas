# 0004. Rule-based status in our own words, never SIAGA labels

Status: Accepted (2026-12-19)

## Context

The site combines rain, river and floodgate levels, crowd reports, BMKG warnings and radar flood maps into one status per kelurahan. Residents know BPBD's official "Siaga 1–4" floodgate levels. Reusing those words for a derived estimate would make an unofficial product look official.

## Decision

The status comes from transparent rules, not a model: no indication, rain watch, flood indicated (one evidence source) and flood confirmed (two or more independent sources agree), in Bahasa Indonesia and English. Confidence (low, medium, high) comes from source agreement, freshness and how detectable flooding is there. Official siaga levels appear only for floodgates, exactly as BPBD publishes them. Every screen says the site is not an official warning and links to BPBD DKI and BMKG.

## Consequences

- Anyone can check why a kelurahan has its status: the rules are in `config/method/` with a reason for every threshold.
- Rules miss floods no source reports. The validation in [ADR 0006](0006-sar-mask-chosen-by-validation.md) measures how often.
- A method change gets a new `method_version`, and history can be replayed under it.
