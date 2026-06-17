"""
ONIX — Local model trainer and user-model store.

Everything here runs locally and free. Two training modes are supported:

* **Simple** — point at a folder of local data and ONIX really walks it and
  builds an artifact. Images are indexed (perceptual hash + thumbnail) via the
  existing ImageDatabase so the trained model can later do reverse-image lookups;
  text/audio/video/document folders are scanned into a real file manifest.

* **Advanced** — the investigator writes training code. ONIX writes it to a file
  inside the model's work directory, runs it with the same Python interpreter in a
  subprocess (the dataset path is exported as the ``DATASET_PATH`` env var), and
  streams stdout/stderr live. Lines of the form ``PROGRESS: <0-100>`` update the
  progress bar. Exit code 0 => the model is marked ready, otherwise failed.

User-created models persist in ``data/models/registry.json`` so they survive
restarts and show up as cards next to the built-in models.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

MODELS_DIR = Path("data") / "models"
REGISTRY_FILE = MODELS_DIR / "registry.json"

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tiff"}
TEXT_EXTS = {".txt", ".csv", ".json", ".md", ".log"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
DOC_EXTS = {".pdf", ".docx", ".doc", ".rtf"}


def _slug(name: str) -> str:
    keep = "".join(c if c.isalnum() else "_" for c in name.strip().lower())
    return keep.strip("_") or "model"


@dataclass
class UserModel:
    name: str
    category: str = "Custom"
    mode: str = "simple"            # "simple" | "advanced"
    description: str = ""
    data_type: str = ""
    data_path: str = ""
    code: str = ""
    status: str = "idle"           # idle | training | ready | failed
    runtime_seconds: float = 0.0
    last_run: str = ""
    artifact_path: str = ""
    metrics: dict = field(default_factory=dict)
    trainable: bool = True


class UserModelStore:
    """JSON-backed persistence for user-created/trained models."""

    @staticmethod
    def _read() -> dict:
        if REGISTRY_FILE.exists():
            try:
                return json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning("user_model_registry_read_failed error=%s", e)
        return {}

    @staticmethod
    def _write(data: dict) -> None:
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        REGISTRY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def list(cls) -> list[UserModel]:
        return [UserModel(**spec) for spec in cls._read().values()]

    @classmethod
    def get(cls, name: str) -> UserModel | None:
        spec = cls._read().get(name)
        return UserModel(**spec) if spec else None

    @classmethod
    def save(cls, model: UserModel) -> None:
        data = cls._read()
        data[model.name] = asdict(model)
        cls._write(data)

    @classmethod
    def delete(cls, name: str) -> bool:
        data = cls._read()
        if name in data:
            del data[name]
            cls._write(data)
            return True
        return False


class TrainingCancelled(Exception):
    """Raised internally when a cancel is requested."""


class ModelTrainer:
    """Runs a single training job, reporting progress and logs through callbacks."""

    def __init__(self, config: dict, cancel_event: threading.Event | None = None):
        self.config = config
        self.cancel_event = cancel_event or threading.Event()
        self.name = config.get("name", "Untitled Model")
        self.work_dir = MODELS_DIR / _slug(self.name)
        self._proc: subprocess.Popen | None = None

    def cancel(self):
        self.cancel_event.set()
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def _check_cancel(self):
        if self.cancel_event.is_set():
            raise TrainingCancelled()

    # ─────────────────────────────────────────────────────────────
    def run(self, log_cb=lambda s: None, progress_cb=lambda n: None) -> dict:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        started = time.time()
        mode = self.config.get("mode", "simple")
        log_cb(f"▶ Training '{self.name}' ({mode} mode)")
        try:
            if mode == "advanced":
                result = self._run_advanced(log_cb, progress_cb)
            else:
                result = self._run_simple(log_cb, progress_cb)
            status = "ready"
        except TrainingCancelled:
            log_cb("■ Training cancelled by user.")
            status = "idle"
            result = {"cancelled": True}
        except Exception as e:
            logger.exception("training_failed name=%s", self.name)
            log_cb(f"✗ Training failed: {e}")
            status = "failed"
            result = {"error": str(e)}

        runtime = round(time.time() - started, 1)
        result["runtime_seconds"] = runtime
        result["status"] = status
        log_cb(f"Finished in {runtime}s — status: {status}")

        self._persist(status, runtime, result)
        return result

    # ── Simple mode: real local data extraction ──────────────────
    def _run_simple(self, log_cb, progress_cb) -> dict:
        data_path = (self.config.get("data_path") or "").strip()
        data_type = self.config.get("data_type", "")
        if not data_path or not Path(data_path).exists():
            raise FileNotFoundError(f"Data path not found: {data_path or '(empty)'}")

        root = Path(data_path)
        log_cb(f"Scanning {root} for '{data_type}'…")

        if data_type.startswith("Images"):
            return self._train_images(root, log_cb, progress_cb)
        return self._train_file_manifest(root, data_type, log_cb, progress_cb)

    def _gather(self, root: Path, exts: set[str]) -> list[Path]:
        files = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts]
        return files

    def _train_images(self, root: Path, log_cb, progress_cb) -> dict:
        from core.ai.image_db import ImageDatabase

        images = self._gather(root, IMAGE_EXTS)
        if not images:
            raise FileNotFoundError("No image files found in the selected folder.")

        db_dir = self.work_dir / "imagedb"
        db_dir.mkdir(parents=True, exist_ok=True)
        db = ImageDatabase(base_dir=str(db_dir))

        indexed = 0
        duplicates = 0
        total = len(images)
        log_cb(f"Found {total} image(s). Building perceptual-hash index…")
        for i, path in enumerate(images, 1):
            self._check_cancel()
            try:
                before = len(db.index)
                db.index_image(str(path), source_url=str(path), identity=self.name)
                if len(db.index) > before:
                    indexed += 1
                else:
                    duplicates += 1
            except Exception as e:
                log_cb(f"  skipped {path.name}: {e}")
            if i % 5 == 0 or i == total:
                log_cb(f"  indexed {i}/{total}")
            progress_cb(int(i / total * 100))

        metrics = {
            "images_found": total,
            "indexed": indexed,
            "duplicates": duplicates,
            "unique_fingerprints": len(db.index),
        }
        log_cb(f"✓ Indexed {indexed} unique image(s) ({duplicates} duplicates).")
        return {"artifact_path": str(db_dir / "index.json"), "metrics": metrics}

    def _train_file_manifest(self, root: Path, data_type: str, log_cb, progress_cb) -> dict:
        ext_map = {"Text": TEXT_EXTS, "Audio": AUDIO_EXTS, "Video": VIDEO_EXTS, "Document": DOC_EXTS}
        exts = next((v for k, v in ext_map.items() if data_type.startswith(k)), None)
        files = self._gather(root, exts) if exts else [p for p in root.rglob("*") if p.is_file()]
        if not files:
            raise FileNotFoundError("No matching files found in the selected folder.")

        total = len(files)
        manifest = []
        total_bytes = 0
        text_lines = 0
        for i, path in enumerate(files, 1):
            self._check_cancel()
            size = path.stat().st_size
            total_bytes += size
            entry = {"file": str(path), "size": size}
            if path.suffix.lower() in TEXT_EXTS:
                try:
                    text_lines += sum(1 for _ in path.open("r", encoding="utf-8", errors="ignore"))
                except Exception:
                    pass
            manifest.append(entry)
            progress_cb(int(i / total * 100))

        artifact = self.work_dir / "manifest.json"
        artifact.write_text(json.dumps({"data_type": data_type, "files": manifest},
                                       ensure_ascii=False, indent=2), encoding="utf-8")
        metrics = {"files_indexed": total, "total_mb": round(total_bytes / 1e6, 2)}
        if text_lines:
            metrics["text_lines"] = text_lines
        log_cb(f"✓ Indexed {total} file(s), {metrics['total_mb']} MB.")
        return {"artifact_path": str(artifact), "metrics": metrics}

    # ── Advanced mode: run user training code in a subprocess ─────
    def _run_advanced(self, log_cb, progress_cb) -> dict:
        code = self.config.get("code", "").strip()
        if not code:
            raise ValueError("No training code provided.")

        script = (self.work_dir / "train.py").resolve()
        script.write_text(code, encoding="utf-8")
        log_cb(f"Wrote training script to {script}")

        env = dict(os.environ)
        env["DATASET_PATH"] = self.config.get("data_path", "")
        env["MODEL_DIR"] = str(self.work_dir)
        env["PYTHONUNBUFFERED"] = "1"

        log_cb("Launching subprocess… (emit 'PROGRESS: <n>' lines to drive the bar)")
        self._proc = subprocess.Popen(
            [sys.executable, "-u", str(script)],
            cwd=str(self.work_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            text=True,
            bufsize=1,
        )

        captured: list[str] = []
        for line in self._proc.stdout:
            if self.cancel_event.is_set():
                raise TrainingCancelled()
            line = line.rstrip("\n")
            captured.append(line)
            if line.upper().startswith("PROGRESS:"):
                try:
                    progress_cb(max(0, min(100, int(float(line.split(":", 1)[1].strip())))))
                    continue
                except ValueError:
                    pass
            log_cb(line)

        returncode = self._proc.wait()
        if returncode != 0:
            raise RuntimeError(f"Training script exited with code {returncode}")

        progress_cb(100)
        log_path = self.work_dir / "train_output.log"
        log_path.write_text("\n".join(captured), encoding="utf-8")
        return {"artifact_path": str(self.work_dir), "metrics": {"exit_code": 0, "log_lines": len(captured)}}

    # ──────────────────────────────────────────────────────────────
    def _persist(self, status: str, runtime: float, result: dict):
        if result.get("cancelled"):
            return
        model = UserModelStore.get(self.name) or UserModel(name=self.name)
        model.category = self.config.get("category", model.category or "Custom")
        model.mode = self.config.get("mode", model.mode)
        model.description = self.config.get("description", model.description)
        model.data_type = self.config.get("data_type", model.data_type)
        model.data_path = self.config.get("data_path", model.data_path)
        model.code = self.config.get("code", model.code)
        model.status = status
        model.runtime_seconds = runtime
        model.last_run = datetime.now().isoformat(timespec="seconds")
        model.artifact_path = result.get("artifact_path", model.artifact_path)
        model.metrics = result.get("metrics", {})
        UserModelStore.save(model)
