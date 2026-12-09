import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { lookupWord, type DictionaryEntry } from '../api/dictionary'
import type { WordScore } from '../api/types'
import { playAudioUrl, speak } from './audio'

type Props = {
  line: string
  scores: WordScore[] | null // null until the line has been read and scored
  // Words can be looked up and heard only after the line is scored, and not while the mic is
  // starting, recording or uploading. Hearing a word first would let a child copy it, and the
  // mic could record the computer's voice.
  canLookUp: boolean
}

// How a scored word looks to the child (Open Question 14): mastered words turn mint
// ("read well"), shaky and missed words turn coral ("try again").
function colorClass(score: WordScore | undefined) {
  if (!score) return ''
  return score.status === 'mastered' ? ' correct' : ' retry'
}

// The backend scores the line split on spaces, so word i lines up with scores[i]
function SentenceReader({ line, scores, canLookUp }: Props) {
  const [selectedWord, setSelectedWord] = useState<string | null>(null)
  const [entry, setEntry] = useState<DictionaryEntry | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const latestLookup = useRef(0)

  const showWord = useCallback(async (word: string) => {
    const lookupId = ++latestLookup.current
    const cleanWord = word.replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, '')
    if (!cleanWord) return

    setSelectedWord(word)
    setEntry(null)
    setError('')
    setLoading(true)
    try {
      const result = await lookupWord(cleanWord)
      if (lookupId === latestLookup.current) setEntry(result)
    } catch {
      if (lookupId === latestLookup.current) {
        setError('No definition is available for this word right now. You can still hear it.')
      }
    } finally {
      if (lookupId === latestLookup.current) setLoading(false)
    }
  }, [])

  // New scores (or a new line), or the mic starting, close any open definition and drop any
  // lookup still in flight; it only opens when a word is clicked
  useEffect(() => {
    const timer = window.setTimeout(() => {
      latestLookup.current += 1
      setSelectedWord(null)
      setEntry(null)
      setError('')
      setLoading(false)
    }, 0)
    return () => {
      window.clearTimeout(timer)
      latestLookup.current += 1
    }
  }, [scores, canLookUp])

  const selectedScore = scores?.find((score) => score.expected_word === selectedWord)
  // The clicked word without punctuation ("went." -> "went")
  const shownWord = selectedWord?.replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, '') ?? ''
  // The dictionary files some words under another one ("went" is under "go"). Then its
  // pronunciation and audio are for that other word, so they aren't used.
  const otherForm = entry && entry.word.toLowerCase() !== shownWord.toLowerCase() ? entry.word : null

  // Always works once a word is open: the dictionary's recording when there is one, otherwise
  // (no entry, a failed lookup, or a recording that won't play) the browser voice
  function hearWord() {
    if (!canLookUp || !shownWord) return
    if (entry?.audio_url && !otherForm) {
      playAudioUrl(entry.audio_url).catch(() => speak(shownWord))
    } else {
      speak(shownWord)
    }
  }

  return (
    <section className="reader">
      <h2 className="prompt">Read this sentence</h2>
      <p className="sentence">
        {line.split(' ').map((word, i) => (
          <Fragment key={i}>
            {i > 0 && ' '}
            <button
              aria-label={`Look up ${word}`}
              aria-disabled={!canLookUp}
              aria-pressed={selectedWord === word}
              title={
                scores?.[i]?.error_classification === 'articulation'
                  ? 'Articulation flag: this result will not lower phonics mastery'
                  : undefined
              }
              className={`word${colorClass(scores?.[i])}${selectedWord === word ? ' selected' : ''}`}
              onClick={() => {
                // Does nothing before the line is scored, or while recording or uploading
                if (canLookUp) void showWord(scores?.[i]?.expected_word ?? word)
              }}
              type="button"
            >
              {word}
            </button>
          </Fragment>
        ))}
      </p>
      {selectedWord && (
        <aside aria-live="polite" className="word-definition">
          <div className="definition-heading">
            <h3>{shownWord}</h3>
            {otherForm ? (
              <span className="phonetic">a form of “{otherForm}”</span>
            ) : (
              entry?.phonetic && <span className="phonetic">/{entry.phonetic}/</span>
            )}
            <button
              aria-label={`Play pronunciation for ${shownWord}`}
              className="play-pronunciation"
              disabled={!canLookUp}
              onClick={hearWord}
              type="button"
            >
              Hear word
            </button>
          </div>
          {loading && <p>Looking up the word…</p>}
          {error && <p role="alert">{error}</p>}
          {selectedScore?.error_classification === 'articulation' && (
            <p>This matches an articulation flag and won’t count against phonics mastery.</p>
          )}
          {selectedScore?.error_classification === 'unclassified' && (
            <p>We can’t tell what made this word tricky yet.</p>
          )}
          {entry && <p className="definition-text">{entry.definition}</p>}
        </aside>
      )}
    </section>
  )
}

export default SentenceReader
