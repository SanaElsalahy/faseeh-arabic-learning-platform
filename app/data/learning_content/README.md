# Curated learning content

The licensed learning content that Faseeh uses, together with where each item came from.
Only sources whose licence allows sharing are kept here (see `manifests/sources.json`).

| Folder | Contents |
|---|---|
| `processed/` | 885 records per skill (JSON Lines): reading 232, vocabulary 182, writing 153, listening 151, speaking 143, grammar 24. Imported items are `approved`; team-written items are `team_draft`. `lexicon_bands.tsv` holds word frequency bands |
| `audio/` | Native MSA recordings used for listening and speaking: Arabic Speech Corpus (66), Nahw.ai (45), Common Voice (40) |
| `raw/team/` | Content written by the Faseeh team (grammar topics, reading passages, speaking scenarios, writing prompts) |
| `manifests/` | `sources.json` (dataset list and licence check), import manifest, and the level, topic, speaker and clip reviews |
| `quarantine/` | Records that were rejected, with the reason (no text is kept for sources that may not be shared) |
| `schema/` | JSON schemas the records are checked against |

Every record carries `source`, `license`, `attribution` and `review_status`.
How the data was chosen and checked: `docs/data/data-sources.md` and `docs/data/data-architecture.md`.
How to import or re-check it: `docs/data/data-import-guide.md`
(`python -m app.data.importers.cli validate`).

Before adding new material, record its licence, attribution and intended use in
`docs/data/data-sources.md` and `manifests/sources.json`.
