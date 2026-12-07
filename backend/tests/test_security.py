"""Regression tests for request-body limits before JSON and multipart parsing."""

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.testclient import TestClient

from app.middleware import RequestBodyLimitMiddleware


def limited_client():
    app = FastAPI()
    app.add_middleware(RequestBodyLimitMiddleware, upload_limit=1024)

    @app.post('/api/echo')
    async def echo(request: Request):
        return await request.json()

    @app.post('/api/uploads')
    async def upload(file: UploadFile = File(...)):
        return {'size': len(await file.read())}

    return TestClient(app)


def test_request_limit_rejects_declared_oversized_body_without_parsing():
    with limited_client() as client:
        response = client.post('/api/echo', content=b'{}', headers={'Content-Length': str(2 * 1024 * 1024)})
        assert response.status_code == 413
        assert 'size limit' in response.json()['detail']
        assert client.post('/api/echo', json={'message': 'small request'}).json() == {'message': 'small request'}


def test_request_limit_counts_chunked_bodies_without_content_length():
    with limited_client() as client:
        def body():
            yield b'{"message":"'
            yield b'x' * (1024 * 1024)
            yield b'"}'

        response = client.post('/api/echo', content=body(), headers={'Content-Type': 'application/json'})
        assert 'content-length' not in response.request.headers
        assert response.status_code == 413


def test_upload_envelope_is_bounded_before_multipart_spooling():
    with limited_client() as client:
        response = client.post('/api/uploads', files={'file': ('large.png', b'x' * (66 * 1024), 'image/png')})
        assert response.status_code == 413
        small = client.post('/api/uploads', files={'file': ('small.png', b'x' * 32, 'image/png')})
        assert small.status_code == 200
        assert small.json()['size'] == 32


def test_chunked_upload_limit_cannot_be_bypassed_by_missing_length():
    with limited_client() as client:
        def body():
            yield b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="large.png"\r\nContent-Type: image/png\r\n\r\n'
            yield b'x' * (66 * 1024)
            yield b'\r\n--boundary--\r\n'

        response = client.post('/api/uploads', content=body(), headers={'Content-Type': 'multipart/form-data; boundary=boundary'})
        assert response.status_code == 413
