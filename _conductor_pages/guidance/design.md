---
layout: guide
excerpt_separator: ""
title: "Design: what people and agents see, hear and operate"
description: "Load whenever the output has anything people or agents meet: screens, a command line, an API, notifications, a voice, a device's controls, lights and sounds, packaging, manuals, signage, a venue's flow."
permalink: /conductor/guidance/design.html
kind: guidance
file: "guidance/design.md"
source_url: /.well-known/agent-skills/conductor/guidance/design.md
toc: [{"id": "what-design-covers", "title": "What design covers"}, {"id": "standards-to-apply", "title": "Standards to apply"}, {"id": "people-and-their-situation", "title": "People and their situation"}, {"id": "flows-states-and-words", "title": "Flows, states and words"}, {"id": "information-hierarchy-and-progressive-disclosure", "title": "Information hierarchy and progressive disclosure"}, {"id": "threads-to-the-architecture", "title": "Threads to the architecture"}, {"id": "every-operator", "title": "Every operator"}, {"id": "one-system-of-look-and-behaviour", "title": "One system of look and behaviour"}, {"id": "accessible-and-inclusive", "title": "Accessible and inclusive"}, {"id": "taste-and-evidence", "title": "Taste and evidence"}, {"id": "testing-with-people", "title": "Testing with people"}, {"id": "seeing-the-design", "title": "Seeing the design"}]
---
{% raw %}Load whenever the output has anything people or agents meet: screens, a command line, an API,
notifications, a voice, a device's controls, lights and sounds, packaging, manuals, signage, a
venue's flow. Design is deciding; every screen, word and control is decided on purpose, with a
reason, or by default, by accident.

Asked to design, an agent picks a component library, a template and a colour, and lays out a
screen for each feature. It looks designed. Nobody decided what the person meets first, what they
are trying to do, or what happens when it goes wrong.

## What design covers {#what-design-covers}

- **Who uses it, where, on what, with which abilities,** from evidence.
- **Every supported journey as a flow,** with every state of every step and every word designed,
  before breadth is built.
- **One system of look, feel and behaviour,** kept in the source as the only source.
- **Every action operable by a person, an agent or automation,** with the same meaning and limits.
- **Every design decision recorded** with its reason and evidence (`decisions.md`).
- **Each journey tested with people,** or with stand-ins labelled as such, and measured.
- **The design record** (where the project keeps documents): the people and their situations
  with the evidence, the principles for this product, the operators and each action's level of
  automation, and the surfaces nobody has looked at yet.

Gate for a critical journey: a flow with every state and word designed, operable by a person and
an agent with the same limits, threaded to the architecture with no empty cell, and tested with
people, or labelled stand-ins, until its target holds.

## Standards to apply {#standards-to-apply}

Name the standard when making a conformity claim, with its edition; follow these rules either way,
because a citation is not an instruction.

- **Refresh live primary sources on every project (newer official editions supersede).** Before
  you design, build, or review a user interface, fetch current live open standards and design
  system docs (W3C WCAG, WAI-ARIA APG, W3C DTCG, Material Design 3, Core Web Vitals) when network
  access and confidentiality allow (`confidentiality.md §Using the internet without revealing the
  work`). For paywalled ISO baselines (`ISO 9241-210`, `ISO 9241-110`), verify current edition and
  status metadata rather than attempting to fetch full paywalled text. Named versions below are
  minimum reference baselines; whenever a newer official recommendation is published, follow the
  newer live edition and record its URL, edition, and check date in the project record. Never rely
  silently on stale rules copied from older builds. If offline or restricted
  (`confidentiality.md §Working offline`), use a pinned local copy and mark live currency
  `not verified`.
- **Human-centred design and ergonomics (ISO 9241-210 and ISO 9241-110; NN/g 10 Usability
  Heuristics).** Design around real tasks, visible system status, conformity with expectations,
  error prevention, clear recovery, and recognition over recall.
- **Accessibility and widget contracts (W3C WCAG AA minimum, `https://www.w3.org/TR/WCAG/` — `2.2`
  baseline or newer current edition; W3C WAI-ARIA APG, `https://www.w3.org/WAI/ARIA/apg/`).**
  Enforce native HTML semantics first ("No ARIA is better than Bad ARIA"). Match APG roles,
  states, and keyboard contracts for custom widgets (dialogs, tabs, menus, comboboxes). Enforce
  WCAG 2.2+ criteria that agents often miss: Focus Not Obscured (`2.4.11`), visible Focus
  Appearance (`>= 2 CSS px` perimeter and `>= 3:1` contrast), Target Size (`2.5.8` `24x24 CSS px`
  hard floor; `2.5.5` `44x44 CSS px` target on primary touch controls), single-pointer alternatives
  to Dragging Movements (`2.5.7`), Redundant Entry (`3.3.7`), Consistent Help (`3.2.6`), and
  Accessible Authentication (`3.3.8`, allowing paste and password managers).
- **Design tokens and UI architecture (W3C DTCG Format Module, `https://www.designtokens.org/tr/`
  — `v2025.10` baseline or newer stable edition; proven systems such as Material Design 3
  `https://m3.material.io/`, GOV.UK Design System, or USWDS).** Store tokens in one
  machine-checkable source using DTCG syntax (`$value`, `$type`, `$description`, `{alias}`
  references) and map them across three tiers (reference -> semantic system roles -> component
  tokens). Use tonal surface containers and paired foreground/background contrast roles across
  light, dark, and high-contrast themes. Prefer proven accessible component and form patterns (such
  as Material Design 3 for interactive apps, or GOV.UK/USWDS patterns for forms and error
  summaries) over custom primitives (`decisions.md §Proven tools first`).
- **Perceived performance and stability (Core Web Vitals, `https://web.dev/articles/vitals`).**
  Acknowledge direct user actions visually within `100ms` (immediate feedback), and meet 75th-
  percentile Core Web Vitals budgets on target hardware (`LCP <= 2.5s`, `INP <= 200ms`,
  `CLS <= 0.1`) so slow paint, laggy input, and layout shifts do not cause user error.
- **Automated checks are a floor, not proof.** Automated scanners (such as `axe-core`) and
  rendered DOM/contrast scripts catch roughly 30% to 50% of accessibility defects. Pair them with
  keyboard walkthroughs, rendered checks at `320px`, `768px`, and `1440px` in light and dark modes,
  and testing with real or fresh-context participants (`§Testing with people`).

## People and their situation {#people-and-their-situation}

- **Take the product and its people from the objective and records;** with none, write the
  smallest this design needs: the objective, the people, the critical journeys.
- **For each kind of person (and each kind of agent) that uses it:** what they are trying to get
  done, how often, where, on what device or machine, with what abilities, languages and
  constraints, and what they use today. Each point names its source (a conversation, the support
  queue, logs, observation, the owner's experience stated as such). Where there is no evidence,
  write the assumption and the cheapest way to check it.
- **Include the person who is new, the one in a hurry, the one on the oldest supported device, and
  the one using a screen reader, a switch or a keyboard.** Design for the person with the least
  time, the smallest screen, the least experience and the least ability to see, hear or hold;
  what works for them works for everyone. Designing for a large screen, a fast machine, good
  eyesight, a steady hand, English and full knowledge of the product is the default failure.
- **Read every surface people or agents already meet,** every style source (stylesheets, themes,
  component libraries, stray values), and where people already got stuck (support messages,
  reviews, recordings, logs).

## Flows, states and words {#flows-states-and-words}

- **Design each supported journey as one flow** from the moment the person arrives to the moment
  the job is done: each step, the decision they make there, and what they see or hear.
- Reuse shared flows rather than duplicate them. Mark critical journeys and apply their stronger
  acceptance and user-testing gates; verify others to the depth their risk and intended use need.
  "Not critical" does not mean omitted. For finite or creative delivery use the actual recipient
  or operator's path, not an invented website journey.
- **The flow is the shortest one that does the job:** count its steps and justify each. Where a
  step asks for something, name what it is used for; a field nothing uses is removed. "Designed
  by default" puts nine fields before anything worth signing up for, and orders the flow by
  build order.
- **Design every state of every step:** empty, loading, partial, error, offline, slow, disabled,
  success, and the first time.
- **Write every word as part of the design:** every label, button, message and piece of help.
  Every error says what happened and what to do next, in the person's words, not the exception's
  ("That time was just taken. Here are the nearest free times.", not "Error 409: CONFLICT").
- **For a device, the same in other materials:** the button where the thumb is; one meaning per
  light; the reset explained on the device, not only in a manual nobody keeps.

## Information hierarchy and progressive disclosure {#information-hierarchy-and-progressive-disclosure}

Apply this to every surface, including customer pages, administration, developer documentation,
reports, command help, messages and handover records. Start from its audience and task, not the
amount of implementation or evidence the builder has accumulated.

- **Lead with the task, current verified state and next useful action.** A new reader can tell
  what this is for, what is true now and what they can do next. Loading, partial, stale or unknown
  evidence is labelled as such; an old success is not presented as a current verified result.
- **Give the immediate decision one clear primary action.** Related actions are subordinate;
  another sale, duplicate navigation or an unrelated promotion does not compete inside the
  result the person came to use. Group information by that decision, not one card per feature.
- **Keep material facts visible before commitment.** Price and its basis, duration, consent,
  cancellation/refund limits, destructive effects, outstanding financial liabilities and any
  condition that changes the decision are not hidden to make the page look simpler. Give their
  importance appropriate emphasis without burying the task in repeated warnings.
- **State the consequence once, in the fewest accurate words.** A concise material limit
  belongs beside the decision it affects; its rationale, illustrative cases and full policy
  belong in one authoritative terms or help view, linked before commitment. For example,
  "Non-refundable" with a terms link can replace repeated change-of-mind explanations when
  that summary is accurate. Keep any qualification needed to prevent a misleading decision
  in the summary; progressive detail must not contradict it. A person facing an actual
  cancellation, failure or refund gets the relevant explanation and recovery action there.
- **Disclose secondary detail progressively.** Put diagnostics, supporting calculations,
  history and infrequent controls behind clear headings, labelled details or a linked view.
  Keep the current result and action usable without opening them. Opening details preserves
  context, values, focus and a route back; it does not discard the work in progress.
- **Write for the audience of this surface.** Customer copy explains the offer and its
  consequences. Release plans, staging configuration, internal identifiers and developer
  procedures belong in the appropriate operator or developer surface. When a test involves no
  real money or another material limitation, disclose that plainly where the decision is made.
  Operator and developer pages still lead with their own task and current state, not a raw dump.
- **Every visible block earns its default position.** Explain what decision or action it
  supports now; remove needless repetition or move supporting detail. Minimal means the job is
  clear and complete, not that essential evidence, consequences or recovery controls disappear.

Gate: an independent reader, given the audience's goal but no click instructions, can identify
the current state, next action and material consequences from the default view, then find and use
the needed detail. Inspect the actual default, loading, partial, error and recovery states as
well as open details. Record the surface, audience, version, observer and outcome in the existing
design or acceptance record. A screenshot of one successful state does not meet this gate.

## Threads to the architecture {#threads-to-the-architecture}

- **The design and the build are one design seen from three sides:** the flow, the architecture
  and the data. A gap between them is a defect in all three.
- **Every state in the design has a component and data that can produce it; every promise the
  design makes (undo, live status, sync, offline) has the data model and the interface to keep
  it.** A mockup that promises "Undo" over a delete that removes the row in place is a broken
  design.
- **Fill each journey thread's design cells** (`product.md §Journeys and threads`): what the
  person does, the state they see, the component and interface, the data written. Check each
  promise against the data model and interfaces; a design the architecture cannot hold is changed
  now, one side or the other, with a decision record, not discovered in the build.

## Every operator {#every-operator}

For each action the product offers:

- **a person's interface** (a screen, a voice, a control) **and a machine interface** (a
  command-line call with machine-readable output, an API, a tool for agents, a file format) that
  do the same thing, with the same names, the same permissions and the same limits, **enforced in
  one place both paths pass through** (a limit checked only in the page's script is bypassed by
  every other caller);
- **the level of automation as a setting,** per action: done by a person; suggested for a person
  to confirm; done automatically with an undo and a record; or fully automatic. The product moves
  between these without a redesign;
- **a person can always see what an agent or automation did,** why, and undo or override it; an
  agent can always read what a person did;
- **what cannot be undone keeps the confirmation or standing limit the owner set,** whoever
  operates it (`physical.md §Safety states and irreversible actions`).

A product only a person can use cannot be automated; one only an agent can use cannot be
trusted. Designed together from the start, both cost little more than one.

## One system of look and behaviour {#one-system-of-look-and-behaviour}

- **Machine-checkable tokens (`W3C DTCG v2025.10` or equivalent single source)** for space, type,
  colour, surface containers, radius, elevation, state layers and motion; **components** built from
  them; **patterns** for common tasks (forms, inline errors, error summaries, lists, confirmation,
  search). Light and dark where the platform has both; motion that respects `prefers-reduced-motion`.
- **Every surface uses the semantic tokens; a raw colour or stray value written anywhere else is a
  defect.** Enforce token-only styling in automated checks where supported (four greys and three
  blues across stylesheets is the usual finding).
- **For a device:** the controls, their positions and feel, and the meaning of each light and
  sound, one each, written down.
- **For a command line or an API:** naming, flags, output and error shapes, and versioning, the
  same everywhere.
- The same thing looks, sounds and behaves the same everywhere, so the person learns it once.

## Accessible and inclusive {#accessible-and-inclusive}

- **WCAG 2.2 AA at least for anything on a screen:** contrast computed from the actual rendered
  colours, not eyeballed (`4.5:1` for normal text, `3:1` for large text and interface parts); every
  action reachable by keyboard with a visible focus that sticky bars never obscure (`2.4.11`);
  everything labelled with native semantics or WAI-ARIA APG roles; targets of at least `44x44` CSS
  pixels (`24x24` hard AA minimum); text that reflows at `200%` zoom and `320` CSS pixels wide with
  no sideways scrolling; single-pointer alternatives to dragging (`2.5.7`); password-manager and
  paste friendly login (`3.3.8`).
- **Other languages:** longer translated text, right-to-left scripts, local date, number and unit
  formats.
- **For a device:** reach, grip, force, one-handed use, colour-blind-safe lights, and a sound or a
  feel for every state a light shows.

## Taste and evidence {#taste-and-evidence}

- **Taste is the owner's.** The look and the voice are partly taste: show two or three directions
  rendered on a real screen of the product (not a mood board), each with its reason, and record the
  owner's choice as a decision.
- **Everything that can be measured is measured, never argued:** task success, time to complete,
  errors, contrast, size, speed. "Modern", "clean" and "users prefer" are not evidence; a
  measurement from people doing the task is.
- **A redesign is a change** (`../SKILL.md §7. Changes`): which measure it moves, the value before,
  the value after. When the design already meets its target, say so with the number and put the
  work where the person's feeling comes from.

## Testing with people {#testing-with-people}

- **For each critical journey, test with at least five people from those it is for,** each doing
  the task with no help. Record whether they finished, how long it took, where they hesitated or
  erred, and what they said, word for word. Change the design and test again until the journey's
  target holds.
- **When real people cannot be reached** (a private project, an early prototype), use stand-ins
  and label them honestly: the owner, a colleague, or a fresh agent context given only the person's
  situation and goal, never the steps. Record these as Simulation, not as Measured, and test with
  people as soon as it is possible.
- **The builder is never a participant,** and an agent told what to click is not a person meeting
  the product for the first time; reporting either as one is inventing evidence.

## Seeing the design {#seeing-the-design}

- **Render every surface at the smallest, a middle and the largest supported size, in each theme,
  and look at the images,** or have a model that can see look at them.
- **Measure what can be measured from the running product:** contrast from the computed colours,
  sideways overflow at the smallest width, target sizes from the layout, the accessibility tree,
  the time from an action to its first visible response (acknowledge within 100 ms).
- **A model that cannot see relies on those measurements and on people,** and says which surfaces
  nobody has looked at.
{% endraw %}
