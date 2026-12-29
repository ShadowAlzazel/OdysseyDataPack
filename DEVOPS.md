# Simple Dev Ops 

Just so I dont get lost.


```
main ─────────────► (Stable releases / production)
  └─ dev-branch ──► (Integration / active development)
        ├─ fishing ──► (Feature branch: small, focused changes)
        └─ weapons ──► (Feature branch)
```
## Releases

Publishing a GitHub release runs `.github/workflows/datapack.yml`, which zips the contents of `OdysseyDataPack/` (so `pack.mcmeta` is at the zip root) and attaches `OdysseyDataPack-<tag>.zip` to the release. Drop that zip into `<world>/datapacks/`. The same workflow checks JSON and multi_noise biome overlaps on every PR.

## Overworld biomes in Terralith (or another pack)

Everything is in `tools/overworld/`. `overrides.json` is the override list to tune: which biome to replace, in which climate, with which Odyssey biome.

**Generate:** drop the pack's zip or `overworld.json` into the folder, run `python generate.py`, then copy `output/overworld.json` into that pack by hand (`data/minecraft/dimension/`). It prints what each rule replaced. If a rule no longer matches, it prints which biomes hold that climate now.

**Extract:** drop a merged `overworld.json` into the folder and run `python extract.py`. `odyssey_biomes.json` then has only the Odyssey entries.

Git ignores the dropped and generated files, because Terralith's license doesn't allow republishing its biome list. `odyssey_biomes.json` is fine to commit: the one in the repo holds the exact entries from the 26.2 server, which the rules are built from.
