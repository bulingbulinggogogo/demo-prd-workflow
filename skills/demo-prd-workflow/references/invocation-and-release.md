# 两次核对与正式交付合同

## 当前任务与调用前读取

包内prd-requirements-v1.md是已确认37条通用要求快照，manifest锁定原文SHA256。Skill不依赖用户机器的固定项目路径。执行时以当前用户指令确定阶段。更换稳定要求需要独立版本、变更/保留记录及用户决定，不能只删ID或降低验收标准。

读取后，在freshRun.requirements中写version、sha256、start。start包括runId、readAt（带时区）、taskPhase、authorizedActions、records。records完整列R01—R37，每条有id、applicability（applicable/not_applicable）、reason、skillLocation、method、status=planned。写PRD阶段需taskPhase=prd_authoring或prd_revision，且授权动作包含write_prd。诊断/Skill修复阶段不得为了测流程而生成真实业务PRD；通用回归使用明确合成夹具。

新增requirements/classification/figureContracts/reachability凭据的证据路径以模型目录为基准；原freshRun的authorInputs、sourceCensus等既有文件凭据沿用绝对路径，不能未经核对改变旧解析规则。不要用“已阅读”填所有method；应写该条本轮怎么落实。不适用有明确范围理由，不可将失败改不适用以便交付。机器检查不能证明真的阅读和判断正确。

## 实体与语义复核输入

原独立清单fullWritingReview.records保留，再增加classification：kind、parentKey、reason、evidence（path/sha256/locator/finding）。独立子页及主tab需workspaceBoundary；弹层需triggerOwnerKeys，共用定义另有sharedDefinitionReason。每个记录显式写nameKind=ui或descriptive；UI原名附visibleNameReview(kind=visible_text、reviewer、evidence)，不能只用ARIA名证明可见文案。

每处实际图文索引placement绑定run.figureContracts：instanceId、ownerId、imageSha256（实际嵌入媒体）、captionSha256（captionText UTF8）、claimedMarkers、visibleMarkers、basis=embedded_image_pixels、readable=true、reviewer、finding。逐像素核实际裁后内容；承诺的每个标记都须可见。机器只比较这些凭据，不声称理解图片。每个反馈disposition补reachabilityReview(classification=normal/protective/out_of_scope/unverified、reason、chainEvidence)，证据追初始化、选项、字段提交/回滚及保存顺序。included只能是正常可达，保护分支不当正常流程。

## 最终再次读取及验收

同版要求重新逐条读取，写requirements.final，字段同start；readAt晚于start，wordSha256绑定实际候选。每条状态只能passed或not_applicable，需evidence数组，每份证据有path、sha256、locator、finding；保留相同适用范围。未验/失败不得当通过。发现范围确需变更，回到调用前修订本轮范围及清单，保留历史记录。

正式交付只接受当前schemaVersion=0.3.12，不能降低模型版本跳过新增门槛；旧格式仅作内部夹具。finalReview仍须有真实逐页审图回执、pageCount、docxSha256，新增pdfSha256。总页数必须与实际PDF一致；每页文件、指纹、审图结果和时间齐全。源码、图证、菜单、字段、入口和反馈的独立全集不能由Word反推。原navigation/editorial/coverage/word/captions/renderedText六项重新执行，不信任外部预填passed；另核图片比例、实体语义和图注标记。

```text
python scripts/final_acceptance.py --model MODEL --word CANDIDATE --pdf PDF --ledger LEDGER --reference STYLE --output-dir AUDIT
python scripts/release_prd.py --model MODEL --word CANDIDATE --pdf PDF --ledger LEDGER --reference STYLE --audit-dir AUDIT --output 已确认目录/稳定主体_vN_YYMMDD_HHmm.docx
```

release入口再次执行完整检查，输入在验收中变化或候选在检查后改变则拒绝复制；禁止覆盖已有文件。输出名使用实际北京时间、原版本体系。候选Word的core_properties.content_status=PRD_INTERNAL_REVIEW，正式交付靠同哈希的release回执证明已验收；回执不是后续运行可直接复用的许可。

底层Builder可服务内部试排和合成回归，但完整稿直接调用也需模型合同、独立清单、freshRun和调用前要求核对。无完整验收不能以修改标题、去掉marker或另写复制程序宣称正式交付。工具无法阻止代理任意写文件；这条边界由调用指令、可复验记录及交付入口共同落实，不宣称操作系统层面的不可绕过。

## 阶段结束

进度绑定真实待办与要求，不用耗时/页数增加百分比。授权工作未完且可继续时继续；受阻、待答或中断保存原因、文件及恢复步骤。只交付当前阶段的成果。正式PRD、模型/结构检查、实际界面、原生WPS/Word/钉钉导入及用户接受分别报告；没有真实导入记录不称导入通过。
