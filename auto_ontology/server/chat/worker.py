# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""Long-lived prewarmed agent subprocess + a single-slot warm pool.

The agent pipeline is sync Python that spends most of its time inside
C-level calls (psycopg, httpx, embedding clients). We can't interrupt
those from another Python thread, so cancellation has to go through the
OS via process kill — same constraint as before.

What's new vs. spawn-per-request: we keep **one** subprocess alive
between requests. It imports the agent and builds the
retriever/connector singletons once, then loops on an input queue:
``("ask", question)`` → stream agent events on the output queue → idle
again. The cold-start cost is paid at server boot and at each cancel
(when we kill+respawn), not per request.

The router (see ``router.py``) now allows one in-flight stream *per
conversation* rather than one globally, so any number of conversations may
run concurrently. This pool still only keeps a single warm standby: the
first conversation to ask finds it prewarmed, and any additional concurrent
conversations simply pay a cold start (``acquire()`` spawns a fresh
subprocess on demand) — there is no cap on how many can run at once, just
no more than one pre-warmed spare at a time.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import threading
from queue import Empty
from typing import Any, Generator

logger = logging.getLogger(__name__)

# Wire-format tags. ``ready`` is sent once after imports + retriever/connector
# init complete, so the pool can tell a warming worker from a fully usable
# one (the parent doesn't strictly *need* to wait — submit() will just block
# on the worker's in_queue.get() until the loop runs — but knowing readiness
# helps with logging/health checks).
_TAG_READY = "ready"
_TAG_EVENT = "event"
_TAG_DONE = "done"
_TAG_ERROR = "error"

# Inbound message tags (parent → worker).
_MSG_ASK = "ask"

# How often events() polls the outbound queue. Doubles as the heartbeat
# cadence the router uses to write SSE comments.
_QUEUE_POLL_S = 0.25

# Grace window between SIGTERM and SIGKILL.
_TERMINATE_GRACE_S = 1.0


def _worker_loop(
    in_q: "mp.Queue[tuple[str, Any]]",
    out_q: "mp.Queue[tuple[str, Any]]",
) -> None:
    """Subprocess entry: import once, then process ``ask`` messages forever."""

    # `multiprocessing` with the `spawn` start method does NOT inherit the
    # parent's logging configuration — the child runs straight into this
    # function, never executing the parent's `logging.basicConfig` call in
    # `auto_ontology.server.__main__`. Without re-applying it here, INFO-level logs
    # from the agent ("Final answer (Xs):", per-step traces, etc.) are
    # silently dropped because Python's default root level is WARNING.
    # Subprocess stdout/stderr are inherited from the parent, so once
    # configured, log lines flow into the same terminal as everything else.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        from auto_ontology.retrieval.text_to_sql.main import (
            stream_agent_response,
        )
        from auto_ontology.retrieval.text_to_sql.follow_up import resolve_follow_up

        from auto_ontology.connectors import get_connectors
        from auto_ontology.utils.llm_invoke import (
            get_llm_client,
            get_non_reasoning_llm_client,
        )
        from auto_ontology.utils import (
            get_data_objects_retriever,
            get_semantic_objects_retriever,
        )
        from auto_ontology.server.chat.settings_dal import (
            fetch_acronyms,
            fetch_custom_prompts,
        )

        # Eagerly build the heavyweights so they're hot before the first ask.
        data_retriever = get_data_objects_retriever()
        semantic_retriever = get_semantic_objects_retriever()
        connectors = get_connectors()
        try:
            follow_up_llm = get_non_reasoning_llm_client(max_tokens=1024)
        except Exception:
            try:
                follow_up_llm = get_llm_client(max_tokens=1024)
            except Exception:
                logger.exception(
                    "No LLM available for follow-up resolution; using raw questions"
                )
                follow_up_llm = None
    except BaseException as exc:  # noqa: BLE001 — surface init failure to parent
        logger.exception("Worker init failed")
        try:
            out_q.put((_TAG_ERROR, f"Worker init failed: {exc}"))
            out_q.put((_TAG_DONE, None))
        except Exception:  # noqa: BLE001
            pass
        return

    try:
        out_q.put((_TAG_READY, None))
    except Exception:  # noqa: BLE001
        return

    while True:
        try:
            message = in_q.get()
        except (EOFError, OSError):
            return
        if not isinstance(message, tuple) or len(message) != 2:
            continue
        tag, payload = message
        if tag != _MSG_ASK:
            continue

        (
            question,
            prediction,
            target_db,
            subject_token,
            conversation_history,
            evidence,
            personal,
            model_pick,
            tenant_db,
            *rest,
        ) = payload
        # ADR-14: whether this chat turn may reach SQL (decided by the chat route); an older caller that does not
        # say gets no SQL (fail closed)
        sql_allowed = bool(rest[0]) if rest else False
        # the caller's organisation: its glossary and custom prompts only (roadmap spec 0.3)
        tenant_id = rest[1] if len(rest) > 1 else None
        # spec 2.1: the gateway turn the chat route opened, so every query of this run goes through Gateway.invoke
        harness_turn = rest[2] if len(rest) > 2 else None
        try:
            # Connections are resolved once at worker init. If that
            # lookup came back empty — the store not yet reachable when this
            # subprocess booted, or the first connection created afterwards —
            # the snapshot would stay empty for the life of the process and
            # every question would fail with "missing required 'connectors'"
            # until the pod restarted. Re-resolve lazily so the worker heals
            # itself; get_connectors() caches a non-empty result and only
            # retries while there is nothing to cache, so this costs nothing
            # on the normal path.
            #
            # This has to run BEFORE ``ask_connectors`` is bound: binding first
            # would capture the stale empty list, and rebinding ``connectors``
            # here would not update it, leaving the healing ineffective.
            if not connectors:
                connectors = get_connectors()

            # Per-user Databricks auth trades the prewarmed connectors for ones
            # bound to the caller's exchanged token. Databricks connectors open
            # connections per operation, so rebuilding them here is cheap.
            if subject_token is not None:
                from auto_ontology.connectors.registry import (
                    get_connectors_for_subject_token,
                )

                ask_connectors = get_connectors_for_subject_token(subject_token)
            else:
                ask_connectors = connectors
            # Tenancy: only the organisation's own database is reachable for this question.
            if tenant_db:
                ask_connectors = [c for c in ask_connectors if str(c.database_name).casefold() == str(tenant_db).casefold()]
                if not ask_connectors and subject_token is None:
                    # a connection added after this worker started: reload the snapshot once
                    from auto_ontology.connectors.registry import invalidate_connectors_cache

                    invalidate_connectors_cache()
                    connectors = get_connectors()
                    ask_connectors = [c for c in connectors if str(c.database_name).casefold() == str(tenant_db).casefold()]

            is_follow_up, processing_question = resolve_follow_up(
                question=question,
                history=conversation_history,
                llm=follow_up_llm,
            )
            logger.info(
                "Conversation context resolution: follow_up=%s processing_question=%s",
                is_follow_up,
                processing_question,
            )
            custom_prompts = fetch_custom_prompts(tenant_id)
            if personal:
                custom_prompts = f"{custom_prompts}\n\n{personal}" if custom_prompts else personal

            agent_payload = {
                "question": question,
                "evidence": evidence or "",
                "processing_question": processing_question,
                "prediction": prediction,
                "data_retriever": data_retriever,
                "semantic_retriever": semantic_retriever,
                "connectors": ask_connectors,
                "acronyms": fetch_acronyms(tenant_id),
                "custom_prompts": custom_prompts,
                "sql_allowed": sql_allowed,
            }
            if target_db:
                agent_payload["target_db"] = target_db
            # the model chosen in the chat box, for this question only
            from auto_ontology.utils.llm_invoke import set_model_pick

            set_model_pick(model_pick)
            # units and currencies of the answer come from the organisation's metric registry (spec 1.3)
            from auto_ontology.retrieval.text_to_sql.answer_from_rows import set_tenant

            set_tenant(tenant_id)
            from auto_ontology.retrieval.text_to_sql.chat_sql import set_harness_turn  # noqa: PLC0415

            from auto_ontology.harness import flags  # noqa: PLC0415

            # the person's own data question with the harness on: its SQL runs through the gateway turn or not at all
            set_harness_turn(harness_turn, required=bool(sql_allowed) and flags.harness_enabled())
            from auto_ontology.server import ai_budget  # noqa: PLC0415

            try:
                with ai_budget.for_tenant(ai_budget.tenant_for_database(tenant_db), "chat"):
                    for event in stream_agent_response(agent_payload):
                        out_q.put((_TAG_EVENT, event))
            finally:
                set_model_pick(None)
                set_tenant(None)
                set_harness_turn(None)
        except BaseException as exc:  # noqa: BLE001 — surface to parent
            logger.exception("Agent run failed")
            try:
                out_q.put((_TAG_ERROR, str(exc)))
            except Exception:  # noqa: BLE001
                pass
        finally:
            try:
                out_q.put((_TAG_DONE, None))
            except Exception:  # noqa: BLE001
                pass


class PrewarmedWorker:
    """A subprocess running ``_worker_loop`` — imports done, ready to ask.

    Lifecycle:

        worker = PrewarmedWorker()  # spawns subprocess; returns immediately
        worker.submit(question)     # enqueue question
        for event in worker.events():  # iterate until DONE / proc death
            ...
        # Optionally reuse: worker is now idle, can take another submit().
        worker.kill()               # SIGTERM → SIGKILL; idempotent
    """

    def __init__(self) -> None:
        self._ctx = mp.get_context("spawn")
        self._in_q: "mp.Queue[tuple[str, Any]]" = self._ctx.Queue()
        self._out_q: "mp.Queue[tuple[str, Any]]" = self._ctx.Queue()
        self._proc = self._ctx.Process(
            target=_worker_loop,
            args=(self._in_q, self._out_q),
            daemon=True,
        )
        self._proc.start()

    def is_alive(self) -> bool:
        return self._proc.is_alive()

    def submit(
        self,
        question: str,
        prediction: bool | None = None,
        target_db: str | None = None,
        subject_token: str | None = None,
        conversation_history: list[dict[str, str | None]] | None = None,
        evidence: str | None = None,
        personal: str | None = None,
        model: str | None = None,
        tenant_db: str | None = None,
        sql_allowed: bool = False,
        tenant_id: str | None = None,
        harness_turn: tuple[str, str, str | None] | None = None,
    ) -> None:
        """Ask *question*, optionally forcing the prediction/SQL branch.

        *prediction* mirrors the API parameter: True or False skips the
        classification step, None classifies as usual.
        *target_db* scopes the run to one connected database when set.
        *subject_token* is the caller's SSO JWT. When present the worker builds
        per-user connectors for this question instead of using the prewarmed
        ones, so SQL executes under that user's own Databricks grants.
        *evidence* is optional authoritative evidence kept separate from
        the question.
        *personal* is the reader's style block (ECL Narrator personalisation):
        it is added to the custom prompts and shapes only the answer's wording.
        *tenant_db* is the caller's organisation's database: the only connector the question may use.
        *sql_allowed* (ADR-14) is True only for the person's own chat question about the data; otherwise the agent
        answers from metadata and never builds or runs SQL.
        *tenant_id* is the caller's organisation: only its acronyms and custom prompts reach the agent.
        *harness_turn* (spec 2.1) is ``(user id, turn id, conversation id)`` of the gateway turn the chat route opened;
        with it every query the agent runs goes through ``Gateway.invoke("data.sql_read")``.
        """
        self._in_q.put(
            (
                _MSG_ASK,
                (
                    question,
                    prediction,
                    target_db,
                    subject_token,
                    conversation_history or [],
                    evidence,
                    personal or "",
                    model,
                    tenant_db,
                    sql_allowed,
                    tenant_id,
                    harness_turn,
                ),
            )
        )

    def events(self) -> Generator[dict[str, Any] | None, None, None]:
        """Yield agent events for the current question.

        ``None`` is yielded when the queue is empty so the router can write
        an SSE heartbeat comment to keep proxies/load balancers happy.
        Returns when the worker emits ``done`` or the subprocess dies.
        Raises ``RuntimeError`` on worker-reported errors.
        """

        while True:
            try:
                tag, value = self._out_q.get(timeout=_QUEUE_POLL_S)
            except Empty:
                if not self._proc.is_alive():
                    return
                yield None
                continue
            if tag == _TAG_DONE:
                return
            if tag == _TAG_ERROR:
                raise RuntimeError(value)
            if tag == _TAG_READY:
                # Drained from a previous-readiness or warm-replay; ignore.
                continue
            yield value  # _TAG_EVENT

    def drain_until_ready(self, timeout: float | None = None) -> bool:
        """Block until the subprocess has finished its imports.

        Returns False if the worker errored or didn't become ready within
        the timeout. The pool uses this on warm spawns to log health; the
        request path doesn't need to wait — submit/events handle a still-
        warming worker transparently (they just block longer).
        """

        try:
            tag, _ = self._out_q.get(timeout=timeout)
        except Empty:
            return False
        return tag == _TAG_READY

    def kill(self) -> None:
        proc = self._proc
        if not proc.is_alive():
            return
        proc.terminate()
        proc.join(timeout=_TERMINATE_GRACE_S)
        if proc.is_alive():
            proc.kill()
            proc.join(timeout=_TERMINATE_GRACE_S)


class WarmPool:
    """Maintains exactly one prewarmed standby worker.

    * ``acquire()`` — take the standby (or cold-start synchronously if it
      isn't there yet); does NOT immediately spawn a replacement, since the
      caller decides whether the acquired worker will be returned (natural
      end) or killed (cancel).
    * ``return_alive(w)`` — request finished naturally; if ``w`` is still
      alive, put it back as the standby (no fresh spawn needed). Otherwise
      spawn a new standby.
    * ``replace(w)`` — request was cancelled; kill ``w`` and spawn a new
      standby in the background.

    All spawn work happens off the request thread so we never block a POST
    on subprocess startup unless the standby genuinely isn't there yet.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._standby: PrewarmedWorker | None = None
        self._spawn_async()

    def _spawn_async(self) -> None:
        threading.Thread(target=self._spawn_sync, daemon=True).start()

    def _spawn_sync(self) -> None:
        worker = PrewarmedWorker()
        # Block here (off the request path) until imports complete, so
        # ``acquire()`` is more likely to hand back a fully warm worker.
        # We don't enforce a timeout — initial imports can be slow on
        # cold caches and we'd rather wait than serve a half-warm one.
        worker.drain_until_ready()
        with self._lock:
            if self._standby is None:
                self._standby = worker
                return
        # A concurrent return_alive filled the slot first; drop the spare.
        worker.kill()

    def acquire(self) -> PrewarmedWorker:
        with self._lock:
            w = self._standby
            self._standby = None
        if w is not None and w.is_alive():
            return w
        # Standby missing/dead — pay cold start synchronously this once.
        w = PrewarmedWorker()
        w.drain_until_ready()
        return w

    def return_alive(self, worker: PrewarmedWorker) -> None:
        if not worker.is_alive():
            self._spawn_async()
            return
        with self._lock:
            if self._standby is None:
                self._standby = worker
                return
        worker.kill()

    def replace(self, worker: PrewarmedWorker) -> None:
        worker.kill()
        with self._lock:
            if self._standby is not None and self._standby.is_alive():
                return
        self._spawn_async()

    def shutdown(self) -> None:
        """Tear down on server shutdown so we don't leak orphaned subprocs."""

        with self._lock:
            standby = self._standby
            self._standby = None
        if standby is not None:
            standby.kill()


_pool: WarmPool | None = None
_pool_lock = threading.Lock()


def get_pool() -> WarmPool:
    """Lazily-initialised module-level pool. Safe under thread races."""

    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = WarmPool()
        return _pool


def shutdown_pool() -> None:
    global _pool
    with _pool_lock:
        pool = _pool
        _pool = None
    if pool is not None:
        pool.shutdown()


def refresh_chat_workers() -> None:
    """Replace the warm standby worker so the next request loads fresh connectors."""
    pool = get_pool()
    with pool._lock:
        standby = pool._standby
        pool._standby = None
    if standby is not None:
        standby.kill()
    pool._spawn_async()
