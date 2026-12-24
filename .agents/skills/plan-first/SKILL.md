---
name: plan-first
description: Write a plan before developing. Use for changes that span modules, have several routes, are hard to reverse or affect the user experience, or when the user asks for a plan or wants to confirm first, in any language.
---
1. Search `plans/` and `.agent/DECISIONS.md`. Extend a related plan if there is one; otherwise run `./ws plan new <topic> "<title>"`.
2. Read the code and the current state before writing. The plan must cover:
   - acceptance criteria: who does what, from which entry point, and how it is proven;
   - decisions for the user: for each, a recommendation, the reason, alternatives, impact and rollback, plus when to reconsider if it is hard to reverse;
   - the projects involved, with interfaces and merge order if there are several; a new repository is a decision too (name and owner);
   - what is out of scope.
3. Do not list something as a decision if you can look it up or there is an obvious default. Put comparisons and derivations in the appendix.
4. Read through any part drafted by a subagent yourself.
5. Reply with the conclusion, the decisions to confirm and a link to the file. Then stop and wait; do not write code.
6. After the user answers, update the plan and its status line, fill in the checklist, record trade-offs as ADRs (`./ws adr`), run `./ws handoff`, and then start developing.
