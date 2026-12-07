# Hackathon Challenge: AI Showroom Agent

> **Source:** [challenge document (Google Doc)](https://docs.google.com/document/d/1ZlHV3YVOawiB7jIwECmJ2A__BzDvr_KrQujWudFYFXc/edit?tab=t.0), 18 Nov 2026, by Johannes.
> This is a copy of the original task text, kept as the reference for what we build.
> Do not edit it to match our plan: our plan and decisions are in [PROJECT.md](PROJECT.md).
> If the Google Doc changes, update this copy.

## Background

The hackathon will produce many prototypes that we then want to show to companies in the community's virtual showroom. No team will be present at every demo. So each prototype has to be able to explain itself.

The problem has three parts:

- Every prototype looks different. There is no shared mechanism for presenting an app.
- Classic walkthroughs are rigid. They follow a script. If a customer asks "Does this also work with our SAP data?", the tour has no answer.
- Interest fizzles out. The showroom never learns what a visitor asked. On the next visit, everything starts from scratch.

We are therefore looking for an AI agent that demos prototypes, handles follow-up questions and recognises returning visitors. Alongside it, we need design principles that every prototype meets so the agent can demo it at all.

## Market overview

The market is mature, but it solves a different problem: one piece of software, many users. Ours is the reverse: many prototypes, one showroom.

| Category | Examples | What they do well | Limit for us |
|---|---|---|---|
| Open-source tour libraries | Driver.js (MIT), Shepherd.js, Intro.js, React Joyride, Onborda | Steps, tooltips, highlighting in the app's own code | Scripted, no AI. Check licences: Intro.js and Shepherd.js are partly AGPL |
| Digital adoption platforms | WalkMe, Whatfix, Pendo, Userpilot, Appcues | In-app guidance, analytics, increasingly AI agents | Enterprise pricing, focused on one production app, SaaS-hosted |
| Interactive demo platforms | Navattic, Storylane, Arcade, Walnut, Supademo | Clickable copy of the app without a backend, lead capture | Each tour built by hand per app, paid SaaS |
| AI demo agents | Naoma, Frigade Assistant, agent features in Navattic, Storylane, Walnut | Answer questions, guide live through the product | New and proprietary, no memory across visits, no showroom across many apps |

The trend is clear: vendors are extending static tours with AI agents that answer questions and route visitors to the relevant part of the product. No tool covers what we need: one agent for any number of prototypes, with a shared contract, memory and self-hosting. That gap is what a small team can close at the hackathon.

## Design principles: "showroom-ready by design"

Every hackathon prototype ships a small, shared contract the agent can read. This is a first draft for discussion:

1. **Showroom manifest.** A file in the repo, e.g. `showroom.yaml`, describes the problem, target audience, value in one sentence, 3 to 5 core demo steps, limits, status (prototype, not product) and the demo source: a live URL or captured material (screenshots, recording, slides).
2. **Stable anchors.** Key UI elements carry attributes such as `data-tour="upload-button"`. The agent can highlight them even when the layout changes. For a captured demo, each screenshot or slide is instead tagged with the step it shows.
3. **Demo mode with sample data.** The prototype starts with realistic sample data and can be reset with one click. No real customer data.
4. **Readable by agents.** Short docs in plain language (README plus FAQ) and the core actions exposed as an API or MCP tool. That way the agent can not only show the app but also operate it.
5. **Honest about limits.** The manifest states what the prototype cannot do. The agent says so openly instead of guessing.
6. **Measurable.** The prototype emits simple events (step viewed, question asked, drop-off). Teams and the showroom learn from them.
7. **Consistent shell.** The same embedding in the showroom (frame, branding, agent panel), so visitors find their way around every prototype immediately.

These principles should apply to all challenges, not just this one. With a template in the repo, the effort per team is a few hours.

## The challenge: AI showroom agent

Build an agent that can demo any prototype with a showroom manifest, answer follow-up questions and accompany visitors across several visits.

**Open by design: live app or captured demo.** Teams decide how the agent works with a prototype. It can run against the live code base (highlighting real UI elements, calling APIs), or work from captured material such as screenshots, screen recordings or a slide deck (PPTX), which is quick to produce and robust. A mix is fine too. Either way, the manifest is the shared contract.

The ideas below are inspiration, not requirements:

- **Guided tour with conversation.** The agent reads the manifest, walks through the core steps and highlights the relevant elements, for example with Driver.js on the live app, or by marking the relevant area on a screenshot or slide.
- **Follow-up questions instead of dead ends.** "Where do I see the costs?" jumps to the right place. "Does this work with our data?" is answered from the docs, with limits stated openly.
- **Personas.** A CTO gets architecture and integration, a business unit gets the workflow and the value.
- **Concierge across all prototypes.** "I have problem X": the agent recommends matching prototypes and hands over to the respective tour agent.
- **Handover to humans.** When there is real interest, the agent suggests a call with the team and passes on a summary of the questions.
- **Optional voice.** The tour runs as a spoken dialogue instead of a chat.

## Scope and success criteria

Designed for a team of 3 to 5 people (frontend, backend/agent, UX) over the length of the hackathon.

- **Minimum goal:** a showroom shell with an agent panel, a manifest template in the repo, and two hackathon prototypes the agent can demo, live or from captured material.
- **Stretch goal:** a concierge across several prototypes, recognition of returning visitors, lead handover.

The jury looks at:

- Can an outside visitor understand a prototype in under 5 minutes without the team?
- Does the agent answer unplanned questions correctly and state limits honestly?
- How much effort does it take another team to connect its prototype?
- Does the agent remember the first visit on the second one, and can that be deleted on request?

**Open questions for us:** Where does the showroom run technically (community website or its own platform)? Which LLMs may the teams use? Who maintains the manifest template and the showroom after the hackathon?
