# GitHub 发布与应用内更新

TalkTalk 的更新包、校验文件和签名更新源都放在 `aaajiao/talktalk` 的 GitHub Release。应用只读取公开更新源，不保存 GitHub Token，也不需要用户登录 GitHub。用户在 App 内检查更新、下载，并确认安装重启；不会静默安装。会议、录音和维护尚未结束时不重启。

固定更新源：

```
https://github.com/aaajiao/talktalk/releases/latest/download/appcast.xml
```

GitHub 的 Latest Release 必须包含以下三个文件。不要用 GitHub 自动生成的源码 ZIP 替代应用 ZIP：

| 文件 | 用途 |
|---|---|
| `TalkTalk-<版本>-macOS-arm64.zip` | 含 `TalkTalk.app` 的已签名更新归档 |
| `appcast.xml` | Sparkle 版本、构建号、系统／硬件要求、版本说明与归档签名；文件本身也有签名 |
| `SHA256SUMS.txt` | 应用 ZIP 和签名 appcast 的 SHA-256，方便人工核对 |

Sparkle 按 `CFBundleVersion` 比较新旧。`CFBundleShortVersionString` 是用户看到的版本号。`scripts/build-app.sh` 自动保留递增的构建号；失败的构建也不回退号码。更新源要求 Apple Silicon 与 macOS 26.4 或更高版本，沿用项目对外公布的支持范围。

## 每次发布

发布者在配有签名钥匙串及 GitHub CLI 登录状态的 Mac 上执行：

1. 运行 `.venv/bin/python3 -I -B scripts/check-advisories.py`，查看 OSV 和 Sparkle 是否有覆盖当前固定版本的安全公告（只发送公开的包名和版本号；GitHub 的依赖图不读取 `requirements-engine.lock`，不会代为提醒）。再看一眼 python-build-standalone 是否有新的 CPython 修订版。有命中时判断 TalkTalk 是否用到受影响的功能，把结论写进 `docs/remaining-work.md`。
2. 在 `scripts/lib/versions.sh` 修改 `TT_APP_VERSION`，例如 `1.0.18`。不要手改生成的 pins。运行 `scripts/gen-pins.sh`。
3. 完成改动和版本说明。把发布说明写到 Git 忽略的本地文件，例如 `build/release-notes-v1.0.18.md`；只包含面向用户的变更、验证与已知限制。
4. 运行 `scripts/build-app.sh release`。它生成正式 `build/TalkTalk.app`、递增构建号、嵌入固定版本的 Sparkle、公钥和更新源，并执行签名与双语 smoke 检查。构建前后核对输入指纹，在签名前将 `build-source.json` 放入应用；编译期间源文件变化会让构建失败。
5. 运行 `scripts/check.sh --skip-stress`。新增发布工具使用隔离的离线 fixtures，不访问钥匙串、GitHub 或真实音频。依赖锁有变化时，另外运行 `scripts/check-licenses.sh --venv "$PWD/.venv" --require-venv`：默认只检查已安装的引擎环境，它还不是新锁时，Python 包的许可检查会被跳过。
6. 核对 `git diff`，更新 README 下载链接和实际验证记录，提交并推送到 `origin/main`。不要在提交后修改应用源代码而继续发布旧构建；源代码变化必须重新构建、检查并提交。
7. 运行唯一的正式发布入口：

   ```bash
   .venv/bin/python3 -I -B scripts/publish-release.py \
     --notes-file build/release-notes-v1.0.18.md
   ```

默认从 `build/TalkTalk.app` 打包到新的 `build/releases/v<版本>/`。可用 `--app`、`--out`、`--tools-dir` 指定其他本地路径；发布仓库、正式分支、更新源和应用身份不能通过这些参数更改。

发布入口按顺序执行：

- 验证工作区干净、当前分支为 `main`、本地 HEAD 与 GitHub 的 `origin/main` 一致、源版本与构建包身份一致、当前构建输入指纹与已签名应用内的收据一致，且这个版本的 tag 和 Release 尚不存在。
- 调用 `scripts/package-update.py` 验证并快照应用，用钥匙串内的既有密钥签署 ZIP 与 appcast，验证签名，再生成校验文件。只有公钥与应用内嵌公钥完全一致才继续。
- 为同一个提交创建并推送 `v<版本>` 标签，创建 GitHub **草稿** Release 并上传三个文件。
- 从 GitHub 重新读取每个文件的上传状态、字节数和 SHA-256，与本地逐一比较；再次确认 `origin/main` 后，才把草稿发布并设为 Latest。
- 回读已发布 Release，检查文件和发布状态，输出版本链接。

输入指纹涵盖 Swift／C／引擎源码、依赖锁、资源、驱动及打包安装脚本。收据只存 SHA-256 和文件数，不存源码正文、绝对路径或密钥。README、版本文档与不随应用分发的测试不计入指纹；更新下载链接或补充验证记录可以在构建后提交，改动应用输入则必须重建。

不会覆盖已有本地归档、标签或 Release，也不使用 `--clobber`。不要在正式发布时另行手写 `gh release create/upload`，否则可能遗漏 appcast 或绕过远端文件校验。

## 本地仓库与线上同步

线上 `main` 是唯一的正式分支，发布者的 Mac 只跟随它：

```bash
git switch main
git fetch origin main
git merge --ff-only origin/main
```

开工前和每次发布后各执行一次。`--ff-only` 失败表示本地有线上没有的提交：先用 `git log origin/main..main` 看清内容，再决定推送还是移到分支，不要用 `reset --hard` 覆盖。在别处完成的改动先进线上 `main`，本地再按上面同步。推送时写明分支或标签名，不使用 `--all`、`--mirror`、`--tags`：本地还留有不能公开的早期标签（`v1.0.0`、`v1.0.1`）。

## 签名密钥

公开配置在 `scripts/lib/updates.sh`：

- `TT_SPARKLE_VERSION`：固定的 Sparkle 版本；`Package.swift` 与 `Package.resolved` 同步固定依赖。
- `TT_UPDATE_FEED_URL`：固定 GitHub Latest appcast 地址。
- `TT_UPDATE_PUBLIC_KEY`：可以提交到仓库、内嵌到应用的 Ed25519 公钥。
- `TT_UPDATE_KEYCHAIN_ACCOUNT`：`com.aaajiao.talktalk.updates`。

私钥存放在发布者的 macOS 登录钥匙串，Sparkle 服务为 `https://sparkle-project.org`，标签为 `Private key for signing Sparkle updates`。打包和发布脚本不导出私钥、不将其放进仓库、环境变量或 GitHub Release。公钥核对调用 `generate_keys --account com.aaajiao.talktalk.updates -p`，只查找既有密钥；缺少密钥时发布失败，不自动创建替代密钥。

请另外导出一份私钥备份。从 macOS 26.4 起，单独拷贝登录钥匙串文件不够：换一台 Mac 或重装系统后可能无法解锁（[Apple TN3137](https://developer.apple.com/documentation/technotes/tn3137-on-mac-keychains)）。由发布者本人在终端执行下面的命令，`generate_keys` 位于 `.build/release/artifacts/sparkle/Sparkle/bin/`：

```bash
generate_keys --account com.aaajiao.talktalk.updates -x <文件>
```

导出的文件就是明文私钥：只放进加密的离线存储或密码管理器，确认能读回后删除明文文件；不要放进 Git、聊天、网盘或未加密的磁盘。恢复时用同一账户名执行 `generate_keys --account com.aaajiao.talktalk.updates -f <文件>`，再用 `-p` 核对公钥与 `TT_UPDATE_PUBLIC_KEY` 一致。

当前应用为 ad-hoc 签名，不能依靠 Developer ID 证书轮换来救回丢失的更新密钥；失去原私钥后，新包不能继续被已安装应用信任，必须另行人工迁移。不要为了让发布通过而更换仓库中的公钥。

应用要求在解压前验证更新包签名，也要求 appcast 签名；签名失败不会到期后自动放行。appcast 必须带 `sparkle:bundleIdentifier`，由 `package-update.py` 写入：1.0.25 起的应用会拒绝缺少它或写给其他应用的清单。SHA-256 供人工与 GitHub 上传校验使用，不能代替 Ed25519 的更新来源验证。

## 失败与恢复

构建或检查失败时不发布。签名失败不会留下最终输出目录；私钥缺失或公钥不匹配时先恢复正确钥匙串，不重新生成公钥。网络／鉴权错误不会被当作“版本不存在”。

标签推送或 GitHub 上传途中失败，脚本保留已创建的标签、草稿和本地文件用于检查，不删除它们，也不会把未验证的草稿设为 Latest。先查看草稿和日志，确认失败发生在哪一步。当前工具不自动恢复或覆盖半成品；发布者确认清理本次未发布的草稿／标签后，使用新的输出目录重新运行。已经公开的版本及文件保持不可变，修正另发新版本。

仓库从 2026-12-27 起开启 GitHub 的 immutable releases：公开后，标签和附件由 GitHub 锁定，删除该 Release 后也不能再用同一个标签名；草稿阶段不受影响。`main` 的规则集禁止强推和删除；密钥扫描与推送拦截已开启，推送被拦时先移除密钥，不要绕过。

发布后若需要撤回有问题的新版本，保留已公开文件，明确说明问题，并发布构建号更高的修复版本。不得通过改低构建号、修改旧 appcast 或替换同名 ZIP 让应用降级。

## 首次启用与验证边界

没有内置 Sparkle 的旧版（包括 1.0.17）需要先人工安装一次带更新器的版本。此后，新的 GitHub Release 通过上述入口发布，App 才能从 Latest appcast 找到并安装它。

正常发布需要编译、签名、双语与完整离线检查。首次启用更新器或变更更新协议，还应在隔离应用上验证实际下载、签名拒绝、替换与重启；使用独立应用身份与临时目录，避免操作正在参会的正式应用。普通离线 fixtures 和签名工具验证不能代替真实安装重启测试。
