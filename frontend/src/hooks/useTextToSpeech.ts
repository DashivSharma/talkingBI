import { useState, useCallback, useRef, useEffect } from 'react';

/**
 * useTextToSpeech - Harnesses the Browser's native SpeechSynthesis API 
 * for immediate, cost-free AI narration of data insights.
 */
export const useTextToSpeech = () => {
  const [isPlaying, setIsPlaying] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const synth = window.speechSynthesis;
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);

  useEffect(() => {
    return () => {
      // Cleanup on unmount
      if (synth) synth.cancel();
    };
  }, [synth]);

  const speak = useCallback((text: string) => {
    if (!synth) return;
    
    // Cancel any current speech
    synth.cancel();

    const utterance = new SpeechSynthesisUtterance(text);
    
    // Choose the best voice (neural if possible)
    const voices = synth.getVoices();
    const premiumVoice = voices.find(v => v.name.includes("Google") || v.name.includes("Neural")) || voices[0];
    if (premiumVoice) utterance.voice = premiumVoice;

    utterance.onstart = () => {
      setIsPlaying(true);
      setIsPaused(false);
    };

    utterance.onend = () => {
      setIsPlaying(false);
      setIsPaused(false);
    };

    utterance.onerror = (e) => {
      console.error("Speech Synthesis Error:", e);
      setIsPlaying(false);
      setIsPaused(false);
    };

    utteranceRef.current = utterance;
    synth.speak(utterance);
  }, [synth]);

  const pause = useCallback(() => {
    if (synth && isPlaying && !isPaused) {
      synth.pause();
      setIsPaused(true);
    }
  }, [synth, isPlaying, isPaused]);

  const resume = useCallback(() => {
    if (synth && isPaused) {
      synth.resume();
      setIsPaused(false);
    }
  }, [synth, isPaused]);

  const stop = useCallback(() => {
    if (synth) {
      synth.cancel();
      setIsPlaying(false);
      setIsPaused(false);
    }
  }, [synth]);

  return {
    speak,
    pause,
    resume,
    stop,
    isPlaying,
    isPaused
  };
};
