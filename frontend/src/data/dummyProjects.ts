/**
 * Local sample data, so the showroom looks full without a backend.
 * Same shape as the backend manifest plus ShowcaseMeta.
 */
import type { Diagram, Manifest } from '../api/schemas'
import type { Project, ShowcaseMeta } from './types'

/** Extra data for prototypes that come from the backend, keyed by prototype id. */
export const META_FOR_API_PROTOTYPES: Record<string, ShowcaseMeta> = {
  'invoice-ai': {
    topic: 'Finance',
    size: 'medium',
    challenges: 'Invoices come in dozens of layouts; tables often span several pages.',
    learnings: ['Information extraction', 'OCR', 'LLM', 'Anomaly detection'],
    links: { repo: 'https://github.com/Zerofour04/AI-Hackathon/tree/main/prototypes/invoice-ai' },
    contacts: [{ name: 'Team Ledger', role: 'Prototype team', email: 'ledger-team@example.org' }],
  },
  'meeting-notes': {
    topic: 'AI',
    size: 'medium',
    challenges: 'Speaker separation in noisy recordings and long meetings.',
    learnings: ['Speech', 'Summarization', 'LLM', 'Information extraction'],
    links: { repo: 'https://github.com/Zerofour04/AI-Hackathon/tree/main/prototypes/meeting-notes' },
    contacts: [{ name: 'Team Minutes', role: 'Prototype team', email: 'minutes-team@example.org' }],
  },
}

/** Fallback when a backend prototype has no entry in META_FOR_API_PROTOTYPES. */
export const DEFAULT_META: ShowcaseMeta = {
  topic: 'Other',
  size: 'medium',
  learnings: [],
  links: {},
  contacts: [],
}

function captured(
  id: string,
  name: string,
  oneLiner: string,
  problem: string,
  audience: string[],
  team: string,
  steps: [string, string][],
  limits: string[],
): Manifest {
  return {
    schema_version: 1,
    id,
    name,
    status: 'prototype',
    one_liner: oneLiner,
    problem,
    audience,
    team: { name: team, contact: `${id}@example.org` },
    demo: { mode: 'captured', url: null, reset_url: null },
    anchors: [],
    steps: steps.map(([title, explanation], i) => ({
      id: `step-${i + 1}`,
      title,
      explanation,
      anchor: null,
      image: `placeholder/${i + 1}.svg`,
      regions: [{ x: 0.1 + 0.25 * i, y: 0.3, w: 0.28, h: 0.35, label: title }],
    })),
    limits,
  }
}

const DUMMY_BASE: Omit<Project, 'diagrams' | 'sourceUrl'>[] = [
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'support-copilot',
      'Support Copilot',
      'Drafts answers to customer tickets from the existing knowledge base.',
      'Support agents answer the same questions again and again and search long for the right article.',
      ['support teams', 'service managers'],
      'Team Helpdesk',
      [
        ['Open a ticket', 'An incoming customer ticket is opened in the inbox.'],
        ['Get a draft', 'The copilot proposes an answer with links to its sources.'],
        ['Edit and send', 'The agent adjusts the draft and sends it; nothing is sent automatically.'],
      ],
      ['English tickets only.', 'No connection to Zendesk or ServiceNow yet.'],
    ),
    meta: {
      topic: 'AI',
      size: 'large',
      challenges: 'Preventing made-up answers when the knowledge base has no article.',
      learnings: ['Agents', 'RAG', 'Chatbot', 'LLM'],
      links: { repo: 'https://github.com/example/support-copilot', company: 'https://example.org' },
      contacts: [
        { name: 'Lea Hoffmann', role: 'Product', email: 'lea@example.org' },
        { name: 'Jonas Weber', role: 'ML engineer' },
      ],
    },
  },
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'policy-search',
      'Policy Search',
      'Answers questions about internal policies in plain language.',
      'Employees cannot find the rule that applies to them in hundreds of pages of policy PDFs.',
      ['employees', 'HR'],
      'Team Rulebook',
      [
        ['Ask a question', 'The employee types a question such as "How many home office days?".'],
        ['Read the answer', 'A short answer with the quoted paragraph is shown.'],
        ['Open the source', 'One click opens the PDF at the right page.'],
      ],
      ['Only works with text PDFs, not scans.', 'No access control per document yet.'],
    ),
    meta: {
      topic: 'AI',
      size: 'small',
      challenges: 'Policies contradict each other across versions.',
      learnings: ['RAG', 'Semantic search', 'Chatbot'],
      links: { repo: 'https://github.com/example/policy-search' },
      contacts: [{ name: 'Mara Schulz', role: 'Developer', email: 'mara@example.org' }],
    },
  },
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'carbon-lens',
      'Carbon Lens',
      'Estimates the CO₂ footprint of purchases from order data.',
      'Companies must report emissions but have no idea how much their purchases cause.',
      ['sustainability officers', 'procurement'],
      'Team Footprint',
      [
        ['Import orders', 'A CSV export of orders is uploaded.'],
        ['See the footprint', 'Each order line gets an estimated CO₂ value.'],
        ['Find hotspots', 'The dashboard shows which categories cause the most emissions.'],
      ],
      ['Estimates only, not suitable for audited reports.', 'Emission factors for Germany only.'],
    ),
    meta: {
      topic: 'Sustainability',
      size: 'large',
      challenges: 'Mapping free-text order lines to emission categories.',
      learnings: ['Classification', 'LLM', 'Data pipeline'],
      links: { repo: 'https://github.com/example/carbon-lens', company: 'https://example.org' },
      contacts: [{ name: 'Tim Becker', role: 'Data scientist', email: 'tim@example.org' }],
    },
  },
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'energy-buddy',
      'Energy Buddy',
      'Tells office teams when to run energy-hungry tasks.',
      'Energy is expensive and dirty at peak times, but nobody knows when those are.',
      ['facility management', 'office teams'],
      'Team Watt',
      [
        ['Check the forecast', 'The app shows the green-energy forecast for today.'],
        ['Plan a task', 'A task like "run test suite" is scheduled into a green slot.'],
        ['See savings', 'A weekly report shows the saved CO₂ and cost.'],
      ],
      ['Forecast data for Germany only.', 'No smart-plug control yet.'],
    ),
    meta: {
      topic: 'Sustainability',
      size: 'medium',
      challenges: 'Forecast APIs are rate limited.',
      learnings: ['Forecasting', 'IoT', 'Nudging'],
      links: { repo: 'https://github.com/example/energy-buddy' },
      contacts: [{ name: 'Nina Klein', role: 'Frontend', email: 'nina@example.org' }],
    },
  },
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'route-green',
      'Route Green',
      'Suggests the lowest-emission way to get to a customer meeting.',
      'Business trips are booked by habit, not by emissions or time.',
      ['travel managers', 'consultants'],
      'Team Commute',
      [
        ['Enter a trip', 'Start, destination and date of the meeting are entered.'],
        ['Compare options', 'Train, car and flight are compared by time, cost and CO₂.'],
        ['Share the plan', 'The chosen option is exported as a calendar entry.'],
      ],
      ['No booking, only suggestions.', 'Public transport data for DACH only.'],
    ),
    meta: {
      topic: 'Sustainability',
      size: 'small',
      learnings: ['Graph', 'Optimization', 'Open data'],
      links: { repo: 'https://github.com/example/route-green' },
      contacts: [{ name: 'Ali Demir', role: 'Developer' }],
    },
  },
  {
    origin: 'dummy',
    demos: [],
    manifest: captured(
      'expense-check',
      'Expense Check',
      'Checks travel expense reports against the company policy.',
      'Controllers check every receipt by hand and still miss policy violations.',
      ['controllers', 'travel managers'],
      'Team Receipt',
      [
        ['Upload receipts', 'Photos of receipts are uploaded with the report.'],
        ['Review findings', 'Items that break the policy are marked with the reason.'],
        ['Approve', 'The controller approves or returns the report with comments.'],
      ],
      ['Receipts in German and English only.', 'No SAP Concur integration.'],
    ),
    meta: {
      topic: 'Finance',
      size: 'small',
      challenges: 'Blurry phone photos of receipts.',
      learnings: ['Computer vision', 'OCR', 'Automation'],
      links: { repo: 'https://github.com/example/expense-check' },
      contacts: [{ name: 'Sophie Wolf', role: 'Product', email: 'sophie@example.org' }],
    },
  },
]

/** Sample Mermaid diagrams for some dummy projects, keyed by project id. */
const DUMMY_DIAGRAMS: Record<string, Diagram[]> = {
  'support-copilot': [
    {
      title: 'Architecture',
      source_path: 'README.md',
      mermaid: `flowchart LR
    Ticket[Customer ticket] --> Inbox[Helpdesk inbox]
    Inbox --> Retriever[Article retriever]
    KB[(Knowledge base)] --> Retriever
    Retriever --> LLM[LLM draft writer]
    LLM --> Review{Agent reviews}
    Review -->|edit| LLM
    Review -->|send| Customer[Customer]`,
    },
    {
      title: 'Ticket lifecycle',
      source_path: 'docs/flow.md',
      mermaid: `sequenceDiagram
    participant C as Customer
    participant H as Helpdesk
    participant P as Copilot
    participant A as Agent
    C->>H: Opens ticket
    H->>P: New ticket event
    P->>P: Search knowledge base
    P-->>A: Draft with sources
    A->>C: Edited answer`,
    },
  ],
  'carbon-lens': [
    {
      title: 'Data pipeline',
      source_path: 'README.md',
      mermaid: `flowchart TD
    CSV[Order export CSV] --> Clean[Clean and normalise]
    Clean --> Classify[LLM category mapping]
    Factors[(Emission factors DE)] --> Calc[CO2 estimate per line]
    Classify --> Calc
    Calc --> Dash[Hotspot dashboard]`,
    },
  ],
  'energy-buddy': [
    {
      title: 'Components',
      source_path: 'README.md',
      mermaid: `flowchart LR
    API[Grid forecast API] --> Cache[(Forecast cache)]
    Cache --> Planner[Green slot planner]
    UI[Web app] --> Planner
    Planner --> Report[Weekly savings report]`,
    },
  ],
}

export const DUMMY_PROJECTS: Project[] = DUMMY_BASE.map((p) => ({
  ...p,
  diagrams: DUMMY_DIAGRAMS[p.manifest.id] ?? [],
  sourceUrl: p.meta.links.repo ?? null,
}))

/** Placeholder screen for dummy projects, as an SVG data URL. */
export function placeholderScreen(title: string, stepNumber: number, accent: string): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800" viewBox="0 0 1280 800">
  <rect width="1280" height="800" fill="#0f172a"/>
  <rect x="0" y="0" width="1280" height="64" fill="#1e293b"/>
  <circle cx="40" cy="32" r="10" fill="${accent}"/>
  <rect x="70" y="24" width="220" height="16" rx="8" fill="#334155"/>
  <rect x="60" y="120" width="360" height="600" rx="16" fill="#1e293b"/>
  <rect x="460" y="120" width="760" height="280" rx="16" fill="#1e293b"/>
  <rect x="460" y="440" width="760" height="280" rx="16" fill="#1e293b"/>
  <text x="640" y="280" fill="${accent}" font-family="sans-serif" font-size="44" text-anchor="middle" opacity="0.9">Step ${stepNumber}</text>
  <text x="840" y="590" fill="#94a3b8" font-family="sans-serif" font-size="32" text-anchor="middle">${title.replace(/[<&]/g, '')}</text>
</svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}
