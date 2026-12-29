# Cutaway Lab / ConceptCast Studio Design Direction

Dial: `ENERGY 2 / RHYTHM 2 / MOTION 1` (app UI) · `Kinetic-Sharp` (animated explainer videos)

## Visual Language
- **Identity**: Editorial studio tool built to match the rendered explainer videos (`Slate & Amber` dark mode default `#11161D` / `#E8A23A`, `Warm Paper` light mode `#F5F1E8` / `#B84926`).
- **Palette cap**: Neutral slate base + amber studio accent + teal strictly for figure-type labels and connectivity state; WCAG AA verified green (`#1D7247`, 5.92:1) and red (`#B42E25`, 6.25:1) strictly for Approve and Reject actions.
- **Typography**: System Segoe UI sans-serif for crisp cross-platform readability on Windows and Android without render-blocking web fonts; Consolas monospace only for equations and LAN URLs.
- **Geometry & Icons**: Sharp `8px` control radius (`12px` panels), crisp geometric square-cap SVG navigation icons matching the diagram language of the generated videos.
- **Navigation Reflow**: 4-tab thumb-reachable bottom bar on phones (`< 980px`), 236px persistent side rail on desktop (`>= 980px`).

## Video Motion Language Spec (`iart-ai/motion-skills`)
Implemented centrally in [motion_curves.py](file:///d:/YT/backend/motion_curves.py):

| Property | Locked Rule |
|---|---|
| Tone Cell | `Kinetic-Sharp` (crisp launch, silky deceleration settle, purposeful snap) |
| Enter curve | `cubic-bezier(0.16, 1, 0.3, 1)` (`ease_enter`) |
| Exit curve | `cubic-bezier(0.7, 0, 0.84, 0)` (`ease_exit`) |
| Move curve | `cubic-bezier(0.65, 0, 0.35, 1)` (`ease_move`) |
| Pop / overshoot | `cubic-bezier(0.34, 1.56, 0.64, 1)` (`ease_pop`) for callout dots & node pops |
| Film framing | Minimal chrome on `cutaway_*` / `animated_*` scenes (no step counters competing with subject) |
| Follow-through | Callout leader lines draw on staggered with delayed settle after primary motion |
| Captions | `<= 2` lines, `WordBoundary` non-overlapping cues synced directly to narration |
| Verification | Contact sheet across all beats (`scripts/build_contact_sheet.py`) before publish |
