import { useEffect, useState } from 'react'
import { uploadLineAudio } from '../api/sessions'
import type { WordScore } from '../api/types'
import { speak, stopAllAudio } from './audio'
import { useRecorder } from './useRecorder'

type Props = {
  sessionId: string | null
  sessionFailed: boolean // true if the session couldn't start (null sessionId alone could just mean "still starting")
  lineNumber: number // 1-based, as the backend expects
  line: string
  tried: boolean // true once this line has been scored; "Hear it" waits for it so scores stay honest
  onScored: (scores: WordScore[]) => void
  onNext: () => void
  onBusyChange: (busy: boolean) => void // true while the mic is starting, recording or uploading
}

function Controls({
  sessionId,
  sessionFailed,
  lineNumber,
  line,
  tried,
  onScored,
  onNext,
  onBusyChange,
}: Props) {
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')

  // Runs when the recording stops: send the blob for scoring
  async function handleAudio(audio: Blob) {
    if (!sessionId) return
    setUploading(true)
    setError('')
    try {
      const response = await uploadLineAudio(sessionId, lineNumber, audio)
      if (response.status === 'no_speech') {
        // Nothing was saved, so keep the words as they were. Like a failed upload, this
        // unlocks "Next line", so a child with a mic that hears nothing isn't stuck.
        setError("I didn't hear you. Tap the mic and try again.")
      } else {
        onScored(response.result?.words ?? [])
      }
    } catch {
      setError("We couldn't check that line. Try again.")
    }
    setUploading(false)
  }

  const { recording, starting, micBlocked, supported, start, stop } = useRecorder(handleAudio)

  // Tell the reader screen when to stop word lookups. If this screen closes, it's not busy any more.
  const busy = starting || recording || uploading
  useEffect(() => {
    onBusyChange(busy)
    return () => onBusyChange(false)
  }, [busy, onBusyChange])

  // Normally "Next line" waits for the child to read the line. If reading isn't possible
  // (session failed, unsupported browser, blocked mic, failed upload) it unlocks so the child isn't stuck.
  const cantRead = sessionFailed || !supported || micBlocked || error !== ''

  // A failed upload only unlocks the line it happened on
  function handleNext() {
    setError('')
    onNext()
  }

  function handleMic() {
    if (recording) {
      stop()
    } else {
      stopAllAudio() // silence any word or sentence still playing, so the mic can't record it
      void start()
    }
  }

  // Reads the line aloud with the browser's built-in voice, a little slower for early readers
  function hearLine() {
    speak(line, 0.8)
  }

  return (
    <>
      {!supported && <p>Recording isn't supported in this browser. Try Chrome, Edge or Safari.</p>}
      {micBlocked && <p>Please allow the microphone to read aloud.</p>}
      {error && <p>{error}</p>}
      {/* Disabled while the mic is starting, so extra taps can't start a second recording */}
      <button className="mic" onClick={handleMic} disabled={!supported || !sessionId || uploading || starting}>
        {uploading
          ? 'Checking…'
          : starting
            ? 'Getting the mic ready…'
            : recording
              ? 'Listening… click to stop'
              : 'Click to speak'}
      </button>
      <footer className="bottom-bar">
        {/* Off while the mic is starting, recording or uploading, so the mic never scores the computer's voice */}
        <button className="btn btn-outline" onClick={hearLine} disabled={!tried || busy}>
          Hear the Sentence
        </button>
        <button className="btn btn-green" onClick={handleNext} disabled={(!tried && !cantRead) || busy}>
          Next line
        </button>
      </footer>
    </>
  )
}

export default Controls
