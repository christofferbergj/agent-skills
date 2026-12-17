### Prototype

**You own the design decision, not the code. The prototype is a throwaway instrument. The real build follows Feature.**

The one playbook where the Laziness Protocol's "smallest change" and the verification bar invert. Speed over polish, code quality does not matter, no planning. The rigor is in picking the right design cheaply. Propose variations the user didn't ask for, throw an approach away and try another.

1. Scope the decision the prototype exists to make: which layout, which interaction, which density, or for an empirical fork which behavior, timing, or approach. No decision means no prototype. Route to Feature.
2. Gather references for open decisions. Skip settled ones.
   - When examples from other products could change a UI decision, invoke /ui-research unless you already have findings that answer the question. Continue the current playbook with the recommendation.
   - For an open visual direction, use the references you have and search for missing prior art. Summarize a moodboard of themes, palettes, and layouts. Let the user pick directions before building.
3. Pick the instrument. One web UI piece, whether its layout, density, look, motion, or interaction model is the question → /prototype through its "Verify and hand off" phase, which replaces steps 3 to 5 and keeps its own craft bar. A page's layout or hierarchy, a flow across screens, or a state model → /design-prototype, which replaces steps 3 and 4. Otherwise build throwaway in an isolated scratch dir, separate from production source. For a visual decision, vanilla HTML/CSS/JS or the lightest stack that renders the idea, CDN deps, a dev server with hot reload. For a behavioral or timing decision, the smallest script that exercises the question. No production framework, no tests, no abstractions.
4. When comparing alternatives, build them behind one switcher (buttons or a keypress), each variant labeled. This is /principle-exhaust-the-design-space made cheap.
5. Verify on the matching surface. For a visual decision, screenshot each variant via the repository's verification skill or an available control tool and drive the interaction. For a behavioral or timing decision, observe the thing you are deciding by logging the timing, printing the output, or watching the render. The observation is the test here, not an assertion.
6. Present alternatives, tradeoffs, and a recommendation. The output is the decision plus the throwaway artifact, not shippable code. Hand the chosen direction to **Feature** (or /architect for the shape) for the real build. After /prototype, put the recommendation below its unranked table. Once the user picks, copy the picked variant to a scratch path named in Feature's brief; Feature runs /prototype's "Promote on selection" phase from that copy, and once the winner lands, you apply /prototype's "Clean up after the choice" rule to the checkout that holds the surface.

**Reply:** the variants explored, the evidence (screenshots for a visual decision, the observed output or timing for a behavioral one), tradeoffs, your recommendation, and the picker URL or scratch path. Say plainly that the prototype is throwaway.
