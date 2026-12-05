import logging
import threading
import time
import uuid
import logs
import rules
from flow import CookingFlow

KEEP_FINISHED_JOBS = 500
FAILED = "The kitchen had a problem and nothing was served. Please try again."
log = logging.getLogger("uvicorn.error")


class KitchenError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def summary(state):
    served = state.served
    rounds = [{"attempt": r["attempt"], "title": r["recipe"]["title"], "score": r["score"],
               "comment": r["comment"], "allergy_problem": r["allergy_problem"]} for r in state.rounds]
    dish = None
    if served:
        dish = {**served["recipe"], **served["nutrition"], "score": served["score"],
                "comment": served["comment"], "improvement": served["improvement"]}
    redos = max(0, state.attempt - 1)
    return {
        "outcome": state.outcome,
        "reason": state.reason,
        "usable": state.usable,
        "set_aside": state.set_aside,
        "dish": dish,
        "rounds": rounds,
        "redos": redos,
        "result": {"outcome": state.outcome, "points": served["score"] if served else 0, "effort": redos},
    }


class Kitchen:
    def __init__(self):
        self.jobs = {}
        self.running = {}
        self.lock = threading.Lock()

    def start(self, player, ingredients, allergies, servings, background=True):
        order = {"ingredients": rules.clean_ingredients(ingredients),
                 "allergies": rules.clean_allergies(allergies),
                 "servings": rules.clean_servings(servings)}
        with self.lock:
            if player in self.running:
                raise KitchenError("Your kitchen is still cooking. Wait for that dish first.", 409)
            job = {"id": uuid.uuid4().hex, "player": player, "status": "cooking", "order": order,
                   "progress": ["Order received."], "result": None, "created": time.time(),
                   "request_id": logs.REQUEST_ID.get()}
            self.jobs[job["id"]] = job
            self.running[player] = job["id"]
            self.forget_old_jobs()
        if background:
            threading.Thread(target=self.cook, args=(job,), daemon=True).start()
        else:
            self.cook(job)
        return self.view(job["id"], player)

    def cook(self, job):
        logs.bind(request_id=job.get("request_id", ""), player=job["player"], game_id=job["id"])
        try:
            flow = CookingFlow()
            flow.progress_hook = job["progress"].append
            flow.kickoff(inputs=job["order"])
            job["result"] = summary(flow.state)
            job["status"] = flow.state.outcome or "failed"
            logs.log_event("INFO", "job_finished", game="kitchen", outcome=job["status"], attempts=flow.state.attempt)
        except Exception as exc:
            logs.log_event("ERROR", "job_failed", game="kitchen", error=type(exc).__name__, detail=str(exc))
            job["status"] = "failed"
            job["result"] = None
            job["progress"].append(FAILED)
        finally:
            with self.lock:
                self.running.pop(job["player"], None)

    def forget_old_jobs(self):
        extra = len(self.jobs) - KEEP_FINISHED_JOBS
        if extra <= 0:
            return
        finished = sorted((j for j in self.jobs.values() if j["status"] != "cooking"), key=lambda j: j["created"])
        for job in finished[:extra]:
            self.jobs.pop(job["id"], None)

    def view(self, job_id, player):
        job = self.jobs.get(job_id)
        if job is None or job["player"] != player:
            raise KitchenError("Order not found.", 404)
        return {"id": job["id"], "status": job["status"], "order": job["order"],
                "progress": list(job["progress"]), "result": job["result"]}


_kitchen = None


def get_kitchen():
    global _kitchen
    if _kitchen is None:
        _kitchen = Kitchen()
    return _kitchen


def reset_kitchen():
    global _kitchen
    _kitchen = None
