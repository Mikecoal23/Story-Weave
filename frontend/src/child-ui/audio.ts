// Everything the reader can say out loud goes through here, so one call can silence all of it.
// Starting the mic calls stopAllAudio() first, so the mic never records (and scores) the computer's voice.

// The dictionary's recording of a word, if one is playing
let wordAudio: HTMLAudioElement | null = null

export function stopAllAudio() {
  if (wordAudio) {
    wordAudio.pause()
    wordAudio = null
  }
  speechSynthesis.cancel()
}

// Says the text with the browser's built-in voice. rate 1 is normal speed.
export function speak(text: string, rate = 1) {
  stopAllAudio() // never two voices at once
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.rate = rate
  speechSynthesis.speak(utterance)
}

// Plays a recording. The returned promise fails if the browser can't play it.
export function playAudioUrl(url: string): Promise<void> {
  stopAllAudio()
  wordAudio = new Audio(url)
  return wordAudio.play()
}
