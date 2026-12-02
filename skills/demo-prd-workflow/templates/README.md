# 当前模型模板

`prd-model.example.json` 对应当前 0.3.12 模型合同，是待填骨架，不是可直接验收的产品稿。不得填入虚构截图、空白回执、全局“通过”或借旧模型满足门槛。先执行 `references/fresh-authoring.md` 冻结当前来源、界面、字段、状态、动作图和历史反馈，再按当前审核脚本所需字段建立作者模型。

`prd-model.legacy-example.json` 仅保留早期数据格式例子，不用于当前完整稿或复制业务内容。不得以该例子的旧版本号跳过当前门槛。

构建前运行当前 `build_prd_docx.py`；它会依次校验结构、字段、状态、呈现边界、来源与本轮动作。构建通过只表示生成及实物结构通过，最终还需渲染全部页、逐页目视，再按 [两次核对与交付合同](../references/invocation-and-release.md) 提供完整参数执行最终验收与正式交付。旧版短参数 `fresh_run_audit.py --phase final` 不再是合法终验命令。

0.3.31 另需在 freshRun 中建立 requirements 两次读取回执、figureContracts、finalReview.pdfSha256；独立清单逐条补 classification、nameKind 及适用的 visibleNameReview、reachabilityReview。字段定义及精确凭据以交付合同为准。模板有意不预填通过或伪造来源。
