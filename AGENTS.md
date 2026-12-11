# Agent instructions

This fork of Universal Pokemon Randomizer ZX adds quality-of-life tweaks
(physical/special split, modern learnsets, expanded Items pocket, HMs from the
bag, and planned bonus picker and $1 catalog clerk).

Before changing anything, read:
1. `QOL_HANDOFF.md`: status, setup, build and test commands, decisions, next steps.
2. `asm/qol/gen3/README.md`: how the Gen 3 engine patches are built, plus testing checklists.

Rules:
- Never add ROMs, save files or copyrighted game assets to the repository.
- Java 8 source level, no new dependencies. Keep each file's line endings (some are CRLF).
- After a change, run `QolSelfTest` (see `QOL_HANDOFF.md` section 4). After changing
  `asm/qol/gen3/build_gen3.py`, rebuild the patches and review `build/<feature>/<game>/manifest.txt`.
- Nothing is verified on a real ROM until the owner reports it. Say so in summaries.
- Ask the owner before changing a decision listed in `QOL_HANDOFF.md` section 1.
