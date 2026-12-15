---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

# Implement

1. Read the requested spec or tickets. Fetch a referenced ticket (and its spec, if any) from the issue tracker and state its title before starting. State the accepted scope and test seams. If a reference is ambiguous, ask. Resolve the project's shared artifacts through /domain-modeling; consume them without reopening settled decisions. Invoke /principles for implementation before code changes. Complete when the work, applicable design constraints, and its done predicate are grounded in the existing source of truth.
2. Implement vertical slices through /tdd where a useful test path exists. Reuse agreed seams and repository checks; run typechecking and single test files regularly. Use /swarm only for useful bounded delegation, with isolated writers and one coordinator for canonical docs; explicitly pass /principles and the resolved applicable owners to writers. Recheck selection when the work reveals a new branch. Complete each slice when its observed behavior satisfies its acceptance criteria and applicable rules.
3. Reconcile accepted domain changes through /domain-modeling and inspect the full diff. Recheck /principles for verification, run the full test suite once and run other relevant checks. When authorized, commit the scoped result to the current branch. Complete when the implementation, docs, and acceptance evidence agree or a gap is explicit.
4. Invoke /review-loop to review all commits made in this session for the accepted work, or the scoped working changes when committing is outside the grant. Reuse valid review evidence supplied by the caller. Resolve actionable findings and commit any fixes on top when authorized. Refresh affected review coverage and checks when a fix changes the artifact. Complete when the findings and evidence cover the delivered revision.
5. Prepare a draft PR when requested or part of the existing grant. Invoke /pr for its description. Keep tracker closure tied to the project's actual completion boundary. Complete when the result is reviewable and delivery state is truthful.
