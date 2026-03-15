from __future__ import annotations

import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend import config
from backend.main import generate_novel
from backend.task_manager import TaskManager, consume_queue


class StartRequest(BaseModel):
    premise: str = Field(min_length=1)
    num_chapters: int = Field(ge=1, le=100)
    style_hint: str = ""


def create_app(task_manager: TaskManager | None = None) -> FastAPI:
    manager = task_manager or TaskManager(runner=generate_novel)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        manager.mark_interrupted_and_resume()
        yield

    app = FastAPI(title="Novel Agent", lifespan=lifespan)

    allow_origins = ["*"] if config.SERVE_ALL_ORIGINS else config.ALLOW_ORIGINS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/api/start")
    def start_task(payload: StartRequest) -> JSONResponse:
        task_id = manager.create_task(
            premise=payload.premise,
            num_chapters=payload.num_chapters,
            style_hint=payload.style_hint,
        )
        manager.start_task(
            task_id,
            premise=payload.premise,
            num_chapters=payload.num_chapters,
            style_hint=payload.style_hint,
        )
        return JSONResponse({"task_id": task_id})

    @app.get("/api/tasks")
    def list_tasks() -> JSONResponse:
        return JSONResponse({"tasks": manager.list_tasks()})

    @app.delete("/api/tasks/{task_id}")
    def delete_task(task_id: str) -> JSONResponse:
        try:
            manager.delete_task(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse({"task_id": task_id, "deleted": True})

    @app.post("/api/retry/{task_id}")
    def retry_task(task_id: str) -> JSONResponse:
        try:
            manager.restart_task(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc
        return JSONResponse({"task_id": task_id})

    @app.get("/api/stream/{task_id}")
    def stream_task(task_id: str) -> StreamingResponse:
        try:
            queue = manager.register_listener(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc

        def event_stream():
            try:
                while True:
                    event = consume_queue(queue)
                    if event is None:
                        snapshot = manager.get_snapshot(task_id)
                        if snapshot.get("status") in {"done", "error"}:
                            break
                        yield ": ping\n\n"
                        continue
                    yield f"event: {event['type']}\n"
                    yield f"data: {json.dumps(event['data'] or {}, ensure_ascii=False)}\n\n"
                    if event["type"] in {"novel_complete", "error"}:
                        break
            finally:
                manager.unregister_listener(task_id, queue)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.get("/api/status/{task_id}")
    def task_status(task_id: str) -> JSONResponse:
        try:
            snapshot = manager.get_snapshot(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc
        return JSONResponse(snapshot)

    @app.get("/api/chapter/{task_id}/{chapter_num}")
    def chapter_text(task_id: str, chapter_num: int) -> JSONResponse:
        try:
            text = manager.read_chapter_text(task_id, chapter_num)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Chapter not found") from exc
        return JSONResponse({"chapter": chapter_num, "text": text})

    @app.get("/api/export/{task_id}")
    def export_task(task_id: str) -> FileResponse:
        try:
            export_path = manager.build_export(task_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Task not found") from exc
        return FileResponse(export_path, filename=f"{task_id}.md", media_type="text/markdown")

    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if dist_dir.exists():
        app.mount("/", StaticFiles(directory=dist_dir, html=True), name="frontend")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.run:app", host="0.0.0.0", port=8000, reload=False)
