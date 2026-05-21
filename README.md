# WeChat Export Toolkit

一个独立整理版的微信 4.x 聊天记录解密与 TXT 导出工具。

这个项目已经把运行所需的核心代码放进自己的 `src/` 目录，不再依赖旁边的旧 `WeChatMsg` 项目目录。旧项目只作为源码依据和致谢来源保留在 `NOTICE.md` 中。

## 来源说明

本项目基于以下项目的部分代码修改、裁剪和重新组织而来：

- [LC044/WeChatMsg](https://github.com/LC044/WeChatMsg)
- 本地提取时使用的 fork：[tqjason/WeChatMsg](https://github.com/tqjason/WeChatMsg)

数据库密钥提取不包含在本项目内。本次跑通流程中，密钥来自：

- [ycccccccy/wx_key](https://github.com/ycccccccy/wx_key)

原项目许可证副本保存在：

```text
THIRD_PARTY_LICENSES/WeChatMsg-LICENSE
```

## 项目结构

```text
wechat-export-toolkit/
  README.md
  NOTICE.md
  requirements.txt
  pyproject.toml
  scripts/
    01_decrypt_v4.py
    02_export_txt_identified.py
  src/
    wechat_export_toolkit/
      cli/
        decrypt_v4.py
        export_txt_identified.py
      vendor/
        wxManager/
        exporter/
```

平时只需要用 `scripts/` 下面两个入口：

- `01_decrypt_v4.py`：用数据库密钥解密微信 4.x 数据库
- `02_export_txt_identified.py`：批量导出带 `[我] / [对方] / [系统]` 和 `sender_id` 的 TXT

## 安装依赖

在 PowerShell 里运行：

```powershell
cd E:\wechatmsg\wechat-export-toolkit
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 第一步：获取数据库密钥

用 [ycccccccy/wx_key](https://github.com/ycccccccy/wx_key) 获取你自己微信数据库的 64 位十六进制密钥。

不要把密钥写进脚本、README、截图或公开仓库。推荐只放到当前 PowerShell 会话：

```powershell
$env:WECHAT_DB_KEY = "这里填你的64位数据库密钥"
```

## 第二步：解密数据库

先列出能检测到的微信账号：

```powershell
.\.venv\Scripts\python.exe .\scripts\01_decrypt_v4.py --list
```

如果电脑里有两个微信或多个账号，用 `--wxid` 指定要导出的账号：

```powershell
.\.venv\Scripts\python.exe .\scripts\01_decrypt_v4.py --wxid wxid_xxxxx
```

如果自动检测不到数据目录，可以手动指定：

```powershell
.\.venv\Scripts\python.exe .\scripts\01_decrypt_v4.py `
  --wxid wxid_xxxxx `
  --wechat-dir E:\xwechat_files\wxid_xxxxx_0000
```

默认输出到：

```text
data\decrypted\<wxid>\db_storage
```

## 第三步：导出 TXT

导出全部有聊天记录的联系人和群：

```powershell
.\.venv\Scripts\python.exe .\scripts\02_export_txt_identified.py `
  --db-dir .\data\decrypted\wxid_xxxxx\db_storage
```

默认输出到：

```text
data\export_txt_identified\聊天记录
```

每条消息格式类似：

```text
2024-01-01 12:00:00 [我] wxid_xxxxx 昵称
消息内容

2024-01-01 12:01:00 [对方] wxid_yyyyy 对方昵称
消息内容
```

判断“我/对方”使用的是数据库里的稳定 `sender_id`，不是昵称。所以你改过自己的昵称，也不影响身份区分。

只导出某一个联系人或群：

```powershell
.\.venv\Scripts\python.exe .\scripts\02_export_txt_identified.py `
  --db-dir .\data\decrypted\wxid_xxxxx\db_storage `
  --contact 1234567890@chatroom
```

指定时间范围：

```powershell
.\.venv\Scripts\python.exe .\scripts\02_export_txt_identified.py `
  --db-dir .\data\decrypted\wxid_xxxxx\db_storage `
  --start "2020-01-01 00:00:00" `
  --end "2035-01-01 00:00:00"
```

## 关于两个微信

两个微信本身不影响导出，关键是选对账号：

- 解密前用 `--list` 查看检测到的账号。
- 解密时用 `--wxid` 指定账号。
- 导出时使用对应账号的 `db_storage` 路径。

建议每个账号单独解密、单独导出，不要把不同账号的输出混在同一个目录里。

## 注意事项

- 当前整理版只保留微信 4.x + TXT 导出流程。
- HTML、DOCX、XLSX 等旧项目功能没有作为入口暴露。
- 导出的 `data/` 目录包含私人聊天记录，已加入 `.gitignore`。
- 本项目只用于处理你自己的数据。
