# Contributing · 参与开发

**English** | [中文](#参与开发)

This is a fork of [lqf0624/fm-tactics-lab](https://github.com/lqf0624/fm-tactics-lab). Problems that also occur in the original version, new engine adapters and general ideas belong in the [original project](https://github.com/lqf0624/fm-tactics-lab/issues), so that everyone benefits. For changes that only concern this fork, open a [pull request here](https://github.com/ambivalentotter/fm-tactics-lab/pulls).

Problems that can be reproduced, a clear scope and the results of your checks help most.

1. Set up Windows, Python and the tools as described in the [developer guide](docs/DEVELOPMENT.md). Change `src/` or `native/`.
2. After changing C++ code, run `scripts/build_native.py` again. Do not edit the copies in `build/native`.
3. Run `python -m unittest discover -s tests -v`. If you change match inputs, the check for finished matches or the statistics, also use your own private data to confirm the readback of each match, its natural end and matching statistics.
4. Run `python scripts/export_source.py` to check what may be public.

Do not submit game resources, machine code of the engine, career saves, browser data, API keys or raw diagnostics with personal paths. In reports, keep the type of error, version, stage and exit code, and remove personal paths and save contents.

Addresses and structures in the adapters depend on the game version. Explain where a changed address comes from, and check input readback and run-time checks with real matches. Do not remove an error by skipping the compatibility check, the licence process or the check for finished matches.

## 参与开发

本仓库是 [lqf0624/fm-tactics-lab](https://github.com/lqf0624/fm-tactics-lab) 的分支。原版同样存在的问题、新的引擎适配和通用建议，请提交到[原项目](https://github.com/lqf0624/fm-tactics-lab/issues)；只涉及本分支的改动，请在[这里](https://github.com/ambivalentotter/fm-tactics-lab/pulls)提交 PR。

请优先提交能够复现的问题、明确的修改范围和对应验证结果。

1. 按[构建说明](docs/DEVELOPMENT.md)配置 Windows、Python 与工具链；修改 `src/` 或 `native/`。
2. 修改 C++ 后重新执行 `scripts/build_native.py`，不要编辑 `build/native` 中的副本。
3. 运行 `python -m unittest discover -s tests -v`。改动比赛输入、完赛判断或统计时，应另外使用自己的私有数据验证逐场回读、自然结束和统计一致性。
4. 执行 `python scripts/export_source.py` 检查公开源码边界。

不要提交游戏资源、原生函数机器码、职业生涯存档、浏览器资料、API 密钥或包含个人路径的原始诊断文件。反馈时保留错误类型、版本、阶段和退出码，并删掉个人路径及存档内容。

当前适配器中的地址与结构是版本相关接口。修改地址必须说明依据，并对输入回读和运行期检查进行实际验证。不要通过直接跳过兼容检查、授权流程或完赛校验来消除报错。
