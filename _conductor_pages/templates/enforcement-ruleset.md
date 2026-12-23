---
layout: guide
excerpt_separator: ""
title: "Ruleset template"
description: "Makes the gate required on the default branch: no direct pushes, no force-push, one approving review by someone other than the last pusher, threads resolved, and the gate's checks green. Applying it is the owner's action, or needs their scoped authority; it changes who can merge."
permalink: /conductor/templates/enforcement-ruleset.html
kind: template
file: "templates/enforcement-ruleset.md"
source_url: /.well-known/agent-skills/conductor/templates/enforcement-ruleset.md
toc: []
---
{% raw %}Makes the gate required on the default branch: no direct pushes, no force-push, one approving
review by someone other than the last pusher, threads resolved, and the gate's checks green
(`../guidance/enforcement.md §Phase 1: build the enforcement repository`). Applying it is the
owner's action, or needs their scoped authority; it changes who can merge.

- **Check names.** A reusable workflow reports as `<caller job> / <called job>`, nested calls add
  a level. Copy the names from the repository's first green run; a required check that never
  reports blocks every merge, and one misspelt is never required.
- **Bypass.** `actor_id 5` is the repository admin role, allowed to bypass only through a pull
  request. Remove it once the gate has run clean for a month.
- **Apply per repository:**
  `gh api -X POST repos/<owner>/<repo>/rulesets --input main-gate.json`.
  Personal accounts have no organisation rulesets; apply to each repository in `repos.json`.
- **Verify:** push a commit directly to `main` and confirm it is rejected; open a pull request
  with a planted lint error and confirm merge is blocked.

### `rulesets/main-gate.json`

```json
{
  "name": "main-requires-gate",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "bypass_actors": [
    { "actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request" }
  ],
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    { "type": "pull_request", "parameters": {
        "required_approving_review_count": 1,
        "dismiss_stale_reviews_on_push": true,
        "require_code_owner_review": false,
        "require_last_push_approval": true,
        "required_review_thread_resolution": true } },
    { "type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": true,
        "required_status_checks": [
          { "context": "gate / secrets / gitleaks" },
          { "context": "gate / verify" },
          { "context": "gate / self-check / no-silent-exits" }
        ] } }
  ]
}
```
{% endraw %}
