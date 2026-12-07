/**
 * Fixed vocabulary for the "learnings" buzzwords of a project.
 *
 * Data from scanned repos (harvester) or a team's showroom.yaml may use other
 * spellings; `normalizeLearnings` maps them onto this list, so the showroom never
 * shows "Agents" and "AI agents" side by side. Words that match no tag are dropped.
 *
 * TODO: move this list to the backend, so the harvester uses the same vocabulary.
 */

export interface LearningTag {
  tag: string
  /** Other spellings, lower case, English and German. Plurals ("agents") match automatically. */
  aliases: string[]
}

export const LEARNING_TAGS: LearningTag[] = [
  { tag: 'Agents', aliases: ['agent', 'ai agent', 'agentic', 'agentic ai', 'multi-agent', 'ki-agent', 'ki-agenten', 'tool calling'] },
  { tag: 'Chatbot', aliases: ['chat bot', 'conversational ai', 'virtual assistant', 'sprachassistent'] },
  { tag: 'RAG', aliases: ['retrieval augmented generation', 'retrieval-augmented generation', 'knowledge base', 'wissensdatenbank'] },
  { tag: 'LLM', aliases: ['large language model', 'gpt', 'genai', 'generative ai', 'generative ki', 'prompt engineering'] },
  { tag: 'Computer vision', aliases: ['cv', 'image recognition', 'bilderkennung', 'object detection', 'objekterkennung', 'vision'] },
  { tag: 'OCR', aliases: ['text recognition', 'texterkennung', 'document scanning'] },
  { tag: 'Speech', aliases: ['speech to text', 'speech-to-text', 'stt', 'text to speech', 'tts', 'voice', 'transcription', 'spracherkennung'] },
  { tag: 'Graph', aliases: ['knowledge graph', 'graph database', 'graph neural network', 'gnn', 'wissensgraph', 'neo4j'] },
  { tag: 'Semantic search', aliases: ['vector search', 'embeddings', 'vector database', 'semantische suche'] },
  { tag: 'Information extraction', aliases: ['extraction', 'document ai', 'llm extraction', 'data extraction', 'informationsextraktion'] },
  { tag: 'Summarization', aliases: ['summary', 'zusammenfassung'] },
  { tag: 'Classification', aliases: ['classifier', 'klassifikation', 'categorization'] },
  { tag: 'Anomaly detection', aliases: ['outlier detection', 'fraud detection', 'anomalieerkennung'] },
  { tag: 'Forecasting', aliases: ['prediction', 'time series', 'prognose', 'vorhersage'] },
  { tag: 'Recommendation', aliases: ['recommender', 'recommender system', 'empfehlung'] },
  { tag: 'Optimization', aliases: ['route optimization', 'scheduling', 'optimierung', 'routing'] },
  { tag: 'Automation', aliases: ['workflow automation', 'rpa', 'rule engine', 'automatisierung'] },
  { tag: 'Data pipeline', aliases: ['etl', 'data engineering', 'datenpipeline'] },
  { tag: 'Analytics', aliases: ['dashboard', 'data visualization', 'visualisierung', 'reporting'] },
  { tag: 'IoT', aliases: ['internet of things', 'sensors', 'sensorik', 'smart devices'] },
  { tag: 'Open data', aliases: ['public data', 'offene daten'] },
  { tag: 'Nudging', aliases: ['behavioural design', 'behavioral design', 'gamification'] },
]

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** Whole-word match, optional plural ending, letters of any language as word characters. */
const wordPattern = (phrase: string) =>
  new RegExp(`(^|[^\\p{L}\\p{N}])${escape(phrase)}(s|en)?($|[^\\p{L}\\p{N}])`, 'iu')

const LOOKUP = new Map<string, string>()
for (const { tag, aliases } of LEARNING_TAGS) {
  for (const word of [tag, ...aliases]) LOOKUP.set(word.toLowerCase(), tag)
}

/** Longest phrases first, so "computer vision" wins over "vision". */
const PHRASES = [...LOOKUP.entries()]
  .sort(([a], [b]) => b.length - a.length)
  .map(([phrase, tag]) => ({ pattern: wordPattern(phrase), tag }))

/** The vocabulary tag for one buzzword, or undefined if it is not in the list. */
export function toLearningTag(word: string): string | undefined {
  const key = word.trim().toLowerCase()
  return LOOKUP.get(key) ?? LOOKUP.get(key.replace(/(s|en)$/, ''))
}

/** Maps buzzwords onto the fixed list: known tags only, no duplicates, list order. */
export function normalizeLearnings(words: string[]): string[] {
  const tags = new Set<string>()
  for (const word of words) {
    const tag = toLearningTag(word)
    if (tag) tags.add(tag)
    else console.warn(`Learning "${word}" is not in the fixed tag list and is hidden.`)
  }
  return LEARNING_TAGS.map((t) => t.tag).filter((t) => tags.has(t))
}

/** The first tag mentioned in a free-text question, e.g. "Welche Projekte nutzen Bilderkennung?". */
export function findLearningTag(text: string): string | undefined {
  return PHRASES.find(({ pattern }) => pattern.test(text))?.tag
}
