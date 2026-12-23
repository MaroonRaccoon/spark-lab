"""One TensorFold slot, exposed as a llama-server-compatible model picker."""

import argparse
import hmac
import http.client
import json
import logging
import os
import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


LOG = logging.getLogger('spark-switch')
CHAT_PATH = '/v1/chat/completions'


class SwitchError(Exception):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Model:
    upstream: str
    directory: str
    container: str
    image: str
    min_gib: int
    start_env: dict
    ready_file: str | None = None
    image_id: str | None = None

    @property
    def available(self):
        return not self.ready_file or Path(self.ready_file).is_file()


class Fleet:
    def __init__(self, config):
        self.port = config.get('engine_port', 8888)
        self.worker = config['worker']
        self.roce_rails = config.get('roce_rails', [])
        self.wait = config.get('start_timeout_seconds', 2400)
        self.memory_wait = config.get('memory_wait_seconds', 35)
        self.log = Path(config['launcher_log'])

    def engine(self, timeout):
        return http.client.HTTPConnection('127.0.0.1', self.port, timeout=timeout)

    def get_json(self, path):
        with self.connection(4) as connection:
            connection.request('GET', path)
            with connection.getresponse() as response:
                if response.status != 200:
                    raise SwitchError(f'TensorFold {path} returned HTTP {response.status}.')
                return json.load(response)

    @contextmanager
    def connection(self, timeout):
        connection = self.engine(timeout)
        try:
            yield connection
        finally:
            connection.close()

    def model_id(self):
        try:
            ids = [entry['id'] for entry in self.get_json('/v1/models')['data']]
        except ConnectionRefusedError:
            return None
        except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
            raise SwitchError('TensorFold model discovery failed.') from error
        if len(ids) != 1:
            raise SwitchError('Expected one model on the TensorFold port.')
        return ids[0]

    def health(self):
        try:
            return self.get_json('/health')
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise SwitchError('TensorFold health is unavailable.') from error

    def command(self, args, worker=False):
        if worker:
            args = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', self.worker, *args]
        try:
            return subprocess.check_output(args, timeout=15, text=True, stderr=subprocess.PIPE)
        except (OSError, subprocess.SubprocessError) as error:
            raise SwitchError(f'Could not verify the {"worker" if worker else "head"} Spark.') from error

    def ranks(self, model):
        args = ['docker', 'ps', '--filter', f'name=^/{model.container}$', '--format', '{{.Names}}']
        return tuple(self.command(args, worker).strip() == model.container for worker in (False, True))

    def preflight(self, model):
        for script in ('start.sh', 'stop.sh'):
            if not (Path(model.directory) / script).is_file():
                raise SwitchError(f'Missing {script} in {model.directory}.')
        image_ids = tuple(
            self.command(['docker', 'image', 'inspect', '--format', '{{.Id}}', model.image], worker).strip()
            for worker in (False, True)
        )
        head_id, worker_id = image_ids
        if not head_id or not worker_id:
            raise SwitchError(f'Could not read Docker image ID for {model.image} on both Sparks.', 409)
        if head_id != worker_id:
            raise SwitchError(
                f'Docker image ID mismatch for {model.image}: head has {head_id}, worker has {worker_id}.', 409
            )
        if model.image_id and head_id != model.image_id:
            raise SwitchError(
                f'Docker image ID for {model.image} ({head_id}) does not match approved ID {model.image_id}.', 409
            )

    def check_roce(self):
        for rail in self.roce_rails:
            for worker, destination in ((False, rail['worker']), (True, rail['head'])):
                payload = str(rail['mtu'] - 28)
                try:
                    self.command(['ping', '-n', '-q', '-c', '2', '-W', '2', '-M', 'do',
                                  '-I', rail['interface'], '-s', payload, destination], worker)
                except SwitchError as error:
                    node = 'Worker' if worker else 'Head'
                    raise SwitchError(f'{node} cannot reach {destination} on RoCE interface '
                                      f"{rail['interface']}. The model switch was stopped.", 409) from error

    def available_gib(self, worker=False):
        fields = dict(line.split(':', 1) for line in self.command(['cat', '/proc/meminfo'], worker).splitlines())
        return int(fields['MemAvailable'].split()[0]) / 1048576

    def check_estimated_headroom(self, target):
        active_bytes = self.health().get('memory', {}).get('active')
        if isinstance(active_bytes, int) and active_bytes > 0:
            estimated = self.available_gib() + active_bytes / 2**30
            if estimated < target.min_gib:
                raise SwitchError(f'Estimated head memory after unloading is {estimated:.1f} GiB. '
                                  f'{target.min_gib} GiB required. The current model is still serving.', 409)

    def check_memory(self, model):
        deadline = time.monotonic() + self.memory_wait
        while True:
            shortages = [(node, gib) for node, gib in (
                ('Head', self.available_gib()), ('Worker', self.available_gib(True))) if gib < model.min_gib]
            if not shortages:
                return
            if time.monotonic() >= deadline:
                detail = '; '.join(f'{node} has {gib:.1f} GiB available' for node, gib in shortages)
                raise SwitchError(f'{detail}. {model.min_gib} GiB required.')
            time.sleep(2)

    def script(self, model, action):
        LOG.info('%s %s', action, model.upstream)
        # Both recipes need the variant settings when locating their rank state and logs.
        env = {**os.environ, **model.start_env}
        env.pop('SPARK_SWITCH_TOKEN', None)
        env['DRY_RUN'] = '0'
        with self.log.open('ab') as log:
            log.write(f'\n{time.strftime("%Y-%m-%d %H:%M:%S %z")} {action} {model.upstream}\n'.encode())
            log.flush()
            try:
                subprocess.run(['/bin/bash', f'./{action}.sh'], cwd=model.directory, env=env,
                               check=True, stdout=log, stderr=subprocess.STDOUT,
                               timeout=self.wait + 360 if action == 'start' else 240)
            except (OSError, subprocess.SubprocessError) as error:
                raise SwitchError(f'{action}.sh failed for {model.upstream}. See the launcher log.') from error

    def start(self, model):
        self.check_memory(model)
        self.script(model, 'start')
        health = self.health()
        if (self.model_id() != model.upstream or health.get('status') != 'ok'
                or health.get('warming') or self.ranks(model) != (True, True)):
            raise SwitchError(f'{model.upstream} did not become ready on both ranks.')

    def stop(self, model):
        self.script(model, 'stop')
        if any(self.ranks(model)) or self.model_id() is not None:
            raise SwitchError('The Spark ranks or the shared listener are still active.')

    def drain(self, model, deadline):
        while time.monotonic() < deadline:
            health = self.health()
            live = health.get('live', {})
            if (health.get('status') == 'ok' and not health.get('warming')
                    and live.get('connections') == 0 and live.get('waiting') == 0):
                if self.model_id() != model.upstream:
                    raise SwitchError('The served model changed while waiting for idle.')
                return
            time.sleep(1)
        raise SwitchError('The active TensorFold service did not drain.', 409)


class Controller:
    def __init__(self, config, fleet):
        self.models = {alias: Model(**fields) for alias, fields in config['models'].items()}
        self.by_id = {model.upstream: alias for alias, model in self.models.items()}
        self.fleet = fleet
        self.enabled_file = Path(config['switch_enabled_file'])
        self.drain_seconds = config.get('drain_seconds', 120)
        self.condition = threading.Condition()
        self.operation = None
        self.active_requests = 0

    def state(self):
        with self.condition:
            operation = self.operation
        try:
            upstream = self.fleet.model_id()
            health = self.fleet.health() if upstream else {}
            active = self.by_id.get(upstream) if (health.get('status') == 'ok' and not health.get('warming')) else None
        except SwitchError:
            active = None
        return active, operation

    def list_models(self):
        active, operation = self.state()
        return {'object': 'list', 'data': [
            {'id': alias, 'name': alias, 'object': 'model', 'owned_by': 'tensorfold',
             'status': {'value': 'loaded' if alias == active else
                        'loading' if operation == ('load', alias) else 'unloaded'}}
            for alias, model in self.models.items() if model.available or alias == active
        ]}

    def validate_alias(self, alias):
        if not isinstance(alias, str) or alias not in self.models:
            raise SwitchError('Unknown Spark model.', 404)

    def reserve(self, action, alias, chat=False):
        self.validate_alias(alias)
        with self.condition:
            while self.operation == ('load', alias):
                self.condition.wait()
            if self.operation:
                raise SwitchError('A different Spark model transition is in progress.', 409)
            upstream = self.fleet.model_id()
            current = self.by_id.get(upstream)
            if upstream is not None and current is None:
                raise SwitchError(f'The port is occupied by unmanaged model {upstream}.', 409)
            if (action == 'load' and current == alias) or (action == 'unload' and current != alias):
                if chat:
                    self.active_requests += 1
                return False, current
            if action == 'load' and not self.models[alias].available:
                raise SwitchError('Preparation has not completed for this variant.', 409)
            if not self.enabled_file.is_file():
                raise SwitchError('Live Spark switching is disabled. The currently loaded model can still answer.', 409)
            self.operation = (action, alias)
            return True, current

    def transition(self, action, alias, chat=False):
        reserved, current = self.reserve(action, alias, chat)
        if not reserved:
            return
        success = False
        try:
            previous = self.models.get(current)
            target = self.models[alias]
            if action == 'load':
                self.fleet.preflight(target)
                self.fleet.check_roce()
                # Stock and Ablit variants use the same container names. The known
                # current model is drained and stopped before its variant starts.
                if (previous is None or previous.container != target.container) and any(self.fleet.ranks(target)):
                    raise SwitchError('An incoming rank is already running outside this transition.', 409)
                if previous:
                    self.fleet.preflight(previous)
            deadline = time.monotonic() + self.drain_seconds
            with self.condition:
                while self.active_requests:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise SwitchError('Active adapter requests did not drain.', 409)
                    self.condition.wait(remaining)
            if previous:
                self.fleet.drain(previous, deadline)
                if action == 'load':
                    self.fleet.check_estimated_headroom(target)
                self.fleet.stop(previous)
            if action == 'load':
                self.start_or_restore(target, previous)
            success = True
        finally:
            with self.condition:
                if chat and success:
                    self.active_requests += 1
                self.operation = None
                self.condition.notify_all()

    def start_or_restore(self, target, previous):
        try:
            self.fleet.start(target)
        except SwitchError as failure:
            LOG.warning('Incoming start failed: %s', failure)
            try:
                if any(self.fleet.ranks(target)):
                    self.fleet.stop(target)
                if self.fleet.model_id() is not None:
                    raise SwitchError('The port must be empty before restoring the previous model.')
                if previous:
                    self.fleet.start(previous)
            except SwitchError as rollback:
                LOG.error('Recovery failed: %s', rollback)
                raise SwitchError(f'{failure} Recovery failed: {rollback}') from rollback
            outcome = f' Restored {previous.upstream}.' if previous else ''
            raise SwitchError(f'{failure}{outcome}') from failure

    @contextmanager
    def inference(self, alias):
        self.transition('load', alias, chat=True)
        try:
            yield self.models[alias].upstream
        finally:
            with self.condition:
                self.active_requests -= 1
                self.condition.notify_all()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, format_string, *args):
        LOG.info(format_string, *args)

    def do_GET(self):
        self.handle_api('GET')

    def do_POST(self):
        self.handle_api('POST')

    def handle_api(self, method):
        self.close_connection = True
        self.response_started = False
        token = self.headers.get('Authorization', '').encode()
        if not hmac.compare_digest(token, self.server.authorization):
            self.reply({'error': {'message': 'Bearer authentication required.'}}, 401)
            return
        controller = self.server.controller
        try:
            if method == 'GET' and self.path in ('/models', '/v1/models'):
                self.reply(controller.list_models())
            elif method == 'GET' and self.path == '/health':
                active, operation = controller.state()
                self.reply({'active': active, 'operation': operation, 'switch_enabled': controller.enabled_file.is_file()})
            elif method == 'POST' and self.path in ('/models/load', '/models/unload'):
                body = self.read_json()
                controller.transition(self.path.rsplit('/', 1)[1], body.get('model'))
                self.reply({'success': True})
            elif method == 'POST' and self.path == CHAT_PATH:
                body = self.read_json()
                with controller.inference(body.get('model')) as upstream:
                    body['model'] = upstream
                    self.relay(body, controller.fleet)
            else:
                raise SwitchError('Unsupported Spark adapter endpoint.', 404)
        except SwitchError as error:
            self.reply({'error': {'message': str(error)}}, error.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (OSError, http.client.HTTPException):
            LOG.exception('Inference transport failed')
            if not self.response_started:
                self.reply({'error': {'message': 'TensorFold transport failed.'}}, 502)

    def read_json(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 64 * 1024 * 1024:
                raise SwitchError('Expected a JSON request up to 64 MiB.', 400)
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError('Expected a JSON object')
            return body
        except (UnicodeError, ValueError) as error:
            raise SwitchError('Invalid JSON request.', 400) from error

    def reply(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def relay(self, body, fleet):
        with fleet.connection(1800) as connection:
            connection.request('POST', CHAT_PATH, json.dumps(body).encode(), {'Content-Type': 'application/json'})
            with connection.getresponse() as upstream:
                self.send_response(upstream.status)
                for name in ('Content-Type', 'Content-Length', 'Content-Encoding', 'Cache-Control'):
                    if upstream.getheader(name) is not None:
                        self.send_header(name, upstream.getheader(name))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.response_started = True
                while chunk := upstream.read1(65536):
                    self.wfile.write(chunk)
                    self.wfile.flush()


class Server(ThreadingHTTPServer):
    def get_request(self):
        request, address = super().get_request()
        request.settimeout(60)
        return request, address


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    config = json.loads(parser.parse_args().config.read_text(encoding='utf-8'))
    logging.basicConfig(level=logging.INFO)
    secret = Path(config['token_file']).read_bytes().strip()
    if len(secret) < 32:
        raise SystemExit('The adapter requires a random bearer token.')
    with Server((config['bind'], config['port']), Handler) as server:
        server.authorization = b'Bearer ' + secret
        server.controller = Controller(config, Fleet(config))
        server.serve_forever()


if __name__ == '__main__':
    main()
