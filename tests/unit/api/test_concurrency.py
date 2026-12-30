"""Requests processed at the same time give the same results as one at a time."""

import asyncio
from pathlib import Path

import httpx

from app.api.app import create_app
from app.api.service import demo_service
from app.settings import DEMO_SAMPLES, Mode
from tests.web import client_of, send


def path_of(sample_id: str) -> str:
    return f"/api/samples/{sample_id}/analysis"


def test_several_receipts_at_once_get_the_result_of_their_sample(data_dir: Path) -> None:
    app = create_app(demo_service(data_dir), Mode.PUBLIC)
    alone = {sample: send(app, "POST", path_of(sample)).json() for sample in DEMO_SAMPLES}
    asked = [DEMO_SAMPLES[index % len(DEMO_SAMPLES)] for index in range(20)]

    async def ask_at_once() -> list[httpx.Response]:
        async with client_of(app) as client:
            return await asyncio.gather(*(client.post(path_of(sample)) for sample in asked))

    responses = asyncio.run(ask_at_once())

    assert len({result["document_id"] for result in alone.values()}) == len(DEMO_SAMPLES)
    assert [response.status_code for response in responses] == [200] * 20
    assert [response.json() for response in responses] == [alone[sample] for sample in asked]
