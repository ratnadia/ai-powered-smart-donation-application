import { useEffect, useRef, useState } from 'react';
import { apiRequest } from '../api/auth.js';

const IMAGE_TYPES = new Set(['image/jpeg', 'image/png']);
const MAX_IMAGE_SIZE = 5 * 1024 * 1024;

export default function ImageAnalysisPanel({ role, onImageChange, onSuggestions }) {
  const uploadRef = useRef(null);
  const cameraRef = useRef(null);
  const videoRef = useRef(null);
  const [image, setImage] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [analyzing, setAnalyzing] = useState(false);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraStarting, setCameraStarting] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [detections, setDetections] = useState([]);
  const [suggestions, setSuggestions] = useState([]);

  useEffect(() => {
    if (!image) {
      setPreviewUrl('');
      return undefined;
    }
    const url = URL.createObjectURL(image);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  useEffect(() => {
    if (!cameraOpen) return undefined;
    let active = true;
    let stream;

    async function startCamera() {
      if (!navigator.mediaDevices?.getUserMedia) {
        setError('Live camera capture is not supported by this browser. You can upload a photo instead.');
        setCameraOpen(false);
        return;
      }

      setCameraStarting(true);
      setError('');
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' } },
          audio: false,
        });
        if (!active) {
          stream.getTracks().forEach((track) => track.stop());
          return;
        }
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      } catch (cameraError) {
        if (active) {
          if (cameraError.name === 'NotAllowedError' || cameraError.name === 'PermissionDeniedError') {
            setError('Camera permission was denied. Allow camera access in your browser settings or upload a photo.');
          } else if (cameraError.name === 'NotFoundError' || cameraError.name === 'DevicesNotFoundError') {
            setError('No camera was found on this device. You can upload a photo instead.');
          } else if (cameraError.name === 'NotReadableError' || cameraError.name === 'TrackStartError') {
            setError('The camera is unavailable or being used by another application. Close other camera apps and try again.');
          } else {
            setError('The camera could not be started. Check browser permissions and try uploading a photo instead.');
          }
          setCameraOpen(false);
        }
      } finally {
        if (active) setCameraStarting(false);
      }
    }

    startCamera();
    return () => {
      active = false;
      stream?.getTracks().forEach((track) => track.stop());
      if (videoRef.current) videoRef.current.srcObject = null;
    };
  }, [cameraOpen]);

  function chooseImage(event) {
    const selected = event.target.files?.[0];
    event.target.value = '';
    if (!selected) return;
    setMessage('');
    setError('');
    setDetections([]);
    setSuggestions([]);
    if (!IMAGE_TYPES.has(selected.type)) {
      setError('Choose a JPG or PNG image.');
      return;
    }
    if (selected.size > MAX_IMAGE_SIZE) {
      setError('The image must be 5 MB or smaller.');
      return;
    }
    setImage(selected);
    onImageChange?.(selected);
  }

  function openCapture() {
    setMessage('');
    setError('');
    const mobileDevice = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)
      || (navigator.maxTouchPoints > 1 && /Macintosh/i.test(navigator.userAgent));
    if (mobileDevice) {
      cameraRef.current?.click();
      return;
    }
    setCameraOpen(true);
  }

  function retakePhoto() {
    setMessage('');
    setError('');
    setCameraOpen(true);
  }

  function takePhoto() {
    const video = videoRef.current;
    if (!video?.videoWidth || !video.videoHeight) {
      setError('The camera is not ready yet. Please wait a moment and try again.');
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) {
      setError('The photo could not be captured. Please try again.');
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) {
        setError('The photo could not be captured. Please try again.');
        return;
      }
      const photo = new File([blob], `camera-photo-${Date.now()}.jpg`, { type: 'image/jpeg' });
      if (photo.size > MAX_IMAGE_SIZE) {
        setError('The captured image is larger than 5 MB. Move closer or use Upload Photo to choose a smaller image.');
        return;
      }
      setImage(photo);
      onImageChange?.(photo);
      setMessage('');
      setError('');
      setSuggestions([]);
      setCameraOpen(false);
    }, 'image/jpeg', 0.9);
  }

  function removeImage() {
    setImage(null);
    setMessage('');
    setError('');
    setDetections([]);
    setSuggestions([]);
    onImageChange?.(null);
  }

  async function analyze() {
    if (!image || analyzing) return;
    setAnalyzing(true);
    setMessage('');
    setError('');
    setDetections([]);
    setSuggestions([]);
    try {
      const upload = new FormData();
      upload.append('image', image);
      upload.append('purpose', role === 'NGO' ? 'requirement' : 'donation');
      const result = await apiRequest('/api/donations/analyze-image/', {
        method: 'POST',
        data: upload,
      });
      setDetections(Array.isArray(result.detected_objects) ? result.detected_objects : []);
      if (!Array.isArray(result.items) || result.items.length === 0) {
        setError(
          result.detected_objects?.length
            ? 'Visible objects did not match the existing donation catalog. Select the item and category manually.'
            : 'No supported donation item could be identified. Select the item and category manually.',
        );
        return;
      }
      setSuggestions(result.items);
      onSuggestions(result.items);
      setMessage(`${result.model || 'Gemini'} analysis populated editable suggestions. Review every field before submitting.`);
    } catch (requestError) {
      setError(requestError.message || 'Image analysis failed. You can continue by entering the details manually.');
    } finally {
      setAnalyzing(false);
    }
  }

  return (
    <section className="portal-photo-first field-full" aria-labelledby={`photo-title-${role.toLowerCase()}`}>
      <div className="portal-photo-heading">
        <div>
          <h3 id={`photo-title-${role.toLowerCase()}`}>{role === 'NGO' ? 'Add a reference photo' : 'Add an item photo'}</h3>
          <p>Optional. You can analyse a photo or skip this and enter the details yourself.</p>
        </div>
        <div className="portal-photo-actions">
          <button type="button" className="button-subtle" onClick={openCapture} disabled={analyzing || cameraStarting}>
            Capture Photo
          </button>
          <button type="button" className="button-subtle" onClick={() => uploadRef.current?.click()} disabled={analyzing}>
            Upload Photo
          </button>
        </div>
      </div>
      <input ref={cameraRef} className="portal-visually-hidden" type="file" accept="image/*" capture="environment" onChange={chooseImage} tabIndex={-1} aria-label="Capture an item photo" />
      <input ref={uploadRef} className="portal-visually-hidden" type="file" accept="image/*" onChange={chooseImage} tabIndex={-1} aria-label="Upload an item photo" />
      {cameraOpen && (
        <div className="portal-camera-backdrop" role="presentation">
          <section className="portal-camera-dialog" role="dialog" aria-modal="true" aria-labelledby={`camera-title-${role.toLowerCase()}`}>
            <h3 id={`camera-title-${role.toLowerCase()}`}>Take a photo</h3>
            <p>Position the item in the camera view, then take your photo.</p>
            <video ref={videoRef} className="portal-camera-preview" autoPlay playsInline muted aria-label="Live camera preview" />
            {cameraStarting && <p role="status">Starting camera…</p>}
            <div className="portal-camera-actions">
              <button type="button" onClick={takePhoto} disabled={cameraStarting}>Take Photo</button>
              <button type="button" className="button-subtle" onClick={() => setCameraOpen(false)}>Cancel</button>
            </div>
          </section>
        </div>
      )}
      {image ? (
        <div className="portal-photo-preview">
          {previewUrl && <img src={previewUrl} alt="Selected item preview" />}
          <div className="portal-photo-preview-details">
            <strong>{image.name}</strong>
            <span>JPG or PNG · up to 5 MB</span>
          </div>
          <div className="portal-photo-preview-actions">
            <button type="button" className="button-subtle" onClick={() => uploadRef.current?.click()} disabled={analyzing}>Replace Image</button>
            <button type="button" className="button-subtle" onClick={retakePhoto} disabled={analyzing}>Retake Photo</button>
            <button type="button" className="button-subtle" onClick={removeImage} disabled={analyzing}>Remove Image</button>
            <button type="button" onClick={analyze} disabled={analyzing}>
              {analyzing ? 'Analysing…' : 'Analyse Image'}
            </button>
          </div>
        </div>
      ) : (
        <p className="portal-photo-empty">Capture an item or select a JPG/PNG image. Your image is only analysed when you choose Analyse Image.</p>
      )}
      {suggestions.length > 0 && (
        <div className="portal-detection-results" aria-live="polite">
          <strong>Detected item suggestions</strong>
          <ul>
            {suggestions.map((suggestion, index) => (
              <li key={`${suggestion.catalog_item}-${index}`}>
                <span>{suggestion.catalog_item_name}{suggestion.quantity ? ` · ${suggestion.quantity} ${suggestion.unit}` : ''}</span>
                <button type="button" className="button-subtle" onClick={() => onSuggestions([suggestion])}>
                  Use suggestion
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!suggestions.length && detections.length > 0 && (
        <div className="portal-detection-results" aria-live="polite">
          <strong>Visible objects</strong>
          <ul>{detections.map((detection, index) => <li key={`${detection.label}-${index}`}>{detection.label}</li>)}</ul>
        </div>
      )}
      {analyzing && <p className="portal-notice" role="status">Analysing the image…</p>}
      {message && <p className="portal-ai-success" role="status">{message}</p>}
      {error && <p className="portal-error" role="alert">{error}</p>}
    </section>
  );
}
