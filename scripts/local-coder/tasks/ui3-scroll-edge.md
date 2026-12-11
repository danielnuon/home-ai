---
id: ui3-scroll-edge
kind: fix
priority: 3
max_attempts: 2
depends_on: [ui2-composer-float]
allowed_paths:
  - src/control_center/web/src/shell/shell.css
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/shell.css').read_text(); i=s.index('.tab-shade {'); blk=s[i:s.index('}', i)]; assert 'backdrop-filter' not in blk and 'mask-image' not in blk and 'linear-gradient' in blk; [s.index(n) for n in ('--tab-shade-height','.shell-phone:has(.composer)','.shell-phone:has(.composer):has(.tab-bar[data-back])')]; assert '--tab-shade-nav' not in s and '--tab-shade-fade' not in s"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/shell/shell.css').read_text(); assert s.count('{') == s.count('}')"
---
# Make the phone's scroll edge a short soft fade instead of a tall blur

## Goal
Under the phone's bottom bar, the page is blurred over a band as tall as the bar's whole row
plus the status strip and a fade (`.tab-shade`), so when the bar steps back the space between
the current tab and Wayfinder is a smear of unreadable text (Danny's screenshot, 2026-12-10).
iOS 26 uses a soft scroll edge: a short tint that only fades content as it meets the screen's
edge; the bars carry their own glass. Replace the blur with a short gradient of the page's own
colour, reaching only halfway up the bar's row (and halfway up the message pill on pages that
have one, while the pill is above the bar).

Read only lines 450-505 of `src/control_center/web/src/shell/shell.css` (`sed -n 450,505p`).
Do not read other files.

## Do
1. Replace the comment and the three custom-property rules (`.shell-phone`,
   `.shell-phone:has(.tab-strip)`, `.shell-phone:has(.tab-strip[data-back])`) that set
   `--tab-shade-fade` / `--tab-shade-nav` with:
   ```css
   /*
    * The scroll edge (decision 244, replacing the blur of decisions 132, 133 and 205): a short
    * fade of the page's own colour where content meets the bottom of the screen, reaching
    * halfway up the bar's row, or halfway up the message pill while it rests above the bar. The
    * bar, the strip and the pill carry their own glass, so text between them stays readable.
    */
   .shell-phone {
     --tab-shade-height: calc(
       env(safe-area-inset-bottom) + var(--tab-bar-gap) + var(--tab-bar-size) / 2
     );
   }

   .shell-phone:has(.composer) {
     --tab-shade-height: calc(
       env(safe-area-inset-bottom) + 2 * var(--tab-bar-gap) + var(--tab-bar-size) +
         var(--composer-height) / 2
     );
   }

   /* Stepped back, the pill sits in the bar's row, so the fade drops back to that row. */
   .shell-phone:has(.composer):has(.tab-bar[data-back]) {
     --tab-shade-height: calc(
       env(safe-area-inset-bottom) + var(--tab-bar-gap) + var(--tab-bar-size) / 2
     );
   }
   ```
2. Replace the `.tab-shade` rule with:
   ```css
   .tab-shade {
     position: fixed;
     left: 0;
     right: 0;
     bottom: 0;
     z-index: 39;
     height: var(--tab-shade-height);
     background: linear-gradient(
       to bottom,
       transparent,
       color-mix(in srgb, var(--bg) 85%, transparent)
     );
     pointer-events: none;
     transition: height var(--tab-glide);
   }
   ```
3. Keep the reduced-motion block for `.tab-shade` as it is. In the reduced-transparency block,
   replace the `.tab-shade` rule's body with
   `background: linear-gradient(to bottom, transparent, var(--bg));` (keep the `.tab-bar,
   .tab-strip` rule in that block unchanged).

## Do not
Change any other rule or file. Keep two-space indent. Run no formatter (no Node in the
sandbox); Claude runs prettier in review.

## Done when
Every command under `checks` passes.
