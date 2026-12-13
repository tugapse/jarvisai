"""Background knowledge builds for the server API (one at a time).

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
    """
    Translates a localized string key.

    Args:
        key: The localization key.
        **kwargs: Keyword arguments to format into the string.

    Returns:
        The translated string.
    """
    return LocaleService.get_instance().get(f"modules.server.services.knowledge_builds.{key}", **kwargs)


MAX_EVENTS = 200


class KnowledgeBuildJob:
    """
    Represents a single knowledge build job.

    Stores the state, parameters, and event history for a running or completed build.
    """
    def __init__(self, project: str, params: Dict[str, Any]):
        """
        Initializes a new KnowledgeBuildJob.

        Args:
            project: The project identifier for the build.
            params: A dictionary of parameters passed to the build process.
        """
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
        """
        Records a progress event for the job.

        Keeps the event list bounded by MAX_EVENTS.

        Args:
            event: The progress event dictionary.
        """
        self.events.append({**event, "at": time.time()})
        del self.events[:-MAX_EVENTS]

    def info(self) -> Dict[str, Any]:
        """
        Returns a summary dictionary containing the current status and history of the job.

        Returns:
            A dictionary containing job metadata, state, and recent events.
        """
        last = self.events[-1] if self.events else None
        return {"job_id": self.job_id, "state": self.state, "project": self.project, "params": self.params,
                "started_at": self.started_at, "finished_at": self.finished_at, "last_event": last,
                "events": self.events[-20:], "report": self.report, "error": self.error}


class KnowledgeBuildService:
    """
    Manages the lifecycle of knowledge build jobs.

    This service ensures that only one build runs at a time and manages the necessary
    model leases via BrainHub.
    """
    def __init__(self, brain_hub: Any, agent_service: Any, knowledge_module: Any):
        """
        Initializes the KnowledgeBuildService.

        Args:
            brain_hub: The BrainHub instance managing model leases.
            agent_service: The service responsible for running agent tasks.
            knowledge_module: The module containing the core build logic.
        """
        self.brain_hub = brain_hub
        self.agent_service = agent_service
        self.module = knowledge_module
        self.current: Optional[KnowledgeBuildJob] = None
        self.jobs: Dict[str, KnowledgeBuildJob] = {}
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        """
        Checks if a knowledge build is currently running.

        Returns:
            True if a build is active, False otherwise.
        """
        return self.current is not None and self.current.state == "running"

    def status(self, project: str) -> Dict[str, Any]:
        """
        Retrieves the status for a specific project.

        Args:
            project: The project name to check status for.

        Returns:
            The status dictionary returned by the underlying module service.
        """
        return self.module.get_instance().service.status(project)

    def start(self, project: str, **params) -> KnowledgeBuildJob:
        """
        Starts a new knowledge build job.

        This method acquires a model lease and checks for concurrent runs.

        Args:
            project: The project identifier for the build.
            **params: Parameters to pass to the build process.

        Returns:
            The newly created KnowledgeBuildJob instance.

        Raises:
            AgentApiError: If a build is already running or an agent run is in progress.
        """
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
        """
        Acquires a lease on the most recently used model.

        This method ensures that a model is loaded and held for the duration of the build.

        Returns:
            A lease object acquired from BrainHub.

        Raises:
            AgentApiError: If no model is currently loaded or if the model is busy.
        """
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
        """
        The main execution loop for the knowledge build job, run in a separate thread.

        Handles execution, progress reporting, and cleanup of the model lease.

        Args:
            job: The KnowledgeBuildJob instance being executed.
            params: The parameters passed to the build.
            lease: The acquired model lease object.
        """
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
        """
        Retrieves a specific job by its ID.

        Args:
            job_id: The unique identifier of the job.

        Returns:
            The KnowledgeBuildJob instance.

        Raises:
            AgentApiError: If the job ID is not found.
        """
        from ai.modules.server.services.agent_runs import AgentApiError
        job = self.jobs.get(job_id)
        if job is None:
            raise AgentApiError(404, _t("error.unknown_build", job_id=job_id))
        return job

    def cancel(self, job_id: str) -> None:
        """
        Signals a running job to cancel.

        Args:
            job_id: The unique identifier of the job to cancel.

        Raises:
            AgentApiError: If the job ID is not found.
        """
        self.get(job_id).cancel_event.set()