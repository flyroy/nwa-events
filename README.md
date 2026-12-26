# NWA Events

A phone-friendly list of upcoming events in northwest Arkansas (with an optional farther-afield ring: Tulsa, Branson, Fort Smith, Eureka Springs). Rebuilt every Monday by a GitHub Actions job.

Page: https://flyroy.github.io/nwa-events/

- `config/sources.yaml`: where events come from and how each is read
- `config/rules.yaml`: what's excluded and how events are categorized
- `config/towns.yaml`: towns, rings and miles from Rogers
- `nwa/`: the weekly pipeline (`python -m nwa`)
- `site/`: the page

Fixes go into the config or code, never into `site/data/` by hand.
