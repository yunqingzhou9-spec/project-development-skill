# Frontend quality gate

Apply to new or changed visible UI. Keep the existing requirements-clarification phase before development. Confirm major visual replacement with a reviewable proposal or preview; routine, reversible repairs inside the user's authorized scope need no additional permission.

## Design default routing

For every task with new or changed visible UI, read the complete [Pure Minimal 2.0](pure-minimal-2.0.md) at requirements intake and carry its applicable criteria into the proposal and verification. It supplies the user's default design direction, including monochrome tokens, flat lists, states, platform adaptation and restrained glass. Explicit current requirements and confirmed project identity take precedence; document exceptions. Pure backend/headless work skips this reference and this UI gate. This routing does not replace requirements clarification, scenario coverage or confirmation before development.

## Required sequence

1. **Design proposal.** Locate the actual project and target platform, inspect current code, product/design records and a runnable baseline. Identify the primary task, information architecture, visual hierarchy and states. Reuse the established identity unless redesign is requested. Record typography, spacing, semantic colors, components, responsive rules and platform-specific interactions in the existing design system (or a concise DESIGN.md). Separate confirmed requirements, defaults and unresolved decisions.
2. **Visual review before implementation.** Review the baseline/proposal against real content: hierarchy, typography/spacing, contrast, component consistency, platform conventions, pointer/touch targets, focus, loading/empty/error/disabled states, long content, responsiveness, feedback and accessibility. Prioritize concrete defects by user impact. Major style/navigation replacement requires the user's confirmation of the concrete direction before implementation. Do not ask again for already authorized safe repairs.
3. **Implementation.** Use existing tokens and components. Preserve data behavior, shortcuts, selection, scroll and focus unless the approved scope changes them. Test only generated fixtures or explicitly authorized disposable data; never use live user data for destructive tests. Coordinate writes and preserve unrelated work.
4. **Rendered screenshot review.** Run the actual candidate and capture the affected routes/states at the supported sizes, including the smallest supported window. Inspect the images yourself for clipping, overlaps, unreadable labels, path wrapping, crowded controls and incorrect emphasis. Compare against the same baseline, viewport and fixture; save before/after images and candidate identity. A screenshot taken but not inspected is not visual review. A mockup does not verify production rendering.
5. **Interaction and boundary tests.** Exercise the primary user flow and relevant failure/recovery paths. Include keyboard/focus return, escape/cancel, repeat/rapid action, selection/filter persistence, long filenames/paths, empty/no-result, loading/error, reduced motion and text scaling where relevant. Verify native-specific behaviors on that platform or explicitly mark them unverified. Desktop web targets and native touch targets use their own units and requirements; do not mechanically impose mobile spacing on a desktop tool.
6. **Repair and regression.** Fix observed defects, render again, inspect the new captures, and rerun the affected interactions. Keep unresolved failures visible. Required checks cannot be silently skipped or converted to N/A. Deliver code/diff, design direction, prioritized findings, screenshot links, test observations and precise limitations. No claim of UI completion based only on code, build success, skill installation, a detector score or an uninspected screenshot.

## Select and prove skill use

Check actual skill paths, SKILL.md, referenced assets/scripts and invocation policy. Record missing files or failed commands; do not assume an advertised skill installed successfully. Inspect first-use bootstrap behavior before execution. Use task-fit capabilities; a fixed stack of all design skills is not required.

- **Impeccable:** general interface direction, critique/audit, layout and hardening. Run its installed context loader when applicable, load relevant references and inspect the rendered result. Detector results are mechanical evidence, not a substitute for visual judgment.
- **UI UX Pro Max:** focused retrieval of interaction, accessibility, typography and platform rules. Run the available local search for the actual concern and stack; evaluate its output against product context. Avoid applying generic category palettes or mobile metrics blindly.
- **Apple Design:** appropriate platform feedback, direct manipulation, interruptibility, focus and reduced motion. It is guidance, not a runtime renderer or proof of native compliance; translucent styling alone does not satisfy it.

Record actual actions/results and evidence in the existing task, not just skill names. When no suitable skill/tool is available, perform a proportionate manual review and disclose that limitation.

## Evidence / completion

Each finding needs severity, affected screen/state, reproduction, expected behavior, evidence and disposition. Each applicable acceptance criterion needs a candidate-bound observation. Keep screenshots and test records private if they show local paths or user content. Use deterministic fixtures for repeatable comparisons. Report self-checks as self-checks; do not claim independent or native verification without actual evidence. If the app cannot run, investigate the concrete blocker and deliver a clearly incomplete candidate with the missing check, never a falsely verified UI.
