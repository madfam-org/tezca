"""
Celery tasks for background processing.
"""

import hashlib
import hmac
import json
import logging
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse as _urlparse

import requests as http_requests
from celery import shared_task
from django.utils import timezone

from .utils.webhook_transport import post_public

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).parent.parent.parent
DATA_DIR = BASE_DIR / "data"
STATUS_FILE = DATA_DIR / "ingestion_status.json"
LOG_FILE = DATA_DIR / "logs" / "ingestion.log"
PIPELINE_STATUS_FILE = DATA_DIR / "pipeline_status.json"
PIPELINE_LOG_FILE = DATA_DIR / "logs" / "pipeline.log"


def _ensure_paths():
    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "logs").mkdir(exist_ok=True, parents=True)


def _write_status(data):
    _ensure_paths()
    with open(STATUS_FILE, "w") as f:
        json.dump(data, f)


def _write_pipeline_status(data):
    _ensure_paths()
    with open(PIPELINE_STATUS_FILE, "w") as f:
        json.dump(data, f, default=str)


def _run_subprocess(cmd, log_file, cwd=None):
    """Run a subprocess, stream output to log, return (returncode, last lines)."""
    cwd = cwd or BASE_DIR
    output_lines = []
    with open(log_file, "a") as log:
        log.write(f"\n>>> {' '.join(cmd)}\n")
        log.flush()
        process = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1,
        )
        for line in process.stdout:
            log.write(line)
            log.flush()
            output_lines.append(line.rstrip())
            # Keep only last 50 lines in memory
            if len(output_lines) > 50:
                output_lines.pop(0)
        process.wait()
    return process.returncode, output_lines[-10:] if output_lines else []


@shared_task(bind=True, name="apps.api.tasks.run_ingestion")
def run_ingestion(self, params=None):
    """
    Run the ingestion pipeline as a Celery task.

    Replaces the old thread-based IngestionManager._run_process().
    The task updates a JSON status file that the API reads for progress.
    """
    _ensure_paths()

    # Build command
    cmd = ["python", "scripts/ingestion/bulk_ingest.py"]

    if params:
        mode = params.get("mode", "all")
        if mode == "all":
            cmd.append("--all")
        elif mode == "priority":
            cmd.append("--priority")
            cmd.append(str(params.get("priority_level", 1)))
        elif mode == "specific" and params.get("laws"):
            cmd.extend(["--laws", params["laws"]])
        elif mode == "tier" and params.get("tier"):
            cmd.extend(["--tier", params["tier"]])

        if params.get("skip_download"):
            cmd.append("--skip-download")

        workers = params.get("workers", 4)
        cmd.extend(["--workers", str(workers)])

    results_file = DATA_DIR / "latest_ingestion_results.json"
    cmd.extend(["--output", str(results_file)])

    # Write initial running status
    _write_status(
        {
            "status": "running",
            "message": "Starting ingestion...",
            "progress": 0,
            "timestamp": timezone.now().isoformat(),
            "params": params,
            "task_id": self.request.id,
        }
    )

    try:
        with open(LOG_FILE, "a") as log:
            log.write(
                f"\n\n--- Ingestion started at {timezone.now().isoformat()} ---\n"
            )
            log.write(f"Command: {' '.join(cmd)}\n")
            log.write(f"Celery task ID: {self.request.id}\n")

            process = subprocess.Popen(
                cmd,
                cwd=BASE_DIR,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                bufsize=1,
            )

            for line in process.stdout:
                log.write(line)
                if "Indexing" in line:
                    _write_status(
                        {
                            "status": "running",
                            "message": line.strip(),
                            "timestamp": timezone.now().isoformat(),
                            "task_id": self.request.id,
                        }
                    )

            process.wait()

        # Completion status
        status_data = {
            "timestamp": timezone.now().isoformat(),
            "task_id": self.request.id,
        }

        if process.returncode == 0:
            status_data["status"] = "completed"
            status_data["message"] = "Ingestion finished successfully"

            if results_file.exists():
                try:
                    with open(results_file, "r") as f:
                        status_data["results"] = json.load(f)
                except (json.JSONDecodeError, FileNotFoundError, OSError) as e:
                    status_data["warning"] = f"Could not read results file: {e}"
        else:
            status_data["status"] = "failed"
            status_data["message"] = f"Ingestion failed with code {process.returncode}"

        _write_status(status_data)
        return status_data

    except (subprocess.SubprocessError, FileNotFoundError, OSError) as e:
        error_status = {
            "status": "error",
            "message": f"Execution error: {str(e)}",
            "timestamp": timezone.now().isoformat(),
            "task_id": self.request.id,
        }
        _write_status(error_status)
        raise


def _build_pipeline_phases(params):
    """Build the list of pipeline phases based on params/skip flags."""
    params = params or {}
    skip_scrape = params.get("skip_scrape", False)
    skip_states = params.get("skip_states", False)
    skip_municipal = params.get("skip_municipal", False)
    skip_municipal_ojn = params.get("skip_municipal_ojn", False)
    skip_parse = params.get("skip_parse", False)
    skip_index = params.get("skip_index", False)
    workers = params.get("workers", 4)

    results_file = str(DATA_DIR / "latest_ingestion_results.json")

    phases = []

    # === PHASE GROUP 1: SCRAPING ===
    if not skip_scrape:
        phases.append(
            {
                "name": "Scrape federal catalog",
                "cmd": ["python", "scripts/scraping/scrape_federal_catalog.py"],
                "cwd": str(BASE_DIR),
            }
        )
        phases.append(
            {
                "name": "Scrape federal reglamentos",
                "cmd": ["python", "scripts/scraping/scrape_federal_reglamentos.py"],
                "cwd": str(BASE_DIR),
            }
        )
        if not skip_states:
            phases.append(
                {
                    "name": "Scrape state laws",
                    "cmd": ["python", "bulk_state_scraper.py"],
                    "cwd": str(BASE_DIR / "scripts" / "scraping"),
                }
            )
        if not skip_municipal:
            phases.append(
                {
                    "name": "Scrape municipal laws",
                    "cmd": ["python", "scripts/scraping/scrape_tier1_cities.py"],
                    "cwd": str(BASE_DIR),
                }
            )
            if not skip_municipal_ojn:
                phases.append(
                    {
                        "name": "Scrape municipal laws (OJN)",
                        "cmd": ["python", "scripts/scraping/bulk_municipal_scraper.py"],
                        "cwd": str(BASE_DIR),
                    }
                )

    # === PHASE GROUP 2: CONSOLIDATE METADATA ===
    # Always consolidate state metadata (needed for ingestion, cheap to run)
    phases.append(
        {
            "name": "Consolidate state metadata",
            "cmd": ["python", "scripts/scraping/consolidate_state_metadata.py"],
            "cwd": str(BASE_DIR),
        }
    )

    if not skip_municipal:
        phases.append(
            {
                "name": "Consolidate municipal metadata",
                "cmd": [
                    "python",
                    "scripts/scraping/consolidate_municipal_metadata.py",
                ],
                "cwd": str(BASE_DIR),
            }
        )

    # === PHASE GROUP 3: PARSE TO AKN XML ===
    if not skip_parse:
        if not skip_states:
            phases.append(
                {
                    "name": "Parse state laws to AKN XML",
                    "cmd": [
                        "python",
                        "scripts/ingestion/parse_state_laws.py",
                        "--all",
                        "--workers",
                        str(workers),
                    ],
                    "cwd": str(BASE_DIR),
                }
            )
        if not skip_municipal:
            phases.append(
                {
                    "name": "Parse municipal laws to AKN XML",
                    "cmd": [
                        "python",
                        "scripts/ingestion/parse_state_laws.py",
                        "--municipal",
                        "--all",
                        "--workers",
                        str(workers),
                    ],
                    "cwd": str(BASE_DIR),
                }
            )

    # === PHASE GROUP 4: DB INGESTION ===
    # Federal ingestion (includes its own parsing via bulk_ingest.py)
    phases.append(
        {
            "name": "Ingest federal laws",
            "cmd": [
                "python",
                "scripts/ingestion/bulk_ingest.py",
                "--all",
                "--force",
                "--workers",
                str(workers),
                "--output",
                results_file,
            ],
            "cwd": str(BASE_DIR),
        }
    )

    # Federal reglamentos ingestion
    if not skip_scrape:
        phases.append(
            {
                "name": "Ingest federal reglamentos",
                "cmd": [
                    "python",
                    "scripts/ingestion/bulk_ingest.py",
                    "--reglamentos",
                    "--force",
                    "--workers",
                    str(workers),
                ],
                "cwd": str(BASE_DIR),
            }
        )

    # State ingestion (now reads AKN paths from metadata)
    phases.append(
        {
            "name": "Ingest state laws",
            "cmd": ["python", "manage.py", "ingest_state_laws", "--all"],
            "cwd": str(BASE_DIR),
        }
    )

    # Municipal ingestion
    if not skip_municipal:
        phases.append(
            {
                "name": "Ingest municipal laws",
                "cmd": ["python", "manage.py", "ingest_municipal_laws", "--all"],
                "cwd": str(BASE_DIR),
            }
        )

    # === PHASE GROUP 5: ELASTICSEARCH INDEXING ===
    if not skip_index:
        phases.append(
            {
                "name": "Index to Elasticsearch",
                "cmd": [
                    "python",
                    "manage.py",
                    "index_laws",
                    "--all",
                    "--create-indices",
                ],
                "cwd": str(BASE_DIR),
            }
        )

    return phases


def _format_duration(seconds):
    """Format seconds into human-readable duration."""
    if seconds < 60:
        return f"{seconds:.0f}s"
    if seconds < 3600:
        return f"{seconds / 60:.1f}m"
    hours = seconds / 3600
    return f"{hours:.1f}h"


@shared_task(
    bind=True,
    name="apps.api.tasks.run_full_pipeline",
    soft_time_limit=86400,
    time_limit=90000,
)
def run_full_pipeline(self, params=None):
    """
    Run the full data collection pipeline as a Celery task.

    Orchestrates scraping, parsing, DB ingestion, and ES indexing
    as sequential subprocess phases. Errors in one phase do NOT stop
    the pipeline — it continues and reports failures at end.

    Params:
        skip_scrape (bool):   Skip all scraping phases (1-3)
        skip_states (bool):   Skip state law scraping (longest phase)
        skip_municipal (bool): Skip municipal scraping
        skip_index (bool):    Skip ES indexing
        workers (int):        Parallel workers for ingestion (default: 4)
    """
    _ensure_paths()

    phases = _build_pipeline_phases(params)
    total_phases = len(phases)
    started_at = timezone.now()
    task_id = self.request.id if self.request else None

    # Initial status
    _write_pipeline_status(
        {
            "status": "running",
            "message": "Pipeline starting...",
            "phase": phases[0]["name"] if phases else "",
            "phase_number": 0,
            "total_phases": total_phases,
            "progress": 0,
            "started_at": started_at.isoformat(),
            "timestamp": started_at.isoformat(),
            "task_id": task_id,
            "phase_results": [],
        }
    )

    with open(PIPELINE_LOG_FILE, "a") as log:
        log.write(f"\n{'=' * 70}\n")
        log.write(f"PIPELINE STARTED at {started_at.isoformat()}\n")
        log.write(f"Task ID: {task_id}\n")
        log.write(f"Params: {json.dumps(params)}\n")
        log.write(f"Phases: {total_phases}\n")
        log.write(f"{'=' * 70}\n")

    phase_results = []

    # DataOps logging (optional - fails gracefully if models not available)
    pipeline_log = _create_acquisition_log("full_pipeline", params)

    for i, phase in enumerate(phases):
        phase_number = i + 1
        phase_name = phase["name"]
        progress = int((i / total_phases) * 100)

        # Update status: starting phase
        _write_pipeline_status(
            {
                "status": "running",
                "message": f"Phase {phase_number}/{total_phases}: {phase_name}",
                "phase": phase_name,
                "phase_number": phase_number,
                "total_phases": total_phases,
                "progress": progress,
                "started_at": started_at.isoformat(),
                "timestamp": timezone.now().isoformat(),
                "task_id": task_id,
                "phase_results": phase_results,
            }
        )

        with open(PIPELINE_LOG_FILE, "a") as log:
            log.write(f"\n--- Phase {phase_number}/{total_phases}: {phase_name} ---\n")

        phase_start = time.time()

        try:
            returncode, output_tail = _run_subprocess(
                phase["cmd"],
                str(PIPELINE_LOG_FILE),
                cwd=phase.get("cwd"),
            )
            phase_duration = time.time() - phase_start

            result = {
                "phase": phase_name,
                "phase_number": phase_number,
                "returncode": returncode,
                "status": "success" if returncode == 0 else "failed",
                "duration": _format_duration(phase_duration),
                "output_tail": output_tail,
            }
        except (subprocess.SubprocessError, FileNotFoundError, OSError) as e:
            phase_duration = time.time() - phase_start
            result = {
                "phase": phase_name,
                "phase_number": phase_number,
                "returncode": -1,
                "status": "error",
                "duration": _format_duration(phase_duration),
                "error": str(e),
            }

        phase_results.append(result)

        with open(PIPELINE_LOG_FILE, "a") as log:
            log.write(
                f"--- Phase {phase_number} {result['status'].upper()} "
                f"({result['duration']}) ---\n"
            )

    # Final summary
    completed_at = timezone.now()
    total_duration = (completed_at - started_at).total_seconds()
    succeeded = sum(1 for r in phase_results if r["status"] == "success")
    failed = sum(1 for r in phase_results if r["status"] != "success")

    final_status = "completed" if failed == 0 else "completed_with_errors"

    status_data = {
        "status": final_status,
        "message": (f"Pipeline finished: {succeeded}/{total_phases} phases succeeded"),
        "phase": "done",
        "phase_number": total_phases,
        "total_phases": total_phases,
        "progress": 100,
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "duration_human": _format_duration(total_duration),
        "timestamp": completed_at.isoformat(),
        "task_id": task_id,
        "phase_results": phase_results,
        "summary": {
            "total_phases": total_phases,
            "succeeded": succeeded,
            "failed": failed,
        },
    }

    _write_pipeline_status(status_data)

    with open(PIPELINE_LOG_FILE, "a") as log:
        log.write(f"\n{'=' * 70}\n")
        log.write(f"PIPELINE {final_status.upper()} at {completed_at.isoformat()}\n")
        log.write(f"Duration: {_format_duration(total_duration)}\n")
        log.write(f"Succeeded: {succeeded}/{total_phases}\n")
        log.write(f"{'=' * 70}\n")

    # Finalize DataOps log
    _finish_acquisition_log(pipeline_log, succeeded, failed, total_phases)

    return status_data


def _create_acquisition_log(operation, params):
    """Create a DataOps AcquisitionLog entry (fails gracefully)."""
    try:
        from apps.scraper.dataops.models import AcquisitionLog

        return AcquisitionLog.objects.create(
            operation=operation,
            parameters=params or {},
        )
    except (
        Exception
    ):  # noqa: broad-except — import may fail if dataops app is not installed
        return None


def _finish_acquisition_log(log_entry, succeeded, failed, total):
    """Finalize a DataOps AcquisitionLog entry."""
    if log_entry is None:
        return
    try:
        error_summary = ""
        if failed > 0:
            error_summary = f"{failed}/{total} phases failed"
        log_entry.found = total
        log_entry.downloaded = succeeded
        log_entry.failed = failed
        log_entry.ingested = succeeded
        log_entry.finish(error_summary=error_summary)
    except Exception:  # noqa: BLE001 — best-effort logging, must not break pipeline
        pass


# ---------------------------------------------------------------------------
# Webhook delivery
# ---------------------------------------------------------------------------

WEBHOOK_TIMEOUT = 10
MAX_WEBHOOK_FAILURES = 10


@shared_task(bind=True, max_retries=3, default_retry_delay=2)
def deliver_webhook(self, subscription_id: int, event: str, payload: dict):
    """Deliver a single webhook with HMAC signature. Retries via Celery."""
    from .models import WebhookSubscription
    from .webhooks import may_receive

    try:
        subscription = WebhookSubscription.objects.select_related("api_key").get(
            pk=subscription_id
        )
    except WebhookSubscription.DoesNotExist:
        logger.warning("Webhook subscription %d no longer exists", subscription_id)
        return

    if not subscription.is_active or not may_receive(subscription.api_key):
        return

    # Defense-in-depth: re-validate URL at delivery time in case DNS changed
    validated_url = subscription.url
    try:
        from .utils.url_validation import UnsafeURLError, validate_webhook_url

        validate_webhook_url(validated_url)
    except UnsafeURLError:
        logger.warning(
            "SSRF check failed at delivery: sub=%d url=%s",
            subscription.pk,
            subscription.url,
        )
        WebhookSubscription.objects.filter(pk=subscription.pk).update(is_active=False)
        return

    body = json.dumps(
        {
            "event": event,
            "timestamp": timezone.now().isoformat(),
            "data": payload,
        },
        ensure_ascii=False,
    )

    signature = hmac.new(
        subscription.secret.encode(),
        body.encode(),
        hashlib.sha256,
    ).hexdigest()

    headers = {
        "Content-Type": "application/json",
        "X-Tezca-Event": event,
        "X-Tezca-Signature": f"sha256={signature}",
        "User-Agent": "Tezca-Webhooks/1.0",
    }

    # Explicit scheme guard (CodeQL-recognized SSRF barrier)
    if _urlparse(validated_url).scheme not in ("https", "http"):
        logger.warning(
            "Webhook URL scheme rejected at delivery: sub=%d", subscription.pk
        )
        return

    try:
        resp = post_public(
            validated_url,
            data=body,
            headers=headers,
            timeout=WEBHOOK_TIMEOUT,
        )
        if resp.status_code < 300:
            WebhookSubscription.objects.filter(pk=subscription.pk).update(
                last_triggered_at=timezone.now(),
                failure_count=0,
            )
            return
        error_msg = f"HTTP {resp.status_code}"
    except http_requests.RequestException as exc:
        error_msg = str(exc)

    # Retry via Celery if attempts remain
    if self.request.retries < self.max_retries:
        raise self.retry(exc=Exception(error_msg))

    # All retries exhausted
    new_count = subscription.failure_count + 1
    updates = {"failure_count": new_count}
    if new_count >= MAX_WEBHOOK_FAILURES:
        updates["is_active"] = False
        logger.warning(
            "Webhook auto-disabled after %d failures: sub=%d url=%s",
            new_count,
            subscription.pk,
            subscription.url,
        )

    WebhookSubscription.objects.filter(pk=subscription.pk).update(**updates)
    logger.warning(
        "Webhook delivery failed: sub=%d error=%s",
        subscription.pk,
        error_msg,
    )


# ---------------------------------------------------------------------------
# CRM webhook delivery
# ---------------------------------------------------------------------------

CRM_WEBHOOK_TIMEOUT = 10


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def deliver_crm_webhook(self, event: str, payload: dict):
    """Deliver a CRM webhook with HMAC signature. Retries via Celery."""
    from django.conf import settings

    url = getattr(settings, "CRM_WEBHOOK_URL", "")
    secret = getattr(settings, "CRM_WEBHOOK_SECRET", "")
    if not url or not secret:
        return

    body = json.dumps(
        {
            "event": event,
            "timestamp": timezone.now().isoformat(),
            "data": payload,
        },
        ensure_ascii=False,
    )

    signature = hmac.new(
        secret.encode(),
        body.encode(),
        hashlib.sha256,
    ).hexdigest()

    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Signature": f"sha256={signature}",
        "X-Webhook-Timestamp": timezone.now().isoformat(),
        "User-Agent": "Tezca-CRM-Sync/1.0",
    }

    try:
        resp = http_requests.post(
            url, data=body, headers=headers, timeout=CRM_WEBHOOK_TIMEOUT
        )
        if resp.status_code < 400:
            logger.info("CRM webhook delivered: event=%s", event)
            return
        error_msg = f"HTTP {resp.status_code}"
    except http_requests.RequestException as exc:
        error_msg = str(exc)

    logger.warning("CRM webhook failed: event=%s error=%s", event, error_msg)
    if self.request.retries < self.max_retries:
        raise self.retry(exc=Exception(error_msg))


OPERATOR_ALERT_TIMEOUT = 10


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def deliver_operator_alert(self, event: str, payload: dict):
    """Deliver an operator-facing alert webhook (HMAC-signed), Celery-retried.

    A separate channel from the CRM webhook on purpose: this carries INTERNAL
    ops signals (e.g. a corpus-watch hit — the next ciclo's SEP calendario
    acuerdo appeared and an operator must pin+re-vendor+re-seed), which must not
    ride a customer-CRM channel. No-ops when OPERATOR_ALERT_WEBHOOK_URL/SECRET
    are unset, so an unconfigured deploy simply keeps the existing log +
    AcquisitionLog trail without an extra failure.
    """
    from django.conf import settings

    url = getattr(settings, "OPERATOR_ALERT_WEBHOOK_URL", "")
    secret = getattr(settings, "OPERATOR_ALERT_WEBHOOK_SECRET", "")
    if not url or not secret:
        return

    body = json.dumps(
        {"event": event, "timestamp": timezone.now().isoformat(), "data": payload},
        ensure_ascii=False,
    )
    signature = hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Signature": f"sha256={signature}",
        "X-Webhook-Timestamp": timezone.now().isoformat(),
        "User-Agent": "Tezca-Operator-Alert/1.0",
    }

    try:
        resp = http_requests.post(
            url, data=body, headers=headers, timeout=OPERATOR_ALERT_TIMEOUT
        )
        if resp.status_code < 400:
            logger.info("Operator alert delivered: event=%s", event)
            return
        error_msg = f"HTTP {resp.status_code}"
    except http_requests.RequestException as exc:
        error_msg = str(exc)

    logger.warning("Operator alert failed: event=%s error=%s", event, error_msg)
    if self.request.retries < self.max_retries:
        raise self.retry(exc=Exception(error_msg))


# ---------------------------------------------------------------------------
# Billing event stream consumer
# ---------------------------------------------------------------------------


@shared_task(name="apps.api.tasks.poll_billing_stream")
def poll_billing_stream():
    """Poll the MADFAM billing event stream and process pending events.

    Runs every 30 seconds via Celery Beat. Reads from the
    ``madfam:billing-events`` Redis Stream using consumer group
    ``tezca-consumers``.
    """
    from .billing_stream_consumer import poll_billing_events

    result = poll_billing_events()
    if result.get("processed", 0) > 0 or result.get("errors", 0) > 0:
        logger.info(
            "Billing stream poll: processed=%d errors=%d",
            result["processed"],
            result["errors"],
        )
    return result


# ---------------------------------------------------------------------------
# Trial expiry
# ---------------------------------------------------------------------------


@shared_task(name="apps.api.tasks.expire_trials")
def expire_trials():
    """Expire finished trials by clearing trial fields."""
    from .models import APIKey

    now = timezone.now()
    expired = APIKey.objects.filter(
        trial_tier__isnull=False,
        trial_ends_at__lt=now,
    )
    count = expired.update(
        trial_tier=None,
        trial_ends_at=None,
        trial_cc_provided=False,
    )
    if count:
        logger.info("Expired %d trial(s)", count)
    return count


# ---------------------------------------------------------------------------
# Alerts about the laws a person follows
# ---------------------------------------------------------------------------


@shared_task(name="apps.api.tasks.notify_followers")
def notify_followers():
    """Write the messages of the day, or only count them: LAW_ALERTS_ENABLED."""
    from .alerts import notify_changes

    # To the hour, so that two runs neither overlap nor leave seconds out.
    result = notify_changes(
        until=timezone.now().replace(minute=0, second=0, microsecond=0)
    )
    logger.info("Alerts: %s", result)
    return result


# ---------------------------------------------------------------------------
# Request log retention
# ---------------------------------------------------------------------------

PURGE_BATCH_SIZE = 5000


@shared_task(name="apps.api.tasks.purge_request_logs")
def purge_request_logs(dry_run=False):
    """Delete usage and search rows older than REQUEST_LOG_RETENTION_DAYS.

    Counts and deletes nothing when ``dry_run`` is true or while
    REQUEST_LOG_PURGE_ENABLED is off (the default). Not in CELERY_BEAT_SCHEDULE.
    """
    from django.conf import settings

    from .models import APIUsageLog, SearchQuery

    dry_run = dry_run or not settings.REQUEST_LOG_PURGE_ENABLED
    cutoff = timezone.now() - timezone.timedelta(
        days=settings.REQUEST_LOG_RETENTION_DAYS
    )
    result = {"dry_run": dry_run, "cutoff": cutoff.isoformat()}
    for model in (APIUsageLog, SearchQuery):
        expired = model.objects.filter(created_at__lt=cutoff)
        if dry_run:
            count = expired.count()
        else:
            # In batches, so that a first run over a long backlog does not hold
            # one long transaction.
            count = 0
            while ids := list(
                expired.order_by("pk").values_list("pk", flat=True)[:PURGE_BATCH_SIZE]
            ):
                count += model.objects.filter(pk__in=ids).delete()[0]
        result[model.__name__] = count
    logger.info("Request log purge: %s", result)
    return result
