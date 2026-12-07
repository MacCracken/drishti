# Architecture notes

Non-obvious constraints, quirks, and invariants that a reader cannot derive from the code alone. Numbered chronologically — never renumber.

Not decisions (those live in [`../adr/`](../adr/)) and not guides (those live in [`../guides/`](../guides/)). An item here describes *how the world is*, not *what we chose* or *how to do something*.

## Items

- [001](001-allocation-lifetimes.md) — Inside a decoder or an encoder, `dr_alloc` memory dies at the next frame start (0.8.5; the encoder 0.8.10)
