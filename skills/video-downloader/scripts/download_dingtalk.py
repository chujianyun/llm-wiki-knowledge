#!/usr/bin/env python3
"""Download an exported DingTalk VOD MPEG-TS playlist; needs ffmpeg and ffprobe."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


def read_manifest(path):
    """Accept raw m3u8 or the complete Network.getResponseBody result as JSON."""
    text = Path(path).read_text(encoding="utf-8-sig")
    if text.lstrip().startswith("{"):
        result = json.loads(text)
        text = result["body"]
        if result.get("base64Encoded"):
            text = base64.b64decode(text, validate=True).decode("utf-8-sig")
    return text


def parse_manifest(text, base_url):
    if urlsplit(base_url).scheme not in ("http", "https"):
        raise ValueError("--base-url must be the original HTTP(S) playlist URL")
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not lines or lines[0] != "#EXTM3U" or "#EXT-X-ENDLIST" not in lines:
        raise ValueError("Expected a complete VOD playlist with EXT-X-ENDLIST")
    unsupported = ("#EXT-X-KEY:", "#EXT-X-MAP:", "#EXT-X-BYTERANGE:",
                   "#EXT-X-STREAM-INF:", "#EXT-X-DISCONTINUITY", "#EXT-X-GAP")
    segments, duration = [], None
    for line in lines[1:]:
        if line.startswith(unsupported):
            raise ValueError("This helper supports continuous, unencrypted MPEG-TS VOD only")
        if line.startswith("#EXTINF:"):
            if duration is not None:
                raise ValueError("Missing segment URL")
            duration = float(line.split(":", 1)[1].split(",", 1)[0])
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError("Invalid segment duration")
        elif not line.startswith("#"):
            url = urljoin(base_url, line)
            if duration is None or urlsplit(url).scheme not in ("http", "https"):
                raise ValueError("Invalid segment URL or missing EXTINF")
            if not urlsplit(url).path.lower().endswith(".ts"):
                raise ValueError("Expected MPEG-TS segments")
            segments.append((url, duration))
            duration = None
    if not segments or duration is not None:
        raise ValueError("Empty or incomplete playlist")
    return segments


def fetch_segment(url, destination, referer=None):
    headers = {"User-Agent": "Mozilla/5.0"}
    if referer:
        headers["Referer"] = referer
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=40) as response:
                data = response.read()
                expected = response.headers.get("Content-Length")
                if not data or (expected and len(data) != int(expected)):
                    raise ValueError("Incomplete response")
                # Reject HTML error pages that some CDNs return with HTTP 200.
                if len(data) % 188 or any(data[i] != 0x47 for i in range(0, len(data), 188)):
                    raise ValueError("Response is not a complete MPEG-TS segment")
            destination.write_bytes(data)
            return destination
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise RuntimeError("Segment access expired or denied; export a fresh playback playlist") from None
            if attempt == 2:
                raise RuntimeError(f"Segment HTTP error {exc.code}") from None
        except (OSError, URLError, IncompleteRead, ValueError):
            if attempt == 2:
                raise RuntimeError("Segment download failed after three attempts") from None
        time.sleep(attempt + 1)


def verify_video(path, expected_duration):
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height", "-of", "json", str(path)
    ], check=True, capture_output=True, text=True)
    info = json.loads(probe.stdout)
    duration = float(info["format"]["duration"])
    if not math.isfinite(duration) or abs(duration - expected_duration) > max(2, expected_duration * 0.005):
        raise ValueError("Output duration does not match the complete playlist")
    types = {stream["codec_type"] for stream in info["streams"]}
    if "video" not in types:
        raise ValueError("Output has no video track")
    return info


def download(manifest, base_url, output, workers=6, referer=None):
    segments = parse_manifest(read_manifest(manifest), base_url)
    for executable in ("ffmpeg", "ffprobe"):
        if not shutil.which(executable):
            raise ValueError(f"Missing {executable}; install ffmpeg first")
    output = Path(output).expanduser().absolute()
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output filename must end in .mp4")
    if output.exists():
        raise FileExistsError("Output already exists; choose another filename")
    if not 1 <= workers <= 16:
        raise ValueError("--workers must be between 1 and 16")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Same filesystem allows publishing the verified result without overwriting.
    with tempfile.TemporaryDirectory(prefix=".dingtalk-download-", dir=output.parent) as tmp:
        tmp = Path(tmp)
        def fetch(item):
            index, (url, _) = item
            return fetch_segment(url, tmp / f"{index:06}.ts", referer)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            parts = []
            for part in pool.map(fetch, enumerate(segments)):
                parts.append(part)
                print(f"Downloaded {len(parts)}/{len(segments)}", flush=True)
        combined = tmp / "combined.ts"
        with combined.open("wb") as target:
            for part in parts:
                with part.open("rb") as source:
                    shutil.copyfileobj(source, target)
        candidate = tmp / "video.mp4"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-n",
            "-i", str(combined), "-map", "0:v:0", "-map", "0:a?", "-c", "copy",
            "-movflags", "+faststart", str(candidate)
        ], check=True)
        info = verify_video(candidate, sum(duration for _, duration in segments))
        os.link(candidate, output)
    print(f"Saved: {output}")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if not any(s["codec_type"] == "audio" for s in info["streams"]):
        print("Source has no audio track; confirm whether a silent video was expected.")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Local .m3u8 or CDP response .json")
    parser.add_argument("--base-url", required=True, help="Original playlist URL, for relative segments")
    parser.add_argument("--output", required=True, help="Destination .mp4; existing files are never overwritten")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--referer", help="Only if required by the observed playback request")
    args = parser.parse_args()
    try:
        download(args.manifest, args.base_url, args.output, args.workers, args.referer)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Download failed: {exc}\n")


if __name__ == "__main__":
    main()
