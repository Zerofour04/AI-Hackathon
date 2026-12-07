/**
 * Chat entry point. For now a keyword-based fake, so no backend is needed.
 *
 * Later this calls POST /api/chat (SSE, docs/PROJECT.md §8) and maps the
 * agent's actions to commands: show_step -> showStep, highlight_anchor -> highlightAnchor.
 * Callers only rely on the `{ text, commands }` result.
 */
import type { Command, ShowroomState } from '../actions/commands'
import { findLearningTag } from '../data/learningTags'
import type { Project } from '../data/types'

export interface ChatReply {
  text: string
  commands: Command[]
}

export interface ChatContext {
  projects: Project[]
  state: ShowroomState
}

const TOPIC_ALIASES: Record<string, string[]> = {
  ai: ['ai', 'ki', 'artificial'],
  finance: ['finance', 'finanz', 'invoice', 'rechnung', 'money', 'expense'],
  sustainability: ['sustainab', 'nachhaltig', 'co2', 'co₂', 'green', 'climate', 'energy', 'klima'],
}

const DIAGRAM_WORDS = /(architect|diagram|how (does|do) .*work|how .*works|structure|aufgebaut|struktur|funktioniert)/

/** Opens the first diagram of a project, or says that there is none. */
function diagramReply(project: Project): ChatReply {
  const diagram = project.diagrams[0]
  if (!diagram) {
    return {
      text: `There is no architecture diagram for **${project.manifest.name}** in its docs.`,
      commands: [],
    }
  }
  const others = project.diagrams.length - 1
  return {
    text:
      `Here is **${diagram.title ?? 'the diagram'}** of ${project.manifest.name}` +
      ` (from \`${diagram.source_path}\`).` +
      (others > 0 ? ` ${others} more ${others === 1 ? 'diagram is' : 'diagrams are'} in the tabs.` : ''),
    commands: [{ type: 'showDiagram', id: project.manifest.id, index: 0 }],
  }
}

const includesWord = (text: string, word: string) =>
  new RegExp(`(^|[^a-z0-9])${word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`, 'i').test(text)

export async function sendMessage(text: string, ctx: ChatContext): Promise<ChatReply> {
  await new Promise((resolve) => setTimeout(resolve, 450))
  return fakeReply(text.toLowerCase(), ctx)
}

function fakeReply(q: string, { projects, state }: ChatContext): ChatReply {
  const current = projects.find(
    (p) => p.manifest.id === (state.tour?.projectId ?? state.selectedId),
  )

  // Tour navigation
  if (state.tour && current && /\b(next|weiter|nächste)\b/.test(q)) {
    const step = current.manifest.steps[state.tour.stepIndex + 1]
    if (step) return { text: `**${step.title}**: ${step.explanation}`, commands: [{ type: 'showStep', stepId: step.id }] }
    return { text: 'That was the last step of the tour.', commands: [] }
  }
  if (state.tour && current && /\b(back|previous|zurück)\b/.test(q)) {
    const step = current.manifest.steps[state.tour.stepIndex - 1]
    if (step) return { text: `**${step.title}**: ${step.explanation}`, commands: [{ type: 'showStep', stepId: step.id }] }
  }

  // Reset
  if (/\b(all|alle|reset|everything)\b/.test(q) && !/tour/.test(q)) {
    return {
      text: `Here are all ${projects.length} projects in the showroom.`,
      commands: [{ type: 'filter', topic: null }, { type: 'highlight', ids: [] }, { type: 'closeDetail' }],
    }
  }

  // A specific project
  const project = projects.find(
    (p) => q.includes(p.manifest.name.toLowerCase()) || q.includes(p.manifest.id),
  )
  if (project) {
    const m = project.manifest
    if (DIAGRAM_WORDS.test(q)) return diagramReply(project)
    if (/(tour|demo|zeig|show)/.test(q)) {
      return {
        text: `Starting the tour of **${m.name}**. ${m.steps[0]?.explanation ?? ''}`,
        commands: [{ type: 'startTour', id: m.id }],
      }
    }
    return {
      text: `**${m.name}**: ${m.one_liner}\n\n*Problem:* ${m.problem}\n\nWant a tour? Ask "show me the ${m.name} demo".`,
      commands: [{ type: 'openDetail', id: m.id }],
    }
  }

  // Architecture of the current project
  if (current && DIAGRAM_WORDS.test(q)) return diagramReply(current)

  // Limits of the current project
  if (current && /(limit|grenze|can't|cannot|kann nicht|sap|not support)/.test(q)) {
    return {
      text: `What **${current.manifest.name}** cannot do yet:\n\n${current.manifest.limits.map((l) => `- ${l}`).join('\n')}`,
      commands: [],
    }
  }

  // A topic
  for (const topic of new Set(projects.map((p) => p.meta.topic))) {
    const aliases = TOPIC_ALIASES[topic.toLowerCase()] ?? [topic.toLowerCase()]
    if (aliases.some((a) => includesWord(q, a))) {
      const matches = projects.filter((p) => p.meta.topic === topic)
      return {
        text: `${matches.length} projects on **${topic}**:\n\n${matches
          .map((p) => `- **${p.manifest.name}**: ${p.manifest.one_liner}`)
          .join('\n')}`,
        commands: [
          { type: 'filter', topic },
          { type: 'highlight', ids: matches.map((p) => p.manifest.id) },
        ],
      }
    }
  }

  // A buzzword from the fixed tag list, incl. aliases ("Bilderkennung" -> Computer vision)
  const tag = findLearningTag(q)
  if (tag) {
    const matches = projects.filter((p) => p.meta.learnings.includes(tag))
    if (matches.length === 0) {
      return { text: `No project in the showroom works with **${tag}** yet.`, commands: [] }
    }
    return {
      text: `${matches.length} ${matches.length === 1 ? 'project works' : 'projects work'} with **${tag}**:\n\n${matches
        .map((p) => `- **${p.manifest.name}**: ${p.manifest.one_liner}`)
        .join('\n')}`,
      commands: [
        { type: 'filter', topic: null },
        { type: 'highlight', ids: matches.map((p) => p.manifest.id) },
      ],
    }
  }

  return {
    text:
      "I'm the showroom guide (demo mode, no AI yet). Try a topic like *AI* or *sustainability*, " +
      'a technology like *agents*, *RAG* or *computer vision*, ' +
      'a project name, "show me the … demo", or ask about limits while a project is open.',
    commands: [],
  }
}
