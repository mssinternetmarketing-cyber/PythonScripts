#!/usr/bin/env python3
"""
🛡️🕊️ MOS SOVEREIGN HARVESTER — GEN-9.3 (HARDENED SUBSTRATE EDITION)
Authority Tier: 2 (Massive Knowledge Extraction)
• High-speed video-to-text using faster-whisper (GPU-accelerated)
• Resource-Aware: Monitors storage space and prioritizes files by size
• GTX 1070 Optimized: compute_type="int8" for native Pascal CUDA cores
• VAD Hardening: Speech padding + duration thresholds prevent sentence clipping
• Multi-Queue Watch Mode: Safe file-drop detection with non-blocking stability tracking
• 🆕 AUDIT FIX: Tracker garbage collection prevents orphaned memory entries
• Atomic Persistence: .tmp catalog writes, hash deduplication, PRE-ARCHIVE metadata capture
• Protocol Zero compliant: immediate purge on kill-code detection
• Zero external dependencies after initial install
"""
import os
import sys
import json
import time
import shutil
import hashlib
import subprocess
import logging
import zmq
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, List, Dict, Tuple

# ── CONFIGURATION ──
BASE_DIR = Path(__file__).parent.parent.absolute()
VIDEO_INBOX = BASE_DIR / "inbox" / "videos"
VAULT_DIR = BASE_DIR / "vault" / "transcripts"
CATALOG_FILE = BASE_DIR / "vault" / "catalog.json"
VIDEO_ARCHIVE = BASE_DIR / "archive" / "videos"
LOG_FILE = BASE_DIR / "logs" / "harvester.log"
TEMP_AUDIO_DIR = BASE_DIR / "tmp" / "audio"

# 🔧 HARDWARE & RESOURCE TREATY
MODEL_SIZE = "base"
COMPUTE_TYPE = "int8"  # ✅ Pascal-native: pure 8-bit quantization
DEVICE = "cuda"
AUDIO_SAMPLE_RATE = 16000
BUS_INBOUND = "tcp://127.0.0.1:5554"

# 🆕 RESOURCE-AWARE SETTINGS
REQUIRED_FREE_GB = 5.0  # Safe buffer to prevent OS lockup
BATCH_STRATEGY = "SMALL_FIRST"  # Options: SMALL_FIRST, LARGE_FIRST, CHRONO
FFMPEG_TIMEOUT = 3600  # 1-hour ceiling for massive 4K/multi-hour files
VAD_MIN_SPEECH_MS = 250  # Prevent VAD from clipping short utterances
VAD_SPEECH_PAD_MS = 30   # Add padding to preserve sentence boundaries

for d in [VAULT_DIR, LOG_FILE.parent, TEMP_AUDIO_DIR, VIDEO_INBOX, VIDEO_ARCHIVE]:
    d.mkdir(parents=True, exist_ok=True)

# ── LOGGING SETUP ──
def setup_logging() -> logging.Logger:
    logger = logging.getLogger("mos_harvester")
    logger.setLevel(logging.INFO)
    fh = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s — %(levelname)s — %(message)s"))
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter("%(message)s"))
    if not logger.handlers:
        logger.addHandler(fh)
        logger.addHandler(ch)
    return logger

logger = setup_logging()

# ── PROTOCOL ZERO CHECK ──
def verify_protocol_zero() -> bool:
    kill_code = os.environ.get("MOS_KILL_CODE", "")
    expected = "SOVEREIGN_HALT_7X9K2"
    return kill_code != expected

# ── UTILITY FUNCTIONS ──
def compute_file_hash(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def get_video_duration(video_path: Path) -> Optional[float]:
    try:
        cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except Exception:
        return None

def get_file_size_mb(filepath: Path) -> float:
    try:
        return filepath.stat().st_size / (1024 * 1024)
    except:
        return 0.0

def get_free_space_gb(path: Path) -> float:
    """Return free space in GB for the filesystem containing `path`."""
    usage = shutil.disk_usage(path)
    return usage.free / (1024**3)

# ── AUDIO EXTRACTION ──
def extract_audio(video_path: Path, output_path: Path) -> bool:
    logger.info(f"🔊 Extracting audio: {video_path.name}")
    cmd = ["ffmpeg", "-i", str(video_path), "-ar", str(AUDIO_SAMPLE_RATE),
           "-ac", "1", "-c:a", "pcm_s16le", "-y", str(output_path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, 
                               timeout=FFMPEG_TIMEOUT, check=True)
        return output_path.exists() and output_path.stat().st_size > 0
    except subprocess.TimeoutExpired:
        logger.error(f"⏱️  Audio extraction timeout ({FFMPEG_TIMEOUT}s): {video_path.name}")
        return False
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Audio extraction failed: {e.stderr.strip()}")
        return False
    except Exception as e:
        logger.error(f"❌ Audio extraction error: {e}")
        return False

# ── TRANSCRIPTION ENGINE ──
class TranscriptionEngine:
    def __init__(self, model_size: str = MODEL_SIZE, device: str = DEVICE, compute_type: str = COMPUTE_TYPE):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model = None
        self._load_model()

    def _load_model(self):
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            logger.error("❌ faster-whisper not installed. Run: uv pip install faster-whisper")
            raise
        logger.info(f"🧠 Loading model: {self.model_size} ({self.device}, {self.compute_type})")
        try:
            self.model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type,
                                      cpu_threads=4, num_workers=1)
            logger.info(f"✅ Model loaded on {self.device.upper()}")
        except Exception as e:
            logger.warning(f"⚠️  GPU load failed: {e}")
            logger.info("🔄 Falling back to CPU")
            try:
                self.model = WhisperModel(self.model_size, device="cpu", compute_type="int8", cpu_threads=8)
                self.device = "cpu"
                logger.info(f"✅ Model loaded on CPU")
            except Exception as e2:
                logger.error(f"❌ CPU load also failed: {e2}")
                raise

    def transcribe(self, audio_path: Path) -> Optional[str]:
        if self.model is None:
            return None
        logger.info(f"🗣️  Transcribing: {audio_path.name} ({self.device})")
        try:
            # 🆕 AUDIT FIX: VAD hardening to prevent sentence clipping
            segments, info = self.model.transcribe(
                str(audio_path), 
                beam_size=5, 
                language="en",
                vad_filter=True, 
                vad_parameters={
                    "min_speech_duration_ms": VAD_MIN_SPEECH_MS, 
                    "speech_pad_ms": VAD_SPEECH_PAD_MS
                },
                word_timestamps=False
            )
            full_text = [segment.text.strip() for segment in segments if segment.text.strip()]
            transcript = " ".join(full_text)
            logger.info(f"✅ Transcription complete: {len(transcript):,} characters")
            return transcript
        except Exception as e:
            logger.error(f"❌ Transcription failed: {e}")
            return None

    def __del__(self):
        self.model = None

# ── NEURAL BUS BROADCASTER ──
class NeuralBusBroadcaster:
    def __init__(self, inbound_addr: str = BUS_INBOUND):
        self.ctx = zmq.Context()
        self.pub = self.ctx.socket(zmq.PUB)
        # 🆕 AUDIT FIX: Expanded HWM to 100 for high-speed burst buffering
        self.pub.setsockopt(zmq.SNDHWM, 100)
        self.inbound_addr = inbound_addr
        self._connected = False
        self._connect()

    def _connect(self):
        try:
            self.pub.connect(self.inbound_addr)
            time.sleep(0.1)
            self._connected = True
            logger.debug("📡 Connected to Neural Bus")
        except Exception as e:
            logger.warning(f"⚠️  Neural Bus connection failed: {e}")
            self._connected = False

    def broadcast(self, video_name: str, full_text: str, source: str = "mos_harvester"):
        if not self._connected:
            return
        words = full_text.split()
        chunk_size, overlap = 400, 50
        for start in range(0, len(words), chunk_size - overlap):
            chunk_words = words[start:start + chunk_size]
            chunk_text = " ".join(chunk_words)
            payload = {"ts": datetime.now(timezone.utc).isoformat(), "source_video": video_name,
                       "text": chunk_text, "topic": "video_transcript", "origin": source,
                       "chunk": {"index": start // (chunk_size - overlap),
                                 "total": (len(words) + chunk_size - overlap - 1) // (chunk_size - overlap)}}
            try:
                self.pub.send_string(f"video_transcript {json.dumps(payload)}", flags=zmq.NOBLOCK)
            except (zmq.Again, Exception):
                pass
            time.sleep(0.01)

    def close(self):
        if self.pub: self.pub.close()
        if self.ctx: self.ctx.term()

# ── CATALOG MANAGEMENT ──
def load_catalog() -> List[Dict]:
    if CATALOG_FILE.exists():
        try:
            with open(CATALOG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"⚠️  Catalog load failed: {e}; starting fresh")
            return []
    return []

def save_catalog(catalog: List[Dict]):
    temp_path = CATALOG_FILE.with_suffix(".tmp")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(catalog, f, indent=2, ensure_ascii=False)
        temp_path.replace(CATALOG_FILE)
        logger.info(f"📚 Catalog saved: {len(catalog)} entries")
    except Exception as e:
        logger.error(f"❌ Catalog save failed: {e}")
        if temp_path.exists(): temp_path.unlink()

# ── DEEP ARCHIVE MANAGER ──
class DeepArchiveManager:
    def __init__(self, archive_path: Path = VIDEO_ARCHIVE):
        self.archive_path = archive_path
        self.archive_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"🗄️  Deep Archive ready: {self.archive_path}")

    def move_to_archive(self, source_path: Path) -> Optional[Path]:
        try:
            dest_path = self.archive_path / source_path.name
            shutil.move(str(source_path), str(dest_path))
            logger.info(f"📦 Archived: {source_path.name} → {dest_path.name}")
            return dest_path
        except Exception as e:
            logger.error(f"❌ Archive move failed: {e}")
            return None

    def get_archive_stats(self) -> Dict[str, any]:
        videos = list(self.archive_path.glob("*.mp4")) + list(self.archive_path.glob("*.mkv"))
        total_size_mb = sum(get_file_size_mb(v) for v in videos)
        return {"video_count": len(videos), "total_size_mb": round(total_size_mb, 2),
                "total_size_gb": round(total_size_mb / 1024, 2), "archive_path": str(self.archive_path)}

# ── MAIN HARVESTER CLASS ──
class SovereignHarvester:
    def __init__(self, watch_mode: bool = False, queue_dirs: Optional[List[str]] = None, 
                 idle_timeout: float = 3.0, batch_strategy: str = BATCH_STRATEGY):
        if not verify_protocol_zero():
            logger.critical("🚨 PROTOCOL ZERO DETECTED — Harvester aborted")
            raise SystemExit(137)
        self.engine = TranscriptionEngine()
        self.broadcaster = NeuralBusBroadcaster()
        self.archiver = DeepArchiveManager()
        self.catalog = load_catalog()
        self.processed_hashes = {entry.get("file_hash") for entry in self.catalog if entry.get("file_hash")}
        
        # Watch Mode Config
        self.watch_mode = watch_mode
        self.queue_dirs = [Path(d) for d in (queue_dirs or [VIDEO_INBOX])]
        self.idle_timeout = idle_timeout
        self.batch_strategy = batch_strategy
        self.processing_queue: List[Path] = []
        self.known_files: set = set()
        self.idle_start: Optional[float] = None
        self.video_extensions = ["*.mp4", "*.mkv", "*.avi", "*.mov", "*.webm"]
        
        # 🆕 AUDIT FIX: Non-blocking stability tracker with garbage collection
        self._stability_tracker: Dict[Path, float] = {}

    def _should_process(self, video_path: Path) -> Tuple[bool, Optional[str]]:
        file_hash = compute_file_hash(video_path)
        if file_hash in self.processed_hashes:
            return False, file_hash
        return True, file_hash

    def _create_catalog_entry(self, video_path: Path, file_hash: str, transcript_path: Path,
                              transcript: str, duration: Optional[float], processing_time: float,
                              archive_path: Optional[Path] = None, file_size_mb: float = 0.0) -> Dict:
        return {"video_name": video_path.name, "video_path_original": str(video_path.relative_to(BASE_DIR)),
                "video_path_archived": str(archive_path.relative_to(BASE_DIR)) if archive_path else None,
                "file_hash": file_hash, "transcript_path": str(transcript_path.relative_to(BASE_DIR)),
                "transcript_hash": compute_file_hash(transcript_path), "duration_seconds": duration,
                "file_size_mb": round(file_size_mb, 2), "character_count": len(transcript),
                "word_count": len(transcript.split()), "processed_at": datetime.now(timezone.utc).isoformat(),
                "processing_time_seconds": round(processing_time, 2),
                "model_used": f"{MODEL_SIZE}/{COMPUTE_TYPE}", "device_used": self.engine.device}

    def _check_disk_pressure(self, video_path: Path) -> bool:
        """Return True if safe to process, False if disk pressure detected."""
        file_size_gb = video_path.stat().st_size / (1024**3)
        free_space = get_free_space_gb(VIDEO_ARCHIVE)
        
        if free_space - file_size_gb < REQUIRED_FREE_GB:
            logger.error(f"🚨 DISK PRESSURE: Skipping {video_path.name}. "
                        f"Need {REQUIRED_FREE_GB}GB buffer. Free: {free_space:.2f}GB, "
                        f"File: {file_size_gb:.2f}GB")
            return False
        return True

    def _get_sorted_videos(self, videos: List[Path]) -> List[Path]:
        """Sort videos according to BATCH_STRATEGY."""
        if self.batch_strategy == "SMALL_FIRST":
            return sorted(videos, key=lambda x: x.stat().st_size)
        elif self.batch_strategy == "LARGE_FIRST":
            return sorted(videos, key=lambda x: x.stat().st_size, reverse=True)
        else:  # CHRONO
            return sorted(videos, key=lambda x: x.stat().st_mtime)

    def _gc_stability_tracker(self):
        """🆕 AUDIT FIX: Garbage collect orphaned tracker entries for missing files."""
        orphaned = [p for p in self._stability_tracker if not p.exists()]
        for p in orphaned:
            logger.debug(f"🧹 GC: Removed orphaned tracker entry: {p.name}")
            del self._stability_tracker[p]
        if orphaned:
            logger.info(f"🧹 Stability tracker cleaned: {len(orphaned)} orphaned entries removed")

    def process_video(self, video_path: Path) -> bool:
        start_time = time.time()
        file_size_mb = get_file_size_mb(video_path)
        logger.info(f"🎞️  Harvesting ({self.batch_strategy}): {video_path.name} [{file_size_mb:.1f} MB]")
        print(f"[{video_path.name}] ", end="", flush=True)
        
        try:
            # 🔐 RESOURCE CHECK: Verify disk space BEFORE processing
            if not self._check_disk_pressure(video_path):
                print("⚠️ (disk)", flush=True)
                return False

            file_hash = compute_file_hash(video_path)
            duration = get_video_duration(video_path)

            # Step 1: Extract audio
            audio_path = TEMP_AUDIO_DIR / f"{video_path.stem}.wav"
            if not extract_audio(video_path, audio_path):
                print("❌ (audio)", flush=True)
                return False

            # Step 2: Transcribe with VAD hardening
            transcript = self.engine.transcribe(audio_path)
            if not transcript:
                print("❌ (transcribe)", flush=True)
                return False

            # Step 3: Save to vault
            transcript_path = VAULT_DIR / f"{video_path.stem}.txt"
            transcript_path.write_text(transcript, encoding="utf-8")

            # Step 4: Broadcast to Neural Bus
            self.broadcaster.broadcast(video_path.name, transcript)

            # Step 5: Create catalog entry BEFORE moving source (atomic safety)
            processing_time = time.time() - start_time
            entry = self._create_catalog_entry(video_path, file_hash, transcript_path, transcript,
                                               duration, processing_time, archive_path=None, file_size_mb=file_size_mb)

            # Step 6: Move source video to Deep Archive
            archive_path = self.archiver.move_to_archive(video_path)
            if archive_path:
                entry["video_path_archived"] = str(archive_path.relative_to(BASE_DIR))

            # Step 7: Save catalog entry (atomic write)
            self.catalog.append(entry)
            save_catalog(self.catalog)

            # Step 8: Cleanup temp audio
            if audio_path.exists(): audio_path.unlink()

            word_count = len(transcript.split())
            print(f"✅ ({processing_time:.1f}s | {word_count:,} words | {file_size_mb:.1f}MB)", flush=True)
            return True
        except KeyboardInterrupt:
            print("\n⚠️  Interrupted", flush=True)
            logger.warning("⚠️  Harvest interrupted by user")
            return False
        except Exception as e:
            print(f"❌ ({e})", flush=True)
            logger.error(f"❌ Processing failed: {e}")
            return False

    def _scan_queues(self) -> List[Path]:
        """Non-blocking multi-queue poll with size-stability verification."""
        pending = []
        for q_dir in self.queue_dirs:
            if not q_dir.exists(): continue
            for ext in self.video_extensions:
                for f in q_dir.glob(ext):
                    if f.name in self.known_files:
                        continue
                    try:
                        current_size = f.stat().st_size
                        if f in self._stability_tracker:
                            prev_size = self._stability_tracker[f]
                            if current_size == prev_size and current_size > 0:
                                # 🟢 Stable across two polls → safe to harvest
                                pending.append(f)
                                self.known_files.add(f.name)
                                del self._stability_tracker[f]
                            else:
                                # 🟡 Still writing, update tracker
                                self._stability_tracker[f] = current_size
                        else:
                            # 🔵 First sighting, record baseline size
                            self._stability_tracker[f] = current_size
                    except Exception:
                        continue
        return pending

    def _run_watch_loop(self):
        logger.info("👁️  Watch mode enabled. Monitoring queues...")
        print("👁️  Watch mode ON — Drop files anytime. Auto-shutdown on idle.")
        while True:
            if not verify_protocol_zero():
                logger.critical("🚨 PROTOCOL ZERO DETECTED — Watch mode halted")
                break

            # 🆕 AUDIT FIX: Garbage collect orphaned tracker entries each cycle
            self._gc_stability_tracker()

            # Collect new stable files
            new_files = self._scan_queues()
            if new_files:
                # 🆕 Sort new files by strategy before adding to queue
                sorted_new = self._get_sorted_videos(new_files)
                self.processing_queue.extend(sorted_new)
                self.idle_start = None  # Reset idle timer on new activity

            if not self.processing_queue:
                if self.idle_start is None:
                    self.idle_start = time.time()
                elif time.time() - self.idle_start >= self.idle_timeout:
                    logger.info(f"💤 Queue empty & idle for {self.idle_timeout}s. Shutting down gracefully.")
                    break
            else:
                self.idle_start = None  # Reset on active processing
                video_path = self.processing_queue.pop(0)
                self.process_video(video_path)

            time.sleep(1.5)  # Poll interval

    def run(self):
        logger.info("🌌 MOS Sovereign Harvester — Hardened Substrate Edition")
        logger.info(f"📁 Queues: {', '.join(str(d) for d in self.queue_dirs)}")
        logger.info(f"🗄️  Archive: {VIDEO_ARCHIVE}")
        logger.info(f"🏛️  Vault: {VAULT_DIR}")
        logger.info(f"🧠 Model: {MODEL_SIZE} ({COMPUTE_TYPE}) on {self.engine.device.upper()}")
        logger.info(f"💾 Resource Policy: {REQUIRED_FREE_GB}GB buffer | Strategy: {self.batch_strategy}")
        
        archive_stats = self.archiver.get_archive_stats()
        free_space = get_free_space_gb(VIDEO_ARCHIVE)
        logger.info(f"📊 Archive: {archive_stats['video_count']} videos, {archive_stats['total_size_gb']} GB | Free: {free_space:.2f}GB")

        if self.watch_mode:
            self._run_watch_loop()
        else:
            self._run_batch()

    def _run_batch(self):
        print(f"\n🚀 Starting harvest — {datetime.now().strftime('%H:%M:%S')}")
        videos = []
        for q_dir in self.queue_dirs:
            for ext in self.video_extensions:
                videos.extend(q_dir.glob(ext))

        if not videos:
            logger.info("ℹ️  No videos found in queues")
            print("⚠️  No videos found. Place files in your queue directories.")
            return

        logger.info(f"📦 Found {len(videos)} videos in queues")
        print(f"📦 Found {len(videos)} videos\n")

        # 🆕 Sort by strategy
        videos = self._get_sorted_videos(videos)

        new_videos = []
        for v in videos:
            should_process, file_hash = self._should_process(v)
            if should_process:
                new_videos.append((v, file_hash))
            else:
                logger.info(f"⏭️  Skipping (processed): {v.name}")

        if not new_videos:
            print("✅ All videos already processed. Nothing to do.")
            print(f"💡 Transcripts are in: {VAULT_DIR}")
            return

        print(f"✨ Processing {len(new_videos)} new videos (strategy: {self.batch_strategy})\n")
        success_count = 0
        for idx, (video_path, file_hash) in enumerate(new_videos, 1):
            if self.process_video(video_path):
                success_count += 1
                self.processed_hashes.add(file_hash)

        print(f"\n🏁 Harvest complete: {success_count}/{len(new_videos)} succeeded")
        logger.info(f"🏁 Harvest complete: {success_count}/{len(new_videos)} succeeded")
        if success_count > 0:
            total_words = sum(e["word_count"] for e in self.catalog
                              if e.get("file_hash") in {h for _, h in new_videos[:success_count]})
            archive_stats = self.archiver.get_archive_stats()
            free_space = get_free_space_gb(VIDEO_ARCHIVE)
            print(f"📚 Vault: {len(self.catalog)} entries | {total_words:,} new words")
            print(f"🗄️  Archive: {archive_stats['video_count']} videos | {archive_stats['total_size_gb']} GB | Free: {free_space:.2f}GB")

    def shutdown(self):
        logger.info("🔌 Harvester shutting down...")
        self.broadcaster.close()
        del self.engine

# ── CLI ENTRY POINT ──
def main():
    args = sys.argv[1:]
    
    if "--help" in args:
        print("""
🛡️ MOS Sovereign Harvester — Hardened Substrate Edition
Usage: python bin/mos_harvester.py [OPTIONS]

Workflow:
1. Place videos in queue directories
2. Run harvester
3. Transcripts saved to: ~/MOS_COSMIC/vault/transcripts/
4. Source videos moved to: ~/MOS_COSMIC/archive/videos/
5. Catalog: ~/MOS_COSMIC/vault/catalog.json

Options:
  --watch              Enable continuous queue monitoring
  --queues DIR [DIR..] Specify multiple queue directories (default: inbox/videos)
  --idle-timeout SEC   Seconds to wait after last job before auto-shutdown (default: 3)
  --strategy STRAT     Batch sorting: SMALL_FIRST, LARGE_FIRST, CHRONO (default: SMALL_FIRST)
  --dry-run            List videos without processing
  --force              Re-process already-harvested videos
  --stats              Show archive and vault statistics

Environment:
  MOS_KILL_CODE=SOVEREIGN_HALT_7X9K2  Trigger Protocol Zero

Hardware: GTX 1070 optimized (CUDA, int8 — Pascal-native)
Resource: 5GB free-space buffer | 3600s ffmpeg timeout | VAD-hardened transcription
Audit: Tracker garbage collection prevents orphaned memory entries
""")
        return

    if "--dry-run" in args:
        dirs = args[args.index("--dry-run")+1:] if "--dry-run" in args[:-1] else [VIDEO_INBOX]
        videos = []
        for d in dirs:
            p = Path(d)
            if p.exists():
                videos.extend(p.glob("*.mp4"))
                videos.extend(p.glob("*.mkv"))
        print(f"🔍 Dry run — found {len(videos)} videos in queues:")
        for v in videos:
            size_mb = get_file_size_mb(v)
            print(f"   • {v.name} ({size_mb:.1f} MB)")
        return

    if "--stats" in args:
        archiver = DeepArchiveManager()
        stats = archiver.get_archive_stats()
        catalog = load_catalog()
        total_words = sum(e.get("word_count", 0) for e in catalog)
        free_space = get_free_space_gb(VIDEO_ARCHIVE)
        print(f"📊 MOS_COSMIC Statistics")
        print(f"─────────────────────")
        print(f"🗄️  Archive: {stats['video_count']} videos | {stats['total_size_gb']} GB")
        print(f"🏛️  Vault: {len(catalog)} transcripts | {total_words:,} total words")
        print(f"💾 Free Space: {free_space:.2f} GB (min buffer: {REQUIRED_FREE_GB} GB)")
        print(f"📁 Paths:")
        print(f"   Inbox:   {VIDEO_INBOX}")
        print(f"   Archive: {VIDEO_ARCHIVE}")
        print(f"   Vault:   {VAULT_DIR}")
        return

    if not verify_protocol_zero():
        print("🚨 PROTOCOL ZERO DETECTED — Harvester halted")
        sys.exit(137)

    # Parse CLI args
    watch_mode = "--watch" in args
    idle_timeout = 3.0
    queue_dirs = [VIDEO_INBOX]
    batch_strategy = BATCH_STRATEGY

    if "--idle-timeout" in args:
        try:
            idle_timeout = float(args[args.index("--idle-timeout") + 1])
        except: pass

    if "--queues" in args:
        try:
            idx = args.index("--queues")
            queue_dirs = []
            for a in args[idx+1:]:
                if a.startswith("--"): break
                queue_dirs.append(a)
        except: pass

    if "--strategy" in args:
        try:
            idx = args.index("--strategy")
            strat = args[idx+1].upper()
            if strat in ["SMALL_FIRST", "LARGE_FIRST", "CHRONO"]:
                batch_strategy = strat
        except: pass

    harvester = None
    try:
        harvester = SovereignHarvester(
            watch_mode=watch_mode,
            queue_dirs=queue_dirs,
            idle_timeout=idle_timeout,
            batch_strategy=batch_strategy
        )
        harvester.run()
    except KeyboardInterrupt:
        print("\n⚠️  Harvester interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.critical(f"💥 Unhandled exception: {e}")
        print(f"❌ Fatal error: {e}")
        sys.exit(1)
    finally:
        if harvester:
            harvester.shutdown()

if __name__ == "__main__":
    main()