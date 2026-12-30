# Mobile responsive verification — v1.0.1

Automated checks captured by `mobile/scripts/responsive-test.mjs` against the built offline bundle (`mobile/www`) in headless Chrome, with safe-area insets emulated (portrait top 32 / bottom 24 px; landscape top 20 / bottom 16 / sides 32 px).

## Matrix

- Portrait phone widths: `320×568`, `360×640`, `390×844`, `412×915`, `430×932`
- Tablet: `768×1024`
- Landscape: `568×320`, `844×390`, `1024×768`
- Font scale `1.3×` (large Android display/font setting): tested on `320`, `360`, `390`, `430`, `768`
- Views per width: home, reader, adhkar, quran (mushaf), mistakes, history, settings
- Interactive states: home search dropdown, reader range popover, saved-session results, adhkar category reader + completion, Quran jump sheet + search, Quran daily wird sheet, reader drill mode
- Splash/boot overlay centering and progress visibility; update banner at `320/360/390/412/430/768`

## Result

`[responsive] 0 failure(s)` — 199 passing checks:
zero horizontal overflow, no clipped text, all interactive targets ≥ 44×44 CSS px, top-nav all 4 pills visible single-line in a 2×2 grid on phones (≤600px) and a row on tablets, update banner fits all viewports, boot overlay centered with visible progress and no scrollbar.

## Curated screenshots

| Area | Files |
| --- | --- |
| Core views `320/360/390/430/768` | `{width}-{home,reader,adhkar,quran,mistakes,history,settings}.jpg` |
| 130% font scale | `{320,390}-font130-{home,reader,quran,settings}.jpg` |
| Landscape | `{568x320,844x390}-{home,reader,quran,settings}.jpg` |
| Boot / splash | `boot-{320,390,568x320}.jpg` |
| Update banner | `banner-{320,390,430}.jpg` |
| Interactive states | `state-{home-search,reader-range,reader-results,adhkar-reader,adhkar-complete,quran-jump,quran-wird,reader-drill}-*.jpg` |

Full-resolution source set is regenerated with:

```bash
cd mobile
npm run build:web
node scripts/responsive-test.mjs --out /tmp/tasmee3-responsive
```
