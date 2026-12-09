import { useEffect, useRef, useState } from 'react'

// Chrome, Edge and Firefox record webm; Safari records mp4. Use the first one the browser supports.
const MIME_TYPES = ['audio/webm', 'audio/mp4']

// Records the mic with MediaRecorder and hands the finished audio blob to onStop.
export function useRecorder(onStop: (audio: Blob) => void) {
  const [recording, setRecording] = useState(false)
  const [micBlocked, setMicBlocked] = useState(false)
  // True while we wait for the browser to give us the mic (it may be asking permission)
  const [starting, setStarting] = useState(false)
  const startingRef = useRef(false) // same thing, but readable right away by a second tap
  const mounted = useRef(true)
  const recorder = useRef<MediaRecorder | null>(null)

  // If the reader closes mid-recording, turn the mic off without uploading
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      const mr = recorder.current
      if (mr && mr.state !== 'inactive') {
        mr.onstop = null
        mr.stop()
        mr.stream.getTracks().forEach((track) => track.stop())
      }
    }
  }, [])

  // Feature detection: false in browsers with no MediaRecorder or no usable audio format
  const supported =
    typeof MediaRecorder !== 'undefined' && MIME_TYPES.some((t) => MediaRecorder.isTypeSupported(t))

  async function start() {
    // Extra taps while the mic is starting or already recording are ignored
    if (!supported || startingRef.current || recorder.current?.state === 'recording') return
    startingRef.current = true
    setStarting(true)
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      startingRef.current = false
      setStarting(false)
      setMicBlocked(true)
      return
    }
    startingRef.current = false
    setStarting(false)
    // The reader was closed while we waited for permission: turn the mic straight back off
    if (!mounted.current) {
      stream.getTracks().forEach((track) => track.stop())
      return
    }
    const chunks: Blob[] = []
    const mimeType = MIME_TYPES.find((t) => MediaRecorder.isTypeSupported(t))
    const mr = new MediaRecorder(stream, { mimeType })
    mr.ondataavailable = (e) => chunks.push(e.data)
    mr.onstop = () => {
      // Turn the mic off so the browser's recording indicator goes away
      stream.getTracks().forEach((track) => track.stop())
      onStop(new Blob(chunks, { type: mr.mimeType }))
    }
    mr.start()
    recorder.current = mr
    setMicBlocked(false)
    setRecording(true)
  }

  function stop() {
    recorder.current?.stop()
    setRecording(false)
  }

  return { recording, starting, micBlocked, supported, start, stop }
}
