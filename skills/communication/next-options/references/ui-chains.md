# UI chains

A chain applies while the session builds or polishes UI with its skills; a /design-prototype run that answers a state-model or spec question follows the other handoffs. Start a chain later when the user already has an earlier stage's answer, such as at /animate when they know what the UI should look like. /animate and /animation-performance sit in two chains; the chain the session started in decides what follows them.

New UI, one piece at a time:

1. /design-prototype: a few variants of the piece, for the user to pick one.
2. /animate: the picked variant.
3. /break-ui: worst-case data and its report. When it finds breaks, the next `a` applies the fixes the user picks; a clean report moves on.
4. /review-animations: the branch's motion, once break-ui's fixes are settled; a blocking verdict sends it back for fixes and a rerun.
5. /learn-taste: the session's corrections, as rules the user approves.

Fixing an existing app's motion:

1. /remove-animations: motion the app doesn't need.
2. /improve-animations: plans for the motion that stays, then `/improve-animations execute <plan>` for each plan the user picks. Execute builds and reviews each plan in a separate worktree, so bring each approved diff into this checkout; the stage ends once each picked plan is in or declined.
3. /find-animation-opportunities: proposals where motion would help.
4. /animate: the proposals the user accepts.
5. /animation-performance: the changed motion, for dropped frames.

Mobile:

1. /pick-ui-library: the library for the component, such as a drawer.
2. /gestures: the drag, swipe, or sheet behavior on that library.
3. /mobile-native: what makes the page feel like a website on a phone.
4. /animation-performance: the gesture and motion, for dropped frames.

A chain's last stage hands back to the other handoffs: code no /review-loop or /thermos pass has seen still goes through that line before it ships.
