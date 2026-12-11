---
id: ui2-composer-float
kind: fix
priority: 2
max_attempts: 2
depends_on: [ui1-keyboard-watch]
allowed_paths:
  - src/control_center/web/src/components/components.css
checks:
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/components/components.css').read_text(); [s.index(n) for n in ('.shell-phone:has(.tab-bar[data-back]) .composer',':root[data-keyboard] .shell-phone .composer','var(--keyboard-inset, 0px)','.shell-phone .composer:focus-within','--composer-height: 52px')]; assert '.shell-phone:has(.composer) .tab-shade' not in s; blk=s[s.index('.shell-phone .composer {'):s.index('@keyframes composer-in')]; assert 'border-top' not in blk and '78%' not in blk; assert '57px' not in s; assert s.index(':root[data-keyboard] .shell-phone .composer') > s.index('.shell-phone:has(.tab-bar[data-back]) .composer'); s.index('.composer .field {\n  border-radius'); s.index(':root[data-keyboard] .shell-phone .messages-end')"
  - python -c "import pathlib as p; s=p.Path('src/control_center/web/src/components/components.css').read_text(); assert s.count('{') == s.count('}')"
---
# Float the phone's message box as one pill, and put it on the keyboard

## Goal
On a phone the Chat message box is a full-width band with a rule line, parked 72 px up, so with
the keyboard up it floats far above it, and when the bar steps back to one circle the messages
show through underneath it (Danny's screenshots, 2026-12-10). Make it a floating pill in the
same glass as the bottom bar (decision 205), the way Claude's and Apple's apps draw the field:
one rounded shape with the send arrow inside. It rests one gap above the bar; when the bar steps
back it glides down into the bar's row between the current tab and Wayfinder (as the status
strip already does, and as iOS 26 moves a tab bar's accessory); with the keyboard up (`<html
data-keyboard>`, from task ui1) it sits right on the keyboard and the bar is gone. Task ui3
(the new scroll edge) must land with this one before any release.

Read only lines 860-940 of `src/control_center/web/src/components/components.css`
(`sed -n 860,940p`). Do not read other files. All work is CSS in that one file.

## Do
Replace the block from the comment that starts `Fixed to the screen, not sticky` down to and
including the `.shell-phone:has(.composer) .tab-shade { display: none; }` rule, then, after the
unchanged `.composer .field` and `.composer .send` rules, add step 7's and step 8's rules, so the
file has these rules in this order (keep the existing reduced-motion and reduced-transparency
blocks, updated as said below):

1. Comment, then `.shell-phone .composer`:
   ```css
   /*
    * The message box floats as one pill in the bar's glass (decision 238), one gap above the
    * bar's row. Fixed to the screen, not sticky: a sticky box anchors to its scroller, and where
    * the page scrolls inside a frame (the preview) that bottom edge is not the bar's.
    */
   .shell-phone .composer {
     position: fixed;
     left: calc(var(--space-4) + env(safe-area-inset-left));
     right: calc(var(--space-4) + env(safe-area-inset-right));
     bottom: calc(
       var(--tab-bar-gap) + var(--tab-bar-size) + var(--tab-bar-gap) + env(safe-area-inset-bottom)
     );
     z-index: 40;
     box-sizing: border-box;
     height: var(--composer-height);
     margin: 0;
     padding: 4px 4px 4px var(--space-4);
     gap: var(--space-2);
     border: 1px solid var(--line-strong);
     border-radius: 999px;
     background: color-mix(in srgb, var(--bg) 82%, transparent);
     backdrop-filter: blur(20px) saturate(1.4);
     -webkit-backdrop-filter: blur(20px) saturate(1.4);
     animation: composer-in 240ms ease-out;
     transition:
       left var(--tab-glide),
       right var(--tab-glide),
       bottom var(--tab-glide),
       height var(--tab-glide);
   }
   ```
2. Keep `@keyframes composer-in` as it is. In the reduced-motion block set both
   `animation: none;` and `transition: none;` on `.shell-phone .composer`.
3. The field inside the pill has no box of its own; the pill shows focus:
   ```css
   .shell-phone .composer .field {
     height: 100%;
     min-height: 0;
     padding: 0;
     border: 0;
     background: transparent;
     outline: none;
   }

   .shell-phone .composer:focus-within {
     outline: 2px solid var(--accent-text);
     outline-offset: -1px;
   }
   ```
4. Stepped back, the pill glides into the bar's row:
   ```css
   /* When the bar steps back the pill glides into its row, between the current tab and
      Wayfinder, as the status strip does, so no message shows beneath it. */
   .shell-phone:has(.tab-bar[data-back]) .composer {
     left: calc(var(--space-4) + var(--tab-bar-size) + var(--tab-bar-gap) + env(safe-area-inset-left));
     right: calc(var(--space-4) + var(--fab-size) + var(--tab-bar-gap) + env(safe-area-inset-right));
     bottom: calc(var(--tab-bar-gap) + env(safe-area-inset-bottom));
     height: var(--tab-bar-size);
   }
   ```
5. The height variable and the page's end. Keep the page's padding the same whether or not the
   bar steps back (a padding that changed with it would move the page's end and could flip the
   bar back and forth):
   ```css
   .shell-phone {
     --composer-height: 52px;
   }

   /* The page ends clear of the pill and the bar's row. */
   .shell-phone:has(.composer) .content {
     padding-bottom: calc(
       var(--tab-bar-height) + var(--composer-height) + var(--tab-bar-gap) + var(--space-3) +
         env(safe-area-inset-bottom)
     );
   }
   ```
   Delete the old `.shell-phone:has(.composer) .tab-shade { display: none; }` rule and its
   comment (task ui3 draws the shade under the pill instead).
6. In the reduced-transparency block, keep `.shell-phone .composer` with
   `background: var(--bg)` and no backdrop filter.
7. Keep `.composer .field { border-radius: 999px; }` and the `.composer .send` rule exactly as
   they are (they also style the wide-screen box), then add, last in this group:
   ```css
   .shell-phone .composer .send {
     width: 42px;
     height: 42px;
   }
   ```
8. Immediately after the new `.shell-phone .composer .send` rule (before `.messages-end`), the
   keyboard rules:
   ```css
   /*
    * With the keyboard up (decision 238) the bar, the strip, the shade and Wayfinder step out
    * of the way, as a tab bar sits under the keyboard in a phone app, and the pill rests one
    * small gap above the keyboard. The page ends just above the pill.
    */
   :root[data-keyboard] .shell-phone .tab-bar,
   :root[data-keyboard] .shell-phone .tab-strip,
   :root[data-keyboard] .shell-phone .tab-shade,
   :root[data-keyboard] .shell-phone .wayfinder-fab {
     display: none;
   }

   :root[data-keyboard] .shell-phone .composer {
     left: calc(var(--space-3) + env(safe-area-inset-left));
     right: calc(var(--space-3) + env(safe-area-inset-right));
     bottom: calc(var(--keyboard-inset, 0px) + var(--space-2));
     height: var(--composer-height);
     transition: none;
   }

   :root[data-keyboard] .shell-phone .content {
     padding-bottom: calc(var(--keyboard-inset, 0px) + var(--space-6));
   }

   :root[data-keyboard] .shell-phone:has(.composer) .content {
     padding-bottom: calc(
       var(--keyboard-inset, 0px) + var(--composer-height) + var(--space-2) + var(--space-4)
     );
   }

   :root[data-keyboard] .shell-phone .messages-end {
     scroll-margin-bottom: calc(var(--keyboard-inset, 0px) + var(--composer-height) + var(--space-4));
   }
   ```

## Do not
Change any rule outside lines 860-940 or any other file. Keep two-space indent. Run no
formatter (the sandbox has no Node); Claude runs prettier in review.

## Done when
Every command under `checks` passes.
