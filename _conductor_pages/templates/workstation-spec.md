---
layout: guide
excerpt_separator: ""
title: "Task spec template"
description: "The spec a task must carry before the spec stage, at .lair/tasks/<task id>/spec.json in the project folder. Every criterion names one evidence type that its class's adapter accepts."
permalink: /conductor/templates/workstation-spec.html
kind: template
file: "templates/workstation-spec.md"
source_url: /.well-known/agent-skills/conductor/templates/workstation-spec.md
toc: []
---
{% raw %}The spec a task must carry before the spec stage (`../guidance/workstation.md §Stages`), at
`.lair/tasks/<task id>/spec.json` in the project folder. Every criterion names one evidence type
that its class's adapter accepts (`../guidance/workstation.md §Evidence types`).

```json
{
  "class": "physical",
  "tier": "standard",
  "goal": "One sentence the people it is for would recognise.",
  "acceptance": [
    {"id": "level", "evidence": "measurement", "quantity": "tilt along the shelf", "unit": "mm/m",
     "target": 0, "tolerance": 1, "reader_role": "inspector"},
    {"id": "photo", "evidence": "file", "required_metadata": ["taken_at", "location"]},
    {"id": "approved", "evidence": "document", "approver_role": "client"},
    {"id": "booking", "evidence": "record", "system": "booking export",
     "fetch": {"kind": "http", "url": "https://bookings.example/api/{ref}"},
     "ref_patterns": {"ref": "^W-[0-9]{1,6}$"}, "expect": "confirmed"},
    {"id": "fixings", "evidence": "attestation", "role": "inspector",
     "statement": "All fixings are in studs, checked before loading",
     "why_not_deterministic": "fixings are hidden once mounted"},
    {"id": "tests", "evidence": "command", "command": "python -m pytest tests/test_feature.py -q"}
  ]
}
```

- **class**: software, physical, service or hybrid. In a hybrid spec every criterion also has
  `"class"`.
- **tier**: basic or standard (one independent sign-off), full (two, one human). It may not be below
  the tier the owner registered in the queue or the roster policy's `min_tier` for the class. At
  the tiers in `spec_approval_tiers` (default standard and full) a roster `spec-approver` who is not
  the doer signs the spec (`lair payload --kind spec`, `lair approve --kind spec`) before prepare.
- **software** specs also carry `scope.paths` (the files the task may change) and `tests` (the
  files CI copies onto the merge base to see each command fail there).
- **measurement**: `independent_reading` defaults to true: the reading is signed by a verifier
  holding `reader_role`. Set it false only where the doer's own reading is acceptable, such as a
  head count, and say so in the goal.
- **record**: `fetch` names a fetcher, `http` (https only) or `gh` (`gh api` path); a shell command
  is refused. Every `{placeholder}` needs a regex in `ref_patterns`; the submitted value must match
  it and is URL-quoted.
- **measurement** tolerances are checked as a guard band: the reading must lie within the tolerance
  less the instrument's uncertainty from the roster, and the instrument needs a certificate.
- **attestation** is the last resort: `why_not_deterministic` is required.
- **Error paths and failure states** get their own criteria (`../guidance/software.md §Error paths`,
  `../guidance/physical.md §Safety states and irreversible actions`).

Worked examples, one per class, are in the workstation tool's examples folder and run end to end
in its tests.
{% endraw %}
