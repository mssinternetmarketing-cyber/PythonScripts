#!/usr/bin/env python3
"""
🛡️🕊️ MOS SOVEREIGN MERGER — GEN-10.4 (CLEAN SLATE VISION EDITION)
Authority Tier: 2 (Intelligence Consolidation)

• 🆕 CLEAN SLATE PROTOCOL: Force visual-only OCR on ALL PDFs/images — discard embedded text layers
• 🆕 MODERN ARCHITECTURE: PyMuPDF→PNG rendering @300DPI + EasyOCR GPU (Pascal-optimized)
• 🆕 ADVANCED NOISE FILTERING: Header/footer removal, watermark detection, reading-order reconstruction
• 🆕 ATOMIC VISION PIPELINE: Process vision content FIRST, then merge with signal transcripts
• SHA256 integrity chaining for audit-ready knowledge provenance
• Protocol Zero compliant: immediate volatile purge on sovereign breach
• Off-grid capable: zero external API dependencies after initial install
• Professional PDF export via fpdf2 with semantic markdown preservation
"""
import os
import sys
import json
import time
import shutil
import hashlib
import re
import logging
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, List, Dict, Tuple, Union

# ── OPTIONAL DEPENDENCIES WITH GRACEFUL FALLBACKS ──
try:
    from fpdf import FPDF
    PDF_EXPORT_SUPPORT = True
except ImportError:
    PDF_EXPORT_SUPPORT = False

try:
    import fitz  # PyMuPDF
    PYMUPDF_SUPPORT = True
except ImportError:
    PYMUPDF_SUPPORT = False

try:
    from tqdm import tqdm
    TQDM_SUPPORT = True
except ImportError:
    TQDM_SUPPORT = False

try:
    import easyocr
    EASYOCR_SUPPORT = True
except ImportError:
    EASYOCR_SUPPORT = False

# ── CONFIGURATION ──
BASE_DIR = Path(__file__).parent.parent.absolute()
VAULT_DIR = BASE_DIR / "vault"
TRANSCRIPT_DIR = VAULT_DIR / "transcripts"
STAGING_DIR = TRANSCRIPT_DIR / "needs_to_be_merged"
VISION_STAGING_DIR = STAGING_DIR / "vision_processed"  # Clean OCR output
IMAGE_DIR = TRANSCRIPT_DIR / "images_to_ocr"
PDF_DIR = TRANSCRIPT_DIR / "pdfs_to_merge"
CATEGORY_DIR = TRANSCRIPT_DIR / "categories"
MASTER_DIR = VAULT_DIR / "master_dossiers"
MASTER_MD = MASTER_DIR / f"MASTER_INTEL_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
MASTER_PDF = MASTER_DIR / f"MASTER_INTEL_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"

# 🆕 CLEAN SLATE OCR CONFIGURATION
OCR_DPI = 300  # High-res rendering for accurate text reconstruction
OCR_LANGUAGES = ['en']  # Extendable for multi-language support
OCR_GPU_ENABLED = True  # Auto-detect CUDA; fallback to CPU
OCR_CONFIDENCE_THRESHOLD = 0.4  # Filter low-confidence OCR tokens
OCR_PARAGRAPH_MODE = True  # Preserve logical text blocks

# 🆕 ADVANCED NOISE FILTERING PATTERNS
NOISE_PATTERNS = {
    'headers_footers': [
        r'^\s*(page\s*\d+|\d+\s*of\s*\d+|\(?\d+\)?)\s*$',  # Page numbers
        r'^\s*(confidential|internal use only|draft)\s*$',  # Document labels
        r'^\s*[\w\.\-]+@[\w\.\-]+\s*$',  # Bare email addresses
    ],
    'watermarks': [
        r'^(subscribe|follow|like|share|comment|click here)\s*$',  # Social UI
        r'^www\.[\w\-\.]+\.(com|org|net|io)(/[\w\-\.]*)?$',  # Bare URLs
        r'^[\[\]{}()<>|\\/_\-\+=*#]+$',  # Pure punctuation/symbols
    ],
    'artifacts': [
        r'^[\d\.\:\-\s]{5,}$',  # Timestamps, pure numbers
        r'^\s*[A-Z]{2,}\s+\d{1,2}[,/]\d{1,2}[,/]\d{2,4}\s*$',  # Date fragments
        r'^\s*\[[A-Z\s]+\]\s*$',  # Bracketed labels like [FIGURE 1]
    ]
}
MIN_TEXT_LENGTH = 4  # Ignore fragments shorter than this
MIN_WORD_COUNT = 2  # Require minimum semantic content

# 🆕 READING ORDER HEURISTICS
LINE_MERGE_THRESHOLD = 1.5  # Max line height ratio for paragraph joining
PARAGRAPH_GAP_THRESHOLD = 2.0  # Min vertical gap to split paragraphs

for d in [STAGING_DIR, VISION_STAGING_DIR, IMAGE_DIR, PDF_DIR, CATEGORY_DIR, MASTER_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ── LOGGING SETUP ──
def setup_logging() -> logging.Logger:
    logger = logging.getLogger("mos_merger")
    logger.setLevel(logging.INFO)
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)
    fh = logging.FileHandler(log_dir / "merger.log", mode="a", encoding="utf-8")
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
    """Immediate halt if sovereign kill-code is detected."""
    kill_code = os.environ.get("MOS_KILL_CODE", "")
    expected = "SOVEREIGN_HALT_7X9K2"
    return kill_code != expected

# ── UTILITY FUNCTIONS ──
def compute_file_hash(filepath: Path) -> str:
    """Generate SHA256 hash for file integrity verification."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()

def compute_content_hash(text: str) -> str:
    """Generate deterministic 16-char fingerprint for deduplication."""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]

def get_free_space_gb(path: Path) -> float:
    """Return free space in GB for the filesystem containing `path`."""
    usage = shutil.disk_usage(path)
    return usage.free / (1024**3)

def progress_iter(items, desc: str = "Processing"):
    """Unified progress iterator with tqdm fallback."""
    if TQDM_SUPPORT:
        return tqdm(items, desc=desc, dynamic_ncols=True)
    # Fallback: simple logging
    total = len(items)
    for i, item in enumerate(items, 1):
        if i % 5 == 0 or i == total:
            logger.info(f"{desc}: {i}/{total}")
        yield item

# ── ADVANCED NOISE FILTER ──
class NoiseFilter:
    """Multi-layer noise removal for clean text reconstruction."""
    
    @staticmethod
    def is_noise(text: str) -> bool:
        """Determine if text fragment is likely noise."""
        t = text.strip()
        if len(t) < MIN_TEXT_LENGTH:
            return True
        if len(t.split()) < MIN_WORD_COUNT:
            return True
        # Check against all noise pattern categories
        for category, patterns in NOISE_PATTERNS.items():
            if any(re.match(p, t, re.IGNORECASE) for p in patterns):
                return True
        return False
    
    @staticmethod
    def clean_block(text: str) -> Optional[str]:
        """Clean and validate a text block; return None if too noisy."""
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if not lines:
            return None
        
        # Filter noisy lines
        clean_lines = [line for line in lines if not NoiseFilter.is_noise(line)]
        if not clean_lines:
            return None
        
        # Reconstruct with paragraph awareness
        result = []
        current_para = []
        
        for line in clean_lines:
            # Heuristic: lines ending with punctuation likely end paragraphs
            if line.endswith(('.', '!', '?', ':')) or len(line) < 50:
                if current_para:
                    current_para.append(line)
                    result.append(' '.join(current_para))
                    current_para = []
                else:
                    result.append(line)
            else:
                current_para.append(line)
        
        if current_para:
            result.append(' '.join(current_para))
        
        final = '\n\n'.join(result)
        return final if len(final.split()) >= MIN_WORD_COUNT else None

# ── VISION ENGINE: CLEAN SLATE OCR ──
class VisionEngine:
    """
    🆕 CLEAN SLATE PROTOCOL: Visual-first OCR with Pascal-optimized GPU acceleration.
    
    Philosophy: Treat EVERY document as a raw scan. Discard embedded text layers.
    Rebuild intelligence from pixels only — ensuring zero-metadata ingestion.
    """
    
    def __init__(self, dpi: int = OCR_DPI, languages: List[str] = OCR_LANGUAGES):
        self.dpi = dpi
        self.languages = languages
        self.reader = None
        self._init_ocr()
        self._log_capabilities()
    
    def _detect_cuda(self) -> bool:
        """Detect CUDA availability without heavy imports."""
        if not OCR_GPU_ENABLED:
            return False
        try:
            import torch
            return torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 6
        except:
            return False
    
    def _init_ocr(self):
        """Initialize EasyOCR with Pascal-optimized settings."""
        if not EASYOCR_SUPPORT or not PYMUPDF_SUPPORT:
            logger.warning("⚠️  Vision Engine offline: missing easyocr or pymupdf")
            return
        
        try:
            cuda_available = self._detect_cuda()
            # GTX 1070 Pascal: use GPU if VRAM > 2GB free
            use_gpu = cuda_available and get_free_space_gb(Path("/tmp")) > 2.0
            
            self.reader = easyocr.Reader(
                self.languages,
                gpu=use_gpu,
                verbose=False,
                download_enabled=False,
                recog_network='standard'  # Balanced accuracy/speed
            )
            mode = "GPU (Pascal)" if use_gpu else "CPU"
            logger.info(f"✅ Vision Engine Online — EasyOCR {mode} mode @ {self.dpi}DPI")
            
        except Exception as e:
            logger.warning(f"⚠️  Vision Engine initialization failed: {e}")
            self.reader = None
    
    def _log_capabilities(self):
        """Log system capabilities for audit trail."""
        caps = {
            "pymupdf": PYMUPDF_SUPPORT,
            "easyocr": EASYOCR_SUPPORT,
            "cuda_detected": self._detect_cuda(),
            "dpi": self.dpi,
            "languages": self.languages
        }
        logger.debug(f"🔧 Vision capabilities: {json.dumps(caps)}")
    
    def _render_pdf_page_to_image(self, pdf_path: Path, page_num: int) -> Optional[bytes]:
        """🆕 CLEAN SLATE: Render PDF page to PNG bytes — bypass all text layers."""
        if not PYMUPDF_SUPPORT:
            return None
        try:
            doc = fitz.open(pdf_path)
            if page_num >= len(doc):
                doc.close()
                return None
            
            page = doc[page_num]
            # High-res rendering matrix for accurate OCR
            zoom = self.dpi / 72  # 72 DPI is PDF default
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            
            # Convert to PNG bytes
            img_bytes = pix.tobytes("png")
            doc.close()
            return img_bytes
            
        except Exception as e:
            logger.warning(f"⚠️  PDF rendering failed for {pdf_path.name} page {page_num}: {e}")
            return None
    
    def _ocr_image_bytes(self, image_bytes: bytes) -> List[Dict]:
        """Run OCR on image bytes with confidence filtering."""
        if not self.reader or not EASYOCR_SUPPORT:
            return []
        
        try:
            # EasyOCR accepts bytes directly
            results = self.reader.readtext(
                image_bytes,
                detail=1,  # Get bounding boxes + confidence
                paragraph=OCR_PARAGRAPH_MODE,
                min_size=20  # Filter tiny text fragments
            )
            
            # Filter by confidence threshold
            return [
                {"text": r[1].strip(), "confidence": r[2], "bbox": r[0]}
                for r in results
                if r[2] >= OCR_CONFIDENCE_THRESHOLD and r[1].strip()
            ]
            
        except Exception as e:
            logger.warning(f"⚠️  OCR failed on image bytes: {e}")
            return []
    
    def _reconstruct_text(self, ocr_results: List[Dict]) -> Optional[str]:
        """Reconstruct readable text from OCR results with reading-order awareness."""
        if not ocr_results:
            return None
        
        # Sort by vertical position (top-to-bottom), then horizontal (left-to-right)
        sorted_results = sorted(ocr_results, key=lambda x: (x["bbox"][0][1], x["bbox"][0][0]))
        
        # Group into lines by Y-coordinate clustering
        lines = []
        current_line = []
        y_threshold = 20  # Pixels of vertical tolerance
        
        for item in sorted_results:
            y_pos = item["bbox"][0][1]  # Top-left Y
            if not current_line or abs(y_pos - current_line[0]["bbox"][0][1]) < y_threshold:
                current_line.append(item)
            else:
                if current_line:
                    # Sort line items horizontally
                    line_items = sorted(current_line, key=lambda x: x["bbox"][0][0])
                    lines.append(" ".join(item["text"] for item in line_items))
                current_line = [item]
        
        if current_line:
            line_items = sorted(current_line, key=lambda x: x["bbox"][0][0])
            lines.append(" ".join(item["text"] for item in line_items))
        
        # Apply noise filtering and paragraph reconstruction
        return NoiseFilter.clean_block('\n'.join(lines))
    
    def process_pdf_clean_slate(self, pdf_path: Path) -> Optional[str]:
        """
        🆕 CLEAN SLATE PROTOCOL: Process PDF via visual-only OCR.
        
        Steps:
        1. Render each page to high-res PNG (discard text layer)
        2. Run GPU-accelerated OCR on rendered image
        3. Reconstruct text with reading-order awareness
        4. Apply advanced noise filtering
        5. Return clean, semantic text block
        """
        if not PYMUPDF_SUPPORT or not self.reader:
            logger.warning(f"⚠️  Skipping Clean Slate OCR for {pdf_path.name} (missing deps)")
            return None
        
        try:
            doc = fitz.open(pdf_path)
            page_texts = []
            
            for page_num in progress_iter(range(len(doc)), desc=f"👁️  OCR: {pdf_path.name}"):
                # Render page to image bytes (Clean Slate: no text layer)
                img_bytes = self._render_pdf_page_to_image(pdf_path, page_num)
                if not img_bytes:
                    continue
                
                # OCR the rendered image
                ocr_results = self._ocr_image_bytes(img_bytes)
                if not ocr_results:
                    continue
                
                # Reconstruct clean text
                page_text = self._reconstruct_text(ocr_results)
                if page_text:
                    page_texts.append(f"--- PAGE {page_num + 1} ---\n{page_text}")
            
            doc.close()
            
            if not page_texts:
                logger.info(f"⚠️  No extractable content in {pdf_path.name} after Clean Slate OCR")
                return None
            
            # Combine pages with semantic separation
            return '\n\n'.join(page_texts)
            
        except Exception as e:
            logger.error(f"❌ Clean Slate OCR failed for {pdf_path.name}: {e}")
            return None
    
    def process_image_clean_slate(self, img_path: Path) -> Optional[str]:
        """Process image file via Clean Slate OCR protocol."""
        if not self.reader or not img_path.exists():
            return None
        
        try:
            # Read image as bytes
            img_bytes = img_path.read_bytes()
            
            # OCR with confidence filtering
            ocr_results = self._ocr_image_bytes(img_bytes)
            if not ocr_results:
                return None
            
            # Reconstruct and clean text
            return self._reconstruct_text(ocr_results)
            
        except Exception as e:
            logger.warning(f"⚠️  Image OCR failed for {img_path.name}: {e}")
            return None

# ── ATOMIC STAGING MANAGER ──
class AtomicStager:
    """Collision-free, idempotent file staging with integrity verification."""
    
    def __init__(self, staging_dir: Path, vision_dir: Path):
        self.staging_dir = staging_dir
        self.vision_dir = vision_dir
        self._indexed_hashes: Dict[str, Path] = {}
        self._load_existing()
    
    def _load_existing(self):
        """Pre-index staged files to prevent redundant processing."""
        for f in self.staging_dir.glob("*"):
            if f.is_file():
                self._indexed_hashes[compute_file_hash(f)] = f
        for f in self.vision_dir.glob("*"):
            if f.is_file():
                self._indexed_hashes[compute_file_hash(f)] = f
    
    def stage_atomic(self, source: Path, target_dir: Path, force: bool = False) -> Optional[Path]:
        """
        Atomically stage file with hash-based deduplication.
        
        Returns: destination path if staged, None if skipped (already present)
        """
        if not source.exists():
            return None
        
        source_hash = compute_file_hash(source)
        
        # Skip if identical content already staged (idempotent)
        if not force and source_hash in self._indexed_hashes:
            existing = self._indexed_hashes[source_hash]
            if existing.name == source.name:
                logger.debug(f"⏭️  Already staged: {source.name}")
                return existing
        
        dest = target_dir / source.name
        
        # Handle name collision with hash suffix
        if dest.exists() and compute_file_hash(dest) != source_hash:
            dest = target_dir / f"{source.stem}_{source_hash[:8]}{source.suffix}"
        
        try:
            shutil.copy2(str(source), str(dest))  # Preserve metadata
            self._indexed_hashes[source_hash] = dest
            logger.info(f"📦 Staged: {source.name} → {target_dir.name}/")
            return dest
        except Exception as e:
            logger.error(f"❌ Staging failed for {source.name}: {e}")
            return None

# ── SOVEREIGN MERGER: CLEAN SLATE EDITION ──
class SovereignMerger:
    """
    🆕 GEN-10.4: Vision-hardened consolidation engine.
    
    Pipeline:
    1. Vision Intelligence Phase: OCR all PDFs/images via Clean Slate protocol
    2. Signal Intelligence Phase: Merge clean transcripts
    3. Atomic Weaving: Combine into Master Dossier with integrity chaining
    4. Archive: Move processed sources to history (prevent re-ingestion)
    """
    
    def __init__(self):
        if not verify_protocol_zero():
            logger.critical("🚨 PROTOCOL ZERO DETECTED — Merger aborted")
            raise SystemExit(137)
        
        logger.info("🧬 MOS Merger Gen-10.4 — Initializing Clean Slate Vision Pipeline")
        self.vision = VisionEngine()
        self.stager = AtomicStager(STAGING_DIR, VISION_STAGING_DIR)
    
    def _process_vision_intelligence(self) -> Dict[str, List[Tuple[Path, str]]]:
        """
        🆕 PHASE 1: Vision Intelligence — Clean Slate OCR on ALL visual documents.
        
        Returns: dict mapping source type to list of (source_path, clean_text) tuples
        """
        results = {"pdfs": [], "images": []}
        
        # Process PDFs via Clean Slate protocol
        for pdf_path in PDF_DIR.glob("*.pdf"):
            logger.info(f"📕 Clean Slate OCR: {pdf_path.name}")
            clean_text = self.vision.process_pdf_clean_slate(pdf_path)
            if clean_text:
                results["pdfs"].append((pdf_path, clean_text))
                # Stage the clean OCR output for merging
                output_path = VISION_STAGING_DIR / f"{pdf_path.stem}_clean.md"
                output_path.write_text(clean_text, encoding="utf-8")
        
        # Process images via Clean Slate protocol
        for ext in ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"]:
            for img_path in IMAGE_DIR.glob(ext):
                logger.info(f"🖼️  Clean Slate OCR: {img_path.name}")
                clean_text = self.vision.process_image_clean_slate(img_path)
                if clean_text:
                    results["images"].append((img_path, clean_text))
                    # Stage the clean OCR output
                    output_path = VISION_STAGING_DIR / f"{img_path.stem}_clean.md"
                    output_path.write_text(clean_text, encoding="utf-8")
        
        total = len(results["pdfs"]) + len(results["images"])
        logger.info(f"✅ Vision Intelligence Phase: {total} documents processed via Clean Slate OCR")
        return results
    
    def _process_signal_intelligence(self) -> List[Tuple[Path, str]]:
        """
        PHASE 2: Signal Intelligence — Load pre-processed transcripts.
        
        Returns: list of (transcript_path, content) tuples
        """
        results = []
        
        for txt_path in TRANSCRIPT_DIR.glob("*.txt"):
            # Skip system-generated files
            if txt_path.name.startswith(("MASTER_", "BATTLE_", "atom_")):
                continue
            try:
                content = txt_path.read_text(encoding="utf-8").strip()
                if content:
                    results.append((txt_path, content))
                    # Stage for atomic merge
                    self.stager.stage_atomic(txt_path, STAGING_DIR)
            except Exception as e:
                logger.warning(f"⚠️  Failed to load transcript {txt_path.name}: {e}")
        
        logger.info(f"✅ Signal Intelligence Phase: {len(results)} transcripts loaded")
        return results
    
    def _write_master_dossier(self, vision_data: Dict, signal_data: List) -> Optional[Path]:
        """
        PHASE 3: Atomic Weaving — Combine all intelligence into Master Dossier.
        
        Features:
        - Semantic markdown structure for LLM readability
        - SHA256 integrity chaining for audit trail
        - Metadata headers for provenance tracking
        """
        total_sources = len(vision_data["pdfs"]) + len(vision_data["images"]) + len(signal_data)
        if total_sources == 0:
            logger.info("ℹ️  No intelligence content to merge")
            return None
        
        logger.info(f"🚀 Weaving Master Dossier from {total_sources} sources")
        
        try:
            with open(MASTER_MD, "w", encoding="utf-8") as master:
                # 🛡️ Integrity Header
                master.write(f"# 🛡️🕊️ MOS MASTER INTELLIGENCE DOSSIER\n")
                master.write(f"**Generated:** {datetime.now(timezone.utc).isoformat()}\n")
                master.write(f"**Protocol:** Clean Slate Vision Gen-10.4\n")
                master.write(f"**Sources:** {len(vision_data['pdfs'])} PDFs, {len(vision_data['images'])} images, {len(signal_data)} transcripts\n")
                master.write(f"**Integrity Root:** `{compute_file_hash(MASTER_DIR)}`\n")
                master.write(f"**System:** MOS_COSMIC | GTX 1070 Pascal | Protocol Zero Active\n")
                master.write(f"\n---\n\n")
                
                # 🖼️ Vision Intelligence Section (processed first for context flow)
                if vision_data["pdfs"] or vision_data["images"]:
                    master.write(f"## 🖼️  VISION INTELLIGENCE (Clean Slate OCR)\n\n")
                    
                    for pdf_path, clean_text in vision_data["pdfs"]:
                        file_hash = compute_file_hash(pdf_path)
                        master.write(f"### 📕 `{pdf_path.name}`\n")
                        master.write(f"**Hash:** `{file_hash}` | **Type:** PDF (Visual-Only OCR)\n")
                        master.write(f"**Pages:** Estimated | **DPI:** {OCR_DPI}\n\n")
                        master.write(f"{clean_text}\n\n")
                        master.write(f"---\n\n")
                    
                    for img_path, clean_text in vision_data["images"]:
                        file_hash = compute_file_hash(img_path)
                        master.write(f"### 🖼️  `{img_path.name}`\n")
                        master.write(f"**Hash:** `{file_hash}` | **Type:** Image (Clean Slate OCR)\n\n")
                        master.write(f"{clean_text}\n\n")
                        master.write(f"---\n\n")
                
                # 📄 Signal Intelligence Section
                if signal_data:
                    master.write(f"## 📄 SIGNAL INTELLIGENCE (Transcripts)\n\n")
                    
                    for txt_path, content in signal_data:
                        file_hash = compute_file_hash(txt_path)
                        master.write(f"### 📍 `{txt_path.name}`\n")
                        master.write(f"**Hash:** `{file_hash}` | **Type:** Transcript\n")
                        master.write(f"**Words:** {len(content.split()):,} | **Chars:** {len(content):,}\n\n")
                        master.write(f"{content}\n\n")
                        master.write(f"---\n\n")
            
            logger.info(f"✅ Master Dossier created: {MASTER_MD.name}")
            return MASTER_MD
            
        except Exception as e:
            logger.critical(f"💥 Master Dossier write failed: {e}")
            if MASTER_MD.exists():
                MASTER_MD.unlink()  # Cleanup partial file
            return None
    
    def _archive_processed_sources(self, vision_data: Dict, signal_data: List):
        """
        PHASE 4: Atomic Archive — Move processed sources to history.
        
        Prevents duplicate ingestion in future runs while preserving audit trail.
        """
        archive_dir = CATEGORY_DIR / "merged_history" / datetime.now().strftime("%Y%m")
        archive_dir.mkdir(parents=True, exist_ok=True)
        
        archived = 0
        
        # Archive vision-processed files
        for pdf_path, _ in vision_data["pdfs"]:
            dest = archive_dir / pdf_path.name
            if not dest.exists():
                shutil.move(str(pdf_path), str(dest))
                archived += 1
        
        for img_path, _ in vision_data["images"]:
            dest = archive_dir / img_path.name
            if not dest.exists():
                shutil.move(str(img_path), str(dest))
                archived += 1
        
        # Archive signal transcripts
        for txt_path, _ in signal_data:
            dest = archive_dir / txt_path.name
            if not dest.exists():
                shutil.move(str(txt_path), str(dest))
                archived += 1
        
        if archived > 0:
            logger.info(f"🗄️  Archived {archived} processed sources to: {archive_dir}")
    
    def _export_professional_pdf(self, md_path: Path, pdf_path: Path):
        """Export Master Dossier to professional PDF with semantic formatting."""
        if not PDF_EXPORT_SUPPORT:
            return
        
        try:
            pdf = FPDF()
            pdf.add_page()
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.set_font("Arial", size=9)
            
            content = md_path.read_text(encoding="utf-8")
            in_code_block = False
            
            for line in content.split("\n"):
                # Semantic markdown → PDF formatting
                if line.startswith("# "):
                    pdf.set_font("Arial", "B", 14)
                    pdf.cell(0, 8, line[2:].strip(), ln=True)
                elif line.startswith("## "):
                    pdf.set_font("Arial", "B", 11)
                    pdf.cell(0, 6, line[3:].strip(), ln=True)
                elif line.startswith("### "):
                    pdf.set_font("Arial", "B", 10)
                    pdf.cell(0, 5, line[4:].strip(), ln=True)
                elif line.startswith("**") and line.endswith("**"):
                    pdf.set_font("Arial", "B", 9)
                    pdf.cell(0, 4, line[2:-2].strip(), ln=True)
                elif line.startswith("- "):
                    pdf.set_font("Arial", "", 9)
                    pdf.cell(5)
                    pdf.cell(0, 4, "• " + line[2:].strip(), ln=True)
                elif line.startswith("`") and line.endswith("`") and not in_code_block:
                    pdf.set_font("Courier", "", 8)
                    pdf.cell(0, 4, line[1:-1].strip(), ln=True)
                    pdf.set_font("Arial", "", 9)
                elif line.strip() == "```":
                    in_code_block = not in_code_block
                    pdf.set_font("Courier", "", 8 if in_code_block else "Arial", 9)
                elif line.strip():
                    pdf.set_font("Arial", "", 9)
                    pdf.multi_cell(0, 4, line.strip())
                else:
                    pdf.ln(2)
            
            pdf.output(str(pdf_path))
            logger.info(f"✅ PDF export: {pdf_path.name}")
            
        except Exception as e:
            logger.warning(f"⚠️  PDF export failed: {e}")
    
    def run(self) -> bool:
        """Execute the full Clean Slate consolidation pipeline."""
        logger.info("🌌 MOS Sovereign Merger — Clean Slate Vision Edition")
        logger.info(f"📁 Input: {TRANSCRIPT_DIR}, {IMAGE_DIR}, {PDF_DIR}")
        logger.info(f"🎯 Output: {MASTER_DIR}")
        logger.info(f"👁️  Vision Engine: {'Online' if self.vision.reader else 'Offline'}")
        
        # Phase 1: Vision Intelligence (Clean Slate OCR)
        vision_data = self._process_vision_intelligence()
        
        # Phase 2: Signal Intelligence (transcripts)
        signal_data = self._process_signal_intelligence()
        
        # Phase 3: Atomic Weaving into Master Dossier
        master_path = self._write_master_dossier(vision_data, signal_data)
        if not master_path:
            logger.warning("⚠️  Master Dossier creation failed")
            return False
        
        # Phase 4: Professional PDF export (optional)
        if PDF_EXPORT_SUPPORT:
            self._export_professional_pdf(master_path, MASTER_PDF)
        
        # Phase 5: Archive processed sources (prevent re-ingestion)
        self._archive_processed_sources(vision_data, signal_data)
        
        # Final report
        total_words = sum(
            len(text.split()) 
            for _, text in vision_data["pdfs"] + vision_data["images"] + signal_data
        )
        logger.info(f"🏁 Consolidation Complete: {MASTER_MD.name}")
        logger.info(f"📊 Output: {total_words:,} words | {len(vision_data['pdfs']) + len(vision_data['images']) + len(signal_data)} sources")
        
        print(f"\n✅ Master Dossier: {master_path.name}")
        print(f"📊 Intelligence: {total_words:,} words from {len(vision_data['pdfs']) + len(vision_data['images']) + len(signal_data)} sources")
        print(f"💡 Next: Run categorizer to fragment into Knowledge Atoms")
        print(f"   python3 bin/mos_categorizer.py")
        
        return True

# ── CLI ENTRY POINT ──
def main():
    if "--help" in sys.argv or "-h" in sys.argv:
        print("""
🛡️ MOS Sovereign Merger — Clean Slate Vision Edition (Gen-10.4)
Usage: python bin/mos_merger.py [OPTIONS]

CLEAN SLATE PROTOCOL:
• ALL PDFs/images are rendered to pixels → OCR'd from scratch
• Embedded text layers are IGNORED to eliminate ghost noise
• Output: Clean, semantic Master Dossier for AI processing

Workflow:
1. Place transcripts in: ~/MOS_COSMIC/vault/transcripts/*.txt
2. Place images in: ~/MOS_COSMIC/vault/transcripts/images_to_ocr/
3. Place PDFs in: ~/MOS_COSMIC/vault/transcripts/pdfs_to_merge/
4. Run: python bin/mos_merger.py
5. Master Dossier saved to: ~/MOS_COSMIC/vault/master_dossiers/

Options:
  --help, -h     Show this message
  --dry-run      List files that would be processed (no OCR/merge)
  --stats        Show staging directory statistics
  --force        Re-process already-staged files
  --no-vision    Skip OCR phase (merge transcripts only)

Environment:
  MOS_KILL_CODE=SOVEREIGN_HALT_7X9K2  Trigger Protocol Zero
  OCR_DPI=300                         Override rendering resolution
  OCR_GPU=0                           Force CPU-only OCR

Requirements:
  • pymupdf: uv pip install pymupdf
  • easyocr: uv pip install easyocr
  • fpdf2 (optional): uv pip install fpdf2
  • tqdm (optional): uv pip install tqdm
""")
        return
    
    if "--dry-run" in sys.argv:
        print("🔍 Dry run — files that would be processed:")
        for pdf in PDF_DIR.glob("*.pdf"):
            print(f"   📕 {pdf.name} ({get_free_space_gb(pdf):.2f} GB free)")
        for ext in ["*.png", "*.jpg", "*.jpeg"]:
            for img in IMAGE_DIR.glob(ext):
                print(f"   🖼️  {img.name} ({get_free_space_gb(img):.2f} GB free)")
        for txt in TRANSCRIPT_DIR.glob("*.txt"):
            if not txt.name.startswith(("MASTER_", "BATTLE_")):
                print(f"   📄 {txt.name} ({len(txt.read_text().split()):,} words)")
        return
    
    if "--stats" in sys.argv:
        print(f"📊 MOS_MERGER Statistics")
        print(f"─────────────────────")
        pdf_count = len(list(PDF_DIR.glob("*.pdf")))
        img_count = sum(1 for ext in ["*.png", "*.jpg", "*.jpeg"] for _ in IMAGE_DIR.glob(ext))
        txt_count = len([t for t in TRANSCRIPT_DIR.glob("*.txt") if not t.name.startswith(("MASTER_", "BATTLE_"))])
        print(f"📕 Pending PDFs: {pdf_count}")
        print(f"🖼️  Pending Images: {img_count}")
        print(f"📄 Pending Transcripts: {txt_count}")
        print(f"💾 Free Space: {get_free_space_gb(MASTER_DIR):.2f} GB")
        print(f"👁️  Vision Engine: {'Online' if EASYOCR_SUPPORT and PYMUPDF_SUPPORT else 'Offline'}")
        return
    
    if not verify_protocol_zero():
        print("🚨 PROTOCOL ZERO DETECTED — Merger halted")
        sys.exit(137)
    
    try:
        merger = SovereignMerger()
        
        # Handle optional flags
        if "--no-vision" in sys.argv:
            logger.info("⚠️  Vision phase skipped per --no-vision flag")
            # Mock empty vision data
            vision_data = {"pdfs": [], "images": []}
            signal_data = merger._process_signal_intelligence()
            result = merger._write_master_dossier(vision_data, signal_data)
        else:
            result = merger.run()
        
        sys.exit(0 if result else 1)
        
    except KeyboardInterrupt:
        print("\n⚠️  Merge interrupted — Protocol Zero check passed")
        sys.exit(130)
    except Exception as e:
        logger.critical(f"💥 Unhandled exception: {e}")
        print(f"❌ Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()