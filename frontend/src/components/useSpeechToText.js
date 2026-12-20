import { useEffect, useRef, useState } from 'react';
import { apiRequest } from '../api/auth.js';

const MAX_RECORDING_MS = 45000;
const MAX_AUDIO_BYTES = 8 * 1024 * 1024;
const RECORDING_TYPES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/ogg',
  'audio/mp4',
];

function spokenInteger(transcript) {
  const numeric = transcript.match(/\b\d+\b/);
  if (numeric) return numeric[0];
  const words = transcript.toLowerCase().match(/\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred)(?:\s+(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred))*\b/);
  if (!words?.length) return '';
  const values = {
    zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7,
    eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, thirteen: 13,
    fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18,
    nineteen: 19, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60,
    seventy: 70, eighty: 80, ninety: 90,
  };
  let current = 0;
  for (const word of words[0].split(/\s+/)) {
    if (word === 'hundred') current = (current || 1) * 100;
    else if (values[word] >= 20) current += values[word];
    else if (current >= 20) current += values[word];
    else current = values[word];
  }
  return String(current);
}

function spokenPinCode(transcript) {
  const numeric = transcript.replace(/\D/g, '');
  if (numeric.length === 6) return numeric;
  const digitWords = {
    zero: '0', one: '1', two: '2', three: '3', four: '4', five: '5',
    six: '6', seven: '7', eight: '8', nine: '9', oh: '0',
  };
  const spokenDigits = transcript.toLowerCase().match(/\b(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)\b/g);
  if (spokenDigits?.length === 6) return spokenDigits.map((word) => digitWords[word]).join('');
  const integer = spokenInteger(transcript);
  return /^\d{6}$/.test(integer) ? integer : '';
}

function audioExtension(mimeType) {
  if (mimeType.includes('ogg')) return 'ogg';
  if (mimeType.includes('mp4')) return 'm4a';
  if (mimeType.includes('wav')) return 'wav';
  return 'webm';
}

export default function useSpeechToText({
  value,
  onChange,
  onRecognized,
  onFormFields,
  replace = false,
  numberOnly = false,
  pinCode = false,
  mode = 'transcription',
}) {
  const [recording, setRecording] = useState(false);
  const [starting, setStarting] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState('');
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [canRetry, setCanRetry] = useState(false);
  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const lastAudioRef = useRef(null);
  const lastDurationRef = useRef(0);
  const lastTranscriptRef = useRef('');
  const startedAtRef = useRef(0);
  const cancelledRef = useRef(false);
  const mountedRef = useRef(false);
  const startingRef = useRef(false);
  const timerRef = useRef(null);
  const limitTimerRef = useRef(null);
  const speechIdRef = useRef(`speech-${Math.random().toString(36).slice(2)}`);
  const valueRef = useRef(value);
  const onChangeRef = useRef(onChange);
  const onRecognizedRef = useRef(onRecognized);
  const onFormFieldsRef = useRef(onFormFields);
  valueRef.current = value;
  onChangeRef.current = onChange;
  onRecognizedRef.current = onRecognized;
  onFormFieldsRef.current = onFormFields;

  const supported = typeof navigator !== 'undefined'
    && Boolean(navigator.mediaDevices?.getUserMedia)
    && typeof window !== 'undefined'
    && typeof window.MediaRecorder === 'function';

  function releaseStream() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancelledRef.current = true;
      window.clearInterval(timerRef.current);
      window.clearTimeout(limitTimerRef.current);
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop();
      }
      releaseStream();
    };
  }, []);

  useEffect(() => {
    const cancelForOtherField = (event) => {
      if (event.detail !== speechIdRef.current) cancel();
    };
    window.addEventListener('donatebridge:speech-started', cancelForOtherField);
    return () => window.removeEventListener('donatebridge:speech-started', cancelForOtherField);
  });

  async function extractForm(transcript) {
    const result = await apiRequest('/api/voice/extract-form/', {
      method: 'POST',
      data: { transcript },
    });
    onFormFieldsRef.current?.(result.fields || {});
  }

  async function uploadRecording(audio, durationMs) {
    if (!audio || !audio.size) {
      setError('The recording is empty. Try again or enter the text manually.');
      setCanRetry(false);
      return;
    }
    if (audio.size > MAX_AUDIO_BYTES) {
      setError('The recording is larger than 8 MB. Record a shorter message or enter the text manually.');
      setCanRetry(false);
      return;
    }
    lastAudioRef.current = audio;
    lastDurationRef.current = Math.min(Math.max(durationMs, 1), MAX_RECORDING_MS);
    lastTranscriptRef.current = '';
    setCanRetry(true);
    setProcessing(true);
    setError('');
    try {
      const upload = new FormData();
      upload.append('audio', audio, `voice-recording.${audioExtension(audio.type)}`);
      upload.append('duration_ms', String(lastDurationRef.current));
      const result = await apiRequest('/api/voice/transcribe/', {
        method: 'POST',
        data: upload,
      });
      const transcript = typeof result.transcript === 'string' ? result.transcript.trim() : '';
      if (!transcript) {
        setError('No speech was detected. Try recording again or enter the text manually.');
        return;
      }
      lastTranscriptRef.current = transcript;
      if (mode === 'form') {
        onChangeRef.current(transcript);
        try {
          await extractForm(transcript);
        } catch (requestError) {
          setError(`${requestError.message} Your transcript is preserved; retry the suggestions or edit the fields manually.`);
          return;
        }
      } else {
        const recognized = pinCode ? spokenPinCode(transcript) : numberOnly ? spokenInteger(transcript) : transcript;
        if (numberOnly && !recognized) {
          setError(pinCode
            ? 'Could not identify a six-digit PIN code. Please enter it manually.'
            : 'Could not identify a number. Please enter the quantity manually.');
          return;
        }
        const current = valueRef.current;
        const separator = current && !/\s$/.test(current) ? ' ' : '';
        // A PIN is a complete six-digit value, so appending a transcript to
        // existing digits would create an invalid address value.
        onChangeRef.current(pinCode || replace ? recognized : `${current}${separator}${recognized}`);
        onRecognizedRef.current?.(transcript);
      }
    } catch (requestError) {
      setError(`${requestError.message} The recording is preserved so you can retry.`);
    } finally {
      if (mountedRef.current) setProcessing(false);
    }
  }

  async function start() {
    if (!supported) {
      setError('Audio recording is not supported in this browser. You can type in this field instead.');
      return;
    }
    if (startingRef.current || recording) return;
    window.dispatchEvent(new CustomEvent('donatebridge:speech-started', { detail: speechIdRef.current }));
    startingRef.current = true;
    cancelledRef.current = false;
    chunksRef.current = [];
    setError('');
    setRecordingSeconds(0);
    setStarting(true);
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (cancelledRef.current || !mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      const mimeType = RECORDING_TYPES.find((type) => window.MediaRecorder.isTypeSupported(type));
      if (!mimeType) {
        stream.getTracks().forEach((track) => track.stop());
        setError('This browser does not support a compatible recording format. You can type in this field instead.');
        return;
      }
      const recorder = new window.MediaRecorder(stream, { mimeType });
      recorderRef.current = recorder;
      streamRef.current = stream;
      startedAtRef.current = Date.now();
      recorder.ondataavailable = (event) => {
        if (event.data?.size) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        cancelledRef.current = true;
        chunksRef.current = [];
        window.clearInterval(timerRef.current);
        window.clearTimeout(limitTimerRef.current);
        if (mountedRef.current) setError('The recording failed. Check your microphone and try again.');
        releaseStream();
        if (mountedRef.current) setRecording(false);
      };
      recorder.onstop = () => {
        window.clearTimeout(limitTimerRef.current);
        const durationMs = Date.now() - startedAtRef.current;
        const type = recorder.mimeType || chunksRef.current[0]?.type || mimeType;
        const audio = new Blob(chunksRef.current, { type });
        chunksRef.current = [];
        recorderRef.current = null;
        releaseStream();
        if (!mountedRef.current || cancelledRef.current) return;
        setRecording(false);
        void uploadRecording(audio, durationMs);
      };
      recorder.start(250);
      setRecording(true);
      timerRef.current = window.setInterval(() => {
        if (mountedRef.current) {
          setRecordingSeconds(Math.min(Math.floor((Date.now() - startedAtRef.current) / 1000), 45));
        }
      }, 250);
      limitTimerRef.current = window.setTimeout(() => {
        if (mountedRef.current) setError('The 45-second recording limit was reached; processing the recording.');
        if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
      }, MAX_RECORDING_MS);
    } catch (recordingError) {
      stream?.getTracks().forEach((track) => track.stop());
      releaseStream();
      if (!mountedRef.current) return;
      if (recordingError.name === 'NotAllowedError' || recordingError.name === 'PermissionDeniedError') {
        setError('Microphone access was denied. Allow microphone access in browser settings or type instead.');
      } else if (recordingError.name === 'NotFoundError' || recordingError.name === 'DevicesNotFoundError') {
        setError('No microphone was found. Check your device or type instead.');
      } else if (recordingError.name === 'NotReadableError' || recordingError.name === 'TrackStartError') {
        setError('The microphone is unavailable or in use by another application. Close other audio apps and try again.');
      } else {
        setError('Could not start audio recording. Check microphone permissions or type instead.');
      }
    } finally {
      startingRef.current = false;
      if (mountedRef.current) setStarting(false);
    }
  }

  function stop() {
    if (recorderRef.current?.state === 'recording') recorderRef.current.stop();
    window.clearInterval(timerRef.current);
    setRecording(false);
  }

  function cancel() {
    cancelledRef.current = true;
    window.clearInterval(timerRef.current);
    window.clearTimeout(limitTimerRef.current);
    chunksRef.current = [];
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    recorderRef.current = null;
    releaseStream();
    setRecording(false);
    setProcessing(false);
    setError('');
  }

  async function retry() {
    if (mode === 'form' && lastTranscriptRef.current) {
      setProcessing(true);
      setError('');
      try {
        await extractForm(lastTranscriptRef.current);
      } catch (requestError) {
        setError(`${requestError.message} Your transcript is preserved; retry the suggestions or edit the fields manually.`);
      } finally {
        if (mountedRef.current) setProcessing(false);
      }
      return;
    }
    await uploadRecording(lastAudioRef.current, lastDurationRef.current);
  }

  return {
    supported,
    recording,
    starting,
    processing,
    error,
    recordingSeconds,
    canRetry,
    start,
    stop,
    cancel,
    retry,
  };
}
