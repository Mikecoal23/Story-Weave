// Shapes mirror backend/app/schemas and backend/app/models/entities.py

// `pin` is not in the backend yet (PIN routes wait on Open Question 13); api/children.ts fills in a placeholder
export type Child = {
  id: string // UUID
  name: string // backend field: display_name
  interests: string[]
  gradeLevel: number
  pinSet: boolean
}

// Same shape as the backend's DraftStory, plus the id once it is saved
export type Story = {
  id: string
  title: string
  theme: string | null // nullable in the backend's story.theme
  character: string | null // one name from the agreed character list, or null
  lines: string[]
}

// Backend word statuses; SentenceReader.tsx maps them to colors (mastered → mint, shaky/missed → coral)
export type WordScore = {
  expected_word: string
  recognized_word: string | null
  status: 'mastered' | 'shaky' | 'missed'
  error_classification?: 'articulation' | 'unclassified' | null
}

export type ScoreResult = {
  words: WordScore[]
}

// Response from POST /sessions/{session_id}/lines/{line_number}/audio
// 'no_speech' means nothing was heard: result is null and nothing was saved
export type LineAudioResponse = {
  status: 'complete' | 'no_speech'
  result: ScoreResult | null
}

// What the parent dashboard shows for one child, from GET /children/{child_id}/dashboard.
// snake_case like the backend, so the response is used as it comes (no mapping).
export type Dashboard = {
  has_read: boolean // the child has ever had a scored word; use this, not sessions, for "hasn't read yet"
  sessions: number // reading sessions this week (0 can mean "not this week")
  last_story: string | null // the newest story with a scored word; null until the first reading
  working_on: string[] // pattern labels, e.g. ['sh', 'ch']
  strongest: string | null // pattern to praise; null until there is data
  patterns: { label: string; fill: number }[] // fill is the engine's confidence, as a percent
  try_at_home: string[] // practice words
}
