# Multi Media Analyzer

AstrBot 插件，用命令解析 X、Instagram 和小红书链接。抓取由自建的 [MultiMediaSaver](https://github.com/NullumNomen/MultiMediaSaver)（MMS）和 [shotweet](https://github.com/NullumNomen/shotweet) 完成，插件只负责识别链接和发送。

## 命令

| 命令 | 效果 |
|---|---|
| `/mma 链接`（别名 `/解析`） | X 推文发长图，带视频时附上视频。Instagram 和小红书发原图与视频 |
| `/原图 链接`（别名 `/mmaraw`） | 只发单张原图和视频，不生成长图 |

也可以回复一条带链接的消息或分享卡片，再发送命令。

### 让 AI 调用

插件向 AstrBot 注册了函数工具 `mma_parse_link`。在人格设置的「工具」里勾选后，可以直接对机器人说「帮我看看这个链接」。媒体由插件直接发送；X 推文还会把作者和正文交给 AI。白名单对工具同样有效。

如果同时装了 `astrbot_plugin_parser`，建议取消勾选它的 `parse_media_url`，避免 AI 选错工具。

## 安装

1. 在 MultiMediaSaver 目录启动两个后端。shotweet 的源码要放在同级目录。
   ```sh
   docker compose up -d --build
   ```
2. 将本目录放入 AstrBot 的 `data/plugins/astrbot_plugin_mma`，在 WebUI 重载插件。
3. 在插件设置里填写**用户白名单**或群白名单。两个都为空时，谁都不能用，不在名单里的人发命令不会有回复。

默认地址 `172.17.0.1` 是 Linux 上 Docker 宿主机的网桥地址，适用于 AstrBot 也在 Docker 里运行的情况。

## 说明

- 「以合并转发格式发送」会把全部内容收进一条转发消息，默认关闭。
- 在 QQ OneBot v11 群聊中，解析时会在消息上贴「睁眼」表情，结束后换成 👌（成功）或 ❌（失败）。三个表情都可在设置里更换或关闭。
- 小红书默认关闭，也支持国际版 RedNote 的链接。
- 支持 App 里复制的分享短链，例如 `instagram.com/share/...`、`xhslink.com/...` 和 `r.rednote.com/...`。
- 需要登录才能看的内容无法解析，例如 Instagram 的年龄限制帖子。
- 长图生成失败时，会改发 MMS 的原图和视频。
- 媒体先存到 AstrBot 的 `data/temp`，发送后删除。

## 测试

```sh
python -m unittest discover -s tests
```
