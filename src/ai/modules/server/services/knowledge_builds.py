"""
Background knowledge builds for the server API (one at a time).

A build uses the most recently used loaded model, so it holds a lease on it like an agent run
does (BrainHub.acquire_agent), and refuses to start while an agent run is active; agent runs
refuse to start while a build runs.
"""

import threading
import time
import uuid
from typing import Any, Dict, List, Optional

import ai.functions as func
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    return LocaleService.get_instance().get(f"modules.server.services.knowledge_builds.{key}", **kwargs)


MAX_EVENTS = 200


class KnowledgeBuildJob:
    def __init__(self, project: str, params: Dict[str, Any]):
        self.job_id = uuid.uuid4().hex[:12]
        self.project = project
        self.params = params
        self.state = "running"          # running | done | failed | cancelled
        self.events: List[Dict[str, Any]] = []
        self.report: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.started_at = time.time()
        self.finished_at: Optional[float] = None
        self.cancel_event = threading.Event()

    def progress(self, event: Dict[str, Any]) -> None:
        self.events.append({**event, "at": time.time()})
        del self.events[:-MAX_EVENTS]

    def info(self) -> Dict[str, Any]:
        last = self.events[-1] if self.events else None
        return {"job_id": self.job_id, "state": self.state, "project": self.project, "params": self.params,
                "started_at": self.started_at, "finished_at": self.finished_at, "last_event": last,
                "events": self.events[-20:], "report": self.report, "error": self.error}


class KnowledgeBuildService:
    def __init__(self, brain_hub: Any, agent_service: Any, knowledge_module: Any):
        self.brain_hub = brain_hub
        self.agent_service = agent_service
        self.module = knowledge_module
        self.current: Optional[KnowledgeBuildJob] = None
        self.jobs: Dict[str, KnowledgeBuildJob] = {}
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        return self.current is not None and self.current.state == "running"

    def status(self, project: str) -> Dict[str, Any]:
        return self.module.get_instance().service.status(project)

    def start(self, project: str, **params) -> KnowledgeBuildJob:
        from ai.modules.server.services.agent_runs import AgentApiError
        with self._lock:
            if self.busy:
                raise AgentApiError(409, _t("error.build_already_running"))
            if self.agent_service is not None and self.agent_service.busy:
                raise AgentApiError(409, _t("error.agent_run_in_progress"))
            lease = self._claim_model()
            self.brain_hub.knowledge_building = True
            job = KnowledgeBuildJob(project, {k: v for k, v in params.items() if v is not None})
            self.current = job
            self.jobs[job.job_id] = job
        threading.Thread(target=self._run, args=(job, params, lease), daemon=True,
                         name=f"kb-build-{job.job_id}").start()
        return job

    def _claim_model(self):
        """A lease on the model used last; never loads or frees one (409 when none is loaded)."""
        from ai.modules.server.services.agent_runs import AgentApiError
        from ai.modules.server.brain_hub import ON_BUSY_FAIL
        from ai.modules.server.exceptions import ModelBusyError, ModelLoadError, ModelNotFoundError
        model = getattr(self.brain_hub, "current_model_id", None)
        if not model:
            raise AgentApiError(409, _t("error.no_model_loaded"))
        try:
            return self.brain_hub.acquire_agent(model, on_busy=ON_BUSY_FAIL, client="knowledge build")
        except (ModelBusyError, ModelLoadError, ModelNotFoundError) as e:
            raise AgentApiError(409, str(e))

    def _run(self, job: KnowledgeBuildJob, params: Dict[str, Any], lease) -> None:
        try:
            service = self.module.get_instance().service
            job.report = service.build(job.project, llm=lease.llm,
                                       on_progress=job.progress, cancel_event=job.cancel_event, **params)
            job.state = "cancelled" if job.report.get("cancelled") else "done"
        except Exception as e:
            func.error(_t("error.build_failed", job_id=job.job_id, e=e))
            job.state, job.error = "failed", str(e)
        finally:
            job.finished_at = time.time()
            lease.release()
            self.brain_hub.knowledge_building = False

    def get(self, job_id: str) -> KnowledgeBuildJob:
        from ai.modules.server.services.agent_runs import AgentApiError
        job = self.jobs.get(job_id)
        if job is None:
            raise AgentApiError(404, _t("error.unknown_build", job_id=job_id))
        return job

    def cancel(self, job_id: str) -> None:
        self.get(job_id).cancel_event.set()
