# X 推文预览

AstrBot 插件，通过 xeet-api 将聊天中的推文链接渲染为卡片。译文直接显示在卡片内，卡片和独立图片一起发送，视频和转成 MP4 的 GIF 随后逐条发送。支持 `x.com` 和 `twitter.com`。一条消息包含多条推文时按出现顺序发送，同一推文只生成一次。

## 安装与配置

1. 部署 xeet-api 并设置服务端的 `API_KEY`。
2. 将本插件目录放入 AstrBot 的 `data/plugins/astrbot_plugin_x_preview/`，在管理面板重载插件。支持 AstrBot 4.29.0 及更高的 4.x 版本。
3. 在「插件管理 → X 推文预览 → 插件配置」中填写 xeet-api 服务根地址和密钥，保存设置。默认地址为 `http://127.0.0.1:3000`。若 AstrBot 和 xeet-api 分属不同容器，请填写 AstrBot 容器能访问的服务地址。

也可以在「完整渲染接口地址」中直接填写 `http://192.168.31.128:3000/api/v1/render` 或反向代理提供的接口 URL。填写后优先使用该地址。启用翻译或媒体时插件使用 JSON 接口，全部关闭后使用原有 PNG 接口。其他查询参数会保留。

「自定义请求头（JSON）」接受字符串键值对，例如 `{"X-API-Key":"你的密钥","X-Tenant":"bot"}`。使用 xeet-api 原生鉴权时只需填写密钥，插件会生成 Bearer 请求头。若网关要求其他鉴权方式，可直接配置请求头并将密钥留空。自定义的 `Authorization` 会覆盖自动生成的值，名称匹配忽略大小写。

[xeet-api 实现](https://github.com/ChiyukiRuon/xeet-api)

## 使用

- **关键词唤醒**为默认模式。发送「看看这条 https://twitter.com/jack/status/20 」即可生成预览。
- **命令唤醒**只在调用 `/xpreview https://x.com/jack/status/20` 时生成预览。示例中的 `/` 使用 AstrBot 配置的命令前缀。

插件设置可调整视口宽度、设备像素比、明暗主题、网页或 iOS 的时间线与详情布局、字号缩放，以及是否展开长推文。

## 翻译与媒体

请先升级到 xeet-api 1.1.0 或更新版本，再重载插件。详细配置和自测方法见[使用说明](docs/preview.md)。
