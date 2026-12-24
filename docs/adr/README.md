# Architecture Decision Records

Each ADR captures one decision with viable alternatives: Status · Context ·
Decision · Consequences · Considered & rejected. ADRs are immutable once
accepted; supersede rather than edit.

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-batch-generate-seed-and-lane-distribution.md) | Batch `generate` — seed derivation and lane distribution | Accepted |
| [0002](0002-recipe-library-location-and-bitrot-guard.md) | Recipe library location and bit-rot guard | Accepted |
| [0003](0003-authorable-sidecar-content.md) | Authorable sidecar encoding and body content | Accepted |
| [0004](0004-same-content-hash-collision.md) | Author same-content and hash-collision assets | Accepted |
| [0005](0005-hardlink-shared-inode.md) | Author hardlinked assets that share one inode | Accepted |
| [0006](0006-symlink-entity-policy.md) | Author symlink assets (in-root and library-escaping) | Accepted |
| [0007](0007-network-fs-chaos.md) | Network-filesystem chaos beyond latency | Accepted |
| [0008](0008-numbering-swap-actions.md) | Explicit numbering swap actions for hierarchy moves | Accepted |
| [0009](0009-podcast-hierarchy.md) | Podcast library hierarchy | Accepted |
| [0010](0010-movie-edition-modeling.md) | Movie release/edition modeling | Accepted |
| [0011](0011-music-artifacts-and-tag-corruption.md) | Advanced music artifacts and tag corruption | Accepted |
| [0012](0012-import-file-reference-assets.md) | Import assets materialize by copying scenario-bundled originals | Accepted |
| [0013](0013-imported-mutation-timelines.md) | Imported timelines use byte-preserving filesystem actions | Accepted |
| [0014](0014-static-track-dispositions.md) | Static bounded track dispositions | Accepted |
| [0015](0015-format-tag-evidence.md) | Supported format-tag evidence | Accepted |
| [0017](0017-explicit-adversarial-generation.md) | Explicit adversarial generation lane | Accepted |
| [0018](0018-supported-python-api.md) | Supported Python API | Accepted |
| [0019](0019-entity-ids-are-safe-file-names.md) | Entity ids are safe file names | Accepted |
| [0020](0020-opt-in-pytest-plugin.md) | Opt-in pytest plugin | Accepted |
