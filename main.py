import asyncio
import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import aiohttp
from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Image
from astrbot.api.star import Context, Star


POST_LINK = re.compile(
    r'(?<![a-z0-9._/@%+=?-])(?:https?://)?(?:(?:www|mobile)\.)?'
    r'(?:twitter|x)\.com/(?P<path>(?:[a-z0-9_]{1,15}/status|i/web/status)'
    r'/(?P<id>[0-9]{1,20}))(?![a-z0-9_%-])',
    re.IGNORECASE | re.ASCII,
)
RENDER_OPTIONS = ('width', 'dpr', 'theme', 'surface', 'fontScale', 'expanded')


def render_request(config):
    address = config.get('api_endpoint', '').strip()
    if not address:
        address = config['api_base_url'].strip().rstrip('/') + '/api/v1/render'
    try:
        url = urlsplit(address)
        valid = url.scheme in ('http', 'https') and url.hostname and url.port != 0
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('请检查插件设置中的接口地址，应填写完整的 HTTP 或 HTTPS 地址。')
    query = [(k, v) for k, v in parse_qsl(url.query, keep_blank_values=True) if k != 'format']
    query.append(('format', 'png'))
    endpoint = urlunsplit((url.scheme, url.netloc, url.path, urlencode(query), ''))

    try:
        custom = json.loads(config.get('api_headers', '').strip() or '{}')
    except ValueError:
        custom = None
    if not isinstance(custom, dict):
        raise ValueError('请在插件设置中将自定义请求头填写为 JSON 对象。')
    headers = {}
    key = config.get('api_key', '').strip()
    if key:
        headers['authorization'] = f'Bearer {key}'
    for name, value in custom.items():
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or not isinstance(value, str):
            raise ValueError('请检查自定义请求头的名称，并使用字符串填写各项的值。')
        headers[name.lower()] = value
    if any(re.search(r'[\x00-\x08\x0a-\x1f\x7f]', value) for value in headers.values()):
        raise ValueError('请检查插件设置，密钥和请求头的值须为单行文本。')
    return endpoint, headers


class WakeMode(filter.CustomFilter):
    # AstrBot creates filters before it injects the plugin configuration.
    config = {}
    mode = '关键词唤醒'

    def filter(self, event, cfg):
        return self.config.get('wake_mode', '关键词唤醒') == self.mode


class CommandMode(WakeMode):
    mode = '命令唤醒'


class XPreviewPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        WakeMode.config = config

    @filter.command('xpreview')
    @filter.custom_filter(CommandMode)
    async def command_preview(self, event: AstrMessageEvent):
        """生成推文预览图，用法：/xpreview <推文链接>"""
        async for result in self.previews(event):
            yield result

    @filter.regex(POST_LINK)
    @filter.custom_filter(WakeMode)
    async def keyword_preview(self, event: AstrMessageEvent):
        """在聊天中识别推文链接并发送预览图。"""
        async for result in self.previews(event):
            yield result

    async def previews(self, event: AstrMessageEvent):
        posts = {}
        for match in POST_LINK.finditer(event.get_message_str()):
            posts.setdefault(match['id'], 'https://x.com/' + match['path'])
        if not posts:
            yield event.plain_result('请在 xpreview 命令后附上推文链接，例如 https://x.com/jack/status/20')
            return

        try:
            endpoint, headers = render_request(self.config)
        except ValueError as exc:
            yield event.plain_result(str(exc))
            return

        options = {name: self.config[name] for name in RENDER_OPTIONS}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as session:
            for post_id, url in posts.items():
                try:
                    async with session.post(
                        endpoint,
                        headers=headers,
                        json={'url': url, 'options': options},
                        allow_redirects=False,
                    ) as response:
                        if response.status != 200:
                            logger.warning('xeet-api HTTP %s, request ID %s', response.status,
                                           response.headers.get('X-Request-Id', '-'))
                            error = {
                                401: '接口鉴权失败，请管理员检查密钥和自定义请求头。',
                                502: '上游未能读取推文，请检查链接或稍后重试。',
                                503: '渲染队列已满，请稍后重试。',
                                504: '渲染超时，请稍后重试。',
                            }.get(response.status, f'服务返回 HTTP {response.status}。')
                            result = event.plain_result(f'推文 {post_id} 预览失败：{error}')
                        elif response.content_type != 'image/png':
                            result = event.plain_result('xeet-api 返回了意外的图片格式，请检查服务地址。')
                        else:
                            result = event.chain_result([Image.fromBytes(await response.read())])
                except asyncio.TimeoutError:
                    result = event.plain_result(f'推文 {post_id} 预览超时，请稍后重试。')
                except aiohttp.ClientError as exc:
                    logger.warning('xeet-api request failed: %s', type(exc).__name__)
                    result = event.plain_result('无法读取 xeet-api 的响应，请检查服务地址和网络连接。')
                yield result
