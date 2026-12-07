# Architecture Decision Records

Decisions about drishti — what we chose, the context, and the consequences we accept. Use these when a future reader would reasonably ask *"why did we do it this way?"*

## Conventions

- **Filename**: `NNNN-kebab-case-title.md`, zero-padded to four digits. Never renumber.
- **One decision per ADR.** If a decision supersedes a prior one, add a new ADR and set the old one's status to `Superseded by NNNN`.
- **Status lifecycle**: `Proposed` → `Accepted` → (optionally) `Superseded` or `Deprecated`.
- Use [`template.md`](template.md) as the starting point.

## ADR vs. architecture note vs. guide

| Kind | Lives in | Answers |
|---|---|---|
| ADR | `docs/adr/` | *Why did we choose X over Y?* |
| Architecture note | `docs/architecture/` | *What non-obvious constraint is true about the code?* |
| Guide | `docs/guides/` | *How do I do X?* |

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-one-repo-module-per-codec.md) | One repo, module-per-codec (the shravan model) | Accepted |
| [0002](0002-decoder-memory-frame-arena-and-pool.md) | Decoder memory: a frame arena and a frame pool, not per-object freeing | Accepted |
| [0003](0003-encoder-memory-the-decoders-arena-and-pool.md) | Encoder memory: the decoder's arena and pool, and output valid until the next call | Accepted |
| [0004](0004-rate-control-reservoir-plan-over-drishtis-own-rate-curves.md) | Rate control: a reservoir plan over drishti's own rate curves, integer only | Accepted |
| [0005](0005-scene-cuts-by-the-encoders-own-rd-comparison.md) | Scene cuts: the encoder's own RD comparison, not a source detector | Accepted |
| [0006](0006-global-motion-libaoms-estimate-in-ieee-doubles.md) | Global motion: libaom's estimate, in IEEE doubles | Accepted |
