"""Chaos Engineering Playground Control Plane FastAPI server."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .models import (
    ExperimentCreate,
    ExperimentRecord,
    ProfilePresetResponse,
    ResilienceConfig,
)
from .orchestrator import PROFILE_PRESETS, orchestrator


@asynccontextmanager
async def lifespan(_: FastAPI):
    orchestrator.start()
    yield
    orchestrator.stop()


app = FastAPI(
    title="Chaos Engineering Playground API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "chaos-api", "driver": orchestrator.driver.name}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/status")
def get_status():
    return orchestrator.get_status()


@app.get("/api/telemetry")
def get_telemetry(limit: int = 60):
    return {"samples": [s.model_dump() for s in orchestrator.get_live_samples(limit)]}


@app.get("/api/config", response_model=ProfilePresetResponse)
def get_config():
    return ProfilePresetResponse(
        active=orchestrator.active_config,
        presets=PROFILE_PRESETS,
    )


@app.put("/api/config", response_model=ResilienceConfig)
def update_config(cfg: ResilienceConfig):
    return orchestrator.update_config(cfg)


@app.post("/api/config/preset/{profile_name}", response_model=ResilienceConfig)
def apply_preset(profile_name: str):
    try:
        return orchestrator.apply_preset(profile_name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/experiments", response_model=list[ExperimentRecord])
def list_experiments(limit: int = 50):
    return orchestrator.store.list_experiments(limit)


@app.get("/api/experiments/{experiment_id}", response_model=ExperimentRecord)
def get_experiment(experiment_id: str):
    record = orchestrator.store.get_experiment(experiment_id)
    if not record:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return record


@app.post("/api/experiments", response_model=ExperimentRecord, status_code=201)
def create_experiment(req: ExperimentCreate):
    try:
        return orchestrator.start_experiment(req)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/experiments/stop")
def stop_experiment():
    stopped = orchestrator.stop_active_experiment()
    if not stopped:
        return {"status": "idle"}
    return {"status": "stopping", "experiment_id": stopped.id}


@app.post("/api/experiments/seed-demo", response_model=list[ExperimentRecord])
def seed_demo():
    return orchestrator.seed_demo_runs()


@app.delete("/api/experiments/{experiment_id}")
def delete_experiment(experiment_id: str):
    deleted = orchestrator.store.delete_experiment(experiment_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return {"deleted": experiment_id}


@app.get("/api/compare")
def get_comparison():
    return orchestrator.build_comparison()


@app.get("/api/advisor/latest")
def get_latest_advisor():
    exps = [e for e in orchestrator.store.list_experiments(50) if e.advisor is not None]
    if not exps:
        return {"report": None}
    return {"report": exps[0].advisor.model_dump(), "experiment_id": exps[0].id}
