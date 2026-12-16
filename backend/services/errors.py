"""One error shape for the whole API: JSON with a detail and a request id, never a bare 500 page.

Infrastructure failures say what is down without leaking hosts, buckets or SQL; anything
unexpected is logged with the request id and answered with a generic message that quotes it.
"""
import uuid

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError as PoolTimeout

from services.storage.errors import StorageError

DATABASE_DOWN = 'The database is unavailable right now. Try again in a moment.'


def request_id(request):
    return getattr(request.state, 'request_id', None) or '-'


def _answer(request, status, detail):
    rid = request_id(request)
    return JSONResponse(status_code=status, content={'detail': detail, 'request_id': rid}, headers={'X-Request-ID': rid})


def failure(error, message):
    """For route except-blocks: pass storage errors through (they explain themselves), hide anything else."""
    if isinstance(error, (StorageError, HTTPException)):
        return error
    print(f'{message}: {type(error).__name__}: {str(error)[:300]}')
    return HTTPException(status_code=500, detail=f'{message}. The error was logged.')


def install(app):
    @app.middleware('http')
    async def tag_request(request, call_next):
        incoming = request.headers.get('x-request-id', '')
        request.state.request_id = incoming if 8 <= len(incoming) <= 64 and incoming.replace('-', '').isalnum() else uuid.uuid4().hex[:16]
        response = await call_next(request)
        response.headers['X-Request-ID'] = request.state.request_id
        return response

    @app.exception_handler(StorageError)
    async def storage_error(request, error):
        return _answer(request, error.status_code, str(error))

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    async def database_down(request, error):
        print(f'[{request_id(request)}] database unavailable: {type(error).__name__}')
        return _answer(request, 503, DATABASE_DOWN)

    @app.exception_handler(DBAPIError)
    async def database_error(request, error):
        if getattr(error, 'connection_invalidated', False):
            return _answer(request, 503, DATABASE_DOWN)
        print(f'[{request_id(request)}] database error: {type(error).__name__}: {str(error.orig)[:200]}')
        return _answer(request, 500, f'The request failed because of a database error (reference {request_id(request)}).')

    @app.exception_handler(Exception)
    async def unexpected(request, error):
        print(f'[{request_id(request)}] unhandled {type(error).__name__} on {request.method} {request.url.path}: {str(error)[:300]}')
        return _answer(request, 500, f'Something went wrong on the server (reference {request_id(request)}).')
