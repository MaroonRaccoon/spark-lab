import http.client
import json
import threading
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from adapter import CHAT_PATH, Controller, Fleet, Handler, Server, SwitchError


class AdapterTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enable = Path(tmp.name, 'enabled')
        config = {'switch_enabled_file': self.enable, 'models': {
            alias: {'upstream': upstream, 'directory': '.', 'container': alias,
                    'image': 'test', 'min_gib': 0, 'start_env': {}}
            for alias, upstream in [('GLM', 'glm-backend'), ('DeepSeek-EXL3', 'deepseek-backend')]
        }}
        self.active = 'glm-backend'
        self.changes = []
        self.fleet = Mock()
        self.fleet.model_id.side_effect = lambda: self.active
        self.fleet.health.return_value = {'status': 'ok'}
        self.fleet.ranks.return_value = (False, False)
        self.fleet.start.side_effect = lambda model: self.change('start', model.upstream, model.upstream)
        self.fleet.stop.side_effect = lambda model: self.change('stop', model.upstream, None)
        self.controller = Controller(config, self.fleet)

    def change(self, action, model, active):
        self.changes.append((action, model))
        self.active = active

    def test_status_and_fail_closed(self):
        self.assertEqual(self.statuses(), {'GLM': 'loaded', 'DeepSeek-EXL3': 'unloaded'})
        with self.assertRaisesRegex(SwitchError, 'disabled'):
            self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [])

    def statuses(self):
        return {row['id']: row['status']['value'] for row in self.controller.list_models()['data']}

    def test_concurrent_stream_drains_before_switch(self):
        self.enable.touch()
        waiting = threading.Event()
        self.fleet.preflight.side_effect = lambda _: waiting.set()
        switch = threading.Thread(target=self.controller.transition, args=('load', 'DeepSeek-EXL3'))
        with self.controller.inference('GLM'):
            switch.start()
            self.assertTrue(waiting.wait(2))
            self.assertEqual(self.changes, [])
            with self.assertRaisesRegex(SwitchError, 'transition is in progress'):
                self.controller.transition('load', 'GLM')
        switch.join(3)
        self.assertFalse(switch.is_alive())
        self.assertEqual(self.statuses(), {'GLM': 'unloaded', 'DeepSeek-EXL3': 'loaded'})
        self.assertEqual(self.changes, [('stop', 'glm-backend'), ('start', 'deepseek-backend')])

    def test_failed_start_restores_previous_model(self):
        self.enable.touch()

        def start(model):
            if model.upstream == 'deepseek-backend':
                raise SwitchError('Insufficient test headroom.')
            self.change('start', model.upstream, model.upstream)

        self.fleet.start.side_effect = start
        with self.assertRaisesRegex(SwitchError, 'Restored glm-backend'):
            self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [('stop', 'glm-backend'), ('start', 'glm-backend')])
        self.assertEqual(self.statuses()['GLM'], 'loaded')

    def test_headroom_refusal_preserves_running_model(self):
        self.enable.touch()
        self.fleet.check_estimated_headroom.side_effect = SwitchError('Estimated head memory is too low.', 409)
        with self.assertRaisesRegex(SwitchError, 'memory is too low'):
            self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [])
        self.assertEqual(self.statuses()['GLM'], 'loaded')

    def test_rail_refusal_preserves_running_model(self):
        self.enable.touch()
        self.fleet.check_roce.side_effect = SwitchError('Second RoCE rail is unreachable.', 409)
        with self.assertRaisesRegex(SwitchError, 'RoCE rail is unreachable'):
            self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [])
        self.assertEqual(self.statuses()['GLM'], 'loaded')

    def test_variants_reusing_rank_names_switch_in_order(self):
        from dataclasses import replace

        self.enable.touch()
        self.controller.models['DeepSeek-EXL3'] = replace(self.controller.models['DeepSeek-EXL3'], container='GLM')
        self.fleet.ranks.return_value = (True, True)
        self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [('stop', 'glm-backend'), ('start', 'deepseek-backend')])

    def test_unprepared_variant_is_hidden_and_cannot_switch(self):
        from dataclasses import replace

        self.enable.touch()
        marker = self.enable.with_name('prepared')
        self.controller.models['DeepSeek-EXL3'] = replace(self.controller.models['DeepSeek-EXL3'], ready_file=str(marker))
        self.assertEqual(self.statuses(), {'GLM': 'loaded'})
        with self.assertRaisesRegex(SwitchError, 'Preparation has not completed'):
            self.controller.transition('load', 'DeepSeek-EXL3')
        self.assertEqual(self.changes, [])
        marker.touch()
        self.assertEqual(self.statuses()['DeepSeek-EXL3'], 'unloaded')

    def test_memory_wait_allows_recent_writeback_to_settle(self):
        from dataclasses import replace

        fleet = Fleet({'worker': 'test', 'launcher_log': str(self.enable), 'memory_wait_seconds': 10})
        fleet.available_gib = Mock(side_effect=[107, 115, 116, 116])
        model = replace(self.controller.models['DeepSeek-EXL3'], min_gib=112)
        with patch('adapter.time.sleep') as pause:
            fleet.check_memory(model)
        pause.assert_called_once()

    def _fleet_with_scripts(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        Path(tmp.name, 'start.sh').touch()
        Path(tmp.name, 'stop.sh').touch()
        fleet = Fleet({'worker': 'test', 'launcher_log': str(self.enable)})
        return fleet, tmp.name

    def test_preflight_accepts_matching_approved_image_ids(self):
        from dataclasses import replace

        fleet, model_dir = self._fleet_with_scripts()
        approved = 'sha256:' + 'a' * 64
        fleet.command = Mock(side_effect=[approved + '\n', approved + '\n'])
        model = replace(self.controller.models['DeepSeek-EXL3'], directory=model_dir, image_id=approved)
        fleet.preflight(model)

    def test_preflight_rejects_head_worker_image_id_mismatch(self):
        from dataclasses import replace

        fleet, model_dir = self._fleet_with_scripts()
        fleet.command = Mock(side_effect=['sha256:' + 'a' * 64 + '\n', 'sha256:' + 'b' * 64 + '\n'])
        model = replace(self.controller.models['DeepSeek-EXL3'], directory=model_dir)
        with self.assertRaisesRegex(SwitchError, 'image ID mismatch'):
            fleet.preflight(model)

    def test_preflight_rejects_identical_unapproved_image_ids(self):
        from dataclasses import replace

        fleet, model_dir = self._fleet_with_scripts()
        wrong = 'sha256:' + 'c' * 64
        approved = 'sha256:' + 'a' * 64
        fleet.command = Mock(side_effect=[wrong + '\n', wrong + '\n'])
        model = replace(self.controller.models['DeepSeek-EXL3'], directory=model_dir, image_id=approved)
        with self.assertRaisesRegex(SwitchError, 'does not match approved ID'):
            fleet.preflight(model)

    def test_preflight_rejects_empty_image_id(self):
        from dataclasses import replace

        fleet, model_dir = self._fleet_with_scripts()
        fleet.command = Mock(side_effect=['\n', 'sha256:' + 'a' * 64 + '\n'])
        model = replace(self.controller.models['DeepSeek-EXL3'], directory=model_dir)
        with self.assertRaisesRegex(SwitchError, 'Could not read Docker image ID'):
            fleet.preflight(model)

    def test_open_webui_http_contract_and_streamed_alias(self):
        self.enable.touch()
        received = []

        class Backend(Handler):
            def do_POST(inner):
                received.append(inner.read_json()['model'])
                event = b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n'
                inner.send_response(200)
                inner.send_header('Content-Type', 'text/event-stream')
                inner.send_header('Connection', 'close')
                inner.end_headers()
                inner.wfile.write(event)
                inner.close_connection = True

        backend = self.serve(Backend)
        self.fleet.connection.side_effect = lambda timeout: closing(http.client.HTTPConnection(
            '127.0.0.1', backend.server_port, timeout=timeout))
        api = self.serve(Handler)
        api.controller = self.controller
        api.authorization = b'Bearer test-token'
        self.assertEqual(self.request(api, 'GET', '/v1/models', None, False)[0], 401)
        status, models = self.request(api, 'GET', '/models')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(models)['data'][0]['status']['value'], 'loaded')
        status, event = self.request(api, 'POST', CHAT_PATH, {'model': 'DeepSeek-EXL3', 'stream': True})
        self.assertEqual(status, 200)
        self.assertIn(b'data: [DONE]', event)
        self.assertEqual(received, ['deepseek-backend'])
        self.assertEqual(self.request(api, 'POST', '/models/unload', {'model': 'DeepSeek-EXL3'})[0], 200)
        self.assertEqual(self.request(api, 'POST', '/models/load', {'model': 'GLM'})[0], 200)

    def serve(self, handler):
        server = Server(('127.0.0.1', 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def request(self, server, method, path, body=None, authorize=True):
        headers = {'Authorization': 'Bearer test-token'} if authorize else {}
        with closing(http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=3)) as connection:
            connection.request(method, path, json.dumps(body) if body is not None else None, headers)
            with connection.getresponse() as response:
                return response.status, response.read()


if __name__ == '__main__':
    unittest.main()
