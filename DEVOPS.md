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
