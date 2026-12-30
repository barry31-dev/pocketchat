"""Explicit text-only Responses wire format; local history owns continuity."""
from __future__ import annotations

import copy
from http.client import HTTPException
import json
import socket
import time

from .provider import ProviderError, _clip, _guarded_lines, _sanitize_body, tool_offer


def build_responses_payload(messages, config):
    if (tool_offer(config) or not messages or
            any(not isinstance(m, dict) or set(m) != {'role', 'content'} or
                m['role'] not in ('system', 'user', 'assistant') or
                not isinstance(m['content'], str) for m in messages)):
        raise ProviderError('unsupported_request',
                            'Responses profiles support text chat without tools only.')
    # Keep roles, ordering and whitespace intact, including all system layers.
    payload = dict(model=config['model'], input=copy.deepcopy(messages),
                   instructions='', stream=True, store=False)
    if config.get('reasoning_effort_supported') is True and config.get('reasoning_effort'):
        payload['reasoning'] = dict(effort=config['reasoning_effort'])
    if config.get('max_output_tokens_supported') is True and config.get('output_reserve_tokens'):
        payload['max_output_tokens'] = int(config['output_reserve_tokens'])
    return payload


def _failure(value, status, credential):
    error = value.get('error') if isinstance(value, dict) else None
    detail = error.get('message') if isinstance(error, dict) else None
    message = 'Responses request did not complete.'
    if isinstance(detail, str):
        message += ' ' + _clip(_sanitize_body(detail, credential))
    raise ProviderError('incomplete_response', message, status_code=status)


def normalize_response(value, status, credential):
    if not isinstance(value, dict):
        raise ProviderError('malformed_response', 'Responses terminal object is missing.')
    if value.get('status') != 'completed' or value.get('error') is not None:
        _failure(value, status, credential)
    output = value.get('output')
    if not isinstance(output, list):
        raise ProviderError('malformed_response', 'Responses output must be an array.')
    text = []
    for item in output:
        if not isinstance(item, dict):
            raise ProviderError('malformed_response', 'Invalid Responses output item.')
        if item.get('type') == 'reasoning':
            continue
        if (item.get('type') != 'message' or item.get('role') != 'assistant' or
                item.get('status') != 'completed' or not isinstance(item.get('content'), list)):
            raise ProviderError('unsupported_response', 'Responses output is not completed text.')
        for part in item['content']:
            if (not isinstance(part, dict) or part.get('type') != 'output_text' or
                    not isinstance(part.get('text'), str)):
                raise ProviderError('unsupported_response', 'Responses output contains unsupported content.')
            text.append(part['text'])
    if not text or not ''.join(text):
        raise ProviderError('malformed_response', 'Responses output contains no text.')
    usage = value.get('usage')
    reported = isinstance(usage, dict)
    usage = usage if reported else {}

    def count(record, key):
        number = record.get(key) if isinstance(record, dict) else None
        return number if type(number) is int and number >= 0 else 0

    result = dict(content=''.join(text), finish_reason='stop', status_code=status,
                  usage_reported=reported, usage=dict(
                      input_tokens=count(usage, 'input_tokens'),
                      output_tokens=count(usage, 'output_tokens'),
                      cache_read_tokens=count(usage.get('input_tokens_details'), 'cached_tokens'),
                      cache_write_tokens=count(usage.get('input_tokens_details'), 'cache_write_tokens'),
                      reasoning_tokens=count(usage.get('output_tokens_details'), 'reasoning_tokens')))
    for field, key in (('model', 'response_model'), ('id', 'response_id')):
        reported_value = value.get(field)
        if reported_value is not None:
            if not isinstance(reported_value, str) or not 1 <= len(reported_value) <= 512:
                raise ProviderError('malformed_response', 'Invalid Responses identity field.')
            result[key] = _sanitize_body(reported_value, credential)
    return result


def parse_responses_body(raw, status, credential):
    try:
        value = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeError) as exc:
        raise ProviderError('malformed_response', 'Responses body is not valid JSON.') from exc
    return normalize_response(value, status, credential)


def _plain_lines(response):
    total = 0
    while True:
        line = response.readline(256 * 1024 + 1)
        total += len(line)
        if len(line) > 256 * 1024 or total > 2 * 1024 * 1024:
            raise ProviderError('response_too_large', 'Responses stream exceeds its byte limit.')
        if not line:
            return
        yield line


def read_responses_stream(response, status, on_delta, check, credential):
    lines = _guarded_lines(response, check) if check is not None else _plain_lines(response)
    deltas = []
    data = []
    started = time.monotonic()
    first_content_ms = None
    try:
        for raw in lines:
            try:
                line = raw.decode('utf-8').rstrip('\r\n')
            except UnicodeError as exc:
                raise ProviderError('malformed_response', 'Responses stream is not UTF-8.') from exc
            if line.startswith('data:'):
                data.append(line[5:].lstrip(' '))
                continue
            if line or not data:
                continue
            encoded = '\n'.join(data)
            data = []
            if encoded == '[DONE]':
                break
            try:
                event = json.loads(encoded)
            except ValueError as exc:
                raise ProviderError('malformed_response', 'Responses stream event is not JSON.') from exc
            if not isinstance(event, dict) or not isinstance(event.get('type'), str):
                raise ProviderError('malformed_response', 'Responses stream event has no type.')
            kind = event['type']
            if kind in ('error', 'response.failed', 'response.incomplete', 'response.cancelled'):
                _failure(event.get('response', event), status, credential)
            if kind == 'response.output_text.delta':
                text = event.get('delta')
                if not isinstance(text, str):
                    raise ProviderError('malformed_response', 'Responses text delta is not text.')
                if text:
                    deltas.append(text)
                    if first_content_ms is None:
                        first_content_ms = int((time.monotonic() - started) * 1000)
                    if on_delta is not None:
                        on_delta('content', text)
            elif kind == 'response.completed':
                result = normalize_response(event.get('response'), status, credential)
                if deltas and ''.join(deltas) != result['content']:
                    raise ProviderError('malformed_response', 'Responses terminal text differs from its stream.')
                if first_content_ms is not None:
                    result.update(time_to_first_token_ms=first_content_ms,
                                  time_to_first_content_ms=first_content_ms, first_delta_kind='content')
                return result
    except socket.timeout:
        raise
    except (HTTPException, OSError) as exc:
        raise ProviderError('incomplete_stream', 'Responses stream was interrupted.',
                            status_code=status, retryable=True) from exc
    raise ProviderError('incomplete_stream', 'Responses stream ended without a completed response.',
                        status_code=status, retryable=True)
