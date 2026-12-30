import { useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n';
import { audioUrl } from '../services/api';
import { Icon } from './Icon';

/** Plays an approved recording served by the backend (/audio/...). */
export function AudioPlayer({ reference, label }: { reference: string; label?: string }) {
  const { t } = useI18n();
  const url = audioUrl(reference);
  if (!url) return null;
  return <div className="audio-player"><span className="audio-player__label"><Icon name="ear" size={16} /> {label ?? t('media.recording')}</span><audio controls preload="none" src={url} dir="ltr">{t('media.cannotPlay')}</audio></div>;
}

interface RecorderProps { onRecorded: (blob: Blob) => void; disabled?: boolean; busy?: boolean }

/**
 * Microphone recording with MediaRecorder. Records compressed Opus (WebM/Ogg) where the browser
 * supports it, mono, so the upload is small; the server transcribes it.
 */
export function Recorder({ onRecorded, disabled, busy }: RecorderProps) {
  const { t } = useI18n();
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState('');
  const [seconds, setSeconds] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const timer = useRef<number | null>(null);
  const supported = typeof window !== 'undefined' && 'MediaRecorder' in window && !!navigator.mediaDevices?.getUserMedia;

  useEffect(() => () => { recorderRef.current?.stream.getTracks().forEach(t => t.stop()); if (timer.current) window.clearInterval(timer.current); }, []);

  async function start() {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t));
      // 32 kbit/s Opus is plenty for speech recognition and keeps the upload small.
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType, audioBitsPerSecond: 32000 } : { audioBitsPerSecond: 32000 });
      chunks.current = [];
      recorder.ondataavailable = event => { if (event.data.size) chunks.current.push(event.data); };
      recorder.onstop = () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunks.current, { type: recorder.mimeType || 'audio/webm' });
        if (blob.size > 1024) onRecorded(blob); else setError(t('media.recordingEmpty'));
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true); setSeconds(0);
      timer.current = window.setInterval(() => setSeconds(s => s + 1), 1000);
    } catch { setError(t('media.micRefused')); }
  }

  function stop() {
    recorderRef.current?.stop();
    setRecording(false);
    if (timer.current) { window.clearInterval(timer.current); timer.current = null; }
  }

  if (!supported) return <p className="inline-note">{t('media.recordingUnsupported')}</p>;
  return <div className="recorder">
    {busy && !recording ? <button type="button" className="button button--outline" disabled><span className="spinner spinner--inline" aria-hidden="true" /> {t('media.processingRecording')}</button>
      : recording
      ? <button type="button" className="button button--primary" onClick={stop}><Icon name="stop" size={16} /> {t('media.stopRecording', { n: seconds })}</button>
      : <button type="button" className="button button--outline" onClick={() => void start()} disabled={disabled}><Icon name="mic" size={16} /> {t('media.record')}</button>}
    {error && <small className="form-error">{error}</small>}
  </div>;
}
