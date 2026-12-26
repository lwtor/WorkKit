# 完整技能包

使用 Python 3.11 或更新版本，在仓库根目录执行。Windows 可将 python3 换为 python。本机目录导入无需安装额外依赖。已有单文件命令仍保留，两个管理器互不接管对方的安装。

## 用示例试一次

```sh
python3 kit.py package import examples/skills/report-check
python3 kit.py package list report-check
```

导入会把 SKILL.md、引用的检查表和同目录其他普通文件存入本机包库。重复导入相同内容会复用原版本和首次来源。用返回的完整 revision 替换 REV，用已存在的目标项目目录替换 PROJECT。先检查文件和可执行标记，再预览。

```sh
python3 kit.py package show report-check REV
python3 kit.py package deploy report-check REV PROJECT codex
```

确认 target 和 changes 与预期一致后，复制该次预览的 confirm 值替换 TOKEN。每次更改版本、项目、宿主或安装状态后都要重新预览。

```sh
python3 kit.py package deploy report-check REV PROJECT codex --confirm TOKEN
```

codex 安装到项目的 .agents/skills，claude 安装到 .claude/skills。已有非托管目录、本地改动、目录链接或过期预览会阻止覆盖。部署不会启动宿主或执行技能。请单独审阅脚本和指令，只向宿主提供可信内容。

## 更新、回滚与停用

再次导入修改后的目录，或重新读取 Git 默认分支的已提交目录。Git 需要本机 Git 客户端，支持本机仓库与 HTTPS GitHub 地址。示例从当前仓库的已提交版本读取，不读取未提交改动。

```sh
python3 kit.py package git . examples/skills/report-check
python3 kit.py package diff report-check OLD_REV NEW_REV
python3 kit.py package deploy report-check previous PROJECT codex
python3 kit.py package deploy report-check off PROJECT codex
python3 kit.py package export report-check REV OUTPUT
```

- 更新时将 NEW_REV 作为 deploy 的版本。diff 会输出文本内容，大文件与二进制文件仅提示摘要变化。请勿公开未经检查的输出。
- previous 预览切回上一次安装，off 预览移除托管副本。两者都要加上对应的 --confirm 才写入。停用后 previous 可恢复。更早的版本请指定完整摘要。
- export 在已有 OUTPUT 目录下新建 report-check，拒绝覆盖。工作台的「本机技能 → 技能包版本」只显示最近 100 个版本和安装记录，不校验项目当前文件。

## 保存位置与限制

包库位于工作空间的 packages.sqlite，默认在 ~/.workkit 下。文件按原文保存在本机，不进入共享队列。从 2.30.0 起，[本机数据备份](GUIDE.md#本机数据备份)包含该库。更早的快照不包含技能包，升级前请暂停写入并单独备份该库或逐版本导出。安装记录与项目绝对路径绑定。更新源码后按[维护手册](MAINTENANCE.md)刷新已安装副本。

每包最多 16 MiB、512 个文件和子目录，SKILL.md 上限 64 KiB。拒绝隐藏文件、空子目录、链接、路径冲突和部分常见凭据格式。引用检查仅覆盖可识别的 Markdown 链接和资源路径，不能替代人工审阅。Git 浅克隆的下载量可能超过技能包大小，不自动拉取子模块和 LFS 对象。Windows 不保存 Unix 执行位。

更新采用同项目暂存目录和重命名，普通替换失败会尝试恢复原目录。文件系统与 SQLite 不共享事务。若断电或强制退出，请保留项目中的 .workkit-previous-* 和 .workkit-stage-*，核对版本后再恢复，勿直接删除。
