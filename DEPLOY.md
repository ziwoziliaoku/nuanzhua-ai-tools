# 部署到 Linux 服务器

这份文档记录：把 `web/` 这个网页版服务从 Windows 本机搬到一台 Linux 服务器上跑起来，完整走了哪些步、每步为什么这么做、踩了什么坑。

验证环境：Ubuntu 22.04.5 LTS / Python 3.12.11 / 无 systemd（容器环境）。

---

## 为什么要在服务器上跑

本地跑，只有自己这台电脑能打开。放到服务器上，才是「别人也能访问的一个服务」——这是招聘要求里反复出现的那一条：**有没有真正跑起来、别人能用、出过问题并修好的项目**。

本地和服务器不是换个地方按启动键那么简单。这一步真正练的是三件事：

1. 一台干净的机器上，怎么把依赖装齐（`requirements.txt`）
2. 密码这种东西怎么给程序，而不是写进代码（`.env`）
3. 服务怎么在关掉终端之后继续活着（`setsid`）

---

## 五步部署

### 第 1 步：把代码拉下来

```bash
git clone https://github.com/ziwoziliaoku/nuanzhua-ai-tools.git
cd nuanzhua-ai-tools
```

不用手工拷文件、不用传压缩包。**Git 仓库就是这个项目唯一的真相来源**，服务器只要能访问 GitHub，拉下来的东西和你本地推上去的一模一样。

这一步顺带暴露了第一个问题：拉下来发现**仓库里没有 `requirements.txt`**。本机能跑，是因为这台电脑早在几周前就 `pip install` 过了；换一台干净机器，谁也不知道该装什么、装哪个版本。

### 第 2 步：建独立环境，装依赖

```bash
python3 -m venv .venv                        # 建一个只属于这个项目的 Python 环境
.venv/bin/pip install -r requirements.txt    # 按清单装
```

为什么不直接 `pip install` 到系统 Python 里？

系统的 Python 是公用的。往里装包，可能把别的程序依赖的版本顶掉——在服务器上这叫「装个东西把别的服务装坏了」。`.venv` 是一个隔离的小房间，这个项目的包全放里面，删掉这个文件夹就干干净净，不牵连任何人。

`requirements.txt` 里三个版本号是**实测装成并验证通过的**，不是抄来的：

```
fastapi==0.168.0
uvicorn[standard]==0.56.0
openai==3.67.0
```

版本要写死。不写的话，今天装到 0.168，半年后别人装到 0.180，代码一个字没改却跑不起来——这种「换个机器就坏」的问题最难查，因为你会怀疑自己的代码。

顺带一个真实差异：服务器装到的 `fastapi` 是 0.168，本机是 0.165；`openai` 是 3.67，本机是 1.x。**同一份代码在两台机器上装出了不同的版本**，这就是必须锁版本的理由。

### 第 3 步：把密码写进 `.env`，不写进代码

```bash
cp .env.example .env
chmod 600 .env          # 只有自己能读
nano .env               # 填上 ARK_API_KEY 和 ARK_MODEL
```


```
ARK_API_KEY=sk-xxxxxxxx
ARK_MODEL=ep-2026xxxxxxxx-xxxxx
```

三个理由，一个比一个硬：

- 代码推到 GitHub 全世界都能看，key 写代码里等于把钥匙挂到网上
- key 会过期、会换，写进代码每次换都得改代码、重新提交
- `.env` 已经在 `.gitignore` 里，它永远不会被提交

`chmod 600` 是随手该做的：默认权限是 644，同一台机器上的其他用户能读。改成 600，只有你自己能读能写。

### 第 4 步：启动

```bash
./serverctl.sh start          # 后台启动
./serverctl.sh status         # 看状态 + 探一下接口
./serverctl.sh stop           # 停
./serverctl.sh restart        # 改了 .env 或代码后重启
```

想前台跑、直接看日志，用 `./start-server.sh`。

启动方式用 `setsid --fork`，让服务脱离当前终端。**不然你 SSH 窗口一关，服务就跟着死了**——这是新手最典型的「明明跑起来了，过一会儿就没了」。

### 第 5 步：验证

```bash
curl -sS http://127.0.0.1:8000/api/health
curl -sS http://127.0.0.1:8000/api/styles
curl -sS http://127.0.0.1:8000/api/history
```

---

## 本地和服务器，三个必须改的地方

| 项目 | 本地（Windows） | 服务器（Linux） | 不改会怎样 |
|---|---|---|---|
| 监听地址 | `127.0.0.1` | `0.0.0.0` | 绑 127 只有本机能访问，外面连不上 |
| Python | 系统里装的那个 | `.venv/bin/python` | 装包污染系统环境，可能弄坏别的服务 |
| 密码 | 系统环境变量 | `.env` 文件 + `set -a` | 写死在命令里，会留在 shell 历史记录中 |

---

## 这次踩到的六个坑

**坑 1：仓库里没有 `requirements.txt`。**
本地能跑不代表能部署。判断标准很简单：把仓库克隆到一台新机器上，只按 README 说的做，能不能跑起来？跑不起来就是缺东西。这次缺的就是依赖清单。

**坑 2：没配 key，服务能不能起来？**
能。这是之前特意做的一个设计（把配置检查推迟到真要用的时候），这次在服务器上得到了验证：

- 缺 key 时首页正常打开、`/api/styles` 正常返回、`/api/history` 正常返回
- 只有点「生成」时才报错，而且报的是人话：`没有读到 ARK_API_KEY。请先配置环境变量再启动。`
- 服务本身不崩，页面不白屏

如果当初把检查写在模块最外层，这里就是整个服务起不来——浏览器只看到「无法连接」，连报错都看不到，你会以为代码写错了、防火墙错了、端口错了，排查方向全错。

**坑 3：数据库文件不存在，会不会一访问就报错？**
不会。`app.py` 启动时调了 `core.init_db()`，第一次启动自动建库建表。实测：新机器上第一次启动后，`暖爪咖啡.db` 自动出现（12288 字节），`history` 表六列齐全，`/api/styles` 的 total 是 0 而不是报错。

对比一下：如果没加那一行，第一次访问会 `sqlite3.OperationalError: no such table: history`。**一个空数据库文件和一个能用的数据库，差别就是启动时那一行建表。**

**坑 4：假 key 能验证到哪一步？**
填一个假 key 试生成，得到：

```
AuthenticationError: Error code: 401 - The API key format is incorrect.
Request id: 021797045696788afc51c7847b25ba05aee7737b2a1fca3bf0e40
```

这个 401 恰恰是好消息：说明**配置真的被读到了、请求真的发到火山引擎了、错误真的被兜住了、服务还活着**。整条链路只差一个真 key。用一个假 key 就能把「除了认证之外的所有环节」验证完，比等到配好真 key 才发现别的地方也坏了强得多。

**坑 5：从 Windows 提交的 `.sh`，到 Linux 上会丢可执行权限。**

本地写完脚本、`git push` 上去，在服务器上 `git clone` 下来，按文档敲 `./serverctl.sh start`，得到：

```
-bash: ./serverctl.sh: Permission denied
```

两个原因叠在一起：

- **Windows 文件系统没有"可执行"这个概念**，所以提交时 git 记的是 `100644`（普通文件），不是 `100755`（可执行）
- 就算权限对，**Windows 的换行符是 CRLF**，Linux 上的 `#!/usr/bin/env bash` 后面跟着一个隐形的 `\r`，会报 `bad interpreter`——那个 `^M` 肉眼看不见

修法两件事，都已经做在仓库里了：

```
.gitattributes              *.sh text eol=lf        ← 强制 LF 换行
git update-index --chmod=+x start-server.sh         ← 记成可执行
```

验证方式是**真的重新 clone 一份**，而不是相信自己本地能跑：

```bash
git clone <repo> /tmp/verify && cd /tmp/verify
ls -l serverctl.sh        # 要看到 -rwxr-xr-x
./serverctl.sh status     # 不再 Permission denied
```

这一步的教训是通用的：**判断「能不能部署」，标准不是「我本地能跑」，而是「别人 clone 下来能跑」**。而验证这件事只有一个办法——找个干净地方，真的跑一遍。

---

**坑 6：请求静默超过 60 秒，会被网关掐断（报 503）。**

这是最难查的一个，也是唯一一个「代码逻辑完全正确却跑不通」的坑。

现象：真 key 填好了，`/api/health` 显示 `has_api_key:true`、`has_model:true`，但点「生成」就一直转圈，最后报 503。

排查时最关键的一步是**把「短请求」和「长请求」分开测**，而不是笼统地说「接口挂了」：

| 请求 | 结果 |
|---|---|
| 命令行调 `core.call_ai("请用一句话介绍你自己。")` | ✅ 10.9 秒，正常输出 |
| 换成 `build_prompt` 生成的 443 字长提示词 | ❌ 连续 3 次 503，总耗时 551 秒 |
| 单发一次（关掉重试），明确要求「写 800 字」 | ❌ **恰好在 60.0 秒**报 503 |
| 同样要求 800 字，但改成流式 | ✅ 55.4 秒，874 字，首字 48 秒到达 |

`60.0 秒整` 这个过于整齐的数字就是答案：**不是模型出错，是链路上的网关有个 60 秒空闲超时**——连接还连着，但一分钟内没有任何字节流动，就被判定为卡死并切断。

非流式请求的致命处正在这里：它要等模型把整篇写完才一次性交出来。而实测这个接入点**光首字就要等 48 秒**，加上写完 800 字，总时长必然超过 60 秒。这六十多秒里连接一个字节都不动，撞超时是必然而非偶然。

解法是把请求改成流式，模型每写几个字就吐一小块，连接一直在动：

```python
stream = client.chat.completions.create(..., stream=True)
pieces = []
for chunk in stream:
    if chunk.choices and chunk.choices[0].delta.content:
        pieces.append(chunk.choices[0].delta.content)
result = "".join(pieces)
```

首块和末块的 `delta.content` 是 `None`（只带角色或结束标记），所以要判空再取，否则拼接会报错。

改完实测：HTTP 接口 **72.7 秒返回 200**，生成 945 字，数据库从 0 条变成 1 条。

**顺带一条排查纪律。** 一开始 `call_ai` 的失败日志只打「调用失败（第 1 次）」，不记原因——等于没记。改成带上 `{type(last_error).__name__}: {last_error}` 之后，才第一次看见 `503` 这个具体错误码。**日志里不写原因，事故现场就永远只能靠猜。**

---

## 验收清单

| 检查项 | 结果 |
|---|---|
| `git clone` 拉代码 | 成功（公开仓库，无需认证） |
| 建 `.venv` 装依赖 | 成功，fastapi 0.168.0 / uvicorn 0.56.0 / openai 3.67.0 |
| 首页 `GET /` | HTTP 200，14929 字节，63 ms |
| `/api/health` 无 key | `has_api_key:false`，服务照常运行 |
| `/api/health` 有 key | `has_api_key:true`、`has_model:true` |
| 数据库自动创建 | `暖爪咖啡.db` 12 KB，`history` 表 6 列，0 条 |
| `/api/styles` | 5 种风格，total=0（新库） |
| `/api/history` | 0 条，不报错 |
| 写库链路 | 调 `core.append_history` 写入 → 接口立刻能查到 → 已清空 |
| 假 key 调模型 | 真实发出请求，火山返回 401，服务未崩溃 |
| 监听地址 | `0.0.0.0:8000` |
| 后台运行 | `setsid --fork`，关终端不死 |
| 重新 clone 后脚本可执行 | `-rwxr-xr-x`，`./serverctl.sh status` 正常 |
| 重新 clone 后 `bash -n` 语法 | 两个脚本均通过 |
| 仓库完整性（干净 clone） | 10 个关键文件齐全，`.env` / `.venv` / `*.db` 均未被跟踪 |
| **真 key 写进 `.env`** | 93 字节，权限 600，`has_api_key:true` / `has_model:true` |
| **服务端完整生成闭环** | HTTP 200，72.7 秒，945 字，`success:1 / failed:0` |
| **服务端写库** | `history` 由 0 条变 1 条，字段 `雪绒拿铁 / 冬日 / 复古风 / 945 字` |
| **服务端筛选查询** | 全部 1 / 复古风 1 / 治愈系 0 / 关键词「雪绒」1 / 不存在 0 |
| **服务端首页** | HTTP 200，14935 字节，右上角「账本共 1 条」 |

---

## 关于「填真 key」这一步

**已经做完了。** 真 key 已写进服务器 `.env`（600 权限，93 字节），并跑通了完整闭环：请求发出 → 模型返回 → 页面展示 → 写入数据库。

但过程中撞上了坑 6（60 秒空闲超时），所以 `core.py` 的 `call_ai` 改成了流式。这一处改动是本项目从「本机能跑」走到「服务器能跑」的最后一个技术门槛。

**另外，这台是一台内网容器**（IP 是 `169.254.x.x`，没有公网入口，也没有 systemd）。所以：

- 「服务能跑、接口能通、库能写、模型能调」这些全部验证过了
- 「用公网 IP 从别的电脑访问」这一环在这个环境里做不了

换到一台有公网 IP 的云服务器（阿里云 / 腾讯云 / 火山引擎的轻量应用服务器，几十块一个月）时，流程完全一样，只多两件事：

1. 在云控制台的**安全组**里放行 8000 端口（不放行，外面一定连不上，而本地 `curl` 一切正常——这个坑能查一整天）
2. 有个域名的话，用 Nginx 反代到 8000，顺便加 HTTPS

这两件事写在这里，等真买了服务器再做。

---

## 命令速查

```bash
# 部署
git clone https://github.com/ziwoziliaoku/nuanzhua-ai-tools.git
cd nuanzhua-ai-tools
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env && nano .env

# 运行
./serverctl.sh start | stop | status | restart

# 看日志
tail -f logs/app.log

# 排查
ss -ltn | grep 8000              # 端口有没有在听
curl -sS 127.0.0.1:8000/api/health
```