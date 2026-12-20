import useSpeechToText from './useSpeechToText.js';

export default function SpeechTextField({
  label,
  value,
  onChange,
  maxLength,
  required = false,
  inputMode,
  pattern,
  placeholder,
  disabled = false,
  onRecognized,
  onFormFields,
  mode = 'transcription',
  inputType = 'textarea',
  pinCode = false,
  replace = false,
  showSpeechControls = true,
}) {
  const speech = useSpeechToText({
    value,
    onChange,
    onRecognized,
    onFormFields,
    replace,
    numberOnly: inputType === 'number' || pinCode,
    pinCode,
    mode,
  });
  const inputProps = {
    value,
    onChange: (event) => onChange(event.target.value),
    placeholder,
    disabled,
    maxLength,
    required,
    inputMode,
    pattern,
  };
  return (
    <div className={`portal-speech-field${inputType === 'textarea' ? ' field-full' : ''}`}>
      <label>{label}{inputType === 'textarea'
        ? <textarea {...inputProps} />
        : <input {...inputProps} type={inputType} min={inputType === 'number' ? '1' : undefined} step={inputType === 'number' ? '1' : undefined} />}</label>
      {showSpeechControls && <div className="portal-speech-actions">
        {speech.recording ? <>
          <button type="button" onClick={speech.stop} disabled={disabled}>Stop recording</button>
          <button type="button" className="button-subtle" onClick={speech.cancel} disabled={disabled}>Cancel recording</button>
        </> : (
          <button
            type="button"
            className="button-subtle"
            onClick={speech.start}
            disabled={disabled || speech.starting || speech.processing || !speech.supported}
            aria-label={`Record ${label}`}
          >
            🎙 Record
          </button>
        )}
        {speech.canRetry && speech.error && !speech.recording && (
          <button type="button" className="button-subtle" onClick={speech.retry} disabled={disabled || speech.processing}>
            {mode === 'form' ? 'Retry form suggestions' : 'Retry transcription'}
          </button>
        )}
        <span role={speech.recording || speech.processing ? 'status' : undefined}>
          {speech.recording
            ? `Recording… ${speech.recordingSeconds}s / 45s. Stop or cancel when finished.`
            : speech.starting
              ? 'Requesting microphone permission…'
            : speech.processing
              ? 'Sending audio securely for Gemini transcription…'
              : !speech.supported
                ? 'Audio recording is not supported in this browser; type instead.'
                : ''}
        </span>
      </div>}
      {speech.error && <p className="portal-error" role="alert">{speech.error}</p>}
    </div>
  );
}
