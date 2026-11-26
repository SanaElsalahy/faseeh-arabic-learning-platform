import { useEffect, useRef, useState } from 'react';
import { useI18n } from '../i18n';
import { api, audioUrl } from '../services/api';
import { Icon } from './Icon';

/** Plays an approved recording served by the backend (/audio/...). */
export function AudioPlayer({ reference, label }: { reference: string; label?: string }) {
  const { t } = useI18n();
  const url = audioUrl(reference);
  if (!url) return null;
  return <div className="audio-player"><span className="audio-player__label"><Icon name="ear" size={16} /> {label ?? t('media.recording')}</span><audio controls preload="none" src={url} dir="ltr">{t('media.cannotPlay')}</audio></div>;
}

function pickVoice(hints: string[]): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  for (const hint of hints) {
    const voice = voices.find(v => v.lang?.toLowerCase().startsWith(hint.toLowerCase()));
    if (voice) return voice;
  }
  return null;
}

/** Speech speed chosen in Settings (kept in this browser). */
export function storedRate(): number {
  try { const value = Number(window.localStorage.getItem('faseeh.ttsRate')); return value >= 0.5 && value <= 1.5 ? value : 0.9; }
  catch { return 0.9; }
}

/** Browser text-to-speech (TEXT_TO_SPEECH_PROVIDER=browser). Shows a notice when no Arabic voice exists. */
export function TtsButton({ text, rate, label }: { text: string; rate?: number; label?: string }) {
  const { t } = useI18n();
  const speed = rate ?? storedRate();
  const [speaking, setSpeaking] = useState(false);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => () => { window.speechSynthesis?.cancel(); }, []);

  async function speak() {
    if (!('speechSynthesis' in window)) { setNotice(t('media.ttsUnsupported')); return; }
    setBusy(true); setNotice('');
    try {
      const requestSpec = await api.tts(text, speed);
      const voice = pickVoice(requestSpec.voice_hints);
      if (!voice) setNotice(t('media.noArabicVoice'));
      const utterance = new SpeechSynthesisUtterance(requestSpec.text);
      utterance.lang = requestSpec.language; utterance.rate = requestSpec.rate;
      if (voice) utterance.voice = voice;
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => { setSpeaking(false); setNotice(t('media.ttsFailed')); };
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
      setSpeaking(true);
    } catch { setNotice(t('media.ttsFailed')); }
    finally { setBusy(false); }
  }

  return <div className="tts-control">
    {speaking
      ? <button type="button" className="button button--outline button--small" onClick={() => { window.speechSynthesis.cancel(); setSpeaking(false); }}><Icon name="stop" size={15} /> {t('media.stop')}</button>
      : <button type="button" className="button button--outline button--small" onClick={() => void speak()} disabled={busy}><Icon name="play" size={15} /> {label ?? t('media.listen')}</button>}
    {notice && <small className="tts-control__notice">{notice}</small>}
  </div>;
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
