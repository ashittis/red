#!/usr/bin/env python3
"""Step 0.5 — pull speech audio from a video URL and transcribe Tamil to text.

For Tier B speeches that exist only as video/audio (Kalaignar TV, official DMK
channel). Uses yt-dlp for audio + Whisper for Tamil ASR. Review the transcript —
ASR on political Tamil with proper nouns is imperfect.

  python scripts/acquire/transcribe.py \
      --url "https://youtu.be/XXXX" \
      --dest data/raw/speeches --title "Stalin Independence Day 2023" \
      --provenance "youtube/KalaignarTV" --whisper-model medium
"""
import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.scripts.acquire.metadata import write_metadata  # noqa: E402


def _download_audio(url: str, out_dir: Path) -> Path:
    import yt_dlp

    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
        "quiet": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    return next(out_dir.glob(f"{info['id']}.*"))


def _transcribe(audio_path: Path, model_name: str, language: str) -> str:
    import whisper

    model = whisper.load_model(model_name)
    lang = {"ta": "ta", "en": "en"}.get(language)  # mixed -> autodetect (None)
    result = model.transcribe(str(audio_path), language=lang)
    return result["text"].strip()


def main():
    ap = argparse.ArgumentParser(description="Video URL -> Tamil/English transcript.")
    ap.add_argument("--url", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--provenance", required=True)
    ap.add_argument("--language", default="ta", choices=["ta", "en", "mixed"])
    ap.add_argument("--whisper-model", default="medium",
                    help="tiny/base/small/medium/large — bigger = better Tamil, slower")
    ap.add_argument("--type", default="speech")
    args = ap.parse_args()

    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        audio = _download_audio(args.url, Path(tmp))
        print(f"  downloaded audio: {audio.name}")
        text = _transcribe(audio, args.whisper_model, args.language)

    stem = "".join(c if c.isalnum() else "_" for c in args.title).strip("_").lower()[:50]
    txt_path = dest / f"{stem}.txt"
    txt_path.write_text(text, encoding="utf-8")
    write_metadata(
        txt_path, source_type=args.type, title=args.title, language=args.language,
        provenance=args.provenance,
        extra={"asr": f"whisper-{args.whisper_model}", "source_url": args.url},
    )
    print(f"  wrote {txt_path.name} ({len(text)} chars). REVIEW the transcript.")


if __name__ == "__main__":
    main()
