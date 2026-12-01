"""Small, offline terminal flows over the existing configuration authority.

Drafts are memory-only. This module never asks for credential values or starts
a provider request. Saving and applying are separate explicit user decisions.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import shlex
import sys
from typing import Any, Dict, Optional
from urllib.parse import urlsplit, urlunsplit

from .config import (ConfigError, ConfigWriteError, PROFILE_NAME_PATTERN,
                     load_api_key, load_config, profile_config, requires_api_key)


@dataclass
class SetupResult:
    saved: bool = False
    cancelled: bool = False
    start_chat: bool = False
    applied_config: Optional[Dict[str, Any]] = None
    profile: Optional[str] = None
    revision: Any = None


class _Cancel(Exception):
    pass


class _Back(Exception):
    pass


def display(value: Any) -> str:
    return ''.join(c if c.isprintable() else '?' for c in str(value))[:1024]


def safe_endpoint(value: str) -> str:
    try:
        parts = urlsplit(value)
        host = parts.hostname or ''
        if ':' in host:
            host = '[' + host + ']'
        netloc = host + (':%d' % parts.port if parts.port else '')
        return display(urlunsplit((parts.scheme, netloc, parts.path, '', '')))
    except ValueError:
        return '(invalid endpoint)'


def credential_status(profile: dict) -> str:
    if not requires_api_key(profile):
        return 'not required'
    return 'present' if load_api_key(profile) else 'missing'


def launch_command(path: Path, session: str = 'main', profile: Optional[str] = None) -> str:
    args = ['pocketchat', '--config', str(path.absolute()), '--session', session]
    if profile:
        args += ['--profile', profile]
    return shlex.join(args)


def credential_instructions(profile: dict, path: Path, session: str = 'main') -> str:
    name = profile.get('api_key_env', '')
    return (
        'Credential %s is missing. Set its value privately outside PocketChat.\n'
        "POSIX shell: export %s='<your key>'\n"
        "PowerShell: $env:%s = '<your key>'\n"
        'This process cannot inherit later parent-shell changes; exit and restart.\n'
        'From working directory %s, restart with:\n%s'
        % (display(name), display(name), display(name), display(Path.cwd()),
           launch_command(path, session, profile.get('profile'))))


def request_binding(config: dict, state) -> str:
    selected = profile_config(config, state.profile)
    selected['model'] = state.model
    selected['max_context_chars'] = state.context_chars
    selected['reasoning_effort'] = state.reasoning
    return hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()


def runtime_status(path: Path, provenance: str, state, config: dict, observation=None) -> str:
    selected = profile_config(config, state.profile)
    try:
        saved = load_config(path)
        same = saved == config
        default = saved['default_profile']
        revision = 'same as loaded' if same else 'changed; use /config to apply explicitly'
    except (ConfigError, OSError, ValueError):
        same = False
        default = '(unavailable)'
        revision = 'unavailable; loaded settings retained'
    connection = 'not tested for these settings'
    if same and observation and observation[0] == request_binding(config, state):
        connection = observation[1] + ' (last observed turn only)'
    return '\n'.join([
        state.status_line(),
        'Config: %s (%s)' % (display(path), provenance),
        'Startup default: %s; configured model: %s' % (display(default), display(selected['model'])),
        'Effective model: %s; temporary override: %s' % (display(state.model),
            'yes' if getattr(state, 'model_override', False) else 'no'),
        'Endpoint: %s' % safe_endpoint(selected['base_url']),
        'Credential: %s (%s)' % (display(selected.get('api_key_env') or '-'), credential_status(selected)),
        'Saved settings: %s' % revision,
        'Connection: %s' % connection,
        'Attempts: retry=%s; fallback=%s; fallback profile=%s' % (
            selected.get('retry_max_attempts', 1), selected.get('fallback_max_attempts', 1),
            display(selected.get('fallback_profile') or 'none')),
    ])


def ready_hint(workspace: Path) -> str:
    return ('Example question (not sent): Say hello in one sentence.\n'
            'Submit your own question to start a request. History: %s; traces: %s.'
            % (display(workspace / 'sessions'), display(workspace / 'traces')))


def first_chat_hint(path: Path, state, workspace: Path) -> str:
    return ('First reply completed. /model switches temporarily; /config edits saved settings; '
            '/status shows readiness; /session <name> switches conversation; /exit exits.\n'
            'Continue from working directory %s:\n%s\n'
            'History: %s; traces: %s. A config path alone does not move history across directories.'
            % (display(workspace), launch_command(path, state.session, state.profile),
               display(workspace / 'sessions'), display(workspace / 'traces')))


class _Terminal:
    def __init__(self, reader, output):
        self.reader, self.output = reader, output

    def say(self, text):
        print(text, file=self.output, flush=True)

    def ask(self, label, default=None, *, with_keep=False):
        self.say('%s%s [/back, /cancel]' % (label, ' [Keep: %s]' % display(default) if default is not None else ''))
        line = self.reader.readline()
        if not line:
            raise _Cancel()
        value = line.strip()
        if value.lower() == '/cancel':
            raise _Cancel()
        if value.lower() == '/back':
            raise _Back()
        if not value and default is not None:
            return (default, True) if with_keep else default
        return (value, False) if with_keep else value

    def yes(self, label, default='n'):
        while True:
            value = self.ask(label + ' [y/n]', default).lower()
            if value in ('y', 'yes', 'n', 'no'):
                return value in ('y', 'yes')
            self.say('Choose y or n.')


def _endpoint(value):
    try:
        p = urlsplit(value)
        valid = (p.scheme in ('http', 'https') and p.hostname and not p.username
                 and not p.password and not p.query and not p.fragment and p.port != 0
                 and not any(c.isspace() or not c.isprintable() for c in value))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('Enter an HTTP(S) Base URL without embedded credentials, query or fragment.')
    return value.rstrip('/')


def _model(value):
    if not value or len(value) > 512 or any(c.isspace() or not c.isprintable() for c in value):
        raise ValueError('Enter a non-empty model ID without whitespace (at most 512 characters).')
    return value


def _credential(value):
    if value.lower() == 'none':
        return 'none'
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', value):
        raise ValueError('Enter an environment variable name, or none. Never enter a key value.')
    return value


def _name(value):
    if not PROFILE_NAME_PATTERN.fullmatch(value):
        raise ValueError('Use a profile name of at most 64 letters, numbers, dots, colons, underscores or hyphens.')
    return value


def _service(value, has_existing):
    if value == '3':
        if has_existing:
            raise _Back()
        raise ValueError(
            'No configuration exists at this target. To choose an existing PocketChat '
            'file, /cancel and run pocketchat setup --config FILE. '
            'Choose API or Local to create settings here.')
    if value not in ('1', '2'):
        raise ValueError('Choose 1 API, 2 Local server or router, or 3 Existing configuration.')
    return value


def _draft(t, raw, editing=None, seed=None):
    original = raw['profiles'].get(editing, {}) if raw else {}
    if seed is not None:
        original = seed[1]
    endpoint_default = original.get('base_url')
    if endpoint_default:
        try:
            _endpoint(endpoint_default)
        except ValueError:
            endpoint_default = None
            t.say('Replace the existing endpoint with a credential-free HTTP(S) URL before editing.')
    fields = []
    if editing is None:
        fields.append(('Service: 1 API / 2 Local server or router / 3 Existing configuration', '1' if seed else None,
                       lambda v: _service(v, raw is not None)))
    fields += [('Base URL (HTTP is unencrypted; preserve the service API prefix)', endpoint_default, _endpoint),
               ('Credential environment variable name, or none if the service requires no credential',
                (original.get('api_key_env') if requires_api_key(original) else 'none') if editing or seed else None, _credential),
               ('Model ID', original.get('model'), _model)]
    if editing is None:
        fields.append(('Profile name', seed[0] if seed else None, _name))
    values = {i: f[1] for i, f in enumerate(fields) if f[1] is not None}
    credential_edited = False
    index = len(fields) - 1 if seed else 0
    while index < len(fields):
        label, default, validate = fields[index]
        try:
            if validate is _credential:
                answer, kept = t.ask(label, values.get(index, default), with_keep=True)
                value = answer if kept else validate(answer)
                credential_edited = credential_edited or not kept
            else:
                value = validate(t.ask(label, values.get(index, default)))
            if index == len(fields) - 1 and editing is None and raw and value in raw['profiles']:
                raise ValueError('That profile exists. Return and choose Edit.')
            values[index] = value
            index += 1
        except _Back:
            if index == 0:
                raise
            index -= 1
        except ValueError as exc:
            t.say(str(exc))
    offset = 0 if editing else 1
    base, credential, model = (values[offset + n] for n in range(3))
    name = editing or values[len(fields) - 1]
    record = copy.deepcopy(original)
    record.update(base_url=base, model=model)
    # Keeping an existing credential choice preserves omitted/default fields.
    prior_credential = (original.get('api_key_env') if requires_api_key(original) else 'none')
    if editing is None or credential_edited or credential != prior_credential:
        record['requires_api_key'] = credential != 'none'
        if credential == 'none':
            record.pop('api_key_env', None)
        else:
            record['api_key_env'] = credential
    return name, record


def run_setup(path: Path, provenance: str, *, current_profile=None, live=False,
              session='main', reader=None, output=None) -> SetupResult:
    from .config import read_config_revision, read_config_snapshot, write_config_document
    t = _Terminal(reader if reader is not None else sys.stdin,
                  output if output is not None else sys.stdout)
    result = SetupResult()
    path = path.absolute()
    t.say('Configuration: %s (%s). Offline; no connection test is performed.' % (display(path), provenance))
    try:
        raw, token = read_config_snapshot(path)
        while True:
            action = 'add'
            if raw is not None:
                for name, record in raw['profiles'].items():
                    t.say('%s%s%s model=%s endpoint=%s credential=%s (%s)' % (
                        display(name), ' [current]' if name == current_profile else '',
                        ' [startup default]' if name == raw['default_profile'] else '',
                        display(record['model']), safe_endpoint(record['base_url']),
                        display(record.get('api_key_env') or '-'), credential_status(record)))
                try:
                    action = t.ask('Choose: list / add / edit / remove / default / use / chat / return').lower()
                except _Back:
                    return result
                if action in ('return', 'r'):
                    return result
                if action == 'list':
                    continue
                if action not in ('add', 'edit', 'remove', 'default', 'use', 'chat'):
                    t.say('Choose one of the listed actions.')
                    continue
            try:
                name = None
                candidate = copy.deepcopy(raw) if raw else {'schema_version': '2', 'profiles': {}}
                if action in ('edit', 'remove', 'default', 'use'):
                    name = t.ask('Profile name')
                    if name not in candidate['profiles']:
                        t.say('Unknown profile; choose a listed name.')
                        continue
                if action in ('chat', 'use'):
                    loaded = read_config_revision(path, token)
                    name = name or loaded['default_profile']
                    selected = profile_config(loaded, name)
                    if requires_api_key(selected) and not load_api_key(selected):
                        t.say(credential_instructions(selected, path, session))
                        continue
                    result.profile = name
                    result.applied_config = loaded
                    result.revision = token
                    result.start_chat = not live
                    return result
                if action in ('add', 'edit'):
                    editing = name if action == 'edit' else None
                    seed = None
                    default_choice = 'n'
                    while True:
                        name, record = _draft(t, raw, editing, seed)
                        candidate = copy.deepcopy(raw) if raw else {'schema_version': '2', 'profiles': {}}
                        candidate['profiles'][name] = record
                        try:
                            if raw is None:
                                candidate['default_profile'] = name
                                t.say('The first profile must also be the startup default.')
                            elif action == 'add':
                                make_default = t.yes('Set as startup default?', default_choice)
                                default_choice = 'y' if make_default else 'n'
                                if make_default:
                                    candidate['default_profile'] = name
                            t.say('Review: profile=%s model=%s endpoint=%s credential=%s (%s)' % (
                                display(name), display(record['model']), safe_endpoint(record['base_url']),
                                display(record.get('api_key_env') or '-'), credential_status(record)))
                            t.say('Startup default: %s. Existing advanced settings are retained; retry=%s fallback=%s.' % (
                                display(candidate['default_profile']), record.get('retry_max_attempts', 1),
                                record.get('fallback_max_attempts', 1)))
                            confirmed = t.yes('Save these settings?')
                            if confirmed:
                                break
                            t.say('Not saved. Your draft is retained; edit it or /cancel to discard it.')
                        except _Back:
                            pass
                        seed = (name, record)
                elif action == 'default':
                    candidate['default_profile'] = name
                    if not t.yes('Save startup default? Current conversation stays unchanged.'):
                        continue
                elif action == 'remove':
                    referenced = any(p.get('fallback_profile') == name for p in candidate['profiles'].values())
                    if (name in (current_profile, candidate['default_profile'])
                            or len(candidate['profiles']) == 1 or referenced):
                        t.say('Cannot remove a current, startup-default, last or referenced fallback profile. Resolve the selection/reference first.')
                        continue
                    if not t.yes('Remove this profile? Recorded history will be retained.'):
                        continue
                    del candidate['profiles'][name]
                    name = current_profile or candidate['default_profile']
                loaded = write_config_document(path, candidate, expected=token)
                # Read-back success is required before making settings available to apply.
                loaded = loaded or load_config(path)
                result.saved = True
                saved_raw, saved_token = read_config_snapshot(path)
                if saved_raw != candidate:
                    raise ConfigWriteError('config conflict', 'saved revision changed before review')
                t.say('Saved and read back %s. Loaded conversation settings have not changed.' % display(path))
                selected_name = (name if action in ('add', 'edit') else current_profile) or loaded['default_profile']
                selected = profile_config(loaded, selected_name)
                if requires_api_key(selected) and not load_api_key(selected):
                    t.say(credential_instructions(selected, path, session))
                    return result
                question = 'Use saved settings for future turns?' if live else 'Start chat now? (send your own question; nothing is sent automatically)'
                try:
                    apply = t.yes(question)
                except _Back:
                    return result
                if apply:
                    result.applied_config = read_config_revision(path, saved_token)
                    result.revision = saved_token
                    result.profile = selected_name
                    result.start_chat = not live
                return result
            except _Back:
                if raw is None:
                    raise _Cancel()
                continue
    except (_Cancel, KeyboardInterrupt):
        result.cancelled = not result.saved
        t.say('Cancelled; unsaved drafts were discarded.' if not result.saved else 'Configuration was saved; returning without applying.')
    except (ConfigWriteError, ConfigError, OSError, ValueError) as exc:
        # Do not echo untrusted config values or OS error payloads.
        code = getattr(exc, 'code', 'configuration unavailable')
        t.say('Configuration refused: %s. %s' % (display(code),
            'Schema 1 remains read-only; use setup --config with a separate new schema-2 file.'
            if code == 'schema 2 required' else
            'Read the target again before retrying; loaded settings were retained.'))
        result.cancelled = not result.saved
    return result


def choose_model(controller, *, reader=None, output=None):
    """Plain-terminal equivalent of the native profile/manual-ID picker."""
    t = _Terminal(reader if reader is not None else sys.stdin,
                  output if output is not None else sys.stdout)
    names = controller.profile_names()
    for i, name in enumerate(names, 1):
        t.say('%d %s (%s)' % (i, display(name), display(controller.models[name])))
    t.say('%d Enter model ID... (temporary)' % (len(names) + 1))
    try:
        while True:
            choice = t.ask('Choose profile name or number')
            if choice.isdigit() and 1 <= int(choice) <= len(names) + 1:
                index = int(choice) - 1
                if index == len(names):
                    try:
                        model = _model(t.ask('Temporary model ID'))
                    except ValueError as exc:
                        t.say(str(exc))
                        continue
                    t.say(controller.run_command('/model --id ' + model))
                    return
                choice = names[index]
            if choice in names:
                t.say(controller.run_command('/model ' + choice))
                return
            t.say('Choose a listed profile or number.')
    except (_Back, _Cancel, KeyboardInterrupt):
        t.say('Model selection cancelled; current model retained.')
