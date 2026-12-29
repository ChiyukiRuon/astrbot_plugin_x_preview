import base64
import importlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer
from astrbot.api.message_components import Image, Video

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root.parent))
plugin = importlib.import_module(root.name + '.main')
delivery = importlib.import_module(root.name + '.delivery')


class TestDelivery(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.posts = []
        self.headers = []
        self.event = SimpleNamespace(unified_msg_origin='test')
        self.context = SimpleNamespace(
            get_current_chat_provider_id=AsyncMock(return_value='current'),
            llm_generate=AsyncMock(return_value=SimpleNamespace(completion_text='你好')),
        )
        self.translator = delivery.Translator(self.context)
        app = web.Application()
        app.router.add_post('/api/v1/render', self.render)
        app.router.add_get('/api/v1/media/{token}/{index}', self.media)
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)
        self.config = {'api_base_url': str(server.make_url('/')), 'api_key': 'fixture'}
        self.url, self.auth = plugin.render_request(self.config)

    async def render(self, request):
        payload = await request.json()
        self.posts.append(payload)
        translated = 'renderToken' in payload
        raw = b'\x89PNG\r\n\x1a\n' + (b'translated' if translated else b'original')
        return web.json_response({'data': {
            'image': {'base64': base64.b64encode(raw).decode()},
            'translation': {'status': 'pending', 'input': 'Hello', 'target': 'zh-CN'},
            'renderToken': 'token',
            'media': [{'type': kind, 'url': '/api/v1/media/' + 'a' * 36 + '/' + str(i)}
                      for i, kind in enumerate(['image', 'video', 'image'])],
        }})

    async def media(self, request):
        index = int(request.match_info['index'])
        self.headers.append(request.headers.get('Authorization'))
        return web.Response(body=bytes([index]), content_type='video/mp4' if index == 1 else 'image/png')

    async def chain(self, source='astrbot'):
        return await delivery.preview_chain(
            self.session, self.url, self.auth, {'translation': {'provider': source}},
            self.config, self.event, self.translator,
        )

    async def test_single_chain_and_translation_cache(self):
        chain = await self.chain()
        self.assertEqual([type(c) for c in chain], [Image, Image, Video, Image])
        self.assertEqual(self.headers, ['Bearer fixture'] * 3)
        self.assertTrue(base64.b64decode(chain[0].file[9:]).endswith(b'translated'))
        self.assertEqual(self.posts[1], {'renderToken': 'token', 'translation': {'text': '你好'}})
        await self.chain()
        self.context.llm_generate.assert_awaited_once()
        self.assertEqual(self.context.llm_generate.await_args.kwargs['chat_provider_id'], 'current')

    async def test_no_model_preserves_card_and_media(self):
        self.context.llm_generate.side_effect = RuntimeError('no provider')
        self.config.update(send_videos=False, max_images=1)
        chain = await self.chain()
        self.assertEqual(len(chain), 2)
        self.assertTrue(base64.b64decode(chain[0].file[9:]).endswith(b'original'))

    async def test_api_translation_never_calls_astrbot(self):
        self.config['send_media'] = False
        self.assertEqual(len(await self.chain('api')), 1)
        self.context.llm_generate.assert_not_awaited()
        self.assertEqual(self.headers, [])

    async def test_legacy_png_and_custom_endpoint(self):
        self.config.update(translation_mode='关闭', send_media=False,
                           api_endpoint='https://example.org/prefix/api/v1/render?token=123')
        endpoint, _ = plugin.render_request(self.config)
        self.assertIn('format=png', endpoint)
        path = '/api/v1/media/' + 'a' * 36 + '/0'
        url = delivery.media_endpoint(endpoint, path, True, 50)
        self.assertTrue(url.startswith('https://example.org/prefix' + path + '?token=123&'))
        with self.assertRaises(delivery.PreviewError):
            delivery.media_endpoint(endpoint, 'https://other.example/' + path, True, 50)


if __name__ == '__main__':
    unittest.main()
