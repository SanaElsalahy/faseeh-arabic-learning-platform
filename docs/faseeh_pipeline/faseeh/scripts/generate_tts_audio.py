"""Create model-voice audio with Azure Text-to-Speech for records that have no audio.

Needs:  pip install azure-cognitiveservices-speech
        set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION
Azure TTS is a paid service, so start with --limit 20 and listen before running more.
Check Azure's current terms for how generated audio may be used.
"""

import argparse
import os
import sys
from pathlib import Path

from common import AUDIO_DIR, DATA_DIR, PROCESSED_DIR, read_jsonl, write_jsonl

VOICES = {"male": "ar-SA-HamedNeural", "female": "ar-SA-ZariyahNeural"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", nargs="+", default=[str(PROCESSED_DIR / "sentences_barec.jsonl")])
    ap.add_argument("--voice", choices=VOICES, default="female")
    ap.add_argument("--levels", nargs="*", default=None, help="e.g. B2 C1 C2")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    import azure.cognitiveservices.speech as speechsdk
    cfg = speechsdk.SpeechConfig(subscription=os.environ["AZURE_SPEECH_KEY"],
                                 region=os.environ["AZURE_SPEECH_REGION"])
    cfg.speech_synthesis_voice_name = VOICES[args.voice]
    cfg.set_speech_synthesis_output_format(speechsdk.SpeechSynthesisOutputFormat.Audio24Khz48KBitRateMonoMp3)
    out_dir = AUDIO_DIR / "tts"
    out_dir.mkdir(parents=True, exist_ok=True)

    made = 0
    for rec_path in map(Path, args.records):
        records = read_jsonl(rec_path)
        for rec in records:
            if made >= args.limit:
                break
            if rec.get("audio") or (args.levels and rec.get("level") not in args.levels):
                continue
            target = out_dir / f"{rec['id']}.mp3"
            audio_cfg = speechsdk.audio.AudioOutputConfig(filename=str(target))
            result = speechsdk.SpeechSynthesizer(cfg, audio_cfg).speak_text_async(rec["arabic"]).get()
            if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
                print("Failed:", rec["id"], result.reason)
                continue
            rec["audio"] = f"audio/tts/{target.name}"
            rec["voice"] = VOICES[args.voice]
            made += 1
        write_jsonl(rec_path, records)
    print(f"Generated {made} audio files in {out_dir.relative_to(DATA_DIR.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
