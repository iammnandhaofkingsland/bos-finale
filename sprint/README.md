# Sprint kits for the finale

Two small features, each built and tested on 12 December against the tag `pre-finale`, then taken out again so the
main code stays exactly as rehearsed. Build them by hand in the sprint (the guide, Chapter 13, walks through every
line), or apply one in a minute if time is short.

| Kit | What it adds | Files | Lines | Tests |
|---|---|---|---|---|
| `A_client_update.patch` | "Patil ko Whitefield ka update bhejo": a progress message for the client, in her language, one tap to WhatsApp | 6 | +63 | 1 |
| `B_dispatch_plan.patch` | "kal kya bhejna hai": tomorrow's dispatch, site by site, from the run-out forecast | 5 | +44 | 1 |
| `B_dispatch_plan_after_A.patch` | B, for when A is already in | 5 | +44 | 1 |

Apply (from the repository root, after `git tag finale-start`):

    git apply --check sprint/A_client_update.patch && git apply sprint/A_client_update.patch
    cd backend && python3 -m pytest -q          # expect 541 passed
    git commit -am "Client update on WhatsApp"

Then B: `sprint/B_dispatch_plan_after_A.patch` if A is in, otherwise `sprint/B_dispatch_plan.patch`. Expect 542.
Undo a kit that is not committed: `git checkout -- .`
