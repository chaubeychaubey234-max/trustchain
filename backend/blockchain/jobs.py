"""
Background mining jobs with live progress.

Mining runs in a worker thread so the browser can poll real progress (current
nonce, last hash tried, hash rate). Only one job runs at a time per process,
which also prevents two miners from forking the chain. The job registry is
in-memory: run the development server (single process) for the live demo.
"""
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field

from django.db import close_old_connections

from trustchain.errors import DomainError, MiningInProgress, NotFound

from . import services

_jobs: dict[str, "MiningJob"] = {}
_registry_lock = threading.Lock()
_mining_lock = threading.Lock()
MAX_JOBS_KEPT = 50


@dataclass
class MiningJob:
    id: str
    user_id: int
    miner_address: str
    difficulty: int
    status: str = "queued"  # queued | validating | mining | committing | completed | failed
    current_nonce: int = 0
    last_hash: str = ""
    hash_rate: int = 0
    elapsed: float = 0.0
    transactions_included: int | None = None
    transactions_rejected: int | None = None
    result: dict | None = None
    error: str | None = None
    started_at: float = field(default_factory=time.time)
    finished_at: float | None = None

    def to_dict(self):
        data = asdict(self)
        data.pop("user_id")
        data["elapsed"] = round(self.elapsed if self.finished_at else time.time() - self.started_at, 2)
        return data


def _progress(job: MiningJob):
    def update(stage, **info):
        if stage == "validated":
            job.status = "mining"
            job.transactions_included = info["included"]
            job.transactions_rejected = info["rejected"]
        elif stage == "mining":
            job.current_nonce = info["nonce"]
            job.last_hash = info["last_hash"]
            job.elapsed = info["elapsed"]
            job.hash_rate = int(info["nonce"] / info["elapsed"]) if info["elapsed"] > 0 else 0
        elif stage == "committing":
            job.status = "committing"
            job.current_nonce = info["nonce"]
            job.last_hash = info["last_hash"]

    return update


def _run(job: MiningJob, wallet_id: int):
    from wallet.models import Wallet

    close_old_connections()
    try:
        wallet = Wallet.objects.get(pk=wallet_id)
        job.status = "validating"
        result = services.mine_block(wallet, progress=_progress(job))
        job.result = result
        job.current_nonce = result["nonce"]
        job.last_hash = result["block_hash"]
        job.hash_rate = result["hash_rate"]
        job.elapsed = result["seconds"]
        job.status = "completed"
    except DomainError as exc:
        job.status, job.error = "failed", exc.message
    except Exception as exc:  # report unexpected failures to the UI instead of hanging
        job.status, job.error = "failed", f"Mining failed: {exc}"
    finally:
        job.finished_at = time.time()
        _mining_lock.release()
        close_old_connections()


def start_job(user, wallet) -> MiningJob:
    from django.conf import settings

    if not _mining_lock.acquire(blocking=False):
        running = next((j for j in _jobs.values() if j.finished_at is None), None)
        raise MiningInProgress(
            "A block is already being mined. Wait for it to finish.",
            details={"job_id": running.id if running else None},
        )
    try:
        services.ensure_genesis()
        job = MiningJob(id=uuid.uuid4().hex, user_id=user.pk, miner_address=wallet.address, difficulty=settings.MINING_DIFFICULTY)
        with _registry_lock:
            _jobs[job.id] = job
            if len(_jobs) > MAX_JOBS_KEPT:
                for old_id in sorted(_jobs, key=lambda k: _jobs[k].started_at)[: len(_jobs) - MAX_JOBS_KEPT]:
                    if _jobs[old_id].finished_at:
                        _jobs.pop(old_id, None)
        threading.Thread(target=_run, args=(job, wallet.pk), daemon=True, name=f"miner-{job.id[:8]}").start()
    except BaseException:
        # The worker thread releases the lock when it finishes; if it never
        # started, release it here or every later mining request returns 409.
        _mining_lock.release()
        raise
    return job


def get_job(job_id: str) -> MiningJob:
    job = _jobs.get(job_id)
    if not job:
        raise NotFound("Mining job not found. It may have expired after a server restart.")
    return job


def active_job() -> MiningJob | None:
    return next((j for j in _jobs.values() if j.finished_at is None), None)
